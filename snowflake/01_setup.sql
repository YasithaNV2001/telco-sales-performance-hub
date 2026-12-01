-- =============================================================================
-- 01_setup.sql: account foundations
--
--   TELCO_MONITOR  spending cap for the whole account: 50 credits in total,
--                  email at 75%, warehouses suspend at 100%
--   TELCO_WH       X-Small warehouse that pauses after 60 seconds idle
--   TELCO_DB       database with one schema per layer: RAW, CLEAN, MART, ML
--   TELCO_DEV      role for daily work, granted to SYSADMIN and to you
--
-- Run in a Snowsight worksheet with "Run all", signed in as an account admin.
-- Safe to re-run: objects are created only if missing, and settings are then
-- applied with ALTER, so a re-run also restores any setting changed by hand.
-- Each block uses the narrowest system role that can do its job.
-- =============================================================================


-- 1. Spending cap (ACCOUNTADMIN) ---------------------------------------------
-- Set at account level, so it covers every warehouse, including the trial's
-- default COMPUTE_WH. FREQUENCY = NEVER makes it a total cap, not a monthly one.
USE ROLE ACCOUNTADMIN;

CREATE RESOURCE MONITOR IF NOT EXISTS TELCO_MONITOR
    WITH FREQUENCY = NEVER
         START_TIMESTAMP = IMMEDIATELY;

ALTER RESOURCE MONITOR TELCO_MONITOR
    SET CREDIT_QUOTA = 50
    TRIGGERS ON 75 PERCENT DO NOTIFY
             ON 100 PERCENT DO SUSPEND               -- running queries may finish
             ON 110 PERCENT DO SUSPEND_IMMEDIATE;    -- hard stop

ALTER ACCOUNT SET RESOURCE_MONITOR = TELCO_MONITOR;

-- The trial's default warehouse idles for 10 minutes before pausing; make it 60 s.
ALTER WAREHOUSE IF EXISTS COMPUTE_WH SET AUTO_SUSPEND = 60;

-- Show times in Sri Lanka time; Snowflake's default is America/Los_Angeles.
ALTER ACCOUNT SET TIMEZONE = 'Asia/Colombo';


-- 2. Working role (USERADMIN) ------------------------------------------------
USE ROLE USERADMIN;

CREATE ROLE IF NOT EXISTS TELCO_DEV
    COMMENT = 'Daily work on TELCO_DB: loading, modelling and reporting';

-- Custom roles roll up to SYSADMIN, so admins can always see and manage
-- whatever TELCO_DEV creates.
GRANT ROLE TELCO_DEV TO ROLE SYSADMIN;

-- Quoted exactly as stored, so the grant works whatever characters the name has.
SET my_user = '"' || CURRENT_USER() || '"';
GRANT ROLE TELCO_DEV TO USER IDENTIFIER($my_user);


-- 3. Warehouse, database and layers (SYSADMIN) -------------------------------
USE ROLE SYSADMIN;

CREATE WAREHOUSE IF NOT EXISTS TELCO_WH
    INITIALLY_SUSPENDED = TRUE;

ALTER WAREHOUSE TELCO_WH SET
    WAREHOUSE_SIZE = XSMALL                  -- 1 credit per running hour
    AUTO_SUSPEND = 60                        -- seconds idle before pausing
    AUTO_RESUME = TRUE                       -- wakes up when a query arrives
    STATEMENT_TIMEOUT_IN_SECONDS = 1800      -- cancels runaway queries after 30 minutes
    COMMENT = 'Compute for the NexaTel Lanka sales performance hub';

CREATE DATABASE IF NOT EXISTS TELCO_DB
    COMMENT = 'NexaTel Lanka sales performance data (simulated)';

CREATE SCHEMA IF NOT EXISTS TELCO_DB.RAW
    COMMENT = 'Files exactly as delivered: every column as text, plus source file and load time';
CREATE SCHEMA IF NOT EXISTS TELCO_DB.CLEAN
    COMMENT = 'Typed, de-duplicated and standardised tables, with data quality results';
CREATE SCHEMA IF NOT EXISTS TELCO_DB.MART
    COMMENT = 'Star schema and KPI views read by Power BI, the Excel exports and notebooks';
CREATE SCHEMA IF NOT EXISTS TELCO_DB.ML
    COMMENT = 'Model scores and forecasts written back from Python';

-- Every new database gets a PUBLIC schema; this project keeps only its four layers.
DROP SCHEMA IF EXISTS TELCO_DB.PUBLIC;

-- TELCO_DEV can use the warehouse and create objects inside the four layers,
-- and it owns everything it creates. It cannot drop the database or a schema,
-- or create new schemas: the layer structure is fixed by this script.
GRANT USAGE, OPERATE, MONITOR ON WAREHOUSE TELCO_WH TO ROLE TELCO_DEV;
GRANT USAGE, MONITOR ON DATABASE TELCO_DB TO ROLE TELCO_DEV;
GRANT USAGE, MONITOR,
      CREATE TABLE, CREATE VIEW, CREATE STAGE, CREATE FILE FORMAT,
      CREATE SEQUENCE, CREATE FUNCTION, CREATE PROCEDURE,
      CREATE STREAM, CREATE TASK
    ON ALL SCHEMAS IN DATABASE TELCO_DB TO ROLE TELCO_DEV;


-- 4. Your daily defaults, then check the result as TELCO_DEV -----------------
-- New worksheets open with the working role, not ACCOUNTADMIN.
ALTER USER IDENTIFIER($my_user) SET
    DEFAULT_ROLE = TELCO_DEV
    DEFAULT_WAREHOUSE = TELCO_WH
    DEFAULT_NAMESPACE = TELCO_DB;

USE ROLE TELCO_DEV;
USE WAREHOUSE TELCO_WH;

-- Expected: CLEAN, INFORMATION_SCHEMA, MART, ML, RAW
SHOW SCHEMAS IN DATABASE TELCO_DB;
