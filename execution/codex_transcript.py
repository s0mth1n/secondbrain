"""Codex session rollout -> direct user/assistant evidence (read-only parser).

Used by the Codex PreCompact hook path (harness.py's pre_compress branch).
Codex hands PreCompact hooks a transcript_path pointing at the session's
rollout JSONL; this module turns that file into normalized {"role", "content"}
messages for checkpoint_transcript().

What is archived (direct evidence only):
- response_item payloads of type "message" with role "user" or "assistant",
  reduced to their text fragments.

What is excluded (never laundered into the archive as direct evidence):
- "compacted" lines: they hold the post-compaction REPLACEMENT history, i.e. a
  derived summary of earlier evidence
- retained_context, turn_context, token_usage_record, world_state,
  security_risk_score, event_msg, realtime_item, dynamic_tools_updated,
  inter_agent_communication* and session_meta (session_meta is used only for
  the identity cross-check, never archived)
- response_item payloads that are not plain messages: reasoning, tool calls
  and outputs, web search calls, additional_tools, inter-agent agent_message,
  and anything unknown
- user-role harness injections: environment context, AGENTS.md instructions,
  skill prompts, hook prompts, external-tool context, shell command echoes,
  notifications and legacy warnings, using the same markers Codex itself uses
  (codex-rs/core/src/context/*, event_mapping.rs, context-fragments,
  ext/skills; verified against openai/codex main @ e58bf8f5233b and tag
  rust-v0.129.0). Newer rollouts also carry per-fragment content_item_kinds
  metadata; when present and aligned it classifies fragments first and the
  text markers are a fallback.
- assistant messages Codex tags as Guardian deliveries (line metadata
  guardian_sources): harness-owned, not the model's own words
- image/audio fragments (counted, not archived)

Safety contract:
- read-only: the transcript is opened O_RDONLY|O_NOFOLLOW and never written
- the resolved path must be a rollout-*.jsonl file inside the sessions
  directory of $CODEX_HOME or ~/.codex; anything else raises RefusedTranscript
- the session_meta line must corroborate the hook payload's session_id (and
  agent_id, when present, must equal the transcript's own thread id); a
  mismatch raises RefusedTranscript and nothing is archived
- unknown line or payload types are skipped and counted, never fatal
- a torn final line, undecodable lines, byte/text caps and an over-long
  transcript yield complete=False with notes; callers must not present such a
  parse as a full archive (the parsed prefix itself stays truthful)

Upstream caveat: Codex documents the transcript format as not a stable
interface. This parser is additive-tolerant: unexpected shapes are skipped and
counted, so format drift degrades coverage instead of corrupting the archive.
"""

import json
import os
import re
import stat

MAX_ROLLOUT_BYTES = 64 * 1024 * 1024      # read at most this much of one rollout
MAX_MESSAGES = 100_000                    # keep at most this many messages
MAX_TEXT_BYTES = 32 * 1024 * 1024         # keep at most this much message text

_KIND = "kind"  # content_item_kinds entry shape is a plain string

# User-role harness injections: (open, close) marker pairs, matched
# case-insensitively on the trimmed fragment, mirroring Codex's
# matches_marked_text (start AND end must match).
_USER_CONTEXT_MARKERS = (
    ("<environment_context>", "</environment_context>"),
    ("# AGENTS.md instructions", "</INSTRUCTIONS>"),
    ("<skill>", "</skill>"),
    ("<user_shell_command>", "</user_shell_command>"),
    ("<turn_aborted>", "</turn_aborted>"),
    ("<subagent_notification>", "</subagent_notification>"),
    ("<recommended_plugins>", "</recommended_plugins>"),
    ("<agent_message_board_notification>", "</agent_message_board_notification>"),
)

# User-role injections Codex matches by custom logic: prefix match on the
# trimmed fragment is a conservative equivalent (may also exclude a genuine
# user message that happens to start with one of these; documented).
_USER_CONTEXT_PREFIXES = (
    "<external_",                    # additional context from tools/MCP (user role)
    "<hook_prompt",                  # hook-injected prompts (hook_run_id XML)
    "<codex_internal_context",       # internal model context (+ source attr)
    "<goal_context>",                # legacy goal context
    "Warning: The maximum number of unified exec processes you can keep open is",
    "Warning: apply_patch was requested via ",
    "Warning: Your account was flagged for potentially high-risk cyber activity",
)

# Harness/developer wrappers that can appear inside user-role messages
# (CONTEXTUAL_DEVELOPER_PREFIXES in codex-rs/core/src/event_mapping.rs),
# prefix-matched case-insensitively exactly as upstream does.
_DEV_CONTEXT_PREFIXES = (
    "<permissions instructions>",
    "Approved command prefix saved:",
    "<model_switch>",
    "<managed_developer_instructions>",
    "<persistent_mode>",
    "<apps_instructions>",
    "<collaboration_mode>",
    "<multi_agent_role>",
    "<multi_agent_mode>",
    "<environments_instructions>",
    "<git_attribution>",
    "<plugins_instructions>",
    "<realtime_conversation>",
    "<skills_instructions>",
    "<tools>",
    "<personality_spec>",
    "<token_budget>",
    "<context_window>",
    "<context_window_guidance>",
    "<rollout_budget>",
)

