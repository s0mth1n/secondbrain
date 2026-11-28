"""Ignored and hidden-index capsule work must not enter automatic commits."""
from pathlib import Path
import tempfile
import unittest
import test_refresh_project_markers as prior


class RefreshHiddenWorkTests(unittest.TestCase):
    def test_assume_unchanged_and_skip_worktree_capsules_defer_preserving_flags(self):
        for flag in ['--assume-unchanged','--skip-worktree']:
            with self.subTest(flag=flag),tempfile.TemporaryDirectory() as tmp:
                helper=prior.RefreshProjectMarkerTests();vault,capsule,git=helper.fixture(Path(tmp),'CuratedMarker\r\n')
                git('update-index',flag,'context/projects/demo.md')
                capsule.write_bytes(capsule.read_bytes()+b'HiddenAuthoredMarker\r\n')
                head=git('rev-parse','HEAD');index=git('ls-files','--stage');flags=git('ls-files','-v')
                p=helper.refresh(vault);self.assertEqual(p.returncode,0,p.stderr)
                self.assertIn('restrictive Git flags',p.stderr)
                self.assertEqual(git('rev-parse','HEAD'),head);self.assertEqual(git('ls-files','--stage'),index);self.assertEqual(git('ls-files','-v'),flags)
                self.assertIn(b'HiddenAuthoredMarker\r\n',capsule.read_bytes());self.assertIn(b'NewMapMarker',capsule.read_bytes())

    def test_ignored_untracked_capsule_refresh_defers_without_staging_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            helper=prior.RefreshProjectMarkerTests();vault,capsule,git=helper.fixture(Path(tmp),'CuratedMarker\n')
            git('rm','--cached','context/projects/demo.md');(vault/'.gitignore').write_text('context/projects/demo.md\n');git('add','.gitignore');git('commit','-m','ignore capsule fixture')
            head=git('rev-parse','HEAD');index=git('ls-files','--stage')
            p=helper.refresh(vault);self.assertEqual(p.returncode,0,p.stderr)
            self.assertIn('auto-commit deferred',p.stderr);self.assertNotIn('Git staging failed',p.stderr)
            self.assertEqual(git('rev-parse','HEAD'),head);self.assertEqual(git('ls-files','--stage'),index);self.assertIn(b'NewMapMarker',capsule.read_bytes())


if __name__ == '__main__':unittest.main()
