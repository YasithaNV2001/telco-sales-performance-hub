-- =============================================================================
-- 06_dq_checks.sql: data quality checks on the CLEAN views
--
-- Each run appends one row per check to CLEAN.DQ_RESULTS, so runs can be
-- compared after every load. A row says what was checked, how many rows were
-- found, and what the clean views do with them:
--   removed        left out of the clean view (duplicate copies only)
--   parsed         read from an unusual format; value kept
--   standardised   rewritten to the official form
--   filled         missing value taken from a related record
--   flagged        kept as delivered and marked, so reports can exclude it
--   none           should find nothing; any row found needs investigating
--
-- Format checks compare each clean row with its raw line, joined on
-- _SOURCE_FILE and _FILE_ROW.
--
-- Run in a Snowsight SQL file as TELCO_DEV with Run all (Ctrl+Shift+Enter).
-- The last query shows, per table: raw rows - removed rows = clean rows.
-- =============================================================================

USE ROLE TELCO_DEV;
USE WAREHOUSE TELCO_WH;
USE SCHEMA TELCO_DB.CLEAN;

CREATE TABLE IF NOT EXISTS DQ_RESULTS (
    RUN_ID        VARCHAR        NOT NULL,
    RUN_AT        TIMESTAMP_LTZ  NOT NULL,
    TABLE_NAME    VARCHAR        NOT NULL,
    CHECK_NAME    VARCHAR        NOT NULL,
    ROWS_CHECKED  NUMBER         NOT NULL,
    ROWS_FOUND    NUMBER         NOT NULL,
    ACTION        VARCHAR        NOT NULL,
    DETAILS       VARCHAR
) COMMENT = 'Data quality results: one row per check per run';

-- Rows per table: raw, distinct keys in raw, and clean
CREATE OR REPLACE VIEW ROW_COUNTS
    COMMENT = 'Per table: raw rows, distinct keys in raw, clean rows'
