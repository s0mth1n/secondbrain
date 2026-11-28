"""Already linked/self hits cannot consume the link suggester's 30-row window."""
import importlib.util
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

EXEC=Path(__file__).resolve().parents[1]/'execution'
sys.path.insert(0,str(EXEC))
spec=importlib.util.spec_from_file_location('suggest_window',EXEC/'suggest-links.py')
suggest=importlib.util.module_from_spec(spec);spec.loader.exec_module(suggest)


class SuggestEligibleWindowTests(unittest.TestCase):
    def test_real_crowded_index_returns_unlinked_candidate_without_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=root/'brain/notes';d.mkdir(parents=True)
            links=[]
            for i in range(35):
                name=f'linked{i}';links.append('[['+name+']]')
                (d/(name+'.md')).write_text('---\ntitle: Quartz Quartz Quartz\n---\nQuartz')
            source=d/'source.md';source.write_text('---\ntitle: Quartz source\n---\n'+' '.join(links))
            (d/'eligible.md').write_text('---\ntitle: Other\n---\nQuartz '+'padding '*300)
            subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
            db=root/'.secondbrain/vault.fts5.db';before=db.read_bytes();conn=sqlite3.connect(db)
            try:
                rows=suggest.suggest_for_note(conn,str(source),tmp)
                self.assertEqual([r['path'] for r in rows],['brain/notes/eligible.md'])
            finally:conn.close()
            self.assertEqual(db.read_bytes(),before)

    def test_thirty_eligible_window_and_existing_basename_rules_remain(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=root/'brain/notes';d.mkdir(parents=True)
            source=d/'source.md';source.write_text('---\ntitle: Quartz source\n---\n[[brain/notes/linked.md#Heading]]')
            for i in range(40):(d/f'new{i}.md').write_text('---\ntitle: Quartz candidate\n---\nEvidence')
            (d/'linked.md').write_text('---\ntitle: Quartz linked\n---\nEvidence')
            other=root/'brain/other';other.mkdir()
            for name in ('linked','source'):(other/(name+'.md')).write_text('---\ntitle: Quartz same stem\n---\nEvidence')
            subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
            conn=sqlite3.connect(root/'.secondbrain/vault.fts5.db')
            try:
                wide=suggest.suggest_for_note(conn,str(source),tmp,top_k=100)
                self.assertEqual(len(wide),30)
                self.assertTrue(all(Path(r['path']).stem not in {'linked','source'} for r in wide))
                for k in (0,1,3):self.assertEqual(suggest.suggest_for_note(conn,str(source),tmp,top_k=k),wide[:k])
            finally:conn.close()


if __name__=='__main__':unittest.main()
