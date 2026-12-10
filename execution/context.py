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
import sys
import hashlib
import glob
import json
import re
import sqlite3
import stat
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
        except OSError as exc:
            # A baton that exists but cannot be read is not the same as no baton:
            # say which it was instead of handing back an empty baton.
            print(f"[WARN] baton {baton_file} exists but could not be read "
                  f"({type(exc).__name__}); continuing with no baton", file=sys.stderr)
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
    capsule_sh = str(_script_dir / "context-capsule.sh")
    if os.path.isfile(capsule_sh):
        try:
            res = subprocess.run([capsule_sh, "--no-relay", "--", project_name],
                                 env={**os.environ, "SECOND_BRAIN_DIR": str(VAULT_DIR)},
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        except OSError:
            # Treat only launch/system failure like an unavailable helper.
            # Never execute through another interpreter to bypass permissions.
            pass
        else:
            if res.returncode == 0:
                return res.stdout.strip()
    # Fallback to direct file read
    target_md = os.path.join(PROJECTS_DIR, f"{project_name}.md")
    if os.path.isfile(target_md):
        with open(target_md, "r", encoding="utf-8") as fp:
            return fp.read().strip()
    return ""


# Indexed startup validates discovered candidates until both quotas settle
# or candidates exhaust. Each selected source is read once, up to 1 MiB.
# This is not index repair or discovery of newly eligible unindexed notes.
STARTUP_NOTE_MAX_BYTES = 1024 * 1024


def _read_startup_note(rel_path):
    parts = Path(rel_path).parts
    if (not parts or parts[0] != "brain" or os.path.isabs(rel_path)
            or any(p in (".", "..") or p.startswith(".") for p in parts)
            or not rel_path.endswith(".md")):
        raise OSError("invalid startup note path")
    # The configured vault may itself be a symlink. Resolve only this
    # explicit root, then keep descendant components on NOFOLLOW opens.
    root = os.path.realpath(VAULT_DIR)
    expected = os.stat(root, follow_symlinks=False)
    dfd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        opened = os.fstat(dfd)
        if (opened.st_dev, opened.st_ino) != (expected.st_dev, expected.st_ino):
            raise OSError("startup vault root changed before open")
        for part in parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                            dir_fd=dfd)
            os.close(dfd)
            dfd = child
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                     dir_fd=dfd)
        with os.fdopen(fd, "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise OSError("startup note is not regular")
            data = stream.read(STARTUP_NOTE_MAX_BYTES + 1)
            if len(data) > STARTUP_NOTE_MAX_BYTES:
                raise OSError("startup note exceeds byte limit")
            return data.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    finally:
        os.close(dfd)


def _tag_tokens(value, split_commas=True, reject_unmatched_closing=False):
    """Split common flow/scalar syntax without splitting quoted commas/comments.

    Returns None for malformed quotes or unsupported nested YAML, rather than
    interpreting fragments as tags. This is not a general YAML loader.
    """
    parts = []
    token = []
    quote = None
    nesting = []
    i = 0
    while i < len(value):
        char = value[i]
        if quote:
            token.append(char)
            if quote == '"' and char == '\\':
                i += 1
                if i >= len(value):
                    return None
                token.append(value[i])
            elif char == quote:
                if quote == "'" and i + 1 < len(value) and value[i + 1] == "'":
                    i += 1
                    token.append(value[i])
                else:
                    quote = None
        elif char in ("'", '"') and (not ''.join(token).strip() or
                (nesting and ''.join(token).rstrip()[-1:] in ('[', '{', ',', ':'))):
            quote = char
            token.append(char)
        elif char == '#' and (i == 0 or value[i - 1].isspace()):
            break
        elif char in '[{':
            nesting.append(char)
            token.append(char)
        elif char in ']}' and nesting:
            if (nesting[-1], char) not in (('[', ']'), ('{', '}')):
                return None
            nesting.pop()
            token.append(char)
        elif char in ']}' and reject_unmatched_closing:
            return None
        elif char == ',' and split_commas and not nesting:
            parts.append(''.join(token).strip())
            token = []
        else:
            token.append(char)
        i += 1
    if quote or nesting:
        return None
    parts.append(''.join(token).strip())
    return parts


def _tag_scalar(value):
    value = value.strip()
    if not value:
        return None
    if value.startswith('"'):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, str) else None
        except ValueError:
            return None
    if value.startswith("'"):
        if not re.fullmatch(r"'(?:[^']|'')*'", value):
            return None
        return value[1:-1].replace("''", "'")
    if value.startswith(('&', '*', '!', '|', '>', '[', '{', ']', '}')) or ': ' in value:
        return None
    return value


