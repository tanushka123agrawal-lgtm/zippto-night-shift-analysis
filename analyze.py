from pathlib import Path
import duckdb, pandas as pd, numpy as np
from scipy import stats
import urllib.request, zipfile

if not Path("raw/orders.csv").exists():
    urllib.request.urlretrieve(
        "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip",
        "source.zip",
    )
    with zipfile.ZipFile("source.zip") as z:
        z.extractall("raw")
db = duckdb.connect()
db.execute(Path("model.sql").read_text())


def query(sql):
    return db.execute(sql).df()


def scalar(sql):
    return db.execute(sql).fetchone()[0]


assert (
    scalar(
        """select count(distinct (order_id,customer_id,store_id,rider_id,
 created_at::timestamp + if(ends_with(created_at,'Z'),interval 330 minute,interval 0 minute),
 status,gmv,discount,delivery_fee,promo_code,promised_minutes,delivered_minutes,is_test)) from raw"""
    )
    == scalar("select count(*) from events")
)
assert scalar("select count(*) from clean") == 316981
assert scalar("select count(*) from post") == scalar(
    "select count(*) from clean where dt>='2026-09-28'"
)
assert scalar("select count(*) from post where cm is null or punctual is null") == 0
assert abs(scalar("select sum(fixed_cost) from post") - 896 * 2300) < 0.001
assert scalar("select count(*) from clean where refund>0") == 10005
names = [
    "Delivered, 16 weeks",
    "Net GMV ranked (INR)",
    "Night share %",
    "AOV (INR)",
    "On time %",
    "CM/order (INR)",
    "Worst night city",
    "Night repeat %",
    "Refund %",
    "Duplicate rows",
    "UTC rows",
    "Free / paid / lift %",
]
answers = []
for name, sql in zip(
    names, Path("answers.sql").read_text().strip().rstrip(";").split(";")
):
    rows = db.execute(sql).fetchall()
    result = " | ".join(
        " ".join(
            f"{x:,.6f}".rstrip("0").rstrip(".") if isinstance(x, float) else str(x)
            for x in row
        )
        for row in rows
    )
    answers.append([name, result, sql.strip()])
pd.DataFrame(answers, columns=["Measure", "Answer", "DuckDB SQL"]).to_csv(
    "answers.csv", index=False
)
print(*[a[1] for a in answers], sep="\n")
bridge = query(
    """select city,band,count(*) orders,avg(gmv) basket,avg(discount) discount,avg(delivery_fee) fee,
avg(revenue) revenue,avg(rider) rider,avg(pack) pack,avg(fixed_cost) store,avg(cm) cm,
sum(cm) total,avg(cm-.22*refund) adjusted from post group by grouping sets ((city,band),(band)) order by band,city"""
).fillna("All")
bridge.to_csv("economics.csv", index=False)
print(bridge[bridge.city == "All"].round(3).to_string(index=False))
query(
    """select city,hr,count(*) orders,avg(gmv) gmv,avg(discount) discount,avg(delivery_fee) fee,
avg(revenue) revenue,avg(rider) rider,avg(pack) packaging,avg(fixed_cost) store,avg(cm) cm from post group by all order by 1,2"""
).to_csv("hourly.csv", index=False)
db.execute(
    """copy (select city,store_id,band,hr,wk_start,experiment_group,
dense_rank() over(order by hash(customer_id)) buyer,gmv,cm,punctual from post) to 'metrics.parquet' (format parquet,compression zstd)"""
)
u = query(
    """select a.customer_id,a.experiment_group arm,u.city,
count(*) filter(c.dt<'2026-09-28') prior,
count(*) filter(p.hr>=4) daytime,
count(*) filter(p.hr<4) n,
sum(if(p.hr<4,p.gmv,0)) basket,
sum(if(p.hr<4,p.cm,0)) margin,
sum(if(p.hr<4,p.cm+p.fixed_cost,0)) variable,
coalesce(sum(p.cm+p.fixed_cost),0) overall
from arms a join 'raw/customers.csv' u using(customer_id)
left join clean c using(customer_id) left join post p on c.order_id=p.order_id group by all"""
).set_index("customer_id")
assert len(u) == u.index.nunique() == 42000 and u.n.sum() == 29343
print(
    "SRM,city",
    stats.chisquare(u.arm.value_counts()).pvalue,
    stats.chi2_contingency(pd.crosstab(u.arm, u.city))[1],
)
print(u.groupby(u.n > 0)[["prior", "daytime"]].mean())


