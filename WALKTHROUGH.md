# Zippto Night Owl — walkthrough notes

Use these notes to understand the work, not to memorize a script. Re-run the project and explain the decisions in your own words.

## 1. Opening the project (1 minute)

Open the public dashboard at the Order ledger and show Night selected. Point out 29,343 post-launch night deliveries at ₹−21.52 contribution per delivery. Explain the CFO decision: remove the blanket waiver, maintain paid Bengaluru service, monitor Mumbai, test a smaller footprint in the two other cities.

## 2. Data cleaning (4 minutes)

- Read `raw/README.md` and the supplied cost sheet; the launch is September 28 midnight IST.
- `model.sql` builds raw → events → clean → shifts/pool → post. Raw count is 340,249. The same event may appear with different city spelling or a UTC rendering, so exact-row DISTINCT leaves 339,116 instead of 336,547 event IDs.
- For example, 01:39:24 UTC and 07:09:24 IST describe one timestamp. Turn suffix Z into +05:30 **before** date/hour classification. Night is [00:00, 04:00), so 04:00 is day.
- The store dimension gives four canonical cities. There are 102,359 raw city differences, 102,224 UTC rows, and 3,702 duplicate rows. These categories overlap; do not add them. 900 deduplicated test events (917 raw) and 8,661 non-test cancellations are excluded. The 10,005 negative refund events attach to their original sale and do not incur another delivery cost. Delivered total is 316,981; since launch it is 173,726.
- `verify.py` independently normalizes transactions and checks that no non-test dimension keys or refund links are lost, then recomputes the answer table.

**Likely question:** why deduplicate before excluding test rows? The asked duplicate measure is raw rows removed; excluding test rows first would undercount the overlapping duplicates.

## 3. Unit economics (4 minutes)

Go to Report & SQL and show the city cost bridge. The cost sheet defines net revenue as 0.22 × (GMV − discount) + delivery fee. Then deduct rider (local hour), ₹7 packaging, and the night-store cost. Refunds reduce net GMV; the cost sheet does not explicitly deduct them from this base revenue formula. Sensitivity deducts 22% of refunds and still finds nights loss-making.

Night per order: ₹113.71 revenue − ₹58 rider − ₹7 pack − ₹70.23 allocated store = −₹21.52. Day is +₹97.17. Before store cost, nights contribute ₹48.71/order; only one of 16 stores covers fixed costs. All 16 enabled stores across 56 dates cost ₹20,60,800, including any empty date. There happen to be zero empty shifts. The calendar prevents silently dropping one; idle expense is pooled by city-week in the SQL model.

Hyderabad is worst at −₹52.14/order. In the observed fee mix Bengaluru is −₹1.77/order; extrapolating paying control customers to the city population suggests an eight-week surplus, but that is a scenario, not a guaranteed forecast.

**Likely question:** why not just close nights nationally? This experiment randomized a fee, not night availability. Cost avoidability, displaced day orders, delivery coverage and demand/capacity changes need a separate experiment.

## 4. Experiment (5 minutes)

Open Fee experiment. The unit of assignment is the customer, not the order. Use all 42,000 assigned users, including zero-order users: 20,902 control and 21,098 treatment. The 50/50 split test p=.339, city mix p=.492, and baseline order frequency p=.826 suggest no obvious imbalance, not proof of perfect randomization.

Control 0.650129 vs free 0.746706 night orders per user, a relative lift of 14.85%. Absolute difference 0.09658 (95% CI 0.06696–0.12619; p<.001). Conversion +0.353 percentage points (CI −0.431 to +1.137, p=.377) and AOV +₹0.99 (CI −₹4.21 to ₹6.19) are inconclusive. Frequency per buyer rose but buyers are a selected group. Variable night contribution per assigned user fell by ₹12.48 (95% CI −₹14.16 to −₹10.80).

Explain significance: a two-sided test and 95% interval estimate sampling uncertainty; neither is a probability that the null is true. User-level means/SE retain within-customer dependence. For AOV and CM per order the delta method uses user numerator/denominator residuals.

Weekly order lift fell from +29.03 to −0.02 per 1,000 users by week 8. Early vs late change −11.92 per 1,000/week (95% CI −15.93 to −7.92). Evidence of fading novelty, not evidence of habit after removing the waiver. Spillovers through shared riders and capacity are limitations; no untreated night-access group, and secondary tests are exploratory.

## 5. Dashboard and bonus (4 minutes)

Select Hyderabad, verify 5,061 night deliveries, change week/assignment and drill down by store or local hour. Clear Night to compare both bands. A store-week heatmap uses both assignment groups by design; report and experimental results are full-study views, not re-estimated causal effects when filtered. Repeat is customers with at least two deliveries inside the selected slice divided by customers with a delivery. It is not a sum or average of different city repeat rates.

Ask the selection: try “What is AOV?” then “Which store has the lowest margin?” This is a transparent rule-based query assistant, not a generative model. It uses the selected data. An incompatible city/store selection shows a no-orders message.

Bonus day orders: night buyers average 3.439 vs other users 3.437; this is descriptive, not causal. Randomized day-order difference +0.033 per user, interval includes zero. Four-week forecast estimates 3,538 orders/week under unchanged fees (last-week naive model chosen from four rolling one-step holdouts, MAE 55 vs 89 for trailing-four mean); do not claim accuracy after policy change.

## 6. AI judgment (2 minutes)

Describe the specific AI-assisted duplicate error already disclosed in the report: SELECT DISTINCT across all columns left redundant mixed-source copies. The transaction-key check, SQL assertions and independent Pandas reproduction address this. In the later dashboard review, the scalar chat path also referenced an undefined name; regression tests exercise the corrected scalar and grouped paths and empty-filter scope. If asked what you personally did, distinguish your own decisions and validation from AI-generated implementation. Be ready to explain every line you ship.

## Commands

```bash
python -m pip install -r requirements.txt
python analyze.py
python verify.py
python smoke.py
python -m streamlit run app.py
```

The raw archive comes from the supplied challenge dataset URL. It is not committed to this public repository; the dashboard snapshot contains remapped buyer keys rather than original buyer/order IDs.
