#!/usr/bin/env python3
from etl.common import DWH_DSN, pg_conn

def main():
    with pg_conn(DWH_DSN) as conn:
        cur = conn.cursor()
        # dim_date
        cur.execute("""
          WITH bounds AS (
            SELECT date(min(updated_at)) AS dmin, date(max(updated_at)) AS dmax
            FROM ods.orders
          ),
          series AS (
            SELECT generate_series(dmin, dmax, interval '1 day')::date AS d
            FROM bounds
            WHERE dmin IS NOT NULL
          )
          INSERT INTO dm_star.dim_date(date_key, date_value, year, quarter, month, day, week, dow, month_name)
          SELECT
            extract(year from d)::int*10000 + extract(month from d)::int*100 + extract(day from d)::int,
            d,
            extract(year from d)::int,
            extract(quarter from d)::int,
            extract(month from d)::int,
            extract(day from d)::int,
            extract(week from d)::int,
            extract(isodow from d)::int,
            to_char(d, 'Mon')
          FROM series s
          ON CONFLICT (date_key) DO NOTHING
        """)
        # dim_product (Type 1)
        cur.execute("""
          INSERT INTO dm_star.dim_product(product_id, sku, name, brand, category)
          SELECT id, sku, name, brand, category
          FROM ods.products
          ON CONFLICT (product_id) DO UPDATE
          SET sku = EXCLUDED.sku, name = EXCLUDED.name,
              brand = EXCLUDED.brand, category = EXCLUDED.category
        """)
        # fact at order_item grain
        cur.execute("""
          INSERT INTO dm_star.fact_order_items(order_item_id, order_id, date_key, customer_sk, product_sk, qty, unit_price_cents, amount_cents)
          SELECT
            oi.id,
            oi.order_id,
            extract(year from o.updated_at)::int*10000 + extract(month from o.updated_at)::int*100 + extract(day from o.updated_at)::int,
            dc.sk,
            dp.sk,
            oi.qty,
            oi.price_cents,
            oi.qty * oi.price_cents
          FROM ods.order_items oi
          JOIN ods.orders o ON o.id = oi.order_id
          JOIN dm_star.dim_product dp ON dp.product_id = oi.product_id
          JOIN dm_star.dim_customer_current dc ON dc.customer_id = o.customer_id
          ON CONFLICT (order_item_id) DO UPDATE
          SET order_id = EXCLUDED.order_id,
              date_key = EXCLUDED.date_key,
              customer_sk = EXCLUDED.customer_sk,
              product_sk = EXCLUDED.product_sk,
              qty = EXCLUDED.qty,
              unit_price_cents = EXCLUDED.unit_price_cents,
              amount_cents = EXCLUDED.amount_cents
        """)
        print("build_star: done")

if __name__ == "__main__":
    main()
