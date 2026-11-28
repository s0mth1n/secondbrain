"""Literal title identity in new-note YAML, heading and index row."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest
import yaml

SCRIPT=Path(os.environ.get('NEW_NOTE_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/new-note.sh')))
INDEX='''# Index

| Note | Scope | Topic |
|---|---|---|

| Date | Decision | Scope | Context |
|---|---|---|---|

| Date | Lesson | Scope | Prevention |
|---|---|---|---|
'''

class NewNoteTitleGuardTests(unittest.TestCase):
    def run_case(self,kind,title,slug='fresh'):
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp);(r/'brain/notes').mkdir(parents=True);(r/'execution').symlink_to(SCRIPT.parent);(r/'.gitignore').write_text('.secondbrain/\n');(r/'INDEX.md').write_text(INDEX);(r/'BOOT_INDEX.md').write_text('# Boot\n')
            env=dict(os.environ,SECOND_BRAIN_DIR=tmp,PATH=str(Path(sys.executable).parent)+os.pathsep+os.environ['PATH'],GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
            for args in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid'],['add','.'],['commit','-qm','fixture']):subprocess.run(['git','-C',tmp,*args],env=env,check=True,capture_output=True)
            head=subprocess.check_output(['git','-C',tmp,'rev-parse','HEAD'])
            cmd=['bash',str(SCRIPT),kind,slug,*(['--title',title] if title is not None else [])]
            x=subprocess.run(cmd,env=env,capture_output=True,text=True,timeout=15)
            self.assertEqual(x.returncode,0,x.stdout+x.stderr);self.assertNotIn('Warning updating INDEX',x.stderr);self.assertNotIn('[WARN]',x.stderr)
            notes=list((r/'brain').rglob('*.md'));self.assertEqual(len(notes),1);text=notes[0].read_text();data=yaml.safe_load(text.split('---',2)[1]);literal=title if title is not None else 'Ordinary Slug';self.assertEqual(data['title'],literal);self.assertIn('\n# '+literal+'\n',text);self.assertEqual(data['verified'],[])
            if kind in ('note','lesson','decision'):
                index=(r/'INDEX.md').read_text();self.assertIn('|'+literal+']]',index)
            self.assertNotEqual(subprocess.check_output(['git','-C',tmp,'rev-parse','HEAD']),head);self.assertEqual(subprocess.check_output(['git','-C',tmp,'status','--porcelain']),b'')
            before=notes[0].read_bytes();again=subprocess.run(cmd,env=env,capture_output=True,text=True,timeout=15);self.assertNotEqual(again.returncode,0);self.assertEqual(notes[0].read_bytes(),before)

    def test_quotes_backslashes_and_replacement_metacharacters(self):
        for kind in ('note','lesson','decision','reference','idea'):
            for title in ('Release "Phoenix"',r'Windows C:\Tools',r'Literal \alarm',r'Group \1 and \g<1>', 'Trailing\\', 'Both "quote" and \\path'):
                with self.subTest(kind=kind,title=title):self.run_case(kind,title)

    def test_ordinary_apostrophe_unicode_and_default_title(self):
        for title in ('Ordinary title',"Owner's note",'Café 世界',None):
            with self.subTest(title=title):self.run_case('note',title,'ordinary-slug')

if __name__=='__main__':unittest.main()
