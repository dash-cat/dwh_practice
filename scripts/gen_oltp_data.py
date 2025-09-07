#!/usr/bin/env python3
import random
from etl.common import OLTP_DSN, pg_conn


def random_order(cur):
    cur.execute("SELECT id FROM customer ORDER BY random() LIMIT 1")
    customer_id = cur.fetchone()[0]
    cur.execute("SELECT id, price_cents FROM product ORDER BY random() LIMIT 2")
    prods = cur.fetchall()
    qty1 = random.randint(1, 3)
    qty2 = random.randint(1, 2)
    total = prods[0][1]*qty1 + prods[1][1]*qty2

    cur.execute("""
      INSERT INTO "order"(customer_id, status, total_cents, idempotency_key)
      VALUES (%s,'NEW',%s, md5(random()::text || now()::text))
      RETURNING id
    """, (customer_id, total))
    order_id = cur.fetchone()[0]

    cur.execute("INSERT INTO order_item(order_id, product_id, qty, price_cents) VALUES (%s,%s,%s,%s)",
                (order_id, prods[0][0], qty1, prods[0][1]))
    cur.execute("INSERT INTO order_item(order_id, product_id, qty, price_cents) VALUES (%s,%s,%s,%s)",
                (order_id, prods[1][0], qty2, prods[1][1]))

    if random.random() < 0.7:
        cur.execute('UPDATE "order" SET status=%s WHERE id=%s', ('PAID', order_id))


def random_customer_change(cur):
    if random.random() < 0.3:
        cur.execute("SELECT id FROM customer ORDER BY random() LIMIT 1")
        cid = cur.fetchone()[0]
        from random import randint
        new_addr = f"Street {randint(1,200)}, City"
        cur.execute("UPDATE customer SET address=%s WHERE id=%s", (new_addr, cid))


def main():
    with pg_conn(OLTP_DSN) as conn:
        cur = conn.cursor()
        for _ in range(10):
            random_order(cur)
            random_customer_change(cur)
        print("Generated 10 orders + random customer updates.")


if __name__ == "__main__":
    main()
