"""Optional YAML commit paths must not break supported Markdown-only projects."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest
SCRIPT=Path(os.environ.get('NEW_NOTE_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/new-note.sh')))
TABLE='# Index\n\n| Note | Scope | Topic |\n|---|---|---|\n\n| Date | Decision | Scope | Context |\n|---|---|---|---|\n\n| Date | Lesson | Scope | Prevention |\n|---|---|---|---|\n'
class NewNoteProjectCommitTests(unittest.TestCase):
 def test_markdown_yaml_and_tracked_deleted_project_commit_paths(self):
  for kind in ('note','decision','lesson'):
   for shape in ('markdown','yaml','both','deleted_yaml'):
    for via in ('project','tags'):
     for staged in (False,True):
      with self.subTest(kind=kind,shape=shape,via=via,staged=staged),tempfile.TemporaryDirectory() as tmp:
       r=Path(tmp);(r/'brain/notes').mkdir(parents=True);(r/'context/projects').mkdir(parents=True);(r/'execution').symlink_to(SCRIPT.parent);(r/'INDEX.md').write_text(TABLE);(r/'BOOT_INDEX.md').write_text('# Boot\n');(r/'.gitignore').write_text('.secondbrain/\n');md=r/'context/projects/sample.md';yml=r/'context/projects/sample.yaml'
       if shape!='yaml':md.write_text('# Sample\n')
       if shape!='markdown':yml.write_text('name: sample\n')
       env=dict(os.environ,SECOND_BRAIN_DIR=tmp,PATH=str(Path(sys.executable).parent)+os.pathsep+os.environ['PATH'],GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
       def git(*a):return subprocess.check_output(['git','-C',tmp,*a],env=env)
       for a in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid'],['add','.'],['commit','-qm','fixture']):git(*a)
       if shape=='deleted_yaml':yml.unlink()
       if staged:(r/'review.txt').write_text('user');git('add','review.txt')
       head=git('rev-parse','HEAD');index=git('ls-files','--stage');x=subprocess.run(['bash',str(SCRIPT),kind,'fresh','--'+via,'sample'],env=env,capture_output=True,text=True,timeout=15);self.assertEqual(x.returncode,0,x.stdout+x.stderr);self.assertNotIn('[WARN]',x.stderr);note=next((r/'brain').rglob('*.md'));self.assertIn('context/projects/sample.md',note.read_text());self.assertIn('| Sample |',(r/'INDEX.md').read_text());self.assertTrue((r/'.secondbrain/vault.fts5.db').exists())
       if md.exists():self.assertEqual(md.read_text(),'# Sample\n')
       if shape in ('yaml','both'):self.assertIn(str(note.relative_to(r)),yml.read_text())
       else:self.assertFalse(yml.exists())
       if staged:self.assertEqual(git('rev-parse','HEAD'),head);self.assertEqual(git('ls-files','--stage'),index);self.assertIn('auto-commit deferred',x.stderr)
       else:
        self.assertNotEqual(git('rev-parse','HEAD'),head);self.assertEqual(git('status','--porcelain'),b'');paths=git('show','--name-status','--format=','HEAD').decode();self.assertIn(str(note.relative_to(r)),paths)
        if shape=='deleted_yaml':self.assertIn('D\tcontext/projects/sample.yaml',paths)
        if shape=='markdown':self.assertNotIn('sample.yaml',paths)
if __name__=='__main__':unittest.main()
