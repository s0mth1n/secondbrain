"""Stage INDEX bytes before replacement; refuse unsupported metadata early."""
from pathlib import Path
import os
import stat
import tempfile
import unittest
from unittest import mock
import test_ingest_index as prior

module=prior.module


class IngestAtomicIndexTests(unittest.TestCase):
    def test_success_preserves_mode_owner_group_and_complete_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'INDEX.md';path.write_bytes(b'OriginalMarker\r\n');path.chmod(0o640);before=path.stat()
            module.atomic_update(path,path.read_bytes(),b'UpdatedMarker\r\n')
            after=path.stat();self.assertEqual(path.read_bytes(),b'UpdatedMarker\r\n')
            self.assertEqual((stat.S_IMODE(after.st_mode),after.st_uid,after.st_gid),(0o640,before.st_uid,before.st_gid))
            self.assertNotEqual(after.st_ino,before.st_ino)
            self.assertEqual(list(Path(tmp).glob('.ingest-index.*')),[])

    def test_replace_fsync_and_chmod_failure_leave_original_unchanged(self):
        for method in ['replace','fsync','fchmod']:
            with self.subTest(method=method),tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/'INDEX.md';path.write_bytes(b'OriginalMarker');before=path.stat()
                with mock.patch.object(module.os,method,side_effect=OSError('FixtureFailure')):
                    with self.assertRaises(OSError):module.atomic_update(path,b'OriginalMarker',b'UpdatedMarker')
                self.assertEqual(path.read_bytes(),b'OriginalMarker');after=path.stat()
                self.assertEqual((before.st_ino,before.st_mode,before.st_mtime_ns),(after.st_ino,after.st_mode,after.st_mtime_ns))
                self.assertEqual(list(Path(tmp).glob('.ingest-index.*')),[])

    def test_concurrent_change_detected_before_replace_preserves_winner(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'INDEX.md';path.write_bytes(b'OriginalMarker');real=module.os.fsync
            def changed(fd):
                real(fd);path.write_bytes(b'WinnerMarker')
            with mock.patch.object(module.os,'fsync',side_effect=changed):
                with self.assertRaises(ValueError):module.atomic_update(path,b'OriginalMarker',b'UpdatedMarker')
            self.assertEqual(path.read_bytes(),b'WinnerMarker');self.assertEqual(list(Path(tmp).glob('.ingest-index.*')),[])

    def test_hardlinked_or_xattr_index_refuses_before_setup_and_output(self):
        for kind in ['hardlink','xattr']:
            with self.subTest(kind=kind),tempfile.TemporaryDirectory() as tmp:
                base=Path(tmp);helper=prior.IngestIndexTests();vault,repo=helper.fixture(base,b'## Active Projects\n');path=vault/'INDEX.md'
                if kind=='hardlink':os.link(path,base/'outside')
                else:
                    try:os.setxattr(path,'user.fixture',b'KeepMarker')
                    except OSError as exc:self.skipTest(str(exc))
                before=path.stat();p=helper.run_ingest(vault,repo);self.assertEqual(p.returncode,2,p.stderr)
                self.assertEqual(path.read_bytes(),b'## Active Projects\n');self.assertEqual(path.stat().st_ino,before.st_ino)
                self.assertEqual(sorted(x.name for x in vault.iterdir()),['INDEX.md']);self.assertEqual(list(repo.iterdir()),[])
                if kind=='xattr':self.assertEqual(os.getxattr(path,'user.fixture'),b'KeepMarker')


if __name__ == '__main__':unittest.main()
