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


def note_generated_date(fm: list[str]) -> str | None:
    """Find `generated.at:` in the frontmatter and return its YYYY-MM-DD date."""
    for i, line in enumerate(fm):
        if re.match(r"^generated:\s*$", line):
            for follow in fm[i + 1 : i + 6]:
                m = re.match(r"^\s+at:\s*(\d{4}-\d{2}-\d{2})", follow)
                if m:
                    return m.group(1)
    return None


def migration_plan(path: Path, vocabulary: set[str]):
    """Plan one conservative migration without touching source bytes."""
    import datetime
    import json
    import math
    import frontmatter
    from repair_yaml import parse_mapping

    raw = frontmatter.source_bytes(path)
    parts = frontmatter.read_for_repair(path, raw)
    if parts is None:
        return None
    fm, tail = parts
    metadata = "\n".join(fm)
    data, node = parse_mapping(metadata)
    if 'links' not in data or data['links'] == []:
        return None
    if not isinstance(data['links'], list):
        raise ValueError('links must be a YAML sequence')
    link_node = next(value for key, value in node.value if key.value == 'links')
    # Preserve every byte outside the links value. A top-level block links
    # key on its own line is the supported rewrite boundary, not a regex hit.
    start = link_node.start_mark.line - 1
    if (start < 0 or fm[start].strip() != 'links:' or fm[start] != 'links:'
            or link_node.flow_style):
        raise ValueError('Only a top-level block links sequence is supported')
    following = [key.start_mark.line for key, _ in node.value
                 if key.start_mark.line > start]
    end = min(following) if following else len(fm)
    # The textual replacement intentionally refuses comments within its span,
    # rather than silently discarding information attached to a legacy edge.
    if any('#' in line for line in fm[start:end]):
        raise ValueError('Comments or hash-containing links need manual migration')
    migrated = []
    notices = []
    for edge in data['links']:
        if isinstance(edge, str):
            match = re.fullmatch(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]*)?\]\]", edge)
            if match is None or not match.group(1).strip():
                raise ValueError('Legacy links must be nonempty wikilink strings')
            current = {'target': match.group(1).strip()}
        elif isinstance(edge, dict):
            if set(edge) - set(FIELD_ORDER) - set(KEY_ALIASES):
                raise ValueError('Unknown edge fields need manual migration')
            current = dict(edge)
            for old, new in KEY_ALIASES.items():
                if old in current:
                    if new in current:
                        raise ValueError('Conflicting legacy and current edge keys')
                    current[new] = current.pop(old)
        else:
            raise ValueError('Each edge must be a mapping or legacy wikilink')
        for field in ('target', 'rel', 'source_id'):
            if field in current and (not isinstance(current[field], str) or not current[field].strip()):
                raise ValueError(f'{field} must be a nonempty string')
        if 'target' not in current:
            raise ValueError('Each edge requires a target')
        current.setdefault('rel', 'related_to')
        current.setdefault('source_id', SENTINEL_SOURCE_ID)
        current.setdefault('valid_from', note_generated_date(fm) or SENTINEL_SOURCE_ID)
        vf = current['valid_from']
        if isinstance(vf, datetime.date):
            current['valid_from'] = vf.isoformat()
        elif not isinstance(vf, str) or not vf.strip():
            raise ValueError('valid_from must be a nonempty date string')
        current.setdefault('confidence', float(CONFIDENCE_UNRECORDED if current['source_id'] == SENTINEL_SOURCE_ID else CONFIDENCE_RECORDED))
        confidence = current['confidence']
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not math.isfinite(confidence):
            raise ValueError('confidence must be a finite number')
        if current['rel'] not in vocabulary:
            notices.append(f"Off-vocabulary rel retained: {current['rel']}")
        migrated.append(current)
    block = ['links:']
    for edge in migrated:
        for index, field in enumerate(FIELD_ORDER):
            value = json.dumps(edge[field], ensure_ascii=False, allow_nan=False)
            block.append(('  - ' if index == 0 else '    ') + field + ': ' + value)
    rebuilt = fm[:start] + block + fm[end:]
    expected = dict(data)
    expected['links'] = migrated
    actual, _ = parse_mapping("\n".join(rebuilt))
    if actual != expected:
        raise ValueError('Unexpected semantic change during migration')
    text = raw.decode('utf-8')
    frontmatter.verify_roundtrip(text)
    replacement = frontmatter.join(rebuilt, tail).encode('utf-8')
    if frontmatter.fence_count(text) != frontmatter.fence_count(replacement.decode('utf-8')):
        raise ValueError('Migration changes fence count')
    if replacement == raw:
        return None
    return path, raw, replacement, ['Migrated provenance edge schema'] + notices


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
    plans = []
    unsupported = []
    for path in sorted(brain.rglob("*.md")):
        try:
            plan = migration_plan(path, vocabulary)
            if plan is not None:
                plans.append(plan)
        except (ValueError, OSError) as exc:
            unsupported.append((path, str(exc)))
    print(f"[{'APPLY' if args.apply else 'CHECK'}] edge migration: {len(plans)} note(s) need migration")
    if unsupported:
        for path, reason in unsupported:
            print(f"[SKIP] {reason}: {path.relative_to(vault)}", file=sys.stderr)
        print('Refusing migration: unsupported notes need review; no files written.', file=sys.stderr)
        return 1
    if args.apply:
        from repair_io import apply_plans
        if not apply_plans(plans, vault):
            return 1
        print(f'  Wrote {len(plans)} note(s).')
    else:
        for path, _, _, notices in plans:
            print(f'  WOULD MIGRATE {path.relative_to(vault)}')
            for notice in notices:
                print(f'    {notice}')
    return 1 if args.check and plans else 0


if __name__ == "__main__":
    sys.exit(main())
