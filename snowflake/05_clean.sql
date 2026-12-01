-- =============================================================================
-- 05_clean.sql: typed, de-duplicated and standardised views of the raw data
--
--   CLEAN.DISTRICT_NAME_MAP   every known spelling of a district -> its code
--   13 views                  one per raw table, same names, proper types
--
-- What the views fix:
--   duplicates         a record delivered twice: one copy kept
--   dates              sales orders mix 2026-03-14 and 14/03/2026
--   amounts            text with commas, such as "3,000.00", read as 3000.00
--   districts          COLOMBO, colombo, ' Colombo ', Colmbo -> CMB
--   account managers   missing on an order -> the customer's account manager
-- What they keep but flag, so reports can decide:
--   PAYMENTS.IS_BAD_AMOUNT               zero, negative or unreadable amount
--   PAYMENTS.IS_LATE_ARRIVING            delivered in a later month's file
--   SUPPORT_TICKETS.IS_ORPHAN_CUSTOMER   customer ID not found in CUSTOMERS
--
-- Views, not tables: they always reflect the latest raw load, need no refresh
-- step and store nothing. Every view keeps _SOURCE_FILE and _FILE_ROW, so each
-- clean row can be traced to its raw line. TRY_ functions return NULL instead
-- of failing; 06_dq_checks.sql counts any value lost that way.
--
-- Run in a Snowsight SQL file as TELCO_DEV with Run all (Ctrl+Shift+Enter).
-- Safe to re-run: everything here is derived from RAW and replaced.
-- =============================================================================

USE ROLE TELCO_DEV;
USE WAREHOUSE TELCO_WH;
USE SCHEMA TELCO_DB.CLEAN;


-- 1. District name map --------------------------------------------------------
-- Official names come from the reference file. The misspellings were found by
-- profiling the customer files; 06_dq_checks.sql reports any new spelling.
-- Keys are trimmed and upper case, so case and stray spaces need no entries.
CREATE OR REPLACE TABLE DISTRICT_NAME_MAP
    COMMENT = 'Every known spelling of a district (trimmed, upper case) mapped to its district code'
AS
SELECT UPPER(TRIM(DISTRICT_NAME)) AS NAME_KEY,
       DISTRICT_CODE,
       'OFFICIAL'                 AS SOURCE
FROM RAW.GEOGRAPHY
UNION ALL
SELECT UPPER(m.misspelling), g.DISTRICT_CODE, 'MISSPELLING'
FROM (VALUES
        ('Anuradapura', 'Anuradhapura'),
        ('Batticalo',   'Batticaloa'),
        ('Colmbo',      'Colombo'),
        ('Gale',        'Galle'),
        ('Gampha',      'Gampaha'),
        ('Jafna',       'Jaffna'),
        ('Kaluthara',   'Kalutara'),
        ('Kandi',       'Kandy'),
        ('Kurunagala',  'Kurunegala'),
        ('Mathara',     'Matara'),
        ('Nuwaraeliya', 'Nuwara Eliya'),
        ('Rathnapura',  'Ratnapura'),
        ('Trincomali',  'Trincomalee')
     ) AS m (misspelling, official_name)
JOIN RAW.GEOGRAPHY g
  ON g.DISTRICT_NAME = m.official_name;


-- 2. Reference views ----------------------------------------------------------
-- Every view keeps one row per key. If a record arrives more than once, the
-- copy from the latest file wins (the last one, within a file): a corrected
-- record sent later replaces the old one, and exact copies make no difference.

CREATE OR REPLACE VIEW GEOGRAPHY
    COMMENT = 'Districts and provinces'
AS
SELECT DISTRICT_CODE, DISTRICT_NAME, PROVINCE_CODE, PROVINCE_NAME,
       _SOURCE_FILE, _FILE_ROW
FROM RAW.GEOGRAPHY
QUALIFY ROW_NUMBER() OVER (PARTITION BY DISTRICT_CODE ORDER BY _SOURCE_FILE DESC, _FILE_ROW DESC) = 1;

CREATE OR REPLACE VIEW CHANNEL_PARTNERS
    COMMENT = 'Channel partners; END_DATE is set once a partner stops selling'
