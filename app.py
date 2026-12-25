import pandas as pd
import streamlit as st
import re

st.set_page_config(page_title="Zippto | The 4 AM ledger", layout="wide")


@st.cache_data
def load():
    data = pd.read_parquet("metrics.parquet")
    data["Week"] = pd.to_datetime(data.wk_start).dt.strftime("%m-%d")
    return data


all_orders = load()
d = all_orders.copy()
st.sidebar.header("Order filters")
for col, label in [
    ("city", "City"),
    ("band", "Hour band"),
    ("Week", "Week starting (MM-DD)"),
    ("experiment_group", "Assignment"),
    ("store_id", "Store"),
]:
    choices = st.sidebar.multiselect(
        label, sorted(all_orders[col].unique()), default=["Night"] if col == "band" else [], key=f"filter_{col}"
    )
    if choices:
        d = d[d[col].isin(choices)]
selected_stores = choices
selected_cities = st.session_state.filter_city
selected_weeks = st.session_state.filter_Week
st.sidebar.caption(
    "Clear a filter to include all. Night runs from midnight until 04:00 IST, exclusive."
)


def summarize(x):
    return {
        "Orders": len(x),
        "GMV ₹": x.gmv.sum(),
        "AOV ₹": x.gmv.mean(),
        "CM/order ₹": x.cm.mean(),
        "Repeat %": 100 * x.buyer.value_counts().ge(2).mean(),
        "On time %": 100 * x.punctual.mean(),
        "Total CM ₹": x.cm.sum(),
    }


def grouped(field):
    if d.empty:
        return pd.DataFrame(columns=list(summarize(d))).rename_axis(field)
    return pd.DataFrame({k: summarize(x) for k, x in d.groupby(field)}).T.round(2)


import altair as alt

st.html("""<style>
[data-testid="stMainBlockContainer"]{padding-top:4rem;max-width:1460px}
[data-testid="stMetric"]{border-top:1px solid #394453;padding:8px 0}
[data-testid="stMetricValue"]{font: 500 clamp(21px,2.1vw,33px) Georgia,serif;letter-spacing:-.03em}
.ledger{border-top:4px solid #4095FF;padding:12px 0 4px}
.ledger b,.receipt b,.stamp{font:600 11px monospace;letter-spacing:.11em;text-transform:uppercase}
.ledger strong{display:block;font:normal clamp(38px,5vw,70px)/1.17 Georgia,serif;letter-spacing:-.055em}
.ledger em{color:#F4B74A}
.receipt{background:#222A35;color:#F2F6FC;padding:23px 26px;display:flex;gap:22px;flex-wrap:wrap;align-items:center;border-bottom:4px solid #428BFF}
.receipt section{flex:1;min-width:190px}
.receipt b{color:#80B8FF}
.receipt strong{display:block;font:normal 34px Georgia;margin:6px 0}
.receipt small{color:#C4D1E2}
.slip{flex:1;min-width:195px;font:14px monospace}
.slip div{display:flex;justify-content:space-between;padding:6px 0;gap:10px}
.slip div:last-child{border-top:1px dashed #56657B;color:#FFD17B}
.track{height:10px;background:#3A4556;position:relative;margin:9px 0}
.track:after{content:"";position:absolute;height:18px;top:-4px;width:2px;background:#F5F7FF;left:var(--target)}
.track span{display:block;height:100%;background:#EBAA40}
.track .met{background:#4A9BFF}
.branch{padding:12px 0;border-top:1px solid #394453;display:grid;grid-template-columns:minmax(92px,1fr) 3fr minmax(85px,1fr);gap:16px;align-items:center;font-size:14px}
.branch small{display:block;font-size:12px;color:#B7C6D8}
@media(max-width:550px){.branch{gap:6px;font-size:12px}.receipt{padding:15px}.branch small{font-size:11px}}
</style><div class="ledger"><b>Zippto　 /　 Operations review　 ·　 Sep–Nov 2026</b>
<strong>The <em>4 AM</em> ledger</strong></div>""")
st.sidebar.link_button(
    "Read the CFO memo ↗",
    "https://github.com/tanushka123agrawal-lgtm/zippto-night-shift-analysis/blob/main/NightShift.pdf",
)
st.sidebar.caption("Order filters apply to the ledger. Store × week uses city, store and week. The experiment and report use the full study.")
ops, shifts, test, report = st.tabs(["Order ledger", "Store × week", "Fee experiment", "Report & SQL"])
blue = "#4A9BFF"
amber = "#F1B44B"


