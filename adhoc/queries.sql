-- =============================================================================
-- Ad-hoc requests from the sales and finance teams
--
-- One query per request; the request ID matches adhoc/request_log.md, which
-- holds each question, who asked and the answer. AR-01 to AR-10 read the MART
-- layer with data to October 2026; AR-11 to AR-14 use data to November 2026,
-- and AR-11, AR-13 and AR-14 read the model results in the ML schema.
--
-- Run one query at a time in Snowsight (cursor in the query, Ctrl+Enter),
-- as TELCO_DEV after the USE statements.
-- =============================================================================

USE ROLE TELCO_DEV;
USE WAREHOUSE TELCO_WH;
USE SCHEMA TELCO_DB.MART;


-- AR-01 · Regional manager, North Western
-- "North Western sales fell from July 2026. What happened?"
SELECT a.DISTRICT_NAME, a.PARTNER_NAME, a.PARTNER_STATUS, p.END_DATE AS PARTNER_END_DATE,
       ROUND(COUNT_IF(o.ORDER_DATE BETWEEN '2026-03-01' AND '2026-06-30') / 4, 1) AS ORDERS_PER_MONTH_MAR_JUN,
       ROUND(COUNT_IF(o.ORDER_DATE BETWEEN '2026-07-01' AND '2026-10-31') / 4, 1) AS ORDERS_PER_MONTH_JUL_OCT
FROM FACT_SALES_ORDERS o
JOIN DIM_ACCOUNT_MANAGER a ON a.ACCOUNT_MANAGER_ID = o.ACCOUNT_MANAGER_ID
JOIN DIM_CHANNEL_PARTNER p ON p.PARTNER_ID = a.PARTNER_ID
WHERE a.PROVINCE_NAME = 'North Western'
GROUP BY ALL
ORDER BY 1, 2;


-- AR-02 · Head of Sales
-- "Which five account managers were furthest below target in October 2026?"
SELECT ACCOUNT_MANAGER_ID, ACCOUNT_MANAGER_NAME, PARTNER_NAME, DISTRICT_NAME,
       SALES_UNITS, TARGET_UNITS, SALES_UNITS - TARGET_UNITS AS ORDERS_SHORT, ACHIEVEMENT_PCT
FROM KPI_HIERARCHY_MONTH
WHERE HIERARCHY_LEVEL = 'Account manager'
  AND MONTH_START = '2026-10-01'
ORDER BY ACHIEVEMENT_PCT, ORDERS_SHORT
LIMIT 5;


-- AR-03 · Product manager, Business Fibre
-- "Has fibre churn in Galle and Matara changed since August, and why are customers leaving?"
WITH active AS (
    SELECT DATE_TRUNC('month', i.INVOICE_DATE) AS MONTH_START, COUNT(*) AS ACTIVE, SUM(i.AMOUNT) AS REVENUE
    FROM FACT_INVOICES i
    JOIN DIM_CUSTOMER c ON c.CUSTOMER_ID = i.CUSTOMER_ID
    WHERE c.DISTRICT_NAME IN ('Galle', 'Matara') AND i.PRODUCT_CODE = 'BFIB'
    GROUP BY 1
),
lost AS (
    SELECT DATE_TRUNC('month', d.DISCONNECTION_DATE) AS MONTH_START, COUNT(*) AS LOST,
           COUNT_IF(d.REASON = 'Competitor offer') AS TO_COMPETITOR
    FROM FACT_DISCONNECTIONS d
    JOIN DIM_CUSTOMER c ON c.CUSTOMER_ID = d.CUSTOMER_ID
    WHERE c.DISTRICT_NAME IN ('Galle', 'Matara') AND d.PRODUCT_CODE = 'BFIB'
    GROUP BY 1
)
SELECT IFF(a.MONTH_START >= '2026-08-01', '2 Aug-Oct 2026', '1 Dec 2024-Jul 2026')   AS PERIOD,
       COUNT(*)                                                                  AS MONTHS,
       SUM(COALESCE(l.LOST, 0))                                                  AS SUBSCRIPTIONS_LOST,
       ROUND(100 * SUM(COALESCE(l.LOST, 0)) / SUM(a.ACTIVE), 2)                  AS MONTHLY_CHURN_PCT,
       ROUND(100 * DIV0(SUM(COALESCE(l.TO_COMPETITOR, 0)), SUM(COALESCE(l.LOST, 0))), 0) AS COMPETITOR_SHARE_PCT,
       -- Revenue grew over the whole period, so compare each period's last month, not averages
       MAX_BY(a.REVENUE, a.MONTH_START)                                          AS FIBRE_REVENUE_LAST_MONTH
