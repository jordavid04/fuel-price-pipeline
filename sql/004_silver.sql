CREATE TABLE IF NOT EXISTS silver.precos_combustiveis (
    regiao_sigla       TEXT NOT NULL,
    estado_sigla       TEXT NOT NULL,
    municipio          TEXT NOT NULL,
    revenda            TEXT NOT NULL,
    cnpj_da_revenda    TEXT NOT NULL,
    nome_da_rua        TEXT,
    numero_rua         TEXT,
    complemento        TEXT,
    bairro             TEXT,
    cep                TEXT,
    produto            TEXT NOT NULL,
    data_da_coleta     DATE NOT NULL,
    valor_de_venda     NUMERIC(6,3) NOT NULL,
    unidade_de_medida  TEXT,
    bandeira           TEXT,
    source_file        TEXT NOT NULL,
    loaded_at          TIMESTAMP DEFAULT now(),
    PRIMARY KEY (cnpj_da_revenda, produto, data_da_coleta)
);

CREATE TABLE IF NOT EXISTS silver.rejected_rows (
    id               INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    reject_reason    TEXT NOT NULL,
    source_file      TEXT,
    cnpj_da_revenda  TEXT,
    produto          TEXT,
    data_da_coleta   TEXT,
    valor_de_venda   TEXT,
    rejected_at      TIMESTAMP DEFAULT now()
);