"""Two ways a small eatery could cut its ingredient bill, each picked on 2021-2023 and scored once on 2024-2026.

1. Stock up: buy extra months of storable food when it is cheap.
2. Swap: cook less of whatever costs far more than usual this month.

    python analyze.py          pick the rules, print the 2021-2023 results only
    python analyze.py --test   also score them on 2024-2026 and write results.json
"""
import json
import pathlib
import sys
import warnings

import duckdb
import numpy as np

HERE = pathlib.Path(__file__).parent
SPLIT = 2024          # first test year
FIRST = 2021          # 2020 only fills the 12-month history the rules look back on

# item: (most extra months it can wait in the storeroom, share spoiled or tied up per month of waiting)
# The limits are well under the published ones because a storeroom here is hot and humid.
# The loss shares are my assumptions: change them and rerun.
STORABLE = {
    "Rice (regular, milled)": (3, 0.01),
    "Rice (well milled)": (3, 0.01),
    "Beans (mung)": (3, 0.01),
    "Onions (red)": (1, 0.08),
    "Garlic": (1, 0.08),
}
VEGETABLES = ["Eggplants", "Bitter melon", "Carrots", "Cabbage", "Squashes", "Choko", "Bottle gourd", "Beans (string)"]
PROTEIN = ["Fish (milkfish)", "Fish (roundscad)", "Fish (tilapia)", "Meat (chicken, whole)", "Meat (pork)"]
DROP = {8: 2, 5: 1}  # items to drop out of 8 vegetables or 5 proteins, a limit I set so the menu stays mostly the same


RAW = HERE / "data" / "raw_prices.csv.gz"


def panel(file=RAW):
    db = duckdb.connect()
    db.execute("create table raw as select * from read_csv(?)", [str(file)])
    db.execute((HERE / "sql" / "panel.sql").read_text())
    return db


def cost(prices, start, signal, ahead, loss):
    """Pesos to use 1 kg every month from start on. On a signal, buy `ahead` extra months at today's price."""
    total, stock = 0.0, 0
    for t in range(start, len(prices)):
        if stock:
            stock -= 1
            continue
        n = min(ahead if signal[t] else 0, len(prices) - 1 - t)
        # stock waiting j months shrinks, so buy a little more to end up with 1 kg
        total += sum(prices[t] / (1 - loss) ** j for j in range(n + 1))
        stock = n
    return total


def usual(past):
    """Middle price of the past months. Some markets joined late in 2020, so skip the blanks (all blank = unknown)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.nanmedian(past, axis=0)


def signals(prices, months):
    """Every rule tried: buy in a fixed month, or when today's price is well under its own past year."""
    past = np.array([usual(prices[max(0, t - 12):t]) if t >= 6 else np.nan for t in range(len(prices))])
    out = {("month", m): months == m for m in range(1, 13)}
    out |= {("dip", d): prices < past * (1 - d / 100) for d in (5, 10, 15, 20, 25, 30)}
    return out


def savings(markets, rule, ahead, loss, lo, hi):
    """Saving per market, as a share of buying every month, for the months in [lo, hi)."""
    out = []
    for prices, years, flags in markets:
        end = int((years < hi).sum())
        start = int((years < lo).sum())
        p = prices[:end]
        never = np.zeros(end, bool)
        out.append(1 - cost(p, start, flags[rule], ahead, loss) / cost(p, start, never, 0, loss))
    return np.array(out)


def stock_up(db, test):
    out = []
    for item, (limit, loss) in STORABLE.items():
        d = db.execute("select market, year(month) y, month(month) m, price from panel where item = ? order by 1, month", [item]).df()
        markets = [(p := g["price"].to_numpy(), g["y"].to_numpy(), signals(p, g["m"].to_numpy())) for _, g in d.groupby("market")]
        tried = {(rule, a): savings(markets, rule, a, loss, FIRST, SPLIT).mean()
                 for rule in markets[0][2] for a in range(1, limit + 1)}
        (rule, ahead), gain = max(tried.items(), key=lambda kv: kv[1])
        row = {"item": item, "markets": len(markets), "rule": list(rule), "months_ahead": ahead, "picked_on": gain}
        if test:
            s = savings(markets, rule, ahead, loss, SPLIT, 9999)
            row |= {"test": s.mean(), "test_markets_that_saved": int((s > 0).sum())}
        out.append(row)
    return out


def swap(db, items, test):
    """Cook equal pesos of every item, then drop the k that are furthest above usual and share their part out."""
    wide = db.execute("select market, item, month, price from panel where list_contains(?, item)", [items]).df()
    markets = []
    for name, g in wide.groupby("market"):
        t = g.pivot(index="month", columns="item", values="price")
        if t.shape[1] >= len(items) - 1:
            markets.append((name, t))
    years = markets[0][1].index.year
    first, split = int((years < FIRST).sum()), int((years < SPLIT).sum())

    def score(how, k, lo, hi):
        even, ours = [], []
        for _, t in markets:
            p = t.to_numpy()
            index = p / np.median(p[first:split], axis=0)        # 1.0 = this item's normal price here
            if how == "today":                                     # today's price against its own past year
                heat = np.array([p[i] / usual(p[max(0, i - 12):i]) for i in range(lo, hi)])
            elif how == "last_month":                              # same, but the menu was printed a month ago
                heat = np.array([p[i - 1] / usual(p[max(0, i - 13):i - 1]) for i in range(lo, hi)])
            else:                                                  # baseline: plan from last year's same month
                heat = index[np.maximum(np.arange(lo, hi) - 12, 0)]
            heat = np.where(np.isnan(heat), 1.0, heat)             # no history yet: call it normal, not overpriced
            keep = np.argsort(heat, axis=1)[:, :p.shape[1] - k]
            even.append(index[lo:hi].mean(axis=1))
            ours.append(np.take_along_axis(index[lo:hi], keep, axis=1).mean(axis=1))
        return np.array(even), np.array(ours)

    def gain(how, k, lo, hi):
        even, ours = score(how, k, lo, hi)
        return 1 - ours.sum(axis=1) / even.sum(axis=1)

    ks = range(1, len(items) // 2)
    out = {"items": items, "markets": len(markets), "picked_on": {}}
    for how in ("today", "last_month", "last_year"):
        out["picked_on"][how] = {k: gain(how, k, first, split).mean() for k in ks}
    k = out["drop"] = DROP[len(items)]
    if test:
        s = gain("today", k, split, len(years))
        even, ours = score("today", k, split, len(years))
        out |= {"test": s.mean(), "test_markets_that_saved": int((s > 0).sum()), "test_worst_market": s.min(),
                "test_menu_set_a_month_early": gain("last_month", k, split, len(years)).mean(),
                "test_last_year_plan": gain("last_year", k, split, len(years)).mean(),
                "months": [f"{m:%Y-%m}" for m in markets[0][1].index[split:]],
                "even_index": even.mean(axis=0).tolist(), "swap_index": ours.mean(axis=0).tolist()}
        by_year = years[split:]
        out["test_by_year"] = {int(y): float(1 - ours[:, by_year == y].sum() / even[:, by_year == y].sum()) for y in np.unique(by_year)}
    return out


def main(test=False):
    db = panel()
    result = {"stock_up": stock_up(db, test), "vegetables": swap(db, VEGETABLES, test),
              "protein": swap(db, PROTEIN, test)}
    text = json.dumps(result, indent=1, default=float)
    if test:
        (HERE / "results.json").write_text(text)
    print(text)
    return result


if __name__ == "__main__":
    main("--test" in sys.argv)
