"""A rotation discovery failure must not claim retention completed."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

SCRIPT=Path(os.environ.get('BACKUP_VAULT_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/backup-vault.sh')))

class BackupRotationGuardTests(unittest.TestCase):
    def test_listing_or_filter_failure_retains_both_kinds_before_pruning(self):
        for tool in ('ls','tail'):
            with self.subTest(tool=tool),tempfile.TemporaryDirectory() as tmp:
                r=Path(tmp);v=r/'vault';v.mkdir();(v/'note.md').write_text('Body\n');b=r/'backups';b.mkdir();prior={}
                for kind in ('bundle','tar.gz'):
                    p=b/('secondbrain-prior.'+kind);p.write_bytes(kind.encode());os.utime(p,(1,1));prior[p]=p.read_bytes()
                binary=r/'bin';binary.mkdir();stub=binary/tool
                if tool=='ls':body='#!/bin/bash\necho synthetic-list-failure >&2\nexit 74\n'
                else:body='#!/bin/bash\ncat\necho synthetic-filter-failure >&2\nexit 75\n'
                stub.write_text(body);stub.chmod(0o755)
                x=subprocess.run(['bash',str(SCRIPT)],env=dict(os.environ,PATH=str(binary)+os.pathsep+os.environ['PATH'],SECOND_BRAIN_DIR=str(v),SECOND_BRAIN_BACKUP_DIR=str(b),KEEP='1'),capture_output=True,text=True,timeout=10)
                self.assertEqual(x.returncode,2,x.stderr);self.assertIn('Rotation discovery incomplete',x.stderr);self.assertNotIn('Backup complete',x.stdout)
                for p,raw in prior.items():self.assertEqual(p.read_bytes(),raw)
                self.assertEqual(len(list(b.glob('*.tar.gz'))),2);self.assertFalse(list(b.glob('.snapshot-*')))

    def test_second_kind_failure_cannot_prune_first_kind(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp);v=r/'vault';v.mkdir();(v/'note.md').write_text('Body\n');b=r/'backups';b.mkdir()
            for name in ('secondbrain-a.bundle','secondbrain-b.bundle','secondbrain-prior.tar.gz'):(b/name).write_bytes(name.encode())
            binary=r/'bin';binary.mkdir();stub=binary/'ls';stub.write_text('#!/bin/bash\nfor arg in "$@"; do if [[ "$arg" == *.tar.gz ]]; then echo synthetic-second-kind-failure >&2; exit 74; fi; done\nexec '+shutil.which('ls')+' "$@"\n');stub.chmod(0o755)
            x=subprocess.run(['bash',str(SCRIPT)],env=dict(os.environ,PATH=str(binary)+os.pathsep+os.environ['PATH'],SECOND_BRAIN_DIR=str(v),SECOND_BRAIN_BACKUP_DIR=str(b),KEEP='1'),capture_output=True,text=True,timeout=10)
            self.assertEqual(x.returncode,2,x.stderr);self.assertTrue((b/'secondbrain-a.bundle').exists());self.assertTrue((b/'secondbrain-b.bundle').exists());self.assertTrue((b/'secondbrain-prior.tar.gz').exists());self.assertNotIn('Pruned',x.stdout)

if __name__=='__main__':unittest.main()
