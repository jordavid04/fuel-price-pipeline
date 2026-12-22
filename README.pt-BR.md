# fuel-price-pipeline

[🇬🇧 English](README.md) | 🇧🇷 Português

![Python](https://img.shields.io/badge/Python-3.x-3776AB?logo=python&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-green)

Um pipeline de dados que construí do zero, passo a passo, para aprender
engenharia de dados. Ele pega a pesquisa pública de preços de combustíveis da
ANP (gasolina, gasolina aditivada e etanol, de 2023 a 2026), carrega **2,3
milhões de linhas** no PostgreSQL, verifica a qualidade e serve um dashboard
interativo que responde perguntas como *"vale a pena abastecer com etanol no
meu estado esta semana?"*.

![Dashboard](docs/dashboard-pt.png)

## Destaques

- **2,3 milhões de linhas** de 48 arquivos (2023 a 2026), carregadas e validadas no PostgreSQL
- **Seguro para rodar de novo**: cada arquivo tem um hash, então nada é carregado duas vezes
- **Qualidade de dados embutida**: regras de validação e uma tabela de quarentena que guarda o motivo de cada linha rejeitada
- **Problema de desempenho medido e corrigido**: o tempo de carga deixou de crescer a cada arquivo e ficou estável
- **Dashboard interativo** em português e inglês, sem bibliotecas, com um painel de saúde do pipeline

## Por que fiz isso

Quero migrar para engenharia de dados. Eu entendia a teoria (camadas,
idempotência, qualidade de dados), mas queria construir sozinho e ver onde as
coisas quebram. Escrevi o código passo a passo e usei um assistente de IA para
explicar conceitos, revisar meu trabalho e me destravar. Cada decisão abaixo é
algo que sei explicar.

## O pipeline em números

![Saúde do pipeline](docs/pipeline-health.png)

| | |
|---|---|
| Linhas carregadas (bronze) | 2.338.292 |
| Linhas limpas (silver) | 2.321.352 |
| Linhas em quarentena | 17 |
| Arquivos carregados | 48 (47 mensais + o arquivo de 4 semanas) |
| Período | 2023-01-02 a 2026-12-18 |

## Como funciona

    Arquivos CSV da ANP ──> bronze (texto cru) ──> silver (tipado, validado) ──> gold (views) ──> dashboard
                                                        │
                                                        └──> quarentena (linhas rejeitadas + motivo)

| Camada | O que guarda | Por quê |
|--------|--------------|---------|
| **Bronze** | As linhas cruas, exatamente como chegam, tudo como texto | Nada é alterado, então a carga nunca falha e eu sempre posso reprocessar |
| **Silver** | Dados limpos com tipos reais (datas, números) | Linhas que quebram uma regra vão para uma tabela de quarentena com o motivo, em vez de se perderem |
| **Gold** | Preço médio semanal por estado e produto, e preço do etanol como % da gasolina | Pronto para análise e para o dashboard |

### Decisões de projeto

- **Cargas idempotentes.** `ops.ingestion_log` guarda o hash SHA-256 de cada
  arquivo. Rodar o mesmo arquivo duas vezes não faz nada, então posso repetir
  a carga histórica inteira com segurança.
- **Rejeitar só o impossível.** As regras da silver são validações fixas
  (campos obrigatórios, produto conhecido, CNPJ com 14 dígitos, data real e
  não futura, preço numérico em faixa razoável). Não descarto linhas por serem
  estatisticamente incomuns: isso esconderia dados reais. Anomalias serão
  sinalizadas depois, não apagadas.
- **Upsert pela chave de negócio.** Os arquivos da ANP se sobrepõem, então a
  silver atualiza as linhas por CNPJ + produto + data em vez de duplicá-las.
- **Cada linha lembra do seu arquivo.** Cada linha carrega o hash do arquivo de
  onde veio, então reprocessar um arquivo nunca mexe nos outros.
- **Quarentena, não exclusão.** As linhas rejeitadas guardam o motivo, e foi
  assim que encontrei o erro descrito abaixo.

## O dashboard

HTML e JavaScript puros, sem bibliotecas, em português e inglês. Lê o
`dashboard/data.js`, exportado da camada gold.

- Saúde do pipeline: volumes, quarentena por motivo, tempos de carga.
- Preço médio por semana, para todos os estados ou um só, com tooltips.
- "Vale a pena o etanol?" ao longo do tempo, com limite ajustável. A regra
  prática dos 70% depende do carro, então é um controle deslizante e não uma
  constante.
- Etanol como % da gasolina por estado, na semana que você escolher.

## Achados nos dados

- O arquivo tem 16 colunas, usa `;` como separador, vírgula decimal nos
  preços, datas no formato `dd/mm/yyyy`, um BOM escondido no início e quebras
  de linha CRLF.
- Uma coluna (preço de compra) vem vazia em todas as linhas, então eu a
  descarto na silver.
- Os nomes dos arquivos da ANP não são consistentes: um tem erro de digitação e
  outro não tem extensão. O script de carga histórica monta nomes limpos a
  partir da URL.
- A gasolina foi de cerca de R$ 5,20 a R$ 6,60 no período, em degraus
  repentinos em vez de uma subida suave. Próxima pergunta: os degraus são
  mudanças reais de preço? (Vou checar com uma amostra pareada dos mesmos postos.)
- Se o etanol "vale a pena" muda bastante com o limite escolhido, por isso o
  dashboard deixa você mexer nele.

## Desafios e como resolvi

| Desafio | Como resolvi | Resultado |
|---------|--------------|-----------|
| Carregar o mesmo arquivo duas vezes dobrava as linhas | Guardei o hash SHA-256 de cada arquivo em `ops.ingestion_log` e verifico antes de carregar | Execuções seguras: o histórico inteiro pode ser recarregado sem duplicatas |
| Arquivos com o mesmo nome e conteúdo diferente misturavam linhas antigas e novas na silver | Cada linha carrega o hash do seu arquivo, e a silver é construída só a partir do arquivo que está sendo carregado | Reprocessar um arquivo nunca mexe nos outros |
| Uma regra de preço rígida demais mandou 1.181 preços válidos (como `6`, ou seja, R$ 6,00) para a quarentena | A tabela de quarentena mostrou o padrão. Relaxei a regra e movi as linhas com um script pontual (`sql/010`) | 1.181 linhas recuperadas, nenhuma perdida. Bom exemplo de por que quarentena é melhor que apagar |
| O tempo de carga crescia a cada arquivo (16 s no arquivo 2, 26 s no arquivo 5) | Descobri que a checagem de duplicatas varria a tabela bronze inteira. Limitei ao arquivo atual e criei um índice | Estável em cerca de 15 a 23 s por arquivo (com download). Os últimos 40 arquivos carregaram em 11,6 minutos |
| Os arquivos da ANP têm nomes inconsistentes (um erro de digitação, um sem extensão) e particularidades (BOM, CRLF, vírgula decimal) | Leitura com a codificação certa e nomes limpos montados a partir da URL no `backfill.py` | 47 arquivos baixados e carregados com um comando |
| Médias podem enganar quando poucos estados reportam numa semana | O dashboard deixa de fora das médias as semanas com menos de 20 estados e avisa no tooltip | Gráficos honestos mesmo quando a fonte tem lacunas |

## Estrutura do projeto

    sql/             schemas, tabelas e views, rodar em ordem (001 a 009)
                     a 010 é uma correção pontual, veja "Erros"
    src/             load_bronze.py: um arquivo para bronze e silver
                     backfill.py: baixa e carrega todos os arquivos de config/sources.txt
    config/          sources.txt: a lista de URLs dos arquivos da ANP
    scripts/         export_dashboard.sh: exporta a gold + estatísticas do pipeline para dashboard/data.js
    dashboard/       index.html (EN/PT), data.js
    docs/            capturas de tela
    docker-compose.yml   PostgreSQL 16

## Como rodar

    docker compose up -d
    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt

    # crie os schemas e tabelas: rode os arquivos SQL de sql/ em ordem (001 a 009)
    # (a 010 só é necessária se você carregou dados com uma versão antiga da regra de preço)

    python src/load_bronze.py data/raw/<arquivo>.csv  # um arquivo
    python src/backfill.py                            # o histórico inteiro (cerca de 15 min)

    bash scripts/export_dashboard.sh
    python -m http.server 8000 --directory dashboard

Abra http://localhost:8000.

## Roadmap

- [ ] Sinalizar anomalias de preço por estado, produto e semana (sinalizar, não apagar)
- [ ] Modelo de previsão com scikit-learn, comparado com uma linha de base ingênua
- [ ] Reescrever a etapa bronze para silver em PySpark e comparar a velocidade
- [ ] Testes automatizados para as regras da silver
- [ ] Agendar as execuções
- [ ] Mover a senha do banco para variáveis de ambiente
- [ ] Arquivos antigos da ANP (antes de 2023), que podem ter outro layout
- [x] Carregar o histórico de 2023 em diante
- [x] Dashboard HTML interativo (EN/PT)

## Dados

ANP, Série Histórica de Preços de Combustíveis (dados abertos).