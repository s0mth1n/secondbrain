"""Broken INDEX sources refuse before canonical effects, including after lock wait."""
from pathlib import Path
import fcntl
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
SCRIPT=Path(os.environ.get('NEW_NOTE_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/new-note.sh')))
TABLE='# Index\n\n| Note | Scope | Topic |\n|---|---|---|\n'
class NewNoteIndexPreflightTests(unittest.TestCase):
 def run_case(self,shape,route='direct',late=False):
  with tempfile.TemporaryDirectory() as tmp,tempfile.TemporaryDirectory() as outside:
   r=Path(tmp);(r/'brain/notes').mkdir(parents=True);(r/'execution').symlink_to(SCRIPT.parent);(r/'.gitignore').write_text('.secondbrain/\nbin/\nready\n');index=r/'INDEX.md';index.write_text(TABLE);(r/'BOOT_INDEX.md').write_text('# Boot\n');sentinel=Path(outside)/'catalog.md';sentinel.write_text(TABLE);b=r/'bin';b.mkdir();marker=r/'ready';stub=b/'flock';stub.write_text('#!/bin/bash\nprintf ready > "$WAIT_MARKER"\nexec '+shutil.which('flock')+' "$@"\n');stub.chmod(0o755)
   env=dict(os.environ,SECOND_BRAIN_DIR=tmp,PATH=str(b)+os.pathsep+str(Path(sys.executable).parent)+os.pathsep+os.environ['PATH'],WAIT_MARKER=str(marker),GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
   def git(*a):return subprocess.check_output(['git','-C',tmp,*a],env=env)
   def reshape():
    index.unlink()
    if shape=='directory':index.mkdir()
    elif shape=='fifo':os.mkfifo(index)
    elif shape=='dangling':index.symlink_to('absent.md')
    elif shape=='outside':index.symlink_to(sentinel)
    elif shape=='inside':(r/'catalog.md').write_text(TABLE);index.symlink_to('catalog.md')
    elif shape=='regular':index.write_text(TABLE)
    elif shape=='malformed':index.write_text('# No table\n')
   if not late and shape!='tracked_absent':reshape()
   for a in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid'],['add','.'],['commit','-qm','fixture']):git(*a)
   if not late and shape=='tracked_absent':index.unlink()
   head=git('rev-parse','HEAD');stage=git('ls-files','--stage');boot=(r/'BOOT_INDEX.md').read_bytes()
   cmd=['bash',str(SCRIPT),'note','fresh','--body','Exact user content'] if route=='direct' else ['bash',str(SCRIPT.parent/'sb'),route,'note','fresh',*(['Exact user content'] if route=='learn' else ['--body','Exact user content'])]
   proc=None
   try:
    if late:
     (r/'.secondbrain').mkdir()
     with (r/'.secondbrain/write.lock').open('w') as lock:
      fcntl.flock(lock,fcntl.LOCK_EX);proc=subprocess.Popen(cmd,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
      deadline=time.monotonic()+5
      while not marker.exists():
       if proc.poll() is not None:self.fail('writer exited before wait: '+str(proc.communicate()))
       if time.monotonic()>deadline:self.fail('writer did not reach lock')
       time.sleep(.01)
      reshape();fcntl.flock(lock,fcntl.LOCK_UN);out,err=proc.communicate(timeout=15);rc=proc.returncode
    else:
     x=subprocess.run(cmd,env=env,capture_output=True,text=True,timeout=15);out,err,rc=x.stdout,x.stderr,x.returncode
    accepted=shape in ('regular','inside','malformed')
    if accepted:
     self.assertEqual(rc,0,out+err);self.assertIn('Exact user content',(r/'brain/notes/fresh.md').read_text());self.assertNotEqual(git('rev-parse','HEAD'),head)
     if shape=='inside':self.assertIn(b'?? catalog.md' if late else b' M catalog.md',git('status','--porcelain'));self.assertIn('[[fresh|Fresh]]',(r/'catalog.md').read_text())
     else:self.assertEqual(git('status','--porcelain'),b'')
     if shape=='malformed':self.assertIn('no compatible table',err)
    else:
     self.assertEqual(rc,2,out+err);self.assertEqual(out,'');self.assertIn('INDEX.md must resolve to an existing regular file inside the vault',err);self.assertIn('Restore or repair INDEX.md, then retry',err);self.assertEqual(git('rev-parse','HEAD'),head);self.assertEqual(git('ls-files','--stage'),stage);self.assertEqual((r/'BOOT_INDEX.md').read_bytes(),boot);self.assertFalse(list((r/'brain').rglob('*.md')));self.assertFalse((r/'.secondbrain/vault.fts5.db').exists())
     if not late:self.assertFalse((r/'.secondbrain').exists())
    self.assertEqual(sentinel.read_text(),TABLE)
   finally:
    if proc is not None and proc.poll() is None:proc.kill();proc.communicate()
 def test_initial_shapes_and_cli_propagation(self):
  for shape in ('absent','tracked_absent','directory','fifo','dangling','outside','regular','inside','malformed'):
   for route in ('direct','note','learn'):
    with self.subTest(shape=shape,route=route):self.run_case(shape,route)
 def test_sources_rechecked_after_observed_lock_wait(self):
  for shape in ('absent','directory','fifo','dangling','outside','regular','inside'):
   with self.subTest(shape=shape):self.run_case(shape,late=True)
if __name__=='__main__':unittest.main()
