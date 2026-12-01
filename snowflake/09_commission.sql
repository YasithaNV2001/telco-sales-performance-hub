-- =============================================================================
-- 09_commission.sql: monthly commission per account manager
--
-- Rules (the same two settings tables drive the Excel commission calculator):
--   1. Achievement % = orders / target orders for the month
--   2. Tier: the highest row of COMMISSION_TIERS whose minimum the achievement
--      reaches. Commission before the gate = new MRR sold x tier rate
--   3. Collection gate: the highest row of COMMISSION_COLLECTION_GATE whose
--      minimum the account manager's collection % reaches (invoices of the
--      month paid by their due date). It sets the share of commission paid
--   4. Commission = new MRR x rate x payout, rounded to cents at the end
--   5. Promotion eligible: 100% or more in this month and the two before it
--
-- One row per account manager per month, zeros included: 60 rows a month.
--
-- Run in a Snowsight SQL file as TELCO_DEV with Run all (Ctrl+Shift+Enter).
-- =============================================================================

USE ROLE TELCO_DEV;
USE WAREHOUSE TELCO_WH;
USE SCHEMA TELCO_DB.MART;

-- Settings: change the numbers here, re-run, and the view follows
CREATE OR REPLACE TABLE COMMISSION_TIERS
    COMMENT = 'Commission rate by achievement: % of the new MRR sold in the month'
AS
SELECT column1::VARCHAR      AS TIER_NAME,
       column2::NUMBER(5, 1) AS MIN_ACHIEVEMENT_PCT,
       column3::NUMBER(5, 1) AS RATE_PCT
FROM VALUES
    ('Below 70%',           0,   0),
    ('70% to under 100%',  70,  30),
    ('100% to under 120%', 100, 50),
    ('120% and above',     120, 70);

CREATE OR REPLACE TABLE COMMISSION_COLLECTION_GATE
    COMMENT = 'Share of commission paid, by the account manager''s collection % for the month'
AS
SELECT column1::VARCHAR      AS GATE_NAME,
       column2::NUMBER(5, 1) AS MIN_COLLECTION_PCT,
       column3::NUMBER(5, 1) AS PAYOUT_PCT
FROM VALUES
    ('Below 75%: withheld',      0,  0),
    ('75% to under 85%: half',  75, 50),
    ('85% and above: full',     85, 100);

CREATE OR REPLACE VIEW COMMISSION_MONTHLY
    COMMENT = 'Commission per account manager per month, with tier, collection gate and promotion flag'
AS
WITH am_month AS (
    SELECT MONTH_START, ACCOUNT_MANAGER_ID,
           SUM(SALES_UNITS) AS SALES_UNITS, SUM(TARGET_UNITS) AS TARGET_UNITS,
           SUM(SALES_MRR)   AS SALES_MRR,
           SUM(REVENUE)     AS REVENUE,     SUM(COLLECTED)    AS COLLECTED
    FROM KPI_AM_PRODUCT_MONTH
    GROUP BY ALL
),
measured AS (
    -- Unrounded, so tier boundaries are applied exactly
    SELECT *,
           100 * DIV0(SALES_UNITS, TARGET_UNITS) AS EXACT_ACHIEVEMENT_PCT,
           100 * DIV0(COLLECTED, REVENUE)        AS EXACT_COLLECTION_PCT
    FROM am_month
),
with_tier AS (
    SELECT m.*, t.TIER_NAME, t.RATE_PCT
    FROM measured m
    JOIN COMMISSION_TIERS t ON t.MIN_ACHIEVEMENT_PCT <= m.EXACT_ACHIEVEMENT_PCT
    QUALIFY ROW_NUMBER() OVER (PARTITION BY m.MONTH_START, m.ACCOUNT_MANAGER_ID
                               ORDER BY t.MIN_ACHIEVEMENT_PCT DESC) = 1
),
with_gate AS (
    SELECT w.*, g.GATE_NAME, g.PAYOUT_PCT
    FROM with_tier w
    JOIN COMMISSION_COLLECTION_GATE g ON g.MIN_COLLECTION_PCT <= w.EXACT_COLLECTION_PCT
    QUALIFY ROW_NUMBER() OVER (PARTITION BY w.MONTH_START, w.ACCOUNT_MANAGER_ID
                               ORDER BY g.MIN_COLLECTION_PCT DESC) = 1
)
SELECT w.MONTH_START, w.ACCOUNT_MANAGER_ID, a.ACCOUNT_MANAGER_NAME,
       a.PARTNER_NAME, a.DISTRICT_NAME, a.PROVINCE_NAME,
       w.SALES_UNITS, w.TARGET_UNITS,
       ROUND(w.EXACT_ACHIEVEMENT_PCT, 1)                              AS ACHIEVEMENT_PCT,
       w.SALES_MRR, w.TIER_NAME, w.RATE_PCT,
       ROUND(w.SALES_MRR * w.RATE_PCT / 100, 2)                       AS COMMISSION_BEFORE_GATE,
       w.REVENUE, w.COLLECTED,
       ROUND(w.EXACT_COLLECTION_PCT, 1)                               AS COLLECTION_PCT,
       w.GATE_NAME, w.PAYOUT_PCT,
       ROUND(w.SALES_MRR * w.RATE_PCT / 100 * w.PAYOUT_PCT / 100, 2)  AS COMMISSION,
       -- The grid has every month, so the 3-row window is exactly 3 months
       SUM(IFF(w.EXACT_ACHIEVEMENT_PCT >= 100, 1, 0))
           OVER (PARTITION BY w.ACCOUNT_MANAGER_ID ORDER BY w.MONTH_START
                 ROWS BETWEEN 2 PRECEDING AND CURRENT ROW) = 3         AS IS_PROMOTION_ELIGIBLE
FROM with_gate w
JOIN DIM_ACCOUNT_MANAGER a ON a.ACCOUNT_MANAGER_ID = w.ACCOUNT_MANAGER_ID;


-- Check: 60 rows every month, with totals
SELECT MONTH_START,
       COUNT(*)                          AS ACCOUNT_MANAGERS,
       SUM(COMMISSION)                   AS TOTAL_COMMISSION,
       COUNT_IF(RATE_PCT = 0)            AS BELOW_70_PCT,
       COUNT_IF(PAYOUT_PCT < 100)        AS HELD_BY_COLLECTION_GATE,
       COUNT_IF(IS_PROMOTION_ELIGIBLE)   AS PROMOTION_ELIGIBLE
FROM COMMISSION_MONTHLY
GROUP BY MONTH_START
ORDER BY MONTH_START;
