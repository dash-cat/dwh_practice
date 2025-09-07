#!/usr/bin/env python3
from etl.common import OLTP_DSN, DWH_DSN, pg_conn

LIMIT = 5000

def main():
    with pg_conn(DWH_DSN) as dwh_conn, pg_conn(OLTP_DSN) as oltp_conn:
        dwh = dwh_conn.cursor()
        oltp = oltp_conn.cursor()

        dwh.execute("INSERT INTO dm.etl_state(source_table, last_ts) VALUES('orders','1970-01-01') ON CONFLICT DO NOTHING")
        dwh.execute("SELECT last_ts FROM dm.etl_state WHERE source_table='orders'")
        last_ts = dwh.fetchone()[0]

        oltp.execute(f"""
            SELECT id, customer_id, status, total_cents, updated_at
            FROM "order"
            WHERE updated_at > %s
            ORDER BY updated_at, id
            LIMIT {LIMIT}
        """, (last_ts,))
        rows = oltp.fetchall()
        if not rows:
            print("extract_orders: no new rows")
            return

        dwh.execute("TRUNCATE stage.orders")
        dwh.executemany("""
            INSERT INTO stage.orders(id, customer_id, status, total_cents, updated_at)
            VALUES (%s,%s,%s,%s,%s)
        """, rows)

        max_ts = max(r[4] for r in rows)
        dwh.execute("UPDATE dm.etl_state SET last_ts=%s WHERE source_table='orders'", (max_ts,))

        print(f"extract_orders: staged {len(rows)} rows, last_ts -> {max_ts}")

if __name__ == "__main__":
    main()
