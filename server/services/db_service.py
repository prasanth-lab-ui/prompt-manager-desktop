import secrets

from server.database.db import get_db


def query_one(sql: str, params=()) -> dict | None:
    with get_db() as conn:
        row = conn.execute(sql, params).fetchone()
        return dict(row) if row else None


def query_all(sql: str, params=()) -> list[dict]:
    with get_db() as conn:
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]


def execute(sql: str, params=()) -> int:
    with get_db() as conn:
        cur = conn.execute(sql, params)
        return cur.lastrowid


def execute_many(sql: str, params_list) -> None:
    with get_db() as conn:
        conn.executemany(sql, params_list)


def generate_hash() -> str:
    return secrets.token_hex(4)