# Fragment kinds (harness-owned classifications) that still count as direct
# user evidence; everything else with metadata is harness-injected.
_USER_KIND_OK = ("", "unknown", "images.preparation_error",
                 "images.unsupported", "audio.unsupported")

_LINE_SKIP_TYPES = {
    "turn_context", "compacted", "retained_context", "token_usage_record",
    "world_state", "security_risk_score", "event_msg", "realtime_item",
    "dynamic_tools_updated", "inter_agent_communication",
    "inter_agent_communication_metadata",
}

_ITEM_SKIP_TYPES = {
    "reasoning", "function_call", "function_call_output", "local_shell_call",
    "custom_tool_call", "custom_tool_call_output", "web_search_call",
    "additional_tools", "agent_message", "ghost_snapshot",
}

_ROLLOUT_NAME = re.compile(r"^rollout-.+\.jsonl$")


class RefusedTranscript(Exception):
    """The transcript failed a safety or identity check; archive nothing."""


def _sessions_roots():
    roots = []
    home = os.environ.get("CODEX_HOME")
    candidates = [os.path.join(home, "sessions")] if home else []
    candidates.append(os.path.expanduser(os.path.join("~", ".codex", "sessions")))
    for cand in candidates:
        try:
            roots.append(os.path.realpath(cand))
        except OSError:
            continue
    return roots


def _resolve_transcript(path):
    """Validate the payload-supplied path; return the resolved absolute path."""
    if not path or not isinstance(path, str):
        raise RefusedTranscript("no transcript_path in hook payload")
    if not os.path.isabs(path):
        raise RefusedTranscript("transcript_path is not absolute")
    if os.path.islink(path):
        # Refuse the indirection outright; realpath + O_NOFOLLOW below are
        # defense in depth for components inside the sessions tree.
        raise RefusedTranscript("transcript path is a symlink")
    resolved = os.path.realpath(path)
    if not _ROLLOUT_NAME.match(os.path.basename(resolved)):
        raise RefusedTranscript("not a rollout-*.jsonl transcript")
    roots = _sessions_roots()
    if roots and not any(resolved == r or resolved.startswith(r + os.sep) for r in roots):
        raise RefusedTranscript("transcript path is outside the Codex sessions directory")
    return resolved


