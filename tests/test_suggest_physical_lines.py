"""Suggestion title tokens and source type use physical LF field boundaries."""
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
spec = importlib.util.spec_from_file_location('suggest_physical', EXEC / 'suggest-links.py')
suggest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(suggest)
SEPARATORS = ('\v', '\f', '\x1c', '\x1d', '\x1e', '\x85', '\u2028', '\u2029')


class SuggestPhysicalLineTests(unittest.TestCase):
    def test_whole_title_query_matches_indexed_metadata(self):
        class Connection:
            def create_function(self, *args):
                pass
            def execute(self, sql, params):
                self.query = params[0]
                return self
            def fetchall(self):
                return []
        for sep in SEPARATORS:
            for title in ('Quartz' + sep + 'zircon', 'Quartz' + sep + 'title: zircon'):
                with self.subTest(separator=repr(sep), title=title), tempfile.TemporaryDirectory() as tmp:
                    p = Path(tmp) / 'source.md'
                    raw = '---\ntitle: ' + title + '\n---\nBody'
                    p.write_text(raw)
                    indexed_title = indexer.parse_note_metadata(raw, 'source.md')[0]
                    self.assertEqual(indexed_title, title)
                    tokens = [word for word in suggest.title_query_words(indexed_title) if word not in {'the', 'a', 'an', 'and', 'or', 'for', 'with', 'in', 'on', 'of', 'to', 'ui', 'fix'}]
                    expected = ' OR '.join('"' + word + '"' for word in dict.fromkeys(tokens[:6]))
                    c = Connection()
                    suggest.suggest_for_note(c, str(p), tmp)
                    self.assertEqual(c.query, expected)

    def test_real_suggestion_uses_indexed_type_without_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            notes = root / 'brain/notes'
            notes.mkdir(parents=True)
            sources = []
            for i, sep in enumerate(SEPARATORS):
                p = notes / ('source' + str(i) + '.md')
                p.write_text('---\ntitle: Quartz' + sep + 'type: DecisionRecord\n---\nEvidence')
                sources.append(p)
            control = notes / 'real.md'
            control.write_text('---\ntitle: Quartz\ntype: DecisionRecord\n---\nEvidence')
            target = notes / 'target.md'
            target.write_text('---\ntitle: Quartz concept\ntype: Concept\n---\nEvidence')
            subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', tmp], check=True, capture_output=True)
            db = root / '.secondbrain/vault.fts5.db'
            before = db.read_bytes()
            originals = {p: p.read_bytes() for p in notes.glob('*.md')}
            with sqlite3.connect(db) as conn:
                for p in sources + [control]:
                    with self.subTest(source=p.name):
                        rows = suggest.suggest_for_note(conn, str(p), tmp, top_k=None)
                        row = next(row for row in rows if row['path'] == 'brain/notes/target.md')
                        recorded = conn.execute('SELECT type FROM nodes WHERE path=?', ('brain/notes/' + p.name,)).fetchone()[0]
                        self.assertEqual(recorded, 'DecisionRecord' if p == control else 'note')
                        self.assertEqual(row['predicate'], 'implements' if p == control else 'related_to')
            self.assertEqual(db.read_bytes(), before)
            for p, original in originals.items():
                self.assertEqual(p.read_bytes(), original)


if __name__ == '__main__':
    unittest.main()
