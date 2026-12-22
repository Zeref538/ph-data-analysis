import json

import numpy as np
import pytest

import analyze as A
import export

RISING = np.array([10.0, 10, 20, 20, 20, 20])


def test_cost_by_hand():
    never, always = np.zeros(6, bool), np.ones(6, bool)
    assert A.cost(RISING, 0, never, 0, 0) == 100
    # buy 2 kg at 10, skip, 2 kg at 20, skip, 2 kg at 20, skip
    assert A.cost(RISING, 0, always, 1, 0) == 100
    # buying 3 at a time catches one more cheap month: 3 x 10 + 3 x 20
    assert A.cost(RISING, 0, always, 2, 0) == 90
    # losing half of what waits means paying double for it
    assert A.cost(np.array([10.0, 10]), 0, always, 1, 0.5) == 10 + 20


def test_never_buys_past_the_last_month():
    assert A.cost(np.array([10.0]), 0, np.ones(1, bool), 3, 0) == 10


def test_dip_rule_looks_only_backwards():
    p = np.array([10.0] * 12 + [5.0, 10.0])
    months = np.arange(14) % 12 + 1
    s = A.signals(p, months)[("dip", 30)]
    assert s.tolist() == [False] * 12 + [True, False]
    changed = p.copy()
    changed[13] = 99
    assert A.signals(changed, months)[("dip", 30)][:13].tolist() == s[:13].tolist()


def test_blank_history_is_skipped_or_unknown():
    assert A.usual(np.array([np.nan, 10, 30])) == 20
    assert np.isnan(A.usual(np.array([np.nan, np.nan])))


@pytest.fixture(scope="module")
def db():
    return A.panel()


def one(db, q):
    return db.execute(q).fetchone()[0]


def test_panel_has_no_holes_and_no_doubles(db):
    assert one(db, "select count(*) from panel where price is null and month >= '2021-01-01'") == 0
    assert one(db, "select count(*) - count(distinct (item, market, month)) from panel") == 0
    assert one(db, "select count(distinct n) from (select count(*) n from panel group by item, market)") == 1


def test_few_prices_are_filled_in(db):
    assert one(db, "select avg(filled::int) from panel") < 0.10


def test_raw_file_is_the_one_scored(db):
    assert one(db, "select count(*) from raw") == 250081


def test_scores_come_from_the_code(db):
    """Score again and compare with results.json. When two items look equally dear the sort picks one,
    and that order can differ by machine, so savings get a small allowance. Counts and rules must match."""
    saved = json.loads((A.HERE / "results.json").read_text())
    now = {"stock_up": A.stock_up(db, True), "vegetables": A.swap(db, A.VEGETABLES, True),
           "protein": A.swap(db, A.PROTEIN, True)}

    def same(a, b, allow):
        if isinstance(a, dict):
            assert a.keys() == b.keys()
            for key in a:
                same(a[key], b[key], 0.005 if key.endswith("_index") else allow)
        elif isinstance(a, list):
            assert len(a) == len(b)
            for x, y in zip(a, b):
                same(x, y, allow)
        elif isinstance(a, float):
            assert a == pytest.approx(b, abs=allow)
        else:
            assert a == b

    same(json.loads(json.dumps(now, default=float)), saved, 2e-4)


def test_picks_cannot_see_the_test_years(db):
    """Triple every price from 2024 on. If any pick moves, the test years leaked in."""
    before = A.stock_up(db, False), A.swap(db, A.VEGETABLES, False)["picked_on"]
    db.execute(f"create table keep as select * from panel; update panel set price = price * 3 where year(month) >= {A.SPLIT}")
    after = A.stock_up(db, False), A.swap(db, A.VEGETABLES, False)["picked_on"]
    db.execute("create or replace table panel as select * from keep")
    assert before == after


