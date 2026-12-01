-- =============================================================================
-- 03_raw_objects.sql: landing stage and raw tables
--
--   RAW.CSV_FMT    how the delivered CSV files are read
--   RAW.JSON_FMT   how the dataset manifest is read
--   RAW.LANDING    internal stage: reference/ plus one folder per month
--   13 tables      one per file type, every column stored as text
--   RAW.MANIFEST   the manifest delivered with the files (expected row counts)
--
-- Raw tables keep values exactly as delivered, so nothing is rejected or
-- changed at load time: text amounts such as "3,000.00", day-first dates and
-- misspelt districts all arrive intact, and the CLEAN layer deals with them.
-- Every row also records its source file, its row number in that file and
-- when it was loaded, so any value can be traced back to the delivery.
--
-- Run in a Snowsight SQL file as TELCO_DEV with Run all (Ctrl+Shift+Enter).
-- Safe to re-run: file formats hold no data and are replaced; the stage and
-- tables hold data and are created only if missing, so a re-run never
-- deletes staged files or loaded rows.
-- =============================================================================

USE ROLE TELCO_DEV;
USE WAREHOUSE TELCO_WH;
USE SCHEMA TELCO_DB.RAW;


-- 1. File formats -------------------------------------------------------------
-- COPY with a SELECT list ignores column-count checks, so the loader checks
-- every row's field count before uploading.
CREATE OR REPLACE FILE FORMAT CSV_FMT
    TYPE = CSV
    SKIP_HEADER = 1                       -- the loader checks the header itself
    FIELD_OPTIONALLY_ENCLOSED_BY = '"'    -- values containing commas arrive quoted
    EMPTY_FIELD_AS_NULL = TRUE            -- an empty field means "no value"
    TRIM_SPACE = FALSE                    -- keep values exactly as delivered
    ENCODING = 'UTF8'
    COMMENT = 'Delivered CSV files: comma separated, one header row, UTF-8';

CREATE OR REPLACE FILE FORMAT JSON_FMT
    TYPE = JSON
    COMMENT = 'Dataset manifest delivered with the files';


-- 2. Landing stage ------------------------------------------------------------
-- The directory table lists every staged file, so the reconciliation can tell
-- a file that was never delivered from one that was delivered but not loaded.
CREATE STAGE IF NOT EXISTS LANDING
    DIRECTORY = (ENABLE = TRUE)
    COMMENT = 'Delivered files: reference/ plus one folder per month (YYYY-MM/)';


-- 3. Raw tables ---------------------------------------------------------------
-- Data columns follow the file headers in order; the loader refuses a file
-- whose header differs. Every table ends with the same three audit columns.

-- Reference files (one delivery)
CREATE TABLE IF NOT EXISTS GEOGRAPHY (
    DISTRICT_CODE         VARCHAR,
    DISTRICT_NAME         VARCHAR,
    PROVINCE_CODE         VARCHAR,
    PROVINCE_NAME         VARCHAR,
    _SOURCE_FILE          VARCHAR,
    _FILE_ROW             NUMBER,
    _LOADED_AT            TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
) COMMENT = 'Raw: districts and the provinces they belong to';

CREATE TABLE IF NOT EXISTS CHANNEL_PARTNERS (
    PARTNER_ID            VARCHAR,
    PARTNER_NAME          VARCHAR,
    DISTRICT_CODE         VARCHAR,
    START_DATE            VARCHAR,
    END_DATE              VARCHAR,
    _SOURCE_FILE          VARCHAR,
    _FILE_ROW             NUMBER,
    _LOADED_AT            TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
) COMMENT = 'Raw: channel partners that sell for the company in each district';

CREATE TABLE IF NOT EXISTS ACCOUNT_MANAGERS (
    ACCOUNT_MANAGER_ID    VARCHAR,
    ACCOUNT_MANAGER_NAME  VARCHAR,
    PARTNER_ID            VARCHAR,
    HIRE_DATE             VARCHAR,
    _SOURCE_FILE          VARCHAR,
    _FILE_ROW             NUMBER,
    _LOADED_AT            TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
) COMMENT = 'Raw: account managers and the partner each works for';

CREATE TABLE IF NOT EXISTS PRODUCTS (
    PRODUCT_CODE          VARCHAR,
    PRODUCT_NAME          VARCHAR,
    PRODUCT_CATEGORY      VARCHAR,
    BILLING_UNIT          VARCHAR,
    MIN_MONTHLY_FEE       VARCHAR,
    MAX_MONTHLY_FEE       VARCHAR,
    _SOURCE_FILE          VARCHAR,
    _FILE_ROW             NUMBER,
    _LOADED_AT            TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
) COMMENT = 'Raw: product catalogue with fee ranges';

CREATE TABLE IF NOT EXISTS CAMPAIGNS (
    CAMPAIGN_ID           VARCHAR,
    CAMPAIGN_NAME         VARCHAR,
    PRODUCT_CODE          VARCHAR,
    START_DATE            VARCHAR,
    END_DATE              VARCHAR,
    DISCOUNT_PCT          VARCHAR,
    OFFER_DESCRIPTION     VARCHAR,
    _SOURCE_FILE          VARCHAR,
    _FILE_ROW             NUMBER,
    _LOADED_AT            TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
) COMMENT = 'Raw: marketing campaigns and their discounts';

