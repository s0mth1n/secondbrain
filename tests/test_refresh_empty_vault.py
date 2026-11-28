"""Missing project directories are an --all no-op, unsafe shapes are not."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import test_refresh_project_markers as prior

EXEC=Path(__file__).resolve().parents[1]/'execution'


class RefreshEmptyVaultTests(unittest.TestCase):
    def test_missing_context_or_projects_all_noop_single_clear_error(self):
        for relative in ['context','context/projects']:
            with self.subTest(relative=relative),tempfile.TemporaryDirectory() as tmp:
                helper=prior.RefreshProjectMarkerTests();vault,capsule,git=helper.fixture(Path(tmp),'CuratedMarker\n');shutil.rmtree(vault/relative)
                head=git('rev-parse','HEAD');index=git('ls-files','--stage');before=set(vault.rglob('*'))
                env=dict(os.environ,SECOND_BRAIN_DIR=str(vault))
                for arg in ['--all','demo']:
                    p=subprocess.run(['bash',str(EXEC/'refresh-project.sh'),arg],env=env,text=True,capture_output=True,timeout=5)
                    if arg=='--all':self.assertEqual(p.returncode,0,p.stderr);self.assertIn('nothing to refresh',p.stdout)
                    else:self.assertNotEqual(p.returncode,0);self.assertIn('directory is missing',p.stderr)
                    self.assertEqual(set(vault.rglob('*')),before);self.assertEqual(git('rev-parse','HEAD'),head);self.assertEqual(git('ls-files','--stage'),index)

    def test_symlink_dangling_file_or_fifo_not_confused_with_missing_all(self):
        for relative in ['context','context/projects']:
            for kind in ['symlink','dangling','file','fifo']:
                with self.subTest(relative=relative,kind=kind),tempfile.TemporaryDirectory() as tmp:
                    base=Path(tmp);helper=prior.RefreshProjectMarkerTests();vault,capsule,git=helper.fixture(base,'CuratedMarker\n');path=vault/relative;shutil.rmtree(path)
                    outside=base/'outside';outside.mkdir()
                    if kind=='symlink':path.symlink_to(outside,target_is_directory=True)
                    elif kind=='dangling':path.symlink_to(base/'missing',target_is_directory=True)
                    elif kind=='file':path.write_bytes(b'AuthoredMarker')
                    else:os.mkfifo(path)
                    p=subprocess.run(['bash',str(EXEC/'refresh-project.sh'),'--all'],env=dict(os.environ,SECOND_BRAIN_DIR=str(vault)),text=True,capture_output=True,timeout=5)
                    self.assertNotEqual(p.returncode,0);self.assertNotIn('nothing to refresh',p.stdout)
                    self.assertEqual(list(outside.iterdir()),[]);self.assertFalse((base/'missing').exists())


if __name__ == '__main__':unittest.main()