FROM active a
LEFT JOIN lost l ON l.MONTH_START = a.MONTH_START
GROUP BY 1
ORDER BY 1;


-- AR-04 · Credit control manager
-- "Which provinces' collections fell in September and October 2026?"
SELECT PROVINCE_NAME,
       ROUND(100 * SUM(IFF(MONTH_START BETWEEN '2026-03-01' AND '2026-08-01', COLLECTED, 0))
                 / SUM(IFF(MONTH_START BETWEEN '2026-03-01' AND '2026-08-01', REVENUE, 0)), 1) AS MAR_AUG_PCT,
       MAX(IFF(MONTH_START = '2026-09-01', COLLECTION_PCT, NULL))                              AS SEP_PCT,
       MAX(IFF(MONTH_START = '2026-10-01', COLLECTION_PCT, NULL))                              AS OCT_PCT,
       OCT_PCT - MAR_AUG_PCT                                                                   AS CHANGE_PTS
FROM KPI_HIERARCHY_MONTH
WHERE HIERARCHY_LEVEL = 'Province'
GROUP BY PROVINCE_NAME
ORDER BY CHANGE_PTS;


-- AR-05 · Marketing manager
-- "How did the Fibre Upgrade campaign do, and what did the discount cost?"
SELECT CAMPAIGN_NAME, ORDERS_BEFORE, ORDERS_DURING, ORDER_CHANGE_PCT, NET_LIFT_PTS,
       UPGRADES_BEFORE, UPGRADES_DURING,
       MRR_BEFORE, MRR_DURING, MRR_CHANGE_PCT,
       ROUND(MRR_BEFORE / ORDERS_BEFORE) AS MRR_PER_ORDER_BEFORE,
       ROUND(MRR_DURING / ORDERS_DURING) AS MRR_PER_ORDER_DURING,
       ORDERS_WITH_OFFER, MONTHLY_DISCOUNT_GIVEN
FROM CAMPAIGN_RESULTS
WHERE CAMPAIGN_ID = 'CMP03';


-- AR-06 · Head of Sales
-- "Do month-to-month customers churn more than contract customers?"
WITH active AS (
    SELECT CONTRACT_MONTHS, COUNT(*) AS SUBSCRIPTION_MONTHS FROM FACT_INVOICES GROUP BY 1
),
lost AS (
    SELECT CONTRACT_MONTHS, COUNT(*) AS DISCONNECTIONS FROM FACT_DISCONNECTIONS GROUP BY 1
)
SELECT IFF(a.CONTRACT_MONTHS = 0, 'Month to month', a.CONTRACT_MONTHS || ' months') AS CONTRACT,
       a.SUBSCRIPTION_MONTHS, l.DISCONNECTIONS,
       ROUND(100 * l.DISCONNECTIONS / a.SUBSCRIPTION_MONTHS, 2)                   AS MONTHLY_CHURN_PCT
FROM active a
JOIN lost l ON l.CONTRACT_MONTHS = a.CONTRACT_MONTHS
ORDER BY a.CONTRACT_MONTHS;


-- AR-07 · Pricing manager
-- "Did the January 2026 price rise (wireless broadband +8%, TV +6%) push churn up?"
WITH active AS (
    SELECT PRODUCT_CODE, DATE_TRUNC('quarter', INVOICE_DATE) AS QUARTER_START, COUNT(*) AS ACTIVE
    FROM FACT_INVOICES
    WHERE INVOICE_DATE BETWEEN '2025-10-01' AND '2026-06-30'
    GROUP BY 1, 2
),
lost AS (
    SELECT PRODUCT_CODE, DATE_TRUNC('quarter', DISCONNECTION_DATE) AS QUARTER_START,
           COUNT(*) AS LOST, COUNT_IF(REASON = 'Price') AS PRICE_REASON
    FROM FACT_DISCONNECTIONS
    WHERE DISCONNECTION_DATE BETWEEN '2025-10-01' AND '2026-06-30'
    GROUP BY 1, 2
)
SELECT a.PRODUCT_CODE,
       ROUND(100 * SUM(IFF(a.QUARTER_START = '2025-10-01', l.LOST, 0)) / SUM(IFF(a.QUARTER_START = '2025-10-01', a.ACTIVE, 0)), 2) AS CHURN_Q4_2025_PCT,
       ROUND(100 * SUM(IFF(a.QUARTER_START = '2026-01-01', l.LOST, 0)) / SUM(IFF(a.QUARTER_START = '2026-01-01', a.ACTIVE, 0)), 2) AS CHURN_Q1_2026_PCT,
       ROUND(100 * SUM(IFF(a.QUARTER_START = '2026-04-01', l.LOST, 0)) / SUM(IFF(a.QUARTER_START = '2026-04-01', a.ACTIVE, 0)), 2) AS CHURN_Q2_2026_PCT,
       SUM(IFF(a.QUARTER_START = '2025-10-01', l.PRICE_REASON, 0)) AS PRICE_REASON_Q4_2025,
       SUM(IFF(a.QUARTER_START = '2026-01-01', l.PRICE_REASON, 0)) AS PRICE_REASON_Q1_2026
