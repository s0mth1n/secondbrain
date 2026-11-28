"""Do not silently commit authored capsule worktree edits while refreshing."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import test_refresh_project_markers as prior

EXEC=Path(__file__).resolve().parents[1]/'execution'


class RefreshDirtyDeferTests(unittest.TestCase):
    def test_dirty_or_untracked_capsule_updates_without_staging_or_commit(self):
        for kind in ['dirty','untracked']:
            with self.subTest(kind=kind),tempfile.TemporaryDirectory() as tmp:
                helper=prior.RefreshProjectMarkerTests();vault,capsule,git=helper.fixture(Path(tmp),'CuratedMarker\r\n')
                if kind=='dirty':capsule.write_bytes(capsule.read_bytes()+b'AuthoredUserMarker\r\n')
                else:git('rm','--cached','context/projects/demo.md');git('commit','-m','untrack fixture')
                before=capsule.read_bytes();head=git('rev-parse','HEAD');index=git('ls-files','--stage')
                for _ in range(2):
                    p=helper.refresh(vault);self.assertEqual(p.returncode,0,p.stderr)
                    self.assertIn('capsule had preexisting worktree changes',p.stderr)
                    self.assertEqual(git('rev-parse','HEAD'),head);self.assertEqual(git('ls-files','--stage'),index)
                    self.assertTrue(capsule.read_bytes().startswith(before));self.assertIn(b'NewMapMarker',capsule.read_bytes())

    def test_all_dirty_capsule_not_committed_clean_valid_project_continues(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);helper=prior.RefreshProjectMarkerTests();vault,capsule,git=helper.fixture(base,'CuratedMarker\n')
            repo=base/'valid';repo.mkdir();valid=vault/'context/projects/valid.md';valid.write_text('**Path**: `'+str(repo)+'`\n');git('add','.');git('commit','-m','valid fixture')
            original=subprocess.check_output(['git','-C',str(vault),'show','HEAD:context/projects/demo.md'])
            capsule.write_bytes(capsule.read_bytes()+b'UserDirtyMarker\n')
            p=subprocess.run(['bash',str(EXEC/'refresh-project.sh'),'--all'],env=dict(os.environ,SECOND_BRAIN_DIR=str(vault)),text=True,capture_output=True,timeout=5)
            self.assertEqual(p.returncode,0,p.stderr);self.assertIn('capsule had preexisting worktree changes',p.stderr)
            self.assertIn(b'NewMapMarker',capsule.read_bytes());self.assertIn(b'UserDirtyMarker',capsule.read_bytes())
            self.assertEqual(subprocess.check_output(['git','-C',str(vault),'show','HEAD:context/projects/demo.md']),original)
            self.assertEqual(git('show','--pretty=','--name-only','HEAD').strip(),'context/projects/valid.md')
            self.assertEqual(git('diff','--cached','--name-only'),'')


if __name__ == '__main__':unittest.main()
