"""A failed relaxed SQL tier must not look like a successful complete search."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

EXEC = Path(__file__).resolve().parents[1] / 'execution'


class SearchRelaxedErrorTests(unittest.TestCase):
    def seed(self, root):
        p = root / 'brain/note.md'; p.parent.mkdir()
        p.write_text('---\ntitle: Quartz record\n---\nQuartz alpha beta evidence')
        subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', str(root)],
                       check=True, capture_output=True)
        scripts = root / 'injected-scripts'; scripts.mkdir()
        text = (EXEC / 'search-fts.sh').read_text()
        target = '        or_rows = conn.execute(sql_or, (*params_or, min(limit * 3, 9223372036854775807))).fetchall()'
        self.assertEqual(text.count(target), 1)
        text = text.replace(target, '        raise sqlite3.OperationalError("SyntheticRelaxedSQLFailure")')
        (scripts / 'search-fts.sh').write_text(text)
        return scripts

    def run_search(self, root, scripts, query, *flags):
        return subprocess.run(['bash', str(scripts / 'search-fts.sh'), '--query', query,
                               '--format', 'json', '--limit', '3', *flags],
                              env=dict(os.environ, SECOND_BRAIN_DIR=str(root)),
                              capture_output=True, text=True)

    def test_injected_relaxed_failure_reports_nonzero_not_partial_or_empty_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); scripts = self.seed(root)
            db = root / '.secondbrain/vault.fts5.db'; before = db.read_bytes()
            for query in ('Quartz alpha', 'Quartz absent', 'AbsentOne AbsentTwo'):
                with self.subTest(query=query):
                    p = self.run_search(root, scripts, query)
                    self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
                    self.assertEqual(p.stdout, '')
                    self.assertIn('Relaxed search failed:', p.stderr)
                    self.assertIn('SyntheticRelaxedSQLFailure', p.stderr)
            self.assertEqual(db.read_bytes(), before)

    def test_unattempted_tier_and_normal_sql_are_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); scripts = self.seed(root)
            for query, flags in [('Quartz alpha', ['--strict']), ('Quartz', []),
                                 ('AbsentOne AbsentTwo', ['--strict'])]:
                with self.subTest(query=query, flags=flags):
                    injected = self.run_search(root, scripts, query, *flags)
                    actual = self.run_search(root, EXEC, query, *flags)
                    self.assertEqual((injected.returncode, injected.stdout, injected.stderr),
                                     (actual.returncode, actual.stdout, actual.stderr))
            normal = self.run_search(root, EXEC, 'Quartz alpha')
            self.assertEqual(normal.returncode, 0, normal.stderr)
            self.assertTrue(json.loads(normal.stdout))

    def test_mcp_marks_error_and_automatic_recall_omits_failed_search(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); scripts = self.seed(root)
            def load(name, file):
                spec = importlib.util.spec_from_file_location(name, EXEC / file)
                module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
                return module
            server = load('relaxed_error_mcp', 'mcp_server.py')
            harness = load('relaxed_error_harness', 'harness.py')
            with mock.patch.object(server, 'VAULT', tmp), mock.patch.object(server, '_script_dir', scripts):
                result = server.call_tool('memory_search', {'query': 'Quartz alpha'})
                self.assertTrue(result['isError'], result)
                self.assertIn('Relaxed search failed:', result['content'][0]['text'])
            with mock.patch.object(harness, '_script_dir', scripts):
                self.assertEqual(harness.recall(tmp, 'Which Quartz alpha evidence is recorded?'), '')


if __name__ == '__main__':
    unittest.main()