def _startup_tags(frontmatter):
    """Bounded top-level field grammar, not general YAML semantics."""
    tags = []
    in_tags = False
    for line in frontmatter.split("\n"):
        if line.startswith('tags:'):
            raw = line.split(':', 1)[1].strip()
            if raw.startswith('['):
                # Find the closing bracket outside quotes by tokenizing the
                # whole value. Trailing comment is removed by the scanner.
                whole = _tag_tokens(raw, split_commas=False, reject_unmatched_closing=True)
                value = whole[0] if whole and len(whole) == 1 else ""
                tokens = _tag_tokens(value[1:-1]) if value.endswith(']') else None
                if tokens is not None:
                    values = [_tag_scalar(item) for item in tokens if item]
                    tags.extend(item for item in values if item is not None)
                in_tags = False
            else:
                tokens = _tag_tokens(raw, split_commas=False)
                value = _tag_scalar(tokens[0]) if tokens and len(tokens) == 1 else None
                if value is not None:
                    tags.append(value)
                in_tags = not raw or raw.startswith('#')
            continue
        if not in_tags or not line.strip() or line.lstrip().startswith('#'):
            continue
        if re.match(r'^\s*-\s+', line):
            tokens = _tag_tokens(re.sub(r'^\s*-\s+', '', line).strip(), split_commas=False)
            value = _tag_scalar(tokens[0]) if tokens and len(tokens) == 1 else None
            if value is not None:
                tags.append(value)
        else:
            in_tags = False
    return tags


def _startup_last_scalar(frontmatter, field, default=""):
    value = default
    for line in frontmatter.split("\n"):
        if line.startswith(field + ":"):
            value = line.split(":", 1)[1].strip().strip("\"'")
    return value


def _startup_truth_state(value):
    """Recognize outside comments on known simple states, retaining legacy fallback."""
    match = re.fullmatch(
        r"[ \t]*(?:(active|current|superseded|deprecated)|"
        r"([\"'])(active|current|superseded|deprecated)\2)[ \t]+#[^\n]*", value, re.IGNORECASE | re.ASCII)
    if match:
        return (match.group(1) or match.group(3)).lower()
    return value.strip().strip("\"'").lower()


def _startup_last_truth_state(frontmatter):
    value = "active"
    for line in frontmatter.split("\n"):
        if line.startswith("truth_state:"):
            value = _startup_truth_state(line.split(":", 1)[1])
    return value


def _startup_title(frontmatter, default):
    """Last complete physical-LF title scalar, without YAML interpretation."""
    title = default
    for line in frontmatter.split("\n"):
        if line.startswith("title:"):
            title = line.split(":", 1)[1].strip().strip("\"'")
    return title


def _changed_startup_note(content, rel_path, project_names):
    """Re-evaluate changed source metadata, never infer validity from time."""
    fm_match = re.match(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|$)", content, re.DOTALL)
    if fm_match is None and re.match(r"\A---[ \t]*(?:\n|$)", content):
        # An unfinished metadata edit is not an active plain note. Do not
        # reinterpret its unparsed truth-state text as body/default active.
        return None
    fm = fm_match.group(1) if fm_match else ""
    title = _startup_title(fm, Path(rel_path).stem)
    fields = (rel_path, title, _fallback_startup_scope(fm, ignore_case=False), *_startup_tags(fm))
    if not any(p in value.lower().replace("_", "-")
               for p in project_names for value in fields):
        return None
    body = content[fm_match.end():] if fm_match else content
    lines = [line.strip() for line in body.splitlines()
             if line.strip() and not line.startswith("#")]
    return {"file": rel_path, "title": title,
            "truth_state": _startup_last_truth_state(fm),
            "stale_after": _startup_last_scalar(fm, "stale_after"),
            "excerpt": " ".join(lines[:3])[:250]}


def _indexed_startup_scope(content):
    """Discover simple scope from existing indexed text, not body examples."""
    match = re.match(r'\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|$)', content or '', re.DOTALL)
    if not match:
        return ''
    return _fallback_startup_scope(match.group(1), ignore_case=False).lower().replace('_', '-')


