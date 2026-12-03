# Telco Sales Performance Hub

> **All data in this project is simulated.** NexaTel Lanka is a fictional company, and no figure here is a real business result.

End-to-end sales performance analytics for the enterprise sales team of a telco: simulated source systems, a Snowflake warehouse, a Power BI report, Excel tools for commission and tracking, machine learning models, and the weekly and monthly reports a sales team actually reads.

## At a glance

- **Data:** 24 months of sales, billing, payments, disconnections and support tickets for about 15,000 business customers and 60 account managers, 1.2 million rows in all, simulated in Python with four business events planted in it.
- **Warehouse:** Snowflake in four layers (RAW → CLEAN → MART → ML), with row counts reconciled at every step, 61 data quality checks, and a monthly update that can be re-run safely.
- **Reporting:** a 7-page Power BI report, and an Excel commission calculator that matches the SQL result in all 1,440 account-manager months.
- **Analysis and ML:** a revenue drop analysis, churn and cross-sell models tested on months they never saw, a sales forecast, and a check of the churn method on real public data.
- **Outputs:** a weekly review, a four-slide monthly pack, a campaign update email and a log of ad-hoc requests.

## The business problem

NexaTel Lanka's enterprise division sells Business Fibre, Business Wireless Broadband, Business TV and Corporate Mobile to companies across Sri Lanka. Sixty account managers work through 30 channel partners in 25 districts and 9 provinces, each with monthly order targets and commission. Sales leadership needs one place to answer eight questions:

| # | Question | Answered in |
| --- | --- | --- |
| 1 | Are we on target? | Power BI: Overview |
| 2 | Where, and who, is falling behind? | Power BI: Hierarchy and account manager scorecard; weekly review |
| 3 | What commission do we pay, and is it right? | Power BI: Commission; Excel commission calculator |
| 4 | Did the Fibre Upgrade campaign work? | Power BI: Campaign; campaign update email |
| 5 | Where is revenue falling while the total still grows? | Revenue drop notebook |
| 6 | Which customers are about to leave? | Churn model; Power BI: Predictions |
| 7 | Which customers should be offered TV or mobile? | Cross-sell model |
| 8 | How many orders should we plan for? | Sales forecast |

## Architecture

![Architecture: simulated source files, the Snowflake layers, and the tools that read them](docs/architecture.png)

1. **Simulated source.** A Python generator produces two years of monthly files with deliberate defects (duplicate rows, misspelt districts, two date formats, amounts stored as text, late-arriving payments), and a manifest of row counts and known defects.
2. **Warehouse.** Python loads the files into Snowflake's RAW layer. SQL turns them into clean, checked views (CLEAN) and a star schema with KPI, commission and campaign views (MART). A new month is added with `MERGE`; running it twice changes nothing.
3. **Reporting and analysis.** Power BI and the notebooks read the marts. Excel works from small exported CSVs. Model results are written back to an ML schema, which the report's Predictions page reads.

## The eight questions, answered

Where a report page has a month filter, the screenshots show October 2026, the latest month whose bills have all fallen due. They follow one account manager, Malsha Weerasinghe in Hambantota, from the sales hierarchy to her scorecard and her commission statement.

### 1. Are we on target?

The Overview page shows one month against target, with a trend that switches between six measures. October 2026, shown below, was the strongest month of the two years: 605 orders against a target of 561 (107.8%), LKR 616m invoiced, 90.3% of bills paid on time and churn of 0.90%. By province, Southern reached 200% of target, while Uva (71%) and North Western (72%) were furthest behind. November, the latest month, closed at 556 orders against 561 (99.1%), with revenue 13% above November 2025.

![Power BI overview, October 2026](powerbi/screenshots/01_overview.png)

### 2. Where, and who, is falling behind?

The Hierarchy page drills from province to district, partner and account manager, and colours each row green or red against an adjustable threshold. In October, shown below at a threshold of 100%, 34 of 60 account managers (57%) reached target. Results vary even inside Southern, the best province. At Matara's partner, Pinnacle Networks, Lahiru Munasinghe reached 414% of target while Kavitha Nanayakkara was at 86%. Hambantota, where Malsha Weerasinghe is the only account manager, sold 11 orders against a target of 7 (157%).

![Power BI hierarchy, October 2026](powerbi/screenshots/02_hierarchy.png)

Right-clicking an account manager opens their scorecard. Over the two years, Malsha reached 117% of target and qualified for promotion review in 8 months. She fell below 70% of target in only two months, but late payments by her customers halved her commission in 14 of the 24.

