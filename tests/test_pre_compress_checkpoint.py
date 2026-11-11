"""Contract tests for durable pre-compression transcript checkpoints.

Bridge level (harness.checkpoint_transcript) and Hermes-provider level
(stand-in ABC, like tests/test_harness.py). Nothing here runs inside an
installed Hermes client.
"""

import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
EXEC = REPO_ROOT / "execution"
sys.path.insert(0, str(EXEC))

MSGS = [{"role": "user", "content": "deploys freeze on fridays"},
        {"role": "assistant", "content": "noted, freezing deploys"}]


class CheckpointCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.vault = Path(self.tmp.name) / "vault"
        (self.vault / "brain" / "lessons").mkdir(parents=True)
        (self.vault / "context").mkdir()
        (self.vault / "INDEX.md").write_text("# Index\n")
        (self.vault / "context" / "user.md").write_text("Prefers Rust.\n")
        self._old = os.environ.get("SECOND_BRAIN_DIR")
        os.environ["SECOND_BRAIN_DIR"] = str(self.vault)
        for m in ("store", "dedup", "harness"):
            sys.modules.pop(m, None)
        import harness
        self.h = harness

    def tearDown(self):
        if self._old is None:
            os.environ.pop("SECOND_BRAIN_DIR", None)
        else:
            os.environ["SECOND_BRAIN_DIR"] = self._old
        self.tmp.cleanup()

    def enable(self, **extra):
        d = self.vault / ".secondbrain"
        d.mkdir(exist_ok=True)
        (d / "harness.json").write_text(json.dumps({"checkpoint": True, **extra}))

    def ckpt_dir(self):
        return Path(self.h.checkpoints_dir(str(self.vault)))

    def ckpt_files(self):
        d = self.ckpt_dir()
        return sorted(d.glob("*.jsonl")) if d.is_dir() else []

    @staticmethod
    def records(path):
        return [json.loads(line) for line in Path(path).read_text().splitlines()]


