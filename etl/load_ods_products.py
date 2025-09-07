#!/usr/bin/env python3
from etl.common import DWH_DSN, pg_conn

def main():
    with pg_conn(DWH_DSN) as conn:
        cur = conn.cursor()
        cur.execute("""
          INSERT INTO ods.products AS p (id, sku, name, brand, category, price_cents, updated_at)
          SELECT id, sku, name, brand, category, price_cents, updated_at
          FROM stage.products
          ON CONFLICT (id) DO UPDATE
          SET sku         = EXCLUDED.sku,
              name        = EXCLUDED.name,
              brand       = EXCLUDED.brand,
              category    = EXCLUDED.category,
              price_cents = EXCLUDED.price_cents,
              updated_at  = EXCLUDED.updated_at
          WHERE p.updated_at < EXCLUDED.updated_at
        """)
        print(f"load_ods_products: upsert rows={cur.rowcount if cur.rowcount!=-1 else 'n/a'}")

if __name__ == "__main__":
    main()
