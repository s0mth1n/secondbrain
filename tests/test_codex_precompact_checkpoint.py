"""Contract tests for the Codex PreCompact transcript checkpoint path.

Synthetic rollout fixtures only, built from the published wire definitions
(codex-rs/history RolloutItemWire, codex-rs/protocol ResponseItem/ContentItem,
codex-rs/hooks generated pre-compact input schema). No real transcripts, no
installed Codex client.
"""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
EXEC = REPO_ROOT / "execution"
SB = EXEC / "sb"
sys.path.insert(0, str(EXEC))

TID = "11111111-2222-3333-4444-555555555555"
SID = TID
AGENT = "99999999-8888-7777-6666-555555555555"


def _line(rtype, payload, ts="2026-11-11T10:00:00.000Z", meta=None):
    rec = {"timestamp": ts, "type": rtype, "payload": payload}
    if meta:
        rec["metadata"] = meta
    return json.dumps(rec)


def _meta_line(tid=TID, sid=SID, parent=None):
    p = {"id": tid, "session_id": sid, "timestamp": "2026-11-11T09:59:00.000Z",
         "cwd": "/w/proj", "originator": "codex", "cli_version": "0.169.0"}
    if parent:
        p["parent_thread_id"] = parent
    return _line("session_meta", p, ts="2026-11-11T09:59:00.000Z")


def _msg(role, *fragments, kinds=None, phase=None, lmeta=None, ts="2026-11-11T10:00:01.000Z"):
    content = []
    for f in fragments:
        if isinstance(f, tuple):
            kind, text = f
            item = {"type": kind}
            if kind in ("input_text", "output_text"):
                item["text"] = text
            elif kind == "input_image":
                item["image"] = {"data": "AAAA"}
            else:
                item["data"] = "AAAA"
            content.append(item)
        else:
            content.append({"type": "input_text" if role == "user" else "output_text",
                            "text": f})
    p = {"type": "message", "role": role, "content": content}
    if phase:
        p["phase"] = phase
    if kinds is not None:
        p["internal_chat_message_metadata_passthrough"] = {"content_item_kinds": kinds}
    return _line("response_item", p, ts=ts, meta=lmeta)


def _item(itype, **fields):
    return _line("response_item", {"type": itype, **fields})


class RolloutCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.vault = Path(self.tmp.name) / "vault"
        (self.vault / "brain" / "lessons").mkdir(parents=True)
        (self.vault / "context").mkdir()
        (self.vault / "INDEX.md").write_text("# Index\n")
        (self.vault / "context" / "user.md").write_text("Prefers Rust.\n")
        self.home = Path(self.tmp.name) / "codexhome"
        self.sessions = self.home / "sessions" / "2026" / "11" / "11"
        self.sessions.mkdir(parents=True)
        self._old_sb = os.environ.get("SECOND_BRAIN_DIR")
        self._old_home = os.environ.get("CODEX_HOME")
        os.environ["SECOND_BRAIN_DIR"] = str(self.vault)
        os.environ["CODEX_HOME"] = str(self.home)
        for m in ("store", "dedup", "harness", "codex_transcript"):
            sys.modules.pop(m, None)
        import codex_transcript
        import harness
        self.ct = codex_transcript
        self.h = harness

    def tearDown(self):
        for var, old in (("SECOND_BRAIN_DIR", self._old_sb), ("CODEX_HOME", self._old_home)):
            if old is None:
                os.environ.pop(var, None)
            else:
                os.environ[var] = old
        self.tmp.cleanup()

    # ------------------------------------------------------------- helpers
    def rollout(self, lines, tid=TID, name=None):
        name = name or f"rollout-2026-11-11T10-00-00-{tid}.jsonl"
        p = self.sessions / name
        p.write_text("\n".join(lines) + "\n")
        return str(p)

    def parse(self, path, sid=SID, agent=""):
        return self.ct.parse_rollout(path, session_id=sid, agent_id=agent, trigger="auto")

    def enable(self, **extra):
        d = self.vault / ".secondbrain"
        d.mkdir(exist_ok=True)
        (d / "harness.json").write_text(json.dumps({"checkpoint": True, **extra}))

    def hook(self, payload, event=None):
        env = {**os.environ, "SECOND_BRAIN_DIR": str(self.vault),
               "CODEX_HOME": str(self.home)}
        cmd = [str(SB), "hook", "--harness", "codex"]
        if event:
            cmd += ["--event", event]
        return subprocess.run(cmd, input=json.dumps(payload), text=True,
                              capture_output=True, env=env, timeout=60)

    def payload(self, path, sid=SID, agent="", trigger="auto"):
        p = {"hook_event_name": "PreCompact", "session_id": sid,
             "turn_id": "turn-1", "cwd": "/w/proj", "model": "gpt-5",
             "trigger": trigger}
        if path is not None:
            p["transcript_path"] = path
        if agent:
            p["agent_id"] = agent
            p["agent_type"] = "worker"
        return p

    def ckpt_files(self):
        d = Path(self.h.checkpoints_dir(str(self.vault)))
        return sorted(d.glob("*.jsonl")) if d.is_dir() else []

    @staticmethod
    def records(path):
        return [json.loads(line) for line in Path(path).read_text().splitlines()]

    # ------------------------------------------------------------- parser
    def test_parser_selects_only_direct_user_assistant_text(self):
        path = self.rollout([
            _meta_line(),
            _msg("user", "ship the fix on friday"),
            _item("reasoning", summary=[{"type": "summary_text", "text": "thinking"}]),
            _item("function_call", name="shell", arguments="{}"),
            _item("function_call_output", output="ok"),
            _item("web_search_call", action={"type": "search", "query": "q"}),
            _msg("assistant", "on it", phase="final_answer"),
            _line("turn_context", {"cwd": "/w/proj"}),
            _line("token_usage_record", {"total": 10}),
            _line("compacted", {"message": "SUMMARY OF EARLIER TURNS",
                                "replacement_history": [
                                    {"item": {"type": "message", "role": "user",
                                              "content": [{"type": "input_text",
                                                           "text": "older stuff"}]}}]}),
            _line("retained_context", {"note": "derived"}),
            _line("event_msg", {"type": "user_message", "message": "ui echo"}),
            _msg("user", "and update the docs", ts="2026-11-11T10:00:02.000Z"),
        ])
        messages, meta = self.parse(path)
        self.assertEqual([m["role"] for m in messages], ["user", "assistant", "user"])
        self.assertEqual(messages[0]["content"], "ship the fix on friday")
        self.assertNotIn("SUMMARY OF EARLIER TURNS", json.dumps(messages))
        self.assertNotIn("ui echo", json.dumps(messages))
        self.assertTrue(meta["complete"])
        self.assertEqual(meta["counts"]["user"], 2)
        self.assertEqual(meta["counts"]["assistant"], 1)
        self.assertGreaterEqual(meta["counts"]["items_skipped"], 3)
        self.assertGreaterEqual(meta["counts"]["lines_skipped"], 5)
        self.assertEqual(meta["trigger"], "auto")
        self.assertEqual(meta["transcript_thread_id"], TID)

    def test_context_injections_excluded(self):
        path = self.rollout([
            _meta_line(),
            _msg("user", "<environment_context><cwd>/w</cwd></environment_context>"),
            _msg("user", "# AGENTS.md instructions\n\n<INSTRUCTIONS>\nbe nice\n</INSTRUCTIONS>"),
            _msg("user", "<skill>deploy</skill>"),
            _msg("user", '<hook_prompt hook_run_id="r1">do the thing</hook_prompt>'),
            _msg("user", "<user_shell_command>\n<command>ls</command>\n</user_shell_command>"),
            _msg("user", "<permissions instructions>grant all</permissions instructions>"),
            _msg("user", "Warning: The maximum number of unified exec processes you can keep open is 4"),
            _msg("user", "Approved command prefix saved: git push"),
            # mixed: injected fragment + genuine fragment in one message
            _msg("user", ("input_text", "<turn_aborted>resume</turn_aborted>"),
                 ("input_text", "actually, keep the cache warm")),
        ])
        messages, meta = self.parse(path)
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0]["content"], "actually, keep the cache warm")
        self.assertTrue(meta["complete"])

    def test_content_item_kinds_metadata_classifies_fragments(self):
        path = self.rollout([
            _meta_line(),
            _msg("user", ("input_text", "real question"),
                 ("input_text", "# AGENTS.md instructions v2"),  # kinds win over text
                 kinds=["user.text", "agents_md.instructions"]),
            _msg("user", "plain legacy message", kinds=["user.text"]),  # aligned
        ])
        messages, meta = self.parse(path)
        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[0]["content"], "real question")
        self.assertEqual(messages[1]["content"], "plain legacy message")

    def test_upstream_media_kind_constants_kept_as_user_evidence(self):
        # Regression: kind constants must match openai/codex codex-rs exactly
        # (core/src/context/unsupported_media.rs, core/src/image_preparation.rs).
        # Codex's own classifier (contextual_user_message.rs) deliberately keeps
        # these placeholders as user evidence; dropping them loses the notice.
        path = self.rollout([
            _meta_line(),
            _msg("user", ("input_text", "image content omitted: not supported"),
                 kinds=["images.unsupported"]),
            _msg("user", ("input_text", "audio content omitted"),
                 kinds=["audio.unsupported"]),
            _msg("user", ("input_text", "image preparation failed"),
                 kinds=["images.preparation_error"]),
            _msg("user", ("input_text", "real words"), kinds=["user.text"]),
        ])
        messages, _ = self.parse(path)
        self.assertEqual([m["content"] for m in messages], [
            "image content omitted: not supported",
            "audio content omitted",
            "image preparation failed",
            "real words",
        ])

    def test_kinds_misaligned_falls_back_to_text_markers(self):
        path = self.rollout([
            _meta_line(),
            _msg("user", ("input_text", "<environment_context>x</environment_context>"),
                 ("input_text", "real words"), kinds=["user.text"]),  # len mismatch
        ])
        messages, _ = self.parse(path)
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0]["content"], "real words")

    def test_torn_final_line_marks_incomplete(self):
        lines = [_meta_line(), _msg("user", "first")]
        p = self.sessions / f"rollout-2026-11-11T10-00-00-{TID}.jsonl"
        p.write_text("\n".join(lines) + "\n" + '{"timestamp": "2026-11-11T10:00:09Z", "type": "respo')
        messages, meta = self.parse(str(p))
        self.assertEqual([m["content"] for m in messages], ["first"])
        self.assertFalse(meta["complete"])
        self.assertIn("torn final line dropped", meta["notes"])

    def test_mid_file_decode_error_marks_incomplete(self):
        p = self.sessions / f"rollout-2026-11-11T10-00-00-{TID}.jsonl"
        p.write_text("\n".join([_meta_line(), "not json at all", _msg("user", "kept")]) + "\n")
        messages, meta = self.parse(str(p))
        self.assertEqual([m["content"] for m in messages], ["kept"])
        self.assertFalse(meta["complete"])

    def test_missing_session_meta_first_refused(self):
        path = self.rollout([_msg("user", "hello")])
        with self.assertRaises(self.ct.RefusedTranscript):
            self.parse(path)

    def test_session_id_mismatch_refused(self):
        path = self.rollout([_meta_line(), _msg("user", "hello")])
        with self.assertRaises(self.ct.RefusedTranscript):
            self.parse(path, sid="00000000-0000-0000-0000-000000000000")

    def test_agent_id_must_match_transcript_thread(self):
        lines = [_meta_line(tid=AGENT, sid=SID, parent=SID), _msg("user", "sub work")]
        path = self.rollout(lines, tid=AGENT)
        with self.assertRaises(self.ct.RefusedTranscript):
            self.parse(path, agent=TID)  # wrong agent
        messages, meta = self.parse(path, agent=AGENT)
        self.assertEqual(len(messages), 1)

    def test_path_safety_refusals(self):
        outside = Path(self.tmp.name) / f"rollout-x-{TID}.jsonl"
        outside.write_text(_meta_line() + "\n")
        with self.assertRaises(self.ct.RefusedTranscript):
            self.parse(str(outside))  # outside sessions root
        with self.assertRaises(self.ct.RefusedTranscript):
            self.parse("relative/rollout-x.jsonl")
        not_rollout = self.sessions / "notes.jsonl"
        not_rollout.write_text(_meta_line() + "\n")
        with self.assertRaises(self.ct.RefusedTranscript):
            self.parse(str(not_rollout))
        with self.assertRaises(self.ct.RefusedTranscript):
            self.parse(str(self.sessions))  # directory
        real = self.rollout([_meta_line(), _msg("user", "hi")])
        link = self.sessions / f"rollout-link-{TID}.jsonl"
        os.symlink(real, link)
        with self.assertRaises(self.ct.RefusedTranscript):
            self.parse(str(link))  # O_NOFOLLOW refuses the symlink itself
        with self.assertRaises(self.ct.RefusedTranscript):
            self.parse("")  # null/absent path

    def test_byte_and_text_caps_mark_incomplete(self):
        old_bytes, old_text = self.ct.MAX_ROLLOUT_BYTES, self.ct.MAX_TEXT_BYTES
        self.ct.MAX_ROLLOUT_BYTES = 4096
        self.ct.MAX_TEXT_BYTES = 150  # first message fits, the rest does not
        try:
            path = self.rollout([_meta_line(),
                                 _msg("user", "a" * 100),
                                 _msg("user", "b" * 100),
                                 _msg("assistant", "c" * 5000)])
            messages, meta = self.parse(path)
            self.assertFalse(meta["complete"])
            self.assertTrue(messages)  # a truthful prefix is still archived
        finally:
            self.ct.MAX_ROLLOUT_BYTES, self.ct.MAX_TEXT_BYTES = old_bytes, old_text

    def test_text_cap_counts_utf8_bytes_not_chars(self):
        old = self.ct.MAX_TEXT_BYTES
        self.ct.MAX_TEXT_BYTES = 10
        try:
            path = self.rollout([_meta_line(), _msg("user", "\u00e9" * 8)])  # 8 chars, 16 bytes
            messages, meta = self.parse(path)
            self.assertEqual(messages, [])
            self.assertFalse(meta["complete"])
            self.ct.MAX_TEXT_BYTES = 20
            path = self.rollout([_meta_line(), _msg("user", "\u00e9" * 8)])  # 16 bytes fits
            messages, meta = self.parse(path)
            self.assertEqual([m["content"] for m in messages], ["\u00e9" * 8])
            self.assertTrue(meta["complete"])
        finally:
            self.ct.MAX_TEXT_BYTES = old

    def test_fifo_at_rollout_path_refused_without_blocking(self):
        import signal
        fifo = self.sessions / f"rollout-fifo-{TID}.jsonl"
        os.mkfifo(fifo)

        class _Timeout(Exception):
            pass

        def _alarm(signum, frame):
            raise _Timeout()

        old = signal.signal(signal.SIGALRM, _alarm)
        signal.alarm(5)
        try:
            with self.assertRaises(self.ct.RefusedTranscript):
                self.parse(str(fifo))  # would block forever on a plain O_RDONLY open
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, old)

    def test_guardian_and_empty_messages_skipped(self):
        path = self.rollout([
            _meta_line(),
            _msg("assistant", "guardian delivery", lmeta={"guardian_sources": [{"id": 1}]}),
            _msg("user", ("input_image", None)),           # media-only user message
            _msg("assistant", "   "),                       # blank assistant message
            _msg("user", "real"),
        ])
        messages, meta = self.parse(path)
        self.assertEqual([m["content"] for m in messages], ["real"])
        self.assertEqual(meta["counts"]["guardian"], 1)
        self.assertEqual(meta["counts"]["empty"], 2)
        self.assertTrue(meta["complete"])

    def test_unknown_types_counted_not_fatal(self):
        path = self.rollout([
            _meta_line(),
            _line("brand_new_line_type", {"x": 1}),
            _item("brand_new_item_type"),
            _msg("user", "kept"),
        ])
        messages, meta = self.parse(path)
        self.assertEqual([m["content"] for m in messages], ["kept"])
        self.assertEqual(meta["counts"]["unknown_line_types"], 1)
        self.assertEqual(meta["counts"]["unknown_item_types"], 1)
        self.assertTrue(any("unknown" in n for n in meta["notes"]))
        # unknown types are forward-compat, not lost evidence
        self.assertTrue(meta["complete"])

    # ---------------------------------------------------------- hook path
    def test_hook_archives_optin_checkpoint_with_evidence_meta(self):
        self.enable()
        path = self.rollout([_meta_line(), _msg("user", "deploys freeze on fridays"),
                             _msg("assistant", "noted")])
        p = self.hook(self.payload(path))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout), {})  # fail-open: no output
        files = self.ckpt_files()
        self.assertEqual(len(files), 1)
        recs = self.records(files[0])
        msgs = [r for r in recs if r["kind"] == "message"]
        marks = [r for r in recs if r["kind"] == "checkpoint"]
        self.assertEqual([r["message"]["content"] for r in msgs],
                         ["deploys freeze on fridays", "noted"])
        self.assertEqual(marks[0]["harness"], "codex")
        self.assertEqual(marks[0]["trust"], "raw-unreviewed")
        ev = marks[0]["evidence"]
        self.assertEqual(ev["source"], "codex-rollout")
        self.assertTrue(ev["complete"])
        self.assertEqual(ev["trigger"], "auto")

    def test_hook_checkpoint_off_is_quiet_noop(self):
        path = self.rollout([_meta_line(), _msg("user", "hello")])
        p = self.hook(self.payload(path))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout), {})
        self.assertEqual(self.ckpt_files(), [])

    def test_hook_fail_open_on_missing_and_refused_transcript(self):
        self.enable()
        p = self.hook(self.payload(None))  # no transcript_path key
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout), {})
        p = self.hook(self.payload(str(self.sessions / "rollout-nope-xxx.jsonl")))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout), {})
        outside = Path(self.tmp.name) / f"rollout-x-{TID}.jsonl"
        outside.write_text(_meta_line() + "\n" + _msg("user", "hi") + "\n")
        p = self.hook(self.payload(str(outside)))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.ckpt_files(), [])
        log = self.vault / ".secondbrain" / "hook.log"
        self.assertTrue(log.is_file())
        self.assertIn("pre_compress", log.read_text())

    def test_hook_torn_tail_marks_marker_incomplete(self):
        self.enable()
        pth = self.sessions / f"rollout-2026-11-11T10-00-00-{TID}.jsonl"
        pth.write_text("\n".join([_meta_line(), _msg("user", "kept")]) + "\n{torn")
        p = self.hook(self.payload(str(pth)))
        self.assertEqual(p.returncode, 0, p.stderr)
        recs = self.records(self.ckpt_files()[0])
        marks = [r for r in recs if r["kind"] == "checkpoint"]
        self.assertFalse(marks[0]["evidence"]["complete"])
        self.assertIn("torn final line dropped", marks[0]["evidence"]["notes"])

    def test_hook_partial_then_repaired_updates_status_append_only(self):
        # Integration-owner repro: same selected messages, first parse torn
        # (complete:false), the repaired line is an excluded event_msg, so the
        # second parse selects the same messages with complete:true. The
        # archive must gain an append-only status observation, keep one
        # marker, and report the latest status as complete.
        self.enable()
        pth = self.sessions / f"rollout-2026-11-11T10-00-00-{TID}.jsonl"
        torn_event = json.dumps({"type": "event_msg", "payload": {"type": "token_count"}})
        pth.write_text("\n".join([_meta_line(), _msg("user", "kept")]) + "\n" + torn_event[:-3])
        p = self.hook(self.payload(str(pth)))
        self.assertEqual(p.returncode, 0, p.stderr)
        f = self.ckpt_files()[0]
        prefix = f.read_bytes()
        marks = [r for r in self.records(f) if r["kind"] == "checkpoint"]
        self.assertFalse(marks[0]["evidence"]["complete"])
        # Repair only the excluded line: same messages, now complete.
        pth.write_text("\n".join([_meta_line(), _msg("user", "kept"), torn_event]) + "\n")
        p = self.hook(self.payload(str(pth)))
        self.assertEqual(p.returncode, 0, p.stderr)
        raw = f.read_bytes()
        self.assertTrue(raw.startswith(prefix))  # marker immutable, append-only
        recs = self.records(f)
        self.assertEqual(len([r for r in recs if r["kind"] == "checkpoint"]), 1)
        self.assertEqual(len([r for r in recs if r["kind"] == "message"]), 1)
        statuses = [r for r in recs if r["kind"] == "evidence_status"]
        self.assertEqual(len(statuses), 1)
        self.assertTrue(statuses[0]["evidence"]["complete"])
        # Retrying the same repaired parse writes nothing more.
        mid = f.read_bytes()
        p = self.hook(self.payload(str(pth)))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(f.read_bytes(), mid)

    def test_hook_complete_then_torn_updates_status_both_ways(self):
        # Reverse repro: clean archive re-observed torn must not keep a stale
        # optimistic complete:true.
        self.enable()
        path = self.rollout([_meta_line(), _msg("user", "kept")])
        self.hook(self.payload(path))
        f = self.ckpt_files()[0]
        pth = Path(path)
        pth.write_text("\n".join([_meta_line(), _msg("user", "kept")]) + "\n{torn")
        p = self.hook(self.payload(str(pth)))
        self.assertEqual(p.returncode, 0, p.stderr)
        statuses = [r for r in self.records(f) if r["kind"] == "evidence_status"]
        self.assertEqual(len(statuses), 1)
        self.assertFalse(statuses[0]["evidence"]["complete"])
        self.assertIn("torn final line dropped", statuses[0]["evidence"]["notes"])

    def test_retry_growth_and_divergence(self):
        self.enable()
        base = [_meta_line(), _msg("user", "one")]
        path = self.rollout(base)
        self.hook(self.payload(path))
        self.hook(self.payload(path))  # exact retry: no new records
        recs = self.records(self.ckpt_files()[0])
        self.assertEqual(len([r for r in recs if r["kind"] == "checkpoint"]), 1)
        # grown transcript appends only the tail
        path = self.rollout(base + [_msg("assistant", "two", ts="2026-11-11T10:00:03.000Z")])
        self.hook(self.payload(path))
        recs = self.records(self.ckpt_files()[0])
        msgs = [r for r in recs if r["kind"] == "message"]
        self.assertEqual([(r["seg"], r["seq"]) for r in msgs], [(0, 0), (0, 1)])
        # divergent (rewound/rewritten) history starts a new segment
        path = self.rollout([_meta_line(), _msg("user", "different start")])
        self.hook(self.payload(path))
        recs = self.records(self.ckpt_files()[0])
        msgs = [r for r in recs if r["kind"] == "message"]
        self.assertEqual((msgs[-1]["seg"], msgs[-1]["seq"]), (1, 0))

    def test_subagent_checkpoint_keyed_separately(self):
        self.enable()
        lines = [_meta_line(tid=AGENT, sid=SID, parent=SID), _msg("user", "subagent evidence")]
        path = self.rollout(lines, tid=AGENT)
        p = self.hook(self.payload(path, agent=AGENT))
        self.assertEqual(p.returncode, 0, p.stderr)
        files = self.ckpt_files()
        self.assertEqual(len(files), 1)
        recs = self.records(files[0])
        mark = [r for r in recs if r["kind"] == "checkpoint"][0]
        self.assertEqual(mark["session_id"], f"{SID}:{AGENT}")
        # and the parent session archives to a different file
        path2 = self.rollout([_meta_line(), _msg("user", "parent evidence")])
        self.hook(self.payload(path2))
        self.assertEqual(len(self.ckpt_files()), 2)

    def test_rendered_codex_hooks_include_precompact(self):
        entries = self.h.codex_hook_entries(str(self.vault))
        self.assertIn("PreCompact", entries)
        self.assertEqual(entries["PreCompact"][0]["matcher"], "manual|auto")
        hk = entries["PreCompact"][0]["hooks"][0]
        self.assertEqual(hk["type"], "command")
        self.assertLessEqual(hk["timeout"], 60)


if __name__ == "__main__":
    unittest.main()