AS
WITH raw_counts (table_name, raw_rows, distinct_keys) AS (
              SELECT 'GEOGRAPHY',        COUNT(*), COUNT(DISTINCT DISTRICT_CODE)      FROM RAW.GEOGRAPHY
    UNION ALL SELECT 'CHANNEL_PARTNERS', COUNT(*), COUNT(DISTINCT PARTNER_ID)         FROM RAW.CHANNEL_PARTNERS
    UNION ALL SELECT 'ACCOUNT_MANAGERS', COUNT(*), COUNT(DISTINCT ACCOUNT_MANAGER_ID) FROM RAW.ACCOUNT_MANAGERS
    UNION ALL SELECT 'PRODUCTS',         COUNT(*), COUNT(DISTINCT PRODUCT_CODE)       FROM RAW.PRODUCTS
    UNION ALL SELECT 'CAMPAIGNS',        COUNT(*), COUNT(DISTINCT CAMPAIGN_ID)        FROM RAW.CAMPAIGNS
    UNION ALL SELECT 'CUSTOMERS',        COUNT(*), COUNT(DISTINCT CUSTOMER_ID)        FROM RAW.CUSTOMERS
    UNION ALL SELECT 'SUBSCRIPTIONS',    COUNT(*), COUNT(DISTINCT SUBSCRIPTION_ID)    FROM RAW.SUBSCRIPTIONS
    UNION ALL SELECT 'SALES_ORDERS',     COUNT(*), COUNT(DISTINCT ORDER_ID)           FROM RAW.SALES_ORDERS
    UNION ALL SELECT 'TARGETS',          COUNT(*), COUNT(DISTINCT TARGET_MONTH, ACCOUNT_MANAGER_ID, PRODUCT_CODE) FROM RAW.TARGETS
    UNION ALL SELECT 'INVOICES',         COUNT(*), COUNT(DISTINCT INVOICE_ID)         FROM RAW.INVOICES
    UNION ALL SELECT 'PAYMENTS',         COUNT(*), COUNT(DISTINCT PAYMENT_ID)         FROM RAW.PAYMENTS
    UNION ALL SELECT 'DISCONNECTIONS',   COUNT(*), COUNT(DISTINCT DISCONNECTION_ID)   FROM RAW.DISCONNECTIONS
    UNION ALL SELECT 'SUPPORT_TICKETS',  COUNT(*), COUNT(DISTINCT TICKET_ID)          FROM RAW.SUPPORT_TICKETS
),
clean_counts (table_name, clean_rows) AS (
              SELECT 'GEOGRAPHY',        COUNT(*) FROM GEOGRAPHY
    UNION ALL SELECT 'CHANNEL_PARTNERS', COUNT(*) FROM CHANNEL_PARTNERS
    UNION ALL SELECT 'ACCOUNT_MANAGERS', COUNT(*) FROM ACCOUNT_MANAGERS
    UNION ALL SELECT 'PRODUCTS',         COUNT(*) FROM PRODUCTS
    UNION ALL SELECT 'CAMPAIGNS',        COUNT(*) FROM CAMPAIGNS
    UNION ALL SELECT 'CUSTOMERS',        COUNT(*) FROM CUSTOMERS
    UNION ALL SELECT 'SUBSCRIPTIONS',    COUNT(*) FROM SUBSCRIPTIONS
    UNION ALL SELECT 'SALES_ORDERS',     COUNT(*) FROM SALES_ORDERS
    UNION ALL SELECT 'TARGETS',          COUNT(*) FROM TARGETS
    UNION ALL SELECT 'INVOICES',         COUNT(*) FROM INVOICES
    UNION ALL SELECT 'PAYMENTS',         COUNT(*) FROM PAYMENTS
    UNION ALL SELECT 'DISCONNECTIONS',   COUNT(*) FROM DISCONNECTIONS
    UNION ALL SELECT 'SUPPORT_TICKETS',  COUNT(*) FROM SUPPORT_TICKETS
)
SELECT r.table_name    AS TABLE_NAME,
       r.raw_rows      AS RAW_ROWS,
       r.distinct_keys AS DISTINCT_KEYS,
       c.clean_rows    AS CLEAN_ROWS
FROM raw_counts r
JOIN clean_counts c ON c.table_name = r.table_name;

-- One ID per run; SET needs a subquery for a function that changes on every call
SET run_id = (SELECT UUID_STRING());