def plot(chart, height=245):
    st.altair_chart(
        chart.properties(height=height)
        .configure(background="transparent")
        .configure_view(stroke=None)
        .configure_axis(gridColor="#3B4656", labelColor="#D5DFEC", titleColor="#D5DFEC", domainColor="#526075", tickColor="#526075", labelFontSize=12, title=None)
        .configure_legend(labelColor="#D5DFEC", titleColor="#D5DFEC"),
        width="stretch",
        theme=None,
    )


# Costs per selected night shift. Every enabled store traded on all 56 nights.
night_only = set(d.band) == {"Night"}
both_arms = d.experiment_group.nunique() == 2


def coverage(data):
    fixed = 2300 * 7 * data.Week.nunique() * data.store_id.nunique()
    return 100 * (data.cm.sum() + fixed) / fixed


with ops:
    if d.empty:
        st.info("No orders match these filters. Change the city, hour band, week, assignment or store. The full-study tabs are still available.")
    else:
        v = summarize(d)
        scope = " + ".join(sorted(d.band.unique()))
        total = d.cm.sum()
        shifts_selected = d.Week.nunique() * 7 * d.store_id.nunique()
        eligible = night_only and both_arms
        if eligible:
            bill = 2300 * shifts_selected
            before = total + bill
            lines = [
                ("Before store cost", f"₹{before/len(d):,.2f}"),
                ("Store cost", f"−₹{bill/len(d):,.2f}"),
                ("Per order", f"₹{total/len(d):,.2f}"),
            ]
            note = f"{coverage(d):.1f}% of store costs covered across {shifts_selected:,} store-nights"
        else:
            lines = [
                ("Orders", f"{len(d):,}"),
                ("Per order", f"₹{d.cm.mean():,.2f}"),
                ("On time", f"{100*d.punctual.mean():.1f}%"),
            ]
            note = "Contribution after allocated costs for the selected orders"
        rows = "".join(f"<div>{k}<span>{value}</span></div>" for k, value in lines)
        st.html(
            f"""<div class="receipt"><section><b>{scope}　 /　 Contribution {'loss' if total<0 else 'surplus'}</b>
        <strong>₹{abs(total):,.0f}</strong><small>{note}</small></section><div class="slip">{rows}</div></div>"""
        )
        if eligible:
            st.markdown("#### Which cities cover the night shift?")
            st.caption(
                "The white tick marks 100% of the ₹2,300 nightly bill per store. The gap assumes the current basket and fee mix stays the same."
            )
            cities = sorted(
                [(coverage(x), city, x) for city, x in d.groupby("city")], reverse=True
            )
            limit = max(110, cities[0][0] * 1.05)
            cards = []
            for rate, city, x in cities:
                count = x.store_id.nunique() * x.Week.nunique() * 7
                volume = len(x) / count
                gap = volume * (100 / rate - 1)
                cards.append(
                    f"""<div class="branch"><div><b>{city}</b><small>{volume:.1f} orders/shift</small></div>
                <div><div class="track" style="--target:{10000/limit}%"><span class="{'met' if rate>=100 else ''}" style="width:{100*rate/limit}%"></span></div>
                <small>{abs(gap):.1f} orders {'above' if rate>=100 else 'short of'} break-even per shift</small></div>
                <div style="text-align:right"><b>{rate:.1f}%</b><small>₹{x.cm.mean():.2f}/order</small></div></div>"""
                )
            st.html("".join(cards))
        else:
            st.caption(
                "Choose Night and include both assignments to compare store costs with the contribution earned across both groups."
            )
        for j, (key, val) in enumerate(list(v.items())[:6]):
            if j % 3 == 0:
                cols = st.columns(3)
            cols[j % 3].metric(key, f"{val:,.0f}" if j < 2 else f"{val:,.2f}")
        st.caption(
            "Repeat is the share of buyers with 2+ orders in this selection. Fixed costs retain their original store-night allocation."
        )
        left, right = st.columns(2)
        with left.container(border=True):
            st.markdown("**Weekly performance**")
            metric = st.selectbox("Trend measure", list(v), label_visibility="collapsed")
            weekly = grouped("Week").rename_axis("Week").reset_index()
            weekly["Week"] = pd.to_datetime("2026-" + weekly.Week).dt.strftime("%d %b")
            base = alt.Chart(weekly).encode(
                x=alt.X("Week:N", sort=None, axis=alt.Axis(labelAngle=-38)),
                y=alt.Y(metric + ":Q", scale=alt.Scale(zero=False)),
                tooltip=["Week", metric],
            )
            plot(
                base.mark_line(
                    color=blue,
                    strokeWidth=3,
                    point=alt.OverlayMarkDef(filled=True, size=75),
                )
            )
        with right.container(border=True):
            st.markdown("**Contribution per order · ₹**")
            field = st.selectbox(
                "Break down by",
                ["city", "store_id", "hr", "experiment_group", "band"],
                format_func={
                    "city": "City",
                    "store_id": "Store",
                    "hr": "Hour (IST)",
                    "experiment_group": "Assignment",
                    "band": "Day / night",
                }.get,
                label_visibility="collapsed",
            )
            frame = grouped(field).rename_axis("Segment").reset_index()
            bars = (
                alt.Chart(frame)
                .mark_bar(size=17, cornerRadius=3)
                .encode(
                    y=alt.Y("Segment:O", sort="ascending" if field == "hr" else "-x"),
                    x="CM/order ₹:Q",
                    color=alt.condition(
                        alt.datum["CM/order ₹"] < 0, alt.value(amber), alt.value(blue)
                    ),
                    tooltip=["Segment:O", "Orders", "CM/order ₹", "Total CM ₹"],
                )
            )
            plot(bars, max(245, len(frame) * 24))
        st.subheader("Operating detail")
        st.dataframe(grouped(field), width="stretch")
        st.download_button("Download breakdown", grouped(field).to_csv(), "breakdown.csv")
        st.subheader("Ask the selection")
        st.caption(
            "Rule-based lookup. Try “Which store has the lowest margin?” or “Show repeat by week”."
        )
        if q := st.chat_input("Ask about one KPI"):
            st.chat_message("user").write(q)
            q = q.lower()
            match = next(
                (
                    v
                    for p, v in [
                        ("repeat", "Repeat %"),
                        ("on.?time", "On time %"),
                        ("aov|basket", "AOV ₹"),
                        ("gmv", "GMV ₹"),
                        ("total margin", "Total CM ₹"),
                        ("margin|cm", "CM/order ₹"),
                        ("order", "Orders"),
                    ]
                    if re.search(p, q)
                ),
                None,
            )
            by = next(
                (
                    v
                    for p, v in [
                        ("store", "store_id"),
                        ("week", "Week"),
                        ("hour", "hr"),
                        ("city|cities", "city"),
                        ("group", "experiment_group"),
                    ]
                    if re.search(p, q)
                ),
                None,
            )
            with st.chat_message("assistant"):
                if not match:
                    st.write("Choose orders, GMV, AOV, margin, repeat or on-time.")
                elif by:
                    st.dataframe(
                        grouped(by)[[match]].sort_values(
                            match, ascending=bool(re.search("low|least|worst", q))
                        )
                    )
                else:
                    st.write(f"{match} in current filters = {v[match]:,.2f}")
