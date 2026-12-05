-- 0005: company scoping (docs/API_CONTRACT.md). A company owns sites and supplier relationships; every
-- /api/companies/{company_id}/... route resolves the company from this table.
-- Seed: biscuitpilot/master/companies.csv and master/sites.csv (`bp load-eurostat`).
CREATE TABLE IF NOT EXISTS {DB}.companies (
    company_id String, name String, country String, sector String DEFAULT '', description String DEFAULT ''
) ENGINE = ReplacingMergeTree ORDER BY company_id;

ALTER TABLE {DB}.sites ADD COLUMN IF NOT EXISTS company_id String DEFAULT '';
ALTER TABLE {DB}.suppliers ADD COLUMN IF NOT EXISTS company_id String DEFAULT '';
