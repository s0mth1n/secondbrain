"""Source fallback ambiguity must not add an edge to an arbitrary note."""
from pathlib import Path
import os,subprocess,tempfile,unittest
E=Path(__file__).resolve().parents[1]/'execution'
class EdgeSourceAmbiguityTests(unittest.TestCase):
 def run_case(self,count,explicit=False,relative=False,newline=False):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);notes=root/'brain/notes';notes.mkdir(parents=True);(root/'execution').symlink_to(E,target_is_directory=True);(root/'.gitignore').write_text('.secondbrain/\n')
   for args in (['init','-q'],['config','user.name','Test'],['config','user.email','test@example.invalid']):subprocess.run(['git','-C',tmp,*args],check=True,capture_output=True)
   paths=[notes/('candidate-new\nline.md' if newline else 'candidate-'+str(i).zfill(5)+'x'*80+'.md') for i in range(count)]
   dest=notes/'destination.md'
   for p in [*paths,dest]:p.write_text('---\ntitle: '+p.stem.replace('\n',' ')+'\nlinks: []\n---\nBody\n')
   env=dict(os.environ,SECOND_BRAIN_DIR=tmp,PATH=str(Path(os.sys.executable).parent)+os.pathsep+os.environ['PATH'],GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
   subprocess.run(['git','-C',tmp,'add','.'],check=True,capture_output=True);subprocess.run(['git','-C',tmp,'commit','-qm','fixture'],check=True,capture_output=True)
   def snap():return ({p.name:p.read_bytes() for p in [*paths,dest]},subprocess.check_output(['git','-C',tmp,'rev-parse','HEAD']),subprocess.check_output(['git','-C',tmp,'status','--porcelain']))
   before=snap();target=str(paths[0].relative_to(root) if relative else paths[0]) if explicit else 'candidate'
   p=subprocess.run(['bash',str(E/'add-edge.sh'),target,'references','destination'],env=env,capture_output=True,text=True,timeout=12)
   if not explicit and (count>1 or newline):
    self.assertEqual(p.returncode,2,p.stdout+p.stderr);self.assertEqual(p.stdout,'');self.assertIn('ambiguous or includes a newline',p.stderr);self.assertIn('exact note path',p.stderr);self.assertEqual(snap(),before);self.assertFalse((root/'.secondbrain').exists())
   else:
    self.assertEqual(p.returncode,0,p.stdout+p.stderr);self.assertNotIn('[WARN]',p.stderr);self.assertIn('target: "brain/notes/destination.md"',paths[0].read_text());self.assertNotEqual(snap()[1],before[1]);self.assertEqual(snap()[0][dest.name],before[0][dest.name]);self.assertEqual(snap()[2],b'')
    for other in paths[1:]:self.assertEqual(other.read_bytes(),before[0][other.name])
 def test_small_large_and_newline_refusal(self):
  for count,nl in ((2,False),(2000,False),(1,True)):
   with self.subTest(count=count,newline=nl):self.run_case(count,newline=nl)
 def test_unique_and_exact_absolute_relative_and_newline(self):
  for count,explicit,relative,nl in ((1,False,False,False),(2,True,False,False),(2,True,True,False),(1,True,False,True)):
   with self.subTest(count=count,explicit=explicit,relative=relative,newline=nl):self.run_case(count,explicit,relative,nl)
if __name__=='__main__':unittest.main()
