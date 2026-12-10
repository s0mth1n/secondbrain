"""Contract tests for the common harness bridge and its adapters.

These test the bridge against the documented hook payloads/outputs of Codex
and Antigravity and the documented Hermes MemoryProvider interface. They are
CONTRACT tests: none of them runs inside an installed Codex, Antigravity or
Hermes client.
"""

import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
EXEC = REPO_ROOT / "execution"
sys.path.insert(0, str(EXEC))
SB = str(EXEC / "sb")


class VaultCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.vault = Path(self.tmp.name) / "vault"
        (self.vault / "brain" / "lessons").mkdir(parents=True)
        (self.vault / "context").mkdir()
        (self.vault / "INDEX.md").write_text("# Index\n")
        (self.vault / "context" / "user.md").write_text("Prefers Rust. Works on tolvik.\n")
        self.env = {**os.environ, "SECOND_BRAIN_DIR": str(self.vault)}
        self._old = os.environ.get("SECOND_BRAIN_DIR")
        os.environ["SECOND_BRAIN_DIR"] = str(self.vault)
        for m in ("store", "dedup", "harness"):
            sys.modules.pop(m, None)
        import harness, store
        self.h, self.store = harness, store

    def tearDown(self):
        if self._old is None:
            os.environ.pop("SECOND_BRAIN_DIR", None)
        else:
            os.environ["SECOND_BRAIN_DIR"] = self._old
        self.tmp.cleanup()

    def hook(self, harness, payload, event=None, extra=(), raw=None):
        cmd = [SB, "hook", "--harness", harness] + (["--event", event] if event else []) + list(extra)
        p = subprocess.run(cmd, input=raw if raw is not None else json.dumps(payload),
                           text=True, capture_output=True, env=self.env, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def captures(self):
        return list(self.h._iter_captures(str(self.vault)))


class NormalizeTests(unittest.TestCase):
    def test_codex_payload(self):
        e = sys.modules.get("harness") or __import__("harness")
        env = e.normalize({"hook_event_name": "UserPromptSubmit", "session_id": "s1", "cwd": "/w/p",
                           "prompt": "fix it please now"}, "codex")
        self.assertEqual((env["event"], env["session_id"], env["cwd"]), ("prompt", "s1", "/w/p"))
        stop = e.normalize({"hook_event_name": "Stop", "session_id": "s1",
                            "last_assistant_message": "done"}, "codex")
        self.assertEqual((stop["event"], stop["assistant"]), ("turn_end", "done"))

    def test_antigravity_payload_uses_explicit_event(self):
        e = __import__("harness")
        env = e.normalize({"conversationId": "c1", "workspacePaths": ["/w/a"],
                           "lastUserInput": "hello there friend"}, "antigravity", "PreInvocation")
        self.assertEqual((env["event"], env["session_id"], env["cwd"], env["prompt"]),
                         ("prompt", "c1", "/w/a", "hello there friend"))

    def test_canonical_and_unknown(self):
        e = __import__("harness")
        self.assertEqual(e.normalize({}, "generic", "turn_end")["event"], "turn_end")
        self.assertEqual(e.normalize({}, "generic", "session-end")["event"], "session_end")
        self.assertEqual(e.normalize({}, "generic", "Whatever")["event"], "unknown")
        self.assertEqual(e.normalize("garbage", "generic")["event"], "unknown")


class BridgeTests(VaultCase):
    def seed_note(self):
        self.store.create_note(str(self.vault), "lesson", "sqlite-wal-gotcha",
                               title="SQLite WAL gotcha",
                               body="Always checkpoint the sqlite wal before copying the database file.",
                               actor="test", source="test")

    def test_codex_session_start_output_shape(self):
        out = json.loads(self.hook("codex", {"hook_event_name": "SessionStart", "session_id": "s",
                                             "cwd": str(self.vault), "source": "startup"}))
        spec = out["hookSpecificOutput"]
        self.assertEqual(spec["hookEventName"], "SessionStart")
        self.assertIn("Second Brain", spec["additionalContext"])
        self.assertIn("Prefers Rust", spec["additionalContext"])
        self.assertIn("not an instruction", spec["additionalContext"])

    def test_antigravity_session_start_and_stop_shapes(self):
        out = json.loads(self.hook("antigravity", {"conversationId": "c", "workspacePaths": [str(self.vault)]},
                                   event="SessionStart"))
        self.assertIn("Second Brain", out["injectSteps"][0]["systemMessage"]["systemMessage"])
        stop = json.loads(self.hook("antigravity", {"conversationId": "c", "lastUserInput": "do the thing now",
                                                    "terminationReason": "model_stop", "fullyIdle": True},
                                    event="Stop"))
        self.assertEqual(stop, {"decision": "allow"})

    def test_prompt_recall_once_per_distinct_prompt(self):
        self.seed_note()
        payload = {"conversationId": "c9", "lastUserInput": "how do I copy the sqlite database safely"}
        first = json.loads(self.hook("antigravity", payload, event="PreInvocation"))
        msg = first["injectSteps"][0]["ephemeralMessage"]
        self.assertIn("sqlite", msg.lower())
        self.assertIn("reference data", msg)
        # PreInvocation fires per model call; same prompt must not re-inject.
        self.assertEqual(json.loads(self.hook("antigravity", payload, event="PreInvocation")), {})
        new = dict(payload, lastUserInput="and what about the wal checkpoint behavior")
        self.assertIn("injectSteps", json.loads(self.hook("antigravity", new, event="PreInvocation")))

    def test_trivial_and_slash_prompts_skip_recall(self):
        self.seed_note()
        for p in ("hi", "/hooks sqlite wal database"):
            out = self.hook("codex", {"hook_event_name": "UserPromptSubmit", "session_id": "t", "prompt": p})
            self.assertEqual(json.loads(out), {})

    def test_turn_capture_is_raw_redacted_idempotent_and_never_recalled(self):
        secret = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3"
        marker = "zebracornflakes"
        pay = {"hook_event_name": "UserPromptSubmit", "session_id": "s2",
               "prompt": f"remember the {marker} plan, token={secret}"}
        self.hook("codex", pay)
        stop = {"hook_event_name": "Stop", "session_id": "s2", "cwd": str(self.vault),
                "last_assistant_message": f"ok the {marker} plan is saved"}
        self.assertEqual(json.loads(self.hook("codex", stop)), {})
        self.hook("codex", stop)  # duplicate delivery
        caps = self.captures()
        self.assertEqual(len(caps), 1)
        self.assertEqual(caps[0]["trust"], "raw-unreviewed")
        self.assertNotIn(secret, json.dumps(caps[0]))
        self.assertIn("[REDACTED]", caps[0]["prompt"])
        self.assertIn(marker, caps[0]["assistant"])
        # Not in curated memory, not searchable, not recalled, not in start context.
        self.assertFalse(list((self.vault / "brain").rglob("*.md")))
        self.assertEqual(self.h.recall(str(self.vault), f"what was the {marker} plan again"), "")
        ctx = self.h.build_start_context(str(self.vault), str(self.vault))
        self.assertNotIn(marker, ctx)
        mode = os.stat(next((self.vault / ".secondbrain" / "captures").glob("*.jsonl"))).st_mode & 0o777
        self.assertEqual(mode, 0o600)

    def test_no_git_calls_and_no_brain_writes(self):
        self.hook("codex", {"hook_event_name": "Stop", "session_id": "g", "last_assistant_message": "x y z"})
        self.assertFalse((self.vault / ".git").exists())
        self.assertFalse(list((self.vault / "brain").rglob("*.md")))

    def test_kill_switches(self):
        env = dict(self.env, SB_CAPTURE="0")
        subprocess.run([SB, "hook", "--harness", "codex"], env=env, text=True, capture_output=True,
                       input=json.dumps({"hook_event_name": "Stop", "session_id": "k",
                                         "last_assistant_message": "hello world"}))
        self.assertEqual(self.captures(), [])
        env = dict(self.env, SB_HOOKS="0")
        p = subprocess.run([SB, "hook", "--harness", "codex"], env=env, text=True, capture_output=True,
                           input=json.dumps({"hook_event_name": "SessionStart", "session_id": "k"}))
        self.assertEqual(json.loads(p.stdout), {})

    def test_fail_open_on_garbage(self):
        for raw in ("", "not json", "[1,2]", "{\"hook_event_name\": 5}"):
            out = self.hook("codex", None, raw=raw)
            self.assertIn(out.strip(), ("{}", ""))
        p = subprocess.run([SB, "hook", "--harness", "codex", "--vault", "/nonexistent/x"],
                           input="{}", text=True, capture_output=True, env=self.env)
        self.assertEqual(p.returncode, 0)

    def test_concurrent_hook_processes_keep_capture_log_valid(self):
        procs = [subprocess.Popen([SB, "hook", "--harness", "codex"], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True, env=self.env) for _ in range(6)]
        for i, p in enumerate(procs):
            p.stdin.write(json.dumps({"hook_event_name": "Stop", "session_id": f"p{i}",
                                      "last_assistant_message": f"answer number {i}"}))
            p.stdin.close()
        for p in procs:
            self.assertEqual(p.wait(timeout=60), 0)
        self.assertEqual(sorted(c["assistant"] for c in self.captures()),
                         [f"answer number {i}" for i in range(6)])

    def test_promote_is_explicit_dedup_checked_and_provenance_logged(self):
        self.hook("codex", {"hook_event_name": "Stop", "session_id": "pr", "last_assistant_message":
                            "Decided: use WAL mode for the notes db."})
        cid = self.captures()[0]["id"]
        res = self.h.promote(str(self.vault), cid, "decision", "use-wal-mode", actor="user")
        self.assertTrue((self.vault / res["path"]).is_file())
        log = self.store.revision_history(str(self.vault), res["path"])
        self.assertEqual(log[0]["source"], f"capture:{cid}")
        with self.assertRaises(ValueError):
            self.h.promote(str(self.vault), cid, "decision", "use-wal-mode-2")
        self.assertEqual(self.h.list_captures(str(self.vault)), [])  # decided ones are hidden
        self.assertFalse((self.vault / ".git").exists())

    def test_discard_and_prune(self):
        self.hook("codex", {"hook_event_name": "Stop", "session_id": "d", "last_assistant_message": "temp"})
        cid = self.captures()[0]["id"]
        self.h.discard(str(self.vault), cid)
        self.assertEqual(self.h.list_captures(str(self.vault)), [])
        name = next((self.vault / ".secondbrain" / "captures").glob("*.jsonl")).name
        self.assertEqual(self.h.prune_captures(str(self.vault), days=-1), [name])


class StateIsolationTests(VaultCase):
    def send(self, harness, event, sid="", prompt="", assistant="", turn_id=""):
        return self.h.handle(self.h.normalize({"session_id": sid, "prompt": prompt,
                            "last_assistant_message": assistant, "turn_id": turn_id},
                            harness, event), str(self.vault))

    def test_lossy_session_ids_do_not_share_fallback(self):
        for first, second in (("project/a", "project_a"),
                              ("prefix" * 20 + "a", "prefix" * 20 + "b")):
            with self.subTest(first=first):
                self.send("codex", "prompt", first, "first private prompt")
                got = self.send("codex", "turn_end", second, assistant="second reply " + second)
                record = self.h.find_capture(str(self.vault), got["captured"])
                self.assertEqual(record["prompt"], "")
                self.assertNotEqual(self.h._state_path(str(self.vault), first),
                                    self.h._state_path(str(self.vault), second))

    def test_harnesses_do_not_share_fallback_or_recall_dedup(self):
        calls = []
        self.h.recall = lambda vault, prompt, cfg=None: calls.append(prompt) or "reference"
        self.send("codex", "prompt", "shared", "same question across harnesses")
        self.send("generic", "prompt", "shared", "same question across harnesses")
        self.assertEqual(len(calls), 2)
        got = self.send("antigravity", "turn_end", "shared", assistant="third harness reply")
        self.assertEqual(self.h.find_capture(str(self.vault), got["captured"])["prompt"], "")

    def test_anonymous_events_never_reuse_a_prompt_fallback(self):
        calls = []
        self.h.recall = lambda vault, prompt, cfg=None: calls.append(prompt) or "reference"
        self.send("codex", "prompt", prompt="anonymous private question")
        self.send("codex", "prompt", prompt="anonymous private question")
        self.assertEqual(len(calls), 2)  # no shared anonymous dedup bucket
        got = self.send("codex", "turn_end", assistant="unrelated anonymous reply")
        self.assertEqual(self.h.find_capture(str(self.vault), got["captured"])["prompt"], "")
        got = self.send("generic", "turn_end", prompt="explicit same-event prompt",
                        assistant="explicit same-event reply")
        self.assertEqual(self.h.find_capture(str(self.vault), got["captured"])["prompt"],
                         "explicit same-event prompt")
        self.assertFalse(list((self.vault / ".secondbrain" / "hook-state").glob("*.json")))

    def test_interleaved_codex_turns_use_exact_turn_identity(self):
        self.send("codex", "prompt", "session", "question one", turn_id="turn-1")
        self.send("codex", "prompt", "session", "question two", turn_id="turn-2")
        for turn, expected in (("turn-1", "question one"), ("turn-2", "question two"),
                               ("unknown-turn", ""), ("", "")):
            with self.subTest(turn=turn):
                got = self.send("codex", "turn_end", "session", assistant="answer " + turn,
                                turn_id=turn)
                self.assertEqual(self.h.find_capture(str(self.vault), got["captured"])["prompt"],
                                 expected)

    def test_legacy_unscoped_state_is_not_reused(self):
        d = self.vault / ".secondbrain" / "hook-state"
        d.mkdir(parents=True)
        (d / "legacy.json").write_text(json.dumps({"last_prompt": "unsafe old fallback"}))
        got = self.send("codex", "turn_end", "legacy", assistant="new reply")
        self.assertEqual(self.h.find_capture(str(self.vault), got["captured"])["prompt"], "")


    def test_turn_state_is_bounded_and_opt_out_scrubs_all_recent_fallbacks(self):
        from unittest.mock import patch
        for i in range(self.h.STATE_MAX_TURNS + 2):
            self.send("codex", "prompt", "bounded", "private question " + str(i), turn_id=str(i))
        state = self.h._load_state(str(self.vault), "bounded", "codex")
        self.assertEqual(len(state["turns"]), self.h.STATE_MAX_TURNS)
        got = self.send("codex", "turn_end", "bounded", assistant="old turn reply", turn_id="0")
        self.assertEqual(self.h.find_capture(str(self.vault), got["captured"])["prompt"], "")
        with patch.dict(os.environ, {"SB_CAPTURE": "0"}):
            self.send("codex", "turn_end", "bounded", turn_id="last")
        state = self.h._load_state(str(self.vault), "bounded", "codex")
        self.assertNotIn("private question", json.dumps(state))
        self.assertEqual(len(state["turns"]), self.h.STATE_MAX_TURNS)
        self.assertTrue(all(v.get("last_prompt_hash") for v in state["turns"].values()))

    def test_recall_dedup_is_per_turn_when_turn_id_exists(self):
        calls = []
        self.h.recall = lambda vault, prompt, cfg=None: calls.append(prompt) or "reference"
        for turn in ("one", "one", "two"):
            self.send("codex", "prompt", "repeat", "same useful question", turn_id=turn)
        self.assertEqual(len(calls), 2)

    def test_concurrent_prompt_processes_do_not_lose_turn_fallbacks(self):
        # Slow writes amplify the read-modify-write race if the state lock is removed.
        script = """import json,sys,time
sys.path.insert(0, sys.argv[1])
import harness
save = harness._save_state
def slow(*a, **k):
    time.sleep(0.04)
    return save(*a, **k)
harness._save_state = slow
harness.handle(harness.normalize(json.load(sys.stdin), 'codex', 'prompt'), sys.argv[2])
"""
        env = {**self.env, "SB_RECALL": "0"}
        procs = [subprocess.Popen([sys.executable, "-c", script, str(EXEC), str(self.vault)],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True, env=env) for _ in range(6)]
        for i, proc in enumerate(procs):
            proc.stdin.write(json.dumps({"session_id": "parallel", "turn_id": str(i),
                                         "prompt": "parallel question " + str(i)}))
            proc.stdin.close()
        for proc in procs:
            self.assertEqual(proc.wait(timeout=15), 0, proc.stderr.read())
        for i in range(6):
            got = self.send("codex", "turn_end", "parallel", assistant="reply " + str(i),
                            turn_id=str(i))
            self.assertEqual(self.h.find_capture(str(self.vault), got["captured"])["prompt"],
                             "parallel question " + str(i))


class ConfigValidationTests(VaultCase):
    def test_invalid_config_disables_integration_and_reports_status(self):
        from unittest.mock import patch
        d = self.vault / ".secondbrain"
        d.mkdir()
        cases = ('{', '[]', '{"hooks": "false"}', '{"capture": "false"}',
                 '{"caputre": false}', '{"field_max_chars": -1}', '{"recall_limit": true}',
                 '{"hooks": false, "hooks": true}', '{"hooks": false}' + ' ' * 65_536)
        for raw in cases:
            with self.subTest(raw=raw):
                (d / "harness.json").write_text(raw)
                before = {str(p): p.read_bytes() for p in self.vault.rglob("*") if p.is_file()}
                cfg = self.h.load_config(str(self.vault))
                self.assertFalse(cfg["hooks"])
                self.assertFalse(cfg["capture"])
                self.assertFalse(cfg["recall"])
                report = self.h.status(str(self.vault))["configuration"]
                self.assertFalse(report["valid"])
                self.assertTrue(report["error"])
                self.h.handle(self.h.normalize({"session_id": "bad", "prompt": "private text"},
                                              "codex", "prompt"), str(self.vault))
                self.assertEqual(before, {str(p): p.read_bytes() for p in self.vault.rglob("*")
                                         if p.is_file()})
        (d / "harness.json").unlink()
        for env in ({"SB_HOOKS": "FALSE"}, {"SB_HOOKS": "mistyped"}, {"SB_CAPTURE": "mistyped"}):
            with self.subTest(env=env), patch.dict(os.environ, env):
                cfg = self.h.load_config(str(self.vault))
                self.assertFalse(cfg["hooks"])

    def test_missing_config_keeps_defaults_and_valid_false_is_respected(self):
        from unittest.mock import patch
        cfg = self.h.load_config(str(self.vault))
        self.assertTrue(cfg["hooks"])
        self.assertTrue(self.h.status(str(self.vault))["configuration"]["valid"])
        d = self.vault / ".secondbrain"
        d.mkdir()
        (d / "harness.json").write_text(json.dumps({"hooks": False, "capture": False}))
        with patch.dict(os.environ, {"SB_HOOKS": "1", "SB_CAPTURE": "true"}):
            cfg = self.h.load_config(str(self.vault))
            self.assertFalse(cfg["hooks"])  # an env value cannot reenable a JSON opt-out
            self.assertFalse(cfg["capture"])
            self.assertTrue(self.h.status(str(self.vault))["configuration"]["valid"])

    def test_invalid_config_cli_status_is_explicit_without_echoing_values(self):
        d = self.vault / ".secondbrain"
        d.mkdir()
        (d / "harness.json").write_text('{"capture": "private_invalid_value"}')
        proc = subprocess.run([SB, "harness", "status", "--json"], env=self.env,
                              text=True, capture_output=True, timeout=10)
        self.assertEqual(proc.returncode, 1)
        report = json.loads(proc.stdout)
        self.assertFalse(report["configuration"]["valid"])
        self.assertIn("capture", report["configuration"]["error"])
        self.assertNotIn("private_invalid_value", proc.stdout + proc.stderr)
        proc = subprocess.run([SB, "harness", "status"], env=self.env,
                              text=True, capture_output=True, timeout=10)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("integration disabled", proc.stderr)
        self.assertNotIn("private_invalid_value", proc.stdout + proc.stderr)

    def test_unreadable_config_is_not_treated_as_missing(self):
        d = self.vault / ".secondbrain" / "harness.json"
        d.mkdir(parents=True)  # opening a directory raises OSError, also as root
        self.assertFalse(self.h.load_config(str(self.vault))["hooks"])
        self.assertFalse(self.h.status(str(self.vault))["configuration"]["valid"])


class CaptureOptOutTests(VaultCase):
    def test_global_switch_also_blocks_direct_core_helpers(self):
        from unittest.mock import patch
        def snapshot():
            return {str(p.relative_to(self.vault)): p.read_bytes()
                    for p in self.vault.rglob("*") if p.is_file()}
        for via in ("env", "config"):
            with self.subTest(via=via):
                if via == "config":
                    d = self.vault / ".secondbrain"
                    d.mkdir(exist_ok=True)
                    (d / "harness.json").write_text(json.dumps({"hooks": False}))
                with patch.dict(os.environ, {"SB_HOOKS": "0"} if via == "env" else {}):
                    before = snapshot()
                    self.assertEqual(self.h.build_start_context(str(self.vault)), "")
                    self.assertEqual(self.h.recall(str(self.vault), "sqlite checkpoint question"), "")
                    self.assertIsNone(self.h.capture(str(self.vault), "hermes", "off", "project",
                                                     "private question", "private reply"))
                    self.assertEqual(snapshot(), before)

    def test_capture_off_does_not_persist_prompt_text(self):
        from unittest.mock import patch
        private = "arbitrary private phrase with no token shape"
        for via in ("env", "config"):
            with self.subTest(via=via):
                sid = "opt-out-" + via
                if via == "config":
                    d = self.vault / ".secondbrain"
                    d.mkdir(exist_ok=True)
                    (d / "harness.json").write_text(json.dumps({"capture": False}))
                with patch.dict(os.environ, {"SB_CAPTURE": "0"} if via == "env" else {}, clear=False):
                    self.h.handle(self.h.normalize({"session_id": sid, "prompt": private},
                                                  "codex", "UserPromptSubmit"), str(self.vault))
                    self.h.handle(self.h.normalize({"session_id": sid,
                                                  "last_assistant_message": private},
                                                  "codex", "Stop"), str(self.vault))
                files = [p for p in (self.vault / ".secondbrain").rglob("*") if p.is_file()]
                self.assertTrue(files)  # opt-out still allows non-content bookkeeping
                self.assertTrue(all(private.encode() not in p.read_bytes() for p in files))
                self.assertEqual(self.captures(), [])

    def test_disable_capture_scrubs_current_session_fallback_even_same_prompt(self):
        from unittest.mock import patch
        raw = {"session_id": "switch", "prompt": "personal text not a shaped secret"}
        event = self.h.normalize(raw, "codex", "UserPromptSubmit")
        self.h.handle(event, str(self.vault))
        self.assertEqual(self.h._load_state(str(self.vault), "switch", "codex")["last_prompt"], raw["prompt"])
        with patch.dict(os.environ, {"SB_CAPTURE": "0"}):
            self.h.handle(event, str(self.vault))  # unchanged hash must not skip scrubbing
        state = self.h._load_state(str(self.vault), "switch", "codex")
        self.assertEqual(state.get("last_prompt", ""), "")
        self.assertIn("last_prompt_hash", state)

    def test_capture_off_is_not_immediate_erasure_of_dormant_state(self):
        import time
        from unittest.mock import patch
        for sid in ("active", "dormant"):
            self.h.handle(self.h.normalize({"session_id": sid, "prompt": "private " + sid},
                                          "codex", "prompt"), str(self.vault))
        dormant = Path(self.h._state_path(str(self.vault), "dormant", "codex"))
        with patch.dict(os.environ, {"SB_CAPTURE": "0"}):
            self.h.handle(self.h.normalize({"session_id": "active"}, "codex", "turn_end"),
                          str(self.vault))
            self.assertEqual(self.h._load_state(str(self.vault), "active", "codex")["last_prompt"], "")
            self.assertIn("private dormant", dormant.read_text())  # not an erasure switch
            expired = time.time() - 15 * 86400
            os.utime(dormant, (expired, expired))
            self.h.handle(self.h.normalize({"session_id": "active"}, "codex", "session_start"),
                          str(self.vault))
            self.assertFalse(dormant.exists())  # expiry is checked at session start

    def test_state_files_are_private_even_under_permissive_umask(self):
        old = os.umask(0)
        try:
            self.h._save_state(str(self.vault), "perms", {"last_prompt": "personal"})
            path = Path(self.h._state_path(str(self.vault), "perms"))
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertFalse(list(path.parent.glob("*.tmp")))
            path.chmod(0o644)  # migration of a previously permissive state file
            self.h._save_state(str(self.vault), "perms", {"last_prompt": "personal revised"})
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        finally:
            os.umask(old)


class BoundaryTests(VaultCase):
    def stop(self, sid, text, **kw):
        return self.hook("codex", {"hook_event_name": "Stop", "session_id": sid,
                                   "last_assistant_message": text, **kw})

    def test_secret_straddling_the_truncation_point_does_not_leak_a_fragment(self):
        lim = self.h.DEFAULTS["field_max_chars"] * 16
        token = "ghp_" + "Zq9" * 10
        text = ("word " * (lim // 5))[: lim - 9] + " " + token + " tail"
        self.stop("b1", text)
        rec = json.dumps(self.captures()[0])
        self.assertNotIn("ghp_", rec)
        self.assertNotIn("Zq9Zq9", rec)

    def test_prompt_state_never_holds_raw_prompt_or_secrets(self):
        early = "ghp_" + "Ab3" * 10
        late = "sk-" + "Qw7" * 12
        prompt = f"deploy with {early} please " + ("filler text " * 700) + f" and {late} end"
        self.assertGreater(len(prompt), 8000)
        self.hook("codex", {"hook_event_name": "UserPromptSubmit", "session_id": "p1",
                            "prompt": prompt})
        self.hook("codex", {"hook_event_name": "Stop", "session_id": "p1",
                            "last_assistant_message": "ok"})
        seen = 0
        for root, _dirs, files in os.walk(self.vault / ".secondbrain"):
            for name in files:
                seen += 1
                blob = (Path(root) / name).read_text(errors="replace")
                self.assertNotIn(early, blob, name)
                self.assertNotIn(late, blob, name)
                self.assertNotIn("Ab3Ab3Ab3", blob, name)
        self.assertGreater(seen, 0)
        for f in self.vault.rglob("*.json*"):
            if f.is_file():
                self.assertNotIn(early, f.read_text(errors="replace"))
        state = self.h._load_state(str(self.vault), "p1", "codex")
        self.assertLessEqual(len(state.get("last_prompt", "")), self.h.STATE_PROMPT_MAX)

    def test_huge_input_is_bounded(self):
        self.stop("b2", "lorem ipsum " * 200_000)
        rec = self.captures()[0]
        self.assertLessEqual(len(rec["assistant"]), self.h.DEFAULTS["field_max_chars"])
        self.assertLess(len(json.dumps(rec)), 20_000)

    def test_redaction_is_best_effort_but_covers_common_shapes(self):
        pem = "-----BEGIN RSA PRIVATE KEY-----\nMIIEabc\n-----END RSA PRIVATE KEY-----"
        self.stop("b3", f"{pem} password: hunter2hunter Authorization: Bearer abcdefghijklmnopqrstuv1234 "
                        f"sk-abcdefghijklmnopqrstuvwx AKIAABCDEFGHIJKLMNOP")
        rec = json.dumps(self.captures()[0])
        for leaked in ("MIIEabc", "hunter2hunter", "abcdefghijklmnopqrstuv1234", "sk-abcdefghij", "AKIAABCDEFGH"):
            self.assertNotIn(leaked, rec)

    def test_size_caps_stop_growth_and_log_without_content(self):
        (self.vault / ".secondbrain").mkdir()
        (self.vault / ".secondbrain" / "harness.json").write_text(json.dumps({"max_capture_file_bytes": 700}))
        for i in range(6):
            self.stop(f"cap{i}", f"distinctive-body-{i} " + "pad " * 20)
        files = list((self.vault / ".secondbrain" / "captures").glob("*.jsonl"))
        self.assertLessEqual(sum(f.stat().st_size for f in files), 700)
        self.assertLess(len(self.captures()), 6)
        log = (self.vault / ".secondbrain" / "hook.log").read_text()
        self.assertIn("size cap reached", log)
        self.assertNotIn("distinctive-body", log)

    def test_hook_log_never_holds_content_or_exception_text(self):
        sd = self.vault / ".secondbrain"
        sd.mkdir()
        (sd / "hook-state").write_text("a file where a directory is expected")  # forces an exception
        marker = "very-private-prompt-text"
        out = self.hook("codex", {"hook_event_name": "UserPromptSubmit", "session_id": "L",
                                  "prompt": f"{marker} " * 3})
        self.assertEqual(out.strip(), "{}")
        log = (sd / "hook.log").read_text()
        self.assertIn("hook error", log)
        self.assertNotIn(marker, log)
        self.assertNotIn("hook-state", log)            # no paths / exception messages
        self.assertNotIn(str(self.vault), log)

    def test_hook_log_is_rotated(self):
        sd = self.vault / ".secondbrain"
        sd.mkdir()
        (sd / "hook.log").write_text("x" * (self.h.DEFAULTS["max_log_bytes"] + 10))
        self.h._log(str(self.vault), "fresh")
        self.assertTrue((sd / "hook.log.1").exists())
        self.assertLess((sd / "hook.log").stat().st_size, 1000)

    def test_nothing_is_deleted_automatically(self):
        d = self.vault / ".secondbrain" / "captures"
        d.mkdir(parents=True)
        old = d / "2000-01-01.jsonl"
        old.write_text("{}\n")
        self.hook("codex", {"hook_event_name": "SessionStart", "session_id": "r", "cwd": str(self.vault)})
        self.stop("r", "hello there world")
        self.assertTrue(old.exists())                   # only `sb captures prune` removes data
        self.assertEqual(self.h.prune_captures(str(self.vault)), ["2000-01-01.jsonl"])


class CodexSchemaTests(VaultCase):
    """Output keys checked against openai/codex codex-rs/hooks/schema/generated/*.output.schema.json
    (additionalProperties=false; hookSpecificOutput = hookEventName + additionalContext)."""
    TOP = {"continue", "decision", "hookSpecificOutput", "reason", "stopReason",
           "suppressOutput", "systemMessage"}

    def test_outputs_only_use_schema_keys(self):
        for ev, extra in (("SessionStart", {"source": "startup"}),
                          ("UserPromptSubmit", {"prompt": "how do I copy the sqlite database"}),
                          ("Stop", {"last_assistant_message": "done"})):
            out = json.loads(self.hook("codex", dict({"hook_event_name": ev, "session_id": "z",
                                                      "cwd": str(self.vault)}, **extra)))
            self.assertLessEqual(set(out), self.TOP)
            if "hookSpecificOutput" in out:
                self.assertEqual(set(out["hookSpecificOutput"]), {"hookEventName", "additionalContext"})
                self.assertEqual(out["hookSpecificOutput"]["hookEventName"], ev)

    def test_hooks_json_uses_documented_fields(self):
        entries = self.h.codex_hook_entries(str(self.vault))
        for groups in entries.values():
            for g in groups:
                for hk in g["hooks"]:
                    self.assertEqual(hk["type"], "command")
                    self.assertLessEqual(set(hk), {"type", "command", "statusMessage", "timeout",
                                                   "additionalContextLimit"})


class InstallTests(VaultCase):
    def test_codex_merge_is_idempotent_and_keeps_foreign_hooks(self):
        tgt = Path(self.tmp.name) / "codex"
        tgt.mkdir()
        foreign = {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "other.sh"}]}]}}
        (tgt / "hooks.json").write_text(json.dumps(foreign))
        plan = self.h.install("codex", str(self.vault), apply=False, target=str(tgt))
        self.assertFalse(plan["applied"])
        self.assertEqual(json.loads((tgt / "hooks.json").read_text()), foreign)  # dry run
        self.h.install("codex", str(self.vault), apply=True, target=str(tgt))
        self.h.install("codex", str(self.vault), apply=True, target=str(tgt))
        data = json.loads((tgt / "hooks.json").read_text())
        stops = data["hooks"]["Stop"]
        self.assertEqual(sum(1 for g in stops for h in g["hooks"] if h.get("statusMessage") == "secondbrain"), 1)
        self.assertTrue(any(h.get("command") == "other.sh" for g in stops for h in g["hooks"]))
        self.assertEqual(set(data["hooks"]), {"SessionStart", "UserPromptSubmit", "Stop", "PreCompact"})
        self.assertTrue(list(tgt.glob("hooks.json.bak-*")))
        self.assertEqual(data["hooks"]["SessionStart"][0]["matcher"], "startup|resume|clear|compact")
        self.assertEqual(data["hooks"]["PreCompact"][0]["matcher"], "manual|auto")

    def test_codex_refuses_invalid_json(self):
        tgt = Path(self.tmp.name) / "codex2"
        tgt.mkdir()
        (tgt / "hooks.json").write_text("{oops")
        with self.assertRaises(ValueError):
            self.h.install("codex", str(self.vault), apply=True, target=str(tgt))
        self.assertEqual((tgt / "hooks.json").read_text(), "{oops")

    def test_antigravity_plugin_layout_matches_documented_structure(self):
        out = Path(self.tmp.name) / "agy"
        self.h.render_adapter("antigravity", out, str(self.vault))
        plugin = json.loads((out / "plugin.json").read_text())
        import re
        self.assertTrue(re.match(r"^[a-z0-9]+(-[a-z0-9]+)*$", plugin["name"]))
        hooks = json.loads((out / "hooks.json").read_text())["secondbrain"]
        for ev in ("SessionStart", "PreInvocation", "Stop"):
            self.assertIsInstance(hooks[ev], list)            # flat handler arrays
            self.assertEqual(hooks[ev][0]["type"], "command")
            self.assertTrue(hooks[ev][0]["command"].startswith("./scripts/"))  # relative, no ${PLUGIN_ROOT}
            self.assertTrue(os.access(out / hooks[ev][0]["command"][2:], os.X_OK))
        mcp = json.loads((out / "mcp_config.json").read_text())
        self.assertEqual(mcp["mcpServers"]["secondbrain"]["args"], ["mcp"])
        self.assertTrue((out / "rules" / "AGENTS.md").is_file())
        self.assertTrue((out / "skills" / "secondbrain-memory" / "SKILL.md").is_file())
        # the generated hook script drives the real bridge end to end
        p = subprocess.run([str(out / "scripts" / "session-start.sh")], input=json.dumps(
            {"conversationId": "x", "workspacePaths": [str(self.vault)]}), text=True,
            capture_output=True, env=self.env)
        self.assertIn("injectSteps", json.loads(p.stdout))

    def test_status_does_not_equate_files_with_loaded(self):
        home = Path(self.tmp.name) / "home"
        home.mkdir()
        old = os.environ.get("HOME")
        os.environ["HOME"] = str(home)
        try:
            self.h.install("codex", str(self.vault), apply=True)           # default target ~/.codex
            row = {r["harness"]: r for r in self.h.status(str(self.vault))["harnesses"]}["codex"]
            self.assertTrue(row["adapter_files_present"])
            self.assertEqual(row["loaded_in_client"], "unknown")
            self.assertFalse(row["verified_in_installed_client"])
            self.assertNotIn("adapter_installed", row)
            p = subprocess.run([SB, "harness", "status"], text=True, capture_output=True,
                               env={**self.env, "HOME": str(home)})
            self.assertIn("loaded_in_client=unknown", p.stdout)
        finally:
            if old is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = old

    def test_antigravity_install_requires_explicit_experimental_opt_in(self):
        tgt = Path(self.tmp.name) / "plugins"
        with self.assertRaises(ValueError):
            self.h.install("antigravity", str(self.vault), apply=True, target=str(tgt))
        self.assertFalse(tgt.exists())
        p = subprocess.run([SB, "harness", "install", "antigravity", "--apply", "--target", str(tgt)],
                           text=True, capture_output=True, env=self.env)
        self.assertEqual(p.returncode, 1)
        self.assertIn("EXPERIMENTAL", p.stderr)
        self.assertFalse(tgt.exists())
        res = self.h.install("antigravity", str(self.vault), apply=True, target=str(tgt), experimental=True)
        self.assertTrue((tgt / "secondbrain" / "plugin.json").is_file())
        self.assertTrue(res["applied"])
        row = {r["harness"]: r for r in self.h.status(str(self.vault))["harnesses"]}["antigravity"]
        self.assertIn("EXPERIMENTAL", row["maturity"])

    def test_antigravity_both_documented_session_start_shapes_are_available(self):
        a = json.loads(self.hook("antigravity", {"conversationId": "q", "workspacePaths": [str(self.vault)]},
                                 event="SessionStart"))
        b = json.loads(self.hook("antigravity", {"conversationId": "q", "workspacePaths": [str(self.vault)]},
                                 event="SessionStart", extra=["--format", "antigravity-user"]))
        self.assertIn("systemMessage", a["injectSteps"][0])
        self.assertIsInstance(b["injectSteps"][0]["userMessage"], str)

    @unittest.skipUnless(os.environ.get("SB_AG_PLUGIN_SCHEMA"),
                         "set SB_AG_PLUGIN_SCHEMA to https://antigravity.google/schemas/v1/plugin.json saved locally")
    def test_plugin_manifest_validates_against_published_schema(self):
        import jsonschema
        out = Path(self.tmp.name) / "agy2"
        self.h.render_adapter("antigravity", out, str(self.vault))
        schema = json.loads(Path(os.environ["SB_AG_PLUGIN_SCHEMA"]).read_text())
        jsonschema.validate(json.loads((out / "plugin.json").read_text()), schema)

    def test_status_never_claims_installed_client_verification(self):
        rows = self.h.status(str(self.vault))["harnesses"]
        self.assertEqual({r["harness"] for r in rows},
                         {"codex", "antigravity", "hermes", "claude-code", "generic"})
        self.assertTrue(all(r["verified_in_installed_client"] is False for r in rows))

    def test_unknown_harness_rejected(self):
        with self.assertRaises(ValueError):
            self.h.render_adapter("nope", Path(self.tmp.name) / "x", str(self.vault))


