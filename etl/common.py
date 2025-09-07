import os
import psycopg
from contextlib import contextmanager

OLTP_DSN = os.getenv("OLTP_DSN", "postgresql://app:app@localhost:5433/app")
DWH_DSN = os.getenv("DWH_DSN",  "postgresql://dwh:dwh@localhost:5434/dwh")


@contextmanager
def pg_conn(dsn):
    # psycopg v3: commit на выходе из контекста, если не было исключений
    with psycopg.connect(dsn) as conn:
        yield conn
