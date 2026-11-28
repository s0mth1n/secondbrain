"""Failed extraction must not become successful empty merge output."""
from pathlib import Path
import tempfile,subprocess,os,unittest,sys
DRIVER=Path(__file__).resolve().parents[1]/'execution/merge-driver-frontmatter.sh'
class MergeExtractionGuardTests(unittest.TestCase):
 def run_case(self,tool,shape,pos,exists=True,fail=True):
  with tempfile.TemporaryDirectory() as tmp:
   r=Path(tmp);inputs=[r/n for n in ('base','ours','theirs')];out=r/'output';b=r/'bin';b.mkdir()
   text='Plain body\n' if shape=='plain' else '---\ntitle: Same\n---\nBefore\n---\nAfter\n'
   for p in inputs:p.write_text(text)
   if exists:out.write_text('Keep output\n')
   # Fail only the selected actual input read, never output assembly.
   script='#!/bin/bash\nlast="${@: -1}"\n'
   if fail:
    cond='true' if shape!='body-awk' else '[[ "$1" == *"!body"* ]]'
    script+='if [[ "$last" == "$FAIL_INPUT" ]] && '+cond+'; then echo injected-read-failure >&2; exit 74; fi\n'
   script+='exec /usr/bin/'+tool+' "$@"\n';(b/tool).write_text(script);(b/tool).chmod(0o755)
   x=subprocess.run(['bash',str(DRIVER),*map(str,inputs),str(out)],env=dict(os.environ,HOME=tmp,TMPDIR=tmp,SB_MERGE_PYTHON=sys.executable,PATH=str(b)+os.pathsep+os.environ['PATH'],FAIL_INPUT=str(inputs[pos])),capture_output=True,text=True,timeout=5)
   if fail:
    self.assertEqual(x.returncode,2,x.stderr);self.assertEqual(x.stdout,'');self.assertIn('Merge input extraction failed',x.stderr);self.assertIn(str(inputs[pos]),x.stderr);self.assertIn('injected-read-failure',x.stderr)
    if exists:self.assertEqual(out.read_text(),'Keep output\n')
    else:self.assertFalse(out.exists())
   else:self.assertEqual(x.returncode,0,x.stderr);self.assertEqual(out.read_text(),text)
   self.assertTrue(all(p.read_text()==text for p in inputs));self.assertFalse(any(p.name.startswith('tmp.') for p in r.iterdir()))
 def test_cat_and_frontmatter_and_body_awk_failures_each_input(self):
  for tool,shape in (('cat','plain'),('awk','frontmatter'),('awk','body-awk')):
   for pos in range(3):
    for exists in (True,False):
     with self.subTest(tool=tool,shape=shape,pos=pos,exists=exists):self.run_case(tool,shape,pos,exists)
 def test_unfailed_wrappers_preserve_ordinary_plain_and_frontmatter(self):
  for tool,shape in (('cat','plain'),('awk','frontmatter')):
   with self.subTest(tool=tool,shape=shape):self.run_case(tool,shape,0,fail=False)
if __name__=='__main__':unittest.main()
