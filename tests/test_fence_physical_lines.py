"""Only physical LF boundaries can close a body code fence."""
import importlib.util
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
E = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(E))
import indexer
spec = importlib.util.spec_from_file_location('physical_fence_suggest', E/'suggest-links.py')
suggest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(suggest)

class FencePhysicalLinesTests(unittest.TestCase):
    def test_separator_embedded_closer_cannot_expose_example_edges(self):
        for sep in ('\v', '\f', '\x1c', '\x1d', '\x1e', '\x85', '\u2028', '\u2029'):
            with self.subTest(sep=repr(sep)), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                d = root/'brain/notes'
                d.mkdir(parents=True)
                raw = '---\ntitle: Source\n---\n```text\nexample' + sep + '```\n[[wrong]]\n```\n[[real]]'
                source = d/'source.md'
                source.write_text(raw)
                for target in ('wrong', 'real'):
                    (d/(target+'.md')).write_text('---\ntitle: '+target+'\n---\nBody')
                self.assertEqual({r['target'] for r in indexer.parse_note_metadata(raw, 'brain/notes/source.md')[-1]}, {'real'})
                self.assertEqual(suggest.extract_existing_links(raw), {'real'})
                subprocess.run([sys.executable, str(E/'indexer.py'), '--rebuild', tmp], check=True, capture_output=True)
                with sqlite3.connect(root/'.secondbrain/vault.fts5.db') as conn:
                    self.assertEqual(conn.execute('SELECT target_path FROM edges WHERE source_path=?', ('brain/notes/source.md',)).fetchall(), [('brain/notes/real.md',)])
                self.assertEqual(source.read_text(), raw)

    def test_unfenced_body_preserved_exactly_and_lf_closer_still_works(self):
        for text in ('', 'plain', 'plain\n', 'a\n\nb', 'a\r\nb', 'a\vb', 'a\u2028b'):
            with self.subTest(text=repr(text)):
                self.assertEqual(indexer.strip_fenced_code(text), text)
        self.assertEqual({r['target'] for r in indexer.parse_note_metadata('```\n[[hidden]]\n```\n[[real]]', 'brain/notes/n.md')[-1]}, {'real'})

if __name__ == '__main__':
    unittest.main()
