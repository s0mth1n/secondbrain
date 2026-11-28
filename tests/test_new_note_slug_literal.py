"""Safe filename tokens must not become echo options during slug/title processing."""
from pathlib import Path
import datetime
import os
import subprocess
import sys
import tempfile
import unittest
import yaml
SCRIPT=Path(os.environ.get('NEW_NOTE_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/new-note.sh')))
TABLE='# Index\n\n| Note | Scope | Topic |\n|---|---|---|\n\n| Date | Decision | Scope | Context |\n|---|---|---|---|\n\n| Date | Lesson | Scope | Prevention |\n|---|---|---|---|\n'
class NewNoteSlugLiteralTests(unittest.TestCase):
 def test_optionlike_tokens_and_date_stripped_fallback_titles(self):
  for kind in ('note','lesson','decision','reference','idea'):
   for slug in ('-n','-e','-E','-ne','-En','2026-01-01--n','ordinary-slug'):
    for explicit in (False,True):
     with self.subTest(kind=kind,slug=slug,explicit=explicit),tempfile.TemporaryDirectory() as tmp:
      r=Path(tmp);(r/'brain/notes').mkdir(parents=True);(r/'execution').symlink_to(SCRIPT.parent);(r/'INDEX.md').write_text(TABLE);(r/'BOOT_INDEX.md').write_text('# Boot\n');(r/'.gitignore').write_text('.secondbrain/\n');env=dict(os.environ,SECOND_BRAIN_DIR=tmp,PATH=str(Path(sys.executable).parent)+os.pathsep+os.environ['PATH'],GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
      def git(*a):return subprocess.check_output(['git','-C',tmp,*a],env=env)
      for a in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid'],['add','.'],['commit','-qm','fixture']):git(*a)
      cmd=['bash',str(SCRIPT),kind,slug,*(['--title','Literal title'] if explicit else [])];x=subprocess.run(cmd,env=env,capture_output=True,text=True,timeout=15);self.assertEqual(x.returncode,0,x.stdout+x.stderr);self.assertNotIn('[WARN]',x.stderr);note=next((r/'brain').rglob('*.md'));clean=slug.removeprefix('2026-01-01-');stem=(datetime.date.today().isoformat()+'-' if kind in ('lesson','decision','idea') else '')+clean;self.assertEqual(note.stem,stem);data=yaml.safe_load(note.read_text().split('---',2)[1]);expected='Literal title' if explicit else clean.replace('-',' ').strip().title();self.assertEqual(data['title'],expected);self.assertEqual(data['wiki_key'],clean);self.assertIn('\n# '+expected+'\n',note.read_text());self.assertIn('- [['+stem+']]: '+expected+'\n',(r/'BOOT_INDEX.md').read_text());self.assertEqual(git('status','--porcelain'),b'');before=note.read_bytes();head=git('rev-parse','HEAD');again=subprocess.run(cmd,env=env,capture_output=True,text=True,timeout=15);self.assertEqual(again.returncode,1,again.stdout+again.stderr);self.assertIn('Already exists',again.stderr);self.assertEqual(note.read_bytes(),before);self.assertEqual(git('rev-parse','HEAD'),head)
if __name__=='__main__':unittest.main()
