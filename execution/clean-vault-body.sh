#!/usr/bin/env bash
# execution/clean-vault.sh
# Automated Second Brain maintenance: deduplication, ghost file purge, and FTS auto-healing.
# Usage: clean-vault.sh [--dry-run]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
VAULT_DIR="${SECOND_BRAIN_DIR:-${REPO_ROOT}}"
DRY_RUN=false

if [[ "${1:-}" == "--dry-run" ]]; then
    DRY_RUN=true
fi

echo "=== Running Automated Vault Hygiene & Deduplication ==="

python3 - "$VAULT_DIR" "$DRY_RUN" "$SCRIPT_DIR" <<'PYEOF'
import sys, os, glob, hashlib, sqlite3
from collections import defaultdict

vault_dir, dry_run_str, script_dir = sys.argv[1:4]
sys.path.insert(0, script_dir)
import indexer
# Compare case-insensitively. The shell passes the literal string "true"
# (lowercase), so a `== "True"` test never matched and `--dry-run` ran every
# destructive step anyway: it deleted 0-byte ghost files and rewrote duplicate
# project capsules into symlinks. `--dry-run` is the ONLY preview this tool
# offers for a step that deletes files, so it must be trustworthy.
#
# Anything that is not an explicit truthy token is treated as a dry run, so an
# unexpected value fails safe rather than destructive.
dry_run = dry_run_str.strip().lower() in ("true", "1", "yes", "on")

