#!/usr/bin/env bash
# Search secondbrain using SQLite FTS5 with weighted BM25 scoring, graph multi-hop expansion, and memory plane separation.
# Default search is curated: generated catalogs, README templates, raw intake, and docs are excluded.
# Usage: search-fts.sh <query> | --query <literal-query> [--limit N] [--hops N] [--format text|json|paths] [--plane institutional|procedural|working|all] [--type decision|lesson|note|idea|reference] [--tag <tag>]
#        [--include-generated] [--include-readmes] [--include-raw] [--include-docs] [--include-relay]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
VAULT_DIR="${SECOND_BRAIN_DIR:-${REPO_ROOT}}"
VAULT_PATH="${VAULT_DIR}/brain"

if [[ -f "${VAULT_DIR}/.secondbrain/vault.fts5.db" ]]; then
    FTS_DB="${VAULT_DIR}/.secondbrain/vault.fts5.db"
elif [[ -f "${VAULT_PATH}/.secondbrain/vault.fts5.db" ]]; then
    FTS_DB="${VAULT_PATH}/.secondbrain/vault.fts5.db"
else
    FTS_DB="${VAULT_DIR}/.secondbrain/vault.fts5.db"
fi

LIMIT=10
HOPS=0
FORMAT="text"
QUERY=""
TYPE_FILTER=""
TAG_FILTER=""
STATUS_FILTER=""
PLANE_FILTER=""
INCLUDE_GENERATED=false
INCLUDE_READMES=false
INCLUDE_RAW=false
INCLUDE_DOCS=false
INCLUDE_RELAY=false
NO_TEMPORAL=true
NO_LOG=true
STRICT=false
# Optional JSON integrity field for automatic recall; default output is unchanged.
SOURCE_FINGERPRINT=false

while [[ $# -gt 0 ]]; do
    case "$1" in
        --query)
            [[ $# -ge 2 ]] || { echo "Error: --query requires one value" >&2; exit 2; }
            QUERY="$2"; shift 2 ;;
        --source-fingerprint) SOURCE_FINGERPRINT=true; shift ;;
        --strict) STRICT=true; shift ;;
        --limit)
            [[ $# -ge 2 ]] || { echo "Error: --limit requires one value" >&2; exit 2; }
            LIMIT="$2"; shift 2 ;;
        --hops)
            [[ $# -ge 2 ]] || { echo "Error: --hops requires one value" >&2; exit 2; }
            HOPS="$2"; shift 2 ;;
        --format) FORMAT="$2"; shift 2 ;;
        --type)   TYPE_FILTER="$2"; shift 2 ;;
        --tag)    TAG_FILTER="$2"; shift 2 ;;
        --status) STATUS_FILTER="$2"; shift 2 ;;
        --plane)  PLANE_FILTER="$2"; shift 2 ;;
        --vault)  VAULT_DIR="$2"; VAULT_PATH="${VAULT_DIR}/brain"; FTS_DB="${VAULT_DIR}/.secondbrain/vault.fts5.db"; shift 2 ;;
        --include-generated) INCLUDE_GENERATED=true; shift ;;
        --include-readmes) INCLUDE_READMES=true; shift ;;
        --include-raw) INCLUDE_RAW=true; shift ;;
        --include-docs) INCLUDE_DOCS=true; shift ;;
        --include-relay) INCLUDE_RELAY=true; shift ;;
        --temporal) NO_TEMPORAL=false; shift ;;
        --log-access) NO_LOG=false; shift ;;
        --no-temporal) NO_TEMPORAL=true; shift ;;
        --no-log) NO_LOG=true; shift ;;
        --help)   echo "Usage: $0 <query> | --query <literal-query> [--limit N] [--hops N] [--format text|json|paths] [--plane institutional|procedural|working|all] [--type <type>] [--tag <tag>] [--status active|superseded|deprecated|all] [--include-generated] [--include-readmes] [--include-raw] [--include-docs] [--include-relay] [--temporal] [--log-access] [--no-temporal] [--no-log] [--strict]"; exit 0 ;;
        *)        QUERY="${QUERY:+$QUERY }$1"; shift ;;
    esac
done

# Validate before readiness inspection or an automatic derived-index rebuild.
# Keep Python integer spellings accepted by the existing query path.
python3 - "$LIMIT" <<'PYLIMIT'
import sys
try:
    value = int(sys.argv[1])
    if value < 0 or value > 9223372036854775807:
        raise ValueError
