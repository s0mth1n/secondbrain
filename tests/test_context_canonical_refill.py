"""Rejected indexed startup rows cannot crowd out current canonical sources."""
import importlib.util
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest import mock
EXEC=Path(__file__).resolve().parents[1]/'execution'
spec=importlib.util.spec_from_file_location('refill_context',EXEC/'context.py')
ctx=importlib.util.module_from_spec(spec);spec.loader.exec_module(ctx)

class StartupCanonicalRefillTests(unittest.TestCase):
    def test_lazy_read_counts_and_changed_state_quota_settlement(self):
        for changed in [False,True]:
            with self.subTest(changed=changed),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);d=root/'brain/decisions';d.mkdir(parents=True);side=root/'.secondbrain';side.mkdir();db=side/'vault.fts5.db'
                with sqlite3.connect(db) as c:
                    c.execute('CREATE TABLE vault(path,title,truth_state,stale_after,content,plane,tags)')
                    for i in range(100):
                        # Both old and active indexed state partitions can
                        # change on disk. Only canonical results settle quotas.
                        state='active' if i<50 else 'superseded';p=d/f'{i:02}.md'
                        body='---\ntitle: Aster decision\nscope: aster\ntruth_state: '+state+'\n---\nEvidence'+str(i)
                        p.write_text(body);c.execute('INSERT INTO vault VALUES(?,?,?,?,?,?,?)',(p.relative_to(root).as_posix(),'Aster decision',state,'',body,'institutional','aster'))
                        if changed:
                            newstate='superseded' if i==0 else 'active'
                            p.write_text(body.replace('truth_state: '+state,'truth_state: '+newstate))
                with mock.patch.multiple(ctx,VAULT_DIR=root,DB_PATH=str(db),BRAIN_DIR=str(root/'brain')),mock.patch.object(ctx,'_read_startup_note',wraps=ctx._read_startup_note) as read:
                    active,old=ctx.get_scoped_knowledge('aster',max_items=1)
                    self.assertEqual(read.call_count,2 if changed else 51)
                    self.assertEqual(len(active),1);self.assertEqual(len(old),1)
                    self.assertEqual(old[0]['file'],'brain/decisions/00.md' if changed else 'brain/decisions/50.md')
                    read.reset_mock();self.assertEqual(ctx.get_scoped_knowledge('aster',max_items=0),([],[]));self.assertEqual(read.call_count,0)

    def test_active_rows_do_not_starve_superseded_section(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=root/'brain/decisions';d.mkdir(parents=True);side=root/'.secondbrain';side.mkdir();db=side/'vault.fts5.db'
            with sqlite3.connect(db) as c:
                c.execute('CREATE TABLE vault(path,title,truth_state,stale_after,content,plane,tags)')
                for i in range(15):
                    state='active' if i<14 else 'superseded';p=d/f'{i:02}.md'
                    body='---\ntitle: Aster decision\nscope: aster\ntruth_state: '+state+'\n---\nEvidence'+str(i)
                    p.write_text(body);c.execute('INSERT INTO vault VALUES(?,?,?,?,?,?,?)',(p.relative_to(root).as_posix(),'Aster decision',state,'',body,'institutional','aster'))
            with mock.patch.multiple(ctx,VAULT_DIR=root,DB_PATH=str(db),BRAIN_DIR=str(root/'brain')):
                active,old=ctx.get_scoped_knowledge('aster',max_items=20)
                self.assertEqual(len(active),14);self.assertEqual([r['file'] for r in old],['brain/decisions/14.md'])
                active,old=ctx.get_scoped_knowledge('aster',max_items=1)
                self.assertEqual(len(active),1);self.assertEqual(len(old),1)

    def test_deleted_and_retired_front_rows_do_not_hide_later_source(self):
        for change in ['deleted','deprecated','different-project']:
            with self.subTest(change=change),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);d=root/'brain/decisions';d.mkdir(parents=True);side=root/'.secondbrain';side.mkdir();db=side/'vault.fts5.db'
                with sqlite3.connect(db) as c:
                    c.execute('CREATE TABLE vault(path,title,truth_state,stale_after,content,plane,tags)')
                    for i in range(66):
                        p=d/f'{i:02}.md';body='---\ntitle: Aster decision\nscope: aster\ntruth_state: active\n---\nEvidence'+str(i)
                        p.write_text(body);c.execute('INSERT INTO vault VALUES(?,?,?,?,?,?,?)',(p.relative_to(root).as_posix(),'Aster decision','active','',body,'institutional','aster'))
                        if i<64:
                            if change=='deleted':p.unlink()
                            elif change=='deprecated':p.write_text(body.replace('truth_state: active','truth_state: deprecated'))
                            else:p.write_text(body.replace('aster','other').replace('Aster','Other'))
                before=db.read_bytes()
                with mock.patch.multiple(ctx,VAULT_DIR=root,DB_PATH=str(db),BRAIN_DIR=str(root/'brain')):
                    active,old=ctx.get_scoped_knowledge('aster',max_items=1)
                self.assertEqual([r['file'] for r in active],['brain/decisions/64.md']);self.assertEqual(old,[]);self.assertEqual(db.read_bytes(),before)

if __name__=='__main__':unittest.main()