FROM active a
JOIN lost l ON l.PRODUCT_CODE = a.PRODUCT_CODE AND l.QUARTER_START = a.QUARTER_START
GROUP BY a.PRODUCT_CODE
ORDER BY a.PRODUCT_CODE;


-- AR-08 · Finance director
-- "How did October 2026 revenue compare with October 2025, by product?"
SELECT COALESCE(p.PRODUCT_NAME, 'All products')                                   AS PRODUCT,
       SUM(IFF(k.MONTH_START = '2025-10-01', k.REVENUE, 0))                        AS REVENUE_OCT_2025,
       SUM(IFF(k.MONTH_START = '2026-10-01', k.REVENUE, 0))                        AS REVENUE_OCT_2026,
       ROUND(100 * (REVENUE_OCT_2026 / REVENUE_OCT_2025 - 1), 1)                   AS YOY_PCT
FROM KPI_AM_PRODUCT_MONTH k
JOIN DIM_PRODUCT p ON p.PRODUCT_CODE = k.PRODUCT_CODE
WHERE k.MONTH_START IN ('2025-10-01', '2026-10-01')
GROUP BY ROLLUP (p.PRODUCT_NAME)
ORDER BY GROUPING(p.PRODUCT_NAME), YOY_PCT DESC;


-- AR-09 · Commercial planning manager
-- "We hit about 95% of order targets but far less of revenue targets. Why?"
WITH targets AS (
    SELECT PRODUCT_CODE, SUM(TARGET_UNITS) AS TARGET_ORDERS, SUM(TARGET_MRR) AS TARGET_MRR
    FROM FACT_TARGETS GROUP BY 1
),
sales AS (
    SELECT PRODUCT_CODE, COUNT(*) AS ORDERS, SUM(MRR) AS MRR, MEDIAN(MRR) AS MEDIAN_MRR
    FROM FACT_SALES_ORDERS GROUP BY 1
)
SELECT t.PRODUCT_CODE,
       ROUND(100 * s.ORDERS / t.TARGET_ORDERS, 1) AS ORDER_ACHIEVEMENT_PCT,
       ROUND(100 * s.MRR / t.TARGET_MRR, 1)       AS MRR_ACHIEVEMENT_PCT,
       ROUND(t.TARGET_MRR / t.TARGET_ORDERS)      AS TARGET_MRR_PER_ORDER,
       ROUND(s.MRR / s.ORDERS)                    AS ACTUAL_MRR_PER_ORDER,
       ROUND(s.MEDIAN_MRR)                        AS MEDIAN_MRR_PER_ORDER
FROM targets t
JOIN sales s ON s.PRODUCT_CODE = t.PRODUCT_CODE
ORDER BY MRR_ACHIEVEMENT_PCT;


-- AR-10 · Sales operations (HR request)
-- "Which account managers qualify for promotion review as of October 2026?"
SELECT c.ACCOUNT_MANAGER_ID, c.ACCOUNT_MANAGER_NAME, c.PARTNER_NAME, c.DISTRICT_NAME,
       LISTAGG(TO_CHAR(h.MONTH_START, 'Mon') || ' ' || h.ACHIEVEMENT_PCT || '%', ', ')
           WITHIN GROUP (ORDER BY h.MONTH_START)                                   AS LAST_THREE_MONTHS,
       c.COMMISSION                                                                AS OCT_COMMISSION
FROM COMMISSION_MONTHLY c
JOIN COMMISSION_MONTHLY h
  ON h.ACCOUNT_MANAGER_ID = c.ACCOUNT_MANAGER_ID
 AND h.MONTH_START BETWEEN DATEADD(month, -2, c.MONTH_START) AND c.MONTH_START
WHERE c.MONTH_START = '2026-10-01'
  AND c.IS_PROMOTION_ELIGIBLE
GROUP BY ALL
ORDER BY c.ACCOUNT_MANAGER_ID;


