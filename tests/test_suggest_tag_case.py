"""Shared-tag comparison uses the same lowercase policy on both sides."""
import importlib.util
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

EXEC=Path(__file__).resolve().parents[1]/'execution'
sys.path.insert(0,str(EXEC))
spec=importlib.util.spec_from_file_location('suggest_case',EXEC/'suggest-links.py')
suggest=importlib.util.module_from_spec(spec);spec.loader.exec_module(suggest)


class SuggestTagCaseTests(unittest.TestCase):
    def test_real_target_case_changes_neither_boost_nor_predicate(self):
        outputs=[]
        for source_tag,target_tag in (('migration','migration'),('migration','MIGRATION'),('MIGRATION','migration'),('Migration','MiGrAtIoN')):
            with self.subTest(source=source_tag,target=target_tag),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);d=root/'brain/notes';d.mkdir(parents=True)
                source=d/'2026-02-02-source.md';source.write_text('---\ntitle: Quartz source\ntype: DecisionRecord\ntags: ['+source_tag+']\n---\nEvidence')
                (d/'2026-01-01-target.md').write_text('---\ntitle: Quartz target\ntype: DecisionRecord\ntags: ['+target_tag+']\n---\nEvidence')
                subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
                db=root/'.secondbrain/vault.fts5.db';before=db.read_bytes();conn=sqlite3.connect(db)
                try:
                    rows=suggest.suggest_for_note(conn,str(source),tmp)
                    self.assertEqual(len(rows),1)
                    self.assertEqual(rows[0]['shared_tags'],['migration'])
                    self.assertEqual(rows[0]['predicate'],'supersedes')
                    outputs.append(rows[0])
                finally:conn.close()
                self.assertEqual(db.read_bytes(),before)
        self.assertTrue(all(row==outputs[0] for row in outputs))


if __name__=='__main__':unittest.main()
