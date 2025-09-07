#!/usr/bin/env python3
import psycopg
from etl.common import OLTP_DSN, DWH_DSN, pg_conn

LIMIT = 10000

def main():
    with pg_conn(DWH_DSN) as dwh_conn, pg_conn(OLTP_DSN) as oltp_conn:
        dwh = dwh_conn.cursor()
        oltp = oltp_conn.cursor()

        dwh.execute("INSERT INTO dm.etl_state(source_table, last_ts) VALUES('products','1970-01-01') ON CONFLICT DO NOTHING")
        dwh.execute("SELECT last_ts FROM dm.etl_state WHERE source_table='products'")
        last_ts = dwh.fetchone()[0]

        oltp.execute("""
            SELECT id, sku, name, brand, category, price_cents, updated_at
            FROM product
            WHERE updated_at > %s
            ORDER BY updated_at, id
            LIMIT %s
        """, (last_ts, LIMIT))
        rows = oltp.fetchall()
        if not rows:
            print("extract_products: no new rows")
            return

        dwh.execute("TRUNCATE stage.products")
        dwh.executemany("""
            INSERT INTO stage.products(id, sku, name, brand, category, price_cents, updated_at)
            VALUES (%s,%s,%s,%s,%s,%s,%s)
        """, rows)

        max_ts = max(r[6] for r in rows)
        dwh.execute("UPDATE dm.etl_state SET last_ts=%s WHERE source_table='products'", (max_ts,))
        print(f"extract_products: staged {len(rows)} rows, last_ts -> {max_ts}")

if __name__ == "__main__":
    main()
