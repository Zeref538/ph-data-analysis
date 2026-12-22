"""Write docs/data.js for the dashboard: the frozen scores, and the newest prices against usual.

    python export.py             scores from results.json, newest list from the scored price file
    python export.py --refresh   download today's price file and update the newest list only
"""
import json
import pathlib
import sys
import tempfile
import urllib.request

import analyze as A

PAGE = A.HERE / "docs" / "data.js"
URL = ("https://data.humdata.org/dataset/ea251823-8694-47b4-82d0-7d27f00e8aba/resource/"
       "9a842d72-0d7d-4922-ad0e-eb8106c1ab0e/download/wfp_food_prices_phl.csv")
LABEL = {"Choko": "Chayote (sayote)", "Beans (string)": "String beans (sitaw)", "Eggplants": "Eggplant (talong)",
         "Bitter melon": "Bitter melon (ampalaya)", "Squashes": "Squash (kalabasa)", "Bottle gourd": "Bottle gourd (upo)",
         "Carrots": "Carrots", "Cabbage": "Cabbage (repolyo)", "Fish (milkfish)": "Milkfish (bangus)",
         "Fish (roundscad)": "Roundscad (galunggong)", "Fish (tilapia)": "Tilapia", "Meat (chicken, whole)": "Chicken, whole",
         "Meat (pork)": "Pork"}


def this_month(db, items):
    """{market: [rows, dearest against its usual first]} for the markets the rule was scored on."""
    d = db.execute((A.HERE / "sql" / "this_month.sql").read_text(), [items]).df()
    return {market: [{"item": LABEL[r["item"]], "price": round(r["price"], 2), "usual": round(r["usual_price"], 2),
                      "above": round(r["above_usual"], 3), "old_price": bool(r["filled"])} for r in g.to_dict("records")]
            for market, g in d.groupby("market") if len(g) >= len(items) - 1}


def newest(db):
    return str(db.execute("select max(month) from panel").fetchone()[0])


def read():
    return json.loads(PAGE.read_text(encoding="utf-8").removeprefix("const D = ").rstrip(";\n"))


def write(data):
    PAGE.write_text("const D = " + json.dumps(data, default=float) + ";\n", encoding="utf-8", newline="\n")


def refreshed(page, db):
    """The page data with a newer list, or None when there is no newer month. Scores are never touched."""
    if newest(db) <= page["newest_month"]:
        return None
    new = {**page, "newest_month": newest(db)}
    for kind, items in (("vegetables", A.VEGETABLES), ("protein", A.PROTEIN)):
        # a province that was not scored stays out, even if it reports enough prices now
        now = {m: r for m, r in this_month(db, items).items() if m in page[kind]["now"]}
        if len(now) < 0.9 * len(page[kind]["now"]):
            raise SystemExit(f"{kind}: only {len(now)} of {len(page[kind]['now'])} provinces left, not updating the page")
        old = [r["old_price"] for rows in now.values() for r in rows]
        if sum(old) > 0.1 * len(old):
            raise SystemExit(f"{kind}: {sum(old)} of {len(old)} prices are older than {newest(db)}, not updating the page")
        new[kind] = {**page[kind], "now": now}
    return new


def refresh():
    with tempfile.TemporaryDirectory() as tmp:
        file = pathlib.Path(tmp) / "prices.csv"
        with urllib.request.urlopen(URL, timeout=120) as r:
            file.write_bytes(r.read())
        new = refreshed(read(), A.panel(file))
    if new:
        write(new)
    print("newest month is now", new["newest_month"] if new else f"still {read()['newest_month']}, nothing to do")


def rebuild():
    db = A.panel()
    data = json.loads((A.HERE / "results.json").read_text())
    for kind, items in (("vegetables", A.VEGETABLES), ("protein", A.PROTEIN)):
        data[kind]["now"] = this_month(db, items)
    data["newest_month"] = newest(db)
    data["prices_used"] = db.execute("select count(*) from panel where not filled and list_contains(?, item)",
                                     [[*A.STORABLE, *A.VEGETABLES, *A.PROTEIN]]).fetchone()[0]
    write(data)
    print("docs/data.js written,", len(data["vegetables"]["now"]), "and", len(data["protein"]["now"]), "provinces")


if __name__ == "__main__":
    refresh() if "--refresh" in sys.argv else rebuild()
