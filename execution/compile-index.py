#!/usr/bin/env python3
"""
execution/compile-index.py
Compiles a deterministic, high-density, token-bounded boot index (BOOT_INDEX.md)
for secondbrain.

Features:
1. High signal density: 1 line per note extracted from OKF v0.2 frontmatter.
2. Deterministic categorization and sorting (by category, then date/slug).
3. Zero-dependency stdlib Python implementation.
4. Non-mutating '--check' mode for CI/pre-commit verification.
"""

import sys
import os
import re
import argparse
import stat
import json
from pathlib import Path
from typing import Dict, List, Tuple
from urllib.parse import quote

_script_dir = Path(__file__).resolve().parent
_repo_root = _script_dir.parent
_default_vault = _repo_root if (_repo_root / "INDEX.md").exists() else Path.home() / "secondbrain"
VAULT_PATH = str(Path(os.environ.get("SECOND_BRAIN_DIR") or _default_vault))
BOOT_INDEX_PATH = os.path.join(VAULT_PATH, "BOOT_INDEX.md")


def parse_frontmatter_metadata(raw: str, rel_path: str) -> Tuple[str, str, str, List[str]]:
    """Extracts title, note_type, truth_state, and tags from YAML frontmatter."""
    title = os.path.basename(rel_path)[:-3]
    truth_state = "current"
    note_type = "note"
    tags: List[str] = []

    fm_match = re.match(r"^---\n(.*?)\n---", raw, re.DOTALL)
    if fm_match:
        fm = fm_match.group(1)
        in_tags = False

        for line in fm.split("\n"):
            line_s = line.strip()
            if not line_s or line_s.startswith("#"):
                continue

            if line.startswith("title:"):
                value = line.split(":", 1)[1].strip()
                # new-note emits JSON-compatible double-quoted YAML titles.
                # Decode only a complete JSON string; legacy non-JSON forms
                # retain the existing quote-stripping fallback.
                title = value.strip("\"'")
                if value.startswith('"'):
                    try:
                        decoded = json.loads(value)
                    except ValueError:
                        pass
                    else:
                        if isinstance(decoded, str):
                            try:
                                decoded.encode('utf-8')
                            except UnicodeEncodeError:
                                pass  # Keep literal legacy text for lone surrogates.
                            else:
                                title = decoded
                in_tags = False
            elif line.startswith("type:"):
                note_type = line.split(":", 1)[1].strip().strip("\"'").lower()
                in_tags = False
            elif line.startswith("truth_state:"):
                truth_state = line.split(":", 1)[1].strip().strip("\"'").lower()
                in_tags = False
            elif line.startswith("tags:"):
                in_tags = True
                val = line.split(":", 1)[1].strip()
                if val.startswith("[") and val.endswith("]"):
                    items = [x.strip().strip("\"'") for x in val[1:-1].split(",") if x.strip()]
                    tags.extend(items)
                    in_tags = False
            elif line and not line.startswith(" ") and not line.startswith("\t") and not line.startswith("-"):
                in_tags = False

            if in_tags and line_s.startswith("-"):
                tag_val = line_s.lstrip("- ").strip("\"'")
                if tag_val and not tag_val.startswith("#"):
                    tags.append(tag_val)

    # Clean empty titles
    if not title.strip():
        title = os.path.basename(rel_path)[:-3]

    return title, note_type, truth_state, tags


