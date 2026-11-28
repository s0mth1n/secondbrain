"""Synthetic archive recovery: keep history, never sidecar transcript stores."""
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest import mock

EXEC=Path(__file__).resolve().parents[1]/'execution'
spec=importlib.util.spec_from_file_location('backup_snapshot',EXEC/'backup-snapshot.py')
backup=importlib.util.module_from_spec(spec);spec.loader.exec_module(backup)
sys.path.insert(0,str(EXEC))
import store


class BackupHistoryTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
  self.v=self.root/'vault';self.v.mkdir();self.b=self.root/'backups';self.b.mkdir()
 def tearDown(self):self.tmp.cleanup()
 def seed(self):
  note=store.create_note(str(self.v),'note','example',title='Synthetic backup',body='Initial',actor='reviewer',source='capture:synthetic')
  store.update_note(str(self.v),note['path'],note['revision'],append='Update',actor='reviewer')
  with sqlite3.connect(store.db_path(str(self.v))) as c:
   c.executescript('CREATE TABLE access_log(id INTEGER PRIMARY KEY AUTOINCREMENT,path TEXT,query TEXT,ts REAL); INSERT INTO access_log(path,query,ts) VALUES("brain/notes/example.md",NULL,1); CREATE TABLE unrelated(value TEXT); INSERT INTO unrelated VALUES("NOT-BACKED-UP");')
  side=self.v/'.secondbrain'
  for name in ['captures/raw.jsonl','transcript-checkpoints/raw.jsonl','capture-promotions/claim.json','harness.json']:
   p=side/name;p.parent.mkdir(exist_ok=True);p.write_text('PRIVATE-EXCLUDED')
  return note
 def extract(self,path):
  restored=self.root/'restored';restored.mkdir()
  with tarfile.open(path) as tar:tar.extractall(restored)
  return restored
 def test_restore_history_rebuild_continuity_and_exclusions(self):
  note=self.seed();archive=self.b/'snapshot.tar.gz';backup.archive(self.v,archive)
  r=self.extract(archive)
  self.assertEqual(store.revision_history(str(self.v)),store.revision_history(str(r)))
  db=r/'.secondbrain/vault.fts5.db'
  with sqlite3.connect(db) as c:
   self.assertEqual(c.execute('SELECT path,query,ts FROM access_log').fetchall(),[('brain/notes/example.md',None,1)])
   names={row[0] for row in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
   self.assertEqual(names,{'revisions','access_log','sqlite_sequence'})
  self.assertEqual(list((r/'.secondbrain').iterdir()),[db])
  subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',str(r)],check=True,capture_output=True)
  self.assertEqual(len(store.revision_history(str(r))),2)
  current=store.read_note(str(r),note['path']);store.update_note(str(r),note['path'],current['revision'],append='Restored continuation')
  self.assertEqual(len(store.revision_history(str(r))),3)
  self.assertEqual(archive.stat().st_mode & 0o777,0o600)
 def test_committed_wal_rows_and_sequence_survive(self):
  self.seed();db=Path(store.db_path(str(self.v)))
  live=sqlite3.connect(db)
  try:
   live.execute('PRAGMA journal_mode=WAL')
   live.execute('PRAGMA wal_autocheckpoint=0')
   live.execute('INSERT INTO access_log(id,path,query,ts) VALUES(100,?,?,2)',('wal-path','legacy private query'))
   live.commit();live.execute('DELETE FROM access_log WHERE id=100');live.commit()
   live.execute('INSERT INTO access_log(path,query,ts) VALUES(?,?,3)',('wal-committed',None));live.commit()
   self.assertTrue(Path(str(db)+'-wal').exists())
   archive=self.b/'snapshot.tar.gz';backup.archive(self.v,archive)
   restored=self.extract(archive)
   with sqlite3.connect(restored/'.secondbrain/vault.fts5.db') as c:
    self.assertEqual(c.execute('SELECT id,path FROM access_log ORDER BY id').fetchall(),[(1,'brain/notes/example.md'),(101,'wal-committed')])
    c.execute('INSERT INTO access_log(path,query,ts) VALUES("next",NULL,4)')
    self.assertEqual(c.execute('SELECT max(id) FROM access_log').fetchone()[0],102)
  finally:live.close()

 def test_snapshot_failure_does_not_replace_prior_archive(self):
  self.seed();archive=self.b/'snapshot.tar.gz';archive.write_bytes(b'PRIOR')
  with mock.patch.object(backup,'history_snapshot',side_effect=RuntimeError('injected')):
   with self.assertRaises(RuntimeError):backup.archive(self.v,archive)
  self.assertEqual(archive.read_bytes(),b'PRIOR')
  self.assertEqual(list(self.b.iterdir()),[archive])
 def test_sparse_non_git_shell_backup(self):
  (self.v/'brain').mkdir();(self.v/'brain/legacy.md').write_text('Legacy note')
  env={**os.environ,'SECOND_BRAIN_DIR':str(self.v),'SECOND_BRAIN_BACKUP_DIR':str(self.b)}
  p=subprocess.run(['bash',str(EXEC/'backup-vault.sh')],env=env,text=True,capture_output=True)
  self.assertEqual(p.returncode,0,p.stderr)
  r=self.extract(next(self.b.glob('*.tar.gz')))
  self.assertEqual((r/'brain/legacy.md').read_text(),'Legacy note')
  self.assertFalse((r/'.secondbrain').exists())
 def test_source_writer_waits_for_snapshot_and_archive_boundary(self):
  note=self.seed();archive=self.b/'snapshot.tar.gz'
  ready=self.root/'ready';release=self.root/'release'
  worker=r"""
import importlib.util,sys,time
from pathlib import Path
spec=importlib.util.spec_from_file_location('snap',sys.argv[1]);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
original=m.history_snapshot
def paused(*a):
 result=original(*a);Path(sys.argv[4]).touch()
 deadline=time.monotonic()+10
 while not Path(sys.argv[5]).exists():
  if time.monotonic()>deadline:raise RuntimeError('release timeout')
  time.sleep(.005)
 return result
m.history_snapshot=paused;m.archive(sys.argv[2],sys.argv[3])
"""
  proc=subprocess.Popen([sys.executable,'-c',worker,str(EXEC/'backup-snapshot.py'),str(self.v),str(archive),str(ready),str(release)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
  writer=None
  try:
   import time
   deadline=time.monotonic()+10
   while not ready.exists():
    if time.monotonic()>deadline:self.fail('backup boundary not reached')
    time.sleep(.005)
   current=store.read_note(str(self.v),note['path'])
   writer=subprocess.Popen([sys.executable,str(EXEC/'store.py'),'--vault',str(self.v),'update',note['path'],'--expected-revision',current['revision'],'--append','AFTER-SNAPSHOT'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
   time.sleep(.1);self.assertIsNone(writer.poll())
   release.touch();out=proc.communicate(timeout=10);self.assertEqual(proc.returncode,0,out)
   out=writer.communicate(timeout=10);self.assertEqual(writer.returncode,0,out)
   restored=self.extract(archive)
   self.assertNotIn('AFTER-SNAPSHOT',(restored/note['path']).read_text())
   self.assertEqual(len(store.revision_history(str(restored))),2)
   self.assertIn('AFTER-SNAPSHOT',(self.v/note['path']).read_text())
   self.assertEqual(len(store.revision_history(str(self.v))),3)
  finally:
   for p in [proc,writer]:
    if p is not None and p.poll() is None:p.kill();p.wait()

 def test_shell_corrupt_history_fails_without_publishing_or_rotating(self):
  subprocess.run(['git','init','-q',str(self.v)],check=True)
  (self.v/'INDEX.md').write_text('Synthetic')
  subprocess.run(['git','-C',str(self.v),'add','.'],check=True)
  subprocess.run(['git','-C',str(self.v),'-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','seed'],check=True)
  side=self.v/'.secondbrain';side.mkdir();(side/'vault.fts5.db').write_bytes(b'CORRUPT')
  prior=self.b/'secondbrain-prior.tar.gz';prior.write_bytes(b'PRIOR')
  env={**os.environ,'SECOND_BRAIN_DIR':str(self.v),'SECOND_BRAIN_BACKUP_DIR':str(self.b),'KEEP':'1'}
  p=subprocess.run(['bash',str(EXEC/'backup-vault.sh')],env=env,text=True,capture_output=True)
  self.assertNotEqual(p.returncode,0)
  self.assertEqual(list(self.b.iterdir()),[prior]);self.assertEqual(prior.read_bytes(),b'PRIOR')

 def test_nonregular_history_fails_closed_without_opening(self):
  side=self.v/'.secondbrain';side.mkdir();db=side/'vault.fts5.db'
  archive=self.b/'snapshot.tar.gz';archive.write_bytes(b'PRIOR')
  for kind in ('directory','fifo','dangling-symlink'):
   with self.subTest(kind=kind):
    if kind=='directory':db.mkdir()
    elif kind=='fifo':os.mkfifo(db)
    else:db.symlink_to(self.root/'missing')
    try:
     with mock.patch.object(backup.sqlite3,'connect',side_effect=AssertionError('nonregular DB must not be opened')):
      with self.assertRaisesRegex(ValueError,'not a regular file'):
       backup.archive(self.v,archive)
     self.assertEqual(archive.read_bytes(),b'PRIOR')
     self.assertEqual(list(self.b.iterdir()),[archive])
    finally:
     if kind=='directory':db.rmdir()
     else:db.unlink()

 def test_observed_source_replacement_refuses_before_export_or_archive_publication(self):
  for kind in ('symlink','regular','missing','directory','fifo'):
   for at in ('connect','export'):
    for direct in (False, True):
     if kind=='fifo' and at=='connect':continue  # SQLite path open itself may block.
     with self.subTest(kind=kind,at=at,direct=direct), tempfile.TemporaryDirectory() as temp:
      root=Path(temp);vault=root/'vault';side=vault/'.secondbrain';side.mkdir(parents=True)
      source=side/'vault.fts5.db';outside=root/'outside.db';destination=root/'output'
      for db,value in ((source,'inside'),(outside,'outside')):
       with sqlite3.connect(db) as c:c.execute('CREATE TABLE access_log(value TEXT)');c.execute('INSERT INTO access_log VALUES (?)',(value,))
      destination.write_bytes(b'PRIOR');real=sqlite3.connect;swapped=False;marker=root/'swapped'
      def connect(database,*args,**kwargs):
       nonlocal swapped
       # Force substitution after lstat, at SQLite source open or export open.
       is_source=str(database).startswith('file:')
       if not swapped and ((at=='connect' and is_source) or (at=='export' and not is_source and str(database).endswith('history.db'))):
        swapped=True;marker.touch();source.rename(side/'old.db')
        if kind=='symlink':source.symlink_to(outside)
        elif kind=='regular':
         import shutil
         shutil.copyfile(outside,source)
        elif kind=='directory':source.mkdir()
        elif kind=='fifo':os.mkfifo(source)
       return real(database,*args,**kwargs)
      # Symlink and regular substitutions can connect successfully. Other
      # source-open variants may fail inside SQLite first; both must refuse.
      with mock.patch.object(backup.sqlite3,'connect',side_effect=connect):
       with self.assertRaises((ValueError,sqlite3.Error)):
        if direct:backup.history_snapshot(source,destination)
        else:backup.archive(vault,destination)
      self.assertTrue(marker.exists())
      self.assertEqual(destination.read_bytes(),b'PRIOR')
      self.assertEqual([p.name for p in root.iterdir() if p.name.startswith('.sb-backup-')],[])
      with real(outside) as c:self.assertEqual(c.execute('SELECT value FROM access_log').fetchone()[0],'outside')

 def test_history_database_symlink_refused(self):
  side=self.v/'.secondbrain';side.mkdir();outside=self.root/'outside.db';outside.write_bytes(b'outside')
  (side/'vault.fts5.db').symlink_to(outside)
  with self.assertRaises(ValueError):backup.archive(self.v,self.b/'snapshot.tar.gz')
  self.assertEqual(outside.read_bytes(),b'outside')


if __name__=='__main__':unittest.main()
