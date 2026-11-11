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
byte-exact round-trip guarantee is asserted before every write.

USAGE
-----
  ./execution/fix-edge-targets.py            # dry run
  ./execution/fix-edge-targets.py --apply
  ./execution/fix-edge-targets.py --check    # exit 1 if unresolved targets remain
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import frontmatter  # noqa: E402

TARGET_RE = re.compile(r"^\s*-\s*target:\s*(.+?)\s*$")
WIKI_KEY_RE = re.compile(r"^wiki_key:\s*(\S+)\s*$", re.MULTILINE)


# NOTE: the value group is GREEDY and anchored at end-of-line. A non-greedy
# `(.+?)\s*$` collapses the captured target to an empty string.
TARGET_RE = re.compile(r"^(\s*)-\s*target:\s*(.+?)\s*$")
TARGET_RE = re.compile(r"^(\s*)-\s*target:\s*(\S.*?)\s*$")

def load_notes(vault: Path) -> tuple[dict[str, str], dict[str, str]]:
    """Return (stem -> relpath, wiki_key -> relpath)."""
    by_stem: dict[str, str] = {}
    by_key: dict[str, str] = {}
    for path in sorted(vault.rglob("*.md")):
        if ".venv" in path.parts or ".git" in path.parts or ".secondbrain" in path.parts:
            continue
            continue
        rel = str(path.relative_to(vault))
        by_stem.setdefault(path.stem, rel)
        m = WIKI_KEY_RE.search(path.read_text(encoding="utf-8", errors="replace"))
        if m:
            by_key.setdefault(m.group(1).strip("\"'"), rel)
    return by_stem, by_key


def resolve(target: str, vault: Path, by_stem: dict[str, str], by_key: dict[str, str]) -> str | None:
    """Return the canonical repo-relative target, or None if unresolvable."""
    if "/" in target:
        candidate = target if target.endswith(".md") else target + ".md"
        if (vault / candidate).is_file():
            return candidate
        if not target.startswith("brain/") and (vault / "brain" / candidate).is_file():
            return "brain/" + candidate  # missing brain/ prefix
        return None
    for table in (by_stem, by_key):  # exact stem, then wiki_key
        if target in table:
            return table[target]
    matches = [rel for stem, rel in by_stem.items() if stem.endswith("-" + target)]
    return matches[0] if len(matches) == 1 else None  # unique suffix only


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
    by_stem, by_key = load_notes(vault)

    rewrites: dict[Path, list[tuple[int, str, str]]] = {}
    unresolved: list[tuple[str, str]] = []
    for note in sorted((vault / "brain").rglob("*.md")):
        parts = frontmatter.read(note)
        if parts is None:
            continue
        fm, _tail = parts
        for idx, target in iter_targets(fm):
            if (vault / target).is_file():
                continue  # already a valid repo-relative path
            fixed = resolve(target, vault, by_stem, by_key)
            if fixed is None:
                unresolved.append((str(note.relative_to(vault)), target))
            elif fixed != target:
                rewrites.setdefault(note, []).append((idx, target, fixed))

    print(
        f"[{'APPLY' if args.apply else 'CHECK'}] edge-target canonicalization"
        f" — {len(rewrites)} note(s) to fix, {len(unresolved)} unresolved"
    )
    for note, items in rewrites.items():
        for _, old, new in items:
            print(f"  {'FIX' if args.apply else 'WOULD FIX'} {note.relative_to(vault)}: {old}  ->  {new}")
    if unresolved:
        print("\n  UNRESOLVED (need a human decision, left untouched):")
        for note, target in unresolved:
            print(f"    {note}: {target}")

    if args.apply:
        for note, items in rewrites.items():
            text = note.read_text(encoding="utf-8")
            frontmatter.verify_roundtrip(text)  # refuse to write on any doubt
            fm, tail = frontmatter.split(text)
            for idx, _old, new in items:
                m = TARGET_RE.match(fm[idx])
                if m:
                    fm[idx] = f"{m.group(1)}- target: {new}"
            new_text = frontmatter.join(fm, tail)
            if frontmatter.fence_count(new_text) != frontmatter.fence_count(text):
                raise SystemExit(f"ABORT: fence count changed in {note}")
            note.write_text(new_text, encoding="utf-8")
        print(f"  Wrote {len(rewrites)} note(s).")

    if args.check and unresolved:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
