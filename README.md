# ph-data-analysis

Can a small eatery (carinderia) cut its ingredient bill by stocking up when food is cheap, or by swapping what it cooks? I tested both on Philippine market prices from 2020 to 2026.

**[Dashboard](https://zeref538.github.io/ph-data-analysis/)** · **[Recommendation memo](MEMO.md)**

![Picking a province shows which vegetables to skip this month](docs/demo.gif)

## Result

Swap vegetables. Don't stock up. Every rule was chosen on 2021 to 2023 and scored once on January 2024 to November 2026.

| Plan | Saved | Provinces or cities ahead |
|---|---|---|
| Skip the 2 of 8 vegetables furthest above usual | **6.3%** | 29 of 29 (worst: 2.8%) |
| Baseline: same swap, planned from last year's prices | 2.0% | |
| Skip 1 of 5 meats and fish the same way | 1.7% | 62 of 62 (worst: 0.7%) |
| Stock up on regular rice / well-milled rice | -0.8% / -0.7% | 4 of 81 / 1 of 78 |
| Stock up on red onions | -1.0% | 2 of 60 |
| Stock up on garlic | 0.0% | 1 of 35 |
| Stock up on mung beans | 0.2% | 21 of 52 |

**Stocking up is a negative result.** Red onions looked good on the older years (2.6% saved) and lost 1.0% on the new ones.

## Run it

```
pip install -r requirements.txt
python analyze.py --test
python -m pytest
```

`python export.py` rebuilds the dashboard data, and `python export.py --refresh` updates the newest list from today's price file. To see the page, run `python -m http.server -d docs`.

## Architecture

```mermaid
flowchart LR
  W[WFP price file] --> P[sql/panel.sql<br>clean, fill gaps]
  P --> A[analyze.py<br>pick on 2021-2023<br>score on 2024-2026]
  A --> R[results.json]
  P --> M[sql/this_month.sql<br>newest prices vs usual]
  R --> E[export.py]
  M --> E
  N[monthly GitHub Action<br>today's price file] --> M
  E --> D[docs/ dashboard]
  R --> O[MEMO.md]
```

- **Cleaning** (DuckDB SQL): retail prices per kilo only. A market counts for an item only if it reported in at least 85% of months, so a "price change" is never just different markets answering. 1.0% of the prices used (875 of 87,126) are gaps filled with the last known price.
- **Usual price:** the middle price of the past 12 months, never the future.
- **Monthly refresh:** a GitHub Action downloads the new price file on the 16th and updates only the "skip this month" list. The scores and the file they came from stay frozen.
- **When it refuses:** if over 10% of the newest prices are old ones carried forward, or over 10% of provinces vanish, the page stays as it is and the run fails, which emails me.

## Evaluation

- **Split by time.** 2020 is only history for the rules. The picks were committed before 2024 to 2026 was scored. A test triples every price from 2024 on and checks that no pick moves.
- **Swap baseline:** buy the same amount of all eight vegetables. The simple rival, copying last year's cheap items, saved a third as much.
- **Stock-up baseline:** buy each month as you go. For each item I tried 18 rules (12 fixed months, 6 price-dip sizes) at each allowed storage length and kept the best one.
- **Why 2 of 8 and 1 of 5:** a limit I set so the menu stays mostly the same. Dropping 3 vegetables did better on the older years (8.1% against 5.8%), but it changes over a third of the dish list.
- **Is the spoilage guess to blame?** No. I checked after seeing the scores: with zero spoilage, rice still loses 0.2% and red onions 0.4%.
- **A test caught a bug.** Some markets had no price history yet in 2020, and the swap rule was dropping those items by accident. I fixed it before opening the test years.

15 tests cover the cost sums by hand, the look-back rule, the cleaned table, the split, that the code still gives the scores in `results.json`, that the dashboard's SQL names the same items as the scored rule, and that a refresh never changes a score.

## Limitations

- These are average retail prices, one per item, market and month. A haggled or wholesale price will differ.
- Provinces share weather and supply, so 29 of 29 is not 29 separate proofs.
- When two vegetables look equally dear, the sort picks one. Another tie order moves the swap savings by about 0.01 points, which changes no number here.
- It assumes customers accept the swap. Prices can't show that.
- Loss while stored is my assumption: 1% a month for rice and mung beans, 8% for onions and garlic. Storage limits (3 months and 1 month) are kept well under published ones: [white rice and dried beans](https://hgic.clemson.edu/factsheet/food-storage-pantry), [garlic](https://www.fao.org/3/ae075e/ae075e18.htm).
- The monthly refresh was tested on a made-up December. The source has not published a newer month yet, so its first real update is still to come.
- No bulk discounts are in the data, so buying by the sack is untested.

## What I would do next

- Run it for a month with one real eatery and count plates sold as well as pesos.
- Score the swap rule on the months that arrive after November 2026, which no choice here has seen.

## Card summary

Small eateries guess when food is cheap, so I tested two saving plans on seven years of Philippine prices: swapping 2 of 8 vegetables saved 6.3% in all 29 provinces, stocking up on rice lost money.
It ends in a one-page recommendation, with the rules fixed before the test years were scored.

## Data and license

Prices: [World Food Programme Price Database, via HDX](https://data.humdata.org/dataset/wfp-food-prices-for-philippines), [CC BY 3.0 IGO](https://creativecommons.org/licenses/by/3.0/igo/), cleaned and reshaped here. Code: MIT.