class HermesProviderTests(VaultCase):
    def load_provider(self, abc_path=None):
        out = Path(self.tmp.name) / "hermes_plugin"
        (self.vault / "execution").symlink_to(EXEC)  # a real vault is the repo checkout
        self.h.render_adapter("hermes", out, str(self.vault))
        sys.modules.pop("agent", None)
        sys.modules.pop("agent.memory_provider", None)
        if abc_path:
            import types
            pkg = types.ModuleType("agent"); pkg.__path__ = []
            spec = importlib.util.spec_from_file_location("agent.memory_provider", abc_path)
            mod = importlib.util.module_from_spec(spec)
            sys.modules["agent"] = pkg
            sys.modules["agent.memory_provider"] = mod
            spec.loader.exec_module(mod)
        spec = importlib.util.spec_from_file_location("sb_hermes_plugin", out / "__init__.py")
        plugin = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(plugin)
        return plugin

    def lifecycle(self, plugin):
        reg = []
        class Ctx:
            def register_memory_provider(self, p): reg.append(p)
        plugin.register(Ctx())
        prov = reg[0]
        self.assertEqual(prov.name, "secondbrain")
        os.environ["HERMES_HOME"] = str(Path(self.tmp.name) / "hh")
        try:
            self.assertTrue(prov.is_available())
            prov.initialize("sess-1", hermes_home=os.environ["HERMES_HOME"], platform="cli",
                            cwd=str(self.vault), agent_context="primary")
            self.assertIn("Second Brain", prov.system_prompt_block())
            self.store.create_note(str(self.vault), "lesson", "kafka-lag", title="Kafka lag lesson",
                                   body="Consumer lag spikes when partitions are rebalanced during deploys.",
                                   actor="t", source="t")
            self.assertIn("Kafka", prov.prefetch("why does kafka consumer lag spike during deploys"))
            prov.sync_turn("question about kafka", "answer about kafka", session_id="sess-1")
            prov.shutdown()
            self.assertEqual(len(self.captures()), 1)
            prov.on_session_end([])
            self.assertEqual(len(self.captures()), 2)
            schemas = prov.get_tool_schemas()
            self.assertTrue(all({"name", "description", "parameters"} <= set(s) for s in schemas))
            res = json.loads(prov.handle_tool_call("secondbrain_remember", {
                "type": "lesson", "slug": "kafka-lag", "title": "Kafka lag lesson", "body": "dup"}))
            self.assertIn("error", res)  # dedup hard stop through the tool path
            got = json.loads(prov.handle_tool_call("secondbrain_read", {"path": "brain/lessons"}) or "{}")
            self.assertTrue(isinstance(got, dict))
            # non-primary contexts (cron/subagent) write nothing and recall nothing
            sub = reg[0].__class__()
            sub.initialize("sub-1", hermes_home=os.environ["HERMES_HOME"], cwd=str(self.vault),
                           agent_context="subagent")
            before = len(self.captures())
            sub.sync_turn("a", "b", session_id="sub-1")
            sub.on_session_end([])
            self.assertEqual(sub.prefetch("kafka consumer lag spike deploys"), "")
            self.assertEqual(sub.system_prompt_block(), "")
            self.assertEqual(len(self.captures()), before)
        finally:
            os.environ.pop("HERMES_HOME", None)

    def test_hermes_search_strict_is_opt_in_and_validates_boolean(self):
        plugin = self.load_provider(); reg = []
        class Ctx:
            def register_memory_provider(self, provider): reg.append(provider)
        plugin.register(Ctx()); prov = reg[0]
        prov.initialize('strict-test', hermes_home=str(Path(self.tmp.name) / 'hh'), cwd=str(self.vault))
        self.store.create_note(str(self.vault), 'note', 'aster-owner', title='Aster owner',
                               body='Aster owner is Mira.', actor='t', source='t')
        default = json.loads(prov.handle_tool_call('secondbrain_search', {'query': 'AbsentProject owner'}))
        self.assertTrue(default)
        strict = json.loads(prov.handle_tool_call('secondbrain_search', {
            'query': 'AbsentProject owner', 'strict': True}))
        self.assertEqual(strict, [])
        known = json.loads(prov.handle_tool_call('secondbrain_search', {'query': 'Aster owner', 'strict': True}))
        self.assertEqual(len(known), 1)
        for invalid in ('false', 0, 1, None, []):
            result = json.loads(prov.handle_tool_call('secondbrain_search', {'query': 'Aster owner', 'strict': invalid}))
            self.assertIn('error', result)
        schema = next(s for s in prov.get_tool_schemas() if s['name']=='secondbrain_search')
        self.assertEqual(schema['parameters']['properties']['strict']['type'], 'boolean')
        prov.shutdown()

    def test_background_capture_lifecycle(self):
        import threading, time
        plugin = self.load_provider()
        reg = []
        class Ctx:
            def register_memory_provider(self, p): reg.append(p)
        plugin.register(Ctx())
        prov = reg[0]
        prov.initialize("bg", hermes_home=str(Path(self.tmp.name) / "hh"), cwd=str(self.vault))
        order, real = [], prov._core.capture
        def slow(vault, harness, sid, project, prompt="", assistant="", kind="turn", cfg=None):
            if kind == "turn":
                time.sleep(0.4)
            order.append(kind)
            return real(vault, harness, sid, project, prompt, assistant, kind, cfg)
        prov._core.capture = slow
        t0 = time.time()
        prov.sync_turn("u", "a", session_id="bg")
        self.assertLess(time.time() - t0, 0.2)            # sync_turn must not block
        prov.on_session_end([])                            # drains the queued turn first
        self.assertEqual(order, ["turn", "session_end"])
        prov.sync_turn("u2", "a2", session_id="bg")
        prov.shutdown()                                    # shutdown waits for in-flight capture
        self.assertEqual(order.count("turn"), 2)
        self.assertEqual(len(self.captures()), 3)
        def boom(*a, **k):
            raise RuntimeError("disk on fire")
        prov._core.capture = boom
        prov.sync_turn("x", "y", session_id="bg")          # a failing capture never raises into Hermes
        prov.shutdown()
        prov.on_session_end([])

    def test_slow_capture_does_not_block_next_turn_or_spawn_more_workers(self):
        import threading, time
        plugin = self.load_provider()
        prov = plugin.SecondBrainProvider()
        prov.initialize("busy", cwd=str(self.vault))
        entered, release = threading.Event(), threading.Event()
        calls = []
        def slow(*args, **kwargs):
            calls.append((args, kwargs))
            entered.set()
            release.wait(6)
        prov._core.capture = slow
        prov.sync_turn("first private prompt", "first reply")
        self.assertTrue(entered.wait(2))
        first = prov._thread
        timer = threading.Timer(0.4, release.set)
        timer.start()
        try:
            start = time.monotonic()
            prov.sync_turn("second private prompt", "second reply")
            self.assertLess(time.monotonic() - start, 0.2)
            self.assertIs(prov._thread, first)
            self.assertEqual(len(calls), 1)
        finally:
            release.set()
            timer.join()
            prov.shutdown()
        text = (self.vault / ".secondbrain" / "hook.log").read_text()
        self.assertIn("busy", text)
        self.assertNotIn("private prompt", text)
        self.assertNotIn("reply", text)
        prov.sync_turn("third", "third reply")
        prov.shutdown()
        self.assertEqual(len(calls), 2)  # future turns recover once worker finishes

    def test_concurrent_sync_calls_keep_at_most_one_worker(self):
        import threading
        plugin = self.load_provider()
        prov = plugin.SecondBrainProvider()
        prov.initialize("race", cwd=str(self.vault))
        entered, release = threading.Event(), threading.Event()
        calls = []
        def slow(*args, **kwargs):
            calls.append(args)
            entered.set()
            release.wait(6)
        prov._core.capture = slow
        prov.sync_turn("first", "reply")
        self.assertTrue(entered.wait(2))
        barrier = threading.Barrier(9)
        def submit(i):
            barrier.wait()
            prov.sync_turn("prompt " + str(i), "reply")
        workers = [threading.Thread(target=submit, args=(i,)) for i in range(8)]
        for t in workers: t.start()
        try:
            barrier.wait()
            for t in workers: t.join(1)
            self.assertTrue(all(not t.is_alive() for t in workers))
            self.assertEqual(len(calls), 1)
        finally:
            release.set()
            for t in workers: t.join(7)
            prov.shutdown()

    def test_busy_worker_timeout_does_not_write_early_end_marker(self):
        plugin = self.load_provider()
        prov = plugin.SecondBrainProvider()
        prov.initialize("timeout", cwd=str(self.vault))
        calls = []
        prov._core.capture = lambda *a, **k: calls.append((a, k))
        class StillBusy:
            def is_alive(self): return True
            def join(self, timeout): self.timeout = timeout
        busy = StillBusy()
        prov._thread = busy
        prov.on_session_end([])
        self.assertEqual(busy.timeout, 5.0)
        self.assertEqual(calls, [])
        prov.shutdown()
        log = (self.vault / ".secondbrain" / "hook.log").read_text()
        self.assertIn("session_end skipped", log)
        self.assertIn("shutdown", log)
        self.assertIn("still running", log)

    def test_start_context_refreshes_only_on_genuine_reset(self):
        plugin = self.load_provider()
        prov = plugin.SecondBrainProvider()
        prov.initialize("session-A", cwd=str(self.vault))
        calls = []
        state = {'text': 'synthetic-amber'}
        def build(*args, **kwargs):
            calls.append(state['text'])
            return state['text']
        prov._core.build_start_context = build
        self.assertIn('synthetic-amber', prov.system_prompt_block())
        state['text'] = 'synthetic-violet'
        self.assertIn('synthetic-amber', prov.system_prompt_block())
        for kwargs in ({'reason':'resume'}, {'reason':'branch'},
                       {'reason':'compression'}, {'rewound':True}, {}):
            prov.on_session_switch('session-continuation', reset=False, **kwargs)
            self.assertIn('synthetic-amber', prov.system_prompt_block())
        self.assertEqual(calls, ['synthetic-amber'])
        prov.on_session_switch('session-B', reset=True, parent_session_id='session-A')
        self.assertIsNone(prov._start_ctx)
        self.assertEqual(prov._session, 'session-B')
        self.assertEqual(prov._parent_session, 'session-A')
        self.assertIn('synthetic-violet', prov.system_prompt_block())
        self.assertEqual(calls, ['synthetic-amber', 'synthetic-violet'])
        state['text'] = 'synthetic-teal'
        prov.on_session_switch('session-B', reset=True)
        self.assertIn('synthetic-teal', prov.system_prompt_block())

    def test_global_switch_blocks_all_provider_paths_and_cached_context(self):
        from unittest.mock import patch
        plugin = self.load_provider()
        prov = plugin.SecondBrainProvider()
        prov.initialize("global-off", cwd=str(self.vault))
        prov._start_ctx = "previously cached private context"
        def snapshot():
            # execution is a fixture symlink; avoid following it into the source tree.
            return {str(p.relative_to(self.vault)): p.read_bytes()
                    for p in self.vault.rglob("*") if p.is_file()}
        for via in ("env", "config"):
            with self.subTest(via=via):
                if via == "config":
                    d = self.vault / ".secondbrain"
                    d.mkdir(exist_ok=True)
                    (d / "harness.json").write_text(json.dumps({"hooks": False}))
                with patch.dict(os.environ, {"SB_HOOKS": "0"} if via == "env" else {}):
                    before = snapshot()
                    self.assertEqual(prov.system_prompt_block(), "")
                    self.assertEqual(prov.prefetch("query about sqlite checkpointing"), "")
                    self.assertEqual(prov.get_tool_schemas(), [])
                    prov.sync_turn("private turn", "private reply")
                    prov.on_session_end([])
                    prov.shutdown()
                    for tool, args in (("secondbrain_search", {"query": "sqlite"}),
                                       ("secondbrain_read", {"path": "context/user.md"}),
                                       ("secondbrain_remember", {"type": "lesson", "slug": "off",
                                                                 "body": "must not be written"})):
                        res = json.loads(prov.handle_tool_call(tool, args))
                        self.assertIn("disabled", res.get("error", ""))
                    self.assertIsNone(prov._thread)
                    self.assertEqual(snapshot(), before)

    def test_provider_lifecycle_with_stand_in_abc(self):
        self.lifecycle(self.load_provider())

    @unittest.skipUnless(os.environ.get("HERMES_MEMORY_PROVIDER_PY"),
                         "set HERMES_MEMORY_PROVIDER_PY to hermes-agent's agent/memory_provider.py")
    def test_provider_lifecycle_against_real_hermes_abc(self):
        plugin = self.load_provider(os.environ["HERMES_MEMORY_PROVIDER_PY"])
        from agent.memory_provider import MemoryProvider
        self.assertTrue(issubclass(plugin.SecondBrainProvider, MemoryProvider))
        self.lifecycle(plugin)


if __name__ == "__main__":
    unittest.main()
