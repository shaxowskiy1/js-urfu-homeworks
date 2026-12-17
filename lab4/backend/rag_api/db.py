import os
from pathlib import Path

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool


pool = ConnectionPool(
    os.environ["DATABASE_URL"],
    min_size=1,
    max_size=8,
    kwargs={"row_factory": dict_row},
    open=False,
)


def init_db() -> None:
    schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    with pool.connection() as conn:
        conn.execute(schema, prepare=False)
