"""Existing-link exclusion follows indexer frontmatter discovery."""
import importlib.util
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
EXEC=Path(__file__).resolve().parents[1]/'execution'
sys.path.insert(0,str(EXEC))
import indexer
spec=importlib.util.spec_from_file_location('suggest_frontmatter',EXEC/'suggest-links.py')
suggest=importlib.util.module_from_spec(spec);spec.loader.exec_module(suggest)

class SuggestFrontmatterEdgesTests(unittest.TestCase):
    def test_frontmatter_target_scope_and_forms(self):
        cases=[('metadata:\n  target: brain/target.md',set()),
               ('# target: brain/target.md',set()),
               ('deployment_target: brain/target.md',set()),
               ('title: "target: brain/target.md"',set()),
               ('links:\n  # target: brain/comment.md\n  - target: brain/target.md\n    rel: references',{'target'}),
               ('links:\n  - "[[target]]"',{'target'}),
               ('links:\n  - target: brain/target.md\nmetadata:\n  target: brain/other.md',{'target'}),
               ('links:\n  - target: brain/first.md\n  - target: brain/target.md',{'first','target'})]
        for fm,want in cases:
            with self.subTest(fm=fm):
                raw='---\n'+fm+'\n---\n'
                self.assertEqual(suggest.extract_existing_links(raw),want)
                targets={Path(edge['target']).stem for edge in indexer.parse_note_metadata(raw,'brain/source.md')[-1]}
                self.assertEqual(targets,want)

    def test_real_index_exclusion_and_readonly(self):
        for fm,want in [('metadata:\n  target: brain/notes/target.md',True),
                        ('# target: brain/notes/target.md',True),
                        ('links:\n  - "[[target]]"',False),
                        ('links:\n  - target: brain/notes/target.md',False)]:
            with self.subTest(fm=fm),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);d=root/'brain/notes';d.mkdir(parents=True)
                source=d/'source.md';source.write_text('---\ntitle: Quartz source\n'+fm+'\n---\nEvidence')
                (d/'target.md').write_text('---\ntitle: Quartz target\n---\nEvidence')
                subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
                db=root/'.secondbrain/vault.fts5.db';before=db.read_bytes();note=source.read_bytes();conn=sqlite3.connect(db)
                try:
                    self.assertEqual([r['path'] for r in suggest.suggest_for_note(conn,str(source),tmp)],['brain/notes/target.md'] if want else [])
                    self.assertEqual(len(conn.execute('SELECT * FROM edges').fetchall()),0 if want else 1)
                finally:conn.close()
                self.assertEqual((db.read_bytes(),source.read_bytes()),(before,note))

if __name__=='__main__':unittest.main()
