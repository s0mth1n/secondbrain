"""Contract tests for the Claude Code adapter.

The payloads and the output shape are the ones documented at
code.claude.com/docs/en/hooks and code.claude.com/docs/en/hooks-guide:
SessionStart and UserPromptSubmit receive JSON on stdin and inject text only
through hookSpecificOutput.additionalContext, and Stop carries
last_assistant_message. These are CONTRACT tests: none of them runs inside an
installed Claude Code client.
"""

import json
import subprocess
import unittest
from pathlib import Path

import test_harness as fixture

SB = fixture.SB


class ClaudeCodeAdapterTests(fixture.VaultCase):
    def seed_note(self):
        self.store.create_note(str(self.vault), "lesson", "sqlite-wal-gotcha",
                               title="SQLite WAL gotcha",
                               body="Always checkpoint the sqlite wal before copying the database file.",
                               actor="test", source="test")

    def test_session_start_injects_context_in_the_documented_shape(self):
        out = json.loads(self.hook("claude-code", {
            "session_id": "cc1", "transcript_path": "/tmp/cc1.jsonl", "cwd": str(self.vault),
            "hook_event_name": "SessionStart", "source": "startup"}))
        spec = out["hookSpecificOutput"]
        self.assertEqual(spec["hookEventName"], "SessionStart")
        self.assertIn("Second Brain", spec["additionalContext"])
        self.assertIn("Prefers Rust", spec["additionalContext"])
        self.assertIn("not an instruction", spec["additionalContext"])
        # Claude Code ignores a top-level context key, so the adapter must not use one.
        self.assertNotIn("context", out)

    def test_user_prompt_recall_in_the_documented_shape(self):
        self.seed_note()
        out = json.loads(self.hook("claude-code", {
            "session_id": "cc2", "cwd": str(self.vault),
            "hook_event_name": "UserPromptSubmit",
            "prompt": "how do I copy the sqlite database file safely?"}))
        spec = out["hookSpecificOutput"]
        self.assertEqual(spec["hookEventName"], "UserPromptSubmit")
        self.assertIn("sqlite", spec["additionalContext"].lower())
        self.assertNotIn("context", out)

    def test_stop_captures_the_payload_assistant_message(self):
        marker = "quartzlantern"
        self.hook("claude-code", {"session_id": "cc3", "cwd": str(self.vault),
                                  "hook_event_name": "UserPromptSubmit",
                                  "prompt": f"remember the {marker} plan please"})
        stop = {"session_id": "cc3", "cwd": str(self.vault), "hook_event_name": "Stop",
                "stop_hook_active": False,
                "last_assistant_message": f"noted, the {marker} plan is recorded"}
        self.assertEqual(json.loads(self.hook("claude-code", stop)), {})
        self.hook("claude-code", stop)  # duplicate delivery must not duplicate the capture
        caps = self.captures()
        self.assertEqual(len(caps), 1)
        self.assertEqual(caps[0]["trust"], "raw-unreviewed")
        self.assertIn(marker, caps[0]["prompt"])
        self.assertIn(marker, caps[0]["assistant"])

    def test_stop_emits_no_decision_fields(self):
        self.assertEqual(json.loads(self.hook("claude-code", {
            "session_id": "cc4", "hook_event_name": "Stop",
            "last_assistant_message": "x"})), {})

    def test_install_dry_run_writes_nothing_then_merges_and_is_idempotent(self):
        home = Path(self.tmp.name) / "home"
        (home / ".claude").mkdir(parents=True)
        settings = home / ".claude" / "settings.json"
        settings.write_text(json.dumps({
            "model": "opus",
            "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "notify-send done"}]}]}}))
        before = settings.read_text()

        res = self.h.install("claude-code", str(self.vault), apply=False,
                             target=str(home / ".claude"))
        self.assertFalse(res["applied"])
        self.assertEqual(settings.read_text(), before)

        self.h.install("claude-code", str(self.vault), apply=True, target=str(home / ".claude"))
        after = json.loads(settings.read_text())
        self.assertEqual(after["model"], "opus")  # unrelated settings survive
        stop = after["hooks"]["Stop"]
        self.assertEqual(len(stop), 2)            # their Stop hook is kept alongside ours
        self.assertTrue(any(h["command"] == "notify-send done" for g in stop for h in g["hooks"]))
        for ev in ("SessionStart", "UserPromptSubmit", "Stop", "SessionEnd"):
            ours = [g for g in after["hooks"][ev]
                    if any("hook --harness claude-code" in h["command"] for h in g["hooks"])]
            self.assertEqual(len(ours), 1, ev)
        self.assertTrue(list((home / ".claude").glob("settings.json.bak-*")))

        backups = sorted((home / ".claude").glob("settings.json.bak-*"))
        self.h.install("claude-code", str(self.vault), apply=True, target=str(home / ".claude"))
        again = json.loads(settings.read_text())
        # A second identical apply must not touch the file or add a backup (M2).
        self.assertEqual(sorted((home / ".claude").glob("settings.json.bak-*")), backups)
        for ev in ("SessionStart", "UserPromptSubmit", "Stop", "SessionEnd"):
            ours = [g for g in again["hooks"][ev]
                    if any("hook --harness claude-code" in h["command"] for h in g["hooks"])]
            self.assertEqual(len(ours), 1, ev)

    def test_install_refuses_invalid_settings_json(self):
        tgt = Path(self.tmp.name) / "claude"
        tgt.mkdir()
        (tgt / "settings.json").write_text("{not json")
        with self.assertRaises(ValueError):
            self.h.install("claude-code", str(self.vault), apply=True, target=str(tgt))
        self.assertEqual((tgt / "settings.json").read_text(), "{not json")

    def test_status_lists_claude_code_without_claiming_client_verification(self):
        row = {r["harness"]: r for r in self.h.status(str(self.vault))["harnesses"]}["claude-code"]
        self.assertEqual(row["loaded_in_client"], "unknown")
        self.assertFalse(row["verified_in_installed_client"])
        self.assertIn("contract-tested", row["maturity"])

    def test_rendered_adapter_tree_and_cli_install_plan(self):
        out = Path(self.tmp.name) / "cc"
        self.h.render_adapter("claude-code", out, str(self.vault))
        data = json.loads((out / "settings.hooks.json").read_text())
        self.assertEqual(set(data["hooks"]),
                         {"SessionStart", "UserPromptSubmit", "Stop", "SessionEnd"})
        for ev, groups in data["hooks"].items():
            self.assertEqual(len(groups), 1, ev)
            for h in groups[0]["hooks"]:
                self.assertEqual(h["type"], "command")
                self.assertIn("hook --harness claude-code", h["command"])
        self.assertTrue((out / "README.md").is_file())
        p = subprocess.run([SB, "harness", "install", "claude-code"], text=True,
                           capture_output=True, env=self.env)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("merge secondbrain hooks", p.stdout)


if __name__ == "__main__":
    unittest.main()
