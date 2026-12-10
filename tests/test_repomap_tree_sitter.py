"""The repomap must say which parser built it, and must not degrade silently.

tree-sitter is a declared dependency in requirements.txt, so the two states it
can be in are pinned here: installed (AST skeletons for C/C++/Java) and missing
(a declared degradation, a loud warning, and an opt-in hard failure). The
installers must also surface a failed tree-sitter install instead of hiding it.
"""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
REPOMAP = REPO_ROOT / "execution" / "repomap.py"
INSTALLERS = ("ingest-project.sh", "refresh-project.sh")


def tree_sitter_available():
    try:
        import tree_sitter_languages  # noqa: F401
        return True
    except Exception:  # noqa: BLE001 - any import failure means "not usable"
        return False


class RepomapParserTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.repo = self.root / "proj"
        self.repo.mkdir()
        (self.repo / "core.c").write_text(
            "int helper(int x);\nint helper(int x) { return x; }\n", encoding="utf-8")
        # A shim earlier on sys.path makes the declared dependency unimportable,
        # which is exactly the state a machine without requirements.txt is in.
        self.shim = self.root / "shim"
        self.shim.mkdir()
        (self.shim / "tree_sitter_languages.py").write_text(
            'raise ImportError("simulated absence")\n', encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def run_repomap(self, absent, *extra):
        env = {**os.environ}
        if absent:
            env["PYTHONPATH"] = str(self.shim)
        return subprocess.run([sys.executable, str(REPOMAP), str(self.repo), *extra],
                              text=True, capture_output=True, env=env, timeout=60)

    def test_absent_parser_is_declared_in_the_map_and_warned_about(self):
        p = self.run_repomap(True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("<!-- parser: python-ast+regex", p.stdout)
        self.assertIn("[WARN]", p.stderr)
        self.assertIn("tree-sitter", p.stderr)
        # No C skeleton is invented by the fallback; the loss is stated instead.
        self.assertNotIn("- function: helper", p.stdout)

    def test_absent_parser_can_be_made_a_hard_failure(self):
        p = self.run_repomap(True, "--require-tree-sitter")
        self.assertEqual(p.returncode, 2)
        self.assertIn("[ERROR]", p.stderr)
        self.assertIn("tree-sitter", p.stderr)
        self.assertEqual(p.stdout.strip(), "")

    def test_absent_parser_hard_failure_also_by_environment(self):
        env = {**os.environ, "PYTHONPATH": str(self.shim), "SB_REQUIRE_TREE_SITTER": "1"}
        p = subprocess.run([sys.executable, str(REPOMAP), str(self.repo)],
                           text=True, capture_output=True, env=env, timeout=60)
        self.assertEqual(p.returncode, 2)

    @unittest.skipUnless(tree_sitter_available(), "tree-sitter is not installed in this interpreter")
    def test_installed_parser_is_used_and_declared(self):
        p = self.run_repomap(False)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("<!-- parser: tree-sitter -->", p.stdout)
        self.assertNotIn("[WARN]", p.stderr)
        self.assertIn("helper", p.stdout)

    def test_installers_surface_a_failed_tree_sitter_install(self):
        for name in INSTALLERS:
            text = (REPO_ROOT / "execution" / name).read_text(encoding="utf-8")
            self.assertIn("tree_sitter==0.21.3", text, name)
            self.assertNotIn("tree_sitter_languages >/dev/null 2>&1 || true", text, name)
            self.assertIn("[WARN] tree-sitter install failed", text, name)

    def test_declared_requirement_matches_what_the_installers_install(self):
        req = (REPO_ROOT / "requirements.txt").read_text(encoding="utf-8")
        self.assertIn("tree-sitter==0.21.3", req)
        self.assertIn("tree-sitter-languages", req)
        for name in INSTALLERS:
            self.assertIn("tree_sitter==0.21.3",
                          (REPO_ROOT / "execution" / name).read_text(encoding="utf-8"), name)

    def test_unparsable_file_is_marked_in_the_map(self):
        (self.repo / "broken.py").write_text("def broken(:\n", encoding="utf-8")
        (self.repo / "ok.py").write_text("def good():\n    pass\n", encoding="utf-8")
        p = self.run_repomap(True)
        self.assertEqual(p.returncode, 0, p.stderr)
        # An empty skeleton and a file that never parsed used to look identical.
        self.assertIn("<!-- unparsed: 1 file(s) produced no skeleton: broken.py -->", p.stdout)
        self.assertIn("[WARN]", p.stderr)
        self.assertIn("- function: good", p.stdout)


if __name__ == "__main__":
    unittest.main()