-- Monthly files (one per month folder)
CREATE TABLE IF NOT EXISTS CUSTOMERS (
    CUSTOMER_ID           VARCHAR,
    CUSTOMER_NAME         VARCHAR,
    SEGMENT               VARCHAR,
    INDUSTRY              VARCHAR,
    DISTRICT              VARCHAR,
    ACCOUNT_MANAGER_ID    VARCHAR,
    CUSTOMER_SINCE        VARCHAR,
    _SOURCE_FILE          VARCHAR,
    _FILE_ROW             NUMBER,
    _LOADED_AT            TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
) COMMENT = 'Raw: business customers, filed by the month they joined';

CREATE TABLE IF NOT EXISTS SUBSCRIPTIONS (
    SUBSCRIPTION_ID       VARCHAR,
    CUSTOMER_ID           VARCHAR,
    PRODUCT_CODE          VARCHAR,
    START_DATE            VARCHAR,
    CONTRACT_MONTHS       VARCHAR,
    MONTHLY_FEE           VARCHAR,
    QUANTITY              VARCHAR,
    _SOURCE_FILE          VARCHAR,
    _FILE_ROW             NUMBER,
    _LOADED_AT            TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
) COMMENT = 'Raw: subscriptions, filed by start month';

CREATE TABLE IF NOT EXISTS SALES_ORDERS (
    ORDER_ID                  VARCHAR,
    ORDER_DATE                VARCHAR,
    CUSTOMER_ID               VARCHAR,
    ACCOUNT_MANAGER_ID        VARCHAR,
    PRODUCT_CODE              VARCHAR,
    ORDER_TYPE                VARCHAR,
    SUBSCRIPTION_ID           VARCHAR,
    REPLACES_SUBSCRIPTION_ID  VARCHAR,
    CONTRACT_MONTHS           VARCHAR,
    MONTHLY_FEE               VARCHAR,
    QUANTITY                  VARCHAR,
    CAMPAIGN_ID               VARCHAR,
    _SOURCE_FILE              VARCHAR,
    _FILE_ROW                 NUMBER,
    _LOADED_AT                TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
) COMMENT = 'Raw: sales orders (new, cross-sell and upgrade)';

CREATE TABLE IF NOT EXISTS TARGETS (
    TARGET_MONTH          VARCHAR,
    ACCOUNT_MANAGER_ID    VARCHAR,
    PRODUCT_CODE          VARCHAR,
    TARGET_UNITS          VARCHAR,
    TARGET_MRR            VARCHAR,
    _SOURCE_FILE          VARCHAR,
    _FILE_ROW             NUMBER,
    _LOADED_AT            TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
) COMMENT = 'Raw: monthly sales targets per account manager and product';

CREATE TABLE IF NOT EXISTS INVOICES (
    INVOICE_ID            VARCHAR,
    SUBSCRIPTION_ID       VARCHAR,
    CUSTOMER_ID           VARCHAR,
    PRODUCT_CODE          VARCHAR,
    INVOICE_DATE          VARCHAR,
    DUE_DATE              VARCHAR,
    AMOUNT                VARCHAR,
    _SOURCE_FILE          VARCHAR,
    _FILE_ROW             NUMBER,
    _LOADED_AT            TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
) COMMENT = 'Raw: monthly invoices, one per live subscription';

CREATE TABLE IF NOT EXISTS PAYMENTS (
    PAYMENT_ID            VARCHAR,
    INVOICE_ID            VARCHAR,
    CUSTOMER_ID           VARCHAR,
    PAYMENT_DATE          VARCHAR,
    AMOUNT                VARCHAR,
    PAYMENT_METHOD        VARCHAR,
    _SOURCE_FILE          VARCHAR,
    _FILE_ROW             NUMBER,
    _LOADED_AT            TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
) COMMENT = 'Raw: payments received against invoices';

CREATE TABLE IF NOT EXISTS DISCONNECTIONS (
    DISCONNECTION_ID      VARCHAR,
    SUBSCRIPTION_ID       VARCHAR,
    CUSTOMER_ID           VARCHAR,
    PRODUCT_CODE          VARCHAR,
    DISCONNECTION_DATE    VARCHAR,
    REASON                VARCHAR,
    _SOURCE_FILE          VARCHAR,
    _FILE_ROW             NUMBER,
    _LOADED_AT            TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
) COMMENT = 'Raw: subscriptions ended, with the reason given';

CREATE TABLE IF NOT EXISTS SUPPORT_TICKETS (
    TICKET_ID             VARCHAR,
    CUSTOMER_ID           VARCHAR,
    SUBSCRIPTION_ID       VARCHAR,
    PRODUCT_CODE          VARCHAR,
    OPENED_DATE           VARCHAR,
    CATEGORY              VARCHAR,
    PRIORITY              VARCHAR,
    RESOLVED_DATE         VARCHAR,
    _SOURCE_FILE          VARCHAR,
    _FILE_ROW             NUMBER,
    _LOADED_AT            TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
) COMMENT = 'Raw: support tickets raised by customers';

-- The manifest: one row per delivered version, the whole JSON document in DOC
CREATE TABLE IF NOT EXISTS MANIFEST (
    DOC                   VARIANT,
    _SOURCE_FILE          VARCHAR,
    _LOADED_AT            TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
) COMMENT = 'Raw: dataset manifest with the expected row count and SHA-256 of every file';


-- Expected: 14 tables, all empty until the loader runs
SHOW TABLES IN SCHEMA TELCO_DB.RAW;
