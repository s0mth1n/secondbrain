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
byte-exact round-trip guarantee is asserted before every write. Untouched body
bytes are preserved, including mixed newlines. Notes that look like frontmatter
but use unsupported framing are reported; any such note blocks all writes and
returns exit 1 (also in dry run and --check). Plain Markdown is left alone.
Every supported metadata block must pass mapping/unique-string-key/no-alias
semantic preflight. All repairs are planned before writing any note; an
unsupported later note refuses the entire batch. This is not a cross-file
transaction or a concurrent-writer lock. Replacements are staged and fsynced
before destination changes; each file is replaced separately, so a later
replace failure can still leave an applied prefix. Ownership and permission
bits are preserved only for ordinary single-link files owned by the current
user and primary group; special bits, xattrs/ACLs and uninspectable metadata
refuse before replacement. Inode identity and timestamps are not preserved.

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
        return False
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

    from repair_yaml import parse_mapping

    broken: list[Path] = []
    unsupported: list[tuple[Path, str]] = []
    plans: list[tuple[Path, bytes, bytes, list[str]]] = []
    for note in sorted((vault / "brain").rglob("*.md")):
        try:
            original = frontmatter.source_bytes(note)
            parts = frontmatter.read_for_repair(note, original)
            if parts is None:
                continue
            fm, tail = parts
            if is_valid(fm):
                # Syntactically valid scalars, duplicates and aliases must not
                # silently count as healthy metadata just because YAML loads.
                parse_mapping("\n".join(fm))
                continue
            broken.append(note)
            text = original.decode("utf-8")
            frontmatter.verify_roundtrip(text)
            repaired, notes = repair(fm, vault)
            parse_mapping("\n".join(repaired))
            new_text = frontmatter.join(repaired, tail)
            if frontmatter.fence_count(new_text) != frontmatter.fence_count(text):
                raise ValueError("Repair changes fence count")
            plans.append((note, original, new_text.encode("utf-8"), notes))
        except (ValueError, OSError) as exc:
            unsupported.append((note, str(exc)))

    print(f"[{'APPLY' if args.apply else 'CHECK'}] YAML frontmatter repair"
          f" — {len(broken)} note(s) with unparseable YAML")
    if unsupported:
        for note, reason in unsupported:
            print(f"[SKIP] {reason}: {note.relative_to(vault)}", file=sys.stderr)
        print("Refusing repair: unsupported notes need review; no files written.", file=sys.stderr)
        return 1

    # Plan every repair before the first write. A later unsupported repair
    # must never leave earlier notes changed. Recheck snapshots before commit;
    # this is not a lock or an atomic transaction across concurrent writers.
    from repair_io import apply_plans
    if args.apply and not apply_plans(plans, vault):
        return 1
    if not args.apply:
        for note, original, replacement, notes in plans:
            for description in notes:
                print(f"  WOULD FIX {note.relative_to(vault)}: {description}")
    if not args.apply and broken:
        print(f"\n  Run again with --apply to repair {len(broken)} note(s).")
    if args.apply:
        print(f"  Wrote {len(plans)} note(s). All inspected metadata passed semantic preflight.")

    if args.check and broken:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
