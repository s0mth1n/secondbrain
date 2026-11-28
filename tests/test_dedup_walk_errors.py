"""Canonical duplicate checks cannot silently skip an unreadable directory."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
EXEC=Path(__file__).resolve().parents[1]/'execution'
spec=importlib.util.spec_from_file_location('walk_dedup',EXEC/'dedup.py')
dedup=importlib.util.module_from_spec(spec);spec.loader.exec_module(dedup)

class DedupWalkErrorTests(unittest.TestCase):
    def test_unreadable_subdirectory_and_missing_root_refuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);locked=root/'brain/locked';locked.mkdir(parents=True);(locked/'entry.md').write_text('---\ntitle: Same Title\n---\nEvidence');locked.chmod(0)
            self.addCleanup(lambda: locked.chmod(0o755) if locked.exists() else None)
            for vault in [root,root/'missing']:
                with self.subTest(vault=vault):
                    with self.assertRaisesRegex(ValueError,'canonical duplicate check could not scan'):
                        dedup._fs_title_scan(str(vault),'same title')
                    r=subprocess.run([sys.executable,str(EXEC/'dedup.py'),'--vault',str(vault),'--title','Same Title'],capture_output=True,text=True,timeout=5)
                    self.assertEqual(r.returncode,1,r.stdout+r.stderr);self.assertEqual(r.stdout,'');self.assertIn('could not scan',json.loads(r.stderr)['error'])
            self.assertFalse((root/'.secondbrain').exists())

    def test_ignored_unreadable_hidden_dir_not_visited(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);hidden=root/'.hidden';hidden.mkdir();hidden.chmod(0);self.addCleanup(lambda: hidden.chmod(0o755) if hidden.exists() else None)
            (root/'plain.md').write_text('Evidence')
            self.assertEqual([r['path'] for r in dedup._fs_title_scan(tmp,'plain')],['plain.md'])

if __name__=='__main__':unittest.main()