def _fallback_startup_scope(frontmatter, *, ignore_case=True):
    """Legacy inline scope, plus an isolated indented scalar continuation."""
    lines = frontmatter.split("\n")
    for position, line in enumerate(lines):
        match = re.match(r"^scope:[ \t]*(.*)$", line, re.IGNORECASE if ignore_case else 0)
        if not match:
            continue
        value = match.group(1).strip()
        if value and not re.fullmatch(r"[|>](?:[1-9][+-]?|[+-][1-9]?)?(?:[ \t]+#.*)?", value):
            return value.strip("\"'")
        block = [line]
        for continuation in lines[position + 1:]:
            if continuation.strip() and not continuation.startswith((' ', '\t')):
                break
            block.append(continuation)
        try:
            import yaml
        except ImportError:
            return ''
        # Consume only a one-field scalar mapping. Do not construct dates,
        # integers, aliases or collections from note metadata.
        source = '\n'.join(block)
        # Limit accelerated scanning to a restricted word/space scalar subset. YAML
        # backends disagree on tabs and some punctuation/control sequences;
        # preserve the Python scanner for all other syntax, never drop it.
        simple = re.fullmatch(r"scope:[ ]*(?:[|>](?:[1-9][+-]?|[+-][1-9]?)?)?\n[ \w\n\"'-]*", source, re.IGNORECASE)
        loader = getattr(yaml, 'CSafeLoader', yaml.SafeLoader) if simple else yaml.SafeLoader
        events = yaml.parse(source, Loader=loader)
        try:
            expected = (yaml.events.StreamStartEvent, yaml.events.DocumentStartEvent,
                        yaml.events.MappingStartEvent, yaml.events.ScalarEvent,
                        yaml.events.ScalarEvent, yaml.events.MappingEndEvent,
                        yaml.events.DocumentEndEvent, yaml.events.StreamEndEvent)
            value_event = None
            for index, event_type in enumerate(expected):
                event = next(events)
                if not isinstance(event, event_type):
                    return ''
                if index == 4:
                    value_event = event
            # Project selectors are textual identifiers, including names
            # such as 42, yes and dates. Never construct implicit YAML types.
            return (value_event.value if value_event.tag in
                    (None, 'tag:yaml.org,2002:str') else '')
        except (yaml.YAMLError, ValueError, RecursionError, StopIteration):
            return ''
        finally:
            events.close()
    return ''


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
            try:
                conn.row_factory = sqlite3.Row
                # Old/hand-built indexes remain readable. Only use materialized
                # scope when version and content digest match this exact row.
                has_scopes = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='startup_scopes'").fetchone()
                def scope_matches(content, cached_scope, digest, version):
                    if (version == 2 and isinstance(cached_scope, str)
                            and isinstance(content, str)
                            and digest == hashlib.sha256(content.encode('utf-8')).hexdigest()):
                        scope = cached_scope
                    else:
                        scope = _indexed_startup_scope(content)
                    return proj_lower in scope or base_proj in scope
                conn.create_function('startup_scope_matches', 4, scope_matches)
                scope_args = ("content, s.scope, s.content_sha256, s.parser_version"
                              if has_scopes else "content, NULL, NULL, NULL")
                scope_join = "LEFT JOIN startup_scopes s ON s.path = vault.path" if has_scopes else ""
                # Project names are literal substring selectors, not LIKE syntax.
                def like_literal(value):
                    return '%' + value.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
                q1 = like_literal(proj_lower)
                q2 = like_literal(base_proj)
                rows = conn.execute(f"""
                    SELECT vault.path AS path, title, truth_state, stale_after, content
                    FROM vault {scope_join}
                    WHERE plane = 'institutional'
                      AND LOWER(TRIM(COALESCE(truth_state, '')))
                          IN ('active', 'current', '', 'superseded')
                      AND (vault.path LIKE ? ESCAPE '\\' OR tags LIKE ? ESCAPE '\\' OR title LIKE ? ESCAPE '\\'
                           OR vault.path LIKE ? ESCAPE '\\' OR tags LIKE ? ESCAPE '\\' OR title LIKE ? ESCAPE '\\'
                           OR startup_scope_matches({scope_args}))
                    ORDER BY (CASE WHEN truth_state = 'superseded' THEN 1 ELSE 0 END) ASC
                """, (q1, q1, q1, q2, q2, q2))

                def retain(bucket, note):
                    # Keep legacy negative slicing; nonnegative quotas need only
                    # their first items while the other section is still pending.
                    if max_items < 0 or len(bucket) < max_items:
                        bucket.append(note)

                for r in rows:
                    if max_items >= 0 and len(active_notes) >= max_items and len(superseded_notes) >= max_items:
                        break
                    try:
                        content = _read_startup_note(r["path"])
                    except (OSError, UnicodeError, ValueError):
                        continue
                    if content != r["content"]:
                        current = _changed_startup_note(content, r["path"],
                                                        (proj_lower, base_proj))
                        if current is not None:
                            state = current["truth_state"]
                            if state == "superseded":
                                retain(superseded_notes, current)
                            elif state in ("active", "current", ""):
                                retain(active_notes, current)
                        continue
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
                        retain(superseded_notes, note_info)
                    elif truth_state in ("active", "current", ""):
                        retain(active_notes, note_info)

            finally:
                conn.close()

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
                content = _read_startup_note(os.path.relpath(f, VAULT_DIR))
            except (OSError, UnicodeError, ValueError):
                continue

            fm_match = re.match(r"^---\n(.*?)\n---", content, re.DOTALL)
            if not fm_match:
                continue
            fm = fm_match.group(1)

            scope = _fallback_startup_scope(fm)
            tags_m = _startup_tags(fm)

            matches_proj = False
            for p in (proj_lower, base_proj):
                if scope and p in scope.lower().replace("_", "-"):
                    matches_proj = True
                    break
                elif any(p in t.lower().replace("_", "-") for t in tags_m):
                    matches_proj = True
                    break

            if not matches_proj:
                continue

            title = _startup_title(fm, os.path.basename(f))
            truth_state = _startup_last_truth_state(fm)
            stale_after = _startup_last_scalar(fm, "stale_after")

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
