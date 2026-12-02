-- =============================================================================
-- 12_ml_tables.sql: tables for model results, and a view for the forecast chart
--
-- The analysis notebooks save their results to data/predictions/, and
--     python -m scripts.write_predictions
-- loads them into these tables. Each load replaces one score month of one
-- table, so loading the same files again leaves the tables unchanged.
--
--   CHURN_SCORES      one row per live subscription: chance it is disconnected
--                     during the score month, risk band and main reason
--   CROSS_SELL_LIST   one row per broadband account and product it does not
--                     hold yet: chance of buying and expected monthly revenue,
--                     ranked within each account manager's book
--   SALES_FORECAST    one row per product and month ahead, with an 80% range
--   MODEL_RUNS        one row per load: table, month, rows and file fingerprint
--   FORECAST_CHART    view: actual and forecast orders per product and month
--
-- Run all (Ctrl+Shift+Enter) as TELCO_DEV. Safe to re-run: tables are created
-- only if missing, and the view is replaced.
-- =============================================================================

USE ROLE TELCO_DEV;
USE WAREHOUSE TELCO_WH;
USE SCHEMA TELCO_DB.ML;


CREATE TABLE IF NOT EXISTS CHURN_SCORES (
    SCORE_MONTH         DATE          NOT NULL COMMENT 'Month the score is for: disconnection during this month',
    SUBSCRIPTION_ID     VARCHAR       NOT NULL,
    CUSTOMER_ID         VARCHAR       NOT NULL,
    ACCOUNT_MANAGER_ID  VARCHAR       NOT NULL,
    PRODUCT_CODE        VARCHAR       NOT NULL,
    MONTHLY_BILL        NUMBER(12, 2) NOT NULL COMMENT 'The line''s latest monthly bill, LKR',
    CHURN_PROBABILITY   NUMBER(8, 6)  NOT NULL COMMENT 'x MONTHLY_BILL = expected monthly revenue at risk',
    RISK_BAND           VARCHAR       NOT NULL COMMENT 'High = riskiest 10%, Medium = next 20%, Low = the rest',
    RISK_RANK           INTEGER       NOT NULL COMMENT '1 = highest risk',
    MAIN_REASON         VARCHAR       NOT NULL COMMENT 'Actionable feature that adds most to the risk (SHAP)',
    MODEL_NAME          VARCHAR       NOT NULL,
    _LOADED_AT          TIMESTAMP_LTZ NOT NULL DEFAULT CURRENT_TIMESTAMP(),
    CONSTRAINT PK_CHURN_SCORES PRIMARY KEY (SCORE_MONTH, SUBSCRIPTION_ID)
)
COMMENT = 'Monthly churn risk for every live subscription';

CREATE TABLE IF NOT EXISTS CROSS_SELL_LIST (
    SCORE_MONTH          DATE          NOT NULL,
    ACCOUNT_MANAGER_ID   VARCHAR       NOT NULL,
    CUSTOMER_ID          VARCHAR       NOT NULL,
    SEGMENT              VARCHAR       NOT NULL,
    PRODUCT_CODE         VARCHAR       NOT NULL COMMENT 'Product to offer: BTV or CMOB',
    PURCHASE_PROBABILITY NUMBER(8, 6)  NOT NULL,
    TYPICAL_MRR          NUMBER(12, 2) NOT NULL COMMENT 'Median monthly revenue of this add-on for the segment',
    EXPECTED_MRR         NUMBER(12, 2) NOT NULL COMMENT 'PURCHASE_PROBABILITY x TYPICAL_MRR',
    RANK_IN_BOOK         INTEGER       NOT NULL COMMENT '1 = highest expected value in the account manager''s book',
    MODEL_NAME           VARCHAR       NOT NULL,
    _LOADED_AT           TIMESTAMP_LTZ NOT NULL DEFAULT CURRENT_TIMESTAMP(),
    CONSTRAINT PK_CROSS_SELL_LIST PRIMARY KEY (SCORE_MONTH, CUSTOMER_ID, PRODUCT_CODE)
)
COMMENT = 'Monthly TV and mobile cross-sell list for broadband accounts';

