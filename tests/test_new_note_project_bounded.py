"""Absent-YAML omission is limited to a real Markdown-only capsule."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest
SCRIPT=Path(os.environ.get('NEW_NOTE_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/new-note.sh')))
class NewNoteProjectBoundedTests(unittest.TestCase):
 def test_unknown_and_nonregular_keep_legacy_failure_or_staged_defer(self):
  for shape in ('unknown','odd_space','odd_dash','odd_magic','dangling','directory','fifo','ignored_yaml'):
   for staged in (False,True):
    with self.subTest(shape=shape,staged=staged),tempfile.TemporaryDirectory() as tmp:
     r=Path(tmp);(r/'brain/notes').mkdir(parents=True);(r/'context/projects').mkdir(parents=True);(r/'execution').symlink_to(SCRIPT.parent);(r/'INDEX.md').write_text('# Index\n\n| Note | Scope | Topic |\n|---|---|---|\n');(r/'BOOT_INDEX.md').write_text('# Boot\n');(r/'.gitignore').write_text('.secondbrain/\n'+('context/projects/sample.yaml\n' if shape=='ignored_yaml' else ''));project={'odd_space':'no project','odd_dash':'-n','odd_magic':':(top)missing'}.get(shape,'sample');yml=r/'context/projects/sample.yaml'
     if shape in ('dangling','directory','fifo','ignored_yaml'):(r/'context/projects/sample.md').write_text('# Sample\n')
     env=dict(os.environ,SECOND_BRAIN_DIR=tmp,PATH=str(Path(sys.executable).parent)+os.pathsep+os.environ['PATH'],GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
     def git(*a):return subprocess.check_output(['git','-C',tmp,*a],env=env)
     for a in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid'],['add','.'],['commit','-qm','fixture']):git(*a)
     if shape=='dangling':yml.symlink_to('absent.yaml')
     elif shape=='directory':yml.mkdir()
     elif shape=='fifo':os.mkfifo(yml)
     elif shape=='ignored_yaml':yml.write_text('name: sample\n')
     if staged:(r/'review.txt').write_text('user staged');git('add','review.txt')
     head=git('rev-parse','HEAD');index=git('ls-files','--stage');x=subprocess.run(['bash',str(SCRIPT),'note','fresh','--project',project],env=env,capture_output=True,text=True,timeout=15);self.assertEqual(x.returncode,0 if staged else 1,x.stdout+x.stderr);self.assertTrue((r/'brain/notes/fresh.md').is_file());self.assertEqual(git('rev-parse','HEAD'),head)
     if staged:self.assertIn('auto-commit deferred',x.stderr);self.assertEqual(git('ls-files','--stage'),index)
     else:self.assertNotIn('Automatically committed',x.stdout)
if __name__=='__main__':unittest.main()