def compile_boot_index(vault_path: str) -> str:
    """Scans brain/ and compiles the high-density catalog."""
    brain_dir = os.path.join(vault_path, "brain")
    categories: Dict[str, List[Tuple[str, str, str, str]]] = {
        "decisions": [],
        "lessons": [],
        "notes": [],
        "references": [],
        "ideas": [],
    }

    total_notes = 0
    current_notes = 0
    superseded_notes = 0
    for root, dirs, files in os.walk(brain_dir):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for f in sorted(files):
            if not f.endswith(".md") or f.lower() == "readme.md":
                continue
            abs_path = os.path.join(root, f)
            rel_path = os.path.relpath(abs_path, vault_path)
            slug = f[:-3]

            try:
                # A catalog source must resolve to an observed regular file.
                # Do not block on FIFOs or read device streams named *.md.
                if not stat.S_ISREG(os.stat(abs_path).st_mode):
                    continue
                with open(abs_path, "r", encoding="utf-8", errors="ignore") as fp:
                    raw = fp.read()
            except OSError:
                continue

            title, note_type, truth_state, tags = parse_frontmatter_metadata(raw, rel_path)
            
            # Skip superseded records or flag them
            if truth_state == "superseded":
                title = f"{title} (SUPERSEDED)"

            # Map directory to category
            parts = rel_path.split(os.sep)
            cat_key = parts[1] if len(parts) > 2 and parts[1] in categories else "notes"
            categories[cat_key].append((slug, title, rel_path, truth_state))
            total_notes += 1
            if truth_state == "superseded":
                superseded_notes += 1
            else:
                current_notes += 1

    # Sort each category: date-prefixed descending (newest first), non-dated ascending (A-Z)
    date_regex = re.compile(r"^\d{4}-\d{2}-\d{2}")
    for cat in categories:
        dated = [x for x in categories[cat] if date_regex.match(x[0])]
        non_dated = [x for x in categories[cat] if not date_regex.match(x[0])]
        dated.sort(key=lambda x: x[0], reverse=True)
        non_dated.sort(key=lambda x: x[0].lower())
        categories[cat] = dated + non_dated

    lines = [
        "# Second Brain — Boot Catalog",
        "<!-- Deterministically generated by execution/compile-index.py. Do not edit manually. -->",
        f"> **Vault**: `~/secondbrain` | **Total Records**: {total_notes} | **Current**: {current_notes} | **Superseded**: {superseded_notes} | **Retrieval**: `read_file` on hit or `sb search \"<query>\"`",
        "",
    ]

    section_titles = {
        "decisions": "Architectural Decisions",
        "lessons": "Operational Lessons & Invariants",
        "notes": "Domain Architecture & Notes",
        "references": "Technical References & Standards",
        "ideas": "Exploratory Ideas & Concepts",
    }

    for cat_key, section_name in section_titles.items():
        items = categories.get(cat_key, [])
        if not items:
            continue
        lines.append(f"### {section_name} ({len(items)})")
        for slug, title, _rel_path, _truth_state in items:
            # Display titles stay one catalog entry for non-LF readers too.
            # Parsed title identity remains unchanged.
            desc = re.sub(r"[\x00-\x1f\x7f\x85\u2028\u2029]", " ",
                          title if title != slug else slug)
            if any(char in slug for char in "]|#") or re.search(r"[\r\n\v\f\x1c-\x1e\x85\u2028\u2029]", slug):
                # A percent-encoded relative Markdown URL preserves the actual
                # filename bytes without exposing line breaks in wiki syntax.
                label = re.sub(r"[\r\n\v\f\x1c-\x1e\x85\u2028\u2029]", " ", slug)
                label = label.replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")
                target = quote(_rel_path.replace(os.sep, "/"), safe="/")
                lines.append(f"- [{label}]({target}): {desc}")
            else:
                lines.append(f"- [[{slug}]]: {desc}")
        lines.append("")

    return "\n".join(lines).strip() + "\n"


def main():
    parser = argparse.ArgumentParser(description="Compile or check secondbrain BOOT_INDEX.md")
    parser.add_argument("--check", action="store_true", help="Non-mutating check: exit 1 if on-disk BOOT_INDEX.md differs from compiled")
    parser.add_argument("--vault", default=VAULT_PATH, help="Path to secondbrain vault root")
    args = parser.parse_args()

    compiled = compile_boot_index(args.vault)
    target_file = os.path.join(args.vault, "BOOT_INDEX.md")

    if args.check:
        if not os.path.exists(target_file):
            print(f"[ERROR] BOOT_INDEX.md does not exist at {target_file}", file=sys.stderr)
            sys.exit(1)
        with open(target_file, "r", encoding="utf-8") as f:
            existing = f.read()
        if existing != compiled:
            print("[ERROR] BOOT_INDEX.md is out of date. Run 'sb boot-index' or 'sb clean' to update.", file=sys.stderr)
            sys.exit(1)
        print("[OK] BOOT_INDEX.md is synchronized with note frontmatter.")
        sys.exit(0)
    else:
        # Finish encoding before opening the existing catalog for replacement.
        # This is not an atomic filesystem write, but encoding cannot truncate it.
        encoded = compiled.encode('utf-8')
        with open(target_file, "wb") as f:
            f.write(encoded)
        print(f"[OK] Compiled BOOT_INDEX.md ({len(compiled)} bytes, {compiled.count(chr(10))} lines) at {target_file}")


if __name__ == "__main__":
    main()
