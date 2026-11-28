"""Literal explicit tag strings must agree between YAML and the actual indexer."""
from pathlib import Path
import os,sqlite3,subprocess,sys,tempfile,unittest
import yaml
SCRIPT=Path(os.environ.get('NEW_NOTE_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/new-note.sh')))
class NewNoteTagGuardTests(unittest.TestCase):
 def run_case(self,tags,refuse=False):
  with tempfile.TemporaryDirectory() as tmp:
   r=Path(tmp);(r/'brain/notes').mkdir(parents=True);(r/'execution').symlink_to(SCRIPT.parent);(r/'INDEX.md').write_text('# Index\n\n| Note | Scope | Topic |\n|---|---|---|\n');(r/'BOOT_INDEX.md').write_text('# Boot\n');(r/'.gitignore').write_text('.secondbrain/\n');env=dict(os.environ,SECOND_BRAIN_DIR=tmp,PATH=str(Path(sys.executable).parent)+os.pathsep+os.environ['PATH'],GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
   def git(*a):return subprocess.check_output(['git','-C',tmp,*a],env=env)
   for a in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid'],['add','.'],['commit','-qm','fixture']):git(*a)
   before=(git('rev-parse','HEAD'),git('ls-files','--stage'),(r/'INDEX.md').read_bytes(),(r/'BOOT_INDEX.md').read_bytes())
   x=subprocess.run(['bash',str(SCRIPT),'note','fresh','--tags',tags],env=env,capture_output=True,text=True,timeout=10)
   if refuse:
    self.assertEqual(x.returncode,2,x.stdout+x.stderr);self.assertIn('tags contain unsupported control',x.stderr);self.assertEqual(x.stdout,'');self.assertFalse((r/'.secondbrain').exists());self.assertFalse(list((r/'brain').rglob('*.md')));self.assertEqual((git('rev-parse','HEAD'),git('ls-files','--stage'),(r/'INDEX.md').read_bytes(),(r/'BOOT_INDEX.md').read_bytes()),before)
   else:
    self.assertEqual(x.returncode,0,x.stdout+x.stderr);self.assertNotIn('[WARN]',x.stderr);text=(r/'brain/notes/fresh.md').read_text();actual=yaml.safe_load(text.split('---',2)[1])['tags'];expected=tags.split(',') if tags else ['note'];self.assertEqual(actual,expected)
    sys.path.insert(0,str(SCRIPT.parent))
    try:
     import indexer
     self.assertEqual(indexer.parse_tags(text.split('---',2)[1]),expected)
    finally:sys.path.pop(0)
    with sqlite3.connect(r/'.secondbrain/vault.fts5.db') as db:self.assertEqual(db.execute('select tags from vault where path=?',('brain/notes/fresh.md',)).fetchone()[0],' '.join(sorted(set(expected))))
    self.assertEqual(git('status','--porcelain'),b'')
 def test_literal_explicit_tags_and_default(self):
  for tags in ('a: b','true,123,null','[array]','a # comment','*alias','quote"tag,back\\slash',"Owner's,Café 世界",' padded ,tail','alpha,,omega','-e',''):
   with self.subTest(tags=tags):self.run_case(tags)
 def test_control_tags_refuse_before_mutation(self):
  for code in (1,7,9,10,13,31,127,0x85,0x2028,0x2029):
   with self.subTest(code=code):self.run_case('a'+chr(code)+'b',True)
if __name__=='__main__':unittest.main()
