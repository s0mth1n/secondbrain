"""Control-bearing titles must refuse before any canonical note/index mutation."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest
import yaml
SCRIPT=Path(os.environ.get('NEW_NOTE_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/new-note.sh')))
class NewNoteTitleControlsTests(unittest.TestCase):
    def run_case(self,title,refuse,kind='note'):
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp);(r/'brain/notes').mkdir(parents=True);(r/'execution').symlink_to(SCRIPT.parent);(r/'INDEX.md').write_text('# Index\n\n| Note | Scope | Topic |\n|---|---|---|\n');(r/'BOOT_INDEX.md').write_text('# Boot\n');(r/'.gitignore').write_text('.secondbrain/\n');env=dict(os.environ,SECOND_BRAIN_DIR=tmp,PATH=str(Path(sys.executable).parent)+os.pathsep+os.environ['PATH'],GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
            def git(*a):return subprocess.check_output(['git','-C',tmp,*a],env=env)
            for a in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid'],['add','.'],['commit','-qm','fixture']):git(*a)
            before=(git('rev-parse','HEAD'),git('ls-files','--stage'),git('status','--porcelain'),(r/'INDEX.md').read_bytes(),(r/'BOOT_INDEX.md').read_bytes())
            x=subprocess.run(['bash',str(SCRIPT),kind,'fresh','--title',title],env=env,capture_output=True,text=True,timeout=10)
            if refuse:
                self.assertEqual(x.returncode,2,x.stdout+x.stderr);self.assertIn('unsupported control or line-separator',x.stderr);self.assertEqual(x.stdout,'');self.assertFalse(list((r/'brain').rglob('*.md')));self.assertFalse((r/'.secondbrain').exists());self.assertEqual((git('rev-parse','HEAD'),git('ls-files','--stage'),git('status','--porcelain'),(r/'INDEX.md').read_bytes(),(r/'BOOT_INDEX.md').read_bytes()),before)
            else:
                self.assertEqual(x.returncode,0,x.stdout+x.stderr);note=next((r/'brain').rglob('*.md'));data=yaml.safe_load(note.read_text().split('---',2)[1]);self.assertEqual(data['title'],title);self.assertEqual(git('status','--porcelain'),b'')
    def test_controls_and_unicode_line_separators_refuse(self):
        for code in (*range(1,32),127,0x85,0x2028,0x2029):
            with self.subTest(code=code):self.run_case('Before'+chr(code)+'After',True)
        for kind in ('decision','lesson','reference','idea'):
            with self.subTest(kind=kind):self.run_case('Line\nbreak',True,kind)
    def test_ordinary_quotes_backslashes_unicode_and_padding_remain_literal(self):
        for title in ('Ordinary', 'Quote " and \\path', 'Café 世界', ' padded ', 'Literal \\n \\t', 'A [b] c'):
            with self.subTest(title=title):self.run_case(title,False)
if __name__=='__main__':unittest.main()
