#!/usr/bin/env python3
from etl.common import DWH_DSN, pg_conn


def main():
    with pg_conn(DWH_DSN) as conn:
        cur = conn.cursor()

        # ODS upsert for orders
        cur.execute("""
          INSERT INTO ods.orders AS o (id, customer_id, status, total_cents, updated_at)
          SELECT id, customer_id, status, total_cents, updated_at
          FROM stage.orders
          ON CONFLICT (id) DO UPDATE
          SET customer_id = EXCLUDED.customer_id,
              status      = EXCLUDED.status,
              total_cents = EXCLUDED.total_cents,
              updated_at  = EXCLUDED.updated_at
          WHERE o.updated_at < EXCLUDED.updated_at
        """)
        print(f"load_ods: upserted orders rows={cur.rowcount if cur.rowcount!=-1 else 'n/a'}")

        # SCD2: закрыть текущие, где hash изменился
        cur.execute("""
          WITH inc AS (
            SELECT id AS customer_id, email, name, address, phone, updated_at,
                   md5(concat(name,'|',address,'|',coalesce(phone,''))) AS h
            FROM stage.customers
          ),
          changed AS (
            SELECT d.sk, i.updated_at
            FROM dm.dim_customer d
            JOIN inc i ON i.customer_id = d.customer_id
            WHERE d.is_current = TRUE AND d.hashdiff <> i.h
          )
          UPDATE dm.dim_customer d
          SET valid_to = c.updated_at, is_current = FALSE
          FROM changed c
          WHERE d.sk = c.sk
        """)
        closed = cur.rowcount if cur.rowcount != -1 else 0

        # SCD2: вставить новые текущие версии
        cur.execute("""
          WITH inc AS (
            SELECT id AS customer_id, email, name, address, phone, updated_at,
                   md5(concat(name,'|',address,'|',coalesce(phone,''))) AS h
            FROM stage.customers
          ),
          need_insert AS (
            SELECT i.*
            FROM inc i
            LEFT JOIN dm.dim_customer d
              ON d.customer_id = i.customer_id AND d.is_current = TRUE
            WHERE d.customer_id IS NULL OR d.hashdiff <> i.h
          )
          INSERT INTO dm.dim_customer(customer_id, email, name, address, phone, hashdiff, valid_from, valid_to, is_current)
          SELECT customer_id, email, name, address, phone, h, updated_at, '9999-12-31', TRUE
          FROM need_insert
        """)
        inserted = cur.rowcount if cur.rowcount != -1 else 0

        print(f"load_ods: SCD2 closed={closed}, inserted={inserted}")


if __name__ == "__main__":
    main()