with shifts:
    st.subheader("Which stores consistently cover costs?")
    st.caption(
        "Night orders only, both fee groups. City, store and week filters apply. Each cell shows one store’s contribution after seven nights of staffing."
    )
    n = load()
    n = n[n.band == "Night"]
    if selected_cities:
        n = n[n.city.isin(selected_cities)]
    if selected_weeks:
        n = n[n.Week.isin(selected_weeks)]
    if selected_stores:
        n = n[n.store_id.isin(selected_stores)]
    if n.empty:
        st.info(
            "This store has no night deliveries. Clear the Store filter to see night-enabled locations."
        )
    else:
        grid = (
            n.groupby(["city", "store_id", "Week"])
            .agg(Contribution=("cm", "sum"), Orders=("cm", "size"))
            .reset_index()
        )
        winners = (grid.groupby("store_id").Contribution.sum() >= 0).sum()
        st.write(
            f"**{winners} of {n.store_id.nunique()} stores** covered their costs over the selected weeks. Blue cells show a surplus. Amber cells show a loss."
        )
        grid["Store"] = grid.city + " · " + grid.store_id
        grid["Starting"] = pd.to_datetime("2026-" + grid.Week).dt.strftime("%d %b")
        grid["Amount"] = grid.Contribution.map(lambda x: f"{x:+,.0f}")
        layer = alt.Chart(grid).encode(
            x=alt.X(
                "Starting:O",
                sort=grid.sort_values("Week").Starting.unique().tolist(),
                axis=alt.Axis(orient="top", labelAngle=-35),
            ),
            y=alt.Y(
                "Store:N",
                sort=grid.groupby("Store")
                .Contribution.sum()
                .sort_values(ascending=False)
                .index.tolist(),
            ),
            tooltip=[
                "Store",
                "Starting",
                "Orders",
                alt.Tooltip("Contribution:Q", format=",.2f", title="Contribution ₹"),
            ],
        )
        cells = layer.mark_rect(stroke="#171B23", strokeWidth=2).encode(
            color=alt.Color(
                "Contribution:Q",
                scale=alt.Scale(
                    domain=[-10000, 0, 3000],
                    range=["#865015", "#414B5A", "#175EAA"],
                    clamp=True,
                ),
                legend=None,
            )
        )
        plot(
            cells
            + layer.mark_text(fontSize=10, color="#F8FAFF").encode(text="Amount:N"),
            len(n.store_id.unique()) * 34,
        )
        st.caption("Amounts in rupees. Hover for order count and exact contribution.")
        st.download_button(
            "Download store weeks", grid.to_csv(index=False), "store_weeks.csv"
        )
