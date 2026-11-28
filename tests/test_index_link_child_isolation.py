"""Nested mapping/list examples cannot rewrite a parent graph edge."""
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
E=Path(__file__).resolve().parents[1]/'execution'
sys.path.insert(0,str(E))
import indexer

class LinkChildIsolationTests(unittest.TestCase):
    def test_nested_fields_and_child_lists_not_edges_or_parent_overwrites(self):
        bodies=[
            '  - target: one\n    rel: supports\n    metadata:\n      rel: supersedes\n      source: false\n',
            '  - target: one\n    rel: supports\n    examples:\n      - target: false\n        rel: supersedes\n',
            '  - rel: supports\n    metadata:\n      target: false\n    target: one\n',
        ]
        for body in bodies:
            with self.subTest(body=body):
                raw='---\nlinks:\n'+body+'  - target: two\n    rel: references\n---\nBody'
                self.assertEqual(indexer.parse_note_metadata(raw,'brain/notes/n.md')[-1],[{'target':'one','rel':'supports'},{'target':'two','rel':'references'}])

    def test_actual_rebuild_child_example_absent_parent_provenance_intact(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=root/'brain/notes';d.mkdir(parents=True)
            raw='---\nlinks:\n  - target: brain/notes/one.md\n    rel: supports\n    source: genuine\n    metadata:\n      source: false\n      rel: supersedes\n    examples:\n      - target: brain/notes/false.md\n        rel: supersedes\n  - target: brain/notes/two.md\n    rel: references\n---\nBody'
            p=d/'source.md';p.write_text(raw)
            for name in ('one','two','false'):(d/(name+'.md')).write_text('---\ntitle: '+name+'\n---\nBody')
            subprocess.run([sys.executable,str(E/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
            with sqlite3.connect(root/'.secondbrain/vault.fts5.db') as conn:
                self.assertEqual(conn.execute('SELECT target_path,rel,source_id FROM edges WHERE source_path=? ORDER BY target_path',('brain/notes/source.md',)).fetchall(),[('brain/notes/one.md','supports','genuine'),('brain/notes/two.md','references',None)])
            self.assertEqual(p.read_text(),raw)

    def test_supported_indentless_tab_dashless_and_quoted_item_controls(self):
        for body in ('  -\n    target: one\n    rel: supports\n','- target: one\n  rel: supports\n','\t- target: one\n\t  rel: supports\n','    target: one\n    rel: supports\n','  - "target: one"\n    rel: supports\n'):
            with self.subTest(body=body):
                self.assertEqual(indexer.parse_note_metadata('---\nlinks:\n'+body+'---\nBody','brain/notes/n.md')[-1],[{'target':'one','rel':'supports'}])

if __name__=='__main__':unittest.main()
