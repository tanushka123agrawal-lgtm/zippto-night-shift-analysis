"""Independent Pandas reconciliation of the supplied v1.1 dataset and published tables.

Run after analyze.py from the repository root. No external packages beyond requirements.
This deliberately does not reuse the DuckDB model, so agreement is independent.
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd

raw = pd.read_csv("raw/orders.csv")
stores = pd.read_csv("raw/stores.csv").set_index("store_id")
arms = pd.read_csv("raw/experiment_assignment.csv").set_index("customer_id")
rates = pd.read_csv("raw/cost_rider_by_hour.csv").set_index("hour")
cost = json.loads(Path("raw/cost_sheet.json").read_text())
assert stores.index.is_unique and arms.index.is_unique and rates.index.is_unique
assert raw.loc[~raw.is_test,"store_id"].isin(stores.index).all() and raw.loc[~raw.is_test,"customer_id"].isin(arms.index).all()
utc = raw.created_at.str.endswith("Z")
raw["ist"] = pd.to_datetime(raw.created_at.str.rstrip("Z"), format="mixed") + pd.to_timedelta(utc.astype(int)*330,unit="min")
raw["canonical_city"] = raw.store_id.map(stores.city)
# Verify that there are no conflicting transaction fields after timestamp/city normalization.
comp = raw.drop(columns=["city","created_at","source_system"])
assert len(comp.drop_duplicates()) == raw.order_id.nunique()
events = raw.drop_duplicates("order_id")
sales = events.loc[events.status.eq("DELIVERED") & ~events.is_test].copy()
refund = events.loc[events.status.eq("REFUNDED") & ~events.is_test].copy()
assert (refund.gmv < 0).all() and refund.order_id.str.endswith("-R").all()
refund["sale"] = refund.order_id.str[:-2]
assert refund.sale.isin(sales.order_id).all() and refund.sale.is_unique
sales["refund"] = -sales.order_id.map(refund.set_index("sale").gmv).fillna(0)
assert np.isclose(sales.refund.sum(),-refund.gmv.sum())
sales["city"] = sales.canonical_city
sales["day"] = sales.ist.dt.normalize()
sales["hour"] = sales.ist.dt.hour.astype("int64")
sales["band"] = np.where(sales.hour < 4,"Night","Day")
sales["on_time"] = sales.delivered_minutes <= sales.promised_minutes
post = sales.loc[sales.day.ge(pd.Timestamp("2026-09-28"))].copy()
post["arm"] = post.customer_id.map(arms.experiment_group)
post["revenue"] = cost["gross_margin_on_goods"]*(post.gmv-post.discount)+post.delivery_fee
post["rider"] = post.hour.map(rates.rider_cost_per_order)
post["pack"] = cost["packaging_cost_per_order"]
night = post.band.eq("Night")
calendar = pd.MultiIndex.from_product([stores.index[stores.night_enabled],pd.date_range("2026-09-28","2026-11-22")],names=["store_id","day"])
shift_counts = post.loc[night].groupby(["store_id","day"]).size().reindex(calendar,fill_value=0)
# For v1.1 every calendar shift has orders; direct division independently checks SQL allocation.
assert shift_counts.gt(0).all()
post["store_cost"] = 0.0
keys = pd.MultiIndex.from_frame(post.loc[night,["store_id","day"]])
post.loc[night,"store_cost"] = cost["night_store_cost_per_store_per_night_inr"]/shift_counts.reindex(keys).to_numpy()
assert np.isclose(post.store_cost.sum(),len(calendar)*cost["night_store_cost_per_store_per_night_inr"])
post["cm"] = post.revenue-post.rider-post.pack-post.store_cost

# Compare the independent totals and per-band/city bridge to all 12 answer rows.
answers = pd.read_csv("answers.csv")
def numbers(n):
    return answers.Answer.iloc[n-1]
def equal(actual, expected):
    assert np.isclose(actual,expected,rtol=0,atol=0.000001), (actual,expected)
def band_answer(q, values):
    for item in numbers(q).split(" | "):
        b,num=item.split(" ",1)
        equal(values.loc[b],float(num.replace(",","")))
equal(len(sales),int(numbers(1)))
net = (post.gmv-post.refund).groupby(post.city).sum().sort_values(ascending=False)
assert numbers(2) == " | ".join(f"{city} {val:,.2f}" for city,val in net.items())
equal(100*night.mean(),float(numbers(3)))
band_answer(4,post.groupby("band").gmv.mean())
band_answer(5,100*post.groupby("band").on_time.mean())
band_answer(6,post.groupby("band").cm.mean())
worst = post.loc[night].groupby("city").cm.mean().sort_values()
city,value=numbers(7).split(" ")
assert city==worst.index[0]
equal(worst.iloc[0],float(value))
equal(100*post.loc[night].customer_id.value_counts().ge(2).mean(),float(numbers(8)))
band_answer(9,100*post.groupby("band").refund.sum()/post.groupby("band").gmv.sum())
equal(len(raw)-len(events),int(numbers(10)))
equal(utc.sum(),int(numbers(11)))
arm_rate = post.loc[night].groupby("arm").size()/arms.experiment_group.value_counts()
free,control,lift=map(float,numbers(12).split())
equal(arm_rate.free_delivery,free)
equal(arm_rate.control,control)
equal(100*(arm_rate.free_delivery/arm_rate.control-1),lift)
# Verify dashboard snapshot has the same order-level values when aggregated.
snap=pd.read_parquet("metrics.parquet")
assert len(snap)==len(post) and not snap.isna().any().any()
for dimensions in [["city","band"],["city","band","hour","arm"]]:
    left=post.groupby(dimensions).agg(n=("gmv","size"),gmv=("gmv","sum"),cm=("cm","sum"),on_time=("on_time","sum")).sort_index()
    right=snap.rename(columns={"hr":"hour","experiment_group":"arm","punctual":"on_time"}).groupby(dimensions).agg(n=("gmv","size"),gmv=("gmv","sum"),cm=("cm","sum"),on_time=("on_time","sum")).sort_index()
    pd.testing.assert_frame_equal(left,right,check_dtype=False,rtol=1e-10,atol=1e-8)
print("PASS: all 12 answers independently reproduced; SQL and dashboard reconcile.")
print(f"Raw {len(raw):,}; distinct events {len(events):,}; delivered {len(sales):,}; post {len(post):,}; night {night.sum():,}.")
print(f"UTC {utc.sum():,}; canonical city changes {(raw.city!=raw.canonical_city).sum():,}; raw test {raw.is_test.sum():,}; refunds {len(refund):,}.")
print(f"Store shifts {len(calendar):,}; empty shifts {(shift_counts==0).sum()}; fixed cost INR {post.store_cost.sum():,.2f}.")
# Independent randomized estimates, preserving zero-order users. Compare published
# effect and normal CI for both order frequency and conversion (unconditional).
night_orders = post.loc[night].customer_id.value_counts().reindex(arms.index,fill_value=0)
study = pd.DataFrame({"arm":arms.experiment_group,"n":night_orders})
published = pd.read_csv("tests.csv").set_index("Metric")
for label, outcome in [("Orders/user",study.n.astype(float)),("Conversion %",100*study.n.gt(0).astype(float))]:
    c=outcome[study.arm.eq("control")]
    f=outcome[study.arm.eq("free_delivery")]
    delta=f.mean()-c.mean()
    se=np.sqrt(f.var(ddof=1)/len(f)+c.var(ddof=1)/len(c))
    for field,val in [("Control",c.mean()),("Free",f.mean()),("Change",delta),("Low",delta-1.96*se),("High",delta+1.96*se)]:
        equal(val,published.loc[label,field])
print("PASS: independent frequency and conversion ITT estimates and 95% CIs.")
