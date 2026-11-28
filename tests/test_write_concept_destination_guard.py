"""Concept writer refuses observed dangling and nonregular destination leaves."""
from pathlib import Path
import fcntl
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
SCRIPT=Path(os.environ.get('WRITE_CONCEPT_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/write_concept.sh')))
class WriteConceptDestinationGuardTests(unittest.TestCase):
 def run_case(self,shape,late=False):
  with tempfile.TemporaryDirectory() as tmp:
   r=Path(tmp);v=r/'secondbrain';(v/'brain/notes').mkdir(parents=True);(v/'.secondbrain').mkdir();(v/'execution').symlink_to(SCRIPT.parent);(v/'INDEX.md').write_text('# Index\n');(v/'BOOT_INDEX.md').write_text('# Boot\n');(v/'.gitignore').write_text('.secondbrain/\n');dest=v/'brain/notes/fresh.md';outside=r/'outside';source=r/'input';source.write_text('---\ntype: Concept\nwiki_key: fresh\ntruth_state: current\nlinks: []\n---\nNew exact body\n');scratch=r/'temp';scratch.mkdir();env=dict(os.environ,HOME=tmp,SECOND_BRAIN_DIR=str(v),TMPDIR=str(scratch),PATH=str(Path(sys.executable).parent)+os.pathsep+os.environ['PATH'],GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
   def git(*a):return subprocess.check_output(['git','-C',str(v),*a],env=env)
   def setup():
    if shape=='dangling':dest.symlink_to(outside)
    elif shape=='fifo':os.mkfifo(dest)
    elif shape=='directory':dest.mkdir()
    elif shape=='directory_link':dest.symlink_to(r,target_is_directory=True)
    elif shape=='regular':dest.write_text('---\ntruth_state: current\n---\nOld body\n')
    elif shape=='superseded':dest.write_text('---\ntruth_state: superseded\n---\nOld body\n')
    elif shape=='live_link':outside.write_text('---\ntruth_state: current\n---\nOld body\n');dest.symlink_to(outside)
   for a in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid'],['add','.'],['commit','-qm','fixture']):git(*a)
   if not late:setup()
   head=git('rev-parse','HEAD');stage=git('ls-files','--stage');boot=(v/'BOOT_INDEX.md').read_bytes();proc=None
   try:
    if late:
     marker=r/'ready';b=r/'bin';b.mkdir();stub=b/'flock';stub.write_text('#!/bin/bash\nprintf ready > "$WAIT_MARKER"\nexec '+shutil.which('flock')+' "$@"\n');stub.chmod(0o755);env['PATH']=str(b)+os.pathsep+env['PATH'];env['WAIT_MARKER']=str(marker)
     with (v/'.secondbrain/write.lock').open('w') as lock:
      fcntl.flock(lock,fcntl.LOCK_EX);proc=subprocess.Popen(['bash',str(SCRIPT),str(dest),str(source)],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,start_new_session=True);end=time.monotonic()+5
      while not marker.exists():
       if time.monotonic()>end or proc.poll() is not None:self.fail('writer not waiting')
       time.sleep(.01)
      setup();ino=dest.lstat().st_ino;fcntl.flock(lock,fcntl.LOCK_UN);out,err=proc.communicate(timeout=10);rc=proc.returncode
    else:
     ino=dest.lstat().st_ino if dest.exists() or dest.is_symlink() else None;proc=subprocess.Popen(['bash',str(SCRIPT),str(dest),str(source)],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,start_new_session=True);out,err=proc.communicate(timeout=3);rc=proc.returncode
    self.assertEqual(list(scratch.iterdir()),[])
    if shape in ('absent','regular','live_link'):
     self.assertEqual(rc,0,out+err);self.assertIn('New exact body',dest.read_text());self.assertNotEqual(git('rev-parse','HEAD'),head)
     if shape=='live_link':self.assertIn('New exact body',outside.read_text());self.assertTrue(dest.is_symlink())
    else:
     self.assertEqual(rc,1,out+err);self.assertEqual(out,'');self.assertIn('Refusing to overwrite a superseded' if shape=='superseded' else 'Refusing non-regular concept destination',err);self.assertEqual(git('rev-parse','HEAD'),head);self.assertEqual(git('ls-files','--stage'),stage);self.assertEqual((v/'BOOT_INDEX.md').read_bytes(),boot);self.assertFalse(outside.exists());self.assertEqual(dest.lstat().st_ino,ino);self.assertFalse((v/'.work').exists());self.assertFalse((v/'.secondbrain/vault.fts5.db').exists())
   finally:
    if proc is not None and proc.poll() is None:os.killpg(proc.pid,signal.SIGKILL);proc.communicate()
 def test_initial_leaf_types_and_preserved_regular_overwrites(self):
  for shape in ('dangling','fifo','directory','directory_link','absent','regular','superseded','live_link'):
   with self.subTest(shape=shape):self.run_case(shape)
 def test_destination_created_while_waiting_is_checked(self):
  for shape in ('dangling','fifo','directory','regular'):
   with self.subTest(shape=shape):self.run_case(shape,True)
if __name__=='__main__':unittest.main()