-- AR-11 · Head of Sales
-- "Which customers are most likely to leave in December, and what is at stake?"
-- Reads the churn scores written to the ML schema (notebook 03, scripts/write_predictions.py).
SELECT s.RISK_BAND,
       COUNT(*)                                                   AS LINES,
       ROUND(SUM(s.CHURN_PROBABILITY), 1)                         AS EXPECTED_DISCONNECTIONS,
       ROUND(SUM(s.CHURN_PROBABILITY * s.MONTHLY_BILL), 0)        AS MONTHLY_REVENUE_AT_RISK,
       ROUND(100 * RATIO_TO_REPORT(SUM(s.CHURN_PROBABILITY)) OVER (), 1) AS PCT_OF_EXPECTED_DISCONNECTIONS
FROM TELCO_DB.ML.CHURN_SCORES s
WHERE s.SCORE_MONTH = '2026-12-01'
GROUP BY s.RISK_BAND
ORDER BY EXPECTED_DISCONNECTIONS DESC;

SELECT MAIN_REASON, COUNT(*) AS HIGH_RISK_LINES
FROM TELCO_DB.ML.CHURN_SCORES
WHERE SCORE_MONTH = '2026-12-01' AND RISK_BAND = 'High'
GROUP BY MAIN_REASON
ORDER BY HIGH_RISK_LINES DESC
LIMIT 6;


-- AR-12 · Regional manager, Southern
-- "Southern revenue keeps growing. Is anything going wrong underneath?"
-- Average monthly revenue, September-November against June-August 2026, by district and product.
SELECT a.DISTRICT_NAME, p.PRODUCT_NAME,
       ROUND(SUM(IFF(i.INVOICE_DATE BETWEEN '2026-09-01' AND '2026-11-01', i.AMOUNT, 0)) / 3
           - SUM(IFF(i.INVOICE_DATE BETWEEN '2026-06-01' AND '2026-08-01', i.AMOUNT, 0)) / 3, 0)
                                                                  AS CHANGE_IN_MONTHLY_REVENUE
FROM FACT_INVOICES i
JOIN DIM_ACCOUNT_MANAGER a ON a.ACCOUNT_MANAGER_ID = i.ACCOUNT_MANAGER_ID
JOIN DIM_PRODUCT p         ON p.PRODUCT_CODE = i.PRODUCT_CODE
WHERE a.PROVINCE_NAME = 'Southern'
GROUP BY ROLLUP (a.DISTRICT_NAME, p.PRODUCT_NAME)
ORDER BY a.DISTRICT_NAME NULLS LAST, CHANGE_IN_MONTHLY_REVENUE;


-- AR-13 · Commercial planning manager
-- "How many orders should we plan for, December 2026 to February 2027?"
-- Reads the forecast written to the ML schema (notebook 05). Ranges are 80% intervals per product.
SELECT f.FORECAST_MONTH, p.PRODUCT_NAME,
       ROUND(f.FORECAST_ORDERS) AS FORECAST, ROUND(f.LOWER_80) AS LOW, ROUND(f.UPPER_80) AS HIGH,
       f.SAME_MONTH_LAST_YEAR
FROM TELCO_DB.ML.SALES_FORECAST f
JOIN DIM_PRODUCT p ON p.PRODUCT_CODE = f.PRODUCT_CODE
WHERE f.MADE_ON = (SELECT MAX(MADE_ON) FROM TELCO_DB.ML.SALES_FORECAST)
ORDER BY f.FORECAST_MONTH, p.PRODUCT_NAME;


-- AR-14 · Sales operations
-- "Which broadband customers should each account manager offer TV or mobile first?"
-- Reads the cross-sell list written to the ML schema (notebook 04): top three per account manager.
SELECT a.ACCOUNT_MANAGER_ID, a.ACCOUNT_MANAGER_NAME, x.RANK_IN_BOOK, c.CUSTOMER_NAME, c.SEGMENT,
       p.PRODUCT_NAME AS OFFER, ROUND(100 * x.PURCHASE_PROBABILITY, 1) AS CHANCE_PCT, x.EXPECTED_MRR
FROM TELCO_DB.ML.CROSS_SELL_LIST x
JOIN DIM_ACCOUNT_MANAGER a ON a.ACCOUNT_MANAGER_ID = x.ACCOUNT_MANAGER_ID
JOIN DIM_CUSTOMER c        ON c.CUSTOMER_ID = x.CUSTOMER_ID
JOIN DIM_PRODUCT p         ON p.PRODUCT_CODE = x.PRODUCT_CODE
WHERE x.SCORE_MONTH = '2026-12-01' AND x.RANK_IN_BOOK <= 3
ORDER BY a.ACCOUNT_MANAGER_ID, x.RANK_IN_BOOK;
