# Data quality report

This report covers the raw data loaded so far: the reference files and the monthly files from December 2024 to October 2026 (189 files, 1,152,916 rows). November 2026 is held back to be loaded later as a monthly update.

The cleaning rules are in [`snowflake/05_clean.sql`](../snowflake/05_clean.sql) and the checks in [`snowflake/06_dq_checks.sql`](../snowflake/06_dq_checks.sql). Each run of the checks appends one row per check to `CLEAN.DQ_RESULTS`. The figures below come from the run of 1 December 2026.

All data in this project is simulated. The source extracts were deliberately produced with defects, and the numbers of rows affected by each defect are recorded in `data/raw/manifest.json`. The last section reconciles every finding with those counts.

## Before and after

Only exact duplicate copies are removed. Every other problem is fixed in place or flagged, so for every table: raw rows − removed rows = clean rows.

| Table | Raw rows | Removed | Clean rows |
| --- | ---: | ---: | ---: |
| GEOGRAPHY | 25 | 0 | 25 |
| CHANNEL_PARTNERS | 30 | 0 | 30 |
| ACCOUNT_MANAGERS | 60 | 0 | 60 |
| PRODUCTS | 4 | 0 | 4 |
| CAMPAIGNS | 3 | 0 | 3 |
| CUSTOMERS | 15,002 | 0 | 15,002 |
| SUBSCRIPTIONS | 31,261 | 0 | 31,261 |
| SALES_ORDERS | 11,286 | 112 | 11,174 |
| TARGETS | 5,520 | 0 | 5,520 |
| INVOICES | 520,411 | 0 | 520,411 |
| PAYMENTS | 507,003 | 5,001 | 502,002 |
| DISCONNECTIONS | 5,369 | 0 | 5,369 |
| SUPPORT_TICKETS | 56,942 | 0 | 56,942 |
| **Total** | **1,152,916** | **5,113** | **1,147,803** |

## Checks that found problems

| Table | Check | Rows | What the clean layer does |
| --- | --- | ---: | --- |
| SALES_ORDERS | `duplicate_rows` | 112 | Removed. The same order was extracted twice; the copies are identical (`conflicting_duplicates` = 0). |
| PAYMENTS | `duplicate_rows` | 5,001 | Removed, as above. |
| SALES_ORDERS | `day_first_dates` | 223 | Parsed. Dates arrive as `2026-03-14` or `14/03/2026`; the second form is read day first, so `12/06/2025` becomes 12 June 2025. |
| SALES_ORDERS | `missing_account_manager` | 110 | Filled from the customer's account manager. This is safe here: in all 11,064 orders that do have an account manager, it equals the customer's. `ACCOUNT_MANAGER_SOURCE` records where each value came from. |
| PAYMENTS | `text_amounts` | 10,077 | Parsed. Amounts written with thousands separators, such as `3,000.00`, are read as numbers. |
| PAYMENTS | `bad_amounts` | 507 | Flagged with `IS_BAD_AMOUNT` (245 zero, 262 negative). Kept for audit, but left out of collected amounts. |
| CUSTOMERS | `district_name_variants` | 295 | Standardised through `CLEAN.DISTRICT_NAME_MAP`. 235 differ only in case or spaces (`COLOMBO`, `colombo`, ` Colombo `); 60 are misspellings (`Colmbo`, `Kurunagala`). The original text stays in `DISTRICT_AS_DELIVERED`. |
| SUPPORT_TICKETS | `orphan_customer_ids` | 55 | Flagged with `IS_ORPHAN_CUSTOMER`. The customer ID doesn't exist, so the ticket can't be linked to an account, but it still counts as support workload. |

## Checks that found nothing

These checks guard against problems that would otherwise pass silently. All returned 0:

- `rows_lost_or_added` (13 tables): the clean views neither lose nor duplicate rows through their joins.
- `unreadable_values` (12 tables): every date and number present in the raw data was converted, including both date formats and the text amounts.
- `orphan_rows` (11 tables): every code points to an existing record, apart from the flagged ticket customers above. Covered links: customer, account manager, partner, district, product, subscription, replaced subscription, invoice and campaign.
- `conflicting_duplicates`: no order or payment ID was delivered twice with different values.
- `unmapped_districts` and `duplicate_map_keys`: every district spelling maps to exactly one district.
- `bad_amounts` on invoices: no zero, negative or missing invoice amounts.
- `late_arriving_rows`: no payment has yet arrived in a later month's file. This will change when November is loaded (see below).

## Reconciliation with the source defect counts

The manifest counts each defect across all 24 months. The difference from the findings above is exactly the share sitting in the held-back November file:

| Defect rule (manifest) | Found, Dec 2024 – Oct 2026 | In the November file | Total | Manifest |
| --- | ---: | ---: | ---: | ---: |
| `sales_orders.duplicate_rows` | 112 | 5 | 117 | 117 |
| `sales_orders.missing_account_manager` | 110 | 7 | 117 | 117 |
| `sales_orders.day_first_dates` | 223 | 12 | 235 | 235 |
| `payments.duplicate_rows` | 5,001 | 268 | 5,269 | 5,269 |
| `payments.text_amounts` | 10,077 | 461 | 10,538 | 10,538 |
| `payments.zero_or_negative_amounts` | 507 | 20 | 527 | 527 |
| `payments.late_october_rows_in_november_file` | 0 | 487 | 487 | 487 |
| `customers.district_name_variants` | 295 | 9 | 304 | 304 |
| `support_tickets.orphan_customer_ids` | 55 | 5 | 60 | 60 |

When November is loaded, the checks should find the November column on top of today's figures. That includes 487 October payments that arrive late in the November file, which `late_arriving_rows` will flag.

## After the November delivery

November 2026 was then loaded as a monthly update: `python -m scripts.load_raw --month 2026-11`, then [`snowflake/11_monthly_merge.sql`](../snowflake/11_monthly_merge.sql). With all 197 files in, the checks were run again:

- Raw rows − removed rows = clean rows for every table: 1,207,841 − 5,386 = 1,202,455.
- Every finding now equals the manifest total exactly: 117 and 5,269 duplicate orders and payments, 117 missing account managers, 235 day-first dates, 10,538 text amounts, 527 bad amounts, 304 district spellings and 60 unknown ticket customers.
- `late_arriving_rows` flags the 487 October payments that arrived in the November file. They carry their real payment dates, so they count towards October, raising its on-time collection rate from 88.9% to 90.3%. October figures reported before the November delivery are therefore slightly low, which is why collection reports should be read once the following month's file is in.
- All checks that should find nothing still return 0.
