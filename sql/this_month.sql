-- For the newest month: each item's price against its own middle price of the past 12 months.
-- place 1 = furthest above usual, so the first one to cook less of.
with history as (
  select item, market, region, month, price, filled,
         median(price) over (partition by item, market order by month
                             rows between 12 preceding and 1 preceding) as usual_price
  from panel
)
select market, region, item, month, price, usual_price, filled,
       price / usual_price - 1 as above_usual,
       rank() over (partition by market order by price / usual_price desc) as place
from history
where month = (select max(month) from panel) and list_contains(?, item)
order by market, place, item;
