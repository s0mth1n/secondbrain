"""Mapping key order must not silently erase an explicit edge relation."""
import sqlite3
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest
E=Path(__file__).resolve().parents[1]/'execution'
sys.path.insert(0,str(E))
import indexer

class IndexLinkRecordOrderTests(unittest.TestCase):
    def test_relation_before_target_survives_actual_rebuild(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=root/'brain/notes';d.mkdir(parents=True)
            raw='---\ntitle: Source\nlinks:\n  - rel: references\n    target: brain/notes/one.md\n  - target: brain/notes/two.md\n    rel: supports\n---\nBody'
            p=d/'source.md';p.write_text(raw)
            for name in ('one','two'):(d/(name+'.md')).write_text('---\ntitle: '+name+'\n---\nBody')
            subprocess.run([sys.executable,str(E/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
            with sqlite3.connect(root/'.secondbrain/vault.fts5.db') as conn:
                self.assertEqual(conn.execute('SELECT target_path,rel FROM edges WHERE source_path=? ORDER BY target_path',('brain/notes/source.md',)).fetchall(), [('brain/notes/one.md','references'),('brain/notes/two.md','supports')])
            self.assertEqual(p.read_text(),raw)

    def test_targetless_previous_item_cannot_lend_its_relation(self):
        raw='---\nlinks:\n  - ignored: text\n    rel: supersedes\n  - target: one\n---\nBody'
        links=indexer.parse_note_metadata(raw,'brain/notes/source.md')[-1]
        self.assertEqual(links,[{'target':'one'}])

if __name__=='__main__':unittest.main()
