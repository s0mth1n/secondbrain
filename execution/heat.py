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
import math
import os
import sqlite3
import sys
import time
from pathlib import Path

_script_dir = Path(__file__).resolve().parent
_repo_root = _script_dir.parent
_default_vault = _repo_root if (_repo_root / "INDEX.md").exists() else Path.home() / "secondbrain"
VAULT_DIR = str(Path(os.environ.get("SECOND_BRAIN_DIR") or _default_vault))

def report(db_path: str, days: int, limit: int):
    since = time.time() - days * 86400
    if days < 1 or limit < 1:
        raise ValueError("days and limit must be positive")
    conn = sqlite3.connect(Path(db_path).resolve().as_uri() + "?mode=ro", uri=True)
    try:
        # Totals, HOT and COLD rows describe one committed index/log snapshot.
        conn.execute("BEGIN")
        conn.row_factory = sqlite3.Row
        has_log = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='access_log'").fetchone()
        if not has_log:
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
              AND lower(n.path) != 'readme.md'
              AND lower(n.path) NOT LIKE '%/readme.md'
              AND COALESCE(n.truth_state, '') IN ('active', 'current', '')
              AND n.path NOT IN (
                  SELECT DISTINCT path FROM access_log WHERE ts >= ? AND path IS NOT NULL
              )
            ORDER BY n.mtime ASC, n.path ASC
            LIMIT ?
            """,
            (since, limit),
        ).fetchall()

        return total_searches, [dict(r) for r in hot], [dict(r) for r in cold]
    finally:
        conn.close()


def fmt_age(ts: float) -> str:
    if not isinstance(ts, (int, float)):
        return "age unknown"
    try:
        if not math.isfinite(ts):
            return "age unknown"
        days = max(0, int((time.time() - ts) / 86400))
    except (OverflowError, ValueError):
        return "age unknown"
    return f"{days}d ago"


def json_timestamp(value):
    """Unknown SQLite timestamp types become null only at the JSON boundary."""
    return value if isinstance(value, (int, float)) and math.isfinite(value) else None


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
            "hot": [dict(row, last_seen=json_timestamp(row['last_seen'])) for row in hot],
            "cold": [dict(row, mtime=json_timestamp(row['mtime'])) for row in cold],
        }, indent=2, allow_nan=False))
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
