-- =============================================================================
-- 04_raw_reconcile.sql: do the RAW tables hold exactly what was delivered?
--
-- For every file in the manifest it compares:
--   expected   the row count the manifest gives for the file
--   delivered  whether the file is in @RAW.LANDING
--   loaded     the rows in its RAW table that came from that file
--
-- It reads only Snowflake's own data (manifest, stage listing, tables), so it
-- checks the load independently of the script that did it. Files of a month
-- not delivered yet show as NOT DELIVERED, which is expected, not an error.
--
-- Run in a Snowsight SQL file as TELCO_DEV with Run all (Ctrl+Shift+Enter).
-- The last result should show OK for every table and for ALL TABLES.
-- =============================================================================

USE ROLE TELCO_DEV;
USE WAREHOUSE TELCO_WH;
USE SCHEMA TELCO_DB.RAW;

CREATE OR REPLACE VIEW LOAD_RECONCILIATION
    COMMENT = 'Per manifest file: expected rows, whether it was delivered, rows loaded, status'
AS
WITH latest_manifest AS (
    SELECT DOC
    FROM MANIFEST
    QUALIFY ROW_NUMBER() OVER (ORDER BY _LOADED_AT DESC) = 1
),
expected AS (
    -- One row per file: '2025-01/sales_orders.csv' -> folder 2025-01, table SALES_ORDERS
    SELECT f.KEY                                                   AS file_path,
           SPLIT_PART(f.KEY, '/', 1)                               AS folder,
           UPPER(SPLIT_PART(SPLIT_PART(f.KEY, '/', 2), '.', 1))    AS table_name,
           f.VALUE:rows::NUMBER                                    AS expected_rows
    FROM latest_manifest m,
         LATERAL FLATTEN(INPUT => m.DOC:files) f
),
delivered AS (
    -- Files are staged gzip-compressed, so drop the .gz to match the manifest
    SELECT REGEXP_REPLACE(RELATIVE_PATH, '[.]gz$', '') AS file_path
    FROM DIRECTORY(@LANDING)
),
loaded AS (
              SELECT 'GEOGRAPHY'        AS table_name, _SOURCE_FILE, COUNT(*) AS loaded_rows FROM GEOGRAPHY        GROUP BY _SOURCE_FILE
    UNION ALL SELECT 'CHANNEL_PARTNERS',               _SOURCE_FILE, COUNT(*)                FROM CHANNEL_PARTNERS GROUP BY _SOURCE_FILE
    UNION ALL SELECT 'ACCOUNT_MANAGERS',               _SOURCE_FILE, COUNT(*)                FROM ACCOUNT_MANAGERS GROUP BY _SOURCE_FILE
    UNION ALL SELECT 'PRODUCTS',                       _SOURCE_FILE, COUNT(*)                FROM PRODUCTS         GROUP BY _SOURCE_FILE
    UNION ALL SELECT 'CAMPAIGNS',                      _SOURCE_FILE, COUNT(*)                FROM CAMPAIGNS        GROUP BY _SOURCE_FILE
    UNION ALL SELECT 'CUSTOMERS',                      _SOURCE_FILE, COUNT(*)                FROM CUSTOMERS        GROUP BY _SOURCE_FILE
    UNION ALL SELECT 'SUBSCRIPTIONS',                  _SOURCE_FILE, COUNT(*)                FROM SUBSCRIPTIONS    GROUP BY _SOURCE_FILE
    UNION ALL SELECT 'SALES_ORDERS',                   _SOURCE_FILE, COUNT(*)                FROM SALES_ORDERS     GROUP BY _SOURCE_FILE
    UNION ALL SELECT 'TARGETS',                        _SOURCE_FILE, COUNT(*)                FROM TARGETS          GROUP BY _SOURCE_FILE
    UNION ALL SELECT 'INVOICES',                       _SOURCE_FILE, COUNT(*)                FROM INVOICES         GROUP BY _SOURCE_FILE
    UNION ALL SELECT 'PAYMENTS',                       _SOURCE_FILE, COUNT(*)                FROM PAYMENTS         GROUP BY _SOURCE_FILE
    UNION ALL SELECT 'DISCONNECTIONS',                 _SOURCE_FILE, COUNT(*)                FROM DISCONNECTIONS   GROUP BY _SOURCE_FILE
    UNION ALL SELECT 'SUPPORT_TICKETS',                _SOURCE_FILE, COUNT(*)                FROM SUPPORT_TICKETS  GROUP BY _SOURCE_FILE
),
loaded_by_file AS (
    SELECT table_name, REGEXP_REPLACE(_SOURCE_FILE, '[.]gz$', '') AS file_path, loaded_rows
    FROM loaded
)
-- Full outer join, so rows loaded from a file the manifest doesn't list also show up
SELECT COALESCE(e.table_name, l.table_name)          AS table_name,
       COALESCE(e.folder, SPLIT_PART(l.file_path, '/', 1)) AS folder,
       COALESCE(e.file_path, l.file_path)            AS file_path,
       e.expected_rows,
       d.file_path IS NOT NULL                       AS is_delivered,
       COALESCE(l.loaded_rows, 0)                    AS loaded_rows,
       CASE
           WHEN e.file_path IS NULL                              THEN 'NOT IN MANIFEST'
           WHEN d.file_path IS NULL AND l.file_path IS NULL      THEN 'NOT DELIVERED'
           WHEN COALESCE(l.loaded_rows, 0) = e.expected_rows     THEN 'OK'
           WHEN l.file_path IS NULL                              THEN 'NOT LOADED'
           ELSE 'ROW MISMATCH'
       END                                           AS status
FROM expected e
FULL OUTER JOIN loaded_by_file l ON l.file_path = e.file_path
LEFT JOIN delivered d            ON d.file_path = COALESCE(e.file_path, l.file_path);


-- If a table shows CHECK below, list its problem files with:
--   SELECT * FROM LOAD_RECONCILIATION WHERE status NOT IN ('OK', 'NOT DELIVERED');

-- One row per table, plus a total row from ROLLUP
SELECT IFF(GROUPING(table_name) = 1, 'ALL TABLES', table_name)         AS raw_table,
       COUNT_IF(status <> 'NOT DELIVERED')                              AS files_delivered,
       SUM(IFF(status <> 'NOT DELIVERED', expected_rows, 0))            AS expected_rows,
       SUM(loaded_rows)                                                 AS loaded_rows,
       SUM(loaded_rows) - SUM(IFF(status <> 'NOT DELIVERED', expected_rows, 0)) AS difference,
       COUNT_IF(status = 'NOT DELIVERED')                               AS files_not_delivered,
       IFF(COUNT_IF(status NOT IN ('OK', 'NOT DELIVERED')) = 0, 'OK', 'CHECK') AS status
FROM LOAD_RECONCILIATION
GROUP BY ROLLUP (table_name)
ORDER BY GROUPING(table_name), table_name;