def run_hygiene(conn):
    global cleanup_started
    # Preflight index-source inspection before canonical hygiene mutations. This
    # does not lock files against later changes or make dedup/purge transactional.
    db_path = os.path.join(vault_dir, ".secondbrain", "vault.fts5.db")
    if os.path.isfile(db_path):
        preflight_map = indexer.build_slug_map(vault_dir)
        for source in indexer.iter_indexed_markdown_files(vault_dir):
            raw = indexer.read_index_text(source, 500_000)
            indexer.parse_note_metadata(raw, os.path.relpath(source, vault_dir), preflight_map)

    cleanup_started = True
    # 1. Deduplicate identical files in context/projects/
    projects_dir = os.path.join(vault_dir, "context", "projects")
    hashes = defaultdict(list)

    if os.path.isdir(projects_dir):
        for f in os.listdir(projects_dir):
            fpath = os.path.join(projects_dir, f)
            if os.path.islink(fpath) or not os.path.isfile(fpath):
                continue
            try:
                with open(fpath, 'rb') as fp:
                    h = hashlib.sha256(fp.read()).hexdigest()
                hashes[h].append(f)
            except OSError:
                pass

        for h, flist in hashes.items():
            if len(flist) > 1:
                flist.sort(key=lambda x: (len(x), x))
                canonical = flist[0]
                for dup in flist[1:]:
                    dup_path = os.path.join(projects_dir, dup)
                    tag = "CLEAN" if not dry_run else "DRY-RUN"
                    print(f"[{tag}] Found duplicate project file: {dup} == {canonical}")
                    if not dry_run:
                        os.remove(dup_path)
                        os.symlink(canonical, dup_path)
                        print(f"        -> Replaced {dup} with symlink to {canonical}")
                    else:
                        print(f"        -> WOULD replace {dup} with a symlink to {canonical}")
                        print(f"        -> Replaced {dup} with symlink to {canonical}")

    # 2. Purge dead empty files (except .gitkeep)
    for root, dirs, files in os.walk(vault_dir):
        # Internal state and SQLite sidecars are live infrastructure, not
        # ghost notes. Never unlink them, even when momentarily zero bytes.
        dirs[:] = [d for d in dirs if d not in {'.git', '.venv', '.secondbrain'}]
        # Retain the older broader substring exclusion too. Narrowing it
        # would expand deletion into .github/.gitlab/x.venv/my.git.dir.
        if any(marker in root for marker in ('.git', '.venv')):
            continue
        for f in files:
            if f == ".gitkeep":
                continue
            fpath = os.path.join(root, f)
            if os.path.islink(fpath):
                continue
            try:
                if os.path.getsize(fpath) == 0:
                    rel = os.path.relpath(fpath, vault_dir)
                    if not dry_run:
                        print(f"[CLEAN] Removing 0-byte ghost file: {rel}")
                        os.remove(fpath)
                    else:
                        print(f"[DRY-RUN] WOULD remove 0-byte ghost file: {rel}")
            except OSError:
                pass

    # 3. FTS Auto-Healing: Index newly added markdown files and purge deleted notes
    db_path = os.path.join(vault_dir, ".secondbrain", "vault.fts5.db")
    if os.path.isfile(db_path):
        try:
            indexed_paths = set(r[0] for r in conn.execute("SELECT path FROM vault").fetchall())
            db_mtimes = dict(conn.execute("SELECT path, mtime FROM nodes").fetchall())

            # Detect deleted notes
            deleted_paths = [p for p in indexed_paths if not os.path.isfile(os.path.join(vault_dir, p))]
            if deleted_paths:
                print(f"[AUTO-HEAL] Found {len(deleted_paths)} deleted note(s) still in index:")
                for rel in deleted_paths:
                    print(f"  - Purging from index: {rel}")
                    if not dry_run:
                        indexer.delete_note(conn, rel)

            # Detect missing notes and modified notes across all vault memory planes
            missing_from_fts = []
            modified_notes = []
            slug_map = indexer.build_slug_map(vault_dir) if not dry_run else {}

            # Use the indexer's own walker instead of a second hardcoded directory
            # list. The previous inline list was ["brain", "context", "directives",
            # "skills", "areas"] + vault-root .md, which silently excluded notes/,
            # design/, raw/, relay/, docs/ and execution/. Consequence:
            # notes/2026-09-26-elint-fabricated-numbers-audit.md was committed to git
            # but absent from the FTS index, so it was unsearchable via `sb search`
            # and no auto-heal run would ever pick it up.
            #
            # indexer.iter_indexed_markdown_files() is the single definition of what
            # belongs in the index, so the two can no longer drift.
            target_paths = list(indexer.iter_indexed_markdown_files(vault_dir))

            for fpath in target_paths:
                rel_path = os.path.relpath(fpath, vault_dir)
                if rel_path not in indexed_paths:
                    missing_from_fts.append((fpath, rel_path))
                else:
                    try:
                        disk_mtime = os.path.getmtime(fpath)
                        cached_mtime = db_mtimes.get(rel_path, 0.0)
                        if disk_mtime > cached_mtime + 0.001:
                            modified_notes.append((fpath, rel_path))
                    except OSError:
                        pass

            if missing_from_fts:
                print(f"[AUTO-HEAL] Found {len(missing_from_fts)} note(s) missing from FTS5 index:")
                for fpath, rel in missing_from_fts:
                    print(f"  + Indexing missing: {rel}")


            if modified_notes:
                print(f"[AUTO-HEAL] Found {len(modified_notes)} modified note(s) with outdated index/graph:")
                for fpath, rel in modified_notes:
                    print(f"  ~ Re-indexing modified: {rel}")


            if not dry_run:
                # Alias changes can affect sources with unchanged bytes/mtime.
                # Refresh every current source under this healing transaction.
                for fpath in target_paths:
                    indexer.upsert_note(conn, fpath, vault_dir, slug_map)
                print("[OK] Vault-wide index healing completed; concurrent filesystem changes remain unverified.")
            elif not deleted_paths and not missing_from_fts and not modified_notes:
                print("[DRY-RUN] No note mtime/path differences found; alias freshness is not verified.")

            if not dry_run:
                conn.commit()

                # Reclaim free pages. Nothing in this repo ever ran VACUUM, so the
                # file grew monotonically as notes were upserted and deleted: 25 free
                # pages / 102 KB had accumulated by 2026-09-30. Cheap (the DB is ~3MB)
                # and keeps the derived index from bloating without bound.
                free_pages = conn.execute("PRAGMA freelist_count").fetchone()[0]
                if free_pages:
                    conn.isolation_level = None
                    conn.execute("VACUUM")
                    print(f"[MAINTENANCE] Reclaimed {free_pages} free page(s) via VACUUM.")
        finally:
            # Closing an unsuccessful healing transaction rolls it back.
            conn.close()

    # 4. INDEX.md completeness check
    index_file = os.path.join(vault_dir, "INDEX.md")
    if os.path.isfile(index_file):
        with open(index_file, "r", encoding="utf-8") as ifp:
            index_text = ifp.read()
        missing_from_index = []
        for cat in ["decisions", "lessons", "references", "notes", "ideas"]:
            cat_dir = os.path.join(vault_dir, "brain", cat)
            if not os.path.isdir(cat_dir):
                continue
            for f in os.listdir(cat_dir):
                if f.endswith(".md") and f.lower() != "readme.md":
                    slug = f[:-3]
                    if slug not in index_text:
                        missing_from_index.append(os.path.join("brain", cat, f))
        if missing_from_index:
            print(f"[WARN] Found {len(missing_from_index)} note(s) missing from INDEX.md:")
            for rel in missing_from_index[:10]:
                print(f"  - {rel}")
            if len(missing_from_index) > 10:
                print(f"  ... and {len(missing_from_index) - 10} more")
        else:
            print("[OK] INDEX.md is fully synchronized with brain/ knowledge base.")

