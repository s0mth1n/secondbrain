#!/usr/bin/env python3
"""execution/fix-edge-targets.py — canonicalize frontmatter edge targets.

The edge audit (audit-edges.sh) resolves `links[].target` strictly: a target
containing "/" must be a real repo-relative path to an existing .md file, and
a bare target must equal some note's filename stem. That strictness is
deliberate and stays. This tool brings the *data* into the canonical form
that add-edge.sh has always written:

    <repo-relative-path>.md          e.g. brain/lessons/2026-09-27-foo.md

Three legacy shapes are repaired:

  1. Bare wikilink slug, no date prefix
     `anti-slop-ui-skills`  ->  `brain/decisions/2026-09-04-anti-slop-ui-skills.md`
     (23 notes were converted from the v0.1 `- "[[slug]]"` form by
     migrate-edges.py; those original wikilinks were already broken because
     notes are filed as YYYY-MM-DD-slug.md.)

  2. Missing `brain/` prefix
     `lessons/foo.md`  ->  `brain/lessons/foo.md`

  3. Missing `.md` extension
     `context/projects/antiapi`  ->  `context/projects/antiapi.md`

Resolution order mirrors execution/resolve-wikilink.sh: exact stem, then
wiki_key, then unique suffix match. If a target resolves to nothing it is
REPORTED and left untouched — this tool never invents a target.

Frontmatter is split and rejoined via execution/frontmatter.py, whose
byte-exact round-trip guarantee is asserted before every write. Untouched body
bytes are preserved, including mixed newlines. Notes that look like frontmatter
but use unsupported framing are reported; any such note blocks all writes and
returns exit 1 (also in dry run and --check). Plain Markdown is left alone.

USAGE
-----
Semantic safety: only top-level links block mappings with unique string keys
and single-line string targets are supported. Anchors, aliases, duplicate keys,
malformed YAML and other edge shapes refuse the batch before writes. Only the
scalar token changes, preserving surrounding comments and unrelated metadata.
Target resolution ambiguity, symlinks and concurrent writers remain separate
limitations; this is not a general YAML repair tool.

  ./execution/fix-edge-targets.py            # dry run
  ./execution/fix-edge-targets.py --apply
  ./execution/fix-edge-targets.py --check    # exit 1 if unresolved targets remain
"""

from __future__ import annotations

import argparse
import json
import os
import stat
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import frontmatter  # noqa: E402
try:
    from repair_yaml import edge_targets, parse_mapping  # noqa: E402
except ImportError:
    raise SystemExit("PyYAML is required for semantic edge repair; install requirements.txt") from None

TARGET_RE = re.compile(r"^\s*-\s*target:\s*(.+?)\s*$")
WIKI_KEY_RE = re.compile(r"^wiki_key:\s*(\S+)\s*$", re.MULTILINE)


# NOTE: the value group is GREEDY and anchored at end-of-line. A non-greedy
# `(.+?)\s*$` collapses the captured target to an empty string.
TARGET_RE = re.compile(r"^(\s*)-\s*target:\s*(.+?)\s*$")
TARGET_RE = re.compile(r"^(\s*)-\s*target:\s*(\S.*?)\s*$")

def read_lookup(path: Path) -> str | None:
    """Do not follow leaf symlinks or block on FIFO/device lookup entries.

    Symlink lookup candidates are omitted, consistent with invalid target
    policy. Other nonregular entries are visible read failures. Parent path
    swaps and whole-vault traversal are not secured by this leaf-file guard.
    """
    if path.is_symlink():
        return None
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError('Lookup entry is not a regular file')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            return stream.read().decode('utf-8')
    finally:
        os.close(fd)


def load_notes(vault: Path) -> tuple[dict[str, set[str]], dict[str, set[str]], list[tuple[Path, str]]]:
    """Return lookup tables and path-specific read failures; never hide them."""
    by_stem: dict[str, set[str]] = {}
    by_key: dict[str, set[str]] = {}
    failures: list[tuple[Path, str]] = []
    for path in sorted(vault.rglob("*.md")):
        if ".venv" in path.parts or ".git" in path.parts or ".secondbrain" in path.parts:
            continue
            continue
        try:
            text = read_lookup(path)
            if text is None:
                print(f"[OMIT] Symlink lookup note: {path.relative_to(vault)}", file=sys.stderr)
                continue
        except (OSError, UnicodeError) as exc:
            failures.append((path, f'Cannot load note: {exc}'))
            continue
        rel = str(path.relative_to(vault))
        by_stem.setdefault(path.stem, set()).add(rel)
        # Alias evidence must come from actual opening metadata, never a body
        # example or an arbitrary regex match. Unsupported lookup metadata
        # refuses the batch rather than supplying an uncertain alias table.
        try:
            metadata_lines = frontmatter.lookup_metadata(text)
            if metadata_lines is None:
                continue
            metadata, _ = parse_mapping('\n'.join(metadata_lines))
            if 'wiki_key' not in metadata:
                continue
            key = metadata['wiki_key']
            if not isinstance(key, str) or not key.strip() or '\n' in key or '\r' in key:
                raise ValueError('wiki_key must be a nonempty single-line string')
            by_key.setdefault(key, set()).add(rel)
        except (OSError, ValueError, UnicodeError) as exc:
            failures.append((path, f'Cannot inspect alias metadata: {exc}'))
    return by_stem, by_key, failures


