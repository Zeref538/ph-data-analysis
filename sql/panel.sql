-- One row per item, market and month from 2020 on, with no holes.
-- raw = the WFP file exactly as downloaded.

create or replace table prices as
select date_trunc('month', date)::date as month, market, admin1 as region, commodity as item, price
from raw
where pricetype = 'Retail' and unit = 'KG' and currency = 'PHP' and price > 0
  and date >= '2020-01-01';

-- A market counts only if it reported the item in at least 85% of the months.
-- Otherwise a "price change" can just be a different set of markets answering.
create or replace table kept as
select item, market, any_value(region) as region, count(distinct month) as months_reported
from prices
group by item, market
having count(distinct month) >= 0.85 * (select count(distinct month) from prices);

create or replace table panel as
with calendar as (
  select unnest(generate_series(date '2020-06-01', (select max(month) from prices), interval 1 month))::date as month
)
select k.item, k.market, k.region, c.month,
       -- a missing month repeats the market's last known price
       last_value(p.price ignore nulls) over w as price,
       p.price is null as filled
from kept k cross join calendar c
left join prices p on p.item = k.item and p.market = k.market and p.month = c.month
window w as (partition by k.item, k.market order by c.month)
order by 1, 2, 4;