except ValueError:
    print("Error: --limit must be a nonnegative SQLite-sized integer", file=sys.stderr)
    raise SystemExit(2)
PYLIMIT

# Match the existing query path: empty means zero, any Python integer is valid.
# Validate before readiness can create or rebuild a derived index.
python3 - "$HOPS" <<'PYHOPS'
import sys
try:
    int(sys.argv[1]) if sys.argv[1] else 0
except ValueError:
    print("Error: --hops must be an integer", file=sys.stderr)
    raise SystemExit(2)
PYHOPS

case "$STATUS_FILTER" in
    ""|active|superseded|deprecated|all) ;;
    *) echo "Error: status must be active, superseded, deprecated or all" >&2; exit 2 ;;
esac
[[ -z "$QUERY" ]] && { echo "Error: no query provided" >&2; exit 1; }
# A failed first rebuild can leave a valid SQLite file with no derived tables.
# File existence alone is not readiness. Read-only inspection must not create
# a missing DB or turn corruption/permissions into an excuse to replace it.
needs_build=false
if [[ ! -e "$FTS_DB" ]]; then
    needs_build=true
elif python3 - "$FTS_DB" <<'PYEOF'
import sqlite3
import sys
from pathlib import Path
try:
    with sqlite3.connect(Path(sys.argv[1]).resolve().as_uri() + '?mode=ro', uri=True) as conn:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {'vault', 'nodes', 'edges'} <= tables:
            raise SystemExit(10)
except sqlite3.Error as exc:
    print(f"Search index readiness check failed: {exc}", file=sys.stderr)
    raise SystemExit(3)
PYEOF
then
    :
else
    status=$?
    if [[ "$status" == 10 ]]; then
        needs_build=true
    else
        exit "$status"
    fi
fi
if [[ "$needs_build" == true ]]; then
    echo "Index missing or uninitialized at $FTS_DB. Building now..." >&2
    "${SCRIPT_DIR}/build-fts.sh" --rebuild "$VAULT_DIR" >&2
fi

python3 - "$FTS_DB" "$QUERY" "$LIMIT" "$FORMAT" "$TYPE_FILTER" "$TAG_FILTER" "$STATUS_FILTER" "$PLANE_FILTER" "$HOPS" "$INCLUDE_GENERATED" "$INCLUDE_READMES" "$INCLUDE_RAW" "$INCLUDE_DOCS" "$INCLUDE_RELAY" "$NO_TEMPORAL" "$NO_LOG" "$STRICT" "$SOURCE_FINGERPRINT" <<'PYEOF'
import sys, sqlite3, json, datetime, time, re, hashlib
from pathlib import Path

db_path, query, limit, fmt, type_filter, tag_filter, status_filter, plane_filter, hops_str, include_generated, include_readmes, include_raw, include_docs, include_relay, no_temporal, no_log, strict = sys.argv[1:18]
limit = int(limit)
hops = int(hops_str) if hops_str else 0
include_generated = include_generated == "true"
include_readmes = include_readmes == "true"
include_raw = include_raw == "true"
include_docs = include_docs == "true"
include_relay = include_relay == "true"
no_temporal = no_temporal == "true"
no_log = no_log == "true"
strict = strict == "true"
source_fingerprint = sys.argv[18] == "true"
now_epoch = time.time()

# Experimental opt-in temporal heuristic, NOT bi-temporal fact tracking:
# BM25 alone cannot tell a note written yesterday from one written two years
# ago. Apply a gentle recency boost (half-life ~180 days on file mtime) and a
# hard halving for notes past their stale_after date. --no-temporal restores
# pure BM25 ordering (the default). Constants are not quality-benchmarked.
# File mtime measures editing, not truth or fact validity.
RECENCY_WEIGHT = 0.25
RECENCY_HALF_LIFE_DAYS = 180.0
STALE_PENALTY = 0.5


def temporal_adjust(base, stale_after_val, mtime_val):
    if no_temporal:
        return abs(float(base or 0.0))
    effective = abs(float(base or 0.0))
    if mtime_val:
        age_days = max(0.0, (now_epoch - float(mtime_val)) / 86400.0)
        effective *= 1.0 + RECENCY_WEIGHT * (0.5 ** (age_days / RECENCY_HALF_LIFE_DAYS))
    if stale_after_val and str(stale_after_val)[:10] < today:
        effective *= STALE_PENALTY
    return effective


