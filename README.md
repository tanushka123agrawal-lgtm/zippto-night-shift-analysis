# Zippto | The 4 AM Ledger

[**Open live dashboard ↗**](https://zippto-night-shift-analysis-ondjbaqebwxjah899f92yl.streamlit.app/) · [**Read the CFO memo**](NightShift.pdf)

The waiver generated 97 extra night orders per 1,000 assigned users over eight weeks. By week eight the weekly gap was effectively zero. The most useful question for operations is which stores can support paid delivery.

[12 answers and SQL](answers.csv) · [City scenario](paid.csv)

## Explore the dashboard

Start with Night selected. Compare weekly demand with contribution per order, then choose a city and break it down by store. The hourly view shows when losses concentrate. Open Fee experiment for the full randomized comparison.

## Reproduce

Use Python 3.12 from the repository root.

```bash
python -m pip install -r requirements.txt
python analyze.py
python verify.py
python smoke.py
python -m streamlit run app.py
```

The analysis downloads [Night Owl v1.1](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip) when raw/orders.csv is absent. Alternatively extract the supplied archive into raw/. The dashboard runs directly from the included snapshot without a download. For Streamlit Community Cloud choose app.py on the main branch. No credentials or API keys are needed by the app.

## Reading the project

- model.sql builds DuckDB tables. clean has one row per delivery, post adds costs and assignment, shifts includes every enabled store-date. The idle pool assumes some deliveries in every city-week, true here. A completely empty city-week would require carrying unallocated expense separately. The cost assertion guards against dropping it.
- answers.sql follows the brief in order. analyze.py runs these queries and writes answers.csv. economics.csv has the cost bridge and refund sensitivity. hourly.csv covers the 24 local hours by city.
- tests.csv gives user-level estimates and 95% limits. W1 starts 28 September. Late less early compares weeks 5–8 with 1–4. paid.csv holds a fixed-footprint scenario and forecast.csv assumes unchanged fees. These address different decisions.
- metrics.parquet contains selected order measures with remapped buyer keys for repeat calculations. It excludes original customer and order IDs. The dashboard uses the share of buyers with at least two orders inside the current selection. Clear Night to show all hours. The question box supports a single KPI and dimension, with filters set in the sidebar.
- smoke.py checks the dashboard on all night orders, one city, both bands and a store lookup. The report is a fixed write-up for v1.1. AI assistance and the duplicate correction are described on page 5.

## Round 2 submission checklist

| Requirement | Where to review |
| --- | --- |
| M1 Data quality | Report p.5, Report & SQL tab, `model.sql`, `verify.py`; raw defect counts overlap |
| M2 Unit economics | Report p.2, hourly and city cost bridge in `economics.csv` and `hourly.csv`; store × week drill-down |
| M3 All 12 answers and queries | [Answer table](answers.csv), `answers.sql`, report pp.6–7 |
| M4 Experiment | Fee experiment tab, report pp.3–4, `tests.csv`, user-level estimates in `analyze.py` |
| M5 Interactive dashboard | [Public Streamlit dashboard](https://zippto-night-shift-analysis-ondjbaqebwxjah899f92yl.streamlit.app/); city, band, week, assignment and store filters |
| M6 One-page decision memo | [Report page 1](NightShift.pdf#page=1) |
| M7 AI judgment | Report p.5 and Report & SQL tab; duplicate mistake and independent checks |
| Bonus | Daytime activity, four-week forecast, and rule-based Ask the selection |

**Validation:** `verify.py` uses Pandas (rather than the DuckDB transformation) to reproduce all 12 answers from the official v1.1 files, reconcile published dashboard aggregates by city, band, hour and assignment, and independently confirm ITT frequency/conversion confidence intervals. `smoke.py` checks dashboard filter combinations, empty selections and both chat question types.

Read [WALKTHROUGH.md](WALKTHROUGH.md) before the 20-minute discussion. The analysis is a case study, not a claim of real-world implementation. The official evaluator's answer key is not available, so reproducibility is not a guarantee of a particular score.