CREATE TABLE IF NOT EXISTS SALES_FORECAST (
    MADE_ON              DATE          NOT NULL COMMENT 'First day after the data the forecast was fitted on',
    FORECAST_MONTH       DATE          NOT NULL,
    PRODUCT_CODE         VARCHAR       NOT NULL,
    FORECAST_ORDERS      NUMBER(8, 1)  NOT NULL,
    LOWER_80             NUMBER(8, 1)  NOT NULL COMMENT 'Low end of the 80% prediction interval',
    UPPER_80             NUMBER(8, 1)  NOT NULL COMMENT 'High end of the 80% prediction interval',
    SAME_MONTH_LAST_YEAR INTEGER,
    MODEL_NAME           VARCHAR       NOT NULL,
    _LOADED_AT           TIMESTAMP_LTZ NOT NULL DEFAULT CURRENT_TIMESTAMP(),
    CONSTRAINT PK_SALES_FORECAST PRIMARY KEY (MADE_ON, FORECAST_MONTH, PRODUCT_CODE)
)
COMMENT = 'Orders forecast per product for the next three months';

CREATE TABLE IF NOT EXISTS MODEL_RUNS (
    RUN_ID        VARCHAR       NOT NULL DEFAULT UUID_STRING(),
    TARGET_TABLE  VARCHAR       NOT NULL,
    PERIOD        DATE          NOT NULL COMMENT 'SCORE_MONTH or MADE_ON of the rows loaded',
    MODEL_NAME    VARCHAR       NOT NULL,
    ROWS_LOADED   INTEGER       NOT NULL,
    SOURCE_FILE   VARCHAR       NOT NULL,
    FILE_SHA256   VARCHAR       NOT NULL,
    LOADED_AT     TIMESTAMP_LTZ NOT NULL DEFAULT CURRENT_TIMESTAMP(),
    CONSTRAINT PK_MODEL_RUNS PRIMARY KEY (RUN_ID)
)
COMMENT = 'Log of every model result load';


-- Actual orders and the latest forecast side by side, one row per product and month.
-- The forecast column also holds the last actual month, so the two lines join up in a chart.
CREATE OR REPLACE VIEW FORECAST_CHART
    COMMENT = 'Orders per product and month: actual history and the latest forecast with its 80% range'
AS
WITH latest AS (
    SELECT MAX(MADE_ON) AS MADE_ON FROM SALES_FORECAST
),
actual AS (
    SELECT DATE_TRUNC('MONTH', ORDER_DATE)::DATE AS MONTH, PRODUCT_CODE, COUNT(*) AS ACTUAL_ORDERS
    FROM TELCO_DB.MART.FACT_SALES_ORDERS
    GROUP BY 1, 2
),
forecast AS (
    SELECT f.FORECAST_MONTH AS MONTH, f.PRODUCT_CODE, f.FORECAST_ORDERS, f.LOWER_80, f.UPPER_80
    FROM SALES_FORECAST f
    JOIN latest l ON l.MADE_ON = f.MADE_ON
)
SELECT COALESCE(a.MONTH, f.MONTH)               AS MONTH,
       COALESCE(a.PRODUCT_CODE, f.PRODUCT_CODE) AS PRODUCT_CODE,
       p.PRODUCT_NAME,
       a.ACTUAL_ORDERS,
       COALESCE(f.FORECAST_ORDERS,
                IFF(a.MONTH = DATEADD(MONTH, -1, (SELECT MADE_ON FROM latest)), a.ACTUAL_ORDERS, NULL))
                                                AS FORECAST_ORDERS,
       f.LOWER_80,
       f.UPPER_80
FROM actual a
FULL OUTER JOIN forecast f
       ON f.MONTH = a.MONTH AND f.PRODUCT_CODE = a.PRODUCT_CODE
JOIN TELCO_DB.MART.DIM_PRODUCT p
  ON p.PRODUCT_CODE = COALESCE(a.PRODUCT_CODE, f.PRODUCT_CODE);


-- Check: four tables and one view
SELECT TABLE_NAME, TABLE_TYPE, ROW_COUNT, COMMENT
FROM TELCO_DB.INFORMATION_SCHEMA.TABLES
WHERE TABLE_SCHEMA = 'ML'
ORDER BY TABLE_TYPE, TABLE_NAME;
