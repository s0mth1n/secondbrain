"""Separate links fields cannot overwrite each other's pending edge records."""
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
E=Path(__file__).resolve().parents[1]/'execution'
sys.path.insert(0,str(E))
import indexer

class LinkBlockIsolationTests(unittest.TestCase):
    def test_repeated_links_field_cannot_change_previous_record_relation(self):
        for gap in ('','other: text\n'):
            with self.subTest(gap=gap):
                raw='---\nlinks:\n  - target: one\n    rel: supports\n'+gap+'links:\n    rel: supersedes\n---\nBody'
                self.assertEqual(indexer.parse_note_metadata(raw,'brain/notes/n.md')[-1],[{'target':'one','rel':'supports'}])

    def test_actual_rebuild_retains_each_block_and_its_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=root/'brain/notes';d.mkdir(parents=True)
            raw='---\nlinks:\n  - target: brain/notes/one.md\n    rel: supports\n    source: first\nother: text\nlinks:\n    target: brain/notes/two.md\n    rel: references\n    source: second\n---\nBody'
            p=d/'source.md';p.write_text(raw)
            for name in ('one','two'):(d/(name+'.md')).write_text('---\ntitle: '+name+'\n---\nBody')
            subprocess.run([sys.executable,str(E/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
            with sqlite3.connect(root/'.secondbrain/vault.fts5.db') as conn:
                self.assertEqual(conn.execute('SELECT target_path,rel,source_id FROM edges WHERE source_path=? ORDER BY target_path',('brain/notes/source.md',)).fetchall(),[('brain/notes/one.md','supports','first'),('brain/notes/two.md','references','second')])
            self.assertEqual(p.read_text(),raw)

if __name__=='__main__':unittest.main()
