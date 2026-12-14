-- Monthly revenue and order counts by region.
-- `orders` is a temp view registered from data/raw/orders.parquet.
select
    date_trunc('month', order_date)      as month,
    region,
    count(*)                             as orders,
    round(sum(quantity * unit_price), 2) as revenue
from orders
group by 1, 2
order by 1, 2
