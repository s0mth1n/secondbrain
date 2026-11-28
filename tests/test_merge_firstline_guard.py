"""First-line read failure cannot silently classify a metadata file as plain."""
from pathlib import Path
import tempfile,subprocess,os,sys,unittest
D=Path(__file__).resolve().parents[1]/'execution/merge-driver-frontmatter.sh'
class MergeFirstLineGuardTests(unittest.TestCase):
 def run_case(self,position,existing=True,shape='fm',fail=True):
  with tempfile.TemporaryDirectory() as tmp:
   r=Path(tmp);b=r/'bin';b.mkdir();paths=[r/n for n in ('base','ours','theirs')];out=r/'output';count=r/'calls'
   script='#!/bin/bash\necho call >> "$CALLS"\n'
   if fail:script+='if [[ "${@: -1}" == "$FAIL_INPUT" ]]; then echo injected-firstline-error >&2; exit 74; fi\n'
   script+='exec /usr/bin/head "$@"\n';(b/'head').write_text(script);(b/'head').chmod(0o755)
   text={'fm':'---\ntitle: Same\ntags:\n- keep\n---\nBody\n','plain':'Plain\n---\nTail\n','empty':'','long':'x'*200000+'\nTail\n','crlf':'---\r\ntitle: Same\r\n---\r\nBody\r\n'}[shape]
   for p in paths:p.write_bytes(text.encode())
   if existing:out.write_text('Keep output\n')
   x=subprocess.run(['bash',str(D),*map(str,paths),str(out)],capture_output=True,text=True,env=dict(os.environ,HOME=tmp,TMPDIR=tmp,SB_MERGE_PYTHON=sys.executable,PATH=str(b)+os.pathsep+os.environ['PATH'],CALLS=str(count),FAIL_INPUT=str(paths[position])),timeout=5)
   if fail:
    self.assertEqual(x.returncode,2,x.stderr);self.assertIn('first-line read failed',x.stderr);self.assertIn('injected-firstline-error',x.stderr);self.assertFalse((r/'.secondbrain').exists())
    if existing:self.assertEqual(out.read_text(),'Keep output\n')
    else:self.assertFalse(out.exists())
   else:self.assertEqual(x.returncode,0,x.stderr);self.assertEqual(out.read_bytes(),text.encode());self.assertEqual(len(count.read_text().splitlines()),3)
   self.assertEqual([p.read_bytes() for p in paths],[text.encode()]*3)
 def test_failed_head_each_input_preserves_or_leaves_output_absent(self):
  for pos in range(3):
   for exists in (True,False):
    with self.subTest(pos=pos,exists=exists):self.run_case(pos,exists)
 def test_only_three_reads_and_ordinary_content_unchanged(self):
  for shape in ('fm','plain','empty','long','crlf'):
   with self.subTest(shape=shape):self.run_case(0,shape=shape,fail=False)
if __name__=='__main__':unittest.main()