def fetch_mtimes(conn, paths):
    if not paths:
        return {}
    placeholders = ",".join("?" for _ in paths)
    try:
        return {
            row[0]: row[1]
            for row in conn.execute(
                f"SELECT path, mtime FROM nodes WHERE path IN ({placeholders})",
                list(paths),
            )
        }
    except sqlite3.OperationalError:
        return {}
today = datetime.datetime.utcnow().strftime("%Y-%m-%d")
conn = sqlite3.connect(db_path)
conn.row_factory = sqlite3.Row
if source_fingerprint:
    # Candidate metadata and excerpt content must belong to one SQLite read
    # snapshot. Otherwise a concurrent upsert can pair old active state with
    # new deprecated text, whose hash would match the current source.
    conn.execute("BEGIN")

# Format query terms safely for FTS5 syntax
clean_terms = []
for term in query.split():
    term_clean = term.replace('"', '""')
    if any(c in term_clean for c in ['*', ':', '(', ')', 'NEAR', 'AND', 'OR', 'NOT']):
        clean_terms.append(f'"{term_clean}"')
    else:
        clean_terms.append(f'"{term_clean}"*')

fts_query = ' '.join(clean_terms) if clean_terms else f'"{query}"'

# Preserve tag substring matching while treating the operand as literal data.
def literal_like(value):
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


where_clauses = ["vault MATCH ?"]
params = [fts_query]

if type_filter:
    type_dir = type_filter
    if type_filter in ['decision', 'lesson', 'note', 'reference', 'idea']:
        type_dir = f"{type_filter}s"
    where_clauses.append("path LIKE ?")
    params.append(f"%brain/{type_dir}/%")

if tag_filter:
    where_clauses.append("tags LIKE ? ESCAPE '\\'")
    params.append(f"%{literal_like(tag_filter)}%")

if status_filter:
    if status_filter == 'active':
        where_clauses.append("COALESCE(truth_state, '') IN ('active', 'current', '')")
    elif status_filter in ('superseded', 'deprecated'):
        where_clauses.append("truth_state = ?")
        params.append(status_filter)

if plane_filter and plane_filter != 'all':
    where_clauses.append("plane = ?")
    params.append(plane_filter)

# Default retrieval is the curated knowledge surface. Generated files remain
# available through explicit include flags for index maintenance and archival
# exploration.
if not include_generated:
    where_clauses.append("path NOT IN ('INDEX.md', 'BOOT_INDEX.md')")
if not include_readmes:
    where_clauses.append("NOT (lower(path) = 'readme.md' OR lower(path) LIKE '%/readme.md')")
if not include_raw:
    where_clauses.append("path NOT LIKE 'raw/%'")
if not include_docs:
    where_clauses.append("path NOT LIKE 'docs/%'")
if not include_relay:
    where_clauses.append("path NOT LIKE 'relay/%'")

sql = f"""
    SELECT
        path,
        title,
        tags,
        truth_state,
        stale_after,
        plane,
        bm25(vault, 0.0, 10.0, 5.0, 0.0, 0.0, 0.0, 1.0) AS score,
        '' AS excerpt
    FROM vault
    WHERE {' AND '.join(where_clauses)}
    ORDER BY
        (CASE
            WHEN truth_state IN ('superseded', 'deprecated') AND '{status_filter}' != 'all' THEN 100
            WHEN plane = 'institutional' THEN 0
            WHEN plane = 'procedural' THEN 1
            ELSE 2
        END) ASC,
        score ASC,
        path ASC
    LIMIT ?
"""

try:
    rows = conn.execute(sql, (*params, limit)).fetchall()
except sqlite3.OperationalError:
    params[0] = f'"{query}"'
    try:
        rows = conn.execute(sql, (*params, limit)).fetchall()
    except sqlite3.OperationalError as e:
        print(f"Search error: {e}", file=sys.stderr)
        sys.exit(1)