![Account manager scorecard for Malsha Weerasinghe](powerbi/screenshots/03_am_scorecard.png)

The weakest spot is a district, not a province: Kurunegala, in North Western, lost its channel partner in June 2026 and sold 9 orders against a target of 33 in October and 5 in November. The weekly review adds Colombo, where 8 of 12 account managers were behind for November at the last review.

### 3. What commission do we pay, and is it right?

Account managers earn a share of the new monthly revenue they sell, at a rate set by their achievement, and the payout is cut when their customers pay late. Malsha's October shows both rules at work. At 157% of target she reached the top tier, 70% of LKR 126,620 of new monthly revenue, or LKR 88,634. But only 82.3% of her customers' bills were paid on time, so half was paid: LKR 44,317.

Snowflake calculates commission in SQL. An Excel workbook recalculates it independently with `XLOOKUP`, `SUMIFS` and `IFS`, and compares every result with SQL. Both give LKR 106,424,914.25 over two years, with no difference in any of the 1,440 account-manager months ([reconciliation sheet](excel/screenshots/02_reconcile.png)).

![Excel commission statement for Malsha Weerasinghe, October 2026](excel/screenshots/01_calculator.png)

### 4. Did the Fibre Upgrade campaign work?

Only partly. Fibre orders rose 27% in September and October. Other products grew 13% over the same months, so about 14 points came from the campaign, and upgrades from wireless broadband nearly tripled. But new fibre revenue was flat, the 20% discount costs LKR 1.07m a month, and orders fell back in November.

![Power BI campaign page](powerbi/screenshots/05_campaign.png)

### 5. Where is revenue falling while the total still grows?

Revenue grew every month for two years, and that growth hid two real falls. Splitting each month's change into new sales, upgrades, losses and price changes finds both:

- **Galle and Matara fibre** has been losing about LKR 290,000 a month since a rival offer arrived in August 2026.
- **Kurunegala** has been drifting down since its partner left.

Neither shows at province level.

![Revenue bridge for Galle and Matara fibre, and for Kurunegala](docs/images/revenue_falls.png)

### 6. Which customers are about to leave?

A gradient boosting model scores every live line each month. It was tested on September to November 2026, after training only on earlier months: its riskiest 10% of lines held 25.5% of the lines that actually left. A simple rule reached 22%, and a ceiling built from the simulation's own rules reached about 30%. The model picked up the rival offer within two months. For December it expects 241 disconnections and LKR 3.15m of monthly revenue at risk. The Predictions page lists the lines, with a reason an account manager can act on.

![Power BI predictions page](powerbi/screenshots/07_predictions.png)

### 7. Which customers should be offered TV or mobile?

Whether a broadband customer adds TV or mobile depends mostly on their account manager, not on the customer: monthly take-up ranges from 0.7% to 2.6% across account managers but barely differs by segment. So each account manager's list is ranked by expected value. A corporate mobile add-on is worth about 40 times one for a micro business.

![Take-up by segment and by account manager](docs/images/cross_sell_by_manager.png)

### 8. How many orders should we plan for?

About 578 orders in December, 507 in January and 480 in February. The forecast is Holt-Winters, started from a seasonal pattern shared across the four products, because two years is too short to learn one per product. In testing it was 12% off one month ahead, against 15% for "same month last year".

![Order forecast by product with 80% ranges](docs/images/sales_forecast.png)

## What the data revealed

Four business events were planted in the simulation, so the analysis can be checked against a known answer. Each one was found from the data:

| Planted event | How it was found | Size |
| --- | --- | --- |
| Kurunegala partner exit, July 2026 | Hierarchy drill-down, revenue bridge | Orders fell from 35 to 7 a month |
| Rival fibre offer in Galle and Matara, August 2026 | Revenue bridge, churn model | Fibre churn rose from 0.8% to 4–5% a month; about LKR 290,000 a month of revenue lost |
| Eastern collections slowdown, September to November 2026 | Churn and collections page, commission gate | Bills paid on time fell from about 90% to 74–80% |
| Fibre Upgrade campaign, September to October 2026 | Campaign analysis, with other products as a control | Orders +27%, about 14 points from the campaign; revenue flat |

The analysis also found the January 2026 price rise in the bills, and the extra churn that followed it for one quarter.

## How the numbers are checked

