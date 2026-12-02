# Notebooks

Analysis of NexaTel Lanka's enterprise sales, from first checks to the models behind the Power BI Predictions page. All data is simulated. Each notebook ends with **What this means**: three plain points for the sales team.

| Notebook | Question |
| --- | --- |
| `00_generator_checks` | Does the simulated raw data hold the patterns and defects it should? |
| `01_eda` | How is the business growing, how do sales move through the year, how far do account managers differ, and where are TV and mobile take-up gaps? |
| `02_revenue_drop` | What made up each month's revenue change, and where is revenue falling while the total still grows? |
| `03_churn_by_product` | Which lines are most likely to be disconnected next month, and why? |
| `04_cross_sell` | Which broadband accounts should each account manager offer TV or mobile first? |
| `05_forecast` | How many orders should each product expect in the next three months? |
| `06_real_data_check` | Does the churn method hold up on real customers (IBM's public telecom churn sample)? |

## How they work

- **Data.** The notebooks read the Snowflake MART layer through `analytics.data`. The first read of a table is cached in `data/cache/`, so re-runs are fast and use no warehouse credits. If Snowflake is not reachable, the newest backup in `data/backup/` is used instead (made by `python -m scripts.export_marts`).
- **Shared code.** Data access, the chart style and the model building blocks live in the `analytics/` package, so the notebooks hold the analysis and the code can be reused and tested.
- **Testing models the way they are used.** Churn and cross-sell models are retrained every month on all earlier months and scored on the next month, which they have never seen. Each model is compared with a simple rule of thumb and, where the data allows, with a ceiling: the best any model could be expected to do.
- **Results.** Notebooks 03 to 05 save next month's churn scores, cross-sell list and order forecast to `data/predictions/`. `python -m scripts.write_predictions` loads them into Snowflake's `ML` schema, where the Power BI report reads them.

## Main results (test months September to November 2026)

| Model | Baseline | Model | Measure |
| --- | --- | --- | --- |
| Churn, gradient boosting | 22.0% | 25.5% | Share of next month's disconnections in the riskiest 10% of lines |
| Cross-sell, logistic regression | 6.5% | 16.2% | Share of next month's add-on sales in the top 10% of accounts |
| Order forecast, Holt-Winters | 15.3% | 12.1% | Average error one month ahead (lower is better) |
| Churn method on IBM's real data | 0.797 | 0.845 | ROC-AUC, 5-fold cross-validation |

## Running them

From the project root, with the virtual environment active, open a notebook in VS Code and choose **Run All**. `00_generator_checks` reads `data/raw/` (create it with `python -m generator.generate`); the others need either Snowflake access through `.env` or a backup in `data/backup/`. `06_real_data_check` downloads IBM's sample once into `data/external/` and checks its SHA-256 before use.
