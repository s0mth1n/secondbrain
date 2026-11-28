"""Source tag quotes are literal FTS phrase data, never query syntax."""
import importlib.util
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(EXEC))
spec = importlib.util.spec_from_file_location('suggest_literal_tags', EXEC / 'suggest-links.py')
suggest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(suggest)


class SuggestLiteralTagTests(unittest.TestCase):
    def test_embedded_quote_tags_match_literal_phrase_and_do_not_raise(self):
        for tag in ('alpha"beta', 'alpha" OR "omega', 'alpha" NOT "beta'):
            with self.subTest(tag=tag), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                def note(rel, text):
                    p = root / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text)
                    return p
                source = note('brain/notes/src.md', '---\ntitle: x\ntags:\n  - \'' + tag + '\'\n---\nsource')
                note('brain/notes/phrase.md', '---\ntitle: Literal candidate\n---\n' + tag)
                note('brain/notes/split.md', '---\ntitle: Different candidate\n---\nalpha unrelated omega beta')
                subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', tmp],
                               check=True, capture_output=True)
                db = root / '.secondbrain/vault.fts5.db'; before = db.read_bytes()
                conn = sqlite3.connect(db)
                try:
                    rows = suggest.suggest_for_note(conn, str(source), tmp)
                finally:
                    conn.close()
                self.assertEqual([r['path'] for r in rows], ['brain/notes/phrase.md'])
                self.assertEqual(db.read_bytes(), before)
                self.assertEqual(source.read_text(), '---\ntitle: x\ntags:\n  - \'' + tag + '\'\n---\nsource')

    def test_ordinary_tag_phrase_and_title_query_still_work(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); d = root / 'brain/notes'; d.mkdir(parents=True)
            source = d / 'src.md'; source.write_text('---\ntitle: Quartz plan\ntags:\n  - alpha beta\n---\nsource')
            (d / 'dest.md').write_text('---\ntitle: Quartz guide\n---\nalpha beta')
            subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', tmp],
                           check=True, capture_output=True)
            conn = sqlite3.connect(root / '.secondbrain/vault.fts5.db')
            try:
                rows = suggest.suggest_for_note(conn, str(source), tmp)
                self.assertEqual([r['path'] for r in rows], ['brain/notes/dest.md'])
                self.assertEqual(rows[0]['predicate'], 'related_to')
                self.assertEqual(suggest.suggest_for_note(conn, str(source), tmp, top_k=0), [])
            finally:
                conn.close()


if __name__ == '__main__':
    unittest.main()
