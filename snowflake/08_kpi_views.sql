-- =============================================================================
-- 08_kpi_views.sql: monthly KPIs, rolled up the sales hierarchy
--
--   KPI_AM_PRODUCT_MONTH   base measures per account manager, product and month
--                          (every combination, zeros included)
--   KPI_HIERARCHY_MONTH    KPIs per month at every level of the hierarchy, from
--                          one GROUP BY ROLLUP: account manager, partner,
--                          district, province and all regions
--
-- KPI definitions
--   Sales           orders booked in the month (units), and their new MRR
--   Achievement %   orders / target orders. MRR achievement is shown as well,
--                   but MRR targets come from the average existing subscription,
--                   which is larger than a typical new order, so it runs low
--   Revenue         amount invoiced in the month
--   Collected       payments for those invoices received by the due date;
--                   flagged bad amounts count as nothing collected
--   Collection %    collected / revenue
--   Active base     subscriptions invoiced in the month (live on the 1st)
--   Churn rate %    disconnections in the month / active base
--   Productivity    orders per account manager
-- Ratios are computed from summed parts at every level, never averaged.
--
-- Run in a Snowsight SQL file as TELCO_DEV with Run all (Ctrl+Shift+Enter).
-- The last query checks that every month's all-regions total equals both the
-- sum of the districts and the fact tables.
-- =============================================================================

USE ROLE TELCO_DEV;
USE WAREHOUSE TELCO_WH;
USE SCHEMA TELCO_DB.MART;

CREATE OR REPLACE VIEW KPI_AM_PRODUCT_MONTH
    COMMENT = 'Monthly base measures per account manager and product, zeros included'
AS
WITH grid AS (
    -- Every account manager x product x month, so months without sales still show
    SELECT m.MONTH_START, a.ACCOUNT_MANAGER_ID, p.PRODUCT_CODE
    FROM (SELECT DISTINCT TARGET_MONTH AS MONTH_START FROM FACT_TARGETS) m
    CROSS JOIN DIM_ACCOUNT_MANAGER a
    CROSS JOIN DIM_PRODUCT p
),
targets AS (
    SELECT TARGET_MONTH AS MONTH_START, ACCOUNT_MANAGER_ID, PRODUCT_CODE,
           SUM(TARGET_UNITS) AS TARGET_UNITS, SUM(TARGET_MRR) AS TARGET_MRR
    FROM FACT_TARGETS
    GROUP BY ALL
),
sales AS (
    SELECT DATE_TRUNC('month', ORDER_DATE) AS MONTH_START, ACCOUNT_MANAGER_ID, PRODUCT_CODE,
           COUNT(*) AS SALES_UNITS, SUM(MRR) AS SALES_MRR,
           COUNT_IF(ORDER_TYPE = 'Upgrade') AS UPGRADE_ORDERS
    FROM FACT_SALES_ORDERS
    GROUP BY ALL
),
billing AS (
    SELECT DATE_TRUNC('month', INVOICE_DATE) AS MONTH_START, ACCOUNT_MANAGER_ID, PRODUCT_CODE,
           COUNT(*) AS ACTIVE_SUBSCRIPTIONS, SUM(AMOUNT) AS REVENUE
    FROM FACT_INVOICES
    GROUP BY ALL
),
collections AS (
    -- By invoice month: what was billed in the month and paid by its due date
    SELECT DATE_TRUNC('month', INVOICE_DATE) AS MONTH_START, ACCOUNT_MANAGER_ID, PRODUCT_CODE,
           SUM(IFF(IS_ON_TIME, COLLECTED_AMOUNT, 0)) AS COLLECTED
    FROM FACT_PAYMENTS
    GROUP BY ALL
),
churn AS (
    SELECT DATE_TRUNC('month', DISCONNECTION_DATE) AS MONTH_START, ACCOUNT_MANAGER_ID, PRODUCT_CODE,
           COUNT(*) AS DISCONNECTIONS, SUM(LOST_MRR) AS LOST_MRR
    FROM FACT_DISCONNECTIONS
    GROUP BY ALL
)
SELECT g.MONTH_START, g.ACCOUNT_MANAGER_ID, g.PRODUCT_CODE,
       COALESCE(s.SALES_UNITS, 0)          AS SALES_UNITS,
       COALESCE(t.TARGET_UNITS, 0)         AS TARGET_UNITS,
       COALESCE(s.SALES_MRR, 0)            AS SALES_MRR,
       COALESCE(t.TARGET_MRR, 0)           AS TARGET_MRR,
       COALESCE(s.UPGRADE_ORDERS, 0)       AS UPGRADE_ORDERS,
       COALESCE(b.REVENUE, 0)              AS REVENUE,
       COALESCE(c.COLLECTED, 0)            AS COLLECTED,
       COALESCE(b.ACTIVE_SUBSCRIPTIONS, 0) AS ACTIVE_SUBSCRIPTIONS,
       COALESCE(d.DISCONNECTIONS, 0)       AS DISCONNECTIONS,
       COALESCE(d.LOST_MRR, 0)             AS LOST_MRR