AS
SELECT PARTNER_ID, PARTNER_NAME, DISTRICT_CODE,
       TRY_TO_DATE(START_DATE, 'YYYY-MM-DD') AS START_DATE,
       TRY_TO_DATE(END_DATE, 'YYYY-MM-DD')   AS END_DATE,
       _SOURCE_FILE, _FILE_ROW
FROM RAW.CHANNEL_PARTNERS
QUALIFY ROW_NUMBER() OVER (PARTITION BY PARTNER_ID ORDER BY _SOURCE_FILE DESC, _FILE_ROW DESC) = 1;

CREATE OR REPLACE VIEW ACCOUNT_MANAGERS
    COMMENT = 'Account managers and the partner each works for'
AS
SELECT ACCOUNT_MANAGER_ID, ACCOUNT_MANAGER_NAME, PARTNER_ID,
       TRY_TO_DATE(HIRE_DATE, 'YYYY-MM-DD') AS HIRE_DATE,
       _SOURCE_FILE, _FILE_ROW
FROM RAW.ACCOUNT_MANAGERS
QUALIFY ROW_NUMBER() OVER (PARTITION BY ACCOUNT_MANAGER_ID ORDER BY _SOURCE_FILE DESC, _FILE_ROW DESC) = 1;

CREATE OR REPLACE VIEW PRODUCTS
    COMMENT = 'Product catalogue with monthly fee ranges (LKR)'
AS
SELECT PRODUCT_CODE, PRODUCT_NAME, PRODUCT_CATEGORY, BILLING_UNIT,
       TRY_TO_NUMBER(MIN_MONTHLY_FEE, 12, 2) AS MIN_MONTHLY_FEE,
       TRY_TO_NUMBER(MAX_MONTHLY_FEE, 12, 2) AS MAX_MONTHLY_FEE,
       _SOURCE_FILE, _FILE_ROW
FROM RAW.PRODUCTS
QUALIFY ROW_NUMBER() OVER (PARTITION BY PRODUCT_CODE ORDER BY _SOURCE_FILE DESC, _FILE_ROW DESC) = 1;

CREATE OR REPLACE VIEW CAMPAIGNS
    COMMENT = 'Marketing campaigns; DISCOUNT_PCT is a percentage, e.g. 20 = 20% off'
AS
SELECT CAMPAIGN_ID, CAMPAIGN_NAME, PRODUCT_CODE,
       TRY_TO_DATE(START_DATE, 'YYYY-MM-DD') AS START_DATE,
       TRY_TO_DATE(END_DATE, 'YYYY-MM-DD')   AS END_DATE,
       TRY_TO_NUMBER(DISCOUNT_PCT, 5, 2)     AS DISCOUNT_PCT,
       OFFER_DESCRIPTION,
       _SOURCE_FILE, _FILE_ROW
FROM RAW.CAMPAIGNS
QUALIFY ROW_NUMBER() OVER (PARTITION BY CAMPAIGN_ID ORDER BY _SOURCE_FILE DESC, _FILE_ROW DESC) = 1;


-- 3. Monthly views ------------------------------------------------------------

CREATE OR REPLACE VIEW CUSTOMERS
    COMMENT = 'Business customers; district mapped to its code, original spelling kept'
AS
SELECT c.CUSTOMER_ID, c.CUSTOMER_NAME, c.SEGMENT, c.INDUSTRY,
       m.DISTRICT_CODE,                         -- NULL if the spelling is not in the map
       c.DISTRICT AS DISTRICT_AS_DELIVERED,
       c.ACCOUNT_MANAGER_ID,
       TRY_TO_DATE(c.CUSTOMER_SINCE, 'YYYY-MM-DD') AS CUSTOMER_SINCE,
       c._SOURCE_FILE, c._FILE_ROW
FROM RAW.CUSTOMERS c
LEFT JOIN DISTRICT_NAME_MAP m
       ON m.NAME_KEY = UPPER(TRIM(c.DISTRICT))
QUALIFY ROW_NUMBER() OVER (PARTITION BY c.CUSTOMER_ID ORDER BY c._SOURCE_FILE DESC, c._FILE_ROW DESC) = 1;

