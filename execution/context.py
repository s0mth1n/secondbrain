#!/usr/bin/env python3
"""
context.py
Unified, bounded agent context generator.
Injects:
1. Agent Baton & Pending Handoffs (<300 tokens)
2. Scoped active architectural decisions & lessons (<800 tokens)
3. Warnings for superseded/stale related knowledge
4. Project AST repomap and profile (<1400 tokens)
Enforces strict token limits to prevent LLM context-window bloat and hallucination.
"""

import os
import glob
import json
import re
import sqlite3
import argparse
import subprocess
from datetime import datetime, timezone
from pathlib import Path

_script_dir = Path(__file__).resolve().parent
_repo_root = _script_dir.parent
_default_vault = _repo_root if (_repo_root / "INDEX.md").exists() else Path.home() / "secondbrain"
VAULT_DIR = Path(os.environ.get("SECOND_BRAIN_DIR") or _default_vault)
RELAY_DIR = os.path.join(VAULT_DIR, "relay")
BATONS_DIR = os.path.join(RELAY_DIR, "batons")
PROJECTS_DIR = os.path.join(VAULT_DIR, "context", "projects")
BRAIN_DIR = os.path.join(VAULT_DIR, "brain")
DB_PATH = os.path.join(VAULT_DIR, ".secondbrain", "vault.fts5.db")


def estimate_tokens(text: str) -> int:
    # Standard heuristic: ~4 chars per token for English/code
    return len(text) // 4


def detect_default_agent() -> str:
    if os.environ.get("AGENT_NAME"):
        return os.environ["AGENT_NAME"]
    if os.environ.get("HERMES_AGENT") or os.environ.get("HERMES_HOME"):
        return "hermes"
    return "antigravity"


def get_agent_baton(agent_name: str) -> str:
    if not agent_name:
        return ""
    baton_file = os.path.join(BATONS_DIR, f"{agent_name.lower()}.md")
    if os.path.isfile(baton_file):
        try:
            with open(baton_file, "r", encoding="utf-8") as fp:
                return fp.read().strip()
        except OSError:
            pass
    return ""


def baton_metadata(baton: str) -> dict:
    project = ""
    updated = ""
    match = re.search(
        r"^- \*\*Active Project\*\*:\s*`?([^`\n]+)`?\s*$",
        baton,
        re.MULTILINE,
    )
    if match:
        project = match.group(1).strip()
    match = re.search(r"^- \*\*Last Updated\*\*:\s*([^\n]+)", baton, re.MULTILINE)
    if match:
        updated = match.group(1).strip()
    return {"project": project, "updated": updated}


def baton_is_usable(baton: str, project_name: str, max_age_hours: int = 48) -> bool:
    metadata = baton_metadata(baton)
    baton_project = metadata["project"].lower().replace("_", "-")
    requested_project = project_name.lower().replace("_", "-")
    if not baton_project or baton_project != requested_project:
        return False
    if metadata["updated"]:
        try:
            stamp = datetime.fromisoformat(metadata["updated"].replace("Z", "+00:00"))
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=timezone.utc)
            age = datetime.now(timezone.utc) - stamp.astimezone(timezone.utc)
            age_seconds = age.total_seconds()
            return 0 <= age_seconds <= max_age_hours * 3600
        except ValueError:
            return False
    return False