# Tier 2: If strict query returned fewer than limit, relax to BM25-ranked OR query
strict_paths = {r["path"] for r in rows}
if not strict and len(rows) < limit and len(clean_terms) > 1:
    or_query = " OR ".join(clean_terms)
    where_clauses_or = list(where_clauses)
    params_or = list(params)
    params_or[0] = or_query

    if strict_paths:
        placeholders = ",".join("?" for _ in strict_paths)
        where_clauses_or.append(f"path NOT IN ({placeholders})")
        params_or.extend(strict_paths)

    # Relevance eligibility must precede the bounded shortlist, or weak
    # high-priority-plane rows can crowd out qualifying relaxed candidates.
    # Use the same strict-score floor retained by the final merge below.
    if strict_paths:
        strongest_strict = max((abs(float(r["score"])) for r in rows), default=0.0)
        relevance_floor = max(1e-3, strongest_strict * 0.05)
        where_clauses_or.append("abs(bm25(vault, 0.0, 10.0, 5.0, 0.0, 0.0, 0.0, 1.0)) >= ?")
        params_or.append(relevance_floor)

    sql_or = f"""
        SELECT
            path,
            title,
            tags,
            truth_state,
            stale_after,
            plane,
            bm25(vault, 0.0, 10.0, 5.0, 0.0, 0.0, 0.0, 1.0) AS score,
            '' AS excerpt
        FROM vault
        WHERE {' AND '.join(where_clauses_or)}
        ORDER BY
            (CASE
                WHEN truth_state IN ('superseded', 'deprecated') AND '{status_filter}' != 'all' THEN 100
                WHEN plane = 'institutional' THEN 0
                WHEN plane = 'procedural' THEN 1
                ELSE 2
            END) ASC,
            score ASC,
            path ASC
        LIMIT ?
    """
    try:
        # The public limit fits SQLite int64, but its relaxed shortlist
        # multiplier may not. Saturate the derived bound, never wrap/negate.
        or_rows = conn.execute(sql_or, (*params_or, min(limit * 3, 9223372036854775807))).fetchall()
        rows.extend(or_rows)
    except sqlite3.OperationalError as exc:
        # A failed tier is not an empty match set. Do not publish partial
        # strict-only results as though the complete search succeeded.
        print(f"Relaxed search failed: {exc}", file=sys.stderr)
        sys.exit(1)

# A strict query can be empty while its OR relaxation has useful candidates.
if not strict and not rows and len(clean_terms) > 1:
    fallback_query = '"%s"' % query.replace('"', '""')
    fallback_params = list(params)
    fallback_params[0] = fallback_query
    try:
        rows = conn.execute(sql, (*fallback_params, limit)).fetchall()
    except sqlite3.OperationalError:
        pass

# Merge strict and relaxed candidates once. Near-zero OR matches are useful
# for existence checks but are not relevance evidence.
all_rows = [dict(r) for r in rows]
if len(clean_terms) > 1 and strict_paths:
    strongest_strict = max((abs(float(r["score"])) for r in all_rows if r["path"] in strict_paths), default=0.0)
    relevance_floor = max(1e-3, strongest_strict * 0.05)
    all_rows = [
        r for r in all_rows
        if r["path"] in strict_paths or abs(float(r["score"])) >= relevance_floor
    ]


mtime_map = fetch_mtimes(conn, [r["path"] for r in all_rows])
for row in all_rows:
    row["stale"] = bool(row.get("stale_after") and str(row["stale_after"])[:10] < today)
    row["effective"] = temporal_adjust(row.get("score"), row.get("stale_after"), mtime_map.get(row["path"]))


def rank_key(row):
    plane = row.get("plane")
    truth = row.get("truth_state")
    return (
        100 if truth in ("superseded", "deprecated") and status_filter != "all"
        else 0 if plane == "institutional" else 1 if plane == "procedural" else 2,
        -row.get("effective", abs(float(row.get("score") or 0.0))),
        row.get("path", ""),
    )

# Deduplicate by path while retaining the best score.
deduped = {}
for row in all_rows:
    old = deduped.get(row["path"])
    if old is None or abs(float(row.get("score") or 0.0)) > abs(float(old.get("score") or 0.0)):
        deduped[row["path"]] = row
all_rows = sorted(deduped.values(), key=rank_key)[:limit]

# Convert merged candidates to mutable dictionaries
result_rows = []
for r in all_rows:
    d = dict(r)
    d["hop"] = 0
    d["via"] = None
    d["rel"] = None
    result_rows.append(d)

