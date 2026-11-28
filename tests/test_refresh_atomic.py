"""Refresh stage failures must not truncate authored capsule bytes."""
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock
import test_refresh_project_markers as prior

EXEC=Path(__file__).resolve().parents[1]/'execution'
spec=importlib.util.spec_from_file_location('refresh_write',EXEC/'refresh_write.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


class RefreshAtomicTests(unittest.TestCase):
    def test_stage_failure_leaves_original_unchanged_and_cleans_temp(self):
        for operation in ['fsync','replace','fchmod']:
            with self.subTest(operation=operation),tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/'capsule.md';path.write_bytes(b'AuthoredMarker\r\n');raw,info=module.snapshot(path)
                with mock.patch.object(module.os,operation,side_effect=OSError('FixtureFailure')):
                    with self.assertRaises(OSError):module.write_capsule(path,b'UpdatedMarker',raw,info)
                after=path.stat();self.assertEqual(path.read_bytes(),raw)
                self.assertEqual((after.st_ino,after.st_mode,after.st_mtime_ns),(info.st_ino,info.st_mode,info.st_mtime_ns))
                self.assertEqual(list(Path(tmp).glob('.refresh-capsule.*')),[])

    def test_actual_refresh_preserves_mode_curated_bytes_and_idempotent_inode(self):
        with tempfile.TemporaryDirectory() as tmp:
            helper=prior.RefreshProjectMarkerTests();vault,capsule,git=helper.fixture(Path(tmp),'\r\nCuratedBefore\r\n'+prior.BEGIN+'\r\nOldMap\r\n'+prior.END+'\r\nCuratedAfter\r\n');capsule.chmod(0o640)
            before=capsule.stat();p=helper.refresh(vault);self.assertEqual(p.returncode,0,p.stderr)
            after=capsule.stat();self.assertEqual(after.st_mode & 0o777,0o640);self.assertEqual((after.st_uid,after.st_gid),(before.st_uid,before.st_gid))
            self.assertNotEqual(after.st_ino,before.st_ino);self.assertTrue(capsule.read_bytes().endswith(b'CuratedAfter\r\n'))
            p=helper.refresh(vault);self.assertEqual(p.returncode,0,p.stderr);self.assertEqual(capsule.stat().st_ino,after.st_ino)
            self.assertEqual(list(capsule.parent.glob('.refresh-capsule.*')),[])

    def test_actual_metadata_or_shape_refusals_preserve_head_index_and_victim(self):
        for kind in ['hardlink','xattr','symlink','dangling','fifo','directory']:
            with self.subTest(kind=kind),tempfile.TemporaryDirectory() as tmp:
                helper=prior.RefreshProjectMarkerTests();base=Path(tmp);vault,capsule,git=helper.fixture(base,'CuratedMarker\r\n')
                victim=base/'outside';victim.write_bytes(capsule.read_bytes());raw=capsule.read_bytes()
                if kind=='hardlink':os.link(capsule,base/'linked')
                elif kind=='xattr':os.setxattr(capsule,'user.fixture',b'KeepMarker')
                else:
                    capsule.unlink()
                    if kind=='symlink':capsule.symlink_to(victim)
                    elif kind=='dangling':capsule.symlink_to(base/'missing')
                    elif kind=='fifo':os.mkfifo(capsule)
                    else:capsule.mkdir()
                head=git('rev-parse','HEAD');index=git('ls-files','--stage');p=helper.refresh(vault)
                self.assertNotEqual(p.returncode,0,p.stderr);self.assertEqual(git('rev-parse','HEAD'),head);self.assertEqual(git('ls-files','--stage'),index)
                self.assertEqual(victim.read_bytes(),raw);self.assertFalse((base/'missing').exists());self.assertEqual(list(capsule.parent.glob('.refresh-capsule.*')),[])
                if kind in ['hardlink','xattr']:self.assertEqual(capsule.read_bytes(),raw)

    def test_detected_concurrent_edit_preserves_winner(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'capsule.md';path.write_bytes(b'OriginalMarker');raw,info=module.snapshot(path);real=module.os.fsync
            def changed(fd):real(fd);path.write_bytes(b'WinnerMarker')
            with mock.patch.object(module.os,'fsync',side_effect=changed):
                with self.assertRaises(ValueError):module.write_capsule(path,b'UpdatedMarker',raw,info)
            self.assertEqual(path.read_bytes(),b'WinnerMarker');self.assertEqual(list(Path(tmp).glob('.refresh-capsule.*')),[])

    def test_all_refused_hardlink_not_committed_valid_project_continues(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);helper=prior.RefreshProjectMarkerTests();vault,capsule,git=helper.fixture(base,'CuratedMarker\n');os.link(capsule,base/'outside')
            repo=base/'valid';repo.mkdir();valid=vault/'context/projects/valid.md';valid.write_text('**Path**: `'+str(repo)+'`\n')
            git('add','.');git('commit','-m','valid fixture');before=capsule.read_bytes()
            p=subprocess.run(['bash',str(EXEC/'refresh-project.sh'),'--all'],env=dict(os.environ,SECOND_BRAIN_DIR=str(vault)),text=True,capture_output=True,timeout=5)
            self.assertNotEqual(p.returncode,0);self.assertEqual(capsule.read_bytes(),before);self.assertIn(b'NewMapMarker',valid.read_bytes());self.assertNotIn('committed: demo.md',p.stdout)
            self.assertEqual(git('show','--pretty=','--name-only','HEAD').strip(),'context/projects/valid.md')


if __name__ == '__main__':unittest.main()
