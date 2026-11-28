"""Simple wikilink output treats dash-prefixed targets literally."""
from pathlib import Path
import os,subprocess,tempfile,unittest
SCRIPT=Path(os.environ.get('EXTRACT_WIKILINK_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/extract-wikilinks.sh')))
class ExtractorSimpleLiteralTests(unittest.TestCase):
 def test_literal_targets_and_aliases_in_file_and_directory(self):
  targets=['ordinary','-n','-e','-E','-ne','-en','--','100%done','space target','café']
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'note.md';p.write_text('\n'.join('[['+x+']]' for x in targets)+'\n[[-n|alias]] [[-e#heading]]\n```\n[[-E]]\n```\n');raw=p.read_bytes();expected=('\n'.join(targets+['-n','-e'])+'\n').encode()
   for target in [str(p),d]:
    for fmt in ['simple','--simple',None]:
     args=['bash',str(SCRIPT),target]+([] if fmt is None else [fmt]);x=subprocess.run(args,capture_output=True,timeout=3);self.assertEqual(x.returncode,0,x.stderr);self.assertEqual(x.stdout,expected);self.assertEqual(x.stderr,b'');self.assertEqual(p.read_bytes(),raw)
if __name__=='__main__':unittest.main()
