"""
Claim history backed by PostgreSQL in deployment or SQLite locally.
"""

from database import cursor
import json
from datetime import datetime


def init_db():
    with cursor() as execute:
        execute("""
            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                claim_text TEXT NOT NULL,
                verdict TEXT NOT NULL,
                confidence INTEGER,
                explanation TEXT,
                sources TEXT,
                entities TEXT,
                timestamp TEXT NOT NULL
            )
        """)


def save_result(claim_text: str, result: dict):
    with cursor() as execute:
        execute(
            """INSERT INTO history
               (claim_text, verdict, confidence, explanation, sources, entities, timestamp)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                claim_text,
                result.get("verdict", "Unknown"),
                result.get("confidence", 0),
                result.get("explanation", ""),
                json.dumps(result.get("sources", [])),
                json.dumps([e["text"] for e in result.get("entities", [])]),
                datetime.now().isoformat(timespec="seconds"),
            ),
        )


def get_history(limit: int = 50) -> list[dict]:
    with cursor(named=True) as execute:
        rows = [dict(row) for row in execute(
            "SELECT * FROM history ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()]
    return rows


def get_trending_verdicts(limit: int = 5) -> list[dict]:
    """Most frequently checked claims (approximate, groups by exact text match)."""
    with cursor(named=True) as execute:
        rows = [dict(row) for row in execute("""
            SELECT claim_text, verdict, check_count, last_checked
            FROM (
                SELECT claim_text, verdict,
                       COUNT(*) OVER (PARTITION BY claim_text) AS check_count,
                       MAX(timestamp) OVER (PARTITION BY claim_text) AS last_checked,
                       ROW_NUMBER() OVER (PARTITION BY claim_text ORDER BY id DESC) AS claim_rank
                FROM history
            ) AS ranked
            WHERE claim_rank = 1
            ORDER BY check_count DESC, last_checked DESC, claim_text
            LIMIT ?
        """, (limit,)).fetchall()]
    return rows


def get_stats() -> dict:
    with cursor() as execute:
        total = execute("SELECT COUNT(*) FROM history").fetchone()[0]
        by_verdict = dict(execute("SELECT verdict, COUNT(*) FROM history GROUP BY verdict").fetchall())
    return {"total_checked": total, "by_verdict": by_verdict}
