"""Project overview ambiguity refuses before a new canonical note is written."""
from pathlib import Path
import os,subprocess,tempfile,unittest
E=Path(__file__).resolve().parents[1]/'execution'
class OverviewAmbiguityTests(unittest.TestCase):
 def run_case(self,count,tag=False,newline=False):
  with tempfile.TemporaryDirectory() as tmp:
   r=Path(tmp);n=r/'brain/notes';n.mkdir(parents=True);pr=r/'context/projects';pr.mkdir(parents=True);(r/'execution').symlink_to(E,target_is_directory=True);(r/'.gitignore').write_text('.secondbrain/\n');(r/'INDEX.md').write_text('# Index\n\n| Note | Scope | Topic |\n|---|---|---|\n');(r/'BOOT_INDEX.md').write_text('# Boot Index\n');(pr/'sample.yaml').write_text('name: Sample\nfiles:\n  notes: []\n')
   for i in range(count):(n/('sample-overview-new\nline.md' if newline else 'sample-overview-'+str(i).zfill(5)+'x'*80+'.md')).write_text('---\ntitle: Overview\n---\nBody\n')
   env=dict(os.environ,SECOND_BRAIN_DIR=tmp,PATH=str(Path(os.sys.executable).parent)+os.pathsep+os.environ['PATH'],GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
   for args in (['init','-q'],['config','user.name','Test'],['config','user.email','test@example.invalid'],['add','.'],['commit','-qm','fixture']):subprocess.run(['git','-C',tmp,*args],check=True,capture_output=True)
   def snap():return ({str(p.relative_to(r)):p.read_bytes() for d in (r/'brain',r/'context') for p in d.rglob('*') if p.is_file()},(r/'INDEX.md').read_bytes(),(r/'BOOT_INDEX.md').read_bytes(),subprocess.check_output(['git','-C',tmp,'rev-parse','HEAD']),subprocess.check_output(['git','-C',tmp,'status','--porcelain']))
   before=snap();p=subprocess.run(['bash',str(E/'new-note.sh'),'note','fresh','--tags' if tag else '--project','sample'],env=env,capture_output=True,text=True,timeout=15)
   if count>1 or newline:
    self.assertEqual(p.returncode,2,p.stdout+p.stderr);self.assertEqual(p.stdout,'');self.assertIn('overview match is ambiguous or includes a newline',p.stderr);self.assertEqual(snap(),before);self.assertFalse((n/'fresh.md').exists());self.assertFalse((r/'.secondbrain/vault.fts5.db').exists())
   else:
    self.assertEqual(p.returncode,0,p.stdout+p.stderr);self.assertNotIn('[WARN]',p.stderr);text=(n/'fresh.md').read_text();self.assertIn('context/projects/sample.md',text);self.assertEqual('Central Overview' in text,count==1);self.assertNotEqual(snap()[3],before[3]);self.assertEqual(snap()[4],b'')
    if count==1:self.assertIn('sample-overview-00000',text)
 def test_small_large_tag_and_newline_refusal(self):
  for count,tag,nl in ((2,False,False),(2000,False,False),(2,True,False),(1,False,True)):
   with self.subTest(count=count,tag=tag,newline=nl):self.run_case(count,tag,nl)
 def test_zero_and_unique_overview_project_and_tag(self):
  for count,tag in ((0,False),(1,False),(0,True),(1,True)):
   with self.subTest(count=count,tag=tag):self.run_case(count,tag)
if __name__=='__main__':unittest.main()