def _open_no_follow(resolved):
    try:
        # O_NONBLOCK keeps a FIFO (or other special file) at a rollout-named
        # path from blocking the hook on open; it is ignored for regular
        # files, and the fstat below refuses anything that is not regular.
        fd = os.open(resolved, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as exc:
        # ELOOP for a symlinked transcript, ENOENT for a missing one: both are
        # refusals, never parse attempts.
        raise RefusedTranscript(f"transcript cannot be opened safely: {type(exc).__name__}")
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise RefusedTranscript("transcript is not a regular file")
        return fd, st.st_size
    except Exception:
        os.close(fd)
        raise


def _fragment_text(item):
    if not isinstance(item, dict):
        return None
    t = item.get("type")
    if t in ("input_text", "output_text"):
        text = item.get("text")
        return text if isinstance(text, str) else ""
    return None


def _is_context_fragment(text):
    trimmed = text.strip()
    low = trimmed.lower()
    for start, end in _USER_CONTEXT_MARKERS:
        if low.startswith(start.lower()) and low.endswith(end.lower()):
            return True
    for prefix in _USER_CONTEXT_PREFIXES + _DEV_CONTEXT_PREFIXES:
        if low.startswith(prefix.lower()):
            return True
    return False


def _message_text(role, content, kinds):
    """Return (text, notes) for one message payload, or (None, notes)."""
    texts, dropped, media = [], 0, 0
    aligned = isinstance(kinds, list) and len(kinds) == len(content)
    for i, item in enumerate(content):
        if not isinstance(item, dict):
            dropped += 1
            continue
        t = item.get("type")
        if t in ("input_image", "input_audio"):
            media += 1
            continue
        text = _fragment_text(item)
        if text is None:
            dropped += 1
            continue
        if aligned:
            kind = kinds[i]
            kind = kind if isinstance(kind, str) else ""
            if role == "user" and not (kind.startswith("user.") or kind in _USER_KIND_OK):
                dropped += 1
                continue
        if role == "user" and _is_context_fragment(text):
            dropped += 1
            continue
        if text.strip():
            texts.append(text)
    notes = []
    if dropped:
        notes.append(f"{dropped} injected/non-text fragment(s) excluded")
    if media:
        notes.append(f"{media} media fragment(s) not archived")
    return ("\n".join(texts) if texts else None), notes


def parse_rollout(path, *, session_id, agent_id="", trigger=""):
    """Parse a Codex rollout into (messages, meta). Raises RefusedTranscript."""
    resolved = _resolve_transcript(path)
    fd, size = _open_no_follow(resolved)
    counts = {"user": 0, "assistant": 0, "lines_skipped": 0, "items_skipped": 0,
              "context_messages": 0, "media_messages": 0, "decode_errors": 0,
              "guardian": 0, "empty": 0, "unknown_line_types": 0,
              "unknown_item_types": 0}
    notes = []
    capped = size > MAX_ROLLOUT_BYTES
    if capped:
        notes.append(f"rollout exceeds {MAX_ROLLOUT_BYTES} bytes; only the leading "
                     "prefix was parsed")
    messages = []
    meta_ok = False
    thread_id = ""
    torn = False
    truncated = False
    text_bytes = 0
    try:
        with os.fdopen(fd, "rb", closefd=True) as f:
            raw = f.read(MAX_ROLLOUT_BYTES + 1)
    except OSError as exc:
        raise RefusedTranscript(f"transcript unreadable: {type(exc).__name__}")
    if len(raw) > MAX_ROLLOUT_BYTES:
        raw = raw[:MAX_ROLLOUT_BYTES]
        capped = True
    if raw and not raw.endswith(b"\n"):
        raw, last = raw.rsplit(b"\n", 1) if b"\n" in raw else (b"", raw)
        if last.strip():
            torn = True
    for line in raw.split(b"\n"):
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except ValueError:
            counts["decode_errors"] += 1
            continue
        if not isinstance(rec, dict):
            counts["decode_errors"] += 1
            continue
        rtype = rec.get("type")
        payload = rec.get("payload")
        if rtype == "session_meta":
            if meta_ok:
                counts["lines_skipped"] += 1
                continue
            meta_ok = True
            if not isinstance(payload, dict):
                raise RefusedTranscript("session_meta payload is not an object")
            thread_id = str(payload.get("id") or "")
            root_id = str(payload.get("session_id") or "")
            parent_id = str(payload.get("parent_thread_id") or "")
            allowed = {x for x in (thread_id, root_id, parent_id) if x}
            if session_id and session_id not in allowed:
                raise RefusedTranscript(
                    "hook session_id does not match the transcript's session metadata")
            if agent_id and agent_id != thread_id:
                raise RefusedTranscript(
                    "hook agent_id does not match the transcript's thread id")
            if thread_id and thread_id not in os.path.basename(resolved):
                notes.append("rollout filename does not embed the transcript thread id")
            continue
        if not meta_ok:
            # The first record of a rollout is always session_meta; anything
            # else means an unsupported schema.
            raise RefusedTranscript("first rollout record is not session_meta")
        if rtype == "response_item" and isinstance(payload, dict):
            itype = payload.get("type")
            if itype != "message":
                key = "items_skipped" if itype in _ITEM_SKIP_TYPES else "unknown_item_types"
                counts[key] += 1
                continue
            line_meta = rec.get("metadata")
            if isinstance(line_meta, dict) and line_meta.get("guardian_sources"):
                counts["guardian"] += 1
                continue
            role = payload.get("role")
            if role not in ("user", "assistant"):
                counts["items_skipped"] += 1
                continue
            content = payload.get("content")
            if not isinstance(content, list):
                counts["items_skipped"] += 1
                continue
            passthrough = payload.get("internal_chat_message_metadata_passthrough")
            kinds = (passthrough or {}).get("content_item_kinds") if isinstance(passthrough, dict) else None
            text, mnotes = _message_text(role, content, kinds)
            for n in mnotes:
                if n not in notes and len(notes) < 8:
                    notes.append(n)
            if "media fragment(s) not archived" in mnotes:
                counts["media_messages"] += 1
            if "injected/non-text fragment(s) excluded" in mnotes:
                counts["context_messages"] += 1
            if text is None:
                counts["empty"] += 1
                continue
            encoded = len(text.encode("utf-8"))
            if text_bytes + encoded > MAX_TEXT_BYTES or len(messages) >= MAX_MESSAGES:
                truncated = True
                break
            text_bytes += encoded
            msg = {"role": role, "content": text}
            ts = rec.get("timestamp")
            if isinstance(ts, str) and ts:
                msg["ts"] = ts
            messages.append(msg)
            counts[role] += 1
            continue
        if rtype in _LINE_SKIP_TYPES:
            counts["lines_skipped"] += 1
        else:
            counts["unknown_line_types"] += 1
    if not meta_ok:
        raise RefusedTranscript("no session_meta record found")
    if not session_id:
        # Caller should have caught this; never key an archive to nothing.
        raise RefusedTranscript("missing session identity")
    if torn:
        notes.append("torn final line dropped")
    if truncated:
        notes.append("message or text cap reached; tail not archived")
    if counts["decode_errors"]:
        notes.append(f"{counts['decode_errors']} undecodable line(s) skipped")
    if counts["unknown_line_types"]:
        notes.append(f"{counts['unknown_line_types']} unknown rollout line type(s) skipped")
    if counts["unknown_item_types"]:
        notes.append(f"{counts['unknown_item_types']} unknown response item type(s) skipped")
    complete = not (torn or truncated or capped or counts["decode_errors"])
    return messages, {
        "source": "codex-rollout",
        "complete": complete,
        "trigger": trigger or "",
        "transcript_thread_id": thread_id,
        "counts": counts,
        "notes": notes[:8],
    }
