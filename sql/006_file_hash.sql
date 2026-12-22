ALTER TABLE bronze.precos_combustiveis ADD COLUMN IF NOT EXISTS file_sha256 TEXT;
ALTER TABLE silver.rejected_rows       ADD COLUMN IF NOT EXISTS file_sha256 TEXT;
-- the view was built with b.*, so it must be recreated to see the new column
DROP VIEW IF EXISTS silver.v_bronze_checked;