#!/usr/bin/env python3
from etl.common import DWH_DSN, pg_conn

def main():
    with pg_conn(DWH_DSN) as conn:
        cur = conn.cursor()
        # brand/category dims
        cur.execute("""
          INSERT INTO dm_snowflake.dim_brand(brand)
          SELECT DISTINCT brand FROM ods.products WHERE brand IS NOT NULL
          ON CONFLICT (brand) DO NOTHING
        """)
        cur.execute("""
          INSERT INTO dm_snowflake.dim_category(category)
          SELECT DISTINCT category FROM ods.products WHERE category IS NOT NULL
          ON CONFLICT (category) DO NOTHING
        """)
        # product
        cur.execute("""
          INSERT INTO dm_snowflake.dim_product(product_id, sku, name, brand_sk, category_sk)
          SELECT p.id, p.sku, p.name, b.sk, c.sk
          FROM ods.products p
          LEFT JOIN dm_snowflake.dim_brand b ON b.brand = p.brand
          LEFT JOIN dm_snowflake.dim_category c ON c.category = p.category
          ON CONFLICT (product_id) DO UPDATE
          SET sku = EXCLUDED.sku, name = EXCLUDED.name,
              brand_sk = EXCLUDED.brand_sk, category_sk = EXCLUDED.category_sk
        """)
        # fact
        cur.execute("""
          INSERT INTO dm_snowflake.fact_order_items(order_item_id, order_id, date_key, customer_sk, product_sk, qty, unit_price_cents, amount_cents)
          SELECT
            oi.id, oi.order_id,
            extract(year from o.updated_at)::int*10000 + extract(month from o.updated_at)::int*100 + extract(day from o.updated_at)::int,
            dc.sk,
            dp.sk,
            oi.qty,
            oi.price_cents,
            oi.qty * oi.price_cents
          FROM ods.order_items oi
          JOIN ods.orders o ON o.id = oi.order_id
          JOIN dm_star.dim_customer_current dc ON dc.customer_id = o.customer_id
          JOIN dm_snowflake.dim_product dp ON dp.product_id = oi.product_id
          ON CONFLICT (order_item_id) DO UPDATE
          SET order_id = EXCLUDED.order_id,
              date_key = EXCLUDED.date_key,
              customer_sk = EXCLUDED.customer_sk,
              product_sk = EXCLUDED.product_sk,
              qty = EXCLUDED.qty,
              unit_price_cents = EXCLUDED.unit_price_cents,
              amount_cents = EXCLUDED.amount_cents
        """)
        print("build_snowflake: done")

if __name__ == "__main__":
    main()
