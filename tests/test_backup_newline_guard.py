"""Line-delimited rotation cannot safely accept newline-containing paths."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

SCRIPT=Path(os.environ.get('BACKUP_VAULT_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/backup-vault.sh')))

class BackupNewlineGuardTests(unittest.TestCase):
    def test_newline_root_or_artifact_refuses_before_any_prune(self):
        for shape in ('root','bundle','tar.gz'):
            with self.subTest(shape=shape),tempfile.TemporaryDirectory() as tmp:
                r=Path(tmp);v=r/'vault';v.mkdir();(v/'note.md').write_text('Body\n');b=r/('backup\nfolder' if shape=='root' else 'backups');b.mkdir();prior={}
                for kind in ('bundle','tar.gz'):
                    name='secondbrain-prior.'+kind
                    if shape==kind:name='secondbrain-line\nbreak.'+kind
                    p=b/name;p.write_bytes(kind.encode());os.utime(p,(1,1));prior[p]=p.read_bytes()
                (b/'secondbrain-other.bundle').write_bytes(b'OTHER')
                # A split-path fragment must never become an rm destination.
                sentinel=r/'break.tar.gz';sentinel.write_bytes(b'SENTINEL')
                x=subprocess.run(['bash',str(SCRIPT)],cwd=r,env=dict(os.environ,SECOND_BRAIN_DIR=str(v),SECOND_BRAIN_BACKUP_DIR=str(b),KEEP='1'),capture_output=True,text=True,timeout=10)
                self.assertEqual(x.returncode,2,x.stderr);self.assertIn('Rotation path contains newline',x.stderr);self.assertNotIn('Pruned',x.stdout);self.assertNotIn('Backup complete',x.stdout)
                for p,raw in prior.items():self.assertEqual(p.read_bytes(),raw)
                self.assertEqual((b/'secondbrain-other.bundle').read_bytes(),b'OTHER');self.assertEqual(sentinel.read_bytes(),b'SENTINEL');self.assertFalse(list(b.glob('.snapshot-*')))

    def test_space_and_unicode_paths_keep_normal_rotation(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp);v=r/'vault';v.mkdir();(v/'note.md').write_text('Body\n');b=r/'backup café space';b.mkdir();prior=b/'secondbrain-old space.tar.gz';prior.write_bytes(b'PRIOR');os.utime(prior,(1,1));unrelated=b/'unrelated\nfile';unrelated.write_bytes(b'OTHER')
            x=subprocess.run(['bash',str(SCRIPT)],env=dict(os.environ,SECOND_BRAIN_DIR=str(v),SECOND_BRAIN_BACKUP_DIR=str(b),KEEP='1'),capture_output=True,text=True,timeout=10)
            self.assertEqual(x.returncode,0,x.stderr);self.assertFalse(prior.exists());self.assertEqual(unrelated.read_bytes(),b'OTHER');self.assertEqual(len(list(b.glob('*.tar.gz'))),1);self.assertIn('Backup complete',x.stdout)

if __name__=='__main__':unittest.main()
