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

    def test_policy_selection_preserves_original_labels_and_default_report(self):
        off = self.report
        explicit_off = self.eval.evaluate(recall_require_prose_match=False)
        on = self.eval.evaluate(recall_require_prose_match=True)
        self.assertEqual(off, explicit_off)
        self.assertFalse(off['recall_require_prose_match'])
        self.assertTrue(on['recall_require_prose_match'])
        # The recall coverage gate fixed both previously failing false returns
        # (unknown-unique-entity, exclude-raw-intake): 16 -> 18 under the default policy.
        self.assertEqual((off['passed'], on['passed']), (18, 18))
        for field in ('fixture_sha256', 'cases', 'excerpt_label_count', 'positive_cases',
                      'no_evidence_cases', 'top_k'):
            self.assertEqual(off[field], on[field])
        self.assertEqual(on['evidence_recall_at_3'], 1.0)
        self.assertEqual(on['no_evidence_false_return_cases'], 0)
        for value in ('true', 1, None, {}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.eval.evaluate(recall_require_prose_match=value)

    def test_tradeoff_fixture_does_not_relabel_evidence_to_make_optin_pass(self):
        fixture = EXEC.parent / 'tests/fixtures/memory_eval_prose_tradeoffs.json'
        off = self.eval.evaluate(fixture)
        on = self.eval.evaluate(fixture, recall_require_prose_match=True)
        self.assertEqual((off['passed'], on['passed']), (3, 2))
        self.assertEqual(off['evidence_recall_at_3'], 1.0)
        self.assertAlmostEqual(on['evidence_recall_at_3'], 2 / 3)
        rows = {row['id']: row for row in on['results']}
        self.assertEqual(rows['title-only-useful']['missing_evidence'], ['brain/notes/velarium.md'])
        self.assertEqual(rows['title-only-useful']['missing_excerpt_evidence'],
                         [{'path': 'brain/notes/velarium.md', 'text': 'SQLite'}])
        self.assertTrue(rows['prose-useful']['passed'])
        self.assertTrue(rows['explicit-title-search']['passed'])
        self.assertFalse(rows['common-term-false-return']['passed'])
        self.assertEqual(off['no_evidence_false_return_cases'], 1)
        self.assertEqual(on['no_evidence_false_return_cases'], 1)

    def test_policy_cli_labels_text_json_and_failure_exit_without_config_write(self):
        fixture = EXEC.parent / 'tests/fixtures/memory_eval_prose_tradeoffs.json'
        original = fixture.read_bytes()
        for enabled in (False, True):
            for as_json in (False, True):
                cmd = [sys.executable, str(EXEC / 'evaluate-memory.py'), '--fixture', str(fixture)]
                if enabled:
                    cmd.append('--recall-require-prose-match')
                if as_json:
                    cmd.append('--json')
                proc = subprocess.run(cmd, capture_output=True, text=True,
                                      env={**os.environ, 'SECOND_BRAIN_RECALL': '0'})
                self.assertEqual(proc.returncode, 1, proc.stderr)
                if as_json:
                    result = json.loads(proc.stdout)
                    self.assertIs(result['recall_require_prose_match'], enabled)
                    self.assertEqual(result['passed'], 2 if enabled else 3)
                else:
                    self.assertIn('Automatic recall prose gate: ' + ('on' if enabled else 'off'),
                                  proc.stdout)
                    self.assertIn('not answer accuracy', proc.stdout)
        self.assertEqual(fixture.read_bytes(), original)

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

    # Was expectedFailure: the recall coverage gate stops a single shared word
    # ("prefer") from returning a generic preference note for an unknown entity.
    def test_unknown_entity_does_not_return_generic_preference_note(self):
        self.assertTrue(self.results['unknown-unique-entity']['empty_ok'])

    # Was expectedFailure: same gate, on a raw-intake query that shares only a
    # generic word with a curated note.
    def test_raw_query_does_not_return_generic_preference_note(self):
        self.assertTrue(self.results['exclude-raw-intake']['empty_ok'])

    def test_relevance_metrics_expose_extras_without_changing_legacy_pass(self):
        # Unknown-entity behavior remains a visible failure, not reclassified.
        rows = self.report['results']
        self.assertEqual(self.report['no_evidence_false_return_cases'], sum(
            row['expects_empty'] and row['returned_path_count'] > 0 for row in rows))
        self.assertEqual(self.report['positive_unlabeled_extra_paths'], sum(
            len(row['unlabeled_extra_paths']) for row in rows))
        positives = [row for row in rows if row['expected_path_count']]
        self.assertAlmostEqual(self.report['positive_mean_labeled_precision_at_3'],
                               sum(row['labeled_precision_at_3'] for row in positives) / len(positives))
        self.assertEqual(self.report['positive_cases'], sum(
            row['expected_path_count'] > 0 for row in self.report['results']))
        for row in self.report['results']:
            with self.subTest(case=row['id']):
                self.assertEqual(row['returned_path_count'], len(set(row['returned_paths'])))
                if row['expected_path_count']:
                    self.assertLessEqual(row['labeled_precision_at_3'], 1.0)
                else:
                    self.assertIsNone(row['labeled_precision_at_3'])

    def test_metric_denominators_and_empty_positive_retrieval(self):
        metric = self.eval.summarize_relevance
        rows = [
            {'expected_path_count': 1, 'returned_path_count': 2, 'expects_empty': False,
             'labeled_precision_at_3': .5, 'unlabeled_extra_paths': ['extra.md']},
            {'expected_path_count': 1, 'returned_path_count': 0, 'expects_empty': False,
             'labeled_precision_at_3': 0.0, 'unlabeled_extra_paths': []},
            {'expected_path_count': 0, 'returned_path_count': 2, 'expects_empty': True,
             'labeled_precision_at_3': None, 'unlabeled_extra_paths': []},
            {'expected_path_count': 0, 'returned_path_count': 0, 'expects_empty': True,
             'labeled_precision_at_3': None, 'unlabeled_extra_paths': []},
            # A policy-only case is neither positive nor no-evidence.
            {'expected_path_count': 0, 'returned_path_count': 1, 'expects_empty': False,
             'labeled_precision_at_3': None, 'unlabeled_extra_paths': []},
        ]
        result = metric(rows)
        self.assertEqual(result, {
            'positive_cases': 2, 'positive_mean_labeled_precision_at_3': .25,
            'positive_unlabeled_extra_paths': 1, 'no_evidence_cases': 2,
            'no_evidence_false_return_cases': 1, 'no_evidence_false_return_rate': .5,
            'excerpt_labeled_cases': 0, 'excerpt_label_count': 0, 'missing_excerpt_labels': 0})
        for empty in ([], rows[-1:]):
            result = metric(empty)
            self.assertIsNone(result['positive_mean_labeled_precision_at_3'])
            self.assertIsNone(result['no_evidence_false_return_rate'])
            self.assertEqual(result['positive_unlabeled_extra_paths'], 0)

    def test_negative_only_fixture_reports_na_in_text_and_json(self):
        fixture = {'version': 1, 'purpose': 'metric boundary test', 'notes': [],
                   'cases': [{'id': 'absent', 'surface': 'recall', 'query': 'Absent quartz owner',
                              'expected_paths': [], 'forbidden_paths': [], 'required_text': [],
                              'expect_empty': True, 'status': None}]}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'negative.json'
            path.write_text(json.dumps(fixture))
            result = self.eval.evaluate(path)
            self.assertIsNone(result['evidence_recall_at_3'])
            self.assertIsNone(result['positive_mean_labeled_precision_at_3'])
            self.assertEqual(result['no_evidence_false_return_rate'], 0.0)
            proc = subprocess.run([sys.executable, str(EXEC / 'evaluate-memory.py'),
                                   '--fixture', str(path)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn('evidence recall@3=n/a', proc.stdout)
            self.assertIn('precision@3=n/a', proc.stdout)
            self.assertIn('no-evidence false returns=0/1', proc.stdout)

    def test_excerpt_labels_are_path_bound_and_optional(self):
        check = self.eval.excerpt_evidence
        labels = {'storage.md': ['SQLite', 'offline queue']}
        result = check(labels, {'storage.md': 'Current storage decision is...',
                                'other.md': 'SQLite offline queue'})
        self.assertEqual(result['excerpt_evidence_recall'], 0.0)
        self.assertEqual(len(result['missing_excerpt_evidence']), 2)
        result = check(labels, {'storage.md': 'SQLite offline queue'})
        self.assertEqual(result['excerpt_evidence_recall'], 1.0)
        self.assertEqual(result['missing_excerpt_evidence'], [])
        self.assertIsNone(check({}, {})['excerpt_evidence_recall'])
        self.assertEqual(check(labels, {})['excerpt_evidence_recall'], 0.0)
        with self.assertRaises(ValueError):
            check({'storage.md': 'SQLite'}, {})

    def test_excerpt_label_integration_does_not_substitute_title_for_excerpt(self):
        fixture = {'version': 1, 'purpose': 'synthetic excerpt test', 'notes': [
            {'path': 'brain/notes/storage.md', 'id': 'storage', 'title': 'SQLite storage',
             'truth_state': 'active', 'stale_after': '2099-01-01',
             'body': 'Quasar storage selected SQLite offline queue.'}], 'cases': []}
        for surface in ('recall', 'search'):
            fixture['cases'].append({
                'id': surface, 'surface': surface, 'query': 'Quasar storage', 'status': 'active',
                'expected_paths': ['brain/notes/storage.md'], 'forbidden_paths': [],
                'required_text': [], 'expect_empty': False,
                'expected_excerpts': {'brain/notes/storage.md': ['SQLite', 'ABSENT_MARKER']}})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'excerpt.json'; path.write_text(json.dumps(fixture))
            result = self.eval.evaluate(path)
            self.assertEqual(result['excerpt_labeled_cases'], 2)
            self.assertEqual(result['excerpt_label_count'], 4)
            self.assertEqual(result['missing_excerpt_labels'], 2)
            for row in result['results']:
                self.assertEqual(row['evidence_recall_at_3'], 1.0)
                self.assertEqual(row['excerpt_evidence_recall'], .5)
                self.assertEqual(row['missing_excerpt_evidence'], [
                    {'path': 'brain/notes/storage.md', 'text': 'ABSENT_MARKER'}])
                self.assertFalse(row['passed'])

    def test_prose_excerpts_skip_yaml_but_preserve_metadata_search_and_fact_headings(self):
        h = load('sb_prose_excerpt_eval', 'harness.py')
        with tempfile.TemporaryDirectory() as tmp:
            v = Path(tmp); p = v / 'brain/notes/orion.md'; p.parent.mkdir(parents=True)
            p.write_text('---\ntitle: Orion storage decision\nwiki_key: UniqueMetadataBeacon\n'
                         'truth_state: active\n' + 'description: Orion storage ' * 30 +
                         '\n---\n# Orion storage decision\n\n'
                         'Current Orion storage decision is SQLite, superseding Redis.\n'
                         '\n## Offline queue uses WAL\n')
            env = {**os.environ, 'SECOND_BRAIN_DIR': tmp}
            subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', tmp],
                           env=env, check=True, capture_output=True)
            def search(query):
                proc = subprocess.run(['bash', str(EXEC / 'search-fts.sh'), query,
                                       '--format', 'json', '--status', 'active'],
                                      env=env, check=True, capture_output=True, text=True)
                return json.loads(proc.stdout)
            rows = search('Orion storage')
            self.assertEqual([r['path'] for r in rows], ['brain/notes/orion.md'])
            self.assertIn('SQLite', rows[0]['excerpt'])
            self.assertNotIn('wiki_key:', rows[0]['excerpt'])
            self.assertNotIn('description:', rows[0]['excerpt'])
            self.assertIn('SQLite', h.recall(tmp, 'What storage backend does Orion use?'))
            rows = search('UniqueMetadataBeacon')
            self.assertEqual(len(rows), 1)  # Metadata remains searchable without rebuild.
            self.assertIn('SQLite', rows[0]['excerpt'])
            self.assertIn('WAL', search('WAL')[0]['excerpt'])
            # Temp excerpt table must not become persistent user data/schema.
            import sqlite3
            conn = sqlite3.connect(v / '.secondbrain/vault.fts5.db')
            self.assertEqual(conn.execute("SELECT name FROM sqlite_master WHERE name LIKE 'prose_excerpt%'"
                                          ).fetchall(), [])
            conn.close()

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
            source = Path(vault) / path
            source.parent.mkdir(parents=True)
            source.write_text('synthetic budget source')
            import hashlib
            hits[0]['source_fingerprint'] = hashlib.sha256(source.read_bytes()).hexdigest()
            proc.stdout = json.dumps(hits)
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
    def test_mcp_strict_is_explicit_boolean_and_keeps_normal_search(self):
        p = self.vault / 'brain/notes/owner.md'; p.parent.mkdir(parents=True)
        p.write_text('---\ntitle: Aster owner\nwiki_key: aster\ntruth_state: active\n---\nAster owner is Mira.\n')
        subprocess.run([sys.executable, str(self.execution / 'indexer.py'), '--rebuild', str(self.vault)],
                       env={**os.environ, 'SECOND_BRAIN_DIR': str(self.vault)}, check=True,
                       capture_output=True)
        self.request('initialize', {'protocolVersion': '2025-06-18'})
        default, error = self.call_tool('memory_search', {'query': 'AbsentProject owner'})
        self.assertFalse(error); self.assertTrue(default)
        rows, error = self.call_tool('memory_search', {'query': 'AbsentProject owner', 'strict': True})
        self.assertFalse(error); self.assertEqual(rows, [])
        rows, error = self.call_tool('memory_search', {'query': 'Aster owner', 'strict': True})
        self.assertFalse(error); self.assertEqual([r['path'] for r in rows], ['brain/notes/owner.md'])
        rows, error = self.call_tool('memory_search', {'query': 'AbsentProject owner', 'strict': False})
        self.assertFalse(error); self.assertEqual(rows, default)
        for invalid in ('false', 0, 1, None, []):
            _, error = self.call_tool('memory_search', {'query': 'Aster owner', 'strict': invalid})
            self.assertTrue(error)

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