CREATE OR REPLACE VIEW SUBSCRIPTIONS
    COMMENT = 'Subscriptions: product, start date, contract length, fee and quantity'
AS
SELECT SUBSCRIPTION_ID, CUSTOMER_ID, PRODUCT_CODE,
       TRY_TO_DATE(START_DATE, 'YYYY-MM-DD') AS START_DATE,
       TRY_TO_NUMBER(CONTRACT_MONTHS)        AS CONTRACT_MONTHS,
       TRY_TO_NUMBER(MONTHLY_FEE, 12, 2)     AS MONTHLY_FEE,
       TRY_TO_NUMBER(QUANTITY)               AS QUANTITY,
       _SOURCE_FILE, _FILE_ROW
FROM RAW.SUBSCRIPTIONS
QUALIFY ROW_NUMBER() OVER (PARTITION BY SUBSCRIPTION_ID ORDER BY _SOURCE_FILE DESC, _FILE_ROW DESC) = 1;

CREATE OR REPLACE VIEW SALES_ORDERS
    COMMENT = 'Sales orders; both date formats read; missing account managers filled from the customer'
AS
WITH orders AS (
    SELECT *
    FROM RAW.SALES_ORDERS
    QUALIFY ROW_NUMBER() OVER (PARTITION BY ORDER_ID ORDER BY _SOURCE_FILE DESC, _FILE_ROW DESC) = 1
)
SELECT o.ORDER_ID,
       -- Most dates are ISO; some come day-first from another source system
       COALESCE(TRY_TO_DATE(o.ORDER_DATE, 'YYYY-MM-DD'),
                TRY_TO_DATE(o.ORDER_DATE, 'DD/MM/YYYY'))         AS ORDER_DATE,
       o.CUSTOMER_ID,
       COALESCE(o.ACCOUNT_MANAGER_ID, c.ACCOUNT_MANAGER_ID)      AS ACCOUNT_MANAGER_ID,
       CASE WHEN o.ACCOUNT_MANAGER_ID IS NOT NULL THEN 'ORDER'
            WHEN c.ACCOUNT_MANAGER_ID IS NOT NULL THEN 'CUSTOMER'
       END                                                       AS ACCOUNT_MANAGER_SOURCE,
       o.PRODUCT_CODE, o.ORDER_TYPE, o.SUBSCRIPTION_ID, o.REPLACES_SUBSCRIPTION_ID,
       TRY_TO_NUMBER(o.CONTRACT_MONTHS)                          AS CONTRACT_MONTHS,
       TRY_TO_NUMBER(o.MONTHLY_FEE, 12, 2)                       AS MONTHLY_FEE,
       TRY_TO_NUMBER(o.QUANTITY)                                 AS QUANTITY,
       o.CAMPAIGN_ID,
       o._SOURCE_FILE, o._FILE_ROW
FROM orders o
LEFT JOIN CUSTOMERS c
       ON c.CUSTOMER_ID = o.CUSTOMER_ID;

CREATE OR REPLACE VIEW TARGETS
    COMMENT = 'Monthly targets per account manager and product: units and monthly recurring revenue'
AS
SELECT TRY_TO_DATE(TARGET_MONTH, 'YYYY-MM-DD') AS TARGET_MONTH,
       ACCOUNT_MANAGER_ID, PRODUCT_CODE,
       TRY_TO_NUMBER(TARGET_UNITS)             AS TARGET_UNITS,
       TRY_TO_NUMBER(TARGET_MRR, 12, 2)        AS TARGET_MRR,
       _SOURCE_FILE, _FILE_ROW
FROM RAW.TARGETS
QUALIFY ROW_NUMBER() OVER (PARTITION BY TARGET_MONTH, ACCOUNT_MANAGER_ID, PRODUCT_CODE
                           ORDER BY _SOURCE_FILE DESC, _FILE_ROW DESC) = 1;

CREATE OR REPLACE VIEW INVOICES
    COMMENT = 'Monthly invoices, billed on the 1st and due 30 days later'
