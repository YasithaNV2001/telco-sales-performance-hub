# Excel workbooks

Two workbooks for the sales team, built from the summary tables in [`data/exports/`](../data/exports/). All data is simulated.

| Workbook | Who uses it | What it does |
| --- | --- | --- |
| `Commission_Calculator.xlsx` | Sales operations, finance | Recalculates every account manager's monthly commission from the sales and collection figures, prints a statement for one person and month, and reconciles all 1,440 results against the commission calculated in Snowflake |
| `Sales_Tracker.xlsx` | Sales managers | Orders against target by province and district, filtered by month and product with slicers |

Both use Excel Tables and dynamic-array functions (`XLOOKUP`, `XMATCH`, `LET`, `IFS`), so they need Excel for Microsoft 365, Excel 2021 or later, or Excel for the web.

## Commission calculator

![Commission statement](screenshots/01_calculator.png)

Pick an account manager and a month at the top of the **Calculator** sheet. The statement shows each step of the calculation, from orders and achievement to the tier, the collection gate and the final commission, with the SQL result and the difference underneath.

### Sheets

| Sheet | Contents |
| --- | --- |
| Calculator | The statement. Two dropdowns (account manager, month); every other value is looked up from `Calc` |
| Calc | Table `tblCalc`: one row per account manager and month (60 × 24 = 1,440), with the full calculation in formula columns |
| Reconcile | Totals per account manager compared with SQL, and a one-line result |
| Settings | The rules: commission tiers (`tblTiers`), collection gate (`tblGate`) and the list of months |
| Data | Table `tblKPI`: `kpi_am_product_month.csv`, 5,760 rows (account manager × product × month) |
| SQL | Table `tblSQL`: `commission_monthly.csv`, the commission calculated in Snowflake |

### The rules

| Achievement (orders ÷ target) | Commission rate, % of new MRR sold |
| --- | ---: |
| Below 70% | 0% |
| 70% to under 100% | 30% |
| 100% to under 120% | 50% |
| 120% and above | 70% |

| Collection % in the month | Share of commission paid |
| --- | ---: |
| Below 75% | None (withheld) |
| 75% to under 85% | Half |
| 85% and above | Full |

An account manager is eligible for promotion after three months in a row at 100% achievement or more.

The rules live in tables on the **Settings** sheet, not inside formulas. Changing a rate or a threshold there recalculates every row.

### How the Calc sheet works

Each row starts from its keys (month and account manager) and builds the result column by column:

| Step | Columns | Formula |
| --- | --- | --- |
| Sum the account manager's four products for the month | sales_units, target_units, sales_mrr, revenue, collected | `SUMIFS(tblKPI[sales_units], tblKPI[month_start], $A2, tblKPI[account_manager_id], $C2)` |
| Achievement and collection % | achievement_pct, collection_pct | `ROUND(G2/H2*100, 6)` |
| Find the band | tier, rate_pct, gate, payout_pct | `XLOOKUP(I2, tblTiers[min_achievement_pct], tblTiers[rate_pct], , -1)` |
| Commission | commission_before_gate, commission | `ROUND(L2*K2/100*R2/100, 2)` |
| Explain the result | status | `IFS(K2=0, "No commission: below 70%", R2=0, "Withheld: …", R2<100, "Half paid: …", TRUE, "Paid in full")` |
| Three months at 100% or more | promotion_eligible | `COUNTIFS(tblCalc[account_manager_id], $C2, tblCalc[month_start], ">="&EDATE($A2,-2), tblCalc[month_start], "<="&$A2, tblCalc[achievement_pct], ">=100")=3` |
| Compare with SQL | sql_commission, difference | `SUMIFS(tblSQL[commission], …)` and `S2-V2` |

Some design choices:

- **Banded lookups with `XLOOKUP(…, -1)`.** Match mode `-1` returns the exact value or the next smaller one, so each tier only needs its lower bound. There are no nested `IF`s to keep in step with the rules.
- **Rounding before the lookup.** Snowflake divides with exact decimals, but Excel works in binary floating point. There, a ratio that should sit exactly on a boundary can be stored a tiny fraction below it and land in the lower band. 153 of the 1,440 rows sit exactly on a tier or gate boundary (for example 7 orders against a target of 7). Achievement and collection are therefore rounded to 6 decimals before the lookup. None of today's rows is affected, but the rounding keeps the result right when the figures change.
- **Promotion from a moving window.** `EDATE($A2, -2)` gives the start of the three-month window, and the row qualifies only when all three months are at 100% or more. The first two months of data can never qualify, as in SQL.

The statement on the **Calculator** sheet finds the chosen row once and then reads one field per line:

```
=LET(r, XMATCH(1, (tblCalc[account_manager_name]=$C$4) * (tblCalc[year_month]=$C$5)),
     INDEX(tblCalc, r, XMATCH($D7, tblCalc[#Headers])))
```

The hidden column D holds the field name for each line, so a line can be added or reordered without changing the formula.

### Reconciliation with SQL

![Reconciliation](screenshots/02_reconcile.png)

| Check | Result |
| --- | --- |
| Account managers | 60 |
| Account manager-months recalculated | 1,440 |
| Months where Excel and SQL differ | 0 |
| Total commission, December 2024 to November 2026 | 106,424,914.25 in both |
| Example: Malsha Weerasinghe, October 2026 | 11 orders against 7 (157.1%), top tier at 70% of 126,620 = 88,634; collection 82.3% → half paid, **44,317**; promotion eligible. SQL: 44,317 |

A missing or duplicated row shows up in the row count, and a wrong rule shows up as a difference. The Calculator also prints the difference for the month on screen.

| | |
| --- | --- |
| ![Calc table](screenshots/03_calc_table.png) | ![Settings](screenshots/04_settings.png) |

## Sales tracker

![Sales tracker, October 2026 selected](screenshots/05_sales_tracker.png)

A PivotTable on `tblKPI` with province and district on rows and orders and target as values. Slicers for month and product filter both the table and the chart. The screenshot shows October 2026 for all products: 605 orders against a target of 561 (107.8%), the same as the Power BI report. Kurunegala stands out at 27.3%: its channel partner left at the end of June 2026.

- **Achievement %** is a formula column beside the PivotTable, `=IFERROR(D9/E9, "")`, with colour rules: red below 70%, amber from 70% to under 100%, green at 100% or more. Excel for the web cannot add calculated fields to a PivotTable, and a formula column works here because the rows never move. The data has a row for every account manager, product and month, including months with no orders, so all 25 districts appear whatever the slicers select.
- **Orders against target** is a PivotChart grouped by province, with the target in grey so the orders stand out.

## Updating to a new month

1. Export the new figures: `python -m scripts.export_marts --no-backup`.
2. Paste `kpi_am_product_month.csv` over the `tblKPI` rows and `commission_monthly.csv` over the `tblSQL` rows. Fill the `year_month` column (`yyyy-mm` text) for the new rows.
3. Add the new month's 60 key rows to the bottom of `tblCalc`. The formula columns fill in automatically. Add the month to the months list on **Settings**, and extend the month dropdown's source range (**Data → Data Validation** on Calculator C5) to include it.
4. Refresh the Sales tracker PivotTable (**PivotTable → Refresh**) and check the Reconcile sheet still reads "All rows match SQL".
