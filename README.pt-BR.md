# fuel-price-pipeline

[🇬🇧 English](README.md) | 🇧🇷 Português

[![tests](https://github.com/jordavid04/fuel-price-pipeline/actions/workflows/tests.yml/badge.svg)](https://github.com/jordavid04/fuel-price-pipeline/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/Python-3.x-3776AB?logo=python&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-previs%C3%A3o-F7931E?logo=scikitlearn&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-green)

Um pipeline de dados que construí do zero, passo a passo, para aprender
engenharia de dados. Ele pega a pesquisa pública de preços de combustíveis da
ANP (gasolina, gasolina aditivada e etanol, de 2023 a 2026), carrega **2,3
milhões de linhas** no PostgreSQL, verifica a qualidade, prevê o preço da
gasolina da próxima semana e serve um dashboard interativo que responde
perguntas como *"vale a pena abastecer com etanol no meu estado esta semana?"*.

**[Abrir o dashboard ao vivo](https://jordavid04.github.io/fuel-price-pipeline/dashboard/)**

![Dashboard](docs/dashboard-pt.png)

## Destaques

- **2,3 milhões de linhas** de 48 arquivos (2023 a 2026), carregadas e validadas no PostgreSQL
- **Um comando roda tudo**: `python src/run_pipeline.py` busca dados novos, carrega, treina o modelo de novo, avalia as previsões antigas e atualiza o dashboard
- **Seguro para rodar de novo**: cada arquivo tem um hash, então nada é carregado duas vezes
- **Qualidade de dados embutida**: regras de validação e uma tabela de quarentena que guarda o motivo de cada linha rejeitada
- **Previsão com um baseline honesto**: validação walk-forward contra "igual à semana passada". O melhor modelo ganha por apenas 5%, e o dashboard diz isso
- **As previsões são avaliadas quando a semana real chega**, então o modelo tem um histórico ao vivo
- **24 testes automatizados** rodam no GitHub Actions a cada push
- **Problema de desempenho medido e corrigido**: o tempo de carga deixou de crescer a cada arquivo e ficou estável
- **Dashboard interativo** em português e inglês, sem bibliotecas, com painel de saúde do pipeline e alertas de variações incomuns de preço
- **Atualização semanal automática** com GitHub Actions: dados novos, modelo retreinado, dashboard atualizado

## Por que fiz isso

Quero migrar para engenharia de dados. Eu entendia a teoria (camadas,
idempotência, qualidade de dados), mas queria construir sozinho e ver onde as
coisas quebram. Escrevi o código passo a passo e usei um assistente de IA para
explicar conceitos, revisar meu trabalho e me destravar. Cada decisão abaixo é
algo que sei explicar.

## O pipeline em números

![Saúde do pipeline](docs/pipeline-health-pt.png)

| | |
|---|---|
| Linhas carregadas (bronze) | 2.367.580 |
| Linhas limpas (silver) | 2.350.641 |
| Linhas em quarentena | 16 |
| Arquivos carregados | 48 (47 mensais + o arquivo de 4 semanas) |
| Período | 2023-01-02 a 2026-12-18 |
| Testes automatizados | 24 |

## Como funciona

    Arquivos CSV da ANP ──> bronze (texto cru) ──> silver (tipado, validado) ──> gold (views) ──> dashboard
                                                        │                            │
                                                        └──> quarentena              └──> previsão ──> forecast_log ──> avaliada
                                                             (linhas rejeitadas                                          contra o
                                                              + motivo)                                                  preço real

| Camada | O que guarda | Por quê |
|--------|--------------|---------|
| **Bronze** | As linhas cruas, exatamente como chegam, tudo como texto | Nada é alterado, então a carga nunca falha e eu sempre posso reprocessar |
| **Silver** | Dados limpos com tipos reais (datas, números) | Linhas que quebram uma regra vão para uma tabela de quarentena com o motivo, em vez de se perderem |
| **Gold** | Preço médio semanal por estado e produto, etanol como % da gasolina, série nacional, alertas de variações incomuns, acerto das previsões | Pronto para análise, para o modelo e para o dashboard |

### Decisões de projeto

- **Cargas idempotentes.** `ops.ingestion_log` guarda o hash SHA-256 de cada
  arquivo. Rodar o mesmo arquivo duas vezes não faz nada, então posso rodar o
  backfill inteiro de novo com segurança.
- **Rejeitar só o impossível.** As regras do silver são checagens de validade
  fixas (campos obrigatórios, produto conhecido, CNPJ de 14 dígitos, data real
  e que não seja futura, preço numérico em uma faixa razoável). Não descarto
  linhas por serem estatisticamente incomuns: isso esconderia dados reais.
  Variações incomuns só são sinalizadas, numa view do gold, nunca apagadas.
- **Upsert pela chave de negócio.** Os arquivos da ANP se sobrepõem, então o
  silver atualiza as linhas por CNPJ + produto + data em vez de duplicá-las.
- **Cada linha lembra do seu arquivo.** Cada linha guarda o hash do arquivo de
  onde veio, então reprocessar um arquivo nunca mexe nos outros.
- **Quarentena, não exclusão.** As linhas rejeitadas guardam o motivo, e foi
  assim que achei o bug da regra de preço descrito abaixo.
- **Previsão honesta.** O modelo prevê a variação da próxima semana e é julgado
  com validação walk-forward (treinado de novo toda semana usando só o passado)
  contra a regra ingênua "próxima semana = esta semana". Semanas com menos de
  20 estados ficam fora da série nacional.
- **As previsões são guardadas e avaliadas.** Cada execução salva suas
  previsões em `gold.forecast_log`. Quando a semana real chega,
  `gold.forecast_accuracy` compara o que foi previsto com o que aconteceu. O
  histórico também é salvo em `state/forecast_log.csv`, para sobreviver ao
  banco temporário do job semanal.
- **Sem segredos no código.** As configurações do banco vêm de variáveis de
  ambiente (`.env`, que o git ignora).

## O dashboard

HTML e JavaScript puros, sem bibliotecas, em português e inglês. Ele lê
`dashboard/data.js` e `dashboard/forecast.js`, que o pipeline exporta. Mostra
até quando vão os dados e quando o pipeline rodou pela última vez.

- Saúde do pipeline: volumes, quarentena por motivo, tempos de carga.
- Preço médio por semana, para todos os estados ou um só, com tooltips.
- Previsão da gasolina para a próxima semana, com os modelos comparados ao baseline e o histórico ao vivo.
- Variações semanais incomuns de preço por estado (z-score robusto de 4 ou mais).
- "Vale a pena o etanol?" ao longo do tempo, com limite ajustável. A regra dos
  70% depende do carro, então é um controle deslizante e não uma constante.
- Etanol como % da gasolina por estado, para qualquer semana escolhida.

## Descobertas nos dados

- O arquivo tem 16 colunas, usa `;` como separador, vírgula decimal nos
  preços, datas como `dd/mm/yyyy`, um BOM escondido no começo e fim de linha
  CRLF.
- Uma coluna (preço de compra) vem vazia em todas as linhas, então eu a
  descarto no silver.
- Os nomes dos arquivos da ANP não são consistentes: mudaram várias vezes, um
  tem erro de digitação e um não tem extensão. O pipeline monta nomes limpos e
  tenta todos os estilos de nome conhecidos para um mês novo.
- A gasolina foi de cerca de R$ 5,2 a R$ 6,6 no período, em degraus
  repentinos e não numa subida suave. Próxima pergunta: os degraus são mudanças
  reais de preço? (Pretendo verificar com uma amostra pareada dos mesmos
  postos.)
- **Os arquivos da fonte podem mudar depois de baixados.** A primeira cópia que
  baixei do arquivo de agosto de 2023 da ANP terminava em 16 de agosto, sem
  linhas do dia 17 ao 31 (conferi no CSV original, então não era um problema da
  carga). A cópia que o job semanal baixou depois está completa. Como cada
  arquivo tem um hash, um arquivo alterado é detectado e carregado de novo. O
  dashboard também deixa de fora das médias nacionais as semanas com poucos
  estados, então uma lacuna assim nunca aparece como uma queda falsa de preço.
- **Prever a gasolina semanal é difícil de melhorar.** Nas últimas 52 semanas,
  o melhor modelo (regressão Ridge) teve erro médio de R$ 0,0214 por litro,
  contra R$ 0,0226 de "igual à semana passada": só 5% melhor, o que pode ser
  sorte. A média móvel de 4 semanas foi muito pior (+114%) e o gradient
  boosting também foi pior (+32%). O RMSE é quase o dobro do erro médio, então
  a maior parte do erro vem de poucas semanas com saltos grandes de preço.
  Esses saltos dependem do que o modelo não enxerga (política de preços das
  refinarias, impostos, câmbio).
- Se o etanol "vale a pena" muda bastante com o limite escolhido, por isso o
  dashboard deixa você movê-lo.

## Desafios e como resolvi

| Desafio | Como resolvi | Resultado |
|---------|--------------|-----------|
| Carregar o mesmo arquivo duas vezes dobrava as linhas | Guardei o hash SHA-256 de cada arquivo em `ops.ingestion_log` e confiro antes de carregar | Reexecuções seguras: dá para recarregar todo o histórico sem duplicar |
| Arquivos com o mesmo nome mas conteúdo diferente misturavam linhas antigas e novas no silver | Cada linha guarda o hash do seu arquivo, e o silver é construído só a partir do arquivo que está sendo carregado | Reprocessar um arquivo nunca mexe nos outros |
| Uma regra de preço rígida demais mandou 1.181 preços válidos (como `6`, ou seja R$ 6,00) para a quarentena | A tabela de quarentena mostrou o padrão. Relaxei a regra e movi as linhas com um script pontual (`sql/010`) | 1.181 linhas recuperadas, nenhuma perdida. Bom exemplo de por que quarentena vale mais que excluir. Um teste agora protege esse caso |
| O tempo de carga crescia a cada arquivo (16 s no arquivo 2, 26 s no arquivo 5) | Descobri que a checagem de duplicatas varria a tabela bronze inteira. Limitei ao arquivo atual e criei um índice | Estável em cerca de 15 a 23 s por arquivo (com download). Os últimos 40 arquivos carregaram em 11,6 minutos |
| Os arquivos da ANP têm nomes inconsistentes e peculiaridades (BOM, CRLF, vírgula decimal) | Leitura com a codificação certa, nomes limpos montados a partir da URL e tentativa de todos os estilos de nome conhecidos para meses novos | 47 arquivos baixados e carregados com um comando |
| Médias podem enganar quando poucos estados reportam numa semana | O dashboard e o modelo deixam de fora dos números nacionais as semanas com menos de 20 estados | Gráficos honestos e um modelo que não treina em semanas frágeis |
| Um arquivo da fonte mudou depois de eu baixá-lo (minha cópia de agosto de 2023 parava no dia 16, a nova está completa) | Cada arquivo tem um hash, então um arquivo alterado é detectado e carregado de novo, e o silver atualiza as linhas pela chave de negócio | O job semanal, que parte de um banco limpo, tem os dados completos. Reverificar arquivos antigos periodicamente está no roadmap |
| O job semanal roda num banco temporário, que apagaria o histórico das previsões | Salvei as previsões em `state/forecast_log.csv`, restaurado no início de cada execução | O histórico ao vivo sobrevive entre execuções |

## Estrutura do projeto

    sql/             schemas, tabelas e views (001 a 009, 011); 010 é uma correção pontual
    src/
      db.py              conexão com o banco a partir de variáveis de ambiente
      init_db.py         cria todo o schema num banco vazio
      load_bronze.py     um arquivo para bronze e silver
      backfill.py        baixa e carrega todos os arquivos de config/sources.txt
      forecast.py        previsão, avaliação walk-forward, log de previsões
      run_pipeline.py    roda tudo: buscar, carregar, prever, exportar
    tests/           24 testes das regras do silver, das views do gold e da previsão
    config/          sources.txt: a lista de URLs dos arquivos da ANP
    scripts/         export_dashboard.sh: exporta o gold + estatísticas para dashboard/data.js
    dashboard/       index.html (EN/PT), data.js, forecast.js
    state/           forecast_log.csv: histórico das previsões
    .github/workflows/   tests.yml (a cada push), weekly-update.yml (toda segunda)
    docs/            capturas de tela
    docker-compose.yml   PostgreSQL 16

## Como rodar

    cp .env.example .env                 # defina PGPASSWORD (a mesma que o docker-compose usa)
    docker compose up -d
    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt

    python src/init_db.py                # cria schemas, tabelas e views
    python src/run_pipeline.py           # a primeira execução carrega todo o histórico (cerca de 15 min),
                                         # as seguintes buscam só o que é novo
    python -m http.server 8000 --directory dashboard

    pip install -r requirements-dev.txt
    pytest -q                            # roda contra um banco de teste descartável

Abra http://localhost:8000.

## Roadmap

- [x] Carregar o histórico a partir de 2023
- [x] Dashboard HTML interativo (EN/PT)
- [x] Modelo de previsão com scikit-learn, comparado a um baseline ingênuo
- [x] Sinalizar anomalias de preço por estado, produto e semana (sinalizar, não apagar)
- [x] Testes automatizados das regras do silver e da previsão
- [x] Agendar as execuções (GitHub Actions, semanal)
- [x] Mover a senha do banco para variáveis de ambiente
- [ ] Reescrever a etapa bronze para silver em PySpark e comparar a velocidade
- [ ] Verificar se os degraus do preço da gasolina são reais, com uma amostra pareada de postos
- [ ] Incluir variáveis externas na previsão (preço do petróleo, câmbio)
- [ ] Reverificar arquivos mensais antigos em busca de versões republicadas (hoje só os dois últimos meses e o arquivo de 4 semanas são atualizados)
- [ ] Arquivos antigos da ANP (antes de 2023), que podem ter outro layout

## Dados

Fonte: ANP, Levantamento de Preços de Combustíveis (LPC), dados abertos da
"Série Histórica de Preços de Combustíveis", no nível do posto. Pesquisa
semanal feita por empresa contratada pela ANP.
https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/serie-historica-de-precos-de-combustiveis
