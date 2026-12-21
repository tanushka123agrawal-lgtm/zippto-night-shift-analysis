create table raw as select * from read_csv_auto('raw/orders.csv',types={'created_at':'VARCHAR'});
create table arms as from 'raw/experiment_assignment.csv';
create table stores as from 'raw/stores.csv';
create table cost as from 'raw/cost_sheet.json';
create table events as select * from raw qualify row_number() over(partition by order_id order by source_system,city)=1;
create table clean as
with timed as (
 select e.* exclude(city),s.city,cast(replace(replace(created_at,'Z',''),'T',' ') as timestamp)
 + case when ends_with(created_at,'Z') then interval 330 minute else interval 0 minute end as ist
 from events e join stores s using(store_id) where not is_test and status='DELIVERED'
)
select t.*, coalesce(-r.gmv,0) refund,ist::date dt,hour(ist) hr,
if(hr<4,'Night','Day') band,t.delivered_minutes<=t.promised_minutes punctual
from timed t left join events r on r.order_id=t.order_id||'-R' and r.status='REFUNDED' and not r.is_test;
create table shifts as
select s.city,s.store_id,d::date dt,count(c.order_id) n
from stores s cross join generate_series(date '2026-09-28',date '2026-11-22',interval 1 day) t(d)
left join clean c on c.store_id=s.store_id and c.dt=d and c.band='Night'
where s.night_enabled group by all;
-- Assign idle costs to orders in the same city-week, retaining the direct cost of active shifts.
create table pool as select city,date_trunc('week',dt) wk,
sum((n=0)::int)/sum(n) idle from shifts group by all;
create table post as
select c.*,experiment_group,date_trunc('week',c.dt) wk_start,
gross_margin_on_goods*(gmv-discount)+delivery_fee revenue,
rider_cost_per_order rider,packaging_cost_per_order pack,
if(band='Night',night_store_cost_per_store_per_night_inr*(1.0/n+idle),0) fixed_cost,
revenue-rider-pack-fixed_cost cm
from clean c join arms using(customer_id)
join 'raw/cost_rider_by_hour.csv' h on hr=h.hour
cross join cost left join shifts s on s.store_id=c.store_id and s.dt=c.dt
left join pool p on p.city=c.city and wk=date_trunc('week',c.dt)
where c.dt>=date '2026-09-28';