def get_project_capsule(project_name: str) -> str:
    capsule_sh = os.path.join(VAULT_DIR, "execution", "context-capsule.sh")
    if os.path.isfile(capsule_sh):
        res = subprocess.run([capsule_sh, project_name, "--no-relay"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        if res.returncode == 0:
            return res.stdout.strip()
    # Fallback to direct file read
    target_md = os.path.join(PROJECTS_DIR, f"{project_name}.md")
    if os.path.isfile(target_md):
        with open(target_md, "r", encoding="utf-8") as fp:
            return fp.read().strip()
    return ""


def get_scoped_knowledge(project_name: str, max_items: int = 3):
    """
    Finds active decisions and lessons matching project_name in scope or tags.
    Prioritizes SQLite index if available; falls back to filesystem walk.
    """
    active_notes = []
    superseded_notes = []
    proj_lower = project_name.lower().replace("_", "-")
    base_proj = re.sub(r"[-_]v\d+$", "", proj_lower)

    if os.path.isfile(DB_PATH):
        try:
            conn = sqlite3.connect(DB_PATH)
            conn.row_factory = sqlite3.Row
            q1 = f"%{proj_lower}%"
            q2 = f"%{base_proj}%"
            rows = conn.execute("""
                SELECT path, title, truth_state, stale_after, content
                FROM vault
                WHERE plane = 'institutional'
                  AND LOWER(TRIM(COALESCE(truth_state, '')))
                      IN ('active', 'current', '', 'superseded')
                  AND (path LIKE ? OR tags LIKE ? OR title LIKE ?
                       OR path LIKE ? OR tags LIKE ? OR title LIKE ?)
                ORDER BY (CASE WHEN truth_state = 'superseded' THEN 1 ELSE 0 END) ASC
                LIMIT 12
            """, (q1, q1, q1, q2, q2, q2)).fetchall()
            conn.close()

            for r in rows:
                content = r["content"]
                fm_match = re.match(r"^---\n(.*?)\n---", content, re.DOTALL)
                body = content[fm_match.end():].strip() if fm_match else content
                summary_lines = []
                for line in body.splitlines():
                    if line.startswith("#"):
                        continue
                    if line.strip():
                        summary_lines.append(line.strip())
                    if len(summary_lines) >= 3:
                        break
                excerpt = " ".join(summary_lines)[:250]
                truth_state = (r["truth_state"] or "active").strip().lower()

                note_info = {
                    "file": r["path"],
                    "title": r["title"],
                    "truth_state": truth_state,
                    "stale_after": r["stale_after"] or "",
                    "excerpt": excerpt
                }

                if truth_state == "superseded":
                    superseded_notes.append(note_info)
                elif truth_state in ("active", "current", ""):
                    active_notes.append(note_info)

            return active_notes[:max_items], superseded_notes[:max_items]
        except (sqlite3.Error, OSError):
            pass

    # Fallback to filesystem scan
    for category in ["decisions", "lessons", "notes"]:
        cat_dir = os.path.join(BRAIN_DIR, category)
        if not os.path.isdir(cat_dir):
            continue
        for f in sorted(glob.glob(os.path.join(cat_dir, "*.md"))):
            try:
                with open(f, "r", encoding="utf-8") as fp:
                    content = fp.read()
            except OSError:
                continue

            fm_match = re.match(r"^---\n(.*?)\n---", content, re.DOTALL)
            if not fm_match:
                continue
            fm = fm_match.group(1)

            scope_m = re.search(r"scope:\s*[\"']?([^\"'\n]+)[\"']?", fm, re.IGNORECASE)
            tags_m = re.findall(r"-\s*([a-zA-Z0-9_-]+)", fm)

            matches_proj = False
            for p in (proj_lower, base_proj):
                if scope_m and p in scope_m.group(1).lower().replace("_", "-"):
                    matches_proj = True
                    break
                elif any(p in t.lower().replace("_", "-") for t in tags_m):
                    matches_proj = True
                    break

            if not matches_proj:
                continue

            title_m = re.search(r"title:\s*[\"']?([^\"'\n]+)[\"']?", fm)
            title = title_m.group(1) if title_m else os.path.basename(f)
            truth_m = re.search(r"^truth_state:[ \t]*(.*)$", fm, re.MULTILINE)
            truth_state = truth_m.group(1).strip().strip("\"'").lower() if truth_m else "active"

            stale_m = re.search(r"^stale_after:[ \t]*(.*)$", fm, re.MULTILINE)
            stale_after = stale_m.group(1).strip().strip("\"'") if stale_m else ""

            body = content[fm_match.end():].strip()
            summary_lines = []
            for line in body.splitlines():
                if line.startswith("#"):
                    continue
                if line.strip():
                    summary_lines.append(line.strip())
                if len(summary_lines) >= 3:
                    break
            excerpt = " ".join(summary_lines)[:250]

            note_info = {
                "file": os.path.relpath(f, VAULT_DIR),
                "title": title,
                "truth_state": truth_state,
                "stale_after": stale_after,
                "excerpt": excerpt
            }

            if truth_state == "superseded":
                superseded_notes.append(note_info)
            elif truth_state in ("active", "current", ""):
                active_notes.append(note_info)

    return active_notes[:max_items], superseded_notes[:max_items]


def truncate_clean_lines(text: str, max_chars: int, truncation_suffix: str) -> str:
    """Truncates text at clean newline boundaries rather than slicing mid-word."""
    if len(text) <= max_chars:
        return text
    if max_chars <= len(truncation_suffix) + 2:
        return text[:max_chars]
    lines = text.splitlines()
    accum = []
    char_count = 0
    for line in lines:
        if char_count + len(line) + 1 > max_chars:
            break
        accum.append(line)
        char_count += len(line) + 1
    return "\n".join(accum) + "\n\n" + truncation_suffix


def assemble_context(project: str, agent: str, max_tokens: int = 2500) -> str:
    sections = []

    sections.append(f"# Agent Context Pack: `{project}`")
    sections.append(f"> Auto-generated bounded working context. Budget: ~{max_tokens} tokens.\n")

    # 1. Agent Baton & Handoffs
    baton = get_agent_baton(agent)
    if baton:
        if baton_is_usable(baton, project):
            sections.append("## Active Agent Baton")
            sections.append(baton)
            sections.append("\n---\n")
        else:
            sections.append(
                "[STALE BATON OMITTED] Baton is stale or belongs to another project."
            )
            sections.append("")

    # 2. Scoped Knowledge & Superseded Warnings
    active_k, superseded_k = get_scoped_knowledge(project)

    if superseded_k:
        sections.append("### [SUPERSEDED ARCHITECTURAL PATTERNS - DO NOT USE]")
        for sk in superseded_k:
            sections.append(f"- **[SUPERSEDED]** `[[{sk['file']}]]`: *{sk['title']}*")
            sections.append(f"  *Prior concept: {sk['excerpt']}*")
        sections.append("")

    if active_k:
        sections.append("### Active Architectural Decisions & Lessons")
        for ak in active_k:
            sections.append(f"- **`[[{ak['file']}]]`**: **{ak['title']}**")
            if str(ak.get("stale_after") or "").strip():
                # Preserve the source field without guessing expiry, truth or
                # temporal validity from it (including unparsed custom values).
                value = json.dumps(ak['stale_after'], ensure_ascii=False)
                value = value.replace("<", "&lt;").replace(">", "&gt;")
                value = re.sub(r"([`*_[\]])", r"\\\1", value)
                sections.append(f"  stale_after: {value} "
                                "(freshness metadata, not fact validity)")
            sections.append(f"  {ak['excerpt']}")
        sections.append("\n---\n")

    # 3. Project Capsule (AST Repomap & Tech Stack)
    capsule = get_project_capsule(project)
    if capsule:
        if not capsule.lstrip().startswith("#"):
            sections.append("## Project Capsule & Repomap")
        sections.append(capsule)

    full_text = "\n".join(sections)
    current_tokens = estimate_tokens(full_text)

    # Apply the final hard ceiling after every section has been assembled.
    # The previous minimum 800-character allowance could exceed small budgets.
    if current_tokens > max_tokens:
        marker = (
            f"... [Context truncated to {max_tokens} tokens. "
            f"Run 'sb capsule {project}' for full architecture] ..."
        )
        remaining_chars = max(0, max_tokens * 4 - len(marker) - 2)
        full_text = truncate_clean_lines(full_text, remaining_chars, marker)
    return full_text


def main():
    parser = argparse.ArgumentParser(
        description="Bounded agent context injection generator."
    )
    parser.add_argument(
        "project",
        help="Name of project (e.g. drishya_v2, secondbrain, pipecd)",
    )
    parser.add_argument(
        "--agent",
        default=detect_default_agent(),
        help="Active agent name (default: auto-detected)",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=2500,
        help="Strict token ceiling (default: 2500)",
    )
    args = parser.parse_args()

    context_str = assemble_context(args.project, args.agent, args.max_tokens)
    print(context_str)


if __name__ == "__main__":
    main()
