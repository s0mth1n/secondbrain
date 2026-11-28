"""Fenced body examples are not outgoing graph links or existing candidates."""
import importlib.util
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(EXEC))
import indexer
spec = importlib.util.spec_from_file_location('suggest_fences', EXEC / 'suggest-links.py')
suggest = importlib.util.module_from_spec(spec); spec.loader.exec_module(suggest)


class SuggestFenceTests(unittest.TestCase):
    def test_fence_shapes_agree_with_indexer_but_frontmatter_stays(self):
        bodies = [
            '```text\n[[example]]\n```\n[[real]]',
            '~~~~\n[[example#H|A]]\n~~~\n[[still-example]]\n~~~~\n[[real]]',
            '  ```text\n[[example]]\n~~~\n[[still-example]]\n  ```\n[[real]]',
            '```\n[[example]]\n',
        ]
        for body in bodies:
            with self.subTest(body=body):
                raw = '---\nlinks:\n  - target: metadata\n    rel: related_to\n---\n' + body
                expected = {'metadata', 'real'} if '[[real]]' in body else {'metadata'}
                self.assertEqual(suggest.extract_existing_links(raw), expected)
                parsed = indexer.parse_note_metadata(raw, 'brain/notes/source.md')[-1]
                self.assertEqual({r['target'] for r in parsed}, expected)

    def test_real_suggestion_not_suppressed_by_fenced_example(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); d = root/'brain/notes'; d.mkdir(parents=True)
            source = d/'source.md'
            source.write_text('---\ntitle: Quartz source\n---\n```text\n[[target#Heading]]\n```\n')
            (d/'target.md').write_text('---\ntitle: Quartz target\n---\nEvidence')
            subprocess.run([sys.executable, str(EXEC/'indexer.py'), '--rebuild', tmp], check=True, capture_output=True)
            db = root/'.secondbrain/vault.fts5.db'; before = db.read_bytes(); note_before = source.read_bytes()
            conn = sqlite3.connect(db)
            try:
                self.assertEqual(conn.execute('SELECT target_path FROM edges').fetchall(), [])
                rows = suggest.suggest_for_note(conn, str(source), tmp)
                self.assertEqual([r['path'] for r in rows], ['brain/notes/target.md'])
                self.assertEqual(suggest.extract_existing_links(source.read_text()), set())
                self.assertEqual(suggest.extract_existing_links('[[target#H]] <!-- [[hidden]] -->'), {'target'})
            finally:
                conn.close()
            self.assertEqual((db.read_bytes(), source.read_bytes()), (before, note_before))


if __name__ == '__main__':
    unittest.main()
