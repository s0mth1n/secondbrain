"""Hermes MemoryProvider adapter for the secondbrain vault.

Thin: every behavior (context, recall, capture, writes) is delegated to
<vault>/execution/harness.py and store.py so Codex, Antigravity and Hermes
share one implementation.
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import threading
from pathlib import Path
from typing import Any, Optional

try:  # real Hermes
    from agent.memory_provider import MemoryProvider
except Exception:  # pragma: no cover - lets the module import outside Hermes (tests, tooling)
    from abc import ABC, abstractmethod

    class MemoryProvider(ABC):  # minimal stand-in; Hermes supplies the real ABC
        @property
        @abstractmethod
        def name(self) -> str: ...
        @abstractmethod
        def is_available(self) -> bool: ...
        @abstractmethod
        def initialize(self, session_id: str, **kwargs) -> None: ...
        @abstractmethod
        def get_tool_schemas(self) -> list: ...

try:
    from agent.memory_provider import spawn_context_thread
except Exception:  # pragma: no cover
    def spawn_context_thread(target, *, name, daemon=True, **kw):
        return threading.Thread(target=target, name=name, daemon=daemon)


def _find_vault(hermes_home: str = "") -> str:
    here = Path(__file__).resolve().parent
    cands = []
    if hermes_home:
        try:
            cfg = json.loads((Path(hermes_home) / "secondbrain.json").read_text())
            cands.append(cfg.get("vault", ""))
        except (OSError, ValueError):
            pass
    try:
        cands.append((here / "vault_path.txt").read_text().strip())
    except OSError:
        pass
    cands.append(os.environ.get("SECOND_BRAIN_DIR", ""))
    for c in cands:
        if c and (Path(c).expanduser() / "execution" / "harness.py").is_file():
            return str(Path(c).expanduser().resolve())
    return ""


def _load_core(vault: str):
    """Load the vault's own bridge by path (no pip, no shared module state)."""
    ex = str(Path(vault) / "execution")
    if ex not in sys.path:
        sys.path.insert(0, ex)
    spec = importlib.util.spec_from_file_location("secondbrain_harness", Path(ex) / "harness.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    import store  # noqa: WPS433 - resolved from the vault's execution dir
    return mod, store


class SecondBrainProvider(MemoryProvider):

    def __init__(self) -> None:
        self._vault = ""
        self._core = None
        self._store = None
        self._assertion_tools = None
        self._capture_review = None
        self._session = ""
        self._project = "secondbrain"
        self._primary = True
        self._start_ctx: Optional[str] = None
        self._thread: Optional[threading.Thread] = None
        self._capture_lock = threading.Lock()
        self._home = ""
        self._parent_session = ""

    # -- identity / availability ------------------------------------------
    @property
    def name(self) -> str:
        return "secondbrain"

    def is_available(self) -> bool:  # config/files only, no network
        return bool(_find_vault(os.environ.get("HERMES_HOME", "")))

    def initialize(self, session_id: str, **kwargs) -> None:
        self._home = kwargs.get("hermes_home", "") or os.environ.get("HERMES_HOME", "")
        self._vault = _find_vault(self._home)
        self._session = session_id
        self._parent_session = kwargs.get("parent_session_id") or ""
        self._primary = kwargs.get("agent_context", "primary") == "primary"
        cwd = kwargs.get("cwd") or ""
        self._cwd = cwd
        if self._vault:
            self._core, self._store = _load_core(self._vault)
            self._load_tool_contracts(self._vault)
            self._project = self._core.project_name(cwd) if cwd else "secondbrain"

    def _load_tool_contracts(self, vault):
        # No MCP globals, session initialization, writes or authority changes.
        for filename, attribute in (("assertion_tools", "_assertion_tools"),
                                    ("capture_review", "_capture_review")):
            path = Path(vault) / "execution" / (filename + ".py")
            spec = importlib.util.spec_from_file_location("secondbrain_" + filename, path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            setattr(self, attribute, module)

    def _discovery_enabled(self):
        # Hermes registers routing names BEFORE initialize(). Discover schemas
        # against the active profile without binding a session or enabling calls.
        if self._core:
            return self._hooks_enabled()
        try:
            from hermes_constants import get_hermes_home
            home = str(get_hermes_home())
        except ImportError:
            home = os.environ.get("HERMES_HOME", "")
        vault = _find_vault(home)
        if not vault:
            return False
        core, _ = _load_core(vault)
        if not core.load_config(vault)["hooks"]:
            return False
        self._load_tool_contracts(vault)
        return True

    def _hooks_enabled(self) -> bool:
        # Recheck on each entry, including cached context and tools: the global
        # switch must work after initialization, not just for command hooks.
        return bool(self._core and self._core.load_config(self._vault)["hooks"])

    # -- startup context (static for the session) --------------------------
    def system_prompt_block(self) -> str:
        if not (self._hooks_enabled() and self._primary):
            return ""
        if self._start_ctx is None:
            try:
                self._start_ctx = self._core.build_start_context(
                    self._vault, getattr(self, "_cwd", ""), agent="hermes")
            except Exception:  # fail open
                self._start_ctx = ""
        skill = Path(__file__).resolve().parent / "skills" / "secondbrain-memory" / "SKILL.md"
        return self._start_ctx + (
            "\nFor an explicit user request to propose memories from a selected curated note or review one selected raw capture ID, "
            "read the bundled reviewed-proposal workflow at " + str(skill) +
            ". Propose and evidence-check only; ask for separate exact user approval before any assertion put. "
            "This is a conversational requirement, not a server-enforced approval token.\n")

    # -- recall -------------------------------------------------------------
    def prefetch(self, query: str, *, session_id: str = "") -> str:
        if not (self._hooks_enabled() and self._primary):
            return ""
        try:
            return self._core.recall(self._vault, query)
        except Exception:
            return ""

    # -- capture (non-blocking, raw/unreviewed only) -------------------------
    def sync_turn(self, user_content: str, assistant_content: str, *,
                  session_id: str = "", messages: Optional[list] = None, **_: Any) -> None:
        if not (self._hooks_enabled() and self._primary):
            return
        sid = session_id or self._session

        def _work():
            try:
                self._core.capture(self._vault, "hermes", sid, self._project,
                                   user_content or "", assistant_content or "", "turn")
            except Exception as exc:
                self._core._log(self._vault, f"hermes capture error: {type(exc).__name__}")

        # A local write normally finishes before the next turn. If it does not,
        # skip rather than block the chat or grow an unbounded worker backlog.
        # Guard the check AND start: concurrent callbacks must share one slot.
        skipped = False
        try:
            with self._capture_lock:
                if self._thread and self._thread.is_alive():
                    skipped = True
                else:
                    self._thread = spawn_context_thread(_work, name="secondbrain-sync")
                    self._thread.start()
        except Exception as exc:
            self._core._log(self._vault, f"hermes worker error: {type(exc).__name__}")
        if skipped:
            self._core._log(self._vault, "hermes capture skipped: worker busy")

    def on_session_end(self, messages: list) -> None:
        if not (self._hooks_enabled() and self._primary):
            return
        if not self._drain():  # do not write an out-of-order end marker
            self._core._log(self._vault, "hermes session_end skipped: worker busy")
            return
        try:
            self._core.capture(self._vault, "hermes", self._session, self._project,
                               kind="session_end")
        except Exception:
            pass

    def on_session_switch(self, new_session_id: str, **kwargs) -> None:
        # The owning API marks genuinely new conversations explicitly. Resume,
        # branch, compression and rewind keep the static conversation context.
        if kwargs.get("reset") is True:
            self._start_ctx = None
        self._session = new_session_id
        if "parent_session_id" in kwargs:
            self._parent_session = kwargs.get("parent_session_id") or ""

    # -- pre-compress checkpoint (opt-in; durable; fail-closed capable) ------
    @property
    def pre_compress_checkpoint_api_version(self) -> int:
        # Advertise the fail-closed checkpoint contract only while archiving is
        # actually enabled (hooks + capture + the "checkpoint" opt-in). An
        # armed host gate then fails closed on its own clear error instead of
        # trusting a provider that would archive nothing.
        core = self._core
        if not core or not self._vault:
            return 1
        try:
            cfg = core.load_config(self._vault)
        except Exception:
            return 1
        return 2 if (cfg["hooks"] and cfg["capture"] and cfg["checkpoint"]) else 1

    def on_pre_compress(self, messages: list, *, require_checkpoint: bool = False) -> str:
        # Checkpointing disabled (the default): claim nothing, archive nothing.
        if self.pre_compress_checkpoint_api_version < 2:
            return ""
        sid = self._session
        if not sid:
            # Host forks normally get a distinct child session id, but the
            # delegate path can pass None. Never coalesce sessions into a
            # shared "unknown" archive.
            raise self._core.CheckpointError("no session identity for transcript checkpoint")
        # API v2 contract: return only after the checkpoint is committed and
        # raise on any failure - a host with compression.checkpoint_required
        # armed relies on the raise to keep the uncompressed transcript.
        # Subagent forks get no sync_turn, so this is their only archive path:
        # intentionally NOT gated on self._primary.
        cid = self._core.checkpoint_transcript(
            self._vault, "hermes", sid, self._project, messages or [],
            require_checkpoint=require_checkpoint,
            parent_session_id=self._parent_session)
        return f"secondbrain checkpoint {cid}"

    def _drain(self) -> bool:
        t = self._thread
        if t and t.is_alive():
            t.join(timeout=5.0)
        return not (t and t.is_alive())

    def shutdown(self) -> None:
        if not self._hooks_enabled():
            return
        # A daemon can still finish after the timeout; process exit may lose it.
        if not self._drain() and self._core:
            self._core._log(self._vault, "hermes shutdown: capture still running after timeout")

    # -- tools ---------------------------------------------------------------
    def get_tool_schemas(self) -> list:
        if not self._discovery_enabled():
            return []
        schemas = [
            {"name": "secondbrain_search",
             "description": "Search curated notes; status=active selects current notes, "
                            "status=all includes history with truth-state metadata.",
             "parameters": {"type": "object", "properties": {
                 "query": {"type": "string"}, "limit": {"type": "integer"},
                 "strict": {"type": "boolean", "default": False,
                            "description": "Require all supplied lexical query terms; use short keywords, "
                                           "not full questions. No semantic inference."},
                 "status": {"type": "string", "enum": ["active", "superseded", "deprecated", "all"],
                            "default": "all"}}, "required": ["query"]}},
            {"name": "secondbrain_read",
             "description": "Read one note by path or wiki key; returns content and its revision.",
             "parameters": {"type": "object", "properties": {"path": {"type": "string"}},
                            "required": ["path"]}},
            {"name": "secondbrain_remember",
             "description": "Save a durable decision/lesson/note. Refused if a note with the same title or slug exists.",
             "parameters": {"type": "object", "properties": {
                 "type": {"type": "string", "enum": ["decision", "lesson", "note", "idea", "reference"]},
                 "slug": {"type": "string"}, "title": {"type": "string"},
                 "body": {"type": "string"}}, "required": ["type", "slug", "body"]}},
        ]
        if not self._primary:
            schemas = [tool for tool in schemas if tool['name'] != 'secondbrain_remember']
        for tool in self._assertion_tools.tool_schemas(prefix="secondbrain_"):
            if not self._primary and tool["name"] in {
                    "secondbrain_assertion_subject", "secondbrain_assertion_put", "secondbrain_assertion_retract"}:
                continue
            schemas.append({"name": tool["name"], "description": tool["description"],
                            "parameters": tool["inputSchema"]})
        for tool in self._capture_review.tool_schemas(prefix="secondbrain_"):
            if not self._primary and tool['name']=='secondbrain_capture_review_promote':
                continue
            schemas.append({'name':tool['name'],'description':tool['description'],
                            'parameters':tool['inputSchema']})
        return schemas

    def handle_tool_call(self, tool_name: str, args: dict, **kwargs) -> str:
        if not self._core:
            return json.dumps({"error": "secondbrain vault not found"})
        if not self._hooks_enabled():
            return json.dumps({"error": "secondbrain hooks disabled"})
        try:
            if tool_name in {'secondbrain_capture_review_read','secondbrain_capture_review_promote'}:
                if tool_name.endswith('_promote') and not self._primary:
                    return json.dumps({'error':'capture promotion requires primary agent_context'})
                try:
                    return json.dumps(self._capture_review.call(self._vault,tool_name[len('secondbrain_'):],args,'hermes'))
                except self._assertion_tools.DOMAIN_ERRORS as exc:
                    return json.dumps({'error':str(exc)})
            if tool_name.startswith("secondbrain_assertion_"):
                name = tool_name[len("secondbrain_"):]
                if name not in self._assertion_tools.ASSERTION_OPS:
                    return json.dumps({"error": f"unknown tool {tool_name}"})
                if not self._primary and self._assertion_tools.ASSERTION_OPS[name] in {"subject", "assert", "retract"}:
                    return json.dumps({"error": "assertion mutations require primary agent_context"})
                try:
                    return json.dumps(self._assertion_tools.call(self._vault, name, args, "hermes"))
                except self._assertion_tools.DOMAIN_ERRORS as exc:
                    return json.dumps({"error": str(exc)})
            if tool_name == "secondbrain_search":
                import subprocess
                status = args.get("status", "all")
                if status not in ("active", "superseded", "deprecated", "all"):
                    return json.dumps({"error": "invalid search status"})
                strict = args.get("strict", False)
                if type(strict) is not bool:
                    return json.dumps({"error": "strict must be a boolean"})
                cmd = ["bash", str(Path(self._vault) / "execution" / "search-fts.sh"), "--query", args["query"],
                       "--format", "json", "--limit", str(int(args.get("limit", 5))),
                       "--status", status]
                if strict:
                    cmd.append("--strict")
                proc = subprocess.run(
                    cmd,
                    capture_output=True, text=True, timeout=20,
                    env={**os.environ, "SECOND_BRAIN_DIR": self._vault})
                return proc.stdout if proc.returncode == 0 else json.dumps({"error": proc.stderr.strip()})
            if tool_name == "secondbrain_read":
                return json.dumps(self._store.read_note(self._vault, args["path"]))
            if tool_name == "secondbrain_remember":
                if not self._primary:
                    return json.dumps({'error': 'remember canonical writes require primary agent_context'})
                return json.dumps(self._store.create_note(
                    self._vault, args["type"], args["slug"], title=args.get("title", ""),
                    body=args["body"], actor="hermes", source="hermes-provider"))
        except self._store.DuplicateError as exc:
            return json.dumps({"error": str(exc), "candidates": exc.candidates})
        except Exception as exc:
            return json.dumps({"error": f"{type(exc).__name__}: {exc}"})
        return json.dumps({"error": f"unknown tool {tool_name}"})

    # -- config ----------------------------------------------------------------
    def get_config_schema(self) -> list:
        return [{"key": "vault", "description": "Path to the secondbrain vault checkout",
                 "default": str(Path.home() / "secondbrain")}]

    def save_config(self, values: dict, hermes_home: str) -> None:
        (Path(hermes_home) / "secondbrain.json").write_text(
            json.dumps({"vault": values.get("vault", "")}, indent=2))


def register(ctx) -> None:
    # A new instance per load, as the multiplexing contract requires.
    ctx.register_memory_provider(SecondBrainProvider())
