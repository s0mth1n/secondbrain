"""Filename text must not become echo options before title generation."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
import yaml

SCRIPT=Path(os.environ.get('FIX_FRONTMATTER_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/fix-frontmatter.sh')))

class FrontmatterEchoTitleTests(unittest.TestCase):
    def test_echo_option_names_keep_literal_input_before_existing_title_rules(self):
        for stem,expected in [('-e','E'),('-n','N'),('-E','E'),('-ne','Ne'),('-en','En'),('-nEe','NEe')]:
            with self.subTest(stem=stem),tempfile.TemporaryDirectory() as tmp:
                note=Path(tmp)/(stem+'.md');note.write_bytes(b'Body\n')
                x=subprocess.run(['bash',str(SCRIPT),str(note),'--dry-run'],capture_output=True,text=True,timeout=5)
                self.assertEqual(x.returncode,0,x.stderr);self.assertEqual(note.read_bytes(),b'Body\n')
                x=subprocess.run(['bash',str(SCRIPT),str(note)],capture_output=True,text=True,timeout=5)
                self.assertEqual(x.returncode,0,x.stderr);raw=note.read_text();self.assertEqual(yaml.safe_load(raw.split('---',2)[1])['title'],expected);self.assertTrue(raw.endswith('---\n\nBody\n'))
                before=note.read_bytes();x=subprocess.run(['bash',str(SCRIPT),str(note)],capture_output=True,text=True,timeout=5);self.assertEqual(x.returncode,0,x.stderr);self.assertEqual(note.read_bytes(),before)

    def test_nonoption_date_quote_backslash_unicode_controls(self):
        for stem,expected in [('ordinary-note','Ordinary Note'),('-hello','Hello'),('2026-11-28-note','Note'),('say-"hi"','Say "hi"'),(r'path-\alpha',r'Path \alpha'),('café-你好','Café 你好')]:
            with self.subTest(stem=stem),tempfile.TemporaryDirectory() as tmp:
                note=Path(tmp)/(stem+'.md');note.write_bytes(b'Body\n');x=subprocess.run(['bash',str(SCRIPT),str(note)],capture_output=True,text=True,timeout=5)
                self.assertEqual(x.returncode,0,x.stderr);raw=note.read_text();self.assertEqual(yaml.safe_load(raw.split('---',2)[1])['title'],expected);self.assertTrue(raw.endswith('---\n\nBody\n'))

if __name__=='__main__':unittest.main()