# Multi-Hop Decaying BFS Graph Expansion (inspired by TencentDB graph-search)
if hops > 0 and result_rows:
    SUPERNODES = {"INDEX.md", "BOOT_INDEX.md", "README.md", "context/projects.md"}
    seen_paths = {r["path"] for r in result_rows}
    seed_nodes = [r for r in result_rows if r["path"] not in SUPERNODES][:5]

    if seed_nodes:
        placeholders = ",".join("?" for _ in seed_nodes)
        seed_paths_list = [r["path"] for r in seed_nodes]
        seed_map = {r["path"]: r for r in seed_nodes}

        try:
            edge_query = f"""
                SELECT source_path, target_path, rel FROM edges
                WHERE source_path IN ({placeholders}) OR target_path IN ({placeholders})
            """
            edge_rows = conn.execute(edge_query, seed_paths_list * 2).fetchall()
        except sqlite3.OperationalError:
            edge_rows = []

        candidates = {}
        for s_p, t_p, rel in edge_rows:
            if s_p in seed_map:
                nb = t_p
                origin = seed_map[s_p]
            else:
                nb = s_p
                origin = seed_map[t_p]

            if nb in seen_paths or nb in SUPERNODES:
                continue

            seed_score = origin.get("effective") or (abs(origin["score"]) if origin["score"] != 0 else 1.0)
            nb_score = seed_score * 0.6

            if nb not in candidates or nb_score > candidates[nb]["score"]:
                candidates[nb] = {
                    "score": nb_score,
                    "via": origin["title"],
                    "rel": rel
                }

        if candidates:
            nb_paths = list(candidates.keys())
            graph_where = []
            graph_params = []
            if strict:
                # Explicit all-term selection applies to graph neighbors too.
                graph_where.append("vault MATCH ?")
                graph_params.append(fts_query)
            if type_filter:
                type_dir = type_filter
                if type_filter in ["decision", "lesson", "note", "reference", "idea"]:
                    type_dir = f"{type_filter}s"
                graph_where.append("path LIKE ?")
                graph_params.append(f"%brain/{type_dir}/%")
            if tag_filter:
                graph_where.append("tags LIKE ? ESCAPE '\\'")
                graph_params.append(f"%{literal_like(tag_filter)}%")
            if status_filter == "active":
                graph_where.append("COALESCE(truth_state, '') IN ('active', 'current', '')")
            elif status_filter in ("superseded", "deprecated"):
                graph_where.append("truth_state = ?")
                graph_params.append(status_filter)
            if plane_filter and plane_filter != "all":
                graph_where.append("plane = ?")
                graph_params.append(plane_filter)
            if not include_generated:
                graph_where.append("path NOT IN ('INDEX.md', 'BOOT_INDEX.md')")
            if not include_readmes:
                graph_where.append("NOT (lower(path) = 'readme.md' OR lower(path) LIKE '%/readme.md')")
            if not include_raw:
                graph_where.append("path NOT LIKE 'raw/%'")
            if not include_docs:
                graph_where.append("path NOT LIKE 'docs/%'")
            if not include_relay:
                graph_where.append("path NOT LIKE 'relay/%'")

            # Filter every candidate before the existing graph result cap.
            # Bind bounded chunks instead of exhausting SQLite variable limits.
            node_rows = []
            for offset in range(0, len(nb_paths), 400):
                chunk = nb_paths[offset:offset + 400]
                chunk_where = ["path IN ({})".format(','.join('?' for _ in chunk))] + graph_where
                chunk_params = chunk + graph_params
                node_rows.extend(conn.execute(f"""
                    SELECT path, title, tags, truth_state, stale_after, plane,
                           '' AS excerpt
                    FROM vault
                    WHERE {' AND '.join(chunk_where)}
                """, chunk_params).fetchall())

            graph_hits = []
            for node in node_rows:
                hit = dict(node)
                cand = candidates[hit["path"]]
                nb_stale = hit.get("stale_after") and str(hit["stale_after"])[:10] < today
                if nb_stale and not no_temporal:
                    cand["score"] *= STALE_PENALTY
                hit["score"] = cand["score"]
                hit["stale"] = bool(nb_stale)
                hit["hop"] = 1
                hit["via"] = cand["via"]
                hit["rel"] = cand["rel"]
                graph_hits.append(hit)

            graph_hits.sort(key=lambda x: x["score"], reverse=True)
            max_hops_to_add = max(3, limit // 2)
            result_rows.extend(graph_hits[:max_hops_to_add])

# Build delivered excerpts from prose, not the YAML header. Keep the persisted
# FTS index and candidate ranking unchanged so identifier/tag search still works.
# A temporary FTS table reuses SQLite's query-aware windows/highlights only for
# already-selected hits. It never persists notes, queries or a second index.
if result_rows:
    conn.execute("PRAGMA temp_store = MEMORY")
    conn.execute("CREATE VIRTUAL TABLE temp.prose_excerpt USING fts5(content)")
    paths = [r['path'] for r in result_rows]
    placeholders = ','.join('?' for _ in paths)
    content_by_path = dict(conn.execute(
        f"SELECT path, content FROM vault WHERE path IN ({placeholders})", paths))
    prose_query = ' OR '.join(clean_terms)
    for i, row in enumerate(result_rows, 1):
        raw = content_by_path.get(row['path']) or ''
        if source_fingerprint:
            row['source_fingerprint'] = hashlib.sha256(raw.encode('utf-8')).hexdigest()
        body = re.sub(r'\A---[ \t]*\r?\n.*?\r?\n---[ \t]*(?:\r?\n|$)',
                      '', raw, count=1, flags=re.DOTALL)
        # Only omit a leading heading that exactly repeats the returned title.
        # Other headings can themselves contain facts and must remain evidence.
        body = re.sub(r'\A\s*#{1,6}[ \t]+' + re.escape(row.get('title') or '')
                      + r'[ \t]*(?:\r?\n|$)', '', body, count=1).strip()
        conn.execute('INSERT INTO temp.prose_excerpt(rowid, content) VALUES (?, ?)', (i, body))
        try:
            snippet_row = conn.execute(
                "SELECT snippet(prose_excerpt, 0, '>>>', '<<<', '...', 25) "
                "FROM temp.prose_excerpt WHERE rowid=? AND prose_excerpt MATCH ?",
                (i, prose_query)).fetchone()
        except sqlite3.OperationalError:
            snippet_row = None
        row['excerpt'] = snippet_row[0] if snippet_row else ' '.join(body.split())[:240]
        conn.execute('DELETE FROM temp.prose_excerpt WHERE rowid=?', (i,))
    conn.execute('DROP TABLE temp.prose_excerpt')

# Explicit opt-in returned-hit telemetry; not evidence of actual use.
# Query text is deliberately NOT retained (query column is legacy-compatible).
# Logs only direct (hop-0) hits. Never let logging break a search.
if not no_log and result_rows:
    try:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS access_log ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, path TEXT NOT NULL, "
            "query TEXT, ts REAL NOT NULL)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_access_log_path_ts ON access_log(path, ts)"
        )
        for r in result_rows:
            if r.get("hop", 0) == 0:
                conn.execute(
                    "INSERT INTO access_log(path, query, ts) VALUES (?,?,?)",
                    (r["path"], None, now_epoch),
                )
        conn.commit()
    except (sqlite3.Error, OSError):
        pass

if fmt == "json":
    print(json.dumps(result_rows, indent=2))
elif fmt == "paths":
    for r in result_rows:
        print(r["path"])
else:
    if not result_rows:
        print(f"No results found for: {query}")
        sys.exit(0)
    for r in result_rows:
        flags = []
        if r['plane'] == 'institutional':
            flags.append('[BRAIN]')
        elif r['plane'] == 'procedural':
            flags.append('[SOP]')
        elif r['plane'] == 'working':
            flags.append('[RELAY]')

        if r.get('hop', 0) > 0:
            flags.append(f"[GRAPH-HOP-1 via {r['via']} ({r['rel']})]")

        if r['truth_state'] in ('superseded', 'deprecated'):
            flags.append('[' + r['truth_state'].upper() + ']')
        if r['stale_after'] and r['stale_after'][:10] < today:
            flags.append('[STALE]')
        flag_str = f" {' '.join(flags)}" if flags else ""
        print(f"[{r['title']}]{flag_str}")
        print(f"   path: {r['path']}")
        print(f"   excerpt: {r['excerpt']}")
        print()
    print(f"{len(result_rows)} result(s) for query: {query}")

conn.close()
PYEOF
