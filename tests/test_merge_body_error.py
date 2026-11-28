"""Body merge errors are not conflict results to publish."""
from pathlib import Path
import os,subprocess,tempfile,unittest,sys
D=Path(__file__).resolve().parents[1]/'execution/merge-driver-frontmatter.sh'
class MergeBodyErrorTests(unittest.TestCase):
 def run_case(self,shape,exists=True,status=255):
  with tempfile.TemporaryDirectory() as tmp:
   r=Path(tmp);paths=[r/n for n in ('base','ours','theirs')];out=r/'output'
   texts=[b'Plain\x00'+n.encode()+b'\n' for n in ('base','ours','theirs')] if shape=='binary' else [b'A\nB\nC\n']*3
   for p,text in zip(paths,texts):p.write_bytes(text)
   if exists:out.write_bytes(b'Keep output\n')
   env=dict(os.environ,HOME=tmp,TMPDIR=tmp,SB_MERGE_PYTHON=sys.executable)
   if shape=='injected':
    b=r/'bin';b.mkdir();p=b/'git';p.write_text('#!/bin/sh\nif [ "$1" = merge-file ]; then echo partial-invalid; echo injected-merge-error >&2; exit '+str(status)+'; fi\nexec /usr/bin/git "$@"\n');p.chmod(0o755);env['PATH']=str(b)+os.pathsep+os.environ['PATH']
   x=subprocess.run(['bash',str(D),*map(str,paths),str(out)],capture_output=True,text=True,timeout=5,env=env)
   if shape in ('binary','injected'):
    self.assertEqual(x.returncode,2,x.stderr);self.assertIn('Body merge did not complete',x.stderr);self.assertIn('Cannot merge binary files' if shape=='binary' else 'injected-merge-error',x.stderr)
    if exists:self.assertEqual(out.read_bytes(),b'Keep output\n')
    else:self.assertFalse(out.exists())
   else:self.assertEqual(x.returncode,0,x.stderr);self.assertEqual(out.read_bytes(),texts[0])
   self.assertEqual([p.read_bytes() for p in paths],texts);self.assertFalse(any(p.name.startswith('tmp.') for p in r.iterdir()))
 def test_real_binary_error_and_injected_command_errors_preserve_output(self):
  for shape,status in [('binary',255),('injected',128),('injected',255)]:
   for exists in (True,False):
    with self.subTest(shape=shape,status=status,exists=exists):self.run_case(shape,exists,status)
 def test_clean_merge_still_writes_output(self):self.run_case('clean')
 def test_two_body_conflicts_still_publish_markers_and_return_one(self):
  with tempfile.TemporaryDirectory() as tmp:
   r=Path(tmp);base='A\n'+'keep\n'*12+'Z\n';ours=base.replace('A','OursA').replace('Z','OursZ');theirs=base.replace('A','TheirsA').replace('Z','TheirsZ')
   for name,text in [('base',base),('ours',ours),('theirs',theirs)]: (r/name).write_text(text)
   raw=subprocess.run(['git','merge-file','-p',*[str(r/n) for n in ('ours','base','theirs')]],capture_output=True);self.assertEqual(raw.returncode,2)
   x=subprocess.run(['bash',str(D),*[str(r/n) for n in ('base','ours','theirs','output')]],capture_output=True,text=True,env=dict(os.environ,HOME=tmp,SB_MERGE_PYTHON=sys.executable),timeout=5);self.assertEqual(x.returncode,1,x.stderr);text=(r/'output').read_text();self.assertEqual(text.count('<<<<<<<'),2);self.assertIn('OursZ',text);self.assertIn('TheirsZ',text)
if __name__=='__main__':unittest.main()
