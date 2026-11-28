#!/usr/bin/env bash
# Audit frontmatter typed edges against the controlled predicate and provenance policy.
# Usage: audit-edges.sh [brain_path]

set -euo pipefail

VAULT_PATH="${1:-${HOME}/secondbrain/brain}"

# Controlled predicate vocabulary lives in execution/edge-vocab.txt (single
# source of truth, shared with add-edge.sh and migrate-edges.py).
EDGE_VOCAB="${EDGE_VOCAB:-${BASH_SOURCE[0]%/*}/edge-vocab.txt}"
if [[ -r "$EDGE_VOCAB" ]]; then
    export EDGE_VOCAB
else
    # Fallback: a vault copy predating edge-vocab.txt (test fixture, old
    # checkout) still audits, using the six original core predicates.
    export EDGE_VOCAB=""
fi

python3 - "$VAULT_PATH" <<'PYEOF'
import datetime
import os
import re
import sys
import stat
from pathlib import Path

vault = Path(sys.argv[1])
if not vault.is_dir():
    print(f"[ERROR] Edge audit incomplete: directory not found or not a directory: {vault}", file=sys.stderr)
    raise SystemExit(2)
_vocab_path = os.environ.get("EDGE_VOCAB") or ""
if _vocab_path and Path(_vocab_path).is_file():
    valid_predicates = {
        stripped
        for line in Path(_vocab_path).read_text().splitlines()
        for stripped in [line.split("#", 1)[0].strip()]
        if stripped
    }
else:
    valid_predicates = {
        "implements", "derived_from", "supersedes",
        "contradicts", "references", "related_to",
    }
issues = []
edges = []
edge_keys = set()
def markdown_paths(root):
    def refuse(error):
        print(f"[ERROR] Edge audit incomplete: cannot scan {error.filename}: {error}", file=sys.stderr)
        raise SystemExit(2)
    for directory, dirs, files in os.walk(root, onerror=refuse):
        for name in dirs + files:
            if name.endswith(".md"):
                yield Path(directory) / name


existing_targets = {
    path.stem
    for path in markdown_paths(vault.parent)
    if path.name.lower() != "readme.md" and path.is_file()
}

for path in sorted(markdown_paths(vault)):
    if path.name.lower() == "readme.md":
        continue
    fd = None
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            print(f"[ERROR] Edge audit incomplete: non-regular Markdown source: {path}", file=sys.stderr)
            raise SystemExit(2)
        with os.fdopen(fd, 'r', encoding="utf-8", errors="replace", closefd=False) as source:
            text = source.read()
    except OSError as exc:
        print(f"[ERROR] Edge audit incomplete: cannot read {path}: {exc}", file=sys.stderr)
        raise SystemExit(2)
    finally:
        if fd is not None:
            os.close(fd)
    match = re.match(r"^---\n(.*?)\n---", text, re.DOTALL)
    if not match:
        continue

    lines = match.group(1).splitlines()
    in_links = False
    i = 0
    while i < len(lines):
        stripped = lines[i].strip()
        if stripped == "links:":
            in_links = True
            i += 1
            continue
        if not in_links:
            i += 1
            continue
        if not stripped.startswith("- target:"):
            if stripped and not lines[i].startswith((" ", "\t", "-")):
                in_links = False
            i += 1
            continue

        target = stripped.split(":", 1)[1].strip().strip("\"'")
        predicate = ""
        source_id = ""
        valid_from = ""
        valid_until = ""
        confidence = ""
        j = i + 1
        while j < len(lines) and lines[j].startswith("    "):
            child = lines[j].strip()
            if not child or child.startswith("#"):
                j += 1
                continue
            if ":" not in child:
                issues.append(f"{path}:{j + 2}: malformed edge field (expected key: value)")
                j += 1
                continue
            key, value = child.split(":", 1)
            value = value.strip().strip("\"'")
            if key == "rel":
                predicate = value
            elif key in ("source", "source_id"):
                source_id = value
            elif key == "valid_from":
                valid_from = value
            elif key == "valid_until":
                valid_until = value
            elif key == "confidence":
                confidence = value
            j += 1

        location = f"{path}:{i + 2}"
        edges.append(location)
        edge_key = (str(path), target, predicate)
        if edge_key in edge_keys:
            issues.append(f"{location}: duplicate edge ({target}, {predicate})")
        edge_keys.add(edge_key)
        if "/" in target or "\\" in target:
            target_path = vault.parent / target
            try:
                target_resolved = target_path.resolve(strict=True)
                vault_root = vault.parent.resolve(strict=True)
                if (vault_root not in target_resolved.parents or target_resolved.suffix != ".md"
                        or not target_resolved.is_file()):
                    raise FileNotFoundError(target)
            except (FileNotFoundError, RuntimeError):
                issues.append(f"{location}: target not found: {target}")
        else:
            target_name = Path(target.removesuffix(".md")).name
            if target_name not in existing_targets:
                issues.append(f"{location}: target not found: {target}")
        if predicate not in valid_predicates:
            issues.append(f"{location}: predicate '{predicate}' is outside controlled vocabulary")
        if (
            not source_id
            or source_id in {"-", "null", "~"}
            or source_id.startswith("&")
            or source_id.startswith("*")
        ):
            issues.append(f"{location}: invalid source_id: {source_id}")
        try:
            value = float(confidence)
            if not 0.0 <= value <= 1.0:
                raise ValueError
        except (TypeError, ValueError):
            issues.append(f"{location}: confidence must be between 0.0 and 1.0")
        try:
            start = datetime.date.fromisoformat(valid_from)
        except ValueError:
            issues.append(f"{location}: valid_from must be YYYY-MM-DD")
            start = None
        if valid_until not in {"", "null", "~"}:
            try:
                end = datetime.date.fromisoformat(valid_until)
                if start is not None and end < start:
                    raise ValueError
                if end < datetime.date.today():
                    issues.append(f"{location}: edge is expired (valid_until: {valid_until})")
            except ValueError:
                issues.append(f"{location}: valid_until must be a date not before valid_from")
        i = j

print("=== Edge & Provenance Audit ===")
print(f"Vault: {vault}")
print(f"Typed edges: {len(edges)}")
for issue in issues:
    print(f"[WARN] {issue}")
if issues:
    print(f"[WARN] Found {len(issues)} edge policy issue(s)")
    raise SystemExit(1)
print("[OK] Typed edges satisfy the controlled predicate and provenance policy")
PYEOF
