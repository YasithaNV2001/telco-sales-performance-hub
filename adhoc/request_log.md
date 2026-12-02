# Ad-hoc request log

Questions from the sales and finance teams, answered from the MART layer and, from AR-11 on, from the model results in the ML schema. AR-01 to AR-10 used data to October 2026; AR-11 to AR-14 use data to November 2026. Each request's SQL is in [queries.sql](queries.sql) under the same ID. All data is simulated.

| ID | Requested by | Topic |
| --- | --- | --- |
| [AR-01](#ar-01) | Regional manager, North Western | Sales drop since July |
| [AR-02](#ar-02) | Head of Sales | Account managers furthest below target |
| [AR-03](#ar-03) | Product manager, Business Fibre | Fibre churn in Galle and Matara |
| [AR-04](#ar-04) | Credit control manager | Collections by province |
| [AR-05](#ar-05) | Marketing manager | Fibre Upgrade campaign result |
| [AR-06](#ar-06) | Head of Sales | Churn by contract type |
| [AR-07](#ar-07) | Pricing manager | Effect of the January price rise |
| [AR-08](#ar-08) | Finance director | Revenue, October against last year |
| [AR-09](#ar-09) | Commercial planning manager | Order targets met, revenue targets missed |
| [AR-10](#ar-10) | Sales operations | Promotion review list |
| [AR-11](#ar-11) | Head of Sales | Who is likely to leave in December |
| [AR-12](#ar-12) | Regional manager, Southern | Falls hidden inside a growing province |
| [AR-13](#ar-13) | Commercial planning manager | Orders to plan for December to February |
| [AR-14](#ar-14) | Sales operations | Cross-sell call lists |

---

### AR-01

**Answered:** 2026-12-01 · **Requested by:** Regional manager, North Western

**Question:** North Western sales fell from July 2026. What happened?

**Answer:** The Kurunegala channel partner, Lagoon Telecom Services, stopped trading with us on 30 June 2026. Kurunegala orders fell from 35.3 a month (March–June) to 7.0 a month (July–October). Puttalam's partner grew over the same months, from 16.5 to 25.8 orders a month, so the whole North Western drop comes from Kurunegala. The district's three account managers are still listed, with unchanged targets, and have earned no commission since July.

**Suggested action:** appoint a new Kurunegala partner, or move its accounts to Puttalam's partner, and review the Kurunegala targets until then.

### AR-02

**Answered:** 2026-12-01 · **Requested by:** Head of Sales

**Question:** Which five account managers were furthest below target in October 2026?

**Answer:**

| Account manager | District | Orders | Target | Achievement |
| --- | --- | ---: | ---: | ---: |
| AM48 Anjali Samarasinghe | Kurunegala | 0 | 11 | 0% |
| AM46 Dilani Hettiarachchi | Kurunegala | 2 | 11 | 18% |
| AM53 Nuwan Amarasinghe | Polonnaruwa | 2 | 7 | 29% |
| AM22 Dinuka Marikkar | Kandy | 4 | 11 | 36% |
| AM56 Ruwan Nanayakkara | Monaragala | 3 | 7 | 43% |

Two of the five are in Kurunegala, where the partner has left (AR-01), so their gap is structural. The other three need individual follow-up.

### AR-03

**Answered:** 2026-12-01 · **Requested by:** Product manager, Business Fibre

**Question:** Has fibre churn in Galle and Matara changed since August, and why are customers leaving?

**Answer:** Yes, sharply. Monthly fibre churn in the two districts rose from 0.76% (December 2024–July 2026) to 4.71% (August–October 2026), about six times higher. 80 fibre lines were lost in those three months, against 72 in the twenty months before. "Competitor offer" is now the reason for 71% of losses, up from 15%. Fibre revenue in the two districts fell from LKR 10.17m in July to 9.71m in October.

**Suggested action:** this looks like a rival fibre offer launched around August. Check its terms, and consider a retention offer for fibre customers in Galle and Matara who are near contract end.

### AR-04

**Answered:** 2026-12-01 · **Requested by:** Credit control manager

**Question:** Which provinces' collections fell in September and October 2026?

**Answer:** Only Eastern Province, by a wide margin. Its on-time collection rate fell from 90.4% (March–August average) to 79.2% in September and 72.3% in October, down 18.1 points. Every other province stayed within 3 points of its usual level. The slowdown also hit commission: all six Eastern account managers fell below the 85% collection gate in both months.

**Suggested action:** focus collection calls on Eastern accounts with September and October invoices still unpaid.

**Update after the November delivery:** 487 October payments arrived late, in the November file. Counted in October, where they belong, they raise Eastern's October rate from 72.3% to 74.0%, and the all-regions rate from 88.9% to 90.3%. The conclusion is unchanged: Eastern is still 16 points below every other province, and all six Eastern account managers are still below the collection gate.

### AR-05

**Answered:** 2026-12-01 · **Requested by:** Marketing manager

**Question:** How did the Fibre Upgrade campaign (September–October 2026, 20% off) do, and what did the discount cost?

**Answer:** It lifted volume but not revenue. Fibre orders rose from 260 in July–August to 331 in September–October (+27.3%). Other products grew 13.3% over the same months, so the campaign's own effect is about 14 points. Upgrades from wireless broadband nearly tripled, from 36 to 98. But new fibre MRR was almost flat (+0.7%), because the average order fell from LKR 16,337 to 12,923 a month: every campaign order carried the 20% discount, and many were cheaper upgrade lines. The discount costs LKR 1.07m a month across the 331 offer orders.

**Suggested action:** judge the campaign on retention too. It pays off if upgraded customers churn less than they did on wireless broadband.

### AR-06

**Answered:** 2026-12-01 · **Requested by:** Head of Sales

**Question:** Do month-to-month customers churn more than contract customers?

**Answer:** Yes. Average monthly churn:

| Contract | Churn a month |
| --- | ---: |
| Month to month | 1.63% |
| 12 months | 0.77% |
| 24 months | 0.48% |

Month-to-month customers leave about 3.4 times as often as 24-month customers. That supports an incentive for longer contracts at sign-up.

### AR-07

**Answered:** 2026-12-01 · **Requested by:** Pricing manager

**Question:** Did the January 2026 price rise (wireless broadband +8%, TV +6%) push churn up?

**Answer:** Yes, for one quarter. Wireless broadband churn went from 1.73% a month in Q4 2025 to 2.45% in Q1 2026, then 1.48% in Q2. TV went from 1.19% to 1.59%, then 1.03%. Fibre and mobile, which had no price change, moved much less. Losses citing price rose from 55 to 124 for wireless broadband and from 25 to 74 for TV. Churn settled back below its earlier level by Q2.

### AR-08

**Answered:** 2026-12-01 · **Requested by:** Finance director

**Question:** How did October 2026 revenue compare with October 2025, by product?

**Answer:** Revenue grew 13.8%, from LKR 541.7m to 616.4m.

| Product | Oct 2025 (LKR m) | Oct 2026 (LKR m) | Change |
| --- | ---: | ---: | ---: |
| Business TV | 20.3 | 25.3 | +24.8% |
| Business Fibre | 102.4 | 118.9 | +16.2% |
| Corporate Mobile | 385.2 | 437.8 | +13.6% |
| Business Wireless Broadband | 33.8 | 34.3 | +1.6% |

Wireless broadband is flat: the January price rise added revenue, but customers upgrading to fibre took it away.

### AR-09

**Answered:** 2026-12-01 · **Requested by:** Commercial planning manager

**Question:** We hit about 95% of order targets, but far less of revenue (MRR) targets. Why?

**Answer:** The MRR targets assume each new order is worth as much as an average existing subscription. That holds for broadband and TV, but not for Corporate Mobile. Its target assumes LKR 59,836 a month per order (the average existing fleet). New mobile orders average 44,067, and the typical (median) order is only 9,450, because most new fleets are small and a few large ones lift the average.

| Product | Order achievement | MRR achievement |
| --- | ---: | ---: |
| Corporate Mobile | 92.8% | 68.4% |
| Business Fibre | 96.2% | 87.6% |
| Business TV | 95.4% | 91.2% |
| Business Wireless Broadband | 93.9% | 97.0% |

**Suggested action:** set MRR targets from the value of recent new orders, not from the installed base. Until then, commission is based on order achievement.

### AR-10

**Answered:** 2026-12-01 · **Requested by:** Sales operations

**Question:** Which account managers qualify for promotion review as of October 2026 (100% of target or more for three months in a row)?

**Answer:** Eleven account managers, all at 100% or more in August, September and October:

| Account manager | District | Aug | Sep | Oct |
| --- | --- | ---: | ---: | ---: |
| AM14 Gayani Samarasinghe | Gampaha | 100% | 155% | 191% |
| AM15 Fathima Gunawardena | Gampaha | 136% | 109% | 155% |
| AM20 Nuwan Perera | Kalutara | 200% | 150% | 179% |
| AM21 Janaka Thambipillai | Kandy | 145% | 127% | 109% |
| AM24 Arjun Kodikara | Kandy | 109% | 118% | 136% |
| AM26 Upeksha de Silva | Nuwara Eliya | 129% | 143% | 229% |
| AM28 Ishara Herath | Galle | 100% | 186% | 243% |
| AM32 Lahiru Munasinghe | Matara | 157% | 200% | 414% |
| AM33 Malsha Weerasinghe | Hambantota | 171% | 114% | 157% |
| AM49 Pradeep Fernando | Puttalam | 300% | 243% | 157% |
| AM57 Madhavi Wanigasekara | Ratnapura | 114% | 129% | 300% |

AM33's October commission was halved by the collection gate (81.6% collected), so the review should cover collections as well as sales.

### AR-11

**Answered:** 2026-12-02 · **Requested by:** Head of Sales

**Question:** Which customers are most likely to leave in December, and what is at stake?

**Answer:** The churn model (notebook 03) scored all 25,073 live lines. It expects about 241 disconnections in December, close to November's 254, putting LKR 3.15m of monthly revenue at risk.

| Risk band | Lines | Share of expected disconnections | Monthly revenue at risk (LKR) |
| --- | ---: | ---: | ---: |
| High (riskiest 10%) | 2,507 | 27% | 493,335 |
| Medium (next 20%) | 5,014 | 29% | 510,970 |
| Low | 17,552 | 43% | 2,145,096 |

The high band is mostly month-to-month contracts (1,545 lines) and micro businesses (390), plus fibre lines in Galle (252) and Matara (159), where a rival offer is running. These are many small lines, so the high band holds over a quarter of the expected losses but only 16% of the revenue at risk. Most of the money sits in large Corporate Mobile accounts with a low chance of leaving but very large bills: the 100 lines with the most revenue at risk hold 9% of it, and 93 of them are mobile fleets.

**Suggested action:** two lists, two owners. Account managers call the high band, starting with Galle and Matara fibre (Power BI, Predictions page). Key-account managers review the 100 mobile fleets with the most revenue at risk, whatever their band.

### AR-12

**Answered:** 2026-12-02 · **Requested by:** Regional manager, Southern

**Question:** Southern revenue keeps growing. Is anything going wrong underneath?

**Answer:** Yes. Comparing average monthly revenue in September to November with June to August, Southern Province grew by LKR 2.67m a month: Galle +1.31m, Matara +0.95m, Hambantota +0.41m. Inside that growth, fibre is falling in both districts named in AR-03: Galle fibre −310k a month and Matara fibre −115k, covered by strong Corporate Mobile growth (+1.47m and +0.92m). The revenue bridge in notebook 02 shows why: fibre lines lost in the two districts rose from about 4 to 25 a month after the rival offer arrived in August, and new fibre sales roughly halved.

**Suggested action:** report Southern by district and product, not only in total, until fibre stabilises, and run the retention calls in AR-11.

### AR-13

**Answered:** 2026-12-02 · **Requested by:** Commercial planning manager

**Question:** How many orders should we plan for, December 2026 to February 2027?

**Answer:** About 578 orders in December, 507 in January and 480 in February, close to the same months a year earlier (578, 519 and 437). By product, with 80% ranges:

| Product | December | January | February |
| --- | ---: | ---: | ---: |
| Business Fibre | 150 (111–186) | 131 (99–163) | 124 (93–155) |
| Business TV | 161 (104–211) | 141 (93–189) | 134 (87–184) |
| Business Wireless Broadband | 113 (76–146) | 100 (67–132) | 95 (61–133) |
| Corporate Mobile | 155 (114–191) | 135 (102–168) | 127 (96–158) |

The forecast (Holt-Winters, notebook 05) was about 12% off one month ahead in testing, against 15% for "same month last year". The ranges are for each product; adding them up overstates the range for the total. No campaigns are planned for these months; any new campaign would lift its product above this forecast.

### AR-14

**Answered:** 2026-12-02 · **Requested by:** Sales operations

**Question:** Which broadband customers should each account manager offer TV or mobile first?

**Answer:** Every account manager now has a ranked list in the ML schema (notebook 04): 12,454 broadband accounts and products they do not have yet, with about 196 add-on sales expected in December, worth LKR 2.29m a month. The query lists each account manager's top three, 180 calls in all.

All 180 top calls are Corporate Mobile. The data cannot tell which customer in a book will buy next month (the model ranks no better than chance within one account manager's customers), but it can tell what a sale is worth: a mobile add-on for a corporate customer is worth about 40 times one for a micro business. So each list is ranked by expected value, the chance of buying times the typical revenue of that sale. Across books, take-up depends mainly on the account manager: the best convert eligible accounts about four times as often as the weakest.

**Suggested action:** work the lists in value order, and pair account managers with low take-up with the strongest ones for their December calls.
