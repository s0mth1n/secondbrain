"""Failure reading an assembly component must not truncate the destination."""
from pathlib import Path
import tempfile,subprocess,os,sys,unittest
D=Path(__file__).resolve().parents[1]/'execution/merge-driver-frontmatter.sh'
class MergeAssemblyGuardTests(unittest.TestCase):
 def run_case(self,component,exists=True,front=True,fail=True,conflict=False):
  with tempfile.TemporaryDirectory() as tmp:
   r=Path(tmp);b=r/'bin';b.mkdir();out=r/'output';text=('---\ntitle: Same\n---\n' if front else '')+'Body\n'
   for n in ('base','ours','theirs'):(r/n).write_text(text.replace('Body',n) if conflict else text)
   if exists:out.write_text('Keep output\n')
   script='#!/bin/bash\n'
   if fail:script+='if [[ "$1" == */'+component+' ]]; then printf partial-invalid; echo injected-assembly-error >&2; exit 74; fi\n'
   script+='exec /usr/bin/cat "$@"\n';(b/'cat').write_text(script);(b/'cat').chmod(0o755)
   x=subprocess.run(['bash',str(D),*[str(r/n) for n in ('base','ours','theirs')],str(out)],capture_output=True,text=True,timeout=5,env=dict(os.environ,HOME=tmp,TMPDIR=tmp,SB_MERGE_PYTHON=sys.executable,PATH=str(b)+os.pathsep+os.environ['PATH']))
   if fail:
    self.assertEqual(x.returncode,2,x.stderr);self.assertIn('output assembly failed',x.stderr);self.assertIn('injected-assembly-error',x.stderr)
    if exists:self.assertEqual(out.read_text(),'Keep output\n')
    else:self.assertFalse(out.exists())
   elif conflict:self.assertEqual(x.returncode,1,x.stderr);self.assertIn('<<<<<<<',out.read_text());self.assertIn('ours',out.read_text());self.assertIn('theirs',out.read_text())
   else:self.assertEqual(x.returncode,0,x.stderr);self.assertEqual(out.read_text(),text)
   self.assertFalse(any(p.name.startswith('tmp.') for p in r.iterdir()))
 def test_frontmatter_and_body_component_failure_preserves_or_leaves_output_absent(self):
  for component,front in [('merged_fm.yaml',True),('merged_body.md',True),('merged_body.md',False)]:
   for exists in (True,False):
    with self.subTest(component=component,front=front,exists=exists):self.run_case(component,exists,front)
 def test_passthrough_clean_and_conflict_paths(self):
  for front in (True,False):
   for conflict in (True,False):
    with self.subTest(front=front,conflict=conflict):self.run_case('',front=front,fail=False,conflict=conflict)
if __name__=='__main__':unittest.main()
