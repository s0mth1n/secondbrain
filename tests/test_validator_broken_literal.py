"""Broken option-looking targets retain their names and summary failure."""
from pathlib import Path
import json,os,subprocess,tempfile,unittest
SCRIPT=Path(__file__).resolve().parents[1]/'execution/validate-wikilinks.sh'
class ValidatorBrokenLiteralTests(unittest.TestCase):
 def test_absent_and_present_option_targets(self):
  targets=['-n','-ne','-e','-E','-nE','-en','--help','--','-','ordinary']
  for target in targets:
   with self.subTest(target=target),tempfile.TemporaryDirectory() as d:
    b=Path(d)/'brain';b.mkdir();p=b/'source.md';p.write_text('[['+target+']]\n');raw=p.read_bytes();e=dict(os.environ,SECOND_BRAIN_DIR=d)
    def run(fmt):return subprocess.run(['bash',str(SCRIPT),str(b),fmt],env=e,capture_output=True,text=True,timeout=5)
    x=run('--summary');self.assertEqual(x.returncode,1,x.stdout+x.stderr);self.assertIn('Broken links:      1',x.stdout);self.assertIn('--- Broken Links ---\n'+target+'\n',x.stdout);self.assertNotIn('All wikilinks valid',x.stdout)
    x=run('--json');self.assertEqual(x.returncode,0,x.stderr);self.assertEqual(json.loads(x.stdout),{'broken_links':[target],'table_links':[],'alias_mismatches':[]});self.assertEqual(p.read_bytes(),raw)
    (b/(target+'.md')).write_text('# Found\n')
    # Resolver repair now permits the existing literal note.
    rejected=False
    x=run('--summary');self.assertEqual(x.returncode,1 if rejected else 0,x.stdout+x.stderr);self.assertIn('Broken links:      '+('1' if rejected else '0'),x.stdout)
    x=run('--json');self.assertEqual(x.returncode,0,x.stderr);self.assertEqual(json.loads(x.stdout)['broken_links'],[target] if rejected else [])
if __name__=='__main__':unittest.main()
