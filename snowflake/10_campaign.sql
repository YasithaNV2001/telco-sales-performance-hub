-- =============================================================================
-- 10_campaign.sql: each campaign against the period just before it
--
-- For every campaign, compares the campaign months with the same number of
-- months right before it, for the campaign's product:
--   orders, new MRR and upgrades, before and during, and the change in %
-- Other products over the same months act as a simple control: whatever moved
-- every product (season, the partner exit) shows up there too, so
--   net lift = campaign product change - other products change (points)
-- Also shows how many orders used the offer and the monthly discount given
-- (order fees are stored after the discount, so the discount on a fee F at
-- d% is F x d / (100 - d)).
--
-- Run in a Snowsight SQL file as TELCO_DEV with Run all (Ctrl+Shift+Enter).
-- =============================================================================

USE ROLE TELCO_DEV;
USE WAREHOUSE TELCO_WH;
USE SCHEMA TELCO_DB.MART;

CREATE OR REPLACE VIEW CAMPAIGN_RESULTS
    COMMENT = 'Each campaign against the same number of months just before it, with other products as a control'
AS
WITH campaigns AS (
    SELECT CAMPAIGN_ID, CAMPAIGN_NAME, PRODUCT_CODE, DISCOUNT_PCT, START_DATE, END_DATE,
           DATEDIFF(month, START_DATE, END_DATE) + 1                                  AS CAMPAIGN_MONTHS,
           DATEADD(month, -(DATEDIFF(month, START_DATE, END_DATE) + 1), START_DATE)   AS BEFORE_START
    FROM DIM_CAMPAIGN
    WHERE CAMPAIGN_ID <> 'NONE'
),
orders AS (
    SELECT c.CAMPAIGN_ID,
           o.ORDER_DATE >= c.START_DATE     AS IS_DURING,           -- otherwise in the months before
           o.PRODUCT_CODE = c.PRODUCT_CODE  AS IS_CAMPAIGN_PRODUCT,
           o.ORDER_TYPE = 'Upgrade'         AS IS_UPGRADE,
           o.CAMPAIGN_ID = c.CAMPAIGN_ID    AS USED_OFFER,
           o.MRR
    FROM campaigns c
    JOIN FACT_SALES_ORDERS o ON o.ORDER_DATE BETWEEN c.BEFORE_START AND c.END_DATE
),
counts AS (
    SELECT CAMPAIGN_ID,
           COUNT_IF(IS_CAMPAIGN_PRODUCT AND NOT IS_DURING)                AS ORDERS_BEFORE,
           COUNT_IF(IS_CAMPAIGN_PRODUCT AND IS_DURING)                    AS ORDERS_DURING,
           SUM(IFF(IS_CAMPAIGN_PRODUCT AND NOT IS_DURING, MRR, 0))        AS MRR_BEFORE,
           SUM(IFF(IS_CAMPAIGN_PRODUCT AND IS_DURING, MRR, 0))            AS MRR_DURING,
           COUNT_IF(IS_CAMPAIGN_PRODUCT AND IS_UPGRADE AND NOT IS_DURING) AS UPGRADES_BEFORE,
           COUNT_IF(IS_CAMPAIGN_PRODUCT AND IS_UPGRADE AND IS_DURING)     AS UPGRADES_DURING,
           COUNT_IF(NOT IS_CAMPAIGN_PRODUCT AND NOT IS_DURING)            AS OTHER_ORDERS_BEFORE,
           COUNT_IF(NOT IS_CAMPAIGN_PRODUCT AND IS_DURING)                AS OTHER_ORDERS_DURING,
           COUNT_IF(USED_OFFER)                                           AS ORDERS_WITH_OFFER,
           SUM(IFF(USED_OFFER, MRR, 0))                                   AS MRR_WITH_OFFER
    FROM orders
    GROUP BY CAMPAIGN_ID
)
SELECT c.CAMPAIGN_ID, c.CAMPAIGN_NAME, c.PRODUCT_CODE, c.DISCOUNT_PCT,
       c.BEFORE_START, c.START_DATE, c.END_DATE, c.CAMPAIGN_MONTHS,
       n.ORDERS_BEFORE, n.ORDERS_DURING,
       ROUND(100 * (DIV0(n.ORDERS_DURING, n.ORDERS_BEFORE) - 1), 1)             AS ORDER_CHANGE_PCT,
       n.MRR_BEFORE, n.MRR_DURING,
       ROUND(100 * (DIV0(n.MRR_DURING, n.MRR_BEFORE) - 1), 1)                   AS MRR_CHANGE_PCT,
       n.UPGRADES_BEFORE, n.UPGRADES_DURING,
       n.OTHER_ORDERS_BEFORE, n.OTHER_ORDERS_DURING,
       ROUND(100 * (DIV0(n.OTHER_ORDERS_DURING, n.OTHER_ORDERS_BEFORE) - 1), 1) AS OTHER_PRODUCTS_CHANGE_PCT,
       ORDER_CHANGE_PCT - OTHER_PRODUCTS_CHANGE_PCT                             AS NET_LIFT_PTS,
       n.ORDERS_WITH_OFFER,
       ROUND(n.MRR_WITH_OFFER * c.DISCOUNT_PCT / (100 - c.DISCOUNT_PCT), 2)     AS MONTHLY_DISCOUNT_GIVEN
FROM campaigns c
JOIN counts n ON n.CAMPAIGN_ID = c.CAMPAIGN_ID;

SELECT *
FROM CAMPAIGN_RESULTS
ORDER BY START_DATE;
