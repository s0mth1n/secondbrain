#!/usr/bin/env python3
"""
execution/heat.py
Access-heat telemetry for the secondbrain vault.

WHY THIS EXISTS
---------------
MemoryOS (BAI-LAB/Tencent AI Lab, arXiv:2506.06326) manages mid-term memory by
"heat": frequently revisited segments are promoted, cold segments are archived.
The vault had no usage signal at all, so a note nobody ever retrieves and a
note retrieved daily were indistinguishable. `sb search --log-access` logs the hits it
returns (explicit opt-in; query text is not stored), and this tool reads that log:

  HOT  - institutional notes retrieved most often in the window. Heavy use is
         evidence the note is load-bearing; keep it verified and fresh.
  COLD - active institutional notes with zero logged returns in the window,
         oldest first. Candidates for re-verification, consolidation, or
         marking stale_after sooner -- NOT automatic deletion.

USAGE
-----
  heat.py [--vault VAULT_DIR] [--days 30] [--limit 10] [--json]
"""

import argparse
import json
import os
import sqlite3
import sys
import time
from pathlib import Path

_script_dir = Path(__file__).resolve().parent
_repo_root = _script_dir.parent
_default_vault = _repo_root if (_repo_root / "INDEX.md").exists() else Path.home() / "secondbrain"
VAULT_DIR = str(Path(os.environ.get("SECOND_BRAIN_DIR") or _default_vault))

ACCESS_LOG_SCHEMA = """
CREATE TABLE IF NOT EXISTS access_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    path TEXT NOT NULL,
    query TEXT,
    ts REAL NOT NULL
)
"""


def ensure_access_log(conn: sqlite3.Connection) -> None:
    conn.execute(ACCESS_LOG_SCHEMA)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_access_log_path_ts ON access_log(path, ts)"
    )


def report(db_path: str, days: int, limit: int):
    since = time.time() - days * 86400
    if days < 1 or limit < 1:
        raise ValueError("days and limit must be positive")
    conn = sqlite3.connect(Path(db_path).resolve().as_uri() + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    has_log = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='access_log'").fetchone()
    if not has_log:
        conn.close()
        return 0, [], []

    total_searches = conn.execute(
        "SELECT COUNT(DISTINCT ts) FROM access_log WHERE ts >= ?", (since,)
    ).fetchone()[0]

    hot = conn.execute(
        """
        SELECT l.path, COUNT(*) AS hits, MAX(l.ts) AS last_seen, n.title, n.truth_state
        FROM access_log l JOIN nodes n ON n.path = l.path
        WHERE l.ts >= ? AND n.plane = 'institutional'
        GROUP BY l.path
        ORDER BY hits DESC, last_seen DESC
        LIMIT ?
        """,
        (since, limit),
    ).fetchall()

    cold = conn.execute(
        """
        SELECT n.path, n.title, n.mtime
        FROM nodes n
        WHERE n.plane = 'institutional'
          AND n.path NOT LIKE '%/README.md'
          AND COALESCE(n.truth_state, 'active') != 'superseded'
          AND n.path NOT IN (SELECT DISTINCT path FROM access_log WHERE ts >= ?)
        ORDER BY n.mtime ASC
        LIMIT ?
        """,
        (since, limit),
    ).fetchall()

    conn.close()
    return total_searches, [dict(r) for r in hot], [dict(r) for r in cold]


def fmt_age(ts: float) -> str:
    days = max(0, int((time.time() - ts) / 86400))
    return f"{days}d ago"


def main():
    parser = argparse.ArgumentParser(
        description="Access-heat report: hot (frequently retrieved) and cold "
                    "(never retrieved) institutional notes."
    )
    parser.add_argument("--vault", default=VAULT_DIR, help="Vault root directory")
    parser.add_argument("--days", type=int, default=30, help="Lookback window in days")
    parser.add_argument("--limit", type=int, default=10, help="Rows per section")
    parser.add_argument("--json", action="store_true", help="Machine-readable output")
    args = parser.parse_args()

    db_path = os.path.join(args.vault, ".secondbrain", "vault.fts5.db")
    if not os.path.isfile(db_path):
        print("graph database missing; run build-fts.sh --rebuild", file=sys.stderr)
        sys.exit(1)

    total, hot, cold = report(db_path, args.days, args.limit)

    if args.json:
        print(json.dumps({
            "window_days": args.days,
            "searches_in_window": total,
            "hot": hot,
            "cold": cold,
        }, indent=2))
        return

    print(f"Access heat (last {args.days} day(s), {total} search(es) logged)")
    print("")
    print("HOT - most retrieved institutional notes:")
    if hot:
        for row in hot:
            flag = " [SUPERSEDED]" if (row["truth_state"] or "") == "superseded" else ""
            print(f"  {row['hits']:>4}x  {row['title']}  ({row['path']}){flag}")
    else:
        print("  (no logged returns - use sb search --log-access to opt in)")
    print("")
    print("COLD - active institutional notes never retrieved in window:")
    if cold:
        for row in cold:
            print(f"  {fmt_age(row['mtime']):>8}  {row['title']}  ({row['path']})")
    else:
        print("  (none)")
    print("")
    print("Logged returns are not evidence of reading or usefulness.")
    print("Cold means no logged returns, not unused; nothing is auto-deleted.")


if __name__ == "__main__":
    main()
