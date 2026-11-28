"""Body anchored wikilinks resolve to notes, without inventing heading nodes."""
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
spec = importlib.util.spec_from_file_location('suggest_anchors', EXEC / 'suggest-links.py')
suggest = importlib.util.module_from_spec(spec); spec.loader.exec_module(suggest)


class AnchoredBodyLinksTests(unittest.TestCase):
    def test_real_graph_and_suggestions_use_anchored_existing_link(self):
        for link in ('[[target#Heading]]', '[[target#Heading|label]]',
                     '[[brain/notes/target.md#^block-id]]', '[[target#]]'):
            with self.subTest(link=link), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp); d = root / 'brain/notes'; d.mkdir(parents=True)
                source = d / 'source.md'; source.write_text('---\ntitle: Quartz source\n---\n' + link)
                (d / 'target.md').write_text('---\ntitle: Quartz target\n---\n# Heading\nRelated evidence')
                subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', tmp],
                               check=True, capture_output=True)
                conn = sqlite3.connect(root / '.secondbrain/vault.fts5.db')
                try:
                    self.assertEqual(conn.execute('SELECT target_path,rel FROM edges WHERE source_path=?',
                        ('brain/notes/source.md',)).fetchall(), [('brain/notes/target.md', 'wikilink')])
                    self.assertEqual(suggest.suggest_for_note(conn, str(source), tmp), [])
                finally:
                    conn.close()

    def test_no_local_or_commented_or_fenced_anchor_edges_and_plain_links_retained(self):
        raw = ('[[target]] [[other|label]] [[#Local]] [[#^block]] '
               '<!-- [[hidden#section]] -->\n```text\n[[example#section]]\n```\n')
        links = indexer.parse_note_metadata(raw, 'brain/notes/source.md')[-1]
        self.assertEqual({r['target'] for r in links}, {'target', 'other'})
        # Suggester retains its existing treatment of code examples; not changed here.
        self.assertEqual(suggest.extract_existing_links('[[target]] [[other|label]] [[#Local]]'),
                         {'target', 'other'})


if __name__ == '__main__':
    unittest.main()
