#!/usr/bin/env python3
"""execution/fix-yaml-frontmatter.py — repair unparseable YAML frontmatter.

THE BUG
-------
20 notes in brain/ have frontmatter that a real YAML parser REJECTS. The
vault's own validator never noticed because ci-validate.sh check #4 only
greps for `type:`, `wiki_key:` and `truth_state:` with regexes -- it never
parses the YAML. Anything that does parse it (Obsidian's property editor,
PyYAML, a future indexer) fails on these files, so their `links:` array is
silently unavailable.

Two distinct malformations, both mechanical:

  TYPE A -- `links:` sharing a line with the first list item, plus a stray
  trailing `[]` line:

      links:   - target: brain/decisions/foo.md
          rel: informs
      []
      tags:

  TYPE B -- a legacy column-0 wikilink string appended after typed edges:

      links:
        - target: brain/lessons/foo.md
          rel: related_to
          source_id: unrecorded
          ...
      - "[[2026-09-07-bar]]"      <- column 0, not part of the list
      tags:

REPAIR POLICY — never invents anything
---------------------------------------
  TYPE A: split the line into `links:` + the item; drop the stray `[]`
          (an artifact, not data).
  TYPE B: keep every typed edge byte-for-byte, and convert the stray
          wikilink into a properly typed edge:
              - target: <slug>
                rel: related_to
                source_id: unrecorded
                valid_from: <note's generated.at date>
                confidence: 0.50
          This is the same transformation migrate-edges.py already applies to
          v0.1 `- "[[slug]]"` entries, and the same conservative provenance
          policy: `unrecorded` is an explicit "unknown" sentinel, and 0.50 is
          the neutral midpoint, not a claim of measured confidence.

Targets are canonicalized to repo-relative paths only if the file exists;
otherwise the wikilink slug is preserved as-is so nothing is fabricated.

Frontmatter is split and rejoined via execution/frontmatter.py, whose
byte-exact round-trip guarantee is asserted before every write.

Usage:
  ./execution/fix-yaml-frontmatter.py            # dry run (default)
  ./execution/fix-yaml-frontmatter.py --apply
  ./execution/fix-yaml-frontmatter.py --check    # exit 1 if any remain broken
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import frontmatter  # noqa: E402

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

TARGET_INLINE = re.compile(r"^links:(\s+)- (target:\s*.*)$")
WIKI_ITEM = re.compile(r"""^\s*-\s*["']?\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]*)?\]\]["']?\s*$""")
# A third legacy shape: a bare slug with no wikilink brackets at all,
# e.g. `- 2026-09-11-trustcheck-overview` sitting at column 0.
BARE_ITEM = re.compile(r"^-\s+([A-Za-z0-9][\w\-./]*\.md|[A-Za-z0-9][\w\-]*)\s*$")


def generated_date(fm: list[str]) -> str | None:
    for i, line in enumerate(fm):
        if re.match(r"^generated:\s*$", line):
            for follow in fm[i + 1 : i + 6]:
                m = re.match(r"^\s+at:\s*(\d{4}-\d{2}-\d{2})", follow)
                if m:
                    return m.group(1)
    return None


def canonical_target(slug: str, vault: Path) -> str:
    """Return the slug unchanged unless a unique existing file matches it."""
    rel = slug if slug.endswith(".md") else slug + ".md"
    if (vault / rel).is_file():
        return rel
    hits = [str(p.relative_to(vault)) for p in vault.rglob(rel)]
    if len(hits) == 1:
        return hits[0]
    return slug


def repair(fm: list[str], vault: Path) -> tuple[list[str], list[str]]:
    """Return (repaired_fm, notes). Idempotent: already-valid input is a no-op."""
    notes: list[str] = []
    out: list[str] = []
    in_links = False
    for line in fm:
        # TYPE A: `links:   - target: ...`
        m = TARGET_INLINE.match(line)
        if m:
            out.append("links:")
            out.append(f"  - {m.group(2)}")
            notes.append("TYPE A: split `links:` from its first item")
            in_links = True
            continue

        # Stray `[]` left behind by a previous bad edit.
        if line.strip() == "[]":
            notes.append("TYPE A: dropped stray '[]'")
            continue

        # TYPE B: a column-0 item (wikilink or bare slug) after typed edges.
        at_col0 = line.startswith("- ") or line.startswith("-\t")
        w = WIKI_ITEM.match(line) if at_col0 else None
        b = BARE_ITEM.match(line) if (at_col0 and not w) else None
        if w or b:
            slug = (w.group(1) if w else b.group(1)).strip()
            target = canonical_target(slug, vault)
            vd = generated_date(fm) or "unknown"
            out.append(f"  - target: {target}")
            out.append("    rel: related_to")
            out.append("    source_id: unrecorded")
            out.append(f"    valid_from: {vd}")
            out.append("    confidence: 0.50")
            label = f"[[{slug}]]" if w else slug
            notes.append(f"TYPE B: converted stray '{label}' to a typed edge")
            in_links = True
            continue

        out.append(line)
        if re.match(r"^links:\s*$", line):
            in_links = True
        elif in_links and line and not line[0].isspace():
            in_links = False
    return out, notes


def is_valid(fm: list[str]) -> bool:
    if yaml is None:
        return True
    try:
        yaml.safe_load("\n".join(fm))
        return True
    except Exception:
        return False


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    here = Path(__file__).resolve().parent
    ap.add_argument("--vault", default=str(here.parent))
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    vault = Path(args.vault).resolve()
    if yaml is None:
        raise SystemExit("PyYAML is required: pip install pyyaml")

    broken: list[Path] = []
    for note in sorted((vault / "brain").rglob("*.md")):
        parts = frontmatter.read(note)
        if parts is None:
            continue
        fm, _ = parts
        if not is_valid(fm):
            broken.append(note)

    print(f"[{'APPLY' if args.apply else 'CHECK'}] YAML frontmatter repair"
          f" — {len(broken)} note(s) with unparseable YAML")

    fixed = 0
    for note in broken:
        text = note.read_text(encoding="utf-8")
        frontmatter.verify_roundtrip(text)
        fm, tail = frontmatter.split(text)
        repaired, notes = repair(fm, vault)
        try:
            yaml.safe_load("\n".join(repaired))
        except Exception as exc:
            # Refuse rather than write something still unparseable.
            raise SystemExit(
                f"ABORT: repair of {note} still does not parse: {str(exc).splitlines()[0]}"
            )
            raise SystemExit(f"ABORT: repair of {note} produced empty YAML")
        new_text = frontmatter.join(repaired, tail)
        if frontmatter.fence_count(new_text) != frontmatter.fence_count(text):
            raise SystemExit(f"ABORT: fence count changed in {note}")
        rel = note.relative_to(vault)
        for n in notes:
            print(f"  {'FIXED' if args.apply else 'WOULD FIX'} {rel}: {n}")
        if args.apply:
            note.write_text(new_text, encoding="utf-8")
            fixed += 1

    if not args.apply and broken:
        print(f"\n  Run again with --apply to repair {len(broken)} note(s).")

    # Post-condition: everything must now parse.
    if args.apply:
        remaining = []
        for note in sorted((vault / "brain").rglob("*.md")):
            parts = frontmatter.read(note)
            if parts and not is_valid(parts[0]):
                remaining.append(str(note.relative_to(vault)))
        if remaining:
            print(f"[FAIL] {len(remaining)} still invalid: {remaining}", file=sys.stderr)
            return 1
        print(f"  Wrote {fixed} note(s). All brain/ frontmatter now parses as YAML.")

    if args.check and broken:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
