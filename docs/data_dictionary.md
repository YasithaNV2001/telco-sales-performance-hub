# Data dictionary

All data in this project is simulated. The Python package in `generator/` produces it from a fixed random seed, so every run creates identical files. NexaTel Lanka is a fictional company.

## Overview

| File | Folder | One row = | Primary key | Approx. rows |
| --- | --- | --- | --- | --- |
| `geography.csv` | reference | a district and its province | `district_code` | 25 |
| `channel_partners.csv` | reference | a channel partner and the district it covers | `partner_id` | 30 |
| `account_managers.csv` | reference | an account manager and their partner | `account_manager_id` | 60 |
| `products.csv` | reference | a product and its fee range | `product_code` | 4 |
| `campaigns.csv` | reference | a sales promotion | `campaign_id` | 3 |
| `customers.csv` | monthly | a business account | `customer_id` | 15,000 |
| `subscriptions.csv` | monthly | one product held by one customer | `subscription_id` | 32,000 |
| `sales_orders.csv` | monthly | a new activation or an upgrade | `order_id` | 12,500 |
| `targets.csv` | monthly | an account manager's target for one product in one month | `target_month` + `account_manager_id` + `product_code` | 5,760 |
| `invoices.csv` | monthly | one month's bill for one subscription | `invoice_id` | 550,000 |
| `payments.csv` | monthly | a payment against an invoice | `payment_id` | 530,000 |
| `disconnections.csv` | monthly | a lost subscription, with its reason | `disconnection_id` | 6,000 |
| `support_tickets.csv` | monthly | a fault report or request from a customer | `ticket_id` | 60,000 |

Exact row counts for every file are written to `data/raw/manifest.json` on each run.

## File layout

```text
data/raw/
├── manifest.json          row count and SHA-256 hash of every file
├── reference/             reference files, written once
└── YYYY-MM/               one folder per month, 2024-12 to 2026-11
```

- Each monthly file holds the rows whose event date falls in that month: customers who joined, subscriptions that started, orders placed, targets set, invoices issued, payments received, disconnections and tickets opened.
- The first folder, `2024-12`, also holds the **opening position**: every customer and every active subscription that existed before December 2024.

## Conventions

| Item | Rule |
| --- | --- |
| File format | CSV, UTF-8, comma-separated, one header row; values containing commas are quoted |
| Dates | ISO format `YYYY-MM-DD` |
| Money | Sri Lankan rupees (LKR), 2 decimal places, no thousands separator |
| Missing values | Empty field = missing or not applicable |
| IDs | Text with a fixed prefix and zero-padding, e.g. `C00042` |

## Relationships

```text
geography ──< channel_partners ──< account_managers ──< customers ──< subscriptions ──< invoices ──< payments
                                         │                  │              │
                                         ├──< targets       │              ├──< disconnections
                                         └──< sales_orders >┘              └──< support_tickets
products ──< subscriptions, sales_orders, targets, invoices, campaigns
campaigns ──< sales_orders
```

`A ──< B` means one row in A relates to many rows in B.

## Business rules

- **Sales hierarchy:** province → district → channel partner → account manager → customer. Each customer is looked after by one account manager, from a partner in the customer's district.
- **Orders:** a `New` order starts a new subscription. An `Upgrade` order moves a customer from Business Wireless Broadband to Business Fibre. It starts a fibre subscription and ends the wireless one on the same day. An upgrade is not a disconnection.
- **Order owner:** the account manager on an order is the customer's account manager on the order date.
- **Subscription end:** a subscription ends either by disconnection or by being replaced in an upgrade.
- **Billing:** on the 1st of every month, each subscription active that day gets one invoice covering that month. The invoice is due 30 days later. Amount = monthly fee × quantity.
- **Fees:** Corporate Mobile is charged per connection; the other products are charged per line. Fees can change after a price revision, and the invoice always uses the fee in force that month.
- **Contracts:** `contract_months` is 0 for month-to-month, 12 or 24 for fixed-term contracts.

## Reference files

### `geography.csv`

| Column | Type | Description |
| --- | --- | --- |
| `district_code` | text(3) | District code, e.g. `CMB` |
| `district_name` | text | Official district name, e.g. `Colombo` |
| `province_code` | text | Province code, e.g. `WP` |
| `province_name` | text | Province name, e.g. `Western` |

### `channel_partners.csv`

| Column | Type | Description |
| --- | --- | --- |
| `partner_id` | text | Partner ID, `P01`–`P30` |
| `partner_name` | text | Registered business name |
| `district_code` | text(3) | District the partner covers → `geography` |
| `start_date` | date | Partnership start date |
| `end_date` | date | Partnership end date; empty while active |

### `account_managers.csv`

| Column | Type | Description |
| --- | --- | --- |
| `account_manager_id` | text | Account manager ID, `AM01`–`AM60` |
| `account_manager_name` | text | Full name |
| `partner_id` | text | Channel partner the account manager works through → `channel_partners` |
| `hire_date` | date | Date the account manager started |

### `products.csv`

