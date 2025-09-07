#!/usr/bin/env python3
from etl.common import DWH_DSN, pg_conn


def main():
    with pg_conn(DWH_DSN) as conn:
        cur = conn.cursor()
        cur.execute("""
          INSERT INTO dm.fact_orders(order_id, order_updated_at, customer_sk, total_cents)
          SELECT o.id, o.updated_at, d.sk, o.total_cents
          FROM ods.orders o
          JOIN dm.dim_customer d
            ON d.customer_id = o.customer_id AND d.is_current = TRUE
          ON CONFLICT (order_id) DO UPDATE
          SET order_updated_at = EXCLUDED.order_updated_at,
              customer_sk = EXCLUDED.customer_sk,
              total_cents = EXCLUDED.total_cents
        """)
        print(f"build_dm: upserted fact rows={cur.rowcount if cur.rowcount!=-1 else 'n/a'}")

if __name__ == "__main__":
    main()
