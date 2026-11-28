"""Interior scalar separators cannot manufacture metadata fields or edges."""
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(EXEC))
import indexer


class IndexMetadataPhysicalLineTests(unittest.TestCase):
    def test_title_scalar_cannot_inject_fields_or_links(self):
        for sep in ('\v', '\f', '\x1c', '\x1d', '\x1e', '\x85', '\u2028', '\u2029'):
            for suffix in ('truth_state: superseded', 'type: DecisionRecord',
                           'stale_after: 2000-01-01', 'links:' + sep + '- target: brain/other.md'):
                with self.subTest(separator=repr(sep), suffix=suffix):
                    title = 'ordinary' + sep + suffix
                    raw = '---\ntitle: ' + title + '\n---\nBody'
                    metadata = indexer.parse_note_metadata(raw, 'brain/n.md')
                    self.assertEqual(metadata[:4], (title, 'note', 'active', ''))
                    self.assertEqual(metadata[-1], [])

    def test_real_rebuild_has_no_phantom_edge_but_physical_link_survives(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'brain').mkdir()
            (root / 'brain/target.md').write_text('---\ntitle: Target\n---\nBody')
            source = root / 'brain/source.md'
            source.write_text('---\ntitle: ordinary\u2028links:\u2028- target: brain/target.md\n---\nBody')
            def rebuild():
                result = subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', tmp],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                with sqlite3.connect(root / '.secondbrain/vault.fts5.db') as c:
                    return c.execute('SELECT source_path,target_path FROM edges').fetchall()
            self.assertEqual(rebuild(), [])
            source.write_text('---\ntitle: ordinary\u2028part\nlinks:\n  - target: brain/target.md\n    rel: references\n---\nBody')
            self.assertEqual(rebuild(), [('brain/source.md', 'brain/target.md')])


if __name__ == '__main__':
    unittest.main()
