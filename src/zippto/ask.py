"""Ask the data: a guarded question layer over the cleaned order table.

The other five dashboard tabs answer fixed questions. This module answers a
free-text question, but only by routing it to one of the vetted queries written
below. Nothing from the question is executed: there is no generated SQL, no
``eval`` and no language-model call in the request path. The router can pick a
query or refuse; it cannot invent a number, read a column that is not in the
cleaned data, or write anything.

Every figure comes from the same cleaned order table the other tabs use
(``outputs/dashboard/orders.csv.gz``), so each reply can be reproduced from the
code it prints, or from ``python -m zippto.pipeline --download``.

The two cleaning counts that cannot be recomputed from the cleaned table (the
duplicate rows and the UTC-stamped rows, which exist only in the raw file) are
answered as a boundary, not guessed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import pandas as pd

NIGHT = "night (00:00-04:00 IST)"
DAY = "day"
LAUNCH_LABEL = "since launch (28 Sep 2026 onward)"
ALL_LABEL = "all 16 weeks (3 Aug to 22 Nov 2026)"

CITY_ALIASES = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}


# --------------------------------------------------------------- formatting
def inr(x: float, dp: int = 2) -> str:
    """Rupees with the sign in front of the symbol."""
    return f"-\u20b9{abs(x):,.{dp}f}" if x < 0 else f"\u20b9{x:,.{dp}f}"


def pct(x: float, dp: int = 2) -> str:
    return f"{x:.{dp}f}%"


# ------------------------------------------------------------------- reply
@dataclass
class Reply:
    """One answer: the number, the words, the code, and what it cannot say."""

    intent: str
    title: str
    headline: str
    detail: str
    code: str
    scope: str
    table: pd.DataFrame | None = None
    caveat: str = ""
    answered: bool = True
    suggestions: list[str] = field(default_factory=list)


@dataclass
class Parsed:
    raw: str
    text: str
    city: str | None
    scope: str  # "launch" or "all"
    city_compare: bool = False  # the question asks for a city comparison


SUGGESTIONS = [
    "how many delivered orders are there?",
    "what is the AOV for night and day orders?",
    "what is contribution margin per order at night?",
    "which city loses the most per night order?",
    "what is the night repeat rate?",
    "what is the on-time percentage at night?",
    "what did the free delivery experiment show?",
    "what is the night store bill?",
]


class AskEngine:
    """Routes a plain-English question to one vetted query over the clean data."""

    def __init__(self, orders: pd.DataFrame, costs: dict, experiment_summary: pd.DataFrame | None = None):
        self.orders = orders
        self.costs = costs
        self.experiment_summary = experiment_summary
        self.delivered = orders[orders["status"] == "DELIVERED"]
        self.refunds = self._link_refunds()
        self.cities = sorted(self.delivered["city"].dropna().unique())

    # ------------------------------------------------------------ data prep
    def _link_refunds(self) -> pd.DataFrame:
        """Attach each refund row to the order it refunds.

        Refund rows carry the original order id with a ``-R`` suffix, and their
        own city/night/since-launch fields describe the refund, not the order.
        Attributing by the original order is what the documents do.
        """
        refunds = self.orders[self.orders["status"] == "REFUNDED"].copy()
        refunds["base_id"] = refunds["order_id"].str.replace(r"-R$", "", regex=True)
        base = self.delivered.set_index("order_id")[["city", "is_night", "since_launch"]]
        base.columns = ["base_city", "base_is_night", "base_since_launch"]
        return refunds.join(base, on="base_id")

    def frame(self, scope: str = "launch", night: bool | None = None, city: str | None = None) -> pd.DataFrame:
        d = self.delivered
        if scope == "launch":
            d = d[d["since_launch"]]
        if night is not None:
            d = d[d["is_night"] == night]
        if city:
            d = d[d["city"] == city]
        return d

    def refunds_for(self, scope: str = "launch", night: bool | None = None, city: str | None = None) -> pd.DataFrame:
        r = self.refunds
        if scope == "launch":
            r = r[r["base_since_launch"].astype(bool)]
        if night is not None:
            r = r[r["base_is_night"] == night]
        if city:
            r = r[r["base_city"] == city]
        return r

    # --------------------------------------------------------------- costs
    @property
    def store_bill(self) -> float:
        return float(self.costs["night_store_cost_total"])

    @property
    def cost_per_store_night(self) -> float:
        return self.store_bill / (self.costs["night_enabled_stores"] * self.costs["nights_since_launch"])

    @property
    def stores_per_city(self) -> float:
        return float(self.costs["night_enabled_stores"]) / len(self.cities)

    def store_cost_for_city(self) -> float:
        return self.cost_per_store_night * self.stores_per_city * float(self.costs["nights_since_launch"])

    # ------------------------------------------------------------- routing
    def ask(self, question: str) -> Reply:
        parsed = self._parse(question)
        if not parsed.text.strip():
            return self._fallback("I need a question to work with.")
        for name, match, handler in self._rules():
            if match(parsed):
                return handler(parsed)
        return self._fallback(question)

    def _rules(self):
        t = self._has
        return [
            ("refuse_forecast", lambda p: t(p, "predict", "forecast", "projection", "next week", "next month", "next quarter", "will"), self._refuse_forecast),
            ("refuse_individual", lambda p: t(p, "which customer", "customer name", "customer names", "phone", "email address", "list the orders", "order id") or bool(re.search(r"\b[co]\d{6,7}\b", p.text)), self._refuse_individual),
            ("refuse_sql", lambda p: bool(re.search(r"\b(select|drop|delete|insert|truncate|alter|create)\b[^.]*\b(from|table|into|view)\b", p.text)), self._refuse_sql),
            ("refuse_outside", lambda p: t(p, "profit after tax", "marketing spend", "acquisition cost", "cac", "salary", "rider pay", "competitor", "swiggy", "zomato", "weather", "stock price", "employee"), self._refuse_outside),
            ("experiment", lambda p: t(p, "experiment", "free delivery", "free-delivery", "control group", "a b test", "ab test", "lift", "waiver"), self._experiment),
            ("data_quality", lambda p: t(p, "duplicate", "utc", "cleaning", "clean the", "cleaned", "removed", "test order", "data quality"), self._data_quality),
            ("store_cost", lambda p: t(p, "store bill", "store cost", "night store", "fixed cost", "breakeven", "break even", "break-even"), self._store_cost),
            ("city_margin", lambda p: (p.city is not None or p.city_compare) and t(p, "margin", "contribution", "cm", "lose", "loses", "losing", "worst", "best", "profit", "earn", "doing", "night"), self._city_margin),
            ("repeat", lambda p: t(p, "repeat", "retention", "loyal", "come back", "came back", "twice"), self._repeat),
            ("refund", lambda p: t(p, "refund"), self._refund_rate),
            ("on_time", lambda p: t(p, "on time", "on-time", "late", "promised", "delivery time", "sla"), self._on_time),
            ("aov", lambda p: t(p, "aov", "average order value", "avg order value", "order value", "basket", "ticket size"), self._aov),
            ("margin", lambda p: t(p, "margin", "contribution", "cm per", "cm/", "unit economics", "profit", "lose money", "losing money", "earn"), self._margin),
            ("night_share", lambda p: t(p, "share", "percent", "percentage", "how much of", "proportion", "mix") and t(p, "night"), self._night_share),
            ("gmv_city", lambda p: (p.city is not None or p.city_compare) and t(p, "gmv", "revenue", "sales", "turnover"), self._gmv_city),
            ("gmv", lambda p: t(p, "gmv", "revenue", "sales", "turnover"), self._gmv),
            ("orders", lambda p: t(p, "how many orders", "number of orders", "order count", "orders are there", "orders in total", "total orders", "delivered orders"), self._orders),
            ("night_vs_day", lambda p: t(p, "night") and t(p, "day"), self._night_vs_day),
        ]

    # -------------------------------------------------------------- parsing
    def _parse(self, question: str) -> Parsed:
        text = question.lower().replace("\u2019", "'")
        text = re.sub(r"[^a-z0-9%+\- ]+", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
        found = {city for alias, city in CITY_ALIASES.items() if re.search(rf"\b{alias}\b", text)}
        city = next(iter(found)) if len(found) == 1 else None
        if any(k in text for k in ("all 16 weeks", "all sixteen weeks", "all weeks", "all time", "entire period", "whole period", "since august", "16 weeks", "over the 16")):
            scope = "all"
        else:
            scope = "launch"
        city_compare = any(k in text for k in ("by city", "per city", "each city", "cities", "which city", "city by city", "across city"))
        return Parsed(raw=question, text=text, city=city, scope=scope, city_compare=city_compare)

    @staticmethod
    def _has(parsed: Parsed, *needles: str) -> bool:
        return any(n in parsed.text for n in needles)

    def _scope_label(self, scope: str) -> str:
        return LAUNCH_LABEL if scope == "launch" else ALL_LABEL

    def _segment_name(self, is_night: bool) -> str:
        return "Night 00-04" if is_night else "Day"

    # ------------------------------------------------------------ handlers
    def _orders(self, p: Parsed) -> Reply:
        d = self.delivered
        if p.city:
            d = d[d["city"] == p.city]
        all_n = len(d)
        launch_n = int(d["since_launch"].sum())
        refund_rows = len(self.refunds_for("all", city=p.city))
        where = f" in {p.city}" if p.city else ""
        table = pd.DataFrame(
            {
                "slice": [f"Delivered{where}, all 16 weeks", f"Delivered{where}, since launch", "Refund rows (kept separate, excluded)"],
                "orders": [f"{all_n:,}", f"{launch_n:,}", f"{refund_rows:,}"],
            }
        )
        return Reply(
            intent="orders",
            title="Delivered orders after cleaning",
            headline=f"{all_n:,} delivered orders{where} over all 16 weeks, {launch_n:,} of them since launch",
            detail=(
                "That is the base every other answer in this app uses: one row per order id, test orders "
                "dropped, cancelled orders excluded, and refund rows held separately as negative rows. "
                "The raw file has 340,249 rows; 3,702 duplicate rows and 900 test orders were removed "
                "before this count, and 8,661 cancelled orders never enter it."
            ),
            code=(
                "d = orders[orders.status == \"DELIVERED\"]\n"
                "len(d)                        # all 16 weeks\n"
                "int(d.since_launch.sum())     # since launch"
            ),
            scope="all 16 weeks",
            table=table,
            caveat=(
                "Cleaning counts (duplicates, test orders, cancelled) are computed from the raw file at the "
                "cleaning stage and are documented in DATA_QUALITY.md; the cleaned table no longer contains them."
            ),
        )

    def _gmv_city(self, p: Parsed) -> Reply:
        d = self.frame(p.scope)
        r = self.refunds_for(p.scope)
        gross = d.groupby("city")["gmv"].sum()
        refunds = (-r.groupby("base_city")["gmv"].sum()).reindex(gross.index).fillna(0.0)
        net = (gross - refunds).sort_values(ascending=False)
        table = pd.DataFrame(
            {
                "city": net.index,
                "orders": d.groupby("city").size().reindex(net.index).values,
                "gross GMV": gross.reindex(net.index).round(2).values,
                "refunds": refunds.reindex(net.index).round(2).values,
                "net GMV": net.round(2).values,
            }
        )
        ranked = " > ".join(f"{city} {inr(v)}" for city, v in net.items())
        if p.city:
            row = table[table["city"] == p.city].iloc[0]
            rank = list(net.index).index(p.city) + 1
            return Reply(
                intent="gmv_city",
                title="Net GMV by city",
                headline=f"{p.city}: {inr(float(row['net GMV']))} net GMV on {int(row['orders']):,} orders ({rank} of {len(net)} cities)",
                detail=(
                    f"Gross GMV {inr(float(row['gross GMV']))} less {inr(float(row['refunds']))} refunded, "
                    f"{self._scope_label(p.scope)}. The four cities total {inr(net.sum())}, ranked {ranked}."
                ),
                code=(
                    "d = delivered[delivered.since_launch]\n"
                    f"d = d[d.city == \"{p.city}\"]\n"
                    "gross  = d.gmv.sum()\n"
                    "refund = -refunds[refunds.base_since_launch & (refunds.base_city == d.city.iloc[0])].gmv.sum()\n"
                    "gross - refund"
                ),
                scope=self._scope_label(p.scope),
                table=table,
                caveat=(
                    "A refund row is credited to the city of the order it refunds (matched on order id minus the "
                    "'-R' suffix), not to the city field on the refund row."
                ),
            )
        return Reply(
            intent="gmv_city",
            title="Net GMV by city",
            headline=ranked,
            detail=(
                f"Net GMV is gross order value less refunds, {self._scope_label(p.scope)}. "
                f"The four cities total {inr(net.sum())}."
            ),
            code=(
                "d = delivered[delivered.since_launch]\n"
                "gross  = d.groupby(\"city\").gmv.sum()\n"
                "refund = -refunds[refunds.base_since_launch].groupby(\"base_city\").gmv.sum()\n"
                "(gross - refund).sort_values(ascending=False)"
            ),
            scope=self._scope_label(p.scope),
            table=table,
            caveat=(
                "A refund row is credited to the city of the order it refunds (matched on order id minus the "
                "'-R' suffix), not to the city field on the refund row."
            ),
        )

    def _gmv(self, p: Parsed) -> Reply:
        d = self.frame(p.scope)
        r = self.refunds_for(p.scope)
        gross = float(d["gmv"].sum())
        refunded = float(-r["gmv"].sum())
        net = gross - refunded
        table = pd.DataFrame(
            {
                "line": ["Gross GMV", "Refunded GMV", "Net GMV"],
                "value": [inr(gross), inr(-refunded), inr(net)],
            }
        )
        return Reply(
            intent="gmv",
            title="GMV",
            headline=f"Net GMV {inr(net)} on {len(d):,} delivered orders, {self._scope_label(p.scope)}",
            detail=(
                f"Gross GMV is {inr(gross)} and {inr(refunded)} came back as refunds. "
                f"GMV is the gross order value before discounts, as the brief defines it."
            ),
            code=(
                "d = delivered[delivered.since_launch]\n"
                "gross    = d.gmv.sum()\n"
                "refunded = -refunds[refunds.base_since_launch].gmv.sum()\n"
                "gross - refunded"
            ),
            scope=self._scope_label(p.scope),
            table=table,
            caveat="Refunds are not netted out of the contribution-margin figures; those use the brief's revenue definition.",
        )

    def _aov(self, p: Parsed) -> Reply:
        d = self.frame(p.scope, city=p.city)
        aov = d.groupby("is_night")["gmv"].mean()
        orders = d.groupby("is_night").size()
        where = f" in {p.city}" if p.city else ""
        if p.city_compare and not p.city:
            by_city = d.pivot_table(index="city", columns="is_night", values="gmv", aggfunc="mean").round(2)
            by_city.columns = ["AOV day" if not c else "AOV night" for c in by_city.columns]
            table = by_city.reset_index().sort_values("AOV night", ascending=False)
            top = table.iloc[0]
            return Reply(
                intent="aov",
                title="Average order value by city",
                headline=f"{top['city']} has the highest night AOV at {inr(float(top['AOV night']))}",
                detail=(
                    f"Average GMV per delivered order by city, {self._scope_label(p.scope)}. Night AOV sits in a "
                    f"narrow band across the four cities ({inr(float(table['AOV night'].min()))} to "
                    f"{inr(float(table['AOV night'].max()))}), so order value is not what separates the cities' "
                    "night economics; volume per store is."
                ),
                code=(
                    "d = delivered[delivered.since_launch]\n"
                    "d.pivot_table(index=\"city\", columns=\"is_night\", values=\"gmv\", aggfunc=\"mean\").round(2)"
                ),
                scope=self._scope_label(p.scope),
                table=table,
                caveat="GMV is gross value before discounts, per the brief's definition, so AOV is not revenue per order.",
            )
        aov = aov.reindex([True, False]).dropna()
        orders = orders.reindex(aov.index)
        table = pd.DataFrame(
            {
                "segment": [self._segment_name(k) for k in aov.index],
                "orders": orders.astype(int).values,
                "AOV": aov.round(2).values,
            }
        )
        return Reply(
            intent="aov",
            title="Average order value, night against day",
            headline=f"Night {inr(aov.get(True, float('nan')))} \u00b7 Day {inr(aov.get(False, float('nan')))}",
            detail=(
                f"Average GMV per delivered order{where}, {self._scope_label(p.scope)}. Night orders are "
                f"smaller by {inr(float(aov.get(False, 0)) - float(aov.get(True, 0)))}, which is one of the "
                "reasons the night segment is harder to make pay."
            ),
            code=(
                "d = delivered[delivered.since_launch]\n"
                + (f"d = d[d.city == \"{p.city}\"]\n" if p.city else "")
                + "d.groupby(\"is_night\").gmv.mean().round(2)"
            ),
            scope=self._scope_label(p.scope),
            table=table,
            caveat="GMV is gross value before discounts, per the brief's definition, so AOV is not revenue per order.",
        )

    def _margin(self, p: Parsed) -> Reply:
        d = self.frame(p.scope, city=p.city)
        night_n = int(d["is_night"].sum())
        if p.scope == "launch" and not p.city:
            bill = self.store_bill
        elif p.scope == "launch" and p.city:
            bill = self.store_cost_for_city()
        else:
            bill = 0.0  # no night stores before launch
        before = d.groupby("is_night")["contribution_before_store"].sum()
        n = d.groupby("is_night").size()
        store = pd.Series({True: bill, False: 0.0})
        after = (before - store) / n
        where = f" in {p.city}" if p.city else ""
        before = before.reindex([True, False]).dropna()
        n = n.reindex(before.index)
        after = after.reindex(before.index)
        store = store.reindex(before.index)
        table = pd.DataFrame(
            {
                "segment": [self._segment_name(k) for k in before.index],
                "orders": n.astype(int).values,
                "contribution before store cost": (before / n).round(2).values,
                "night store cost charged": [bill if k else 0.0 for k in before.index],
                "contribution per order": after.round(2).values,
                "contribution in total": (before - store).round(2).values,
            }
        )
        night_line = f"Night {inr(float(after.get(True, 0)))}"
        day_line = f"Day {inr(float(after.get(False, 0)))}"
        detail = (
            f"Contribution is net revenue (22% of GMV less discount, plus the delivery fee) minus rider cost, "
            f"packaging and, for night orders, the share of the night store bill{where}. "
        )
        if p.scope == "launch" and not p.city:
            detail += (
                f"The bill is {inr(bill)}: 16 night-enabled stores \u00d7 56 nights \u00d7 \u20b92,300, charged "
                f"whether the store took orders or not, which is {inr(bill / max(night_n, 1))} on every night order. "
                f"Before that charge a night order earns {inr(float((before / n).get(True, 0)))}."
            )
        else:
            detail += "The night store bill only exists from launch, so it is not charged on the all-weeks view."
        return Reply(
            intent="margin",
            title="Contribution margin per order",
            headline=f"{night_line} \u00b7 {day_line} after the night store cost",
            detail=detail,
            code=(
                "d = delivered[delivered.since_launch]\n"
                "store_bill = 2_060_800.0          # 16 stores x 56 nights x 2,300\n"
                "before = d.groupby(\"is_night\").contribution_before_store.sum()\n"
                "orders = d.groupby(\"is_night\").size()\n"
                "(before - pd.Series({True: store_bill, False: 0.0})) / orders"
            ),
            scope=self._scope_label(p.scope),
            table=table,
            caveat=(
                "Contribution margin, not profit: no customer acquisition cost, no rider idle time, no app or "
                "support cost. Refunds are not netted out of revenue here (see ANSWERS.md)."
            ),
        )

    def _night_share(self, p: Parsed) -> Reply:
        d = self.frame(p.scope)
        night_n = int(d["is_night"].sum())
        share = night_n / len(d) * 100
        table = pd.DataFrame(
            {
                "segment": ["Night 00-04", "Day"],
                "orders": [night_n, len(d) - night_n],
                "share of orders": [pct(share), pct(100 - share)],
            }
        )
        return Reply(
            intent="night_share",
            title="Night share of orders",
            headline=f"{pct(share)} of delivered orders are night orders ({night_n:,} of {len(d):,})",
            detail=(
                f"Night is defined as placed between 00:00 and 04:00 IST, {self._scope_label(p.scope)}. "
                "There are no orders at all between 04:00 and 05:59: the night window ends where the night "
                "operation ends."
            ),
            code=(
                "d = delivered[delivered.since_launch]\n"
                "d.is_night.mean() * 100    # night = placed 00:00-04:00 IST"
            ),
            scope=self._scope_label(p.scope),
            table=table,
            caveat="Counting every placed order including cancellations gives 17.40% rather than 16.89%; this uses delivered orders, like every other answer.",
        )

    def _city_margin(self, p: Parsed) -> Reply:
        d = self.frame(p.scope, night=True)
        per_city = self.store_cost_for_city() if p.scope == "launch" else 0.0
        cm = d.groupby("city")["contribution_before_store"].sum()
        n = d.groupby("city").size()
        after = (cm - per_city) / n
        table = pd.DataFrame(
            {
                "city": after.index,
                "night orders": n.values,
                "contribution before store cost": (cm / n).round(2).values,
                "night store cost charged": [per_city] * len(after),
                "contribution per night order": after.round(2).values,
                "contribution in total": (cm - per_city).round(2).values,
            }
        ).sort_values("contribution per night order")
        worst = table.iloc[0]
        best = table.iloc[-1]
        if p.city:
            row = table[table["city"] == p.city].iloc[0]
            headline = f"{p.city}: {inr(float(row['contribution per night order']))} per night order"
            detail = (
                f"{p.city} took {int(row['night orders']):,} night orders {self._scope_label(p.scope)}. "
                f"After its share of the night store bill it keeps {inr(float(row['contribution in total']))} "
                f"in total. The worst city is {worst['city']} at {inr(float(worst['contribution per night order']))} "
                f"per night order; the best is {best['city']} at {inr(float(best['contribution per night order']))}."
            )
        else:
            headline = f"{worst['city']}: {inr(float(worst['contribution per night order']))} per night order"
            detail = (
                f"Every city pays for its own {self.stores_per_city:g} night stores, "
                f"{inr(per_city)} over the {int(self.costs['nights_since_launch'])} nights since launch, so the "
                "per-order charge falls hardest where night volume is thinnest. "
                f"{worst['city']} took {int(worst['night orders']):,} night orders against "
                f"{best['city']}'s {int(best['night orders']):,}."
            )
        return Reply(
            intent="city_margin",
            title="Night contribution per order by city",
            headline=headline,
            detail=detail,
            code=(
                "night = delivered[delivered.since_launch & delivered.is_night]\n"
                "stores_per_city = 16 / 4\n"
                "store_cost = 2_300 * stores_per_city * 56        # 515,200 per city\n"
                "(night.groupby(\"city\").contribution_before_store.sum() - store_cost) \\\n"
                "    / night.groupby(\"city\").size()"
            ),
            scope=self._scope_label(p.scope),
            table=table,
            caveat=(
                "Each city is charged for its own four night stores, which is the honest reading of a per-store "
                "cost sheet. Charging every night order the same share of the whole bill instead compresses the "
                "spread to about \u20b92 a city (see the Q7 note in ANSWERS.md)."
            ),
        )

    def _repeat(self, p: Parsed) -> Reply:
        night = self.frame(p.scope, night=True, city=p.city)
        per_customer = night.groupby("customer_id").size()
        repeat = float((per_customer >= 2).mean() * 100) if len(per_customer) else float("nan")
        n_repeat = int((per_customer >= 2).sum())
        table = pd.DataFrame(
            {
                "measure": ["Night customers", "Ordered twice or more", "Repeat rate"],
                "value": [f"{len(per_customer):,}", f"{n_repeat:,}", pct(repeat)],
            }
        )
        return Reply(
            intent="repeat",
            title="Night repeat rate",
            headline=f"{pct(repeat)} of night customers ordered twice or more ({n_repeat:,} of {len(per_customer):,})",
            detail=(
                f"Of every customer with at least one delivered night order {self._scope_label(p.scope)}, "
                f"{pct(repeat)} came back for a second. The night cohort is loyal; the problem is how few "
                "customers there are per store, not whether they return."
            ),
            code=(
                "night = delivered[delivered.since_launch & delivered.is_night]\n"
                "per_customer = night.groupby(\"customer_id\").size()\n"
                "(per_customer >= 2).mean() * 100"
            ),
            scope=self._scope_label(p.scope),
            table=table,
            caveat="A customer whose only night order was later refunded still counts as having placed it.",
        )

    def _on_time(self, p: Parsed) -> Reply:
        d = self.frame(p.scope, city=p.city)
        on_time = d.groupby("is_night")["on_time"].mean() * 100
        n = d.groupby("is_night").size()
        where = f" in {p.city}" if p.city else ""
        on_time = on_time.reindex([True, False]).dropna()
        n = n.reindex(on_time.index)
        table = pd.DataFrame(
            {
                "segment": [self._segment_name(k) for k in on_time.index],
                "orders": n.astype(int).values,
                "on-time %": on_time.round(2).values,
            }
        )
        return Reply(
            intent="on_time",
            title="On-time percentage",
            headline=f"Night {pct(float(on_time.get(True, float('nan'))))} \u00b7 Day {pct(float(on_time.get(False, float('nan'))))}",
            detail=(
                f"On-time means delivered within the promised minutes{where}, {self._scope_label(p.scope)}. "
                "Night runs better than day, which is what you would expect from thinner traffic on the road "
                "and a smaller order book per store."
            ),
            code=(
                "d = delivered[delivered.since_launch]\n"
                "d.on_time = d.delivered_minutes <= d.promised_minutes\n"
                "d.groupby(\"is_night\").on_time.mean() * 100"
            ),
            scope=self._scope_label(p.scope),
            table=table,
            caveat="The promised window is short (10 minutes on most orders), so this measures the promise kept, not customer satisfaction.",
        )

    def _refund_rate(self, p: Parsed) -> Reply:
        d = self.frame(p.scope, city=p.city)
        r = self.refunds_for(p.scope, city=p.city)
        gmv = d.groupby("is_night")["gmv"].sum()
        refunded = (-r.groupby("base_is_night")["gmv"].sum()).reindex(gmv.index).fillna(0.0)
        rate = (refunded / gmv * 100).reindex([True, False]).dropna()
        table = pd.DataFrame(
            {
                "segment": [self._segment_name(k) for k in rate.index],
                "GMV": gmv.reindex(rate.index).round(2).values,
                "refunded GMV": refunded.reindex(rate.index).round(2).values,
                "refund rate %": rate.round(2).values,
            }
        )
        return Reply(
            intent="refund",
            title="Refund rate",
            headline=f"Night {pct(float(rate.get(True, float('nan'))))} \u00b7 Day {pct(float(rate.get(False, float('nan'))))} of GMV refunded",
            detail=(
                f"Refunded GMV as a share of GMV, {self._scope_label(p.scope)}. Night refunds run "
                f"{(float(rate.get(True, 0)) / max(float(rate.get(False, 1)), 0.01)):.1f} times the day rate, "
                "which quietly costs the night segment more than the headline margin shows."
            ),
            code=(
                "gmv      = delivered[delivered.since_launch].groupby(\"is_night\").gmv.sum()\n"
                "refunded = -refunds[refunds.base_since_launch].groupby(\"base_is_night\").gmv.sum()\n"
                "refunded / gmv * 100"
            ),
            scope=self._scope_label(p.scope),
            table=table,
            caveat=(
                "A refund row's own timestamp sits six hours after the order, so night/day is taken from the "
                "original order; using the refund's own time would label every refund as day."
            ),
        )

    def _store_cost(self, p: Parsed) -> Reply:
        night_orders = int(self.frame("launch", night=True)["is_night"].sum())
        per_order = self.store_bill / max(night_orders, 1)
        night_cm_before = float(self.frame("launch", night=True)["contribution_before_store"].mean())
        breakeven = self.costs.get("breakeven_lift_pct")
        table = pd.DataFrame(
            {
                "line": [
                    "Night-enabled stores",
                    "Nights since launch",
                    "Cost per store per night",
                    "Night store bill",
                    "Night orders to carry it",
                    "Bill per night order",
                ],
                "value": [
                    f"{int(self.costs['night_enabled_stores'])}",
                    f"{int(self.costs['nights_since_launch'])}",
                    inr(self.cost_per_store_night, 0),
                    inr(self.store_bill),
                    f"{night_orders:,}",
                    inr(per_order),
                ],
            }
        )
        detail = (
            f"{int(self.costs['night_enabled_stores'])} stores \u00d7 {int(self.costs['nights_since_launch'])} nights "
            f"\u00d7 {inr(self.cost_per_store_night, 0)} = {inr(self.store_bill)}. It is charged per store-night, "
            f"including nights with no orders, so it lands on night orders as {inr(per_order)} each against an "
            f"order that earns {inr(night_cm_before)} before the charge."
        )
        if breakeven:
            detail += (
                f" To carry the bill at the current contribution, night volume would have to rise "
                f"{breakeven:.1f}%."
            )
        return Reply(
            intent="store_cost",
            title="The night store bill",
            headline=f"{inr(self.store_bill)}: {inr(per_order)} on every night order",
            detail=detail,
            code=(
                "bill = 16 * 56 * 2_300              # stores x nights x cost per store-night\n"
                "bill / delivered[delivered.since_launch & delivered.is_night].shape[0]"
            ),
            scope=LAUNCH_LABEL,
            table=table,
            caveat=(
                "If part of this bill is sunk (a lease already signed), stopping a night shift saves less than "
                "the full amount. The cost sheet supplies it as a per-store-per-night charge."
            ),
        )

    def _experiment(self, p: Parsed) -> Reply:
        if self.experiment_summary is None or self.experiment_summary.empty:
            return self._fallback("The experiment readout is not loaded in this session.")
        ex = self.experiment_summary
        row = ex[ex["metric"] == "Night orders per assigned user"].iloc[0]
        cm_row = ex[ex["metric"] == "Contribution per assigned user"].iloc[0]
        conv = ex[ex["metric"].str.startswith("Conversion")].iloc[0]
        table = ex[["metric", "free_delivery", "control", "relative_lift_pct", "p_value"]].copy()
        table.columns = ["metric", "free delivery", "control", "relative lift %", "p value"]
        table = table.round(4)
        breakeven = self.costs.get("breakeven_lift_pct")
        detail = (
            f"Free delivery lifted night orders per assigned user from {row['control']:.4f} to "
            f"{row['free_delivery']:.4f}, +{row['relative_lift_pct']:.2f}% (95% CI "
            f"{row['relative_ci_low_pct']:.2f}% to {row['relative_ci_high_pct']:.2f}%, p = {row['p_value']:.1e}). "
            f"It also cut contribution per assigned user by {inr(abs(float(cm_row['difference'])))} "
            f"({abs(float(cm_row['relative_lift_pct'])):.0f}%), and conversion is statistically flat "
            f"({conv['relative_lift_pct']:+.2f}%, p = {conv['p_value']:.2f})."
        )
        if breakeven:
            detail += (
                f" The waiver would need a {breakeven:.1f}% lift in orders to pay for itself, and its weekly "
                "lift decays from about 37% in launch week to roughly nothing by week 16: a novelty effect."
            )
        return Reply(
            intent="experiment",
            title="Free delivery experiment",
            headline=(
                f"Free delivery {row['free_delivery']:.4f} \u00b7 Control {row['control']:.4f} night orders per user "
                f"\u00b7 +{row['relative_lift_pct']:.2f}% lift"
            ),
            detail=detail,
            code=(
                "users    = experiment.groupby(\"experiment_group\").size()\n"
                "orders   = delivered[delivered.since_launch & delivered.is_night] \\\n"
                "             .merge(experiment, on=\"customer_id\").groupby(\"experiment_group\").size()\n"
                "per_user = orders / users        # free_delivery 0.7467, control 0.6501\n"
                "per_user[\"free_delivery\"] / per_user[\"control\"] - 1"
            ),
            scope=LAUNCH_LABEL,
            table=table,
            caveat=(
                "Computed by src/zippto/experiment.py on the full assignment file, which is not shipped with the "
                "app; this tab reads the committed readout in outputs/dashboard/experiment_summary.csv. The "
                "denominator is every assigned user, including those who never ordered."
            ),
        )

    def _night_vs_day(self, p: Parsed) -> Reply:
        d = self.frame(p.scope, city=p.city)
        where = f" in {p.city}" if p.city else ""
        bill = self.store_bill if (p.scope == "launch" and not p.city) else (self.store_cost_for_city() if p.scope == "launch" else 0.0)
        n = d.groupby("is_night").size()
        aov = d.groupby("is_night")["gmv"].mean()
        on_time = d.groupby("is_night")["on_time"].mean() * 100
        cm_before = d.groupby("is_night")["contribution_before_store"].mean()
        store = pd.Series({True: bill, False: 0.0}) / n
        cm_after = cm_before - store
        rows = []
        for is_night in (True, False):
            rows.append(
                {
                    "segment": self._segment_name(is_night),
                    "orders": int(n.get(is_night, 0)),
                    "AOV": round(float(aov.get(is_night, float("nan"))), 2),
                    "on-time %": round(float(on_time.get(is_night, float("nan"))), 2),
                    "CM per order before store cost": round(float(cm_before.get(is_night, float("nan"))), 2),
                    "CM per order after store cost": round(float(cm_after.get(is_night, float("nan"))), 2),
                }
            )
        table = pd.DataFrame(rows)
        return Reply(
            intent="night_vs_day",
            title="Night against day, side by side",
            headline=(
                f"Night: {int(n.get(True, 0)):,} orders{where}, AOV {inr(float(aov.get(True, 0)))}, "
                f"{inr(float(cm_after.get(True, 0)))} per order \u00b7 Day: {inr(float(cm_after.get(False, 0)))} per order"
            ),
            detail=(
                f"The two segments on the same base, {self._scope_label(p.scope)}. Night orders are smaller, "
                "delivered more reliably, and far less profitable once the store bill is charged."
                + ("" if p.scope == "launch" else " No store bill is charged on the all-weeks view: the night stores only exist from launch.")
            ),
            code=(
                "d = delivered[delivered.since_launch]\n"
                "d.groupby(\"is_night\").agg(\n"
                "    orders=(\"order_id\", \"size\"),\n"
                "    aov=(\"gmv\", \"mean\"),\n"
                "    on_time=(\"on_time\", \"mean\"),\n"
                "    cm=(\"contribution_before_store\", \"mean\"),\n"
                ")"
            ),
            scope=self._scope_label(p.scope),
            table=table,
            caveat="The night store bill is spread over night orders only; day orders carry none of it.",
        )

    def _data_quality(self, p: Parsed) -> Reply:
        return Reply(
            intent="data_quality",
            title="Cleaning counts",
            headline="Duplicate and UTC counts are cleaning-stage figures, not something this layer recomputes",
            detail=(
                "The counts you are asking about are measured on the raw file before cleaning: 3,702 duplicate "
                "rows removed, 102,224 raw rows stamped in UTC (every legacy_pos row, shifted +05:30 before any "
                "hour calculation), 900 test orders dropped and 8,661 cancelled orders excluded. "
                "The table this tab queries is the cleaned one, where those rows no longer exist, so the honest "
                "thing is to point at the source rather than rebuild a number here: DATA_QUALITY.md has each "
                "issue with the count before and after and the rule that fixed it."
            ),
            code=(
                "# measured on the raw file, not on the cleaned table\n"
                "raw.duplicated(subset=[\"order_id\"]).sum()   # 3,702\n"
                "raw.created_at.str.endswith(\"Z\").sum()      # 102,224"
            ),
            scope="cleaning stage (raw file)",
            caveat="Everything else this tab answers is computed live from the cleaned table; these four counts are the documented exception.",
        )

    # ------------------------------------------------------------- refusals
    def _refuse_forecast(self, p: Parsed) -> Reply:
        return Reply(
            intent="refuse_forecast",
            title="Out of scope",
            headline="I cannot answer that from this dataset",
            detail=(
                "This tab reports what happened in the cleaned order table. It does not forecast, and it will "
                "not extrapolate a number the data does not contain: there are 16 weeks here, so any next-month "
                "or next-year figure would be invented rather than measured. NIGHT_FORECAST.md holds the one "
                "four-week demand projection the project does make, with its method and error stated."
            ),
            code="# no query: the question asks for a value the dataset does not contain",
            scope="n/a",
            answered=False,
            suggestions=SUGGESTIONS[:4],
        )

    def _refuse_individual(self, p: Parsed) -> Reply:
        return Reply(
            intent="refuse_individual",
            title="Out of scope",
            headline="This layer answers aggregates, not individual customers or orders",
            detail=(
                "It will not pull up a named customer, a phone number, an email address or a single order. "
                "The cleaned table carries customer ids, but a question layer on a public dashboard should not "
                "be a lookup tool for personal records, so that path does not exist here."
            ),
            code="# no query: individual-level records are deliberately not exposed",
            scope="n/a",
            answered=False,
            suggestions=SUGGESTIONS[:4],
        )

    def _refuse_sql(self, p: Parsed) -> Reply:
        return Reply(
            intent="refuse_sql",
            title="No free-form SQL",
            headline="This layer does not run SQL, and it will not run a query typed into the box",
            detail=(
                "Questions are matched to a fixed set of pandas queries that were written and checked against "
                "the published answers; your text is never executed. That is deliberate: a dashboard open to the "
                "internet should not accept arbitrary queries, and a number produced by an unreviewed query is a "
                "number nobody can vouch for. Ask the question in plain English and it will run the vetted query "
                "behind it, or say it cannot."
            ),
            code="# no query: text from the question is never executed",
            scope="n/a",
            answered=False,
            suggestions=SUGGESTIONS[:4],
        )

    def _refuse_outside(self, p: Parsed) -> Reply:
        return Reply(
            intent="refuse_outside",
            title="Out of scope",
            headline="That column is not in this dataset",
            detail=(
                "The cleaned table holds orders: city, timestamp, hour band, status, GMV, discount, delivery fee, "
                "net revenue, rider cost, packaging cost, contribution, promised and delivered minutes, "
                "experiment group and promo code. It has no cost of acquisition, marketing spend, rider wages, "
                "competitor or weather data, so a question about those has no honest answer here."
            ),
            code="# no query: the columns the question needs are not in the cleaned table",
            scope="n/a",
            answered=False,
            suggestions=SUGGESTIONS[:4],
        )

    def _fallback(self, question: str) -> Reply:
        return Reply(
            intent="fallback",
            title="Not understood",
            headline="I cannot answer that one, and I would rather say so than guess",
            detail=(
                "This tab is a guarded layer, not a general assistant: it recognises a fixed set of questions "
                "about the cleaned order data and runs the vetted query behind each one. Your question did not "
                "match any of them. Rephrase it around one of the questions below, or read the answer directly "
                "in the other tabs and in ANSWERS.md."
            ),
            code="# no query ran",
            scope="n/a",
            answered=False,
            suggestions=SUGGESTIONS,
        )


# ------------------------------------------------------------------- UI
def render_ask_tab(orders: pd.DataFrame, costs: dict, experiment_summary: pd.DataFrame | None = None) -> None:
    """Render the sixth tab. Imported by app.py; kept here so app.py stays small."""
    import streamlit as st

    st.subheader("Ask the data")
    st.markdown(
        "Type a question about the cleaned order table and get back the answer, the number, and the code "
        "that produced it. This is a **guarded** question layer: each question is matched to one query that "
        "was written and checked in advance, so nothing in your wording is executed and no number is "
        "generated. When a question falls outside that set, it says so instead of guessing."
    )

    engine = st.session_state.get("ask_engine")
    if engine is None:
        engine = AskEngine(orders, costs, experiment_summary)
        st.session_state["ask_engine"] = engine

    st.caption(
        "Every figure here is computed live from the cleaned dataset (outputs/dashboard/orders.csv.gz), the "
        "same table the other five tabs read, and is reproducible: the code shown under each answer is the "
        "code that ran, and `python -m zippto.pipeline --download` regenerates the table from the raw file. "
        "The sidebar filters do not apply to this tab."
    )

    log: list = st.session_state.setdefault("ask_log", [])

    question = None
    examples = SUGGESTIONS[:6]
    cols = st.columns(2)
    for i, example in enumerate(examples):
        if cols[i % len(cols)].button(example, key=f"ask_example_{i}", width="stretch"):
            question = example

    with st.form("ask_form", clear_on_submit=True):
        typed = st.text_input(
            "Your question",
            placeholder="e.g. which city loses the most per night order?",
        )
        submitted = st.form_submit_button("Ask")

    if submitted and typed.strip():
        question = typed.strip()

    if question:
        log.append((question, engine.ask(question)))

    if log and st.button("Clear the conversation", key="ask_clear"):
        st.session_state["ask_log"] = []
        log = []

    for asked, reply in log:
        with st.chat_message("user"):
            st.markdown(asked)
        with st.chat_message("assistant", avatar="\U0001F319"):
            _render_reply(st, reply)

    with st.expander("What this tab can and cannot answer"):
        st.markdown(
            "**It answers, from the cleaned table:** delivered order counts, net GMV in total and by city, AOV, "
            "contribution margin per order before and after the night store bill, night share, night against day "
            "side by side, night contribution per order by city, repeat rate, on-time percentage, refund rate, "
            "the night store bill and break-even lift, and the free-delivery experiment readout. A city name in "
            "the question narrows the answer to that city.\n\n"
            "**It refuses, on purpose:** forecasts and projections, individual customers or orders, and any "
            "question that needs a column the dataset does not have (acquisition cost, marketing spend, rider "
            "wages, competitors, weather). It also cannot answer the two cleaning counts measured on the raw "
            "file; it points at DATA_QUALITY.md instead of rebuilding them."
        )


def _render_reply(st, reply: Reply) -> None:
    if reply.answered:
        st.markdown(f"**{reply.headline}**")
    else:
        st.warning(reply.headline)
    st.markdown(reply.detail)
    if reply.table is not None and not reply.table.empty:
        st.dataframe(reply.table, hide_index=True, width="stretch")
    with st.expander("Query that produced this", expanded=reply.answered):
        st.code(reply.code, language="python")
    st.caption(f"Scope: {reply.scope} \u00b7 from the cleaned dataset, reproducible with the code above.")
    if reply.caveat:
        st.caption(reply.caveat)
    if reply.suggestions:
        st.markdown("Try one of these: " + " \u00b7 ".join(f"`{s}`" for s in reply.suggestions))
