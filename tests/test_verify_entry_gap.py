"""Whitespace gaps cannot retain stale root verification entries."""
from pathlib import Path
import os,subprocess,tempfile,unittest,yaml
SCRIPT=Path(os.environ.get('VERIFY_NOTE_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/verify-note.sh')))
class VerifyEntryGapTests(unittest.TestCase):
 def test_blank_gaps_do_not_keep_old_entries(self):
  for gap in ['','\n','\n\n',' \n','\t\n']:
   for position in ['before','between','after']:
    with self.subTest(gap=repr(gap),position=position),tempfile.TemporaryDirectory() as d:
     old='  - by: human/old\n    at: old-time\n';entries=(gap if position=='before' else '')+old+(gap+old if position=='between' else '')+(gap if position=='after' else '')
     fm='metadata:\n  verified: nested-value\nverified:\n'+entries+'title: Kept\ndescription: |\n  verified: nested text\n';body='\n    code  \n\n';p=Path(d)/'brain/notes/sample.md';p.parent.mkdir(parents=True);p.write_text('---\n'+fm+'---\n'+body);e={k:v for k,v in os.environ.items() if not k.startswith('GIT_CONFIG')};e['SECOND_BRAIN_DIR']=d
     def g(*a):return subprocess.check_output(['git','-C',d,*a],env=e)
     for a in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid'],['add','.'],['commit','-qm','fixture']):g(*a)
     head=g('rev-parse','HEAD');ino=p.stat().st_ino;x=subprocess.run(['bash',str(SCRIPT),'sample','--by','human/new'],env=e,capture_output=True,timeout=3);self.assertEqual(x.returncode,0,x.stdout+x.stderr)
     raw=p.read_text();data=yaml.safe_load(raw.split('---\n')[1]);self.assertEqual(len(data['verified']),1);self.assertEqual(data['verified'][0]['by'],'human/new');self.assertEqual(data['metadata']['verified'],'nested-value');self.assertEqual(data['description'],'verified: nested text\n');self.assertEqual(data['title'],'Kept');self.assertEqual(raw.split('---\n',2)[2],body);self.assertEqual(p.stat().st_ino,ino);self.assertNotEqual(g('rev-parse','HEAD'),head);self.assertEqual(g('status','--porcelain'),b'');self.assertEqual(g('diff-tree','--no-commit-id','--name-only','-r','HEAD').strip(),b'brain/notes/sample.md')
if __name__=='__main__':unittest.main()
