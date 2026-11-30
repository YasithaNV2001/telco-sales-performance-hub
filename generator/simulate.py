"""Month-by-month simulation of sales, churn and customer service.

Starting from the opening position, each simulated month:

1. disconnects some subscriptions (churn),
2. opens support tickets on active subscriptions,
3. upgrades some wireless broadband lines to fibre,
4. sells products that existing customers do not hold yet (cross-sell),
5. signs up new customers with their first products.

Every sale becomes an order credited to the customer's account manager,
whose hidden skill scales how much they sell.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from generator import config
from generator.accounts import build_customers, draw_subscription_terms
from generator.common import format_ids, random_dates, stream, weighted_choice
from generator.pricing import campaign_for, campaign_lift, discounted_fees, price_index
from generator.reference import Reference

PRODUCT_CODES = tuple(product.code for product in config.PRODUCTS)
PRODUCT_CATEGORY = {product.code: product.category for product in config.PRODUCTS}
DATA_END = pd.Timestamp(config.END_MONTH) + pd.offsets.MonthEnd(0)


@dataclass(frozen=True)
class Month:
    """One simulated calendar month."""

    start: pd.Timestamp
    end: pd.Timestamp  # last day of the month
    demand: float  # seasonality x yearly growth; 1.0 = an average month in year one


def simulation_months() -> list[Month]:
    starts = pd.date_range(config.START_MONTH, config.END_MONTH, freq="MS")
    return [
        Month(
            start=start,
            end=start + pd.offsets.MonthEnd(0),
            demand=config.SEASONALITY[start.month] * (1 + config.YEARLY_GROWTH) ** (index / 12),
        )
        for index, start in enumerate(starts)
    ]


@dataclass(frozen=True)
class History:
    """Everything the simulation produced, ready for billing and export."""

    customers: pd.DataFrame
    subscriptions: pd.DataFrame  # includes the working column `end_date`
    sales_orders: pd.DataFrame
    disconnections: pd.DataFrame
    support_tickets: pd.DataFrame


def simulate(
    reference: Reference, customers: pd.DataFrame, subscriptions: pd.DataFrame
) -> History:
    simulation = _Simulation(reference, customers, subscriptions)
    for month in simulation_months():
        simulation.run_month(month)
    return simulation.history()


class _Simulation:
    def __init__(
        self, reference: Reference, customers: pd.DataFrame, subscriptions: pd.DataFrame
    ) -> None:
        self.reference = reference
        self.rng = {
            name: stream(f"simulation.{name}")
            for name in ("churn", "tickets", "upgrades", "cross_sell", "sign_ups")
        }
        managers = reference.account_managers.merge(
            reference.channel_partners[["partner_id", "end_date"]], on="partner_id"
        ).set_index("account_manager_id")
        self.skill = managers["skill"]
        self.partner_end = managers["end_date"]  # NaT while the partner is active
        self.managers_by_district = reference.account_managers_by_district()

        self.customers = customers.assign(
            fault_proneness=self._fault_proneness(len(customers))
        )
        self._index_customers()
        self.subs = subscriptions.assign(
            end_date=pd.Series(pd.NaT, index=subscriptions.index, dtype="datetime64[s]")
        )

        self.orders: list[pd.DataFrame] = []
        self.disconnections: list[pd.DataFrame] = []
        self.tickets: list[pd.DataFrame] = []
        self.ticket_counts: list[np.ndarray] = []  # tickets per subscription, one array per month
        self.next_customer = len(customers) + 1
        self.next_subscription = len(subscriptions) + 1
        self.next_order = 1

    # -- the monthly cycle ---------------------------------------------------

    def run_month(self, month: Month) -> None:
        active = self._active_on(month.start)
        self._churn(month, active)
        self._open_tickets(month, active)
        upgrades = self._upgrades(month)
        cross_sales = self._cross_sell(month, pending=upgrades)
        sign_ups = self._sign_ups(month)
        self._book_sales(pd.concat([upgrades, cross_sales, sign_ups], ignore_index=True))

    def history(self) -> History:
        disconnections = _numbered(
            pd.concat(self.disconnections, ignore_index=True),
            sort_by=["disconnection_date", "subscription_id"], id_column="disconnection_id",
            prefix="DC", width=5,
        )
        tickets = _numbered(
            pd.concat(self.tickets, ignore_index=True),
            sort_by=["opened_date", "subscription_id"], id_column="ticket_id",
            prefix="TK", width=6,
        )
        return History(
            customers=self.customers,
            subscriptions=self.subs,
            sales_orders=pd.concat(self.orders, ignore_index=True),
            disconnections=disconnections,
            support_tickets=tickets,
        )

    # -- 1. churn ------------------------------------------------------------

    def _churn(self, month: Month, active: np.ndarray) -> None:
        rng = self.rng["churn"]
        positions = np.flatnonzero(active)
        subs = self.subs.iloc[positions]
        segment = self._customer_column(subs["customer_id"], "segment")
        product = subs["product_code"].to_numpy()
        recent_tickets = self._recent_tickets()[positions]
        after_rise = self._after_price_rise(product, subs["start_date"].to_numpy(), month)
        competitor = self._competitor_hit(subs["customer_id"], product, month)

        hazard = (
            _mapped(config.BASE_CHURN, product)
            * _mapped(config.CONTRACT_CHURN, subs["contract_months"].to_numpy())
            * _mapped(config.SEGMENT_CHURN, segment)
            * np.minimum(1 + config.TICKET_CHURN_LIFT * recent_tickets, config.TICKET_CHURN_CAP)
            * np.where(after_rise, config.PRICE_RISE_CHURN_LIFT, 1.0)
            * np.where(competitor, config.COMPETITOR_LAUNCH.churn_lift, 1.0)
        )
        leaving = rng.random(len(positions)) < hazard

        lost = pd.DataFrame(
            {
                "position": positions[leaving],
                "disconnection_date": pd.to_datetime(
                    random_dates(rng, month.start, month.end, int(leaving.sum()))
                ),
                "reason": self._churn_reasons(
                    segment[leaving], recent_tickets[leaving], after_rise[leaving],
                    competitor[leaving], rng,
                ),
            }
        )
        lost = pd.concat([lost, self._closures(lost, active)], ignore_index=True)

        self.subs.loc[lost["position"].to_numpy(), "end_date"] = lost["disconnection_date"].to_numpy()
        ended = self.subs.iloc[lost["position"].to_numpy()]
        self.disconnections.append(
            pd.DataFrame(
                {
                    "subscription_id": ended["subscription_id"].to_numpy(),
                    "customer_id": ended["customer_id"].to_numpy(),
                    "product_code": ended["product_code"].to_numpy(),
                    "disconnection_date": lost["disconnection_date"].to_numpy(),
                    "reason": lost["reason"].to_numpy(),
                }
            )
        )

    def _closures(self, lost: pd.DataFrame, active: np.ndarray) -> pd.DataFrame:
        """A business that closes cancels everything else it holds on the same day."""
        closing = lost.loc[lost["reason"] == "Business closed"]
        closing_day = pd.Series(
            closing["disconnection_date"].to_numpy(),
            index=self.subs["customer_id"].to_numpy()[closing["position"].to_numpy()],
        )
        closing_day = closing_day[~closing_day.index.duplicated()]

        still_open = active.copy()
        still_open[lost["position"].to_numpy()] = False
        customer_ids = self.subs["customer_id"].to_numpy()
        follow = np.flatnonzero(still_open & np.isin(customer_ids, closing_day.index))
        return pd.DataFrame(
            {
                "position": follow,
                "disconnection_date": closing_day.loc[customer_ids[follow]].to_numpy(),
                "reason": "Business closed",
            }
        )

    def _churn_reasons(
        self,
        segment: np.ndarray,
        recent_tickets: np.ndarray,
        after_rise: np.ndarray,
        competitor: np.ndarray,
        rng: np.random.Generator,
    ) -> np.ndarray:
        reasons = list(config.CHURN_REASONS)
        column = {reason: i for i, reason in enumerate(reasons)}
        weights = np.tile(np.array(list(config.CHURN_REASONS.values())), (len(segment), 1))
        weights[recent_tickets >= 2, column["Service quality"]] *= config.SERVICE_REASON_LIFT
        weights[after_rise, column["Price"]] *= config.PRICE_REASON_LIFT
        weights[segment == "Micro", column["Business closed"]] *= config.MICRO_CLOSURE_LIFT
        weights[competitor, column["Competitor offer"]] *= config.COMPETITOR_LAUNCH.reason_lift
        return np.array(reasons, dtype=object)[_draw_per_row(weights, rng)]

    def _after_price_rise(
        self, product: np.ndarray, start_dates: np.ndarray, month: Month
    ) -> np.ndarray:
        """Existing subscriptions hit by a price rise in the last few months."""
        hit = np.zeros(len(product), dtype=bool)
        for revision in config.PRICE_REVISIONS:
            effective = pd.Timestamp(revision.effective)
            window_end = effective + pd.DateOffset(months=config.PRICE_RISE_CHURN_MONTHS)
            if effective <= month.start < window_end:
                affected = np.isin(product, list(revision.increases))
                hit |= affected & (start_dates < effective.to_datetime64())
        return hit

    # -- 2. support tickets --------------------------------------------------

    def _open_tickets(self, month: Month, active: np.ndarray) -> None:
        rng = self.rng["tickets"]
        positions = np.flatnonzero(active)
        subs = self.subs.iloc[positions]
        rate = _mapped(config.TICKET_RATE, subs["product_code"].to_numpy()) * self._customer_column(
            subs["customer_id"], "fault_proneness"
        )
        counts = rng.poisson(rate)
        per_subscription = np.zeros(len(self.subs), dtype=int)
        per_subscription[positions] = counts
        self.ticket_counts.append(per_subscription)

        ticketed = self.subs.iloc[np.repeat(positions, counts)]
        count = len(ticketed)
        # A ticket can only be opened while the service is still running.
        last_day = ticketed["end_date"].fillna(month.end).clip(upper=month.end).to_numpy()
        opened = random_dates(rng, month.start, last_day, count)

        product = ticketed["product_code"].to_numpy()
        segment = self._customer_column(ticketed["customer_id"], "segment")
        category = np.empty(count, dtype=object)
        for product_category, shares in config.TICKET_CATEGORIES.items():
            selected = _mapped(PRODUCT_CATEGORY, product) == product_category
            category[selected] = weighted_choice(rng, shares, int(selected.sum()))
        priority = np.empty(count, dtype=object)
        for segment_name, shares in config.TICKET_PRIORITY.items():
            selected = segment == segment_name
            priority[selected] = weighted_choice(rng, shares, int(selected.sum()))
        fastest = _mapped({k: v[0] for k, v in config.RESOLUTION_DAYS.items()}, priority)
        slowest = _mapped({k: v[1] for k, v in config.RESOLUTION_DAYS.items()}, priority)
        resolved = opened + rng.integers(fastest, slowest + 1).astype("timedelta64[D]")

        self.tickets.append(
            pd.DataFrame(
                {
                    "customer_id": ticketed["customer_id"].to_numpy(),
                    "subscription_id": ticketed["subscription_id"].to_numpy(),
                    "product_code": product,
                    "opened_date": pd.to_datetime(opened),
                    "category": category,
                    "priority": priority,
                    # Tickets still open when the data ends have no resolved date.
                    "resolved_date": pd.to_datetime(resolved).where(
                        pd.to_datetime(resolved) <= DATA_END
                    ),
                }
            )
        )

    def _recent_tickets(self) -> np.ndarray:
        total = np.zeros(len(self.subs), dtype=int)
        for counts in self.ticket_counts[-config.TICKET_MEMORY_MONTHS:]:
            total[: len(counts)] += counts
        return total

    # -- 3. upgrades ---------------------------------------------------------

    def _upgrades(self, month: Month) -> pd.DataFrame:
        rng = self.rng["upgrades"]
        candidates = (
            self._live_through(month)
            & (self.subs["start_date"] <= month.start).to_numpy()
            & (self.subs["product_code"] == "BWBB").to_numpy()
        )
        positions = np.flatnonzero(candidates)
        subs = self.subs.iloc[positions]
        chance = (
            config.UPGRADE_RATE
            * self._seller_capacity(subs["customer_id"], month)
            * month.demand
            * campaign_lift("BFIB", month.start, upgrades=True)
            * self._fibre_appeal(subs["customer_id"], month)
        )
        moving = rng.random(len(positions)) < chance
        dates = random_dates(rng, month.start, month.end, int(moving.sum()))
        # The wireless line ends on the day the fibre line starts.
        self.subs.loc[positions[moving], "end_date"] = pd.to_datetime(dates).to_numpy()
        return self._new_sales(
            customer_ids=subs["customer_id"].to_numpy()[moving],
            products=np.full(int(moving.sum()), "BFIB", dtype=object),
            dates=dates,
            order_type="Upgrade",
            rng=rng,
            replaces=subs["subscription_id"].to_numpy()[moving],
        )

    # -- 4. cross-sell -------------------------------------------------------

    def _cross_sell(self, month: Month, pending: pd.DataFrame) -> pd.DataFrame:
        rng = self.rng["cross_sell"]
        held = pd.concat(
            [
                self.subs.loc[self._live_through(month), ["customer_id", "product_code"]],
                pending[["customer_id", "product_code"]],
            ],
            ignore_index=True,
        )
        holdings = (
            pd.crosstab(held["customer_id"], held["product_code"])
            .reindex(columns=list(PRODUCT_CODES), fill_value=0)
            .gt(0)
        )
        joined_before = self._customer_column(holdings.index, "customer_since") < month.start.to_datetime64()
        holdings = holdings.loc[joined_before]
        customer_ids = holdings.index.to_numpy()
        capacity = self._seller_capacity(customer_ids, month)
        segment = self._customer_column(customer_ids, "segment")

        buyers, products = [], []
        offers = {
            "broadband": ~(holdings["BFIB"] | holdings["BWBB"]).to_numpy(),
            "BTV": ~holdings["BTV"].to_numpy(),
            "CMOB": ~holdings["CMOB"].to_numpy(),
        }
        for offer, lacking in offers.items():
            lift = campaign_lift("BFIB" if offer == "broadband" else offer, month.start)
            chance = config.CROSS_SELL_RATE[offer] * capacity * month.demand * lift
            buying = lacking & (rng.random(len(customer_ids)) < chance)
            buyers.append(customer_ids[buying])
            if offer == "broadband":
                fibre_share = _mapped(
                    {s: h["fibre_share"] for s, h in config.NEW_CUSTOMER_HOLDINGS.items()},
                    segment[buying],
                ) * self._fibre_appeal(customer_ids[buying], month)
                products.append(np.where(rng.random(int(buying.sum())) < fibre_share, "BFIB", "BWBB"))
            else:
                products.append(np.full(int(buying.sum()), offer, dtype=object))

        buyer_ids = np.concatenate(buyers)
        return self._new_sales(
            customer_ids=buyer_ids,
            products=np.concatenate(products).astype(object),
            dates=random_dates(rng, month.start, month.end, len(buyer_ids)),
            order_type="New",
            rng=rng,
        )

    # -- 5. new customers ----------------------------------------------------

    def _sign_ups(self, month: Month) -> pd.DataFrame:
        rng = self.rng["sign_ups"]
        capacity = self._capacity(month)
        # Districts whose account managers sell more win more new customers.
        district_weights = self._district_selling_power(capacity)
        # Lost selling capacity (e.g. a partner leaving) means fewer sign-ups overall,
        # not the same number shifted to other districts.
        still_selling = sum(district_weights.values()) / sum(
            self._district_selling_power(self.skill).values()
        )
        count = int(rng.poisson(config.NEW_CUSTOMERS_PER_MONTH * month.demand * still_selling))
        join_dates = np.sort(random_dates(rng, month.start, month.end, count))
        new = build_customers(
            self.reference, join_dates, self.next_customer, rng,
            district_weights=district_weights, manager_weights=capacity.to_dict(),
        )
        new = new.assign(fault_proneness=self._fault_proneness(count))
        self.customers = pd.concat([self.customers, new], ignore_index=True)
        self._index_customers()
        self.next_customer += count

        segment = new["segment"].to_numpy()

        def chance(key: str, product: str) -> np.ndarray:
            base = _mapped({s: h[key] for s, h in config.NEW_CUSTOMER_HOLDINGS.items()}, segment)
            return np.minimum(base * campaign_lift(product, month.start), 1.0)

        has_broadband = rng.random(count) < chance("broadband", "BFIB")
        on_fibre = rng.random(count) < chance("fibre_share", "BFIB") * self._fibre_appeal(
            new["customer_id"], month
        )
        has_tv = rng.random(count) < chance("BTV", "BTV")
        has_mobile = rng.random(count) < chance("CMOB", "CMOB")
        has_broadband |= ~(has_broadband | has_tv | has_mobile)  # every new customer buys something

        since = new["customer_since"].to_numpy()
        ids = new["customer_id"].to_numpy()
        picks = [
            (has_broadband, np.where(on_fibre, "BFIB", "BWBB")),
            (has_tv, np.full(count, "BTV", dtype=object)),
            (has_mobile, np.full(count, "CMOB", dtype=object)),
        ]
        return self._new_sales(
            customer_ids=np.concatenate([ids[mask] for mask, _ in picks]),
            products=np.concatenate([codes[mask] for mask, codes in picks]).astype(object),
            dates=np.concatenate([since[mask] for mask, _ in picks]),
            order_type="New",
            rng=rng,
        )

    # -- sales bookkeeping ---------------------------------------------------

    def _new_sales(
        self,
        customer_ids: np.ndarray,
        products: np.ndarray,
        dates: np.ndarray,
        order_type: str,
        rng: np.random.Generator,
        replaces: np.ndarray | None = None,
    ) -> pd.DataFrame:
        """Price the sales and attach the customer's account manager."""
        terms = draw_subscription_terms(products, self._customer_column(customer_ids, "segment"), rng)
        campaign_ids = campaign_for(products, dates, order_type)
        list_fees = terms["monthly_fee"].to_numpy() * price_index(products, dates)
        return pd.DataFrame(
            {
                "order_date": pd.to_datetime(dates),
                "customer_id": customer_ids,
                "account_manager_id": self._customer_column(customer_ids, "account_manager_id"),
                "product_code": products,
                "order_type": order_type,
                "replaces_subscription_id": "" if replaces is None else replaces,
                "contract_months": terms["contract_months"].to_numpy(),
                "monthly_fee": discounted_fees(list_fees, campaign_ids),
                "quantity": terms["quantity"].to_numpy(),
                "campaign_id": campaign_ids,
            }
        )

    def _book_sales(self, sales: pd.DataFrame) -> None:
        """Number the month's sales in date order and open their subscriptions."""
        sales = sales.sort_values(
            ["order_date", "customer_id", "product_code"], kind="stable", ignore_index=True
        )
        count = len(sales)
        sales.insert(0, "order_id", format_ids("SO", self.next_order, count, width=6))
        sales["subscription_id"] = format_ids("S", self.next_subscription, count, width=6)
        opened = pd.DataFrame(
            {
                "subscription_id": sales["subscription_id"],
                "customer_id": sales["customer_id"],
                "product_code": sales["product_code"],
                "start_date": sales["order_date"],
                "contract_months": sales["contract_months"],
                "monthly_fee": sales["monthly_fee"],
                "quantity": sales["quantity"],
                "end_date": pd.Series(pd.NaT, index=sales.index, dtype="datetime64[s]"),
            }
        )
        self.subs = pd.concat([self.subs, opened], ignore_index=True)
        self.orders.append(sales)
        self.next_order += count
        self.next_subscription += count

    # -- helpers ---------------------------------------------------------------

    def _capacity(self, month: Month) -> pd.Series:
        """How much each account manager can sell this month (1.0 = typical).

        Planted event 1: after their partner leaves, its account managers keep
        only a fraction of their sales capacity.
        """
        capacity = self.skill.copy()
        partner_gone = (self.partner_end < month.start).to_numpy()  # NaT compares as False
        capacity[partner_gone] *= config.PARTNER_EXIT.sales_factor
        return capacity

    def _competitor_hit(self, customer_ids: object, product: np.ndarray, month: Month) -> np.ndarray:
        """Planted event 2: subscriptions exposed to the rival fibre offer."""
        launch = config.COMPETITOR_LAUNCH
        if month.start < pd.Timestamp(launch.start):
            return np.zeros(len(product), dtype=bool)
        district = self._customer_column(customer_ids, "district_code")
        return (product == launch.product_code) & np.isin(district, launch.district_codes)

    def _fibre_appeal(self, customer_ids: object, month: Month) -> np.ndarray:
        """Chance multiplier for selling fibre; lower where the rival offer runs."""
        district = self._customer_column(customer_ids, "district_code")
        launch = config.COMPETITOR_LAUNCH
        exposed = np.isin(district, launch.district_codes) & (month.start >= pd.Timestamp(launch.start))
        return np.where(exposed, launch.sales_factor, 1.0)

    def _district_selling_power(self, capacity: pd.Series) -> dict[str, float]:
        """District weight times the average capacity of its account managers."""
        return {
            d.code: d.weight * capacity.loc[self.managers_by_district[d.code]].mean()
            for d in config.DISTRICTS
        }

    def _seller_capacity(self, customer_ids: object, month: Month) -> np.ndarray:
        managers = self._customer_column(customer_ids, "account_manager_id")
        return self._capacity(month).loc[managers].to_numpy()

    def _active_on(self, day: pd.Timestamp) -> np.ndarray:
        started = self.subs["start_date"] <= day
        running = self.subs["end_date"].isna() | (self.subs["end_date"] > day)
        return (started & running).to_numpy()

    def _live_through(self, month: Month) -> np.ndarray:
        """Subscriptions that are still running at the end of the month."""
        return self._active_on(month.end)

    def _index_customers(self) -> None:
        self._customers_by_id = self.customers.set_index("customer_id")

    def _customer_column(self, customer_ids: object, column: str) -> np.ndarray:
        return self._customers_by_id[column].loc[np.asarray(customer_ids)].to_numpy()

    def _fault_proneness(self, count: int) -> np.ndarray:
        shape = config.FAULT_PRONENESS_SHAPE
        return self.rng["tickets"].gamma(shape, 1 / shape, size=count)


def _mapped(mapping: dict, keys: np.ndarray) -> np.ndarray:
    """Look up each key in `mapping`, element by element."""
    return pd.Series(keys, dtype=object).map(mapping).to_numpy()


def _draw_per_row(weights: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """For each row of weights, draw one column index with those weights."""
    cumulative = np.cumsum(weights / weights.sum(axis=1, keepdims=True), axis=1)
    draws = rng.random(len(weights))[:, None]
    return np.minimum((draws > cumulative).sum(axis=1), weights.shape[1] - 1)


def _numbered(
    frame: pd.DataFrame, sort_by: list[str], id_column: str, prefix: str, width: int
) -> pd.DataFrame:
    """Sort rows by date and give them sequential IDs."""
    frame = frame.sort_values(sort_by, kind="stable", ignore_index=True)
    frame.insert(0, id_column, format_ids(prefix, 1, len(frame), width))
    return frame
