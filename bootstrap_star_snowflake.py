import os, textwrap, pathlib

ROOT = pathlib.Path.cwd()

files = {
# ---------- SQL ----------
"sql/migration_oltp_brand_category.sql": """
-- OLTP: добавим brand/category и updated_at в product
ALTER TABLE product
  ADD COLUMN IF NOT EXISTS brand TEXT,
  ADD COLUMN IF NOT EXISTS category TEXT,
  ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now();

CREATE OR REPLACE FUNCTION set_updated_at_product() RETURNS trigger AS $$
BEGIN
  NEW.updated_at := now();
  RETURN NEW;
END $$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_product_updated ON product;
CREATE TRIGGER trg_product_updated
BEFORE UPDATE ON product
FOR EACH ROW EXECUTE PROCEDURE set_updated_at_product();

-- демо-данные
UPDATE product SET brand='Acme',    category='Peripherals' WHERE sku IN ('SKU-001','SKU-002');
UPDATE product SET brand='ViewTop', category='Monitors'    WHERE sku='SKU-003';
""",

"sql/ddl_star.sql": """
-- STAR схема
CREATE SCHEMA IF NOT EXISTS dm_star;

CREATE TABLE IF NOT EXISTS dm_star.dim_date (
  date_key   INTEGER PRIMARY KEY,  -- yyyymmdd
  date_value DATE NOT NULL UNIQUE,
  year       INTEGER NOT NULL,
  quarter    INTEGER NOT NULL,
  month      INTEGER NOT NULL,
  day        INTEGER NOT NULL,
  week       INTEGER NOT NULL,
  dow        INTEGER NOT NULL,
  month_name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dm_star.dim_product (
  sk          BIGSERIAL PRIMARY KEY,
  product_id  BIGINT NOT NULL UNIQUE,
  sku         TEXT NOT NULL,
  name        TEXT NOT NULL,
  brand       TEXT,
  category    TEXT
);

CREATE OR REPLACE VIEW dm_star.dim_customer_current AS
SELECT sk, customer_id, email, name, address, phone
FROM dm.dim_customer
WHERE is_current = TRUE;

CREATE TABLE IF NOT EXISTS dm_star.fact_order_items (
  order_item_id BIGINT PRIMARY KEY,
  order_id      BIGINT NOT NULL,
  date_key      INTEGER NOT NULL REFERENCES dm_star.dim_date(date_key),
  customer_sk   BIGINT  NOT NULL REFERENCES dm_star.dim_customer_current(sk),
  product_sk    BIGINT  NOT NULL REFERENCES dm_star.dim_product(sk),
  qty           INTEGER NOT NULL,
  unit_price_cents INTEGER NOT NULL,
  amount_cents  INTEGER NOT NULL
);

-- доп. stage/ods
CREATE TABLE IF NOT EXISTS stage.order_items (
  id BIGINT PRIMARY KEY,
  order_id BIGINT NOT NULL,
  product_id BIGINT NOT NULL,
  qty INTEGER NOT NULL,
  price_cents INTEGER NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS stage.products (
  id BIGINT PRIMARY KEY,
  sku TEXT NOT NULL,
  name TEXT NOT NULL,
  brand TEXT,
  category TEXT,
  price_cents INTEGER NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS ods.order_items (
  id BIGINT PRIMARY KEY,
  order_id BIGINT NOT NULL,
  product_id BIGINT NOT NULL,
  qty INTEGER NOT NULL,
  price_cents INTEGER NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS ods.products (
  id BIGINT PRIMARY KEY,
  sku TEXT NOT NULL,
  name TEXT NOT NULL,
  brand TEXT,
  category TEXT,
  price_cents INTEGER NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL
);
""",

"sql/ddl_snowflake.sql": """
-- SNOWFLAKE (нормализуем продукт)
CREATE SCHEMA IF NOT EXISTS dm_snowflake;

CREATE TABLE IF NOT EXISTS dm_snowflake.dim_brand (
  sk BIGSERIAL PRIMARY KEY,
  brand TEXT UNIQUE NOT NULL
);

CREATE TABLE IF NOT EXISTS dm_snowflake.dim_category (
  sk BIGSERIAL PRIMARY KEY,
  category TEXT UNIQUE NOT NULL
);

CREATE TABLE IF NOT EXISTS dm_snowflake.dim_product (
  sk BIGSERIAL PRIMARY KEY,
  product_id BIGINT NOT NULL UNIQUE,
  sku TEXT NOT NULL,
  name TEXT NOT NULL,
  brand_sk BIGINT REFERENCES dm_snowflake.dim_brand(sk),
  category_sk BIGINT REFERENCES dm_snowflake.dim_category(sk)
);

CREATE TABLE IF NOT EXISTS dm_snowflake.fact_order_items (
  order_item_id BIGINT PRIMARY KEY,
  order_id      BIGINT NOT NULL,
  date_key      INTEGER NOT NULL REFERENCES dm_star.dim_date(date_key),
  customer_sk   BIGINT  NOT NULL REFERENCES dm_star.dim_customer_current(sk),
  product_sk    BIGINT  NOT NULL REFERENCES dm_snowflake.dim_product(sk),
  qty           INTEGER NOT NULL,
  unit_price_cents INTEGER NOT NULL,
  amount_cents  INTEGER NOT NULL
);
""",

# ---------- Python ETL ----------
"etl/extract_products.py": """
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

        oltp.execute(\"\"\"
            SELECT id, sku, name, brand, category, price_cents, updated_at
            FROM product
            WHERE updated_at > %s
            ORDER BY updated_at, id
            LIMIT %s
        \"\"\", (last_ts, LIMIT))
        rows = oltp.fetchall()
        if not rows:
            print("extract_products: no new rows")
            return

        dwh.execute("TRUNCATE stage.products")
        dwh.executemany(\"\"\"
            INSERT INTO stage.products(id, sku, name, brand, category, price_cents, updated_at)
            VALUES (%s,%s,%s,%s,%s,%s,%s)
        \"\"\", rows)

        max_ts = max(r[6] for r in rows)
        dwh.execute("UPDATE dm.etl_state SET last_ts=%s WHERE source_table='products'", (max_ts,))
        print(f"extract_products: staged {len(rows)} rows, last_ts -> {max_ts}")

if __name__ == "__main__":
    main()
""",

"etl/extract_order_items.py": """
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

        oltp.execute(\"\"\"
            SELECT oi.id, oi.order_id, oi.product_id, oi.qty, oi.price_cents, o.updated_at
            FROM order_item oi
            JOIN "order" o ON o.id = oi.order_id
            WHERE o.updated_at > %s
            ORDER BY o.updated_at, oi.id
            LIMIT %s
        \"\"\", (last_ts, LIMIT))
        rows = oltp.fetchall()
        if not rows:
            print("extract_order_items: no new rows")
            return

        dwh.execute("TRUNCATE stage.order_items")
        dwh.executemany(\"\"\"
            INSERT INTO stage.order_items(id, order_id, product_id, qty, price_cents, updated_at)
            VALUES (%s,%s,%s,%s,%s,%s)
        \"\"\", rows)

        max_ts = max(r[5] for r in rows)
        dwh.execute("UPDATE dm.etl_state SET last_ts=%s WHERE source_table='order_items'", (max_ts,))
        print(f"extract_order_items: staged {len(rows)} rows, last_ts -> {max_ts}")

if __name__ == "__main__":
    main()
""",

"etl/load_ods_products.py": """
#!/usr/bin/env python3
from etl.common import DWH_DSN, pg_conn

def main():
    with pg_conn(DWH_DSN) as conn:
        cur = conn.cursor()
        cur.execute(\"\"\"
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
        \"\"\")
        print(f"load_ods_products: upsert rows={cur.rowcount if cur.rowcount!=-1 else 'n/a'}")

if __name__ == "__main__":
    main()
""",

"etl/load_ods_items.py": """
#!/usr/bin/env python3
from etl.common import DWH_DSN, pg_conn

def main():
    with pg_conn(DWH_DSN) as conn:
        cur = conn.cursor()
        cur.execute(\"\"\"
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
        \"\"\")
        print(f"load_ods_items: upsert rows={cur.rowcount if cur.rowcount!=-1 else 'n/a'}")

if __name__ == "__main__":
    main()
""",

"etl/build_star.py": """
#!/usr/bin/env python3
from etl.common import DWH_DSN, pg_conn

def main():
    with pg_conn(DWH_DSN) as conn:
        cur = conn.cursor()
        # dim_date
        cur.execute(\"\"\"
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
        \"\"\")
        # dim_product (Type 1)
        cur.execute(\"\"\"
          INSERT INTO dm_star.dim_product(product_id, sku, name, brand, category)
          SELECT id, sku, name, brand, category
          FROM ods.products
          ON CONFLICT (product_id) DO UPDATE
          SET sku = EXCLUDED.sku, name = EXCLUDED.name,
              brand = EXCLUDED.brand, category = EXCLUDED.category
        \"\"\")
        # fact at order_item grain
        cur.execute(\"\"\"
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
        \"\"\")
        print("build_star: done")

if __name__ == "__main__":
    main()
""",

"etl/build_snowflake.py": """
#!/usr/bin/env python3
from etl.common import DWH_DSN, pg_conn

def main():
    with pg_conn(DWH_DSN) as conn:
        cur = conn.cursor()
        # brand/category dims
        cur.execute(\"\"\"
          INSERT INTO dm_snowflake.dim_brand(brand)
          SELECT DISTINCT brand FROM ods.products WHERE brand IS NOT NULL
          ON CONFLICT (brand) DO NOTHING
        \"\"\")
        cur.execute(\"\"\"
          INSERT INTO dm_snowflake.dim_category(category)
          SELECT DISTINCT category FROM ods.products WHERE category IS NOT NULL
          ON CONFLICT (category) DO NOTHING
        \"\"\")
        # product
        cur.execute(\"\"\"
          INSERT INTO dm_snowflake.dim_product(product_id, sku, name, brand_sk, category_sk)
          SELECT p.id, p.sku, p.name, b.sk, c.sk
          FROM ods.products p
          LEFT JOIN dm_snowflake.dim_brand b ON b.brand = p.brand
          LEFT JOIN dm_snowflake.dim_category c ON c.category = p.category
          ON CONFLICT (product_id) DO UPDATE
          SET sku = EXCLUDED.sku, name = EXCLUDED.name,
              brand_sk = EXCLUDED.brand_sk, category_sk = EXCLUDED.category_sk
        \"\"\")
        # fact
        cur.execute(\"\"\"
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
        \"\"\")
        print("build_snowflake: done")

if __name__ == "__main__":
    main()
""",
}

# write files
for rel, content in files.items():
    dest = ROOT / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(textwrap.dedent(content).lstrip())
    print("Wrote", dest)

# ensure packages
for pkg in ["etl", "scripts"]:
    init = ROOT / pkg / "__init__.py"
    if not init.exists():
        init.write_text("")
        print("Created", init)

print("\nAll files created. Next steps:")
print("1) Apply SQL (migration + DDL).")
print("2) Run extract/load/build scripts as in the instructions.")