with test:
    st.subheader("The early lift faded by week eight")
    st.caption(
        "All 42,000 assigned users, including non-buyers. This comparison always includes the full experiment."
    )
    t = pd.read_csv("tests.csv").set_index("Metric")
    for col, label, value in zip(
        st.columns(3),
        ["Night orders / user · lift", "Conversion change", "Variable night CM / user"],
        ["+14.85%", "+0.35 pp", "−₹12.48"],
    ):
        col.metric(label, value)
    with st.container(border=True):
        st.markdown("**Night orders per 1,000 assigned users**")
        w = (
            (t.iloc[10:18][["Control", "Free"]] * 1000)
            .rename_axis("Week")
            .reset_index()
            .melt("Week", var_name="Group", value_name="Orders")
        )
        plot(
            alt.Chart(w)
            .mark_line(point=True, strokeWidth=3)
            .encode(
                x="Week:O",
                y=alt.Y("Orders:Q", scale=alt.Scale(zero=False)),
                color=alt.Color(
                    "Group:N",
                    scale=alt.Scale(
                        domain=["Control", "Free"], range=["#F3B448", blue]
                    ),
                    legend=alt.Legend(orient="top", title=None),
                ),
                tooltip=["Week", "Group", alt.Tooltip("Orders:Q", format=".2f")],
            )
        )
    st.write(
        "Free delivery added 29 orders per 1,000 users in week one. By week eight the gap was below one order. Both groups had night access, so the test isolates the fee waiver."
    )
    st.subheader("Treatment effects")
    st.caption(
        "Change = free minus control. Low and High are 95% confidence limits. Conversion changes use percentage points."
    )
    st.dataframe(
        t.style.format(precision=5).format({"p": lambda p: f"{p:.3g}"}), width="stretch"
    )
    st.subheader("What if everyone paid?")
    st.caption(
        "Eight-week contribution in ₹ if control behaviour scales to each city with the same stores open. Mumbai’s interval crosses zero."
    )
    st.dataframe(pd.read_csv("paid.csv").round(0), hide_index=True, width="stretch")

    st.subheader("Randomisation and uncertainty")
    st.write("""
    Control had 20,902 users and free delivery had 21,098. Chi-square checks found
    no clear imbalance in group size (p = .339) or city mix (p = .492).
    Pre-launch orders per user were 3.414 and 3.408 (p = .826).
    All delivered control night orders carried ₹25 and all treatment night orders carried ₹0.

    The primary comparison includes non-buyers. Conversion means at least one night delivery.
    Orders per buyer describe a selected group. Conversion and AOV intervals include zero.
    The extra orders cost ₹12.48 per assigned user in variable night contribution
    (95% CI for the change −₹14.16 to −₹10.80). Store bills remain fixed under either fee policy.

    For each user we compared weekly averages in weeks 5–8 versus 1–4.
    The treatment gap shrank by 11.92 deliveries per 1,000 users per week
    (95% CI 7.92–15.93 fewer, p < .001). This is consistent with fading novelty.
    Retention after fee restoration remains unknown.
    """)
    st.caption("Two-sided normal tests, customer-level standard errors and delta method for ratios. Intervals are pointwise. Secondary tests are exploratory. Shared capacity may affect both groups.")

