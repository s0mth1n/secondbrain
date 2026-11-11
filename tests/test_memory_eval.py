"""Original synthetic evidence tests, not benchmark or generated-answer accuracy."""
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
sys.path.insert(0, str(EXEC))


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, EXEC / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class MemoryEvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.eval = load('sb_synthetic_eval', 'evaluate-memory.py')
        cls.report = cls.eval.evaluate()
        cls.results = {r['id']: r for r in cls.report['results']}

    def test_required_evidence_and_status_policies(self):
        # Two weak generic-preference matches remain documented open cases.
        open_cases = {'unknown-unique-entity', 'exclude-raw-intake'}
        for name, row in self.results.items():
            if name in open_cases:
                continue
            with self.subTest(case=name):
                self.assertTrue(row['passed'], row)
        self.assertEqual(self.report['forbidden_returns'], 0)
        self.assertEqual(self.report['evidence_recall_at_3'], 1.0)
        self.assertEqual(self.report['missing_warning_labels'], 0)

    @unittest.expectedFailure
    def test_unknown_entity_does_not_return_generic_preference_note(self):
        self.assertTrue(self.results['unknown-unique-entity']['empty_ok'])

    @unittest.expectedFailure
    def test_raw_query_does_not_return_generic_preference_note(self):
        self.assertTrue(self.results['exclude-raw-intake']['empty_ok'])

    def test_query_keeps_unicode_late_terms_and_short_technical_words(self):
        h = load('sb_query_eval', 'harness.py')
        q = h.recall_query('Please remind me about नील की पसंदीदा भाषा and Go Go C R')
        self.assertIn('नील', q)
        self.assertIn('पसंदीदा', q)
        self.assertIn('भाषा', q)
        self.assertEqual(q.split().count('Go'), 1)
        self.assertIn('C', q.split())
        self.assertIn('R', q.split())
        self.assertNotIn('Please', q)
        self.assertLessEqual(len(h.recall_query(' '.join('topic'+str(i) for i in range(5000))).split()), 32)

    def test_recall_budget_never_clips_citation_paths(self):
        h = load('sb_budget_eval', 'harness.py')
        path = 'brain/notes/' + 'long-name-' * 12 + '.md'
        hits = [{'path': path, 'title': 'A title', 'score': -1.0,
                 'truth_state': 'active', 'excerpt': 'detail ' * 500}]
        proc = subprocess.CompletedProcess([], 0, json.dumps(hits), '')
        with tempfile.TemporaryDirectory() as vault, mock.patch.object(h, '_run', return_value=proc):
            for budget in (0, 10, 160, 400, 1800):
                with self.subTest(budget=budget):
                    cfg = {**h.DEFAULTS, 'recall_max_chars': budget}
                    result = h.recall(vault, 'long meaningful query', cfg)
                    self.assertLessEqual(len(result), budget)
                    if result:
                        self.assertIn('['+path+']', result)

    def test_active_status_excludes_deprecated_even_with_graph_hops(self):
        # Direct predicate and graph predicate must agree on inactive notes.
        with tempfile.TemporaryDirectory() as vault:
            v = Path(vault)
            for name, state, links in [('live', 'active', '  - target: old\n    rel: related_to\n'),
                                       ('old', 'deprecated', ' []\n')]:
                p = v / 'brain' / 'notes' / (name+'.md'); p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text('---\ntitle: '+name+'\nwiki_key: '+name+'\ntruth_state: '+state+
                             '\nlinks:\n'+links+'---\n# '+name+'\nquartz retrieval test\n')
            env = {**os.environ, 'SECOND_BRAIN_DIR': vault}
            subprocess.run([sys.executable, str(EXEC/'indexer.py'), '--rebuild', vault],
                           env=env, check=True, capture_output=True)
            proc = subprocess.run(['bash', str(EXEC/'search-fts.sh'), 'quartz', '--status', 'active',
                                   '--hops', '1', '--format', 'json'], env=env,
                                  capture_output=True, text=True, check=True)
            self.assertEqual([r['path'] for r in json.loads(proc.stdout)], ['brain/notes/live.md'])
            proc = subprocess.run(['bash', str(EXEC/'search-fts.sh'), 'quartz', '--status', 'deprecated',
                                   '--format', 'json'], env=env, capture_output=True, text=True, check=True)
            self.assertEqual([r['path'] for r in json.loads(proc.stdout)], ['brain/notes/old.md'])
            proc = subprocess.run(['bash', str(EXEC/'search-fts.sh'), 'quartz', '--status', 'mistyped'],
                                  env=env, capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn('status must be', proc.stderr)


import test_mcp_server as mcp_tests


class McpSearchEligibilityTests(mcp_tests.McpServerMixin, unittest.TestCase):
    def test_status_is_explicit_current_or_historical_and_invalid_is_rejected(self):
        for name, state in (("current", "active"), ("replaced", "superseded"),
                            ("retired", "deprecated")):
            p = self.vault / "brain" / "notes" / (name+".md")
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("---\ntitle: " + name + "\nwiki_key: " + name + "\ntruth_state: " + state
                         + "\n---\nMcpEligibilitySignal common evidence\n")
        subprocess.run([sys.executable, str(self.execution / "indexer.py"), "--rebuild", str(self.vault)],
                       env={**os.environ, "SECOND_BRAIN_DIR": str(self.vault)}, check=True,
                       capture_output=True)
        self.request("initialize", {"protocolVersion": "2025-06-18"})
        for status, wanted in (("active", {"current"}), ("superseded", {"replaced"}),
                               ("deprecated", {"retired"}), ("all", {"current", "replaced", "retired"})):
            with self.subTest(status=status):
                rows, error = self.call_tool("memory_search", {"query": "McpEligibilitySignal", "status": status})
                self.assertFalse(error)
                self.assertEqual({Path(r["path"]).stem for r in rows}, wanted)
                self.assertTrue(all("truth_state" in row for row in rows))
        _, error = self.call_tool("memory_search", {"query": "McpEligibilitySignal", "status": "mistyped"})
        self.assertTrue(error)


if __name__ == '__main__':
    unittest.main()
