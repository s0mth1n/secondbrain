"""Legacy concept writer shares a nontruncating regular writer lock."""
from pathlib import Path
import fcntl
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
SCRIPT=Path(os.environ.get('WRITE_CONCEPT_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/write_concept.sh')))
class WriteConceptLockGuardTests(unittest.TestCase):
 def run_case(self,kind,valid=False,wait=False):
  with tempfile.TemporaryDirectory() as tmp:
   r=Path(tmp);v=r/'secondbrain';(v/'brain/notes').mkdir(parents=True);(v/'execution').symlink_to(SCRIPT.parent);(v/'INDEX.md').write_text('# Index\n');(v/'BOOT_INDEX.md').write_text('# Boot\n');(v/'.gitignore').write_text('.secondbrain/\n');outside=r/'sentinel';outside.write_bytes(b'OUTSIDE');state=v/'.secondbrain'
   if kind=='state_symlink':ext=r/'state';ext.mkdir();state.symlink_to(ext)
   else:state.mkdir()
   lock=state/'write.lock'
   if kind in ('filelink','state_symlink'):lock.symlink_to(outside)
   elif kind=='dangling':lock.symlink_to(r/'missing')
   elif kind=='directory':lock.mkdir()
   elif kind=='fifo':os.mkfifo(lock)
   elif kind=='regular':lock.write_bytes(b'LOCK BYTES')
   ino=lock.lstat().st_ino if lock.exists() or lock.is_symlink() else None;source=r/'input.md';source.write_text('---\ntype: Concept\nwiki_key: fresh\ntruth_state: current\nlinks: []\n---\nExact body\n' if valid else 'Invalid frontmatter\n');env=dict(os.environ,HOME=tmp,SECOND_BRAIN_DIR=str(v),PATH=str(Path(sys.executable).parent)+os.pathsep+os.environ['PATH'],GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
   def git(*a):return subprocess.check_output(['git','-C',str(v),*a],env=env)
   for a in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid'],['add','.'],['commit','-qm','fixture']):git(*a)
   head=git('rev-parse','HEAD');stage=git('ls-files','--stage');proc=None
   try:
    if wait:
     marker=r/'ready';b=r/'bin';b.mkdir();stub=b/'flock';stub.write_text('#!/bin/bash\nprintf ready > "$WAIT_MARKER"\nexec '+shutil.which('flock')+' "$@"\n');stub.chmod(0o755);env['PATH']=str(b)+os.pathsep+env['PATH'];env['WAIT_MARKER']=str(marker)
     with lock.open('r+') as fd:
      fcntl.flock(fd,fcntl.LOCK_EX);proc=subprocess.Popen(['bash',str(SCRIPT),str(v/'brain/notes/fresh.md'),str(source)],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True);end=time.monotonic()+5
      while not marker.exists():
       if time.monotonic()>end or proc.poll() is not None:self.fail('writer did not reach lock')
       time.sleep(.01)
      self.assertIsNone(proc.poll());self.assertFalse((v/'brain/notes/fresh.md').exists());self.assertEqual(lock.read_bytes(),b'LOCK BYTES');fcntl.flock(fd,fcntl.LOCK_UN);out,err=proc.communicate(timeout=15);rc=proc.returncode
    else:
     x=subprocess.run(['bash',str(SCRIPT),str(v/'brain/notes/fresh.md'),str(source)],env=env,capture_output=True,text=True,timeout=3);out,err,rc=x.stdout,x.stderr,x.returncode
    self.assertEqual(outside.read_bytes(),b'OUTSIDE');self.assertFalse((r/'missing').exists())
    if kind in ('regular','absent'):
     self.assertEqual(rc,0 if valid else 1,out+err)
     if kind=='regular':self.assertEqual(lock.read_bytes(),b'LOCK BYTES');self.assertEqual(lock.stat().st_ino,ino)
     if valid:self.assertIn('Exact body',(v/'brain/notes/fresh.md').read_text());self.assertNotEqual(git('rev-parse','HEAD'),head);self.assertTrue((state/'vault.fts5.db').exists());self.assertEqual(git('status','--porcelain'),b'')
     else:self.assertIn('Missing YAML frontmatter',err);self.assertEqual(git('rev-parse','HEAD'),head)
    else:
     self.assertEqual(rc,3,out+err);self.assertIn('Refusing',err);self.assertEqual(out,'');self.assertFalse((v/'brain/notes/fresh.md').exists());self.assertFalse((state/'vault.fts5.db').exists());self.assertFalse((v/'.work').exists());self.assertEqual(git('rev-parse','HEAD'),head);self.assertEqual(git('ls-files','--stage'),stage);self.assertEqual(lock.lstat().st_ino,ino)
   finally:
    if proc is not None and proc.poll() is None:proc.kill();proc.communicate()
 def test_unsafe_entries_refuse_before_invalid_content_validation(self):
  for kind in ('filelink','dangling','directory','fifo','state_symlink'):
   with self.subTest(kind=kind):self.run_case(kind)
 def test_regular_and_absent_lock_preserve_success_and_validation_outcomes(self):
  for kind in ('regular','absent'):
   for valid in (False,True):
    with self.subTest(kind=kind,valid=valid):self.run_case(kind,valid)
 def test_regular_lock_coordinates_existing_holder(self):self.run_case('regular',True,True)
if __name__=='__main__':unittest.main()
