"""Common top-level tag forms survive indexing and indexed startup discovery."""
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(EXEC))
import indexer


class IndexedTagGrammarTests(unittest.TestCase):
    def test_common_forms_preserve_whole_tags_not_comments_or_other_lists(self):
        cases = {'tags: aster': ['aster'], 'tags: "aster" # comment': ['aster'],
                 'tags: [aster, other] # comment': ['aster', 'other'],
                 'tags: ["aster, other", "hash # retained"]': ['aster, other', 'hash # retained'],
                 "tags: ['it''s aster', 'other']": ["it's aster", 'other'],
                 'tags:\n  - aster # comment\n  - "other, thing"': ['aster', 'other, thing'],
                 'tags: aster, other': ['aster, other'],
                 'tags: [aster]\nrelated:\n  - other': ['aster'],
                 'metadata:\n  tags: [aster]': [],
                 'tags: ["path\\\\home", "two words", project/x, foo:bar]': ['path\\home', 'two words', 'project/x', 'foo:bar']}
        for fm, expected in cases.items():
            with self.subTest(fm=fm):
                raw = '---\ntitle: Neutral\n' + fm + '\n---\nBody'
                self.assertEqual(indexer.parse_note_metadata(raw, 'brain/notes/n.md')[5], sorted(expected))

    def test_indexer_parser_matches_startup_grammar_on_supported_and_refused_forms(self):
        spec = importlib.util.spec_from_file_location('tag_equivalence_context', EXEC / 'context.py')
        context = importlib.util.module_from_spec(spec); spec.loader.exec_module(context)
        forms = ['tags: aster', 'tags: [aster, other] # comment',
                 'tags: ["aster, other", "hash # retained"]', "tags: ['it''s aster']",
                 'tags:\n  - aster # comment', 'tags: []', 'tags: ["aster"',
                 'tags: {nested: aster}', 'tags: &alias', 'tags: *alias', 'tags: |',
                 'tags: [aster, [nested]]', 'metadata:\n  tags: [aster]',
                 'tags: [first]\ntags: second', 'tags: ["path\\\\home"]']
        for fm in forms:
            with self.subTest(fm=fm):
                self.assertEqual(indexer.parse_tags(fm), context._startup_tags(fm))
        # Body hashtags remain the existing separate source of indexed tags.
        raw = '---\ntags: [aster]\n---\n# Heading\nUse #body-tag and #94E6FB'
        self.assertEqual(indexer.parse_note_metadata(raw, 'brain/n.md')[5], ['aster', 'body-tag'])

    def test_inline_unsupported_items_do_not_drop_valid_siblings(self):
        spec = importlib.util.spec_from_file_location('tag_sibling_context', EXEC / 'context.py')
        context = importlib.util.module_from_spec(spec); spec.loader.exec_module(context)
        cases = {
            'tags: [good, a: b, other]': ['good', 'other'],
            'tags: [good, [nested, inner], other]': ['good', 'other'],
            'tags: [good, {nested: value, x: y}, other]': ['good', 'other'],
            "tags: [good, 'b' c, other]": ['good', 'other'],
            'tags: [good, "a\\x41", other]': ['good', 'other'],
            'tags: [good, c[0], c{x}, other]': ['good', 'c[0]', 'c{x}', 'other'],
            'tags:\n  - c[0]\n  - c{x}': ['c[0]', 'c{x}'],
            'tags: [good, "unclosed]': [],
            'tags: [good, [unclosed]': [],
        }
        for fm, expected in cases.items():
            with self.subTest(fm=fm):
                self.assertEqual(indexer.parse_tags(fm), expected)
                self.assertEqual(context._startup_tags(fm), expected)

    def test_whole_inline_flow_rejects_unmatched_closing_delimiters_only(self):
        spec = importlib.util.spec_from_file_location('tag_closing_context', EXEC / 'context.py')
        context = importlib.util.module_from_spec(spec); spec.loader.exec_module(context)
        cases = {'tags: [a, b]]': [], 'tags: [a, b]}': [], 'tags: [a, b}]': [],
                 'tags: [a, [b], c]]': [], 'tags: [a, {b: c}}]': [],
                 'tags: [a, "b]", c[0], d{e}]': ['a', 'b]', 'c[0]', 'd{e}'],
                 'tags: [good, [nested], other]': ['good', 'other'],
                 'tags: literal]': ['literal]'], 'tags:\n  - literal]': ['literal]'],
                 'tags: ["literal}", "literal]"] # ] comment': ['literal}', 'literal]']}
        for fm, expected in cases.items():
            with self.subTest(fm=fm):
                self.assertEqual(indexer.parse_tags(fm), expected)
                self.assertEqual(context._startup_tags(fm), expected)

    def test_actual_search_and_startup_rebuild_incremental_and_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); notes = root / 'brain/notes'; notes.mkdir(parents=True)
            forms = {'scalar': 'tags: aster', 'comment': 'tags: [aster] # comment',
                     'quoted': 'tags: ["aster, other"]', 'block': 'tags:\n  - aster # comment',
                     'unrelated': 'related:\n  - aster', 'body': 'tags: [other]'}
            for name, fm in forms.items():
                (notes / (name + '.md')).write_text('---\ntitle: Neutral\ntruth_state: active\n' + fm + '\n---\nGrammarProbeToken')
            spec = importlib.util.spec_from_file_location('indexed_tags_context', EXEC / 'context.py')
            context = importlib.util.module_from_spec(spec); spec.loader.exec_module(context)
            context.VAULT_DIR = root; context.BRAIN_DIR = str(root / 'brain'); context.DB_PATH = str(root / '.secondbrain/vault.fts5.db')
            expected = {'scalar', 'comment', 'quoted', 'block'}
            fallback, _ = context.get_scoped_knowledge('aster', max_items=20)
            self.assertEqual({Path(n['file']).stem for n in fallback}, expected)
            subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', tmp], check=True, capture_output=True)
            active, _ = context.get_scoped_knowledge('aster', max_items=20)
            self.assertEqual({Path(n['file']).stem for n in active}, expected)
            p = subprocess.run(['bash', str(EXEC / 'search-fts.sh'), '--query', 'GrammarProbeToken', '--tag', 'aster',
                                '--format', 'json'], env=dict(os.environ, SECOND_BRAIN_DIR=tmp), capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual({Path(n['path']).stem for n in json.loads(p.stdout)}, expected)
            changed = notes / 'scalar.md'; changed.write_text(changed.read_text().replace('tags: aster', 'tags: newproject'))
            subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--upsert', str(changed), tmp], check=True, capture_output=True)
            with sqlite3.connect(context.DB_PATH) as conn:
                self.assertEqual(conn.execute("SELECT tags FROM vault WHERE path='brain/notes/scalar.md'").fetchone()[0], 'newproject')


if __name__ == '__main__':
    unittest.main()
