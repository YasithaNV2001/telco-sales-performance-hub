# Power BI report

`SalesPerformance.pbix` is the sales performance report for NexaTel Lanka's enterprise sales team. It reads the Snowflake MART star schema and follows the same KPI definitions as the SQL views, so any number in the report can be checked against Snowflake. All data is simulated.

The file contains its imported data, so it opens in Power BI Desktop without a Snowflake connection.

## Pages

Each page answers one question, in the order a sales review usually runs.

| Page | Question | What it shows |
| --- | --- | --- |
| Overview | How did we do this month? | KPI cards, any KPI over 24 months (metric switch), achievement by province against 100% |
| Hierarchy | Where are we missing target? | Province → district → partner → account manager matrix, coloured against an adjustable threshold |
| AM Scorecard | Why is this person behind? | One account manager's history: achievement, orders against target, commission by month. Hidden page, opened by right-clicking an account manager → **Drill through** |
| Commission | What do we pay, and what did collections hold back? | Commission paid and held by the collection gate, by province and month; every account manager's tier and gate |
| Campaign | Did the campaigns work? | Each campaign against the months before it, with other products as a control; fibre orders and upgrades |
| Churn and collections | What risks are building? | Collection % by province, churn by product, fibre losses in Galle and Matara by reason |
| Predictions | What should we act on next month? | Expected disconnections and revenue at risk, a retention watchlist, each account manager's top cross-sell calls, and the order forecast with its 80% range |

| | |
| --- | --- |
| ![Overview](screenshots/01_overview.png) | ![Hierarchy](screenshots/02_hierarchy.png) |
| ![Account manager scorecard](screenshots/03_am_scorecard.png) | ![Commission](screenshots/04_commission.png) |
| ![Campaign](screenshots/05_campaign.png) | ![Churn and collections](screenshots/06_churn_collections.png) |
| ![Predictions](screenshots/07_predictions.png) | |

Pages with a month filter are set to October 2026; Campaign and Churn and collections show every month, and Predictions looks ahead to December. The scorecard is Malsha Weerasinghe's, the account manager used in the checks below.

## Model

- **Import mode** from `TELCO_DB.MART`: 5 dimensions, 5 facts, plus the `COMMISSION_MONTHLY` and `CAMPAIGN_RESULTS` views. The Predictions page adds `CHURN_SCORES`, `CROSS_SELL_LIST` and the `FORECAST_CHART` view from `TELCO_DB.ML`. Import keeps the report fast, uses no warehouse credits while browsing, and keeps working when the Snowflake account is off.
- **Star relationships**: 29 many-to-one, single-direction relationships from the facts to the dimensions (22 for the marts, 7 for the model results). The model results are not related to the calendar: they describe next month, so the report's month filters should not hide them. Payments are related to the calendar on **invoice date**, so collection % counts what was billed in a month and paid by its due date, as in SQL.
- **Sales hierarchy** (province → district → partner → account manager) lives on `DIM_ACCOUNT_MANAGER`, so every measure drills the same way.
- **Measures** sit in their own `KPI` table and are defined in [`measures.dax`](measures.dax). Ratios divide summed parts, so they are correct at every level of the hierarchy.
- **Metric** is a field parameter that switches the Overview trend between six KPIs.
- **Achievement Threshold** is a what-if parameter (50%–150%). Its slider values are built by adding 0.05 repeatedly, so 1.00 is stored as 1.0000000000000004; the measures round it to two decimals so an account manager at exactly 100% counts as on target.
- **Theme**: [`theme.json`](theme.json) sets the colours, fonts and panel style for every page.

## Checks against Snowflake

| Check | Result |
| --- | --- |
| October 2026, all regions: orders, achievement, revenue, collection %, churn, commission | 605 · 107.8% · 616,364,776.50 · 90.3% · 0.90% · 4,713,186.50, equal to `MART.KPI_HIERARCHY_MONTH` and `MART.COMMISSION_MONTHLY` |
| Corporate Mobile, September 2026 | 121 orders · 76.6% · 432,317,000 · 92.2% · 0.83%, equal to `MART.KPI_AM_PRODUCT_MONTH` |
| Account managers at 100% or more, October 2026 | 34 of 60, equal to the count in SQL |
| Drill-through | Opens the scorecard for the chosen account manager, for example Malsha Weerasinghe: 117.0% achievement, 1,446,574 commission, 8 promotion-eligible months |
| Predictions page, December 2026 | 25,073 lines scored, 2,507 high-risk, 241.5 expected disconnections, 3,149,402 revenue at risk, 2,291,237 expected add-on revenue, 578 orders forecast, equal to the `TELCO_DB.ML` tables |

The four queries in [`dax_queries.dax`](dax_queries.dax) are saved in the report's DAX query view, each with a Snowflake counterpart, so these checks can be repeated after a refresh.

## Refreshing the data

Refresh uses the Snowflake connector with key-pair sign-in as the `SVC_TELCO` service user (role `TELCO_DEV`, warehouse `TELCO_WH`, database `TELCO_DB`). Credentials are not stored in the file: Power BI asks for the private key and its passphrase on the first refresh on each computer. If the newer Get Data window rejects the key-pair sign-in, enter it under **File → Options and settings → Data source settings → Edit Permissions → Edit** instead.

Without Snowflake, the same tables are available as Parquet files from `python -m scripts.export_marts`, which can replace the Snowflake source in Power Query.
