-- One-off: rows rejected only because the price had no decimals ("6" instead of "6,00").
-- The rule now accepts them, so move them from quarantine to silver.
BEGIN;
INSERT INTO silver.precos_combustiveis (
    regiao_sigla, estado_sigla, municipio, revenda, cnpj_da_revenda, nome_da_rua,
    numero_rua, complemento, bairro, cep, produto, data_da_coleta, valor_de_venda,
    unidade_de_medida, bandeira, source_file)
SELECT trim(regiao_sigla), trim(estado_sigla), trim(municipio), trim(revenda),
       cnpj_digits, nullif(trim(nome_da_rua), ''), nullif(trim(numero_rua), ''),
       nullif(trim(complemento), ''), nullif(trim(bairro), ''), nullif(trim(cep), ''),
       produto_clean, data_parsed, preco_parsed, nullif(trim(unidade_de_medida), ''),
       nullif(trim(bandeira), ''), source_file
FROM silver.v_bronze_checked
WHERE file_sha256 IN (SELECT DISTINCT file_sha256 FROM silver.rejected_rows
                      WHERE reject_reason = 'invalid_price')
  AND trim(valor_de_venda) ~ '^\d+$'
  AND reject_reason IS NULL AND dup_rank = 1
ON CONFLICT (cnpj_da_revenda, produto, data_da_coleta) DO NOTHING;

-- integer prices that are still impossible keep a precise reason
UPDATE silver.rejected_rows SET reject_reason = 'price_out_of_range'
WHERE reject_reason = 'invalid_price' AND trim(valor_de_venda) ~ '^\d+$'
  AND CASE WHEN upper(trim(produto)) = 'ETANOL'
           THEN trim(valor_de_venda)::numeric NOT BETWEEN 2 AND 10
           ELSE trim(valor_de_venda)::numeric NOT BETWEEN 3 AND 12 END;

-- the rest are valid now and were inserted above
DELETE FROM silver.rejected_rows
WHERE reject_reason = 'invalid_price' AND trim(valor_de_venda) ~ '^\d+$';
COMMIT;