# User-level influence functions preserve within-buyer dependence for ratios.
def effect(label, x, y=None):
    values = []
    for arm in ["control", "free_delivery"]:
        a = x[u.arm == arm].astype(float)
        b = 1 + a * 0 if y is None else y[u.arm == arm].astype(float)
        r = a.sum() / b.sum()
        values.append((r, ((a - r * b) / b.mean()).sem() ** 2))
    (c, v), (f, w) = values
    delta = f - c
    se = np.sqrt(v + w)
    return [
        label,
        c,
        f,
        delta,
        delta - 1.96 * se,
        delta + 1.96 * se,
        2 * stats.norm.sf(abs(delta / se)),
    ]


results = [
    effect("Pre orders", u.prior),
    effect("Conversion %", 100 * (u.n > 0)),
    effect("Orders/user", u.n),
    effect("Orders/buyer", u.n, u.n > 0),
    effect("AOV", u.basket, u.n),
    effect("CM/order", u.margin, u.n),
    effect("Allocated CM/user", u.margin),
    effect("Variable CM/user", u.variable),
    effect("Day orders/user", u.daytime),
    effect("All variable/user", u.overall),
]
weeks = (
    query("select customer_id,wk_start,count(*) n from post where hr<4 group by all")
    .pivot(index="customer_id", columns="wk_start", values="n")
    .reindex(u.index)
    .fillna(0)
)
for i, k in enumerate(weeks):
    results.append(effect("W" + str(i + 1), weeks[k]))
results.append(
    effect(
        "Late less early",
        weeks.iloc[:, 4:].mean(axis=1) - weeks.iloc[:, :4].mean(axis=1),
    )
)
tests = pd.DataFrame(
    results, columns=["Metric", "Control", "Free", "Change", "Low", "High", "p"]
)
tests.to_csv("tests.csv", index=False)
print(tests.round(5).to_string(index=False))
s = weeks.sum().values
print(
    "trailing four, MAE1, MAE4",
    s[-4:].mean(),
    *[np.mean([abs(s[i] - s[i - k : i].mean()) for i in range(4, 8)]) for k in (1, 4)],
)
print(
    query(
        "select store_id,sum(cm) cm from post where hr<4 group by all order by 2 desc"
    ).round()
)
print(
    scalar(
        "select count(*) from raw where (hour(created_at::timestamp)<4)<>(hour(created_at::timestamp+interval 330 minute)<4) and ends_with(created_at,'Z')"
    )
)
# Scale control users to their city populations. No extra capacity or spillovers assumed.
scenarios = []
for city, z in u.groupby("city"):
    ctrl = z[z.arm == "control"]
    estimate = len(z) * ctrl.variable.mean() - 224 * 2300
    error = 1.96 * len(z) * ctrl.variable.sem()
    scenarios.append(
        [city, len(z), len(ctrl), estimate, estimate - error, estimate + error]
    )
paid = pd.DataFrame(
    scenarios, columns=["City", "Users", "Control", "Paid CM", "Low", "High"]
)
paid.to_csv("paid.csv", index=False)
print(paid.round())
assert (
    scalar(
        "select count(*) from post p join 'raw/customers.csv' u using(customer_id) where p.city<>u.city"
    )
    == 0
)
assert (
    scalar(
        "select count(*) from post where hr<4 and delivery_fee<>if(experiment_group='control',25,0)"
    )
    == 0
)
assert (
    scalar(
        "select count(*) from raw r join stores s using(store_id) where s.city<>r.city"
    )
    == 102359
)
assert scalar("select count(*) from raw where is_test") == 917
assert scalar("select count(*) from (select distinct * from raw)") == 339116
assert scalar("select count(*) from shifts where n=0") == 0
assert scalar("select count(*) from events where status='REFUNDED' and gmv>=0") == 0
assert scalar("select count(*) from events where is_test") == 900
assert (
    scalar("select count(*) from events where not is_test and status='CANCELLED'")
    == 8661
)
assert scalar("select count(distinct city) from raw") == 13
assert (
    scalar(
        "select count(*) from raw where ends_with(created_at,'Z')<>(source_system='legacy_pos')"
    )
    == 0
)
assert scalar("select count(*) from clean where hr<4 and dt<'2026-09-28'") == 0
# Independent variable contribution reconstruction from totals.
actual = scalar("select sum(cm) from post where hr<4")
expected = scalar(
    "select .22*(sum(gmv)-sum(discount))+sum(delivery_fee)-65*count(*)-2300*16*56 from post where hr<4"
)
assert abs(actual - expected) < 0.001
mae = {
    k: np.mean([abs(s[i] - s[i - k : i].mean()) for i in range(4, 8)]) for k in (1, 4)
}
window = min(mae, key=mae.get)
pd.DataFrame(
    {
        "week": pd.date_range("2026-11-23", periods=4, freq="7D"),
        "night_orders": round(s[-window:].mean()),
    }
).to_csv("forecast.csv", index=False)
