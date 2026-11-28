"""Root comments do not retain stale verification entries on restamp."""
from pathlib import Path
import os,subprocess,tempfile,unittest,yaml
SCRIPT=Path(__file__).resolve().parents[1]/'execution/verify-note.sh'
class VerifyEntryCommentTests(unittest.TestCase):
 def test_root_comments_preserved_and_old_entries_replaced(self):
  for comment in ['# Plain\n','# verified: not a key\n','#\n# More\n','# Unicode café\n']:
   for position in ['before','between','after']:
    with self.subTest(comment=comment,position=position),tempfile.TemporaryDirectory() as d:
     old='  - by: human/old\n    at: old-time\n';entries=(comment if position=='before' else '')+old+(comment+old if position=='between' else '')+(comment if position=='after' else '')
     fm='verified:\n'+entries+'title: Kept\nmetadata:\n  verified: nested\ndescription: |\n  # Literal comment\n';body='\n    code  \n\n';p=Path(d)/'brain/notes/sample.md';p.parent.mkdir(parents=True);p.write_text('---\n'+fm+'---\n'+body);e={k:v for k,v in os.environ.items() if not k.startswith('GIT_CONFIG')};e['SECOND_BRAIN_DIR']=d
     def g(*a):return subprocess.check_output(['git','-C',d,*a],env=e)
     for a in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid'],['add','.'],['commit','-qm','fixture']):g(*a)
     x=subprocess.run(['bash',str(SCRIPT),'sample','--by','human/new'],env=e,capture_output=True,timeout=3);self.assertEqual(x.returncode,0,x.stderr);raw=p.read_text();fm2=raw.split('---\n')[1];data=yaml.safe_load(fm2);self.assertEqual(len(data['verified']),1);self.assertEqual(data['verified'][0]['by'],'human/new');self.assertEqual(data['title'],'Kept');self.assertEqual(data['metadata']['verified'],'nested');self.assertEqual(data['description'],'# Literal comment\n');self.assertIn(comment,fm2);self.assertEqual(raw.split('---\n',2)[2],body);self.assertEqual(g('status','--porcelain'),b'')
if __name__=='__main__':unittest.main()
