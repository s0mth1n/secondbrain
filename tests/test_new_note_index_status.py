"""INDEX registration success must correspond to an inserted row."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT=Path(os.environ.get('NEW_NOTE_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/new-note.sh')))
TABLES='''# Index

| Note | Scope | Topic |
|---|---|---|

| Date | Decision | Scope | Context |
|---|---|---|---|

| Date | Lesson | Scope | Prevention |
|---|---|---|---|
'''
class NewNoteIndexStatusTests(unittest.TestCase):
    def run_case(self,kind,index,expected):
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp);(r/'brain/notes').mkdir(parents=True);(r/'execution').symlink_to(SCRIPT.parent);(r/'.gitignore').write_text('.secondbrain/\n');p=r/'INDEX.md';p.write_text(index);(r/'BOOT_INDEX.md').write_text('# Boot\n');original=p.stat();env=dict(os.environ,SECOND_BRAIN_DIR=tmp,PATH=str(Path(sys.executable).parent)+os.pathsep+os.environ['PATH'],GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
            for args in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid'],['add','.'],['commit','-qm','fixture']):subprocess.run(['git','-C',tmp,*args],env=env,check=True,capture_output=True)
            x=subprocess.run(['bash',str(SCRIPT),kind,'fresh','--title','Fresh Concept'],env=env,capture_output=True,text=True,timeout=15);self.assertEqual(x.returncode,0,x.stdout+x.stderr);self.assertEqual(len(list((r/'brain').rglob('*.md'))),1);self.assertEqual(subprocess.check_output(['git','-C',tmp,'status','--porcelain']),b'')
            if expected=='insert':self.assertIn('[OK] Registered',x.stdout);self.assertNotIn('[WARN]',x.stderr);self.assertIn('|Fresh Concept]]',p.read_text())
            else:
                self.assertNotIn('[OK] Registered',x.stdout);self.assertEqual(p.read_text(),index);self.assertEqual(p.stat().st_mtime_ns,original.st_mtime_ns)
                if expected=='warn':self.assertIn('[WARN] Canonical note saved, but INDEX.md registration skipped: no compatible table',x.stderr)
                else:self.assertIn('[INFO] No automatic INDEX.md table is configured',x.stderr);self.assertNotIn('[WARN]',x.stderr)

    def test_missing_mismatched_and_malformed_table_warn_without_false_success(self):
        for kind in ('note','decision','lesson'):
            for text in ('# Index\nNo table\n','| Wrong | Header |\n|---|---|\n',TABLES.replace('|---','| bad')):
                with self.subTest(kind=kind,text=text):self.run_case(kind,text,'warn')

    def test_supported_tables_insert_and_other_types_report_not_configured(self):
        for kind in ('note','decision','lesson','reference','idea'):
            with self.subTest(kind=kind):self.run_case(kind,TABLES,'info' if kind in ('reference','idea') else 'insert')

if __name__=='__main__':unittest.main()
