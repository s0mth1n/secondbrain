"""A baton that cannot be read must not look like an absent one.

`get_agent_baton` returned "" for both, so an unreadable baton silently vanished
from the startup context. It still returns "" - the pack is unchanged - but it
now says on stderr which of the two happened.
"""

import contextlib
import importlib.util
import io
import os
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CTX = REPO / "execution" / "context.py"


class UnreadableContextFileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.vault = Path(self.tmp.name) / "vault"
        (self.vault / "relay" / "batons").mkdir(parents=True)
        (self.vault / "context" / "projects").mkdir(parents=True)
        self._old = os.environ.get("SECOND_BRAIN_DIR")
        os.environ["SECOND_BRAIN_DIR"] = str(self.vault)
        spec = importlib.util.spec_from_file_location("sb_ctx_under_test", CTX)
        self.ctx = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.ctx)

    def tearDown(self):
        if self._old is None:
            os.environ.pop("SECOND_BRAIN_DIR", None)
        else:
            os.environ["SECOND_BRAIN_DIR"] = self._old
        self.tmp.cleanup()

    def read_with_stderr(self, fn):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            value = fn()
        return value, err.getvalue()

    def test_unreadable_baton_is_reported_not_silently_empty(self):
        baton = self.vault / "relay" / "batons" / "alpha.md"
        baton.write_text("state\n", encoding="utf-8")
        baton.chmod(0o000)
        try:
            value, err = self.read_with_stderr(lambda: self.ctx.get_agent_baton("alpha"))
        finally:
            baton.chmod(0o644)
        self.assertEqual(value, "")
        self.assertIn("[WARN] baton", err)
        self.assertIn("could not be read", err)

    def test_absent_baton_stays_quiet(self):
        value, err = self.read_with_stderr(lambda: self.ctx.get_agent_baton("nobody"))
        self.assertEqual(value, "")
        self.assertEqual(err, "")

if __name__ == "__main__":
    unittest.main()