INSERT INTO DQ_RESULTS (RUN_ID, RUN_AT, TABLE_NAME, CHECK_NAME, ROWS_CHECKED, ROWS_FOUND, ACTION, DETAILS)
WITH checks (table_name, check_name, rows_checked, rows_found, action, details) AS (

    -- 1. Row counts -------------------------------------------------------------
    -- Extra copies of a key are removed; nothing else may be lost or added.
    SELECT TABLE_NAME, 'duplicate_rows', RAW_ROWS, RAW_ROWS - DISTINCT_KEYS, 'removed',
           'Extra copies of the same key; one copy kept'
    FROM ROW_COUNTS
    UNION ALL
    SELECT TABLE_NAME, 'rows_lost_or_added', CLEAN_ROWS, ABS(RAW_ROWS - (RAW_ROWS - DISTINCT_KEYS) - CLEAN_ROWS), 'none',
           'Clean rows must equal raw rows minus removed duplicates'
    FROM ROW_COUNTS

    -- 2. Duplicates must be exact copies -----------------------------------------
    UNION ALL
    SELECT 'SALES_ORDERS', 'conflicting_duplicates', COUNT(*), COUNT_IF(versions > 1), 'none',
           'Same order ID delivered with different values'
    FROM (SELECT ORDER_ID,
                 COUNT(DISTINCT HASH(ORDER_DATE, CUSTOMER_ID, ACCOUNT_MANAGER_ID, PRODUCT_CODE, ORDER_TYPE,
                                     SUBSCRIPTION_ID, REPLACES_SUBSCRIPTION_ID, CONTRACT_MONTHS,
                                     MONTHLY_FEE, QUANTITY, CAMPAIGN_ID)) AS versions
          FROM RAW.SALES_ORDERS GROUP BY ORDER_ID) AS order_keys
    UNION ALL
    SELECT 'PAYMENTS', 'conflicting_duplicates', COUNT(*), COUNT_IF(versions > 1), 'none',
           'Same payment ID delivered with different values'
    FROM (SELECT PAYMENT_ID,
                 COUNT(DISTINCT HASH(INVOICE_ID, CUSTOMER_ID, PAYMENT_DATE, AMOUNT, PAYMENT_METHOD)) AS versions
          FROM RAW.PAYMENTS GROUP BY PAYMENT_ID) AS payment_keys

    -- 3. Districts ---------------------------------------------------------------
    UNION ALL
    SELECT 'CUSTOMERS', 'district_name_variants', COUNT(*),
           COUNT_IF(c.DISTRICT_AS_DELIVERED <> g.DISTRICT_NAME), 'standardised',
           'case or spaces: '  || COUNT_IF(c.DISTRICT_AS_DELIVERED <> g.DISTRICT_NAME
                                           AND UPPER(TRIM(c.DISTRICT_AS_DELIVERED)) = UPPER(g.DISTRICT_NAME))
           || ', misspelt: '   || COUNT_IF(UPPER(TRIM(c.DISTRICT_AS_DELIVERED)) <> UPPER(g.DISTRICT_NAME))
    FROM CUSTOMERS c
    LEFT JOIN GEOGRAPHY g ON g.DISTRICT_CODE = c.DISTRICT_CODE
    UNION ALL
    SELECT 'CUSTOMERS', 'unmapped_districts', COUNT(*), COUNT_IF(DISTRICT_CODE IS NULL), 'none',
           'Spellings not in DISTRICT_NAME_MAP: '
           || COALESCE(NULLIF(LISTAGG(DISTINCT IFF(DISTRICT_CODE IS NULL, DISTRICT_AS_DELIVERED, NULL), ', '), ''), 'none')
    FROM CUSTOMERS
    UNION ALL
    SELECT 'CUSTOMERS', 'duplicate_map_keys', COUNT(*), COUNT(*) - COUNT(DISTINCT NAME_KEY), 'none',
           'A spelling in DISTRICT_NAME_MAP mapped to more than one district'
    FROM DISTRICT_NAME_MAP

    -- 4. Dates and numbers -------------------------------------------------------
    UNION ALL
    SELECT 'SALES_ORDERS', 'day_first_dates', COUNT(*), COUNT_IF(r.ORDER_DATE LIKE '__/__/____'), 'parsed',
           'Order date written DD/MM/YYYY and read day first'
    FROM SALES_ORDERS c JOIN RAW.SALES_ORDERS r USING (_SOURCE_FILE, _FILE_ROW)
    UNION ALL
    SELECT 'PAYMENTS', 'text_amounts', COUNT(*), COUNT_IF(r.AMOUNT LIKE '%,%'), 'parsed',
           'Amount written with thousands separators, such as 3,000.00'
    FROM PAYMENTS c JOIN RAW.PAYMENTS r USING (_SOURCE_FILE, _FILE_ROW)

    -- A value present in raw but NULL after typing could not be read
    UNION ALL
    SELECT 'CHANNEL_PARTNERS', 'unreadable_values', COUNT(*),
           COUNT_IF((r.START_DATE IS NOT NULL AND c.START_DATE IS NULL) OR (r.END_DATE IS NOT NULL AND c.END_DATE IS NULL)),
           'none', 'start_date, end_date'
    FROM CHANNEL_PARTNERS c JOIN RAW.CHANNEL_PARTNERS r USING (_SOURCE_FILE, _FILE_ROW)
    UNION ALL
    SELECT 'ACCOUNT_MANAGERS', 'unreadable_values', COUNT(*),
           COUNT_IF(r.HIRE_DATE IS NOT NULL AND c.HIRE_DATE IS NULL),
           'none', 'hire_date'
    FROM ACCOUNT_MANAGERS c JOIN RAW.ACCOUNT_MANAGERS r USING (_SOURCE_FILE, _FILE_ROW)
    UNION ALL
    SELECT 'PRODUCTS', 'unreadable_values', COUNT(*),
           COUNT_IF((r.MIN_MONTHLY_FEE IS NOT NULL AND c.MIN_MONTHLY_FEE IS NULL) OR (r.MAX_MONTHLY_FEE IS NOT NULL AND c.MAX_MONTHLY_FEE IS NULL)),
           'none', 'min_monthly_fee, max_monthly_fee'
    FROM PRODUCTS c JOIN RAW.PRODUCTS r USING (_SOURCE_FILE, _FILE_ROW)
    UNION ALL
    SELECT 'CAMPAIGNS', 'unreadable_values', COUNT(*),
           COUNT_IF((r.START_DATE IS NOT NULL AND c.START_DATE IS NULL) OR (r.END_DATE IS NOT NULL AND c.END_DATE IS NULL)
                    OR (r.DISCOUNT_PCT IS NOT NULL AND c.DISCOUNT_PCT IS NULL)),
           'none', 'start_date, end_date, discount_pct'
    FROM CAMPAIGNS c JOIN RAW.CAMPAIGNS r USING (_SOURCE_FILE, _FILE_ROW)
    UNION ALL
    SELECT 'CUSTOMERS', 'unreadable_values', COUNT(*),
           COUNT_IF(r.CUSTOMER_SINCE IS NOT NULL AND c.CUSTOMER_SINCE IS NULL),
           'none', 'customer_since'
    FROM CUSTOMERS c JOIN RAW.CUSTOMERS r USING (_SOURCE_FILE, _FILE_ROW)
    UNION ALL
    SELECT 'SUBSCRIPTIONS', 'unreadable_values', COUNT(*),
           COUNT_IF((r.START_DATE IS NOT NULL AND c.START_DATE IS NULL) OR (r.CONTRACT_MONTHS IS NOT NULL AND c.CONTRACT_MONTHS IS NULL)
                    OR (r.MONTHLY_FEE IS NOT NULL AND c.MONTHLY_FEE IS NULL) OR (r.QUANTITY IS NOT NULL AND c.QUANTITY IS NULL)),
           'none', 'start_date, contract_months, monthly_fee, quantity'
    FROM SUBSCRIPTIONS c JOIN RAW.SUBSCRIPTIONS r USING (_SOURCE_FILE, _FILE_ROW)
    UNION ALL
    SELECT 'SALES_ORDERS', 'unreadable_values', COUNT(*),
           COUNT_IF((r.ORDER_DATE IS NOT NULL AND c.ORDER_DATE IS NULL) OR (r.CONTRACT_MONTHS IS NOT NULL AND c.CONTRACT_MONTHS IS NULL)
                    OR (r.MONTHLY_FEE IS NOT NULL AND c.MONTHLY_FEE IS NULL) OR (r.QUANTITY IS NOT NULL AND c.QUANTITY IS NULL)),
           'none', 'order_date (both formats), contract_months, monthly_fee, quantity'
    FROM SALES_ORDERS c JOIN RAW.SALES_ORDERS r USING (_SOURCE_FILE, _FILE_ROW)
    UNION ALL
    SELECT 'TARGETS', 'unreadable_values', COUNT(*),
           COUNT_IF((r.TARGET_MONTH IS NOT NULL AND c.TARGET_MONTH IS NULL) OR (r.TARGET_UNITS IS NOT NULL AND c.TARGET_UNITS IS NULL)
                    OR (r.TARGET_MRR IS NOT NULL AND c.TARGET_MRR IS NULL)),
           'none', 'target_month, target_units, target_mrr'
    FROM TARGETS c JOIN RAW.TARGETS r USING (_SOURCE_FILE, _FILE_ROW)
    UNION ALL
    SELECT 'INVOICES', 'unreadable_values', COUNT(*),
           COUNT_IF((r.INVOICE_DATE IS NOT NULL AND c.INVOICE_DATE IS NULL) OR (r.DUE_DATE IS NOT NULL AND c.DUE_DATE IS NULL)
                    OR (r.AMOUNT IS NOT NULL AND c.AMOUNT IS NULL)),
           'none', 'invoice_date, due_date, amount'
    FROM INVOICES c JOIN RAW.INVOICES r USING (_SOURCE_FILE, _FILE_ROW)
    UNION ALL
    SELECT 'PAYMENTS', 'unreadable_values', COUNT(*),
           COUNT_IF((r.PAYMENT_DATE IS NOT NULL AND c.PAYMENT_DATE IS NULL) OR (r.AMOUNT IS NOT NULL AND c.AMOUNT IS NULL)),
           'none', 'payment_date, amount (text amounts included)'
    FROM PAYMENTS c JOIN RAW.PAYMENTS r USING (_SOURCE_FILE, _FILE_ROW)
    UNION ALL
    SELECT 'DISCONNECTIONS', 'unreadable_values', COUNT(*),
           COUNT_IF(r.DISCONNECTION_DATE IS NOT NULL AND c.DISCONNECTION_DATE IS NULL),
           'none', 'disconnection_date'
    FROM DISCONNECTIONS c JOIN RAW.DISCONNECTIONS r USING (_SOURCE_FILE, _FILE_ROW)
    UNION ALL
    SELECT 'SUPPORT_TICKETS', 'unreadable_values', COUNT(*),
           COUNT_IF((r.OPENED_DATE IS NOT NULL AND c.OPENED_DATE IS NULL) OR (r.RESOLVED_DATE IS NOT NULL AND c.RESOLVED_DATE IS NULL)),
           'none', 'opened_date, resolved_date'
    FROM SUPPORT_TICKETS c JOIN RAW.SUPPORT_TICKETS r USING (_SOURCE_FILE, _FILE_ROW)

    -- 5. Missing values and bad amounts ------------------------------------------
    UNION ALL
    SELECT 'SALES_ORDERS', 'missing_account_manager', COUNT(*),
           COUNT_IF(ACCOUNT_MANAGER_SOURCE IS DISTINCT FROM 'ORDER'), 'filled',
           'filled from the customer: ' || COUNT_IF(ACCOUNT_MANAGER_SOURCE = 'CUSTOMER')
           || ', still missing: '       || COUNT_IF(ACCOUNT_MANAGER_ID IS NULL)
    FROM SALES_ORDERS
    UNION ALL
    SELECT 'PAYMENTS', 'bad_amounts', COUNT(*), COUNT_IF(IS_BAD_AMOUNT), 'flagged',
           'zero: ' || COUNT_IF(AMOUNT = 0) || ', negative: ' || COUNT_IF(AMOUNT < 0)
           || ', unreadable: ' || COUNT_IF(AMOUNT IS NULL) || '; left out of collections'
    FROM PAYMENTS
    UNION ALL
    SELECT 'INVOICES', 'bad_amounts', COUNT(*), COUNT_IF(COALESCE(AMOUNT <= 0, TRUE)), 'none',
           'Invoice amount zero, negative or missing'
    FROM INVOICES
    UNION ALL
    SELECT 'PAYMENTS', 'late_arriving_rows', COUNT(*), COUNT_IF(IS_LATE_ARRIVING), 'flagged',
           'Delivered in a later month''s file; counted in the month it was paid'
    FROM PAYMENTS

    -- 6. Orphan rows: a code with no matching record -----------------------------
    UNION ALL
    SELECT 'SUPPORT_TICKETS', 'orphan_customer_ids', COUNT(*), COUNT_IF(IS_ORPHAN_CUSTOMER), 'flagged',
           'Customer ID not in CUSTOMERS; ticket kept and flagged'
    FROM SUPPORT_TICKETS
    UNION ALL
    SELECT 'SUPPORT_TICKETS', 'orphan_rows', COUNT(*), COUNT_IF(s.SUBSCRIPTION_ID IS NULL), 'none',
           'subscription'
    FROM SUPPORT_TICKETS t
    LEFT JOIN SUBSCRIPTIONS s ON s.SUBSCRIPTION_ID = t.SUBSCRIPTION_ID
    UNION ALL
    SELECT 'SALES_ORDERS', 'orphan_rows', COUNT(*),
           COUNT_IF(cu.CUSTOMER_ID IS NULL OR p.PRODUCT_CODE IS NULL OR s.SUBSCRIPTION_ID IS NULL
                    OR (o.ACCOUNT_MANAGER_ID IS NOT NULL AND am.ACCOUNT_MANAGER_ID IS NULL)
                    OR (o.REPLACES_SUBSCRIPTION_ID IS NOT NULL AND rs.SUBSCRIPTION_ID IS NULL)
                    OR (o.CAMPAIGN_ID IS NOT NULL AND ca.CAMPAIGN_ID IS NULL)), 'none',
           'customer, account manager, product, subscription, replaced subscription, campaign'
    FROM SALES_ORDERS o
    LEFT JOIN CUSTOMERS cu        ON cu.CUSTOMER_ID = o.CUSTOMER_ID
    LEFT JOIN ACCOUNT_MANAGERS am ON am.ACCOUNT_MANAGER_ID = o.ACCOUNT_MANAGER_ID
    LEFT JOIN PRODUCTS p          ON p.PRODUCT_CODE = o.PRODUCT_CODE
    LEFT JOIN SUBSCRIPTIONS s     ON s.SUBSCRIPTION_ID = o.SUBSCRIPTION_ID
    LEFT JOIN SUBSCRIPTIONS rs    ON rs.SUBSCRIPTION_ID = o.REPLACES_SUBSCRIPTION_ID
    LEFT JOIN CAMPAIGNS ca        ON ca.CAMPAIGN_ID = o.CAMPAIGN_ID
    UNION ALL
    SELECT 'SUBSCRIPTIONS', 'orphan_rows', COUNT(*), COUNT_IF(c.CUSTOMER_ID IS NULL OR p.PRODUCT_CODE IS NULL), 'none',
           'customer, product'
    FROM SUBSCRIPTIONS s
    LEFT JOIN CUSTOMERS c ON c.CUSTOMER_ID = s.CUSTOMER_ID
    LEFT JOIN PRODUCTS p  ON p.PRODUCT_CODE = s.PRODUCT_CODE
    UNION ALL
    SELECT 'INVOICES', 'orphan_rows', COUNT(*), COUNT_IF(s.SUBSCRIPTION_ID IS NULL OR c.CUSTOMER_ID IS NULL), 'none',
           'subscription, customer'
    FROM INVOICES i
    LEFT JOIN SUBSCRIPTIONS s ON s.SUBSCRIPTION_ID = i.SUBSCRIPTION_ID
    LEFT JOIN CUSTOMERS c     ON c.CUSTOMER_ID = i.CUSTOMER_ID
    UNION ALL
    SELECT 'PAYMENTS', 'orphan_rows', COUNT(*), COUNT_IF(i.INVOICE_ID IS NULL OR c.CUSTOMER_ID IS NULL), 'none',
           'invoice, customer'
    FROM PAYMENTS pay
    LEFT JOIN INVOICES i  ON i.INVOICE_ID = pay.INVOICE_ID
    LEFT JOIN CUSTOMERS c ON c.CUSTOMER_ID = pay.CUSTOMER_ID
    UNION ALL
    SELECT 'DISCONNECTIONS', 'orphan_rows', COUNT(*), COUNT_IF(s.SUBSCRIPTION_ID IS NULL OR c.CUSTOMER_ID IS NULL), 'none',
           'subscription, customer'
    FROM DISCONNECTIONS d
    LEFT JOIN SUBSCRIPTIONS s ON s.SUBSCRIPTION_ID = d.SUBSCRIPTION_ID
    LEFT JOIN CUSTOMERS c     ON c.CUSTOMER_ID = d.CUSTOMER_ID
    UNION ALL
    SELECT 'TARGETS', 'orphan_rows', COUNT(*), COUNT_IF(am.ACCOUNT_MANAGER_ID IS NULL OR p.PRODUCT_CODE IS NULL), 'none',
           'account manager, product'
    FROM TARGETS t
    LEFT JOIN ACCOUNT_MANAGERS am ON am.ACCOUNT_MANAGER_ID = t.ACCOUNT_MANAGER_ID
    LEFT JOIN PRODUCTS p          ON p.PRODUCT_CODE = t.PRODUCT_CODE
    UNION ALL
    SELECT 'CUSTOMERS', 'orphan_rows', COUNT(*), COUNT_IF(am.ACCOUNT_MANAGER_ID IS NULL), 'none',
           'account manager'
    FROM CUSTOMERS c
    LEFT JOIN ACCOUNT_MANAGERS am ON am.ACCOUNT_MANAGER_ID = c.ACCOUNT_MANAGER_ID
    UNION ALL
    SELECT 'ACCOUNT_MANAGERS', 'orphan_rows', COUNT(*), COUNT_IF(p.PARTNER_ID IS NULL), 'none',
           'channel partner'
    FROM ACCOUNT_MANAGERS am
    LEFT JOIN CHANNEL_PARTNERS p ON p.PARTNER_ID = am.PARTNER_ID
    UNION ALL
    SELECT 'CHANNEL_PARTNERS', 'orphan_rows', COUNT(*), COUNT_IF(g.DISTRICT_CODE IS NULL), 'none',
           'district'
    FROM CHANNEL_PARTNERS p
    LEFT JOIN GEOGRAPHY g ON g.DISTRICT_CODE = p.DISTRICT_CODE
    UNION ALL
    SELECT 'CAMPAIGNS', 'orphan_rows', COUNT(*), COUNT_IF(p.PRODUCT_CODE IS NULL), 'none',
           'product'
    FROM CAMPAIGNS ca
    LEFT JOIN PRODUCTS p ON p.PRODUCT_CODE = ca.PRODUCT_CODE
)
SELECT $run_id, CURRENT_TIMESTAMP(), table_name, check_name, rows_checked, rows_found, action, details
FROM checks;