def canonical_file(target: str, vault: Path) -> bool:
    """Only normalized repo-relative regular Markdown paths count as targets.

    Refuse symlink components even when they currently point inside the vault.
    These checks are a bounded path policy, not a concurrent path-swap defense.
    """
    if (not target.endswith('.md') or target.startswith('/') or '\\' in target
            or any(part in ('', '.', '..') for part in target.split('/'))):
        return False
    current = vault
    for part in target.split('/'):
        current = current / part
        if current.is_symlink():
            return False
    return current.is_file()


def resolve(target: str, vault: Path, by_stem: dict[str, set[str]], by_key: dict[str, set[str]]) -> str | None:
    """Return the canonical repo-relative target, or None if unresolvable."""
    if "/" in target:
        candidate = target if target.endswith(".md") else target + ".md"
        if canonical_file(candidate, vault):
            return candidate
        if not target.startswith("brain/") and canonical_file("brain/" + candidate, vault):
            return "brain/" + candidate  # missing brain/ prefix
        return None
    for table in (by_stem, by_key):  # exact stem, then wiki_key
        if target in table:
            hits = table[target]
            # Do not fall through to a weaker alias when the stronger field
            # is ambiguous. A lexicographic first match is not evidence.
            return next(iter(hits)) if len(hits) == 1 else None
    matches = {rel for stem, paths in by_stem.items() if stem.endswith("-" + target)
               for rel in paths}
    return next(iter(matches)) if len(matches) == 1 else None


def iter_targets(fm: list[str]) -> list[tuple[int, str]]:
    """Yield (line_index, target) for every `- target:` line in the frontmatter."""
    out = []
    for i, line in enumerate(fm):
        m = TARGET_RE.match(line)
        if m:
            out.append((i, m.group(2).strip().strip("\"'")))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    here = Path(__file__).resolve().parent
    ap.add_argument("--vault", default=str(here.parent))
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    vault = Path(args.vault).resolve()
    by_stem, by_key, load_failures = load_notes(vault)
    if load_failures:
        for note, reason in load_failures:
            print(f"[SKIP] {reason}: {note.relative_to(vault)}", file=sys.stderr)
        print("Refusing repair: note loading failed; no files written.", file=sys.stderr)
        return 1

    snapshots: dict[Path, bytes] = {}
    rewrites: dict[Path, list[tuple[int, int, str, str]]] = {}
    unresolved: list[tuple[str, str]] = []
    unsupported: list[tuple[Path, str]] = []
    for note in sorted((vault / "brain").rglob("*.md")):
        try:
            if note.is_symlink():
                raise ValueError('Symlink repair-source note refused')
            raw = frontmatter.source_bytes(note)
            parts = frontmatter.read_for_repair(note, raw)
            snapshots[note] = raw
        except (ValueError, OSError) as exc:
            unsupported.append((note, str(exc)))
            continue
        if parts is None:
            continue
        fm, _tail = parts
        try:
            targets = edge_targets(fm)
        except ValueError as exc:
            unsupported.append((note, str(exc)))
            continue
        for start, end, target in targets:
            if canonical_file(target, vault):
                continue  # already a valid repo-relative path
            fixed = resolve(target, vault, by_stem, by_key)
            if fixed is None or not canonical_file(fixed, vault):
                unresolved.append((str(note.relative_to(vault)), target))
            elif fixed != target:
                rewrites.setdefault(note, []).append((start, end, target, fixed))

    print(
        f"[{'APPLY' if args.apply else 'CHECK'}] edge-target canonicalization"
        f" — {len(rewrites)} note(s) to fix, {len(unresolved)} unresolved"
    )
    for note, items in rewrites.items():
        for _, _, old, new in items:
            print(f"  WOULD FIX {note.relative_to(vault)}: {old}  ->  {new}")
    if unresolved:
        print("\n  UNRESOLVED (need a human decision, left untouched):")
        for note, target in unresolved:
            print(f"    {note}: {target}")

    if unsupported:
        for note, reason in unsupported:
            print(f"[SKIP] {reason}: {note.relative_to(vault)}", file=sys.stderr)
        print("Refusing repair: unsupported notes need review; no files written.", file=sys.stderr)
        return 1

    if args.apply:
        from repair_io import apply_plans
        plans = []
        for note, items in rewrites.items():
            text = snapshots[note].decode("utf-8")
            frontmatter.verify_roundtrip(text)  # refuse to write on any doubt
            fm, tail = frontmatter.split(text)
            original_metadata = "\n".join(fm)
            original_data, _ = parse_mapping(original_metadata)
            new_metadata = original_metadata
            for start, end, _old, new in reversed(items):
                new_metadata = new_metadata[:start] + json.dumps(new, ensure_ascii=False) + new_metadata[end:]
            changed_data, _ = parse_mapping(new_metadata)
            expected_data = original_data
            changes = {old: new for _, _, old, new in items}
            for edge in expected_data['links']:
                edge['target'] = changes.get(edge['target'], edge['target'])
            if changed_data != expected_data:
                raise SystemExit(f"ABORT: unexpected semantic change in {note}")
            new_text = frontmatter.join(new_metadata.split("\n"), tail)
            if frontmatter.fence_count(new_text) != frontmatter.fence_count(text):
                raise SystemExit(f"ABORT: fence count changed in {note}")
            plans.append((note, snapshots[note], new_text.encode("utf-8"), ['Canonicalized semantic edge targets']))
        if not apply_plans(plans, vault):
            return 1
        print(f"  Wrote {len(plans)} note(s).")

    if args.check and unresolved:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
