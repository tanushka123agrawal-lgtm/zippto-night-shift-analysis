import pandas as pd
import streamlit as st
import re

st.set_page_config(page_title="Zippto | After midnight", layout="wide")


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

st.html(
    """<style>
[data-testid="stMainBlockContainer"]{padding-top:3.8rem;max-width:1480px}
[data-testid="stMetric"]{background:white;border-radius:14px;padding:14px 17px;border:1px solid #dfe6e4}
[data-testid="stMetricValue"]{font-size:clamp(20px,2vw,32px);font-weight:650;letter-spacing:-.04em}
.night{padding:25px 30px;background:radial-gradient(circle at 90% 28%,#ffe5a2 0 25px,transparent 26px),linear-gradient(115deg,#102334 30%,#234f61);border-radius:18px;color:white;position:relative;overflow:hidden}
.night strong{font-size:clamp(28px,4vw,46px);letter-spacing:-.045em;display:block;line-height:1.4}
.night small{color:#a0efdb;font-weight:700;letter-spacing:.16em}
.night span{font-size:14px;color:#dae6eb}
.night i{position:absolute;right:0;bottom:0;width:35%;height:65%;background:repeating-linear-gradient(90deg,#102334 0 9px,transparent 9px 12px),repeating-linear-gradient(#102334 0 8px,#648580 8px 11px);clip-path:polygon(0 100%,0 78%,12% 78%,12% 45%,21% 45%,21% 65%,31% 65%,31% 18%,35% 18%,35% 0,36% 0,36% 18%,43% 18%,43% 68%,53% 68%,53% 40%,64% 40%,64% 80%,77% 80%,77% 60%,91% 60%,91% 34%,100% 34%,100% 100%)}
@media(max-width:680px){.night i{display:none}.night{padding:18px;background:#102334}}
</style><div class="night"><small>ZIPPTO　 /　 NIGHT SHIFT</small><strong>After midnight</strong><span>Delivery economics　 ·　 28 Sep – 22 Nov 2026　 ·　 IST</span><i></i></div>"""
)
st.sidebar.link_button(
    "Read the CFO memo ↗",
    "https://github.com/tanushka123agrawal-lgtm/zippto-night-shift-analysis/blob/main/NightShift.pdf",
)
ops, test = st.tabs(["Explore orders", "Fee experiment · full population"])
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


with ops:
    v = summarize(d)
    scope = " + ".join(sorted(d.band.unique()))
    result = "loss" if v["Total CM ₹"] < 0 else "surplus"
    st.markdown(
        f"**{scope} · ₹{abs(d.cm.sum()):,.0f} contribution {result}**　 ·　 {d.city.nunique()} cities　 /　 {d.store_id.nunique()} stores　 /　 {d.Week.nunique()} weeks"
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
with test:
    st.subheader("The early lift faded by week eight")
    st.caption(
        "All 42,000 assigned users, including non-buyers. Sidebar filters apply only to Explore orders."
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
