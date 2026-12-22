"""Write docs/data.js for the dashboard from results.json and the newest month of prices."""
import json

import analyze as A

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


if __name__ == "__main__":
    db = A.panel()
    data = json.loads((A.HERE / "results.json").read_text())
    for kind, items in (("vegetables", A.VEGETABLES), ("protein", A.PROTEIN)):
        data[kind]["now"] = this_month(db, items)
    data["newest_month"] = str(db.execute("select max(month) from panel").fetchone()[0])
    data["prices_used"] = db.execute("select count(*) from panel where not filled and list_contains(?, item)",
                                     [[*A.STORABLE, *A.VEGETABLES, *A.PROTEIN]]).fetchone()[0]
    (A.HERE / "docs" / "data.js").write_text("const D = " + json.dumps(data, default=float) + ";\n", encoding="utf-8", newline="\n")
    print("docs/data.js written,", len(data["vegetables"]["now"]), "and", len(data["protein"]["now"]), "provinces")
