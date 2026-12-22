# fuel-price-pipeline

[🇬🇧 English](README.md) | 🇧🇷 Português

Um projeto de aprendizado em que construo um pipeline de dados do zero, passo
a passo. Ele pega a pesquisa pública de preços de combustíveis da ANP, carrega
no PostgreSQL, valida a qualidade dos dados e responde perguntas como "qual
estado tem a gasolina mais cara nesta semana?".

## Por que construí

Quero atuar com engenharia de dados. Eu entendia a teoria (camadas,
idempotência, qualidade de dados), mas queria construir com as minhas próprias
mãos e ver onde as coisas quebram. Escrevi o código passo a passo e usei um
assistente de IA para explicar conceitos e revisar o meu trabalho.

## Como funciona

A ANP publica a pesquisa em arquivos CSV. O pipeline leva os dados por três
camadas:

1. **Bronze**: as linhas brutas, exatamente como chegam, todas em texto.
   Nada é alterado aqui, então a carga nunca falha e posso sempre reprocessar.
2. **Silver**: dados limpos com tipos reais (datas, números). Linhas que
   quebram uma regra vão para uma tabela de quarentena com o motivo, em vez
   de serem perdidas.
3. **Gold**: preço médio semanal por estado e produto, pronto para análise.

Uma tabela de log (`ops.ingestion_log`) guarda o hash de cada arquivo
carregado, então rodar o mesmo arquivo duas vezes não faz nada.

## O que aprendi com os dados

- O arquivo tem 16 colunas, usa `;` como separador, vírgula decimal nos
  preços, datas em `dd/mm/aaaa` e um BOM invisível no início do arquivo.
- Uma coluna (preço de compra) vem vazia em todas as linhas, então descarto
  ela na silver.
- O arquivo da ANP cobre as últimas 4 semanas e se sobrepõe ao próximo, então
  a silver atualiza as linhas pela chave de negócio (CNPJ + produto + data) em
  vez de duplicá-las.

## Erros que me ensinaram algo

- Carregar o mesmo arquivo duas vezes dobrou as minhas linhas. Por isso criei
  o log com o hash do arquivo.
- Recarregar um arquivo com o mesmo nome misturou linhas antigas e novas ao
  montar a silver. Por isso cada linha agora carrega o hash do arquivo de
  onde veio.

## Como rodar

    docker compose up -d
    pip install -r requirements.txt
    # rode os arquivos SQL de sql/ em ordem (001 a 007)
    python src/load_bronze.py data/raw/<arquivo>.csv

## Próximos passos

- [ ] Sinalizar anomalias de preço por estado, produto e semana (sinalizar, não apagar)
- [ ] Carregar o histórico completo
- [ ] Reescrever a etapa bronze para silver em PySpark e comparar a velocidade
- [ ] Modelo de previsão com scikit-learn
- [ ] Um dashboard HTML simples
- [ ] Agendar as execuções