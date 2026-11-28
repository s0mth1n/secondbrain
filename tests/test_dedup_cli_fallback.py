"""The duplicate-check CLI must use canonical fallback when no index exists."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
EXEC=Path(__file__).resolve().parents[1]/'execution'

class DedupCliFallbackTests(unittest.TestCase):
    def run_cli(self,root,title):
        return subprocess.run([sys.executable,str(EXEC/'dedup.py'),'--vault',str(root),'--title',title],capture_output=True,text=True)

    def test_no_index_same_title_and_plain_basename_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=root/'brain';d.mkdir()
            (d/'entry.md').write_text('---\ntitle: Quartz Title\n---\nEvidence')
            (d/'Plain Name.md').write_text('Plain note')
            for title,path in [('quartz title','brain/entry.md'),('Plain Name','brain/Plain Name.md')]:
                r=self.run_cli(root,title);self.assertEqual(r.returncode,0,r.stderr)
                self.assertEqual(json.loads(r.stdout),{'hard':[{'path':path,'title':'Quartz Title' if 'entry' in path else 'Plain Name','reason':'same-title'}],'similar':[]})
            r=self.run_cli(root,'Different Heading');self.assertEqual(json.loads(r.stdout),{'hard':[],'similar':[]})
            self.assertFalse((root/'.secondbrain').exists())

    def test_indexed_cli_control_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=root/'brain';d.mkdir();(d/'entry.md').write_text('---\ntitle: Quartz Title\n---\nEvidence')
            subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
            db=root/'.secondbrain/vault.fts5.db';before=db.read_bytes()
            r=self.run_cli(root,'Quartz Title');self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(json.loads(r.stdout)['hard'][0]['path'],'brain/entry.md');self.assertEqual(db.read_bytes(),before)

if __name__=='__main__':unittest.main()
