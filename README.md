# Zippto Night Owl

**Live dashboard:** [zippto-night-owl-vinay.streamlit.app](https://zippto-night-owl-vinay.streamlit.app/)

What a 00:00 to 04:00 delivery operation actually earns. 340,249 raw Zippto orders over 16 weeks, cleaned, costed and answered against the twelve India AI Open Round 2 questions, with a dashboard on top.

## Headline findings

- **Night is 16.9% of delivered orders since launch and it loses money.** 29,343 of 173,726 orders, at **-₹21.52 contribution per order**. Day orders earn **+₹97.17**.
- **The loss is the store bill, not the order.** A night order earns **+₹48.71** before the night store cost and **-₹21.52** after it. The bill is ₹2,060,800: 16 night-enabled stores x 56 nights x ₹2,300, charged whether the store took orders or not.
- **Two cities carry it.** Hyderabad **-₹52.14** and Gurugram **-₹50.65** per night order, against Mumbai **-₹9.41** and Bengaluru **-₹1.77**. Every city pays for four night stores, so the gap is demand density: Bengaluru needs 1.04x its current night volume to cover its own night bill, Hyderabad needs 2.05x.
- **The night cohort is loyal, not thin.** 85.7% of the 8,968 customers who placed a night order since launch placed two or more. Retention is not the problem; density is.
- **Free delivery buys orders and loses money doing it.** Night orders per assigned user rise 14.85% (0.7467 against 0.6501, 95% CI 10.30% to 19.41%, p = 1.6e-10), and contribution per user falls ₹12.48 (-31%). The waiver would need a 66.4% lift to pay for itself. Its lift also decays from 36.6% in launch week to nothing by week 16.

## The twelve answers

| # | Answer |
|---|---|
| 1 | 316,981 delivered orders after cleaning |
| 2 | Net GMV since launch: Bengaluru ₹32,123,771.74 > Mumbai ₹29,164,027.49 > Gurugram ₹17,017,372.66 > Hyderabad ₹16,815,852.52 |
| 3 | 16.89% of orders since launch are night orders (29,343 of 173,726) |
| 4 | AOV: night ₹475.08, day ₹575.30 |
| 5 | On-time: night 80.31%, day 66.58% |
| 6 | Contribution per order: night -₹21.52, day +₹97.17 |
| 7 | Hyderabad, -₹52.14 per night order |
| 8 | Night repeat rate 85.72% (7,687 of 8,968 night customers ordered twice or more) |
| 9 | Refund rate: night 2.72%, day 1.81% |
| 10 | 3,702 duplicate order rows removed |
| 11 | 102,224 raw rows stamped in UTC |
| 12 | Free delivery 0.7467 against control 0.6501 night orders per assigned user, +14.85% |

Every answer, with the query that produced it and the interpretation used where a question was ambiguous, is in **[ANSWERS.md](ANSWERS.md)**.

## What is in the repository

| Path | What it holds |
|---|---|
| `ANSWERS.md` | The twelve answers, the query behind each one, and the ambiguity notes |
| `DATA_QUALITY.md` | Every data issue, how it was detected, counts before and after, the fix and why it matters |
| `UNIT_ECONOMICS.md` | The margin ladder per order by segment, hour band and city, and the volume each city needs to break even |
| `EXPERIMENT.md` | Free delivery against control: randomisation checks, effects with confidence intervals, novelty test |
| `ANALYSIS.md` | What the numbers mean for the business |
| `MEMO.md` | One-page CFO memo: the decision, three pieces of evidence, the risks |
| `AI_JUDGEMENT.md` | Where AI helped on this build, how it was checked, and where it was wrong |
| `NIGHT_FORECAST.md` | Four-week night demand forecast |
| `app.py` | Streamlit dashboard: five analysis tabs plus the ask-the-data tab, filtered by city, hour band, week and experiment group, with drill-down |
| `src/zippto/ask.py` | The ask-the-data layer: a guarded router from a plain-English question to one vetted query over the cleaned table, and the tab that renders it |
| `src/zippto/` | The pipeline: download, cleaning, data-quality log, twelve answers, unit economics, experiment, forecast |
| `data/sample/` | A 12,689-row committed sample so tests and CI run without the 37 MB download |
| `tests/` | 44 tests: cleaning rules, metric identities, an end-to-end run on the sample, and the ask-the-data answers pinned to the published figures |

## Ask the data

The sixth tab answers a plain-English question about the cleaned data and shows the answer, the number and the code that produced it together.

It is a **guarded** layer, not an open-ended agent. Each question is matched to one of the vetted queries in `src/zippto/ask.py`, which runs in pandas over the same cleaned table the other five tabs read. Nothing typed into the box is executed: no generated SQL, no `eval`, no language-model call at request time, so the tab cannot invent a number, reach a column that is not in the data, or write anything.

**What it answers:** delivered order counts, net GMV in total and by city, AOV, contribution margin per order before and after the night store bill, night share, night against day side by side, night contribution per order by city, repeat rate, on-time percentage, refund rate, the night store bill and its break-even lift, and the free-delivery experiment readout. Naming a city narrows an answer to that city; asking for "all 16 weeks" moves the scope off the since-launch default.

**What it refuses, on purpose:** forecasts and projections, individual customers or orders, free-form SQL, and any question that needs a column the dataset does not have (acquisition cost, marketing spend, rider wages, competitors, weather). It also declines to rebuild the two cleaning counts that exist only in the raw file, and points at DATA_QUALITY.md instead.

Every reply prints the code that ran, so a reader can reproduce the number, and `tests/test_ask.py` pins twelve of its answers to the published figures in ANSWERS.md.

## Reproduce the whole run

```bash
pip install -r requirements.txt

# raw download -> clean -> data-quality log -> answers -> unit economics
# -> experiment -> dashboard data -> every markdown document
python -m zippto.pipeline --download

# dashboard
PYTHONPATH=src streamlit run app.py

# tests (use the committed sample, no download needed)
python -m pytest tests -q
```

`make pipeline`, `make test`, `make app` and `make docker` do the same things. The Docker image ships the sample, so `docker run --rm -p 8501:8501 zippto-night-owl` serves the dashboard without the full dataset.

## The data

Zippto Night Owl v1.1, supplied for India AI Open Round 2: `orders.csv` (340,249 raw rows), `customers.csv`, `stores.csv`, `riders.csv`, `experiment_assignment.csv`, `cost_sheet.json`, `cost_rider_by_hour.csv`, `questions.md`. The download URL is in `src/zippto/config.py` and `python -m zippto.pipeline --download` fetches it.

The full 37 MB orders file is **not** committed. `data/sample/` holds a deterministic 2% slice plus every edge case the cleaning stage has to handle (duplicates, UTC stamps, refunds, test orders, all 13 city spellings), which is what the tests and CI run on. The numbers in the documents are computed from the full file.

## Two definitions, applied everywhere

- **Night** = placed 00:00 to 04:00 IST. Everything else is day.
- **Since launch** = placed on or after 28 September 2026, 00:00 IST.

## Known limitations

- Eight weeks of post-launch data. No seasonality, no festival weeks, no year-on-year comparison.
- Contribution margin, not profit: no customer acquisition cost, no rider utilisation or idle time, no app or support cost.
- The night store cost is taken from the supplied cost sheet as a per-store-per-night charge. If part of that bill is sunk (a lease), the saving from stopping a night shift is smaller than modelled here.
- The experiment is measured on orders, not on lifetime value. A customer acquired at night may be worth more or less later, and this data cannot say.
- The ask tab answers a closed set of questions. Phrasing outside that set gets a refusal rather than a guess, so the failure mode is a question it could have answered but did not recognise, never a number it made up.