class BridgeCheckpointTests(CheckpointCase):
    def ckpt(self, messages, sid="s1", **kw):
        return self.h.checkpoint_transcript(str(self.vault), "hermes", sid, "proj",
                                            messages, **kw)

    def test_opt_in_default_off_raises_and_writes_nothing(self):
        with self.assertRaises(self.h.CheckpointError):
            self.ckpt(MSGS)
        self.assertEqual(self.ckpt_files(), [])

    def test_archives_ordered_evidence_and_marker(self):
        self.enable()
        d1 = self.ckpt(MSGS, require_checkpoint=True)
        files = self.ckpt_files()
        self.assertEqual(len(files), 1)
        recs = self.records(files[0])
        msgs = [r for r in recs if r["kind"] == "message"]
        marks = [r for r in recs if r["kind"] == "checkpoint"]
        self.assertEqual([r["message"] for r in msgs], MSGS)
        self.assertEqual([(r["seg"], r["seq"]) for r in msgs], [(0, 0), (0, 1)])
        self.assertEqual(len(marks), 1)
        self.assertEqual(marks[0]["id"], d1)
        self.assertEqual(marks[0]["messages"], 2)
        self.assertEqual(marks[0]["session_id"], "s1")
        self.assertTrue(marks[0]["require_checkpoint"])
        self.assertEqual(marks[0]["trust"], "raw-unreviewed")

    def test_repeated_messages_keep_order_and_count(self):
        # QA repro #1: content-only dedup collapsed 5 inputs to 2 rows.
        self.enable()
        u, a = {"role": "user", "content": "ok"}, {"role": "assistant", "content": "done"}
        msgs = [u, a, u, a, u]
        self.ckpt(msgs)
        recs = self.records(self.ckpt_files()[0])
        rows = [r for r in recs if r["kind"] == "message"]
        self.assertEqual([r["message"] for r in rows], msgs)
        self.assertEqual([r["seq"] for r in rows], [0, 1, 2, 3, 4])
        # QA repro #1b: a grown transcript whose new tail repeats content must append.
        self.ckpt(msgs + [u])
        rows = [r for r in self.records(self.ckpt_files()[0]) if r["kind"] == "message"]
        self.assertEqual([r["message"] for r in rows], msgs + [u])
        self.assertEqual(rows[-1]["seq"], 5)

    def test_retry_idempotent_and_overlap_appends_tail(self):
        self.enable()
        m1, m2 = MSGS
        d1 = self.ckpt([m1])
        f = self.ckpt_files()[0]
        before = f.read_bytes()
        self.assertEqual(self.ckpt([m1]), d1)  # exact retry
        self.assertEqual(f.read_bytes(), before)
        d2 = self.ckpt([m1, m2])  # grown transcript
        self.assertNotEqual(d1, d2)
        recs = self.records(f)
        self.assertEqual([r["message"] for r in recs if r["kind"] == "message"], [m1, m2])
        self.assertEqual(len([r for r in recs if r["kind"] == "checkpoint"]), 2)

    def test_divergent_transcript_starts_new_segment(self):
        self.enable()
        m1, m2 = MSGS
        self.ckpt([m1, m2])
        other = [{"role": "user", "content": "post-compaction tail"}]
        self.ckpt(other)  # not an extension: new segment re-archives everything
        recs = self.records(self.ckpt_files()[0])
        rows = [r for r in recs if r["kind"] == "message"]
        self.assertEqual([(r["seg"], r["seq"]) for r in rows], [(0, 0), (0, 1), (1, 0)])
        marks = [r for r in recs if r["kind"] == "checkpoint"]
        self.assertEqual([m["seg"] for m in marks], [0, 1])

    def test_torn_tail_is_truncated_never_glued(self):
        # QA repro #2: a crash's partial line glued the next record and lost it.
        self.enable()
        self.ckpt([{"role": "user", "content": "first"}])
        f = self.ckpt_files()[0]
        with open(f, "ab") as fh:
            fh.write(b'{"kind":"message","id":"deadbeef","mess')  # torn tail
        d = self.ckpt([{"role": "user", "content": "first"},
                       {"role": "assistant", "content": "SECOND-MSG"},
                       {"role": "user", "content": "third"}])
        self.assertTrue(d)
        raw = f.read_bytes()
        self.assertTrue(raw.endswith(b"\n"))
        recs = [json.loads(line) for line in raw.split(b"\n") if line]  # all parse
        texts = [r["message"]["content"] for r in recs if r["kind"] == "message"]
        self.assertEqual(texts, ["first", "SECOND-MSG", "third"])

    def test_symlinked_state_parent_refused_before_directory_creation(self):
        outside = Path(self.tmp.name) / 'synthetic-other'
        outside.mkdir()
        (self.vault / '.secondbrain').symlink_to(outside, target_is_directory=True)
        cfg = dict(self.h.DEFAULTS)
        cfg['checkpoint'] = True
        with self.assertRaises(self.h.CheckpointError):
            self.h.checkpoint_transcript(str(self.vault), 'test', 's', 'p', MSGS, cfg=cfg)
        self.assertEqual(list(outside.iterdir()), [])

    def test_symlinked_dir_refused(self):
        # QA repro #4: a symlinked checkpoint dir wrote outside the vault.
        self.enable()
        outside = Path(self.tmp.name) / "outside"
        outside.mkdir()
        (self.vault / ".secondbrain").mkdir(exist_ok=True)
        os.symlink(outside, self.ckpt_dir())
        with self.assertRaises(self.h.CheckpointError):
            self.ckpt(MSGS)
        self.assertEqual(list(outside.iterdir()), [])

    def test_symlinked_file_refused(self):
        # QA repro #4b/v2: a symlinked session file must be refused BEFORE any
        # repair/scan touches it - the earlier rb+ repair opened the symlink
        # and truncated an unterminated victim before O_NOFOLLOW rejected it.
        self.enable()
        self.ckpt([{"role": "user", "content": "a"}])
        f = self.ckpt_files()[0]
        victim = Path(self.tmp.name) / "victim.txt"
        victim.write_text("KEEP-LINE1\nKEEP-LINE2-NO-NEWLINE")
        f.unlink()
        os.symlink(victim, f)
        with self.assertRaises(self.h.CheckpointError):
            self.ckpt([{"role": "user", "content": "b"}])
        self.assertEqual(victim.read_text(), "KEEP-LINE1\nKEEP-LINE2-NO-NEWLINE")

    def test_dir_mode_0700_and_file_mode_0600(self):
        # QA repro #5: the checkpoint dir defaulted to 0755.
        self.enable()
        self.ckpt(MSGS)
        d = self.ckpt_dir()
        self.assertEqual(oct(d.stat().st_mode & 0o777), "0o700")
        self.assertEqual(oct(self.ckpt_files()[0].stat().st_mode & 0o777), "0o600")

    def test_preexisting_loose_dir_is_tightened_to_0700(self):
        # QA v2 repro #4c: an existing 0755 checkpoint dir kept its loose mode.
        self.enable()
        d = self.ckpt_dir()
        d.mkdir(mode=0o755)
        os.chmod(d, 0o755)
        self.ckpt(MSGS)
        self.assertEqual(oct(d.stat().st_mode & 0o777), "0o700")

    def test_missing_session_identity_raises(self):
        # QA repro #9 / host delegate path can pass a null child session id.
        self.enable()
        for sid in ("", None):
            with self.assertRaises(self.h.CheckpointError):
                self.ckpt(MSGS, sid=sid)

    def test_parent_session_id_recorded_when_given(self):
        self.enable()
        self.ckpt(MSGS, parent_session_id="parent-9")
        mark = [r for r in self.records(self.ckpt_files()[0]) if r["kind"] == "checkpoint"][0]
        self.assertEqual(mark["parent_session_id"], "parent-9")

    def test_redaction_applies_to_message_content(self):
        self.enable()
        secret = "sk-abcdef0123456789xyz"
        self.ckpt([{"role": "user", "content": "token " + secret}])
        text = self.ckpt_files()[0].read_text()
        self.assertNotIn(secret, text)
        self.assertIn("[REDACTED]", text)

    def test_sessions_are_isolated_per_file(self):
        self.enable()
        self.ckpt(MSGS, sid="s1")
        self.ckpt(MSGS, sid="s2")
        self.assertEqual(len(self.ckpt_files()), 2)

    def test_disabled_capture_raises(self):
        self.enable(capture=False)
        with self.assertRaises(self.h.CheckpointError):
            self.ckpt(MSGS)
        self.assertEqual(self.ckpt_files(), [])

    def test_kill_switch_env_raises(self):
        self.enable()
        os.environ["SB_CAPTURE"] = "0"
        try:
            with self.assertRaises(self.h.CheckpointError):
                self.ckpt(MSGS)
        finally:
            os.environ.pop("SB_CAPTURE", None)

    def test_size_cap_raises_instead_of_silent_skip(self):
        self.enable()
        cfg = self.h.load_config(str(self.vault))
        cfg["max_checkpoint_session_bytes"] = 10
        with self.assertRaises(self.h.CheckpointError):
            self.h.checkpoint_transcript(str(self.vault), "hermes", "s1", "proj",
                                         MSGS, cfg=cfg)

    def test_prune_removes_only_old_checkpoint_files(self):
        # QA repro #6b: no prune coverage existed for checkpoints.
        self.enable()
        self.ckpt(MSGS, sid="old")
        self.ckpt(MSGS, sid="new")
        old_f = [f for f in self.ckpt_files()
                 if self.h._checkpoint_path(str(self.vault), "hermes", "old") == str(f)][0]
        long_ago = 1_000_000_000
        os.utime(old_f, (long_ago, long_ago))
        removed = self.h.prune_checkpoints(str(self.vault), days=30)
        self.assertEqual(removed, [old_f.name])
        self.assertEqual(len(self.ckpt_files()), 1)

    def test_prune_takes_the_checkpoint_lock(self):
        # QA v2 repro #6: prune ran without the lock, so it could delete an
        # acknowledged archive between a checkpoint's scan and append.
        import threading
        self.enable()
        self.ckpt(MSGS)
        done = []
        with self.h._lock(str(self.vault), "checkpoints.lock"):
            t = threading.Thread(
                target=lambda: done.append(self.h.prune_checkpoints(str(self.vault), days=0)))
            t.start()
            t.join(2)
            self.assertFalse(done)  # still blocked on the lock
        t.join(5)
        self.assertEqual(len(done), 1)
        self.assertEqual(self.ckpt_files(), [])

    def test_checkpoint_after_prune_rearchives_full_transcript(self):
        # Acknowledged prefix must never be lost: after a prune removes the
        # file, the next checkpoint re-archives the whole transcript as seg 0.
        self.enable()
        m1, m2 = MSGS
        self.ckpt([m1, m2])
        self.h.prune_checkpoints(str(self.vault), days=0)
        self.ckpt([m1, m2, {"role": "user", "content": "c"}])
        rows = [r for f in self.ckpt_files() for r in self.records(f)
                if r["kind"] == "message"]
        self.assertEqual([(r["seg"], r["seq"]) for r in rows], [(0, 0), (0, 1), (0, 2)])

    def test_status_reports_checkpoint_state(self):
        self.enable()
        st = self.h.status(str(self.vault))
        self.assertTrue(st["configuration"]["checkpoint_enabled"])
        self.assertEqual(st["transcript_checkpoints"]["files"], 0)
        self.ckpt(MSGS)
        st = self.h.status(str(self.vault))
        self.assertEqual(st["transcript_checkpoints"]["files"], 1)
        self.assertGreater(st["transcript_checkpoints"]["bytes"], 0)

    def test_checkpoints_cli_lists_and_prunes(self):
        import subprocess
        self.enable()
        self.ckpt(MSGS)
        sb = str(EXEC / "sb")
        env = {**os.environ, "SECOND_BRAIN_DIR": str(self.vault)}
        out = subprocess.run([sb, "checkpoints", "list"], capture_output=True, text=True,
                             env=env, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("1 checkpoints", out.stdout)
        self.assertIn("2 messages", out.stdout)
        out = subprocess.run([sb, "checkpoints", "prune", "--days", "0"],
                             capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("removed: ckpt-", out.stdout)
        self.assertEqual(self.ckpt_files(), [])

    PARTIAL = {"source": "codex-rollout", "complete": False,
               "notes": ["torn final line dropped"]}
    COMPLETE = {"source": "codex-rollout", "complete": True, "notes": []}

    def status_recs(self, f):
        return [r for r in self.records(f) if r["kind"] == "evidence_status"]

    def test_partial_then_complete_appends_status_observation(self):
        # QA repro: torn rollout archived partial evidence; after the tail was
        # repaired the same messages parsed complete, but the marker stayed
        # complete:false forever.
        self.enable()
        d1 = self.ckpt(MSGS, meta=dict(self.PARTIAL))
        f = self.ckpt_files()[0]
        prefix = f.read_bytes()
        d2 = self.ckpt(MSGS, meta=dict(self.COMPLETE))
        self.assertEqual(d2, d1)  # same archived evidence, same identity
        raw = f.read_bytes()
        self.assertTrue(raw.startswith(prefix))  # append-only; marker immutable
        recs = self.records(f)
        self.assertEqual(len([r for r in recs if r["kind"] == "checkpoint"]), 1)
        self.assertEqual(len([r for r in recs if r["kind"] == "message"]), 2)
        statuses = self.status_recs(f)
        self.assertEqual(len(statuses), 1)
        self.assertEqual(statuses[0]["id"], d1)
        self.assertTrue(statuses[0]["evidence"]["complete"])
        self.assertEqual(statuses[0]["evidence"]["notes"], [])
        # Marker still carries its original observation (historical record).
        mark = [r for r in recs if r["kind"] == "checkpoint"][0]
        self.assertFalse(mark["evidence"]["complete"])
        # Latest status wins in the parsed view.
        _, _, status = self.h._parse_checkpoint_bytes(raw)
        self.assertEqual(status[d1], {"complete": True, "notes": []})

    def test_complete_then_partial_appends_status_observation(self):
        # Reverse direction: a previously clean archive re-observed torn must
        # not keep a stale optimistic complete:true status.
        self.enable()
        d1 = self.ckpt(MSGS, meta=dict(self.COMPLETE))
        f = self.ckpt_files()[0]
        d2 = self.ckpt(MSGS, meta=dict(self.PARTIAL))
        self.assertEqual(d2, d1)
        statuses = self.status_recs(f)
        self.assertEqual(len(statuses), 1)
        self.assertFalse(statuses[0]["evidence"]["complete"])
        self.assertEqual(statuses[0]["evidence"]["notes"], ["torn final line dropped"])
        _, _, status = self.h._parse_checkpoint_bytes(f.read_bytes())
        self.assertEqual(status[d1], {"complete": False, "notes": ["torn final line dropped"]})

    def test_identical_evidence_retry_is_byte_idempotent(self):
        self.enable()
        d1 = self.ckpt(MSGS, meta=dict(self.PARTIAL))
        f = self.ckpt_files()[0]
        before = f.read_bytes()
        self.assertEqual(self.ckpt(MSGS, meta=dict(self.PARTIAL)), d1)
        self.assertEqual(f.read_bytes(), before)  # no second observation
        # A status observation followed by its own retry also writes nothing.
        self.ckpt(MSGS, meta=dict(self.COMPLETE))
        mid = f.read_bytes()
        self.assertEqual(self.ckpt(MSGS, meta=dict(self.COMPLETE)), d1)
        self.assertEqual(f.read_bytes(), mid)
        self.assertEqual(len(self.status_recs(f)), 1)

    def test_status_update_then_growth_appends_tail_with_fresh_marker(self):
        self.enable()
        m1, m2 = MSGS
        d1 = self.ckpt([m1], meta=dict(self.PARTIAL))
        self.ckpt([m1], meta=dict(self.COMPLETE))  # status observation only
        d2 = self.ckpt([m1, m2], meta=dict(self.COMPLETE))  # grown transcript
        self.assertNotEqual(d1, d2)
        recs = self.records(self.ckpt_files()[0])
        self.assertEqual([r["message"] for r in recs if r["kind"] == "message"], [m1, m2])
        marks = [r for r in recs if r["kind"] == "checkpoint"]
        self.assertEqual(len(marks), 2)
        self.assertTrue(marks[-1]["evidence"]["complete"])
        _, _, status = self.h._parse_checkpoint_bytes(self.ckpt_files()[0].read_bytes())
        self.assertEqual(status[d1], {"complete": True, "notes": []})
        self.assertEqual(status[d2], {"complete": True, "notes": []})

    def test_status_update_then_divergence_starts_new_segment(self):
        self.enable()
        m1, m2 = MSGS
        d1 = self.ckpt([m1, m2], meta=dict(self.PARTIAL))
        self.ckpt([m1, m2], meta=dict(self.COMPLETE))
        other = [{"role": "user", "content": "post-compaction tail"}]
        d2 = self.ckpt(other, meta=dict(self.COMPLETE))
        recs = self.records(self.ckpt_files()[0])
        rows = [r for r in recs if r["kind"] == "message"]
        self.assertEqual([(r["seg"], r["seq"]) for r in rows], [(0, 0), (0, 1), (1, 0)])
        self.assertEqual(len(self.status_recs(self.ckpt_files()[0])), 1)
        _, _, status = self.h._parse_checkpoint_bytes(self.ckpt_files()[0].read_bytes())
        self.assertEqual(status[d1], {"complete": True, "notes": []})
        self.assertEqual(status[d2], {"complete": True, "notes": []})

    def test_status_update_counts_against_size_cap(self):
        self.enable()
        d1 = self.ckpt(MSGS, meta=dict(self.PARTIAL))
        f = self.ckpt_files()[0]
        cap = f.stat().st_size + 1  # any status record exceeds the session cap
        with self.assertRaises(self.h.CheckpointError):
            self.ckpt(MSGS, meta=dict(self.COMPLETE),
                      cfg={**self.h.DEFAULTS, "hooks": True, "capture": True,
                           "checkpoint": True, "max_checkpoint_session_bytes": cap})
        self.assertEqual(self.status_recs(f), [])  # nothing appended
        _, _, status = self.h._parse_checkpoint_bytes(f.read_bytes())
        self.assertEqual(status[d1], {"complete": False,
                                      "notes": ["torn final line dropped"]})

    def test_no_meta_retry_unchanged(self):
        # Hermes path (meta=None): digest retry stays a pure no-op.
        self.enable()
        d1 = self.ckpt(MSGS)
        f = self.ckpt_files()[0]
        before = f.read_bytes()
        self.assertEqual(self.ckpt(MSGS), d1)
        self.assertEqual(f.read_bytes(), before)
        self.assertEqual(self.status_recs(f), [])


class HermesProviderCheckpointTests(CheckpointCase):
    def load_provider(self):
        out = Path(self.tmp.name) / "hermes_plugin"
        if not (self.vault / "execution").exists():
            (self.vault / "execution").symlink_to(EXEC)  # a real vault is the repo checkout
        self.h.render_adapter("hermes", out, str(self.vault))
        sys.modules.pop("agent", None)
        sys.modules.pop("agent.memory_provider", None)
        spec = importlib.util.spec_from_file_location("sb_hermes_plugin_ckpt", out / "__init__.py")
        plugin = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(plugin)
        reg = []

        class Ctx:
            def register_memory_provider(self, p):
                reg.append(p)

        plugin.register(Ctx())
        return reg[0]

    def init(self, prov, sid="sess-c", **kw):
        prov.initialize(sid, hermes_home=str(Path(self.tmp.name) / "hh"),
                        cwd=str(self.vault), **kw)

    def test_disabled_by_default_noop_and_advertises_v1(self):
        prov = self.load_provider()
        self.init(prov)
        self.assertEqual(prov.pre_compress_checkpoint_api_version, 1)
        self.assertEqual(prov.on_pre_compress(MSGS, require_checkpoint=True), "")
        self.assertEqual(self.ckpt_files(), [])

    def test_opted_in_advertises_v2_and_checkpoints(self):
        self.enable()
        prov = self.load_provider()
        self.init(prov)
        self.assertEqual(prov.pre_compress_checkpoint_api_version, 2)
        ret = prov.on_pre_compress(MSGS, require_checkpoint=True)
        self.assertTrue(ret.startswith("secondbrain checkpoint "))
        recs = self.records(self.ckpt_files()[0])
        self.assertEqual([r["message"] for r in recs if r["kind"] == "message"], MSGS)
        mark = [r for r in recs if r["kind"] == "checkpoint"][0]
        self.assertEqual(mark["id"], ret.rsplit(" ", 1)[1])
        self.assertEqual(mark["session_id"], "sess-c")
        self.assertTrue(mark["require_checkpoint"])

    def test_hooks_killed_means_noop_and_v1_even_when_opted_in(self):
        self.enable()
        prov = self.load_provider()
        self.init(prov)
        os.environ["SB_HOOKS"] = "0"
        try:
            self.assertEqual(prov.pre_compress_checkpoint_api_version, 1)
            self.assertEqual(prov.on_pre_compress(MSGS, require_checkpoint=True), "")
        finally:
            os.environ.pop("SB_HOOKS", None)
        self.assertEqual(self.ckpt_files(), [])

    def test_missing_session_identity_raises_never_coalesces(self):
        self.enable()
        prov = self.load_provider()
        self.init(prov, sid="sess-x")
        prov._session = ""  # host delegate path can deliver a null child session id
        with self.assertRaises(prov._core.CheckpointError):
            prov.on_pre_compress(MSGS, require_checkpoint=True)
        self.assertEqual(self.ckpt_files(), [])

    def test_parent_session_id_provenance_from_initialize_and_switch(self):
        self.enable()
        prov = self.load_provider()
        self.init(prov, sid="fork-1", agent_context="subagent", parent_session_id="main-1")
        prov.on_pre_compress(MSGS)
        mark = [r for r in self.records(self.ckpt_files()[0]) if r["kind"] == "checkpoint"][0]
        self.assertEqual(mark["parent_session_id"], "main-1")
        self.assertEqual(mark["session_id"], "fork-1")
        prov.on_session_switch("fork-2", parent_session_id="main-1")
        prov.on_pre_compress(MSGS)
        recs = [r for f in self.ckpt_files() for r in self.records(f)]
        marks = [r for r in recs if r["kind"] == "checkpoint"]
        self.assertEqual({m["session_id"] for m in marks}, {"fork-1", "fork-2"})

    def test_subagent_fork_checkpoints_here_since_it_gets_no_sync_turn(self):
        self.enable()
        prov = self.load_provider()
        self.init(prov, sid="fork-1", agent_context="subagent")
        ret = prov.on_pre_compress(MSGS, require_checkpoint=True)
        self.assertTrue(ret.startswith("secondbrain checkpoint "))
        self.assertEqual(len(self.ckpt_files()), 1)
        # ...while turn capture stays scoped to primary contexts.
        prov.sync_turn("u", "a", session_id="fork-1")
        prov.shutdown()
        self.assertEqual(list(self.h._iter_captures(str(self.vault))), [])


if __name__ == "__main__":
    unittest.main()
