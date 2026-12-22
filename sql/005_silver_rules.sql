-- Returns the date, or NULL when the text is not a real dd/mm/yyyy date.
CREATE OR REPLACE FUNCTION silver.try_date(t TEXT) RETURNS DATE AS $$
BEGIN
    RETURN to_date(t, 'DD/MM/YYYY');
EXCEPTION WHEN others THEN
    RETURN NULL;
END;
$$ LANGUAGE plpgsql IMMUTABLE;

-- Every bronze row with parsed values and the first rule it breaks (NULL = valid).
CREATE OR REPLACE VIEW silver.v_bronze_checked AS
WITH parsed AS (
    SELECT
        b.*,
        regexp_replace(coalesce(b.cnpj_da_revenda, ''), '\D', '', 'g') AS cnpj_digits,
        upper(trim(b.produto))                                         AS produto_clean,
        silver.try_date(trim(b.data_da_coleta))                        AS data_parsed,
        CASE WHEN trim(b.valor_de_venda) ~ '^\d+(,\d+)?$'
             THEN replace(trim(b.valor_de_venda), ',', '.')::numeric END AS preco_parsed
    FROM bronze.precos_combustiveis b
),
checked AS (
    SELECT
        p.*,
        CASE
            WHEN nullif(trim(p.estado_sigla), '') IS NULL
              OR nullif(trim(p.regiao_sigla), '') IS NULL
              OR nullif(trim(p.municipio), '')    IS NULL
              OR nullif(trim(p.revenda), '')      IS NULL
              OR nullif(p.produto_clean, '')      IS NULL            THEN 'missing_required'
            WHEN p.produto_clean NOT IN ('GASOLINA', 'GASOLINA ADITIVADA', 'ETANOL')
                                                                     THEN 'unknown_product'
            WHEN length(p.cnpj_digits) <> 14                         THEN 'invalid_cnpj'
            WHEN p.data_parsed IS NULL                               THEN 'invalid_date'
            WHEN p.data_parsed > current_date                        THEN 'future_date'
            WHEN p.preco_parsed IS NULL                              THEN 'invalid_price'
            WHEN p.produto_clean = 'ETANOL'  AND p.preco_parsed NOT BETWEEN 2 AND 10 THEN 'price_out_of_range'
            WHEN p.produto_clean <> 'ETANOL' AND p.preco_parsed NOT BETWEEN 3 AND 12 THEN 'price_out_of_range'
        END AS reject_reason
    FROM parsed p
)
SELECT
    c.*,
    CASE WHEN c.reject_reason IS NULL
         THEN row_number() OVER (PARTITION BY c.file_sha256, c.cnpj_digits, c.produto_clean, c.data_parsed
                                 ORDER BY c.loaded_at DESC, c.source_file)
    END AS dup_rank
FROM checked c;