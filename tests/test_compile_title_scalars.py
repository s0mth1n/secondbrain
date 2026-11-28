"""Compiler preserves complete JSON-quoted title identity from new-note."""
from pathlib import Path
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
EXEC=Path(os.environ.get('COMPILE_EXEC',str(Path(__file__).resolve().parents[1]/'execution')))
spec=importlib.util.spec_from_file_location('compile_title_scalars',EXEC/'compile-index.py');compiler=importlib.util.module_from_spec(spec);spec.loader.exec_module(compiler)
class CompileTitleScalarTests(unittest.TestCase):
 def test_complete_json_string_titles_decode_and_legacy_fallback_stays(self):
  for title in ('Release "Phoenix"',r'Windows C:\Tools','Trailing\\','"quoted"',"Owner's note",'Café 世界',' padded ',r'Literal \1 and \g<1>','Quartz\u2028truth_state: superseded','Quartz\n- [[ghost]]: Forged'):
   with self.subTest(title=title),tempfile.TemporaryDirectory() as tmp:
    r=Path(tmp);(r/'brain/notes').mkdir(parents=True);raw='---\ntitle: '+json.dumps(title,ensure_ascii=False)+'\ntype: Concept\ntruth_state: current\n---\nBody\n';p=r/'brain/notes/fresh.md';p.write_text(raw)
    self.assertEqual(compiler.parse_frontmatter_metadata(raw,'brain/notes/fresh.md'),(title,'concept','current',[]));before=p.read_bytes();catalog=compiler.compile_boot_index(tmp);display=title.replace('\u2028',' ').replace('\n',' ')
    self.assertIn('- [[fresh]]: '+display.rstrip()+'\n',catalog);self.assertEqual(len([s for s in catalog.splitlines() if s.startswith('- [[')]),1);self.assertEqual(p.read_bytes(),before);self.assertFalse((r/'BOOT_INDEX.md').exists())
  for value in ('Plain title',"'Single quoted'","'Owner''s legacy'",'"Invalid \\q"','"Title" # comment','"unclosed', '123', '""', '   '):
   with self.subTest(legacy=value):
    raw='---\ntitle: '+value+'\n---\nBody';expected=value.strip().strip('"\'');expected=expected if expected.strip() else 'fresh';self.assertEqual(compiler.parse_frontmatter_metadata(raw,'brain/notes/fresh.md')[0],expected)
 def test_real_new_note_boot_catalog_titles_all_types(self):
  table='# Index\n\n| Note | Scope | Topic |\n|---|---|---|\n\n| Date | Decision | Scope | Context |\n|---|---|---|---|\n\n| Date | Lesson | Scope | Prevention |\n|---|---|---|---|\n'
  for kind in ('note','lesson','decision','reference','idea'):
   for title in ('Release "Phoenix"',r'Windows C:\Tools','Trailing\\'):
    with self.subTest(kind=kind,title=title),tempfile.TemporaryDirectory() as tmp:
     r=Path(tmp);(r/'brain/notes').mkdir(parents=True);(r/'execution').symlink_to(EXEC);(r/'INDEX.md').write_text(table);(r/'BOOT_INDEX.md').write_text('# Boot\n');(r/'.gitignore').write_text('.secondbrain/\n');env=dict(os.environ,SECOND_BRAIN_DIR=tmp,PATH=str(Path(sys.executable).parent)+os.pathsep+os.environ['PATH'],GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
     def git(*a):return subprocess.check_output(['git','-C',tmp,*a],env=env)
     for a in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid'],['add','.'],['commit','-qm','fixture']):git(*a)
     x=subprocess.run(['bash',str(EXEC/'new-note.sh'),kind,'fresh','--title',title],env=env,capture_output=True,text=True,timeout=15);self.assertEqual(x.returncode,0,x.stdout+x.stderr);self.assertNotIn('[WARN]',x.stderr);note=next((r/'brain').rglob('*.md'));self.assertIn('- [['+note.stem+']]: '+title+'\n',(r/'BOOT_INDEX.md').read_text());self.assertEqual(git('status','--porcelain'),b'')
if __name__=='__main__':unittest.main()
