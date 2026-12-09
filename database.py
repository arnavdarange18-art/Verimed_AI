import os
import sqlite3
from contextlib import closing, contextmanager

DB_FILE = "verimed.db"


def uses_postgres():
    return bool(os.environ.get("DATABASE_URL"))


@contextmanager
def cursor(*, named=False):
    """Commit successful work and roll back failures on either database."""
    if uses_postgres():
        import psycopg
        from psycopg.rows import dict_row, tuple_row

        with psycopg.connect(
            os.environ["DATABASE_URL"],
            connect_timeout=10,
            row_factory=dict_row if named else tuple_row,
            prepare_threshold=None,
        ) as connection, connection.cursor() as db_cursor:
            yield lambda sql, params=(): db_cursor.execute(sql.replace("?", "%s"), params)
    else:
        with closing(sqlite3.connect(DB_FILE)) as connection, connection:
            connection.row_factory = sqlite3.Row if named else None
            yield connection.execute
