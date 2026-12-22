# fuel-price-pipeline
 
[🇬🇧 English](README.md) | 🇧🇷 Português
 
![Python](https://img.shields.io/badge/Python-3.x-3776AB?logo=python&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-green)
 
Um projeto de aprendizado em que construo um pipeline de dados do zero, passo
a passo. Ele pega a pesquisa pública de preços de combustíveis da ANP,
carrega no PostgreSQL, verifica a qualidade e responde perguntas como "qual
estado tem a gasolina mais cara esta semana?" e "onde vale a pena abastecer
com etanol?".
 
![Dashboard](docs/dashboard-pt.png)
 
## Por que fiz isso
 
Quero migrar para engenharia de dados. Eu entendia a teoria (camadas,
idempotência, qualidade de dados), mas queria construir sozinho e ver onde as
coisas quebram. Escrevi o código passo a passo e usei um assistente de IA para
explicar conceitos e revisar meu trabalho.
 
## Como funciona
 
A ANP publica a pesquisa em arquivos CSV. O pipeline leva os dados por três
camadas:
 
| Camada | O que guarda | Por quê |
|--------|--------------|---------|
| **Bronze** | As linhas cruas, exatamente como chegam, tudo como texto | Nada é alterado, então a carga nunca falha e eu sempre posso reprocessar |
| **Silver** | Dados limpos com tipos reais (datas, números) | Linhas que quebram uma regra vão para uma tabela de quarentena com o motivo, em vez de se perderem |
| **Gold** | Preço médio semanal por estado e produto, e preço do etanol como % da gasolina | Pronto para análise e para o dashboard |
 
Uma tabela de log (`ops.ingestion_log`) guarda o hash de cada arquivo que
carrego, então rodar o mesmo arquivo duas vezes não faz nada.
 
**Regras da silver.** Uma linha vai para a quarentena se um campo obrigatório
está vazio, o produto é desconhecido, o CNPJ não tem 14 dígitos, a data é
inválida ou futura, ou o preço não é um número ou está fora de uma faixa
razoável (etanol 2 a 10, gasolina 3 a 12). Só rejeito o que é impossível.
Preços apenas incomuns não são apagados, porque isso esconderia dados reais.
 
## O que aprendi com os dados
 
- O arquivo tem 16 colunas, usa `;` como separador, vírgula decimal nos
  preços, datas no formato `dd/mm/yyyy` e um BOM escondido no início.
- Uma coluna (preço de compra) vem vazia em todas as linhas, então eu a
  descarto na silver.
- O arquivo da ANP cobre as últimas 4 semanas e se sobrepõe ao próximo, então
  a silver atualiza as linhas pela chave de negócio (CNPJ + produto + data) em
  vez de duplicá-las.
- Nas últimas semanas que carreguei, o etanol estava abaixo de 70% do preço da
  gasolina em 9 estados (MT, MS, SP, PR, GO, AC, DF, AM e MG).
 
## Erros que me ensinaram algo
 
- Carregar o mesmo arquivo duas vezes dobrou minhas linhas. Por isso criei o
  log com o hash do arquivo.
- Recarregar um arquivo com o mesmo nome misturou linhas antigas e novas ao
  construir a silver. Por isso cada linha agora carrega o hash do arquivo de
  onde veio.
 
## Estrutura do projeto
 
    sql/             schemas e tabelas, rodar em ordem (001 a 008)
    src/             load_bronze.py: lê o CSV, carrega a bronze, monta a silver
    scripts/         export_dashboard.sh: exporta a gold para dashboard/data.js
    dashboard/       index.html (EN/PT), HTML + JS puro, sem bibliotecas
    docker-compose.yml   PostgreSQL 16
 
## Como rodar
 
    docker compose up -d
    pip install -r requirements.txt
    # rode os arquivos SQL de sql/ em ordem (001 a 008)
    python src/load_bronze.py data/raw/<arquivo>.csv
 
Para ver o dashboard:
 
    bash scripts/export_dashboard.sh
    python -m http.server 8000 --directory dashboard
 
Depois abra http://localhost:8000. Tem um botão EN/PT.
 
## Próximos passos
 
- [ ] Sinalizar anomalias de preço por estado, produto e semana (sinalizar, não apagar)
- [ ] Carregar o histórico completo (de 2023 em diante)
- [ ] Reescrever a etapa bronze para silver em PySpark e comparar a velocidade
- [ ] Modelo de previsão com scikit-learn
- [x] Um dashboard HTML simples (EN/PT)
- [ ] Agendar as execuções
- [ ] Mover a senha do banco para variáveis de ambiente
 
## Dados
 
ANP, Série Histórica de Preços de Combustíveis (dados abertos).
 