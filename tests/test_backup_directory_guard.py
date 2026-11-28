"""A matching directory must never supply child basenames to rotation rm."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

SCRIPT=Path(os.environ.get('BACKUP_VAULT_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/backup-vault.sh')))

class BackupDirectoryGuardTests(unittest.TestCase):
    def test_directory_and_directory_symlink_refuse_before_pruning(self):
        for kind in ('bundle','tar.gz'):
            for symlink in (False,True):
                with self.subTest(kind=kind,symlink=symlink),tempfile.TemporaryDirectory() as tmp:
                    r=Path(tmp);v=r/'vault';v.mkdir();(v/'note.md').write_text('Body\n');b=r/'backups';b.mkdir();actual=r/'actual' if symlink else b/('secondbrain-odd.'+kind);actual.mkdir()
                    for name,mtime in [('aa',2),('zz',1)]:p=actual/name;p.write_bytes(b'INSIDE');os.utime(p,(mtime,mtime))
                    if symlink:(b/('secondbrain-odd.'+kind)).symlink_to(actual,target_is_directory=True)
                    prior=b/'secondbrain-prior.bundle';prior.write_bytes(b'PRIOR');os.utime(prior,(1,1));sentinel=r/'zz';sentinel.write_bytes(b'SENTINEL')
                    x=subprocess.run(['bash',str(SCRIPT)],cwd=r,env=dict(os.environ,SECOND_BRAIN_DIR=str(v),SECOND_BRAIN_BACKUP_DIR=str(b),KEEP='1'),capture_output=True,text=True,timeout=10)
                    self.assertEqual(x.returncode,2,x.stderr);self.assertIn('Rotation artifact is a directory',x.stderr);self.assertNotIn('Pruned',x.stdout);self.assertNotIn('Backup complete',x.stdout);self.assertEqual(sentinel.read_bytes(),b'SENTINEL');self.assertEqual(prior.read_bytes(),b'PRIOR');self.assertEqual((actual/'zz').read_bytes(),b'INSIDE');self.assertFalse(list(b.glob('.snapshot-*')))

    def test_unrelated_directory_does_not_block_normal_rotation(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp);v=r/'vault';v.mkdir();(v/'note.md').write_text('Body\n');b=r/'backups';b.mkdir();unrelated=b/'other.bundle';unrelated.mkdir();(unrelated/'keep').write_bytes(b'OTHER');prior=b/'secondbrain-prior.tar.gz';prior.write_bytes(b'PRIOR');os.utime(prior,(1,1))
            x=subprocess.run(['bash',str(SCRIPT)],env=dict(os.environ,SECOND_BRAIN_DIR=str(v),SECOND_BRAIN_BACKUP_DIR=str(b),KEEP='1'),capture_output=True,text=True,timeout=10)
            self.assertEqual(x.returncode,0,x.stderr);self.assertFalse(prior.exists());self.assertEqual((unrelated/'keep').read_bytes(),b'OTHER');self.assertIn('Backup complete',x.stdout)

if __name__=='__main__':unittest.main()