| Column | Type | Description |
| --- | --- | --- |
| `product_code` | text | `BFIB`, `BWBB`, `BTV` or `CMOB` |
| `product_name` | text | Business Fibre, Business Wireless Broadband, Business TV, Corporate Mobile |
| `product_category` | text | `Broadband`, `TV` or `Mobile` |
| `billing_unit` | text | `Line` or `Connection` |
| `min_monthly_fee` | decimal(12,2) | Lowest monthly fee per unit (LKR) |
| `max_monthly_fee` | decimal(12,2) | Highest monthly fee per unit (LKR) |

### `campaigns.csv`

| Column | Type | Description |
| --- | --- | --- |
| `campaign_id` | text | Campaign ID, `CMP01`–`CMP03` |
| `campaign_name` | text | Campaign name |
| `product_code` | text | Product on promotion → `products` |
| `start_date` | date | First day of the offer |
| `end_date` | date | Last day of the offer |
| `discount_pct` | integer | Discount on the monthly fee, in percent |
| `offer_description` | text | The offer in plain words |

## Monthly files

### `customers.csv`

| Column | Type | Description |
| --- | --- | --- |
| `customer_id` | text | Customer ID, `C00001`–`C15000` |
| `customer_name` | text | Business name |
| `segment` | text | `Micro`, `SME` or `Corporate` |
| `industry` | text | Industry, e.g. `Retail`, `Hospitality`, `Manufacturing` |
| `district` | text | District name as typed at sign-up; map it to `geography.district_name` |
| `account_manager_id` | text | Customer's account manager → `account_managers` |
| `customer_since` | date | Date the account was opened |

### `subscriptions.csv`

| Column | Type | Description |
| --- | --- | --- |
| `subscription_id` | text | Subscription ID, e.g. `S000123` |
| `customer_id` | text | → `customers` |
| `product_code` | text | → `products` |
| `start_date` | date | Activation date |
| `contract_months` | integer | `0` = month-to-month, `12` or `24` = fixed term |
| `monthly_fee` | decimal(12,2) | Fee per unit at activation, after any campaign discount (LKR) |
| `quantity` | integer | `1` for broadband and TV; number of connections for Corporate Mobile |

### `sales_orders.csv`

| Column | Type | Description |
| --- | --- | --- |
| `order_id` | text | Order ID, e.g. `SO000123` |
| `order_date` | date | Date the order was placed |
| `customer_id` | text | → `customers` |
| `account_manager_id` | text | Account manager credited with the sale → `account_managers` |
| `product_code` | text | → `products` |
| `order_type` | text | `New` or `Upgrade` |
| `subscription_id` | text | Subscription created by this order → `subscriptions` |
| `replaces_subscription_id` | text | For upgrades, the wireless subscription it replaces; otherwise empty |
| `contract_months` | integer | `0`, `12` or `24` |
| `monthly_fee` | decimal(12,2) | Fee per unit, after any campaign discount (LKR) |
| `quantity` | integer | Lines or connections sold |
| `campaign_id` | text | Campaign applied → `campaigns`; empty if none |

### `targets.csv`

| Column | Type | Description |
| --- | --- | --- |
| `target_month` | date | First day of the target month |
| `account_manager_id` | text | → `account_managers` |
| `product_code` | text | → `products` |
| `target_units` | integer | Target number of orders |
| `target_mrr` | decimal(12,2) | Target new monthly recurring revenue: the sum of fee × quantity over the month's orders (LKR) |

### `invoices.csv`

| Column | Type | Description |
| --- | --- | --- |
| `invoice_id` | text | Invoice ID, e.g. `INV0012345` |
| `subscription_id` | text | → `subscriptions` |
| `customer_id` | text | → `customers` |
| `product_code` | text | → `products` |
| `invoice_date` | date | Issue date, always the 1st of the month billed |
| `due_date` | date | Payment due date, 30 days after `invoice_date` |
| `amount` | decimal(12,2) | Amount billed (LKR) |

### `payments.csv`

| Column | Type | Description |
| --- | --- | --- |
| `payment_id` | text | Payment ID, e.g. `PAY0012345` |
| `invoice_id` | text | → `invoices` |
| `customer_id` | text | → `customers` |
| `payment_date` | date | Date the money was received |
| `amount` | decimal(12,2) | Amount received (LKR) |
| `payment_method` | text | `Bank transfer`, `Cheque`, `Card` or `Cash` |

### `disconnections.csv`

| Column | Type | Description |
| --- | --- | --- |
| `disconnection_id` | text | Disconnection ID, e.g. `DC00123` |
| `subscription_id` | text | → `subscriptions` |
| `customer_id` | text | → `customers` |
| `product_code` | text | → `products` |
| `disconnection_date` | date | Date the service ended |
| `reason` | text | `Price`, `Competitor offer`, `Service quality`, `Business closed`, `Relocation` or `Other` |

### `support_tickets.csv`

| Column | Type | Description |
| --- | --- | --- |
| `ticket_id` | text | Ticket ID, e.g. `TK000123` |
| `customer_id` | text | → `customers` |
| `subscription_id` | text | → `subscriptions` |
| `product_code` | text | → `products` |
| `opened_date` | date | Date the ticket was opened |
| `category` | text | `Fault`, `Slow speed`, `Billing query`, `Service request` or `Complaint` |
| `priority` | text | `Low`, `Medium` or `High` |
| `resolved_date` | date | Date resolved; empty if still open at the end of the data |
