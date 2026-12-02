# Snowflake setup

SQL for the `TELCO_DB` warehouse, numbered in the order it runs. Run each script in a Snowsight worksheet with **Run all**. Every script is safe to run again.

| Script | Creates |
| --- | --- |
| `01_setup.sql` | Spending cap, `TELCO_WH` warehouse, `TELCO_DB` database with four layers, `TELCO_DEV` role |
| `02_service_user.sql` | `SVC_TELCO` service user with key-pair login, used by Python and Power BI |
| `03_raw_objects.sql` | CSV and JSON file formats, the `RAW.LANDING` stage, one raw table per file type, and `RAW.MANIFEST` |
| `04_raw_reconcile.sql` | `RAW.LOAD_RECONCILIATION` view: every delivered file's row count compared with the manifest |
| `05_clean.sql` | `CLEAN.DISTRICT_NAME_MAP` and 13 typed, de-duplicated views with the same names as the raw tables |
| `06_dq_checks.sql` | `CLEAN.DQ_RESULTS`: one row per data quality check per run, and a per-table row reconciliation |
| `07_marts.sql` | The MART star schema: 7 dimensions and 6 facts, built in full from CLEAN |
| `08_kpi_views.sql` | Monthly KPIs per account manager and product, and at every level of the sales hierarchy (`GROUP BY ROLLUP`) |
| `09_commission.sql` | Commission settings tables and `COMMISSION_MONTHLY`: one row per account manager per month |
| `10_campaign.sql` | `CAMPAIGN_RESULTS`: each campaign against the months just before it |
| `11_monthly_merge.sql` | Monthly update: merges one month's delivery into the marts; a second run changes nothing |
| `12_ml_tables.sql` | `ML` tables for churn scores, the cross-sell list and the sales forecast, a load log, and the `FORECAST_CHART` view |

In Snowsight, **Ctrl+Shift+Enter** runs the whole file; **Ctrl+Enter** runs only the statement under the cursor.

## Layers

| Schema | Holds |
| --- | --- |
| `RAW` | Files exactly as delivered, every column as text |
| `CLEAN` | Typed, de-duplicated and standardised tables, plus data quality results |
| `MART` | Star schema and KPI views for reporting |
| `ML` | Model scores and forecasts written back from Python |

## Access

```text
ACCOUNTADMIN ── SYSADMIN ── TELCO_DEV ──┬── your login (daily work in Snowsight)
                                         └── SVC_TELCO (scripts and Power BI, key pair only)
```

`TELCO_DEV` creates and owns every table and view inside the four layers, but it cannot drop the database or a schema, or add new schemas. The admin roles are used only for setup.

## Cost guards

- A 50-credit cap on the whole account: an email at 75%, warehouses suspend at 100%, and running queries stop at 110%.
- `TELCO_WH` is X-Small (1 credit per running hour), pauses after 60 seconds idle, and cancels any query that runs longer than 30 minutes.

## Key pair for SVC_TELCO

Run in Git Bash. The keys go in your user folder, outside the repo. The passphrase is typed without being shown and never lands in the shell history.

```bash
mkdir -p ~/.snowflake_keys && cd ~/.snowflake_keys
read -rs -p "New key passphrase: " KEY_PASS && echo && export KEY_PASS
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -aes-256-cbc -pass env:KEY_PASS -out rsa_key.p8
openssl pkey -in rsa_key.p8 -passin env:KEY_PASS -pubout -out rsa_key.pub
unset KEY_PASS
grep -v "PUBLIC KEY" rsa_key.pub | tr -d '\r\n' | clip
```

The last line copies the public key body to the clipboard, ready to paste into `02_service_user.sql`.

## Connecting from Python

Copy `.env.example` to `.env`, fill in the values, then run from the project root:

```bash
python -m scripts.test_connection
```

It prints the session's user, role, warehouse and database, and checks each against `.env`. If login fails, compare the key fingerprint it prints with `RSA_PUBLIC_KEY_FP` from `DESC USER SVC_TELCO`.

## Loading the raw files

After `03_raw_objects.sql`, load the files produced by `python -m generator.generate`:

```bash
python -m scripts.load_raw                   # reference files + Dec 2024 to Oct 2026
python -m scripts.load_raw --month 2026-11   # the held-back month, loaded later as an update
```

Before uploading, the loader checks every file against the manifest (file names, SHA-256 and the field count of every row) and every header against its raw table. It then uploads each month folder to `@RAW.LANDING` and runs one `COPY INTO` per table. Snowflake remembers which files each table has loaded, so running the loader again loads nothing twice.

Raw tables store every value as text, exactly as delivered, plus three audit columns: `_SOURCE_FILE`, `_FILE_ROW` and `_LOADED_AT`. Then run `04_raw_reconcile.sql`: every table should show `OK`.

## Cleaning and data quality

