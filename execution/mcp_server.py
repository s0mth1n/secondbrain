#!/usr/bin/env python3
"""
execution/mcp_server.py
MCP (Model Context Protocol) stdio server exposing the secondbrain vault to
any agent harness that speaks MCP - Antigravity, Codex, Hermes, Claude Code
and others - so every harness reads and writes ONE shared memory store.

Transport: newline-delimited JSON-RPC 2.0 over stdio (the MCP stdio
transport). Nothing but protocol messages goes to stdout; diagnostics go to
stderr. Stdlib only - no third-party MCP package, no network, no keys.

Handshake: `initialize` negotiates the protocol version - if the client's
requested version is in SUPPORTED_PROTOCOL_VERSIONS it is used, otherwise
the server replies with its newest supported version (per the MCP
lifecycle, the client then decides whether it can continue). Every other
request before `initialize` is rejected with -32600; `initialize` twice is
rejected. Notifications (no id) get no response. Unknown methods get
-32601. Tool failures are returned as results with isError=true, never as
protocol errors, so clients can read the message.

Tools:
  memory_search   query the vault (BM25; read-only, no access logging)
  memory_read     read one note by path/title/wiki_key + its revision
  memory_capture  create a note: duplicate check, serialized write,
                  provenance log (store.py; never commits to git)
  memory_update   compare-and-swap update: requires the revision from
                  memory_read; a stale revision returns a conflict with the
                  current revision instead of overwriting another harness's
                  write
  memory_context  bounded context pack for a project (context.py)

Run directly (`sb mcp`) or register with a harness, e.g.:
  codex mcp add secondbrain -- /path/to/secondbrain/execution/sb mcp
See docs/adapters.md for per-harness setup and test status.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

_script_dir = Path(__file__).resolve().parent
sys.path.insert(0, str(_script_dir))
import store  # noqa: E402  (local sibling module)

# Newest first. Versions this server is written against; negotiation picks
# the client's version when supported, else the newest here.
SUPPORTED_PROTOCOL_VERSIONS = ["2025-06-18", "2025-03-26", "2024-11-05"]
SERVER_INFO = {"name": "secondbrain", "version": "1.0.0"}
VAULT = store.vault_root()
DEFAULT_ACTOR = os.environ.get("SB_ACTOR", "mcp")

TOOLS = [
    {
        "name": "memory_search",
        "description": "Search curated notes (BM25, read-only). Use status=active for current "
                       "notes; status=all includes historical notes, with explicit truth-state metadata.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query"},
                "limit": {"type": "integer", "default": 5},
                "plane": {"type": "string",
                          "enum": ["institutional", "procedural", "working", "all"]},
                "type": {"type": "string",
                         "description": "decision|lesson|note|reference|idea"},
                "tag": {"type": "string"},
                "strict": {"type": "boolean", "default": False,
                           "description": "Require every supplied lexical query term. Use short keywords; "
                                          "no OR relaxation or semantic inference. Default false."},
                "status": {"type": "string", "enum": ["active", "superseded", "deprecated", "all"],
                           "default": "all"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "memory_read",
        "description": "Read one note by vault-relative path, title, slug or "
                       "wiki_key. Returns the note and its current revision, "
                       "which memory_update requires.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string",
                         "description": "Vault-relative path, title, slug or wiki_key"},
            },
            "required": ["path"],
        },
    },
    {
        "name": "memory_capture",
        "description": "Save a new memory (decision, lesson, note, reference or "
                       "idea). Refuses when a note with the same title exists, "
                       "unless force is true; returns similar existing notes "
                       "worth checking first.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "type": {"type": "string",
                         "enum": ["decision", "lesson", "note", "reference", "idea"]},
                "slug": {"type": "string",
                         "description": "Short kebab-case identifier"},
                "title": {"type": "string"},
                "body": {"type": "string"},
                "tags": {"type": "array", "items": {"type": "string"}},
                "force": {"type": "boolean", "default": False},
                "actor": {"type": "string",
                          "description": "Harness/agent name recorded in the "
                                         "provenance log"},
            },
            "required": ["type", "slug", "body"],
        },
    },
    {
        "name": "memory_update",
        "description": "Update an existing note. Requires expected_revision "
                       "from memory_read; fails with the current revision when "
                       "another writer changed the note first. Pass exactly one "
                       "of content (full replace) or append (dated subsection).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Vault-relative path"},
                "expected_revision": {"type": "string"},
                "content": {"type": "string"},
                "append": {"type": "string"},
                "actor": {"type": "string"},
            },
            "required": ["path", "expected_revision"],
        },
    },
    {
        "name": "memory_context",
        "description": "Bounded context pack for a project: active decisions, "
                       "lessons, baton state and repomap under a token ceiling.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string"},
                "agent": {"type": "string"},
                "max_tokens": {"type": "integer", "default": 2500},
            },
            "required": ["project"],
        },
    },
]

# Explicit reviewed assertion operations only. No automatic recall/extraction.
_ASSERTION_OPS = {
    "assertion_subject": "subject", "assertion_put": "assert",
    "assertion_retract": "retract", "assertion_get": "get", "assertion_validate": "validate",
    "assertion_evidence": "evidence",
}
for _name, _op in _ASSERTION_OPS.items():
    _props = {"payload": {"type": "object"}, "request_id": {"type": "string"}, "actor": {"type": "string"}}
    _required = ["payload", "request_id"]
    if _op == "get":
        _props = {"subject_id": {"type": "string"}, "predicate": {"type": "string"},
                  "valid_at": {"type": "string"}, "limit": {"type": "integer"},
                  "max_bytes": {"type": "integer"}, "offset": {"type": "integer"}}
        _required = []
    elif _op == "evidence":
        _props = {"source_path": {"type": "string", "description": "Exact curated brain Markdown path"},
                  "quote": {"type": "string", "minLength": 1, "maxLength": 8000},
                  "expected_revision": {"type": ["string", "null"], "pattern": "^[0-9a-f]{16}$",
                                        "description": "Optional revision from memory_read; refuses context drift even if quote unchanged"},
                  "start_char": {"type": "integer", "minimum": 0,
                                 "description": "Optional exact raw Unicode char offset, required for repeated quote"}}
        _required = ["source_path", "quote"]
    elif _op == "validate":
        _props = {}; _required = []
    if _op == "subject":
        _props["payload"] = {"type": "object", "properties": {"label": {"type": "string"}},
                             "required": ["label"], "additionalProperties": False}
    elif _op == "retract":
        _props["payload"] = {"type": "object", "properties": {"assertion_id": {"type": "string"}, "reason": {"type": "string"}},
                             "required": ["assertion_id", "reason"], "additionalProperties": False}
    elif _op == "assert":
        _props["payload"] = {"type": "object", "properties": {
            "subject_id": {"type": "string"}, "predicate": {"type": "string", "pattern": "^[a-z][a-z0-9_.-]{0,79}$"},
            "value": {"type": ["string", "boolean", "integer", "number"]}, "object_id": {"type": "string"},
            "source_path": {"type": "string"}, "source_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
            "quote": {"type": "string", "minLength": 1, "maxLength": 8000},
            "start_char": {"type": "integer", "minimum": 0}, "end_char": {"type": "integer", "minimum": 1},
            "claim_kind": {"type": "string", "enum": ["observation", "reported_claim", "plan"]},
            "scope": {"type": "string"}, "revalidates": {"type": "string"},
            "observed_at": {"type": ["string", "null"]}, "valid_from": {"type": ["string", "null"]}, "valid_to": {"type": ["string", "null"]}},
            "required": ["subject_id", "predicate", "source_path", "source_sha256", "quote", "start_char", "end_char", "claim_kind"],
            "oneOf": [{"required": ["value"], "not": {"required": ["object_id"]}},
                      {"required": ["object_id"], "not": {"required": ["value"]}}], "additionalProperties": False}
    TOOLS.append({"name": _name,
        "description": "Explicit reviewed assertion " + _op + ". Evidence operation is read-only: selects caller quote, returns exact hash/offset object, never saves or infers claim; ambiguous quotes require offset. Use evidence before a separate reviewed put. Supply expected_revision from memory_read to refuse changed context even when quote still matches. Source quote matching is not truth, identity or entailment. No automatic recall. Put payload requires exact subject_id, predicate, value XOR object_id, source_path, source_sha256, quote/start_char/end_char and claim_kind; optional scope/observed_at/valid_from/valid_to/revalidates. Subject payload: label. Retract: assertion_id/reason. Use exact IDs returned by subject registration. Quotes become canonical private backup/Git content.",
        "inputSchema": {"type": "object", "properties": _props, "required": _required, "additionalProperties": False}})


_TOOL_NAMES = {t["name"] for t in TOOLS}


def _error(code, message, req_id=None):
    return {"jsonrpc": "2.0", "id": req_id,
            "error": {"code": code, "message": message}}


def _result(result, req_id):
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _tool_text(payload, is_error=False):
    text = payload if isinstance(payload, str) else json.dumps(payload, indent=2)
    out = {"content": [{"type": "text", "text": text}]}
    if is_error:
        out["isError"] = True
    return out


def _run(args, timeout=90):
    env = {**os.environ, "SECOND_BRAIN_DIR": VAULT}
    return subprocess.run(args, capture_output=True, text=True,
                          env=env, check=False, timeout=timeout)


def call_tool(name, arguments):
    args = arguments or {}
    actor = args.get("actor") or DEFAULT_ACTOR

    if name in _ASSERTION_OPS:
        import assertions
        operation = _ASSERTION_OPS[name]
        try:
            if operation == "evidence":
                return _tool_text(assertions.evidence(VAULT, **args))
            if operation == "get":
                return _tool_text(assertions.query(VAULT, **args))
            if operation == "validate":
                with store.write_lock(VAULT):
                    result = {"valid": True, "events": len(assertions.load(VAULT)), "authenticity": "not_verified"}
                return _tool_text(result)
            return _tool_text(assertions.write(VAULT, operation, args["payload"], args["request_id"], actor))
        except (ValueError, OSError, RuntimeError, TypeError, KeyError) as exc:
            return _tool_text({"error": str(exc)}, True)

    if name == "memory_search":
        cmd = ["bash", str(_script_dir / "search-fts.sh"), args["query"],
               "--format", "json", "--limit", str(int(args.get("limit", 5)))]
        status = args.get("status", "all")
        if status not in ("active", "superseded", "deprecated", "all"):
            return _tool_text("status must be active, superseded, deprecated or all", True)
        cmd += ["--status", status]
        strict = args.get("strict", False)
        if type(strict) is not bool:
            return _tool_text("strict must be a boolean", True)
        if strict:
            cmd += ["--strict"]
        if args.get("plane"):
            cmd += ["--plane", args["plane"]]
        if args.get("type"):
            cmd += ["--type", args["type"]]
        if args.get("tag"):
            cmd += ["--tag", args["tag"]]
        proc = _run(cmd)
        if proc.returncode != 0:
            return _tool_text(f"search failed: {proc.stderr.strip()}", True)
        try:
            return _tool_text(json.loads(proc.stdout))
        except json.JSONDecodeError:
            return _tool_text(proc.stdout)

    if name == "memory_read":
        try:
            return _tool_text(store.read_note(VAULT, args["path"]))
        except (FileNotFoundError, ValueError) as exc:
            return _tool_text({"error": str(exc)}, True)

    if name == "memory_capture":
        try:
            return _tool_text(store.create_note(
                VAULT, args["type"], args["slug"],
                title=args.get("title", ""), body=args.get("body", ""),
                tags=args.get("tags") or [], force=bool(args.get("force")),
                actor=actor, source="mcp"))
        except store.DuplicateError as exc:
            return _tool_text({"error": str(exc), "candidates": exc.candidates}, True)
        except ValueError as exc:
            return _tool_text({"error": str(exc)}, True)

    if name == "memory_update":
        try:
            return _tool_text(store.update_note(
                VAULT, args["path"], args["expected_revision"],
                content=args.get("content"), append=args.get("append"),
                actor=actor, source="mcp"))
        except store.WriteConflict as exc:
            return _tool_text({"error": str(exc),
                               "current_revision": exc.current_revision}, True)
        except (ValueError, FileNotFoundError) as exc:
            return _tool_text({"error": str(exc)}, True)

    if name == "memory_context":
        cmd = [sys.executable, str(_script_dir / "context.py"), args["project"],
               "--agent", args.get("agent") or actor,
               "--max-tokens", str(int(args.get("max_tokens", 2500)))]
        proc = _run(cmd)
        if proc.returncode != 0:
            return _tool_text(f"context failed: {proc.stderr.strip()}", True)
        return _tool_text(proc.stdout)

    return _tool_text(f"unknown tool: {name}", True)


class ServerState:
    def __init__(self):
        self.initialized = False


def handle(request, state):
    """Handle one JSON-RPC message; return a response dict or None."""
    if not isinstance(request, dict) or "method" not in request:
        return _error(-32600, "invalid request", request.get("id") if isinstance(request, dict) else None)
    method = request["method"]
    req_id = request.get("id")
    is_notification = "id" not in request

    if method == "initialize":
        if state.initialized:
            return _error(-32600, "already initialized", req_id)
        params = request.get("params") or {}
        requested = params.get("protocolVersion")
        negotiated = (requested if requested in SUPPORTED_PROTOCOL_VERSIONS
                      else SUPPORTED_PROTOCOL_VERSIONS[0])
        state.initialized = True
        return _result({
            "protocolVersion": negotiated,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": SERVER_INFO,
        }, req_id)
    if not state.initialized and not method.startswith("notifications/"):
        return None if is_notification else _error(
            -32600, "expected initialize as the first request", req_id)
    if method == "ping":
        return None if is_notification else _result({}, req_id)
    if method == "tools/list":
        return None if is_notification else _result({"tools": TOOLS}, req_id)
    if method == "tools/call":
        if is_notification:
            return None
        params = request.get("params") or {}
        name = params.get("name", "")
        if name not in _TOOL_NAMES:
            return _error(-32602, f"unknown tool: {name}", req_id)
        try:
            return _result(call_tool(name, params.get("arguments")), req_id)
        except Exception as exc:  # never let a tool crash the server
            return _result(_tool_text(f"internal error: {exc}", True), req_id)
    if method.startswith("notifications/"):
        return None
    return None if is_notification else _error(-32601, f"method not found: {method}", req_id)


def main():
    state = ServerState()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            response = _error(-32700, "parse error")
        else:
            response = handle(request, state)
        if response is not None:
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
