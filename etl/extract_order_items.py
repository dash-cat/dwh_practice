#!/usr/bin/env python3
import psycopg
from etl.common import OLTP_DSN, DWH_DSN, pg_conn

LIMIT = 50000

def main():
    with pg_conn(DWH_DSN) as dwh_conn, pg_conn(OLTP_DSN) as oltp_conn:
        dwh = dwh_conn.cursor()
        oltp = oltp_conn.cursor()

        dwh.execute("INSERT INTO dm.etl_state(source_table, last_ts) VALUES('order_items','1970-01-01') ON CONFLICT DO NOTHING")
        dwh.execute("SELECT last_ts FROM dm.etl_state WHERE source_table='order_items'")
        last_ts = dwh.fetchone()[0]

        oltp.execute("""
            SELECT oi.id, oi.order_id, oi.product_id, oi.qty, oi.price_cents, o.updated_at
            FROM order_item oi
            JOIN "order" o ON o.id = oi.order_id
            WHERE o.updated_at > %s
            ORDER BY o.updated_at, oi.id
            LIMIT %s
        """, (last_ts, LIMIT))
        rows = oltp.fetchall()
        if not rows:
            print("extract_order_items: no new rows")
            return

        dwh.execute("TRUNCATE stage.order_items")
        dwh.executemany("""
            INSERT INTO stage.order_items(id, order_id, product_id, qty, price_cents, updated_at)
            VALUES (%s,%s,%s,%s,%s,%s)
        """, rows)

        max_ts = max(r[5] for r in rows)
        dwh.execute("UPDATE dm.etl_state SET last_ts=%s WHERE source_table='order_items'", (max_ts,))
        print(f"extract_order_items: staged {len(rows)} rows, last_ts -> {max_ts}")

if __name__ == "__main__":
    main()