`05_clean.sql` builds the CLEAN layer as views over RAW, so it always reflects the latest load without a refresh step. The views convert types, read both date formats, turn text amounts into numbers, map district spellings to codes, fill missing account managers from the customer record and keep one row per key. Rows with problems that can't be fixed are kept and flagged (`IS_BAD_AMOUNT`, `IS_LATE_ARRIVING`, `IS_ORPHAN_CUSTOMER`), so reports decide whether to exclude them.

`06_dq_checks.sql` runs the named checks and appends the results to `CLEAN.DQ_RESULTS`. Its last query shows, for every table, raw rows − removed rows = clean rows. The results of the first run are explained in [docs/data_quality_report.md](../docs/data_quality_report.md).

## Star schema

`07_marts.sql` builds the MART layer that Power BI, Excel and the notebooks read:

| Dimensions | Facts (grain) |
| --- | --- |
| `DIM_DATE`, `DIM_GEOGRAPHY`, `DIM_CHANNEL_PARTNER`, `DIM_ACCOUNT_MANAGER`, `DIM_CUSTOMER`, `DIM_PRODUCT`, `DIM_CAMPAIGN` | `FACT_SALES_ORDERS` (order), `FACT_TARGETS` (account manager × product × month), `FACT_INVOICES` (subscription × month), `FACT_PAYMENTS` (payment), `FACT_DISCONNECTIONS` (ended subscription), `FACT_SUPPORT_TICKETS` (ticket) |

Every fact carries an account manager, and `DIM_ACCOUNT_MANAGER` holds the whole sales hierarchy (province → district → channel partner → account manager), so every measure rolls up the same way. Tables that grow each month are built from `SRC_` views; the monthly update merges a new month from the same views, so the full build and the update can't drift apart.

## KPIs

`08_kpi_views.sql` defines the KPIs once, in SQL:

| KPI | Definition |
| --- | --- |
| Sales | Orders booked in the month, and their new monthly recurring revenue (MRR) |
| Achievement % | Orders ÷ target orders |
| Revenue | Amount invoiced in the month |
| Collection % | Payments for the month's invoices received by the due date ÷ revenue |
| Active base | Subscriptions invoiced in the month |
| Churn rate % | Disconnections in the month ÷ active base |
| Productivity | Orders per account manager |

`KPI_HIERARCHY_MONTH` produces every level (account manager, partner, district, province, all regions) from one `GROUP BY ROLLUP`, computing each ratio from summed parts rather than averaging ratios. The script ends by checking that, every month, the all-regions total equals both the sum of the districts and the fact tables.

## Commission and campaigns

`09_commission.sql` pays each account manager a share of the new MRR they sold, at a rate set by their achievement, then applies a collection gate:

| Achievement | Rate | | Collection % | Payout |
| --- | --- | --- | --- | --- |
| below 70% | 0% | | below 75% | none |
| 70% to under 100% | 30% | | 75% to under 85% | half |
| 100% to under 120% | 50% | | 85% and above | full |
| 120% and above | 70% | | | |

Both tables live in Snowflake (`COMMISSION_TIERS`, `COMMISSION_COLLECTION_GATE`), so changing a rate means changing one row. An account manager is eligible for promotion after three months in a row at 100% or more.

`10_campaign.sql` compares each campaign with the same number of months just before it. Other products over the same months act as a control, so seasonal swings that move every product are netted out of the lift.

## Monthly update

A new month arrives as one folder of files. To add it:

```bash
python -m scripts.load_raw --month 2026-11
```

then set `delivery_month` in `11_monthly_merge.sql` and run it. The CLEAN views pick up the new raw rows at once. Each `MERGE` reads the month's rows from the same `SRC_` view as the full build: new keys are inserted, changed rows (a different `_ROW_HASH`) are updated, and unchanged rows are left alone. A second run reports 0 inserted and 0 updated. The KPI, commission and campaign views read the marts, so they include the new month as soon as the merge finishes.

Rows are merged by the folder they arrived in, not by their date, so late-arriving rows are picked up too. October payments delivered in the November file are added to October, where they belong.

## Model results

The analysis notebooks (see [notebooks/README.md](../notebooks/README.md)) save next month's results to `data/predictions/`. After `12_ml_tables.sql`, load them with:

```bash
python -m scripts.write_predictions --check   # check the files only
python -m scripts.write_predictions           # check, then load
```

Before connecting, the loader checks each file: the expected columns, no empty values, no duplicate keys, probabilities between 0 and 1, and a single score month. Each file then replaces its month's rows in one transaction (delete, insert, log, commit), so loading the same files twice leaves the tables unchanged. Every load is logged in `ML.MODEL_RUNS` with the file's SHA-256, and the rows are counted again before the run reports success.

| Table | One row per |
| --- | --- |
| `CHURN_SCORES` | Live subscription: chance of disconnection next month, risk band, main reason and monthly bill |
| `CROSS_SELL_LIST` | Broadband account and product it does not hold: chance of buying, expected monthly revenue, rank in the account manager's book |
| `SALES_FORECAST` | Product and month ahead, with an 80% range |
| `MODEL_RUNS` | Load: table, month, rows and file fingerprint |

`FORECAST_CHART` puts actual and forecast orders side by side for the Power BI line chart.
