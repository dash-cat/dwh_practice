#!/usr/bin/env python3
from etl.common import DWH_DSN, pg_conn

def main():
    with pg_conn(DWH_DSN) as conn:
        cur = conn.cursor()
        cur.execute("""
          INSERT INTO ods.order_items AS oi (id, order_id, product_id, qty, price_cents, updated_at)
          SELECT id, order_id, product_id, qty, price_cents, updated_at
          FROM stage.order_items
          ON CONFLICT (id) DO UPDATE
          SET order_id   = EXCLUDED.order_id,
              product_id = EXCLUDED.product_id,
              qty        = EXCLUDED.qty,
              price_cents= EXCLUDED.price_cents,
              updated_at = EXCLUDED.updated_at
          WHERE oi.updated_at < EXCLUDED.updated_at
        """)
        print(f"load_ods_items: upsert rows={cur.rowcount if cur.rowcount!=-1 else 'n/a'}")

if __name__ == "__main__":
    main()