FROM grid g
LEFT JOIN targets t     ON t.MONTH_START = g.MONTH_START AND t.ACCOUNT_MANAGER_ID = g.ACCOUNT_MANAGER_ID AND t.PRODUCT_CODE = g.PRODUCT_CODE
LEFT JOIN sales s       ON s.MONTH_START = g.MONTH_START AND s.ACCOUNT_MANAGER_ID = g.ACCOUNT_MANAGER_ID AND s.PRODUCT_CODE = g.PRODUCT_CODE
LEFT JOIN billing b     ON b.MONTH_START = g.MONTH_START AND b.ACCOUNT_MANAGER_ID = g.ACCOUNT_MANAGER_ID AND b.PRODUCT_CODE = g.PRODUCT_CODE
LEFT JOIN collections c ON c.MONTH_START = g.MONTH_START AND c.ACCOUNT_MANAGER_ID = g.ACCOUNT_MANAGER_ID AND c.PRODUCT_CODE = g.PRODUCT_CODE
LEFT JOIN churn d       ON d.MONTH_START = g.MONTH_START AND d.ACCOUNT_MANAGER_ID = g.ACCOUNT_MANAGER_ID AND d.PRODUCT_CODE = g.PRODUCT_CODE;

CREATE OR REPLACE VIEW KPI_HIERARCHY_MONTH
    COMMENT = 'Monthly KPIs at every level of the sales hierarchy, from GROUP BY ROLLUP'
AS
SELECT k.MONTH_START,
       CASE WHEN GROUPING(a.PROVINCE_NAME) = 1      THEN 'All regions'
            WHEN GROUPING(a.DISTRICT_NAME) = 1      THEN 'Province'
            WHEN GROUPING(a.PARTNER_NAME) = 1       THEN 'District'
            WHEN GROUPING(a.ACCOUNT_MANAGER_ID) = 1 THEN 'Partner'
            ELSE 'Account manager'
       END                                                              AS HIERARCHY_LEVEL,
       a.PROVINCE_NAME, a.DISTRICT_NAME, a.PARTNER_NAME, a.ACCOUNT_MANAGER_ID,
       IFF(GROUPING(a.ACCOUNT_MANAGER_ID) = 0, ANY_VALUE(a.ACCOUNT_MANAGER_NAME), NULL) AS ACCOUNT_MANAGER_NAME,
       COUNT(DISTINCT a.ACCOUNT_MANAGER_ID)                             AS ACCOUNT_MANAGERS,
       SUM(k.SALES_UNITS)                                               AS SALES_UNITS,
       SUM(k.TARGET_UNITS)                                              AS TARGET_UNITS,
       ROUND(100 * DIV0(SUM(k.SALES_UNITS), SUM(k.TARGET_UNITS)), 1)    AS ACHIEVEMENT_PCT,
       SUM(k.SALES_MRR)                                                 AS SALES_MRR,
       SUM(k.TARGET_MRR)                                                AS TARGET_MRR,
       ROUND(100 * DIV0(SUM(k.SALES_MRR), SUM(k.TARGET_MRR)), 1)        AS MRR_ACHIEVEMENT_PCT,
       SUM(k.UPGRADE_ORDERS)                                            AS UPGRADE_ORDERS,
       SUM(k.REVENUE)                                                   AS REVENUE,
       SUM(k.COLLECTED)                                                 AS COLLECTED,
       ROUND(100 * DIV0(SUM(k.COLLECTED), SUM(k.REVENUE)), 1)           AS COLLECTION_PCT,
       SUM(k.ACTIVE_SUBSCRIPTIONS)                                      AS ACTIVE_SUBSCRIPTIONS,
       SUM(k.DISCONNECTIONS)                                            AS DISCONNECTIONS,
       ROUND(100 * DIV0(SUM(k.DISCONNECTIONS), SUM(k.ACTIVE_SUBSCRIPTIONS)), 2) AS CHURN_RATE_PCT,
       SUM(k.LOST_MRR)                                                  AS LOST_MRR,
       ROUND(DIV0(SUM(k.SALES_UNITS), COUNT(DISTINCT a.ACCOUNT_MANAGER_ID)), 1) AS ORDERS_PER_ACCOUNT_MANAGER