conn = None
cleanup_started = False
try:
    db_path = os.path.join(vault_dir, ".secondbrain", "vault.fts5.db")
    if os.path.isfile(db_path):
        conn = sqlite3.connect(db_path, timeout=5)
        # Get the required database access and schema before canonical cleanup.
        # Keep the write reservation through index healing, not check-and-close.
        conn.execute("BEGIN" if dry_run else "BEGIN IMMEDIATE")
        conn.execute("SELECT path FROM vault LIMIT 0")
        conn.execute("SELECT path, mtime FROM nodes LIMIT 0")
    run_hygiene(conn)
except indexer.IndexReadError as exc:
    print(f'[ERROR] Hygiene index inspection failed: {exc}', file=sys.stderr)
    print('Hygiene stopped. Preflight errors precede cleanup; later failures may leave canonical cleanup changes, but uncommitted index healing is rolled back.', file=sys.stderr)
    sys.exit(3)
except sqlite3.Error as exc:
    print(f'[ERROR] Hygiene database operation failed: {exc}', file=sys.stderr)
    if cleanup_started:
        print('Hygiene stopped after cleanup started. Canonical cleanup changes or already committed index healing may remain.', file=sys.stderr)
    else:
        print('Hygiene stopped before canonical cleanup. No cleanup changes attempted.', file=sys.stderr)
    sys.exit(3)
finally:
    if conn is not None:
        conn.close()

PYEOF

# 4. Roadmap folding
if [[ -f "${VAULT_DIR}/execution/fold.py" && -d "${VAULT_DIR}/.work" && "$DRY_RUN" == false ]]; then
    if python3 "${VAULT_DIR}/execution/fold.py"; then
        echo "[OK] Roadmap folding completed."
    else
        status=$?
        echo "[FAIL] Roadmap folding failed (exit ${status}); earlier hygiene changes may remain." >&2
        exit "$status"
    fi
fi

# 5. Boot catalog compilation
if [[ -f "${VAULT_DIR}/execution/compile-index.py" && "$DRY_RUN" == false ]]; then
    if python3 "${VAULT_DIR}/execution/compile-index.py"; then
        echo "[OK] BOOT_INDEX.md regenerated."
    else
        status=$?
        echo "[FAIL] Boot catalog compilation failed (exit ${status}); earlier hygiene changes may remain." >&2
        exit "$status"
    fi
fi

echo "[OK] Vault hygiene completed."
