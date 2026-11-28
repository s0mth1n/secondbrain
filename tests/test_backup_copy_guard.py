"""Configured copy failure cannot become a completed, rotated backup."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

SCRIPT=Path(os.environ.get('BACKUP_VAULT_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/backup-vault.sh')))

class BackupCopyGuardTests(unittest.TestCase):
    def test_local_copy_failure_preserves_old_and_completed_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp);v=r/'vault';v.mkdir();(v/'note.md').write_bytes(b'Body\n');b=r/'backups';b.mkdir();prior=b/'secondbrain-prior.tar.gz';prior.write_bytes(b'PRIOR');os.utime(prior,(1,1));remote=r/'not-directory';remote.write_bytes(b'REMOTE')
            x=subprocess.run(['bash',str(SCRIPT)],env=dict(os.environ,SECOND_BRAIN_DIR=str(v),SECOND_BRAIN_BACKUP_DIR=str(b),SECOND_BRAIN_BACKUP_REMOTE=str(remote),KEEP='1'),capture_output=True,text=True,timeout=10)
            self.assertEqual(x.returncode,2,x.stderr);self.assertNotIn('Backup complete',x.stdout);self.assertIn('rotation skipped',x.stderr);self.assertEqual(prior.read_bytes(),b'PRIOR');self.assertEqual(remote.read_bytes(),b'REMOTE');self.assertEqual(len(list(b.glob('*.tar.gz'))),2);self.assertFalse(list(b.glob('.snapshot-*')))

    def test_scp_failure_skips_rotation_and_retains_local_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp);v=r/'vault';v.mkdir();(v/'note.md').write_bytes(b'Body\n');b=r/'backups';b.mkdir();prior=b/'secondbrain-prior.tar.gz';prior.write_bytes(b'PRIOR');os.utime(prior,(1,1));binary=r/'bin';binary.mkdir();scp=binary/'scp';scp.write_text('#!/bin/bash\necho synthetic-scp-failure >&2\nexit 73\n');scp.chmod(0o755)
            x=subprocess.run(['bash',str(SCRIPT)],env=dict(os.environ,PATH=str(binary)+os.pathsep+os.environ['PATH'],SECOND_BRAIN_DIR=str(v),SECOND_BRAIN_BACKUP_DIR=str(b),SECOND_BRAIN_BACKUP_REMOTE='example.invalid:archive',KEEP='1'),capture_output=True,text=True,timeout=10)
            self.assertEqual(x.returncode,2,x.stderr);self.assertNotIn('Backup complete',x.stdout);self.assertIn('synthetic-scp-failure',x.stderr);self.assertEqual(prior.read_bytes(),b'PRIOR');self.assertEqual(len(list(b.glob('*.tar.gz'))),2);self.assertFalse(list(b.glob('.snapshot-*')))

    def test_non_git_local_copy_succeeds_with_only_tarball(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp);v=r/'vault';v.mkdir();(v/'note.md').write_bytes(b'Body\n');b=r/'backups';b.mkdir();prior=b/'secondbrain-prior.tar.gz';prior.write_bytes(b'PRIOR');os.utime(prior,(1,1));remote=r/'remote'
            x=subprocess.run(['bash',str(SCRIPT)],env=dict(os.environ,SECOND_BRAIN_DIR=str(v),SECOND_BRAIN_BACKUP_DIR=str(b),SECOND_BRAIN_BACKUP_REMOTE=str(remote),KEEP='1'),capture_output=True,text=True,timeout=10)
            self.assertEqual(x.returncode,0,x.stderr);self.assertIn('Copied off-box',x.stdout);self.assertIn('Backup complete',x.stdout);self.assertFalse(prior.exists());archives=list(b.glob('*.tar.gz'));self.assertEqual(len(archives),1);self.assertEqual((remote/archives[0].name).read_bytes(),archives[0].read_bytes());self.assertEqual(len(list(remote.iterdir())),1)

if __name__=='__main__':unittest.main()