FROM KPI_AM_PRODUCT_MONTH k
JOIN DIM_ACCOUNT_MANAGER a ON a.ACCOUNT_MANAGER_ID = k.ACCOUNT_MANAGER_ID
GROUP BY k.MONTH_START, ROLLUP (a.PROVINCE_NAME, a.DISTRICT_NAME, a.PARTNER_NAME, a.ACCOUNT_MANAGER_ID);


-- Check, per month: all regions = sum of districts = fact tables
WITH all_regions AS (
    SELECT MONTH_START, SALES_UNITS, SALES_MRR, TARGET_UNITS, REVENUE, COLLECTED, ACTIVE_SUBSCRIPTIONS, DISCONNECTIONS
    FROM KPI_HIERARCHY_MONTH
    WHERE HIERARCHY_LEVEL = 'All regions'
),
districts AS (
    SELECT MONTH_START, SUM(SALES_UNITS) AS SALES_UNITS, SUM(SALES_MRR) AS SALES_MRR, SUM(TARGET_UNITS) AS TARGET_UNITS,
           SUM(REVENUE) AS REVENUE, SUM(COLLECTED) AS COLLECTED,
           SUM(ACTIVE_SUBSCRIPTIONS) AS ACTIVE_SUBSCRIPTIONS, SUM(DISCONNECTIONS) AS DISCONNECTIONS
    FROM KPI_HIERARCHY_MONTH
    WHERE HIERARCHY_LEVEL = 'District'
    GROUP BY MONTH_START
),
facts AS (
    SELECT i.MONTH_START, s.SALES_UNITS, i.REVENUE
    FROM (SELECT DATE_TRUNC('month', INVOICE_DATE) AS MONTH_START, SUM(AMOUNT) AS REVENUE FROM FACT_INVOICES GROUP BY 1) i
    LEFT JOIN (SELECT DATE_TRUNC('month', ORDER_DATE) AS MONTH_START, COUNT(*) AS SALES_UNITS FROM FACT_SALES_ORDERS GROUP BY 1) s
           ON s.MONTH_START = i.MONTH_START
)
SELECT r.MONTH_START, r.SALES_UNITS, d.SALES_UNITS AS DISTRICT_SALES_UNITS, f.SALES_UNITS AS FACT_SALES_UNITS,
       r.REVENUE, d.REVENUE AS DISTRICT_REVENUE, f.REVENUE AS FACT_REVENUE,
       IFF(r.SALES_UNITS = d.SALES_UNITS AND r.SALES_MRR = d.SALES_MRR AND r.TARGET_UNITS = d.TARGET_UNITS
           AND r.REVENUE = d.REVENUE AND r.COLLECTED = d.COLLECTED
           AND r.ACTIVE_SUBSCRIPTIONS = d.ACTIVE_SUBSCRIPTIONS AND r.DISCONNECTIONS = d.DISCONNECTIONS
           AND r.SALES_UNITS = f.SALES_UNITS AND r.REVENUE = f.REVENUE, 'OK', 'CHECK') AS STATUS
FROM all_regions r
JOIN districts d ON d.MONTH_START = r.MONTH_START
JOIN facts f     ON f.MONTH_START = r.MONTH_START
ORDER BY r.MONTH_START;
