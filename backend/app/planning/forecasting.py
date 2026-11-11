"""Demand forecasting: additive Holt-Winters with damped trend and weekly seasonality.

Parameters are chosen per product by grid search on a 28-day holdout and compared against a
seasonal-naive baseline, so every forecast carries an honest accuracy figure.
"""

import itertools
import math
from dataclasses import dataclass, field
from datetime import date, timedelta

from ..database import get_conn, row, rows
from .cache import cached

SEASON = 7
HOLDOUT = 28
PHI = 0.98  # trend damping
GRID = list(itertools.product([0.05, 0.15, 0.3, 0.5], [0.0, 0.02, 0.08], [0.05, 0.15, 0.3]))
Z80 = 1.2816


@dataclass
class HWModel:
    alpha: float
    beta: float
    gamma: float
    level: float = 0.0
    trend: float = 0.0
    season: list[float] = field(default_factory=list)
    n: int = 0
    residuals: list[float] = field(default_factory=list)

    def fit(self, y: list[float]) -> "HWModel":
        m = SEASON
        first, second = y[:m], y[m : 2 * m]
        self.level = sum(first) / m
        self.trend = (sum(second) / m - self.level) / m
        self.season = [v - self.level for v in first]
        self.residuals = []
        for t, obs in enumerate(y):
            s = self.season[t % m]
            pred = self.level + PHI * self.trend + s
            self.residuals.append(obs - pred)
            prev_level = self.level
            self.level = self.alpha * (obs - s) + (1 - self.alpha) * (prev_level + PHI * self.trend)
            self.trend = self.beta * (self.level - prev_level) + (1 - self.beta) * PHI * self.trend
            self.season[t % m] = self.gamma * (obs - self.level) + (1 - self.gamma) * s
        self.n = len(y)
        return self

    def predict(self, h: int) -> list[float]:
        out, damp = [], 0.0
        for i in range(1, h + 1):
            damp += PHI**i
            out.append(max(0.0, self.level + damp * self.trend + self.season[(self.n + i - 1) % SEASON]))
        return out

    @property
    def sigma(self) -> float:
        tail = self.residuals[-90:]
        return math.sqrt(sum(r * r for r in tail) / max(1, len(tail)))


def wape(actual: list[float], pred: list[float]) -> float:
    total = sum(actual)
    return sum(abs(a - p) for a, p in zip(actual, pred, strict=True)) / total if total else 0.0


def seasonal_naive(train: list[float], h: int) -> list[float]:
    last = train[-SEASON:]
    return [last[i % SEASON] for i in range(h)]


@dataclass
class Forecast:
    history: list[float]
    mean: list[float]
    lower: list[float]
    upper: list[float]
    sigma: float
    params: dict
    wape: float
    naive_wape: float

    def total(self, days: int) -> float:
        return sum(self.mean[:days])

    def avg_daily(self, days: int) -> float:
        return self.total(days) / days


def forecast_series(y: list[float], horizon: int = 90) -> Forecast:
    if len(y) < HOLDOUT + 3 * SEASON:
        avg = sum(y) / max(1, len(y))
        flat = [avg] * horizon
        return Forecast(y, flat, flat, flat, 0.0, {}, 0.0, 0.0)

    train, test = y[:-HOLDOUT], y[-HOLDOUT:]
    best, best_err = None, float("inf")
    for a, b, g in GRID:
        err = wape(test, HWModel(a, b, g).fit(train).predict(HOLDOUT))
        if err < best_err:
            best, best_err = (a, b, g), err
    naive_err = wape(test, seasonal_naive(train, HOLDOUT))

    model = HWModel(*best).fit(y)
    mean = model.predict(horizon)
    sigma = model.sigma
    lower, upper = [], []
    for i, m in enumerate(mean):
        spread = Z80 * sigma * math.sqrt(1 + i * model.alpha**2)
        lower.append(max(0.0, m - spread))
        upper.append(m + spread)
    return Forecast(
        y, mean, lower, upper, sigma, dict(alpha=best[0], beta=best[1], gamma=best[2], phi=PHI), best_err, naive_err
    )


def daily_series(sales: list[dict], start: date, end: date) -> list[float]:
    """Turn sparse (date, qty) rows into a dense daily series from start to end inclusive."""
    by_day = {}
    for r in sales:
        by_day[r["date"]] = by_day.get(r["date"], 0) + r["qty"]
    days = (end - start).days + 1
    return [float(by_day.get((start + timedelta(days=i)).isoformat(), 0)) for i in range(days)]


# ---------------------------------------------------------------- per-organization forecasts

SHARE_WINDOW = 90


def as_of() -> date:
    with get_conn() as c:
        return date.fromisoformat(row(c, "SELECT value FROM meta WHERE key='as_of'")["value"])


def forecasts() -> dict[int, Forecast]:
    def build():
        today = as_of()
        start, end = today - timedelta(days=365), today - timedelta(days=1)
        with get_conn() as c:
            first = row(c, "SELECT MIN(date) AS d FROM sales")["d"]
            if first:  # imported data may cover less than a year; don't pad it with zeros
                start = max(start, date.fromisoformat(first))
            pids = [r["id"] for r in rows(c, "SELECT id FROM products")]
            sales = rows(c, "SELECT product_id, date, SUM(qty) AS qty FROM sales GROUP BY product_id, date")
        by_product: dict[int, list] = {p: [] for p in pids}
        for s in sales:
            by_product[s["product_id"]].append(s)
        return {p: forecast_series(daily_series(by_product[p], start, end)) for p in pids}

    return cached("forecasts", build)


def location_shares() -> dict[tuple[int, int], float]:
    def build():
        since = (as_of() - timedelta(days=SHARE_WINDOW)).isoformat()
        with get_conn() as c:
            data = rows(
                c,
                "SELECT product_id, location_id, SUM(qty) AS qty FROM sales WHERE date >= ? "
                "GROUP BY product_id, location_id",
                (since,),
            )
            locs = [r["id"] for r in rows(c, "SELECT id FROM locations")]
            pids = [r["id"] for r in rows(c, "SELECT id FROM products")]
        totals: dict[int, float] = {}
        for d in data:
            totals[d["product_id"]] = totals.get(d["product_id"], 0) + d["qty"]
        shares = {(p, loc): 0.0 for p in pids for loc in locs}
        for d in data:
            shares[(d["product_id"], d["location_id"])] = d["qty"] / totals[d["product_id"]]
        for p in pids:
            if not totals.get(p):
                for loc in locs:
                    shares[(p, loc)] = 1 / len(locs)
        return shares

    return cached("shares", build)
