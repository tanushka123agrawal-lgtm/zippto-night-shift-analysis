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
st.caption("ZIPPTO   /   OPERATIONS     •     28 SEP – 22 NOV 2026")
st.title("After midnight")
ops, test = st.tabs(["Explore orders", "Fee experiment · full population"])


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


with ops:
    values = summarize(d)
    for col, (key, v) in zip(st.columns(6), values.items()):
        col.metric(key, f"{v:,.0f}" if key in ["Orders", "GMV ₹"] else f"{v:,.2f}")
    st.caption(
        "Repeat counts buyers with 2+ deliveries within the selection. Store costs stay attached to orders when filters change."
    )
    left, right = st.columns(2)
    metric = left.selectbox("Weekly trend", list(values), index=0)
    left.line_chart(grouped("Week")[metric], color="#04796D")
    field = right.selectbox(
        "Break down by", ["city", "store_id", "hr", "experiment_group", "band"]
    )
    right.bar_chart(grouped(field)[metric], color="#6051A4")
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
    st.subheader("Did the extra orders last?")
    st.caption(
        "All 42,000 assigned users, including non-buyers. Sidebar filters apply only to Explore orders. Change = free minus control. Low and High are 95% confidence limits."
    )
    t = pd.read_csv("tests.csv").set_index("Metric")
    st.line_chart(t.iloc[10:18][["Control", "Free"]] * 1000)
    st.caption("Weekly night deliveries per 1,000 assigned users")
    st.dataframe(t.style.format(precision=5).format({"p": lambda p: f"{p:.3g}"}))
    st.write(
        "Paid-only scenario · eight-week contribution in INR if control behaviour scales to each city"
    )
    st.dataframe(pd.read_csv("paid.csv").round(0))