- **Loading:** every file's row count and SHA-256 are checked against the manifest, and the RAW tables are reconciled to it.
- **Data quality:** 61 checks run each time, and every removed or flagged row matches a defect the generator recorded ([report](docs/data_quality_report.md)).
- **KPIs:** every level of the sales hierarchy adds up to the all-regions total, every month.
- **Reports:** the Power BI measures were checked against the SQL views, and the Excel commission matches SQL in 1,440 of 1,440 rows.
- **Models:** tested only on months they were not trained on, against a rule of thumb and a ceiling. The churn method was also tested on IBM's public telecom churn data (ROC-AUC 0.845).

## Tech used

| Area | Tools and techniques |
| --- | --- |
| Data simulation | Python 3.12, pandas, NumPy |
| Warehouse | Snowflake: stages and `COPY`, views, `QUALIFY`, `GROUP BY ROLLUP`, `MERGE`, resource monitor, key-pair service user |
| Reporting | Power BI: star schema, DAX, field and what-if parameters, drill-through. Excel: `XLOOKUP`, `SUMIFS`, `IFS`, `LET`, PivotTables, slicers |
| Analytics and ML | scikit-learn (logistic regression, gradient boosting), SHAP, statsmodels (Holt-Winters, SARIMA), matplotlib |
| Business documents | python-pptx with native charts, LibreOffice for PDF copies |
| Workflow | Git and GitHub: one branch and pull request per stage of the build |

## Repository map

```text
generator/   Python simulation of the source systems
snowflake/   SQL scripts 01–12: setup, raw objects, cleaning, data quality, marts,
             KPIs, commission, campaign, monthly merge, ML tables
scripts/     Loading, exports, model write-back and report building
analytics/   Shared code for the notebooks: data access, charts, models
notebooks/   00 generator checks; 01–06 analysis and models
powerbi/     The report, its DAX measures and theme
excel/       Commission calculator and sales tracker
reports/     Weekly review, monthly pack and campaign email
adhoc/       Ad-hoc request log and its SQL
docs/        Data dictionary, data quality report, architecture diagram
data/        100-row samples and summary exports (raw data and backups stay out of Git)
```

## How to run it

You need Python 3.12, a Snowflake account (a free trial is enough), Power BI Desktop and Excel. LibreOffice is optional and only makes the PDF copy of the monthly pack. Each folder's README has the details.

1. **Python environment** (Windows; on macOS or Linux use `source .venv/bin/activate`):
   ```bash
   py -3.12 -m venv .venv
   .venv\Scripts\activate
   python -m pip install -r requirements.txt
   ```
2. **Simulate the data**: `python -m generator.generate` writes 197 files to `data/raw/` in about a minute. The same seed gives the same files every time.
3. **Set up Snowflake**:
   - Run `snowflake/01_setup.sql` and `02_service_user.sql` in Snowsight.
   - Make the key pair as shown in [snowflake/README.md](snowflake/README.md).
   - Copy `.env.example` to `.env`, fill it in, and check with `python -m scripts.test_connection`.
4. **Load and build**:
   - Run `03_raw_objects.sql`, then `python -m scripts.load_raw`, then scripts `04` to `10` in order.
   - To add the held-back month, run `python -m scripts.load_raw --month 2026-11`, then `11_monthly_merge.sql`.
5. **Export**: `python -m scripts.export_marts` writes the CSVs for Excel and a local Parquet backup.
6. **Analyse**:
   - Run the notebooks in order ([notebooks/README.md](notebooks/README.md)).
   - Then run `12_ml_tables.sql` and `python -m scripts.write_predictions`.
7. **Report**:
   - Open `powerbi/SalesPerformance.pbix`. Its data is included; a refresh needs the key pair, see [powerbi/README.md](powerbi/README.md).
   - Open the workbooks in `excel/`.
   - Run `python -m scripts.build_reports` to rebuild the weekly review and monthly pack.

## Next steps

- **Real data:** replace the generator with extracts from billing and CRM. The warehouse, checks and reports stay the same.
- **Automation:** schedule the monthly cycle (load, merge, checks, exports, model scoring) with alerts when a check fails.
- **Targets:** set revenue targets from the value of recent orders, not from the installed base ([request AR-09](adhoc/request_log.md#ar-09)).
- **Models:** give the forecast the campaign calendar as an input, and give the cross-sell model usage data so it can rank customers within one account manager's book.
- **Sharing:** publish the report to the Power BI service, with row-level security by region.