@pytest.mark.parametrize("items", [A.VEGETABLES, A.PROTEIN])
def test_dashboard_sql_agrees_with_the_scored_rule(db, items):
    """this_month.sql must name the same items to drop as the Python rule that was scored."""
    k = A.DROP[len(items)]
    now = export.this_month(db, items)
    assert len(now) == A.swap(db, items, False)["markets"]
    for market, rows in now.items():
        d = db.execute("select item, month, price from panel where market = ? and list_contains(?, item)", [market, items]).df()
        p = d.pivot(index="month", columns="item", values="price")
        heat = p.iloc[-1] / A.usual(p.iloc[-13:-1].to_numpy())
        assert [r["above"] for r in rows[:k]] == pytest.approx(sorted(heat - 1, reverse=True)[:k], abs=1e-3)
        for r in rows:  # the two peso columns the reader sees
            item = next(i for i in items if export.LABEL[i] == r["item"])
            assert r["price"] == pytest.approx(p[item].iloc[-1], abs=0.006)
            assert r["usual"] == pytest.approx(p[item].iloc[-13:-1].median(), abs=0.006)


def test_page_data_is_current(tmp_path, monkeypatch):
    """docs/data.js is what export.py writes today. After a monthly refresh only the newest list may differ."""
    page = export.read()
    monkeypatch.setattr(export, "PAGE", tmp_path / "data.js")
    export.rebuild()
    fresh = export.read()
    if page["newest_month"] != fresh["newest_month"]:
        for d in (page, fresh):
            del d["newest_month"], d["vegetables"]["now"], d["protein"]["now"]
    assert fresh == page


def next_month(db, folder, keep="true"):
    """The price file as it would look a month later: November again, dated December, eggplant at triple."""
    file = folder / "later.csv"
    db.execute(f"""copy (select * from raw union all
        select * replace (date '2026-12-15' as date, case when commodity = 'Eggplants' then price * 3 else price end as price)
        from raw where date >= '2026-11-01' and {keep}) to '{file.as_posix()}' (header)""")
    return A.panel(file)


def test_refresh_moves_the_list_and_never_the_scores(db, tmp_path):
    page = json.loads((A.HERE / "results.json").read_text()) | {"newest_month": "2026-11-01"}
    for kind, items in (("vegetables", A.VEGETABLES), ("protein", A.PROTEIN)):
        page[kind]["now"] = export.this_month(db, items)
    assert export.refreshed(page, db) is None  # same month, so nothing to do
    gone = next(iter(page["protein"]["now"]))
    del page["protein"]["now"][gone]  # pretend it was never scored
    new = export.refreshed(page, next_month(db, tmp_path))
    assert new["newest_month"] == "2026-12-01"
    assert gone not in new["protein"]["now"]
    tops = [rows[0]["item"] for rows in new["vegetables"]["now"].values()]
    assert tops.count("Eggplant (talong)") >= len(tops) - 1
    for d in (page, new):
        d["newest_month"] = None
        for kind in ("vegetables", "protein"):
            d[kind] = {k: v for k, v in d[kind].items() if k != "now"}
    assert new == page


def test_refresh_refuses_a_half_filled_month(db, tmp_path):
    page = {"newest_month": "2026-11-01", "vegetables": {"now": export.this_month(db, A.VEGETABLES)}}
    with pytest.raises(SystemExit, match="older than"):
        export.refreshed(page, next_month(db, tmp_path, "commodity <> 'Carrots' and commodity <> 'Cabbage'"))


def test_refresh_refuses_when_provinces_vanish(db, tmp_path):
    page = {"newest_month": "2026-11-01"}
    for kind, items in (("vegetables", A.VEGETABLES), ("protein", A.PROTEIN)):
        page[kind] = {"now": export.this_month(db, items)}
    later = next_month(db, tmp_path)
    later.execute("delete from panel where market >= 'M'")  # as if the download was cut off
    with pytest.raises(SystemExit, match="provinces left"):
        export.refreshed(page, later)
