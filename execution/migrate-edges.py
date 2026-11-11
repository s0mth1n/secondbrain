#!/usr/bin/env python3
"""execution/migrate-edges.py — idempotent OKF v0.2 edge-schema migrator.

WHY THIS EXISTS
---------------
`execution/add-edge.sh` was upgraded to emit the 5-field provenance edge
(target / rel / source_id / valid_from / confidence), but the 341 edges
already in the vault were written by the earlier 3-field writer
(target / rel / source). `execution/audit-edges.sh` correctly demands the
new fields, so every CI run reported ~942 edge-policy warnings.
`execution/auto-sync.sh` gates hard on any warning, so the 10-minute
auto-commit safety net refused to commit for 6 consecutive days.

This migrator backfills the missing fields WITHOUT inventing provenance.

BACKFILL POLICY (deliberately conservative — see AGENTS.md rule 1/2)
-------------------------------------------------------------------
  source_id   present  -> preserved verbatim. 26 edges carry real provenance
                         slugs (e.g. `hermes-audit`, `niri-ref`).
  source_id   absent   -> literal sentinel `unrecorded`. 315 edges predate
                         provenance tracking. A sentinel is honest and
                         greppable; a fabricated slug would not be. Fill
                         these in via add-edge.sh if provenance is recovered.
  valid_from  absent   -> the note's own `generated.at` date. This is real
                         recorded provenance, not a guess: the edge cannot
                         predate the note that carries it.
  confidence  absent   -> derived from the source_id tier, because we have no
                         measured confidence for these edges and asserting one
                         would be fabrication:
                           recorded provenance  -> 0.90
                           `unrecorded`         -> 0.50 (explicit "unknown")
                         0.5 is the neutral midpoint, deliberately distinct
                         from the 0.9 tier so the two populations stay
                         separable in queries.

PREDICATES
----------
Off-vocabulary predicates were NOT force-mapped. The controlled vocabulary in
`execution/edge-vocab.txt` was extended instead to retain the real semantics
(48 `informs`, 7 `extends`, 2 `mitigates`, ...). See that file for rationale.

USAGE
-----
  ./execution/migrate-edges.py            # dry run, report only (default)
  ./execution/migrate-edges.py --check    # same as above, CI-friendly
  ./execution/migrate-edges.py --apply    # rewrite frontmatter in place
  ./execution/migrate-edges.py --apply --vault /path/to/vault

Idempotent: running --apply twice reports 0 changes the second time.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

CONFIDENCE_RECORDED = "0.90"
CONFIDENCE_UNRECORDED = "0.50"
SENTINEL_SOURCE_ID = "unrecorded"

FIELD_ORDER = ("target", "rel", "source_id", "valid_from", "confidence")
# Legacy key -> current key.
KEY_ALIASES = {"source": "source_id", "predicate": "rel"}


def load_vocabulary(vocab_path: Path) -> set[str]:
    preds = set()
    for line in vocab_path.read_text(encoding="utf-8").splitlines():
        stripped = line.split("#", 1)[0].strip()
        if stripped:
            preds.add(stripped)
    if not preds:
        raise SystemExit(f"Refusing to run: predicate vocabulary is empty ({vocab_path})")
    return preds


def split_frontmatter(text: str) -> tuple[list[str], str] | None:
    """Return (fm_lines, tail) where `tail` starts at the CLOSING fence.

    `tail` deliberately retains the closing `---` and everything after it, so
    a rewrite can never silently drop the fence.

    Two bugs were made and fixed here during the initial migration, both of
    which silently corrupted 117 notes before the round-trip guard in
    assert_faithful() was added:
      1. `tail` originally excluded the closing fence, deleting it.
      2. text[3] is the newline that follows the opening `---`, so slicing
         from 3 injected a blank line after the fence.
    """
    if not text.startswith("---"):
        return None
    end = text.find("\n---", 3)
    if end == -1:
        return None
    fm_text = text[3:end]
    if fm_text.startswith("\n"):  # consume the newline after the opening fence
        fm_text = fm_text[1:]
    return fm_text.split("\n"), text[end + 1 :]

def note_generated_date(fm: list[str]) -> str | None:
    """Find `generated.at:` in the frontmatter and return its YYYY-MM-DD date."""
    for i, line in enumerate(fm):
        if re.match(r"^generated:\s*$", line):
            for follow in fm[i + 1 : i + 6]:
                m = re.match(r"^\s+at:\s*(\d{4}-\d{2}-\d{2})", follow)
                if m:
                    return m.group(1)
    return None


def locate_links_block(fm: list[str]) -> tuple[int, int] | None:
    """Return (start, end_exclusive) line range of the `links:` block.

    Two notes in the vault had a malformed final edge whose `- target:` sat at
    column 0 instead of column 2:

        links:
          - target: brain/lessons/foo.md
            rel: references
        - target: "2026-09-03-bar"     <- column 0, breaks the list
            rel: informs
        tags:

    A naive "block ends at the first non-indented line" scan stops before that
    orphan, leaving it untyped and unaudited. So the scan continues across a
    column-0 `- target:` and the indented keys that follow it. render_edges()
    then re-indents it, which also repairs the malformed YAML.
    """
    start = None
    for i, line in enumerate(fm):
        if re.match(r"^links:\s*(\[\]\s*)?$", line):
            if re.match(r"^links:\s*\[\]", line):
                return None  # empty list, nothing to migrate
            start = i
            break
    if start is None:
        return None
    end = len(fm)
    j = start + 1
    while j < len(fm):
        line = fm[j]
        if line and not line[0].isspace():
            # Only keep absorbing if this is an orphan edge, not the next key.
            if re.match(r"^-\s+target:", line):
                j += 1
                continue
            end = j
            break
        j += 1
    return (start, end)


def parse_edges(block: list[str]) -> tuple[list[dict[str, str]], bool] | None:
    """Parse a links block into ordered edge dicts.

    Handles two on-disk generations, which are sometimes mixed in one block:
      v0.1  - "[[some-slug]]"           (bare wikilink string, untyped)
      v0.2  - target: / rel: / source: (typed, unprovenanced)

    Returns (edges, had_legacy) or None if the block is unparseable.
    """
    edges: list[dict[str, str]] = []
    current: dict[str, str] | None = None
    had_legacy = False
    for line in block:
        m = re.match(r"^\s*-\s*target:\s*(.+?)\s*$", line)
        if m:
            current = {"target": m.group(1).strip().strip("\"'")}
            edges.append(current)
            continue
        # Legacy v0.1 entry: - "[[slug]]" (optionally quoted, aliased, or anchored)
        m = re.match(r"""^\s*-\s*["']?\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]*)?\]\]["']?\s*$""", line)
        if m:
            slug = m.group(1).strip()
            if slug:
                edges.append({"target": slug})
                current = None
                had_legacy = True
                continue
        m = re.match(r"^\s+(\w+):\s*(.*?)\s*$", line)
        if m and current is not None:
            key = KEY_ALIASES.get(m.group(1), m.group(1))
            current[key] = m.group(2).strip().strip("\"'")
            continue
        if line.strip() and not line.startswith((" ", "\t")):
            return None
    return (edges, had_legacy) if edges else None

def render_edges(edges: list[dict[str, str]], valid_from: str | None) -> list[str]:
    out = ["links:"]
    for edge in edges:
        source = edge.get("source_id", "").strip() or SENTINEL_SOURCE_ID
        confidence = edge.get("confidence", "").strip()
        if not confidence:
            confidence = CONFIDENCE_RECORDED if source != SENTINEL_SOURCE_ID else CONFIDENCE_UNRECORDED
        vf = edge.get("valid_from", "").strip() or valid_from or SENTINEL_SOURCE_ID
        out.append(f"  - target: {edge['target']}")
        out.append(f"    rel: {edge.get('rel', 'related_to')}")
        out.append(f"    source_id: {source}")
        out.append(f"    valid_from: {vf}")
        out.append(f"    confidence: {confidence}")
    return out

def fence_count(text: str) -> int:
    return sum(1 for line in text.splitlines() if line.strip() == "---")


def assert_faithful(old: str, new: str, fm: list[str], tail: str, path: Path, report: list[str]) -> None:
    """Refuse to write unless the rewrite changed ONLY the links block.

    Two silent corruptions of 117 notes were made and caught during the
    initial migration: a dropped closing `---` fence, and an injected blank
    line after the opening fence. The byte-identity invariant below catches
    both classes, plus anything else stray. Raises SystemExit rather than
    writing a corrupted vault.
    """
    problems = []
    # Strongest invariant: rebuilding with the ORIGINAL frontmatter must
    # reproduce the original file byte-for-byte.
    if "---\n" + "\n".join(fm) + "\n" + tail != old:
        problems.append("round-trip of unmodified frontmatter is not byte-identical")
    if fence_count(old) != fence_count(new):
        problems.append(f"fence count {fence_count(old)} -> {fence_count(new)}")
    if not new.startswith("---\n"):
        problems.append("missing opening fence")
    if "\n---" not in new[3:]:
        problems.append("missing closing fence")
    if not new.endswith(tail):
        problems.append("body after frontmatter changed")
    if problems:
        report.append(f"  ABORT (round-trip guard): {path}: {'; '.join(problems)}")
        raise SystemExit(1)


def migrate_file(path: Path, vocabulary: set[str], apply: bool, report: list[str]) -> int:
    text = path.read_text(encoding="utf-8")
    split = split_frontmatter(text)
    if split is None:
        return 0
    fm, tail = split
    span = locate_links_block(fm)
    if span is None:
        return 0
    start, end = span
    parsed = parse_edges(fm[start + 1 : end])
    if parsed is None:
        report.append(f"  SKIP (unparseable links block): {path}")
        return 0
    edges, had_legacy = parsed
    valid_from = note_generated_date(fm)
    new_block = render_edges(edges, valid_from)

    if fm[start:end] == new_block:
        return 0  # already migrated - idempotent

    rel = path.relative_to(path.parents[1])
    for edge in edges:
        if edge.get("rel") and edge["rel"] not in vocabulary:
            report.append(f"  OFF-VOCAB rel '{edge['rel']}' in {rel}")
    if had_legacy:
        report.append(f"  LEGACY v0.1 wikilink entries -> typed related_to edges: {rel}")
    report.append(
        f"  {'WOULD MIGRATE' if not apply else 'MIGRATED'} {rel} ({len(edges)} edge(s))"
    )

    if apply:
        rebuilt = fm[:start] + new_block + fm[end:]
        new_text = "---\n" + "\n".join(rebuilt) + "\n" + tail
        # Round-trip guard: the rewrite must preserve both fences and every
        # line outside the links block. Abort rather than write a corrupt note.
        assert_faithful(text, new_text, fm, tail, path, report)
        path.write_text(new_text, encoding="utf-8")
    return 1
    span = locate_links_block(fm)
    if span is None:
        return 0
    start, end = span
    parsed = parse_edges(fm[start + 1 : end])
    if parsed is None:
        report.append(f"  SKIP (unparseable links block): {path}")
        return 0
    edges, had_legacy = parsed
    valid_from = note_generated_date(fm)
    new_block = render_edges(edges, valid_from)

    if fm[start:end] == new_block:
        return 0  # already migrated - idempotent

    rel = path.relative_to(path.parents[1])
    for edge in edges:
        if edge.get("rel") and edge["rel"] not in vocabulary:
            report.append(f"  OFF-VOCAB rel '{edge['rel']}' in {rel}")
    if had_legacy:
        report.append(f"  LEGACY v0.1 wikilink entries -> typed related_to edges: {rel}")
    report.append(
        f"  {'WOULD MIGRATE' if not apply else 'MIGRATED'} {rel} ({len(edges)} edge(s))"
    )

    if apply:
        rebuilt = fm[:start] + new_block + fm[end:]
        path.write_text("---\n" + "\n".join(rebuilt) + body, encoding="utf-8")
    return 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    here = Path(__file__).resolve().parent
    ap.add_argument("--vault", default=str(here.parent), help="vault root (default: repo root)")
    ap.add_argument("--vocab", default=str(here / "edge-vocab.txt"))
    ap.add_argument("--apply", action="store_true", help="write changes (default: dry run)")
    ap.add_argument("--check", action="store_true", help="exit 1 if migration is pending (CI use)")
    args = ap.parse_args()

    vault = Path(args.vault).resolve()
    brain = vault / "brain"
    if not brain.is_dir():
        raise SystemExit(f"Not a vault: {brain} does not exist")

    vocabulary = load_vocabulary(Path(args.vocab))
    report: list[str] = []
    changed = 0
    for path in sorted(brain.rglob("*.md")):
        changed += migrate_file(path, vocabulary, args.apply, report)

    mode = "APPLY" if args.apply else "CHECK"
    print(f"[{mode}] OKF v0.2 edge migration — {changed} note(s) need migration")
    for line in report:
        print(line)
    if not args.apply and changed:
        print(f"\n  Run again with --apply to migrate {changed} note(s).")
    if args.check and changed:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
