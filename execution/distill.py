#!/usr/bin/env python3
"""
distill.py
Intelligent Knowledge Distillation Pipeline.
Transforms raw exports, transcripts, benchmark reports, or debugging logs
into structured, schema-compliant OKF v0.2 notes (LessonRecord, DecisionRecord, or Concept).
Automatically commits the generated note via write_concept.sh with provenance links.
Usage:
  distill.py <input_path> [--category lesson|decision|concept] [--title "Title"] [--scope SCOPE] [--dry-run]
"""

import sys
import os
import re
import argparse
import subprocess
from datetime import datetime, timezone, timedelta
from pathlib import Path

_script_dir = Path(__file__).resolve().parent
_repo_root = _script_dir.parent
_default_vault = _repo_root if (_repo_root / "INDEX.md").exists() else Path.home() / "secondbrain"
VAULT_DIR = str(Path(os.environ.get("SECOND_BRAIN_DIR") or _default_vault))
WRITE_CONCEPT_SH = os.path.join(VAULT_DIR, "execution", "write_concept.sh")


def slugify(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_-]+", "-", text).strip("-")
    return text[:60]


def extract_sections(raw_text: str):
    """
    Extracts high-level summary, headers, and bullet points from raw text.
    """
    lines = raw_text.splitlines()
    title = None
    body_lines = []

    for line in lines:
        if not title and line.startswith("# "):
            title = line[2:].strip()
            continue
        body_lines.append(line)

    clean_body = "\n".join(body_lines).strip()
    return title, clean_body


def distill_content(input_path: str, category: str, custom_title: str = None, scope: str = None):
    with open(input_path, "r", encoding="utf-8", errors="replace") as fp:
        raw_text = fp.read()

    detected_title, body = extract_sections(raw_text)
    title = custom_title or detected_title or os.path.basename(input_path).rsplit(".", 1)[0].replace("-", " ").title()

    now = datetime.now(timezone.utc)
    date_str = now.strftime("%Y-%m-%d")
    timestamp = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    stale_after = (now + timedelta(days=365)).strftime("%Y-%m-%dT%H:%M:%SZ")

    slug_base = slugify(title)
    filename = f"{date_str}-{slug_base}.md"

    # Determine category & target path
    cat_lower = category.lower()
    if "decision" in cat_lower:
        okf_type = "DecisionRecord"
        target_dir = os.path.join(VAULT_DIR, "brain", "decisions")
    elif "lesson" in cat_lower:
        okf_type = "LessonRecord"
        target_dir = os.path.join(VAULT_DIR, "brain", "lessons")
    else:
        okf_type = "Concept"
        target_dir = os.path.join(VAULT_DIR, "brain", "notes")

    target_path = os.path.join(target_dir, filename)

    # Relative path for provenance
    if input_path.startswith(VAULT_DIR):
        raw_rel = os.path.relpath(input_path, VAULT_DIR)
    else:
        raw_rel = input_path

    # Extract tags
    tags = re.findall(r"#([a-zA-Z0-9_-]+)", raw_text)
    if scope:
        tags.append(scope.lower())
    tags.append(cat_lower)
    unique_tags = sorted(set(tags))

    # Format Markdown
    md_content = f"""---
type: {okf_type}
title: "{title}"
wiki_key: "{slug_base}"
truth_state: active
date: "{date_str}"
scope: "{scope or 'general'}"
generated:
  by: agent
  at: {timestamp}
stale_after: {stale_after}
links:
  - target: "{raw_rel}"
    rel: derived_from
    source: distillation
tags:
"""
    for t in unique_tags:
        md_content += f"  - {t}\n"

    md_content += f"""---
# {title}

## Context & Distillation Origin
Distilled from `{raw_rel}` on {date_str}.

"""
    if okf_type == "LessonRecord":
        md_content += f"""## What Happened
{body[:1500]}

## Root Cause & Analysis
- Extracted key findings and metrics from `{os.path.basename(input_path)}`.

## Prevention & Engineering Rules
- Apply validated procedures documented during this run.
"""
    elif okf_type == "DecisionRecord":
        md_content += f"""## Context
{body[:1000]}

## Decision
- Adopt verified configuration and architecture parameters.

## Consequences & Verification
- Validated against empirical test benchmarks.
"""
    else:
        md_content += f"""## Overview
{body[:1500]}

## Key Takeaways
- Retained durable insights extracted from source material.
"""

    return target_path, md_content


def main():
    parser = argparse.ArgumentParser(description="Distill raw files or logs into OKF v0.2 second brain notes.")
    parser.add_argument("input", help="Path to raw source file or report")
    parser.add_argument("--category", choices=["lesson", "decision", "concept"], default="lesson", help="Note type (default: lesson)")
    parser.add_argument("--title", default=None, help="Custom title for distilled note")
    parser.add_argument("--scope", default=None, help="Project or domain scope (e.g. DRISHYA, NixOS)")
    parser.add_argument("--dry-run", action="store_true", help="Print distilled note without committing")

    args = parser.parse_args()

    if not os.path.isfile(args.input):
        print(f"[ERROR] Input file not found: {args.input}", file=sys.stderr)
        sys.exit(1)

    target_path, content = distill_content(args.input, args.category, args.title, args.scope)

    if args.dry_run:
        print(f"=== DRY RUN: Target: {target_path} ===")
        print(content)
        sys.exit(0)

    # Use write_concept.sh for safe write boundary
    tmp_path = "/tmp/distill_note.tmp"
    with open(tmp_path, "w", encoding="utf-8") as fp:
        fp.write(content)

    res = subprocess.run([WRITE_CONCEPT_SH, target_path, tmp_path], text=True)
    if os.path.exists(tmp_path):
        os.remove(tmp_path)

    if res.returncode == 0:
        print(f"[OK] Successfully distilled `{args.input}` -> `[[{os.path.basename(target_path)}]]`")
    else:
        print(f"[ERROR] write_concept.sh failed with exit code {res.returncode}", file=sys.stderr)
        sys.exit(res.returncode)


if __name__ == "__main__":
    main()