with report:
    from pathlib import Path
    st.caption("Full study · Zippto Night Owl v1.1 · All amounts in INR · Sidebar filters do not change these results.")
    st.subheader("CFO memo")
    st.markdown("""
**Restore the ₹25 fee. Keep Bengaluru open and review Mumbai after four paid weeks.**
Test fewer night stores in Gurugram and Hyderabad before renewing those shifts.

1. Night delivery lost ₹6,31,513 in eight weeks. Only one of 16 stores covered its night costs.
2. Free delivery lifted orders per user by 14.85%, but the gap fell from 29 per thousand users to nearly zero by week eight.
3. Scaling control behaviour to each city suggests Bengaluru could earn ₹75,430 over eight weeks. Mumbai’s estimate of −₹6,086 has an interval spanning zero. The other two cities each lose over ₹2 lakh in the scenario.

**Risks.** Fewer stores could lengthen routes and hurt reliability. Savings depend on which costs can be avoided. Both arms had night access. Test opening hours separately and track total day and night contribution before permanent closures.
    """)
    st.download_button("Download report · CFO memo on page 1", Path("NightShift.pdf").read_bytes(), "NightShift.pdf", "application/pdf")
    st.subheader("Unit economics")
    st.write("Night orders lost ₹21.52 each. Day orders earned ₹97.17. Revenue = 22% × (GMV − discount) + delivery fee. Deduct the local hourly rider rate, ₹7 packaging and the store allocation.")
    st.caption("Night average per order: ₹113.71 revenue − ₹58 rider − ₹7 packaging − ₹70.23 store. Refunds reduce net GMV separately under the supplied cost sheet.")
    bridge = pd.read_csv("economics.csv").drop(columns=["total","adjusted"]).rename(columns={"basket":"GMV","pack":"packaging","cm":"CM/order"})
    st.dataframe(bridge.round(2), hide_index=True, width="stretch")
    st.write("The calendar covers 16 enabled stores × 56 nights × ₹2,300 = ₹20,60,800. Each store-night splits its cost across its deliveries. Zero shifts were empty. The model pools any idle costs within the same city-week.")
    with st.expander("Hourly costs and contribution by city"):
        hourly = pd.read_csv("hourly.csv")
        market = st.selectbox("Hourly breakdown", ["All cities"] + sorted(hourly.city.unique()))
        st.dataframe((hourly if market == "All cities" else hourly[hourly.city == market]).round(2), hide_index=True, width="stretch")
    st.subheader("Data quality")
    audit = [
        ["Convert UTC to IST (+05:30)",340249,102224,340249],
        ["Use store city for 13 spellings",340249,102359,340249],
        ["Keep one event per ID",340249,3702,336547],
        ["Exclude test events",336547,900,335647],
        ["Exclude cancellations",335647,8661,326986],
        ["Link negative refunds to deliveries",326986,10005,316981],
        ["From 28 September 2026",316981,143255,173726],
    ]
    st.dataframe(pd.DataFrame(audit, columns=["Action","Before","Affected","After"]), hide_index=True,width="stretch")
    st.write("The first two checks overlap and count raw defects. Of 917 raw test flags, 17 were duplicates. The test customer is absent from the experiment assignment; all non-test customer and store IDs map to their dimensions. App times are local. Ignoring the UTC offset changes 17,710 raw day/night labels. Night includes midnight and excludes 04:00 IST. Each −R refund matched one delivery using its original sale ID. Subtract its magnitude once without counting another order.")
    st.subheader("12 answers and SQL")
    st.caption("Run model.sql first in DuckDB. Expand each row below the table to read its full query. Q12 lists free delivery, control, then relative lift.")
    answers = pd.read_csv("answers.csv")
    answers.insert(0,"Q",range(1,13))
    st.dataframe(answers, hide_index=True,width="stretch")
    st.download_button("Download answer table with SQL",Path("answers.csv").read_bytes(),"answers.csv","text/csv")
    with st.expander("Setup · model.sql"):
        st.code(Path("model.sql").read_text(), language="sql")
    for number, measure, answer, sql in answers.itertuples(index=False,name=None):
        with st.expander(f"{number}. {measure}"):
            st.write(answer)
            st.code(sql, language="sql")
    st.subheader("AI use and verification")
    st.write("AI helped write the SQL, Python tests, dashboard and report. The first deduplication used SELECT DISTINCT and left 339,116 rows for 336,547 event IDs. Order O0000129 appeared at 01:39:24 UTC and 07:09:24 IST with different city spellings. Comparing normalized timestamps and transaction fields confirmed 336,547 unique events. The corrected model keeps one per ID. Checks also reconcile the refund count, store bill and aggregate margin. A separate Pandas verification recomputes all 12 SQL answers from the raw data and compares dashboard totals. AI review also found a scalar chat question referring to an undefined variable; regression tests now exercise scalar and grouped questions, incompatible city/store selections, and each filter.")
    st.subheader("Daytime activity and four-week forecast")
    st.write("Night buyers averaged 3.439 daytime orders versus 3.437 for other assigned users. This is descriptive. The randomized daytime difference was +0.033 orders per user (95% CI −0.026 to +0.091).")
    st.dataframe(pd.read_csv("forecast.csv"),hide_index=True,width="stretch")
    st.caption("Under the existing fee mix, repeating the last week forecasts 14,152 deliveries. In four rolling one-week tests this missed by 55 orders on average versus 89 for the trailing four-week mean. Reforecast if fees or coverage change.")
