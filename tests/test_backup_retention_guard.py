"""Retention configuration must not erase all backup artifacts."""
from pathlib import Path
import os
import subprocess
import tarfile
import tempfile
import unittest

SCRIPT=Path(os.environ.get('BACKUP_VAULT_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/backup-vault.sh')))

class BackupRetentionGuardTests(unittest.TestCase):
    def test_invalid_keep_refuses_before_artifact_changes(self):
        for keep in ('0','000','-1','garbage','1+1','1;bad',' 1','1 ','1.0','9223372036854775807','1000000000000000000'):
            for present in (False,True):
                with self.subTest(keep=keep,present=present),tempfile.TemporaryDirectory() as tmp:
                    r=Path(tmp);vault=r/'vault';vault.mkdir();(vault/'note.md').write_text('Body\n');backups=r/'backups'
                    if present:
                        backups.mkdir();(backups/'secondbrain-prior.tar.gz').write_bytes(b'PRIOR');(backups/'secondbrain-prior.bundle').write_bytes(b'BUNDLE')
                    before={p.name:p.read_bytes() for p in backups.iterdir()} if present else None
                    x=subprocess.run(['bash',str(SCRIPT)],env=dict(os.environ,SECOND_BRAIN_DIR=str(vault),SECOND_BRAIN_BACKUP_DIR=str(backups),KEEP=keep),capture_output=True,text=True,timeout=5)
                    self.assertEqual(x.returncode,2,x.stderr);self.assertEqual(x.stdout,'');self.assertIn('KEEP must be a positive decimal integer',x.stderr)
                    if present:self.assertEqual({p.name:p.read_bytes() for p in backups.iterdir()},before)
                    else:self.assertFalse(backups.exists())

    def test_positive_decimal_rotation_and_restorable_new_archive(self):
        for keep in ('1','0001','08','999999999999999999'):
            with self.subTest(keep=keep),tempfile.TemporaryDirectory() as tmp:
                r=Path(tmp);vault=r/'vault';vault.mkdir();(vault/'note.md').write_bytes(b'Body\n');backups=r/'backups';backups.mkdir();prior=backups/'secondbrain-prior.tar.gz';prior.write_bytes(b'PRIOR');os.utime(prior,(1,1))
                x=subprocess.run(['bash',str(SCRIPT)],env=dict(os.environ,SECOND_BRAIN_DIR=str(vault),SECOND_BRAIN_BACKUP_DIR=str(backups),KEEP=keep),capture_output=True,text=True,timeout=10)
                self.assertEqual(x.returncode,0,x.stderr);new=[p for p in backups.glob('*.tar.gz') if p!=prior];self.assertEqual(len(new),1)
                with tarfile.open(new[0]) as archive:self.assertEqual(archive.extractfile('./note.md').read(),b'Body\n')
                self.assertEqual(prior.exists(),int(keep)>1);self.assertFalse(list(backups.glob('.snapshot-*')))
                self.assertIn('Snapshots retained: '+str(int(keep)),x.stdout)

if __name__=='__main__':unittest.main()