AS
SELECT INVOICE_ID, SUBSCRIPTION_ID, CUSTOMER_ID, PRODUCT_CODE,
       TRY_TO_DATE(INVOICE_DATE, 'YYYY-MM-DD') AS INVOICE_DATE,
       TRY_TO_DATE(DUE_DATE, 'YYYY-MM-DD')     AS DUE_DATE,
       TRY_TO_NUMBER(AMOUNT, 12, 2)            AS AMOUNT,
       _SOURCE_FILE, _FILE_ROW
FROM RAW.INVOICES
QUALIFY ROW_NUMBER() OVER (PARTITION BY INVOICE_ID ORDER BY _SOURCE_FILE DESC, _FILE_ROW DESC) = 1;

CREATE OR REPLACE VIEW PAYMENTS
    COMMENT = 'Payments; text amounts read as numbers; bad amounts and late deliveries flagged'
AS
WITH payments AS (
    SELECT PAYMENT_ID, INVOICE_ID, CUSTOMER_ID,
           TRY_TO_DATE(PAYMENT_DATE, 'YYYY-MM-DD')             AS PAYMENT_DATE,
           -- "3,000.00" -> 3000.00: drop the thousands separators first
           TRY_TO_NUMBER(REPLACE(AMOUNT, ',', ''), 12, 2)      AS AMOUNT,
           PAYMENT_METHOD,
           _SOURCE_FILE, _FILE_ROW
    FROM RAW.PAYMENTS
    QUALIFY ROW_NUMBER() OVER (PARTITION BY PAYMENT_ID ORDER BY _SOURCE_FILE DESC, _FILE_ROW DESC) = 1
)
SELECT PAYMENT_ID, INVOICE_ID, CUSTOMER_ID, PAYMENT_DATE, AMOUNT, PAYMENT_METHOD,
       -- Kept for audit, but must be left out of collected amounts
       COALESCE(AMOUNT <= 0, TRUE)                                          AS IS_BAD_AMOUNT,
       -- Folder names are YYYY-MM: a later folder than the payment's month means it arrived late
       COALESCE(TO_CHAR(PAYMENT_DATE, 'YYYY-MM') < SPLIT_PART(_SOURCE_FILE, '/', 1), FALSE) AS IS_LATE_ARRIVING,
       _SOURCE_FILE, _FILE_ROW
FROM payments;

CREATE OR REPLACE VIEW DISCONNECTIONS
    COMMENT = 'Subscriptions ended, with the reason given'
AS
SELECT DISCONNECTION_ID, SUBSCRIPTION_ID, CUSTOMER_ID, PRODUCT_CODE,
       TRY_TO_DATE(DISCONNECTION_DATE, 'YYYY-MM-DD') AS DISCONNECTION_DATE,
       REASON,
       _SOURCE_FILE, _FILE_ROW
FROM RAW.DISCONNECTIONS
QUALIFY ROW_NUMBER() OVER (PARTITION BY DISCONNECTION_ID ORDER BY _SOURCE_FILE DESC, _FILE_ROW DESC) = 1;

CREATE OR REPLACE VIEW SUPPORT_TICKETS
    COMMENT = 'Support tickets; tickets for unknown customers flagged, not dropped'
AS
WITH tickets AS (
    SELECT *
    FROM RAW.SUPPORT_TICKETS
    QUALIFY ROW_NUMBER() OVER (PARTITION BY TICKET_ID ORDER BY _SOURCE_FILE DESC, _FILE_ROW DESC) = 1
)
SELECT t.TICKET_ID, t.CUSTOMER_ID, t.SUBSCRIPTION_ID, t.PRODUCT_CODE,
       TRY_TO_DATE(t.OPENED_DATE, 'YYYY-MM-DD')   AS OPENED_DATE,
       t.CATEGORY, t.PRIORITY,
       TRY_TO_DATE(t.RESOLVED_DATE, 'YYYY-MM-DD') AS RESOLVED_DATE,
       c.CUSTOMER_ID IS NULL                      AS IS_ORPHAN_CUSTOMER,
       t._SOURCE_FILE, t._FILE_ROW
FROM tickets t
LEFT JOIN CUSTOMERS c
       ON c.CUSTOMER_ID = t.CUSTOMER_ID;


-- Expected: 13 views
SHOW VIEWS IN SCHEMA TELCO_DB.CLEAN;
