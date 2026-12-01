# Exports

Small summary tables exported from the Snowflake MART layer, for the Excel workbooks and for anyone without Snowflake access. Refresh them with:

```bash
python -m scripts.export_marts --no-backup
```

Rows are sorted and the files contain no timestamps, so exporting unchanged data gives identical files. Dates are `YYYY-MM-DD`, amounts are in LKR with two decimals, and percentages are written as numbers (`157.1` means 157.1%). All data is simulated.

| File | One row per | Rows | Used for |
| --- | --- | ---: | --- |
| `kpi_am_product_month.csv` | account manager × product × month | 5,760 | Weekly tracker; inputs to the commission calculator |
| `commission_monthly.csv` | account manager × month | 1,440 | Reconciling the Excel commission against SQL |
| `commission_tiers.csv` | commission tier | 4 | Settings sheet of the commission calculator |
| `commission_collection_gate.csv` | collection gate step | 3 | Settings sheet of the commission calculator |
| `campaign_results.csv` | campaign | 3 | Campaign reporting |

## kpi_am_product_month.csv

Every account manager, product and month appears, including months with no sales, so totals and averages are complete.

| Column | Meaning |
| --- | --- |
| `month_start` | First day of the month |
| `province_name`, `district_name`, `partner_name` | The account manager's place in the sales hierarchy |
| `account_manager_id`, `account_manager_name` | Account manager |
| `product_code`, `product_name` | Product |
| `sales_units`, `target_units` | Orders booked and the target number of orders |
| `sales_mrr`, `target_mrr` | New monthly recurring revenue sold, and its target |
| `upgrade_orders` | Orders that upgraded wireless broadband to fibre |
| `revenue` | Amount invoiced in the month |
| `collected` | Payments for those invoices received by their due date |
| `active_subscriptions` | Subscriptions invoiced in the month |
| `disconnections`, `lost_mrr` | Subscriptions ended in the month, and their monthly fees |

Achievement % = `sales_units` ÷ `target_units`, and collection % = `collected` ÷ `revenue`. Sum the parts first, then divide, at whatever level you report.

## commission_monthly.csv

The commission SQL calculates for each account manager and month: achievement and its tier, the commission before and after the collection gate, and whether the account manager is eligible for promotion (100% or more for three months in a row). The rules are in [`snowflake/09_commission.sql`](../../snowflake/09_commission.sql).