-- All checks of this run, with details:
--   SELECT * FROM DQ_RESULTS WHERE RUN_ID = $run_id ORDER BY TABLE_NAME, CHECK_NAME;

-- Summary per table: raw - removed = clean, and whether any check needs a look
SELECT TABLE_NAME,
       MAX(IFF(CHECK_NAME = 'duplicate_rows', ROWS_CHECKED, NULL))           AS raw_rows,
       MAX(IFF(CHECK_NAME = 'duplicate_rows', ROWS_FOUND, NULL))             AS removed_rows,
       MAX(IFF(CHECK_NAME = 'rows_lost_or_added', ROWS_CHECKED, NULL))       AS clean_rows,
       raw_rows - removed_rows - clean_rows                                  AS difference,
       SUM(IFF(ACTION IN ('parsed', 'standardised', 'filled'), ROWS_FOUND, 0)) AS rows_fixed,
       SUM(IFF(ACTION = 'flagged', ROWS_FOUND, 0))                           AS rows_flagged,
       SUM(IFF(ACTION = 'none', ROWS_FOUND, 0))                              AS unexpected_rows,
       IFF(difference = 0 AND unexpected_rows = 0, 'OK', 'CHECK')            AS status
FROM DQ_RESULTS
WHERE RUN_ID = $run_id
GROUP BY TABLE_NAME
ORDER BY TABLE_NAME;
