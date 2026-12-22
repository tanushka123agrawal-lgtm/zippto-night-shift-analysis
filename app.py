import pandas as pd
import streamlit as st
import re

st.set_page_config(page_title="Zippto | The 4 AM ledger", layout="wide")


@st.cache_data
def load():
    data = pd.read_parquet("metrics.parquet")
    data["Week"] = pd.to_datetime(data.wk_start).dt.strftime("%m-%d")
    return data


d = load()
st.sidebar.header("Order filters")
for col, label in [
    ("city", "City"),
    ("band", "Hour band"),
    ("Week", "Week starting (MM-DD)"),
    ("experiment_group", "Assignment"),
    ("store_id", "Store"),
]:
    choices = st.sidebar.multiselect(
        label, sorted(d[col].unique()), default=["Night"] if col == "band" else []
    )
    if choices:
        d = d[d[col].isin(choices)]
selected_stores = choices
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
    return pd.DataFrame({k: summarize(x) for k, x in d.groupby(field)}).T.round(2)


import altair as alt

st.html("""<style>
[data-testid="stMainBlockContainer"]{padding-top:4rem;max-width:1460px}
[data-testid="stMetric"]{border-top:1px solid #b3b7ad;padding:8px 0}
[data-testid="stMetricValue"]{font: 500 clamp(21px,2.1vw,33px) Georgia,serif;letter-spacing:-.03em}
.ledger{border-top:4px solid #182e36;padding:12px 0 4px}
.ledger b,.receipt b,.stamp{font:600 11px monospace;letter-spacing:.11em;text-transform:uppercase}
.ledger strong{display:block;font:normal clamp(38px,5vw,70px)/1.17 Georgia,serif;letter-spacing:-.055em}
.ledger em{color:#a74229}
.receipt{background:#142e36;color:#fffaf0;padding:23px 26px;display:flex;gap:22px;flex-wrap:wrap;align-items:center;border-bottom:4px solid #dca648}
.receipt section{flex:1;min-width:190px}
.receipt b{color:#f7d284}
.receipt strong{display:block;font:normal 34px Georgia;margin:6px 0}
.receipt small{color:#d6e6e4}
.slip{flex:1;min-width:195px;font:14px monospace}
.slip div{display:flex;justify-content:space-between;padding:6px 0;gap:10px}
.slip div:last-child{border-top:1px dashed #b7bcb2;color:#ffda92}
.track{height:10px;background:#e2e5df;position:relative;margin:9px 0}
.track:after{content:"";position:absolute;height:18px;top:-4px;width:2px;background:#142e36;left:var(--target)}
.track span{display:block;height:100%;background:#bd573c}
.track .met{background:#087969}
.branch{padding:12px 0;border-top:1px solid #d1d5cf;display:grid;grid-template-columns:minmax(92px,1fr) 3fr minmax(85px,1fr);gap:16px;align-items:center;font-size:14px}
.branch small{display:block;font-size:12px;color:#53636a}
@media(max-width:550px){.branch{gap:6px;font-size:12px}.receipt{padding:15px}.branch small{font-size:11px}}
</style><div class="ledger"><b>Zippto　 /　 Operations review　 ·　 Sep–Nov 2026</b>
<strong>The <em>4 AM</em> ledger</strong></div>""")
st.sidebar.link_button(
    "Read the CFO memo ↗",
    "https://github.com/tanushka123agrawal-lgtm/zippto-night-shift-analysis/blob/main/NightShift.pdf",
)
ops, shifts, test = st.tabs(["Order ledger", "Store × week", "Fee experiment"])
green = "#087969"
rust = "#C44930"


def plot(chart, height=245):
    st.altair_chart(
        chart.properties(height=height)
        .configure_view(stroke=None)
        .configure_axis(gridColor="#DFE6E4", labelFontSize=12, title=None),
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
            "The black tick marks 100% of the ₹2,300 nightly bill per store. The gap assumes the current basket and fee mix stays the same."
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
            "Choose Night and clear Assignment to compare store costs with the contribution earned across both groups."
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
                color=green,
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
                    alt.datum["CM/order ₹"] < 0, alt.value(rust), alt.value(green)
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
                st.write(f"{match} in current filters = {values[match]:,.2f}")
with shifts:
    st.subheader("Which stores consistently cover costs?")
    st.caption(
        "Night orders only, both fee groups. City, store and week filters apply. Each cell shows one store’s contribution after seven nights of staffing."
    )
    n = load()
    n = n[(n.band == "Night") & n.city.isin(d.city) & n.Week.isin(d.Week)]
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
            f"**{winners} of {n.store_id.nunique()} stores** covered their costs over the selected weeks. Green cells show a surplus. Rust cells show a loss."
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
        cells = layer.mark_rect(stroke="white", strokeWidth=2).encode(
            color=alt.Color(
                "Contribution:Q",
                scale=alt.Scale(
                    domain=[-10000, 0, 3000],
                    range=["#de8e76", "#f6f3e9", "#63bda8"],
                    clamp=True,
                ),
                legend=None,
            )
        )
        plot(
            cells
            + layer.mark_text(fontSize=10, color="#152731").encode(text="Amount:N"),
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
                        domain=["Control", "Free"], range=["#5362A0", green]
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
