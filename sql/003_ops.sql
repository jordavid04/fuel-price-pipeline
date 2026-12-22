CREATE TABLE IF NOT EXISTS ops.ingestion_log (
    id           INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_file  TEXT NOT NULL,
    file_sha256  TEXT NOT NULL UNIQUE,
    rows_loaded  INT,
    loaded_at    TIMESTAMP DEFAULT now(),
    status       TEXT NOT NULL
);