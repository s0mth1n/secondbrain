"""Generation-time capsule edits are not silently absorbed into refresh writes."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import test_refresh_project_markers as prior

EXEC=Path(__file__).resolve().parents[1]/'execution'


class RefreshGenerationGuardTests(unittest.TestCase):
    def test_generator_time_edit_refuses_preserves_winner_git_and_retry_defers(self):
        for change in ['append','replace','delete']:
            with self.subTest(change=change),tempfile.TemporaryDirectory() as tmp:
                base=Path(tmp);helper=prior.RefreshProjectMarkerTests();vault,capsule,git=helper.fixture(base,'CuratedMarker\r\n')
                head=git('rev-parse','HEAD');index=git('ls-files','--stage');original=capsule.read_bytes()
                changes={'append':'p.write_bytes(p.read_bytes()+b"ConcurrentMarker\\r\\n")','replace':'p.write_bytes(b"ConcurrentReplacement\\r\\n")','delete':'p.unlink()'}
                generator='from pathlib import Path\nimport sys\np=Path(__file__).parents[1]/"context/projects/demo.md"\n'+changes[change]+'\nprint("# Map\\nGeneratedMarker")'
                (vault/'execution/repomap.py').write_text(generator)
                p=helper.refresh(vault);self.assertNotEqual(p.returncode,0,p.stderr)
                self.assertIn('capsule changed during generation',p.stderr)
                self.assertEqual(git('rev-parse','HEAD'),head);self.assertEqual(git('ls-files','--stage'),index)
                if change=='delete':self.assertFalse(capsule.exists())
                else:
                    expected=original+b'ConcurrentMarker\r\n' if change=='append' else b'ConcurrentReplacement\r\n'
                    self.assertEqual(capsule.read_bytes(),expected)
                self.assertEqual(list(capsule.parent.glob('.refresh-capsule.*')),[])
                if change=='append':
                    (vault/'execution/repomap.py').write_text('print("# Map\\nRetryMarker")')
                    p=helper.refresh(vault);self.assertEqual(p.returncode,0,p.stderr);self.assertIn('auto-commit deferred',p.stderr)
                    self.assertEqual(git('rev-parse','HEAD'),head);self.assertIn(b'ConcurrentMarker',capsule.read_bytes())

    def test_all_generation_change_refuses_only_affected_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);helper=prior.RefreshProjectMarkerTests();vault,capsule,git=helper.fixture(base,'CuratedMarker\n')
            valid_repo=base/'valid';valid_repo.mkdir();valid=vault/'context/projects/valid.md';valid.write_text('**Path**: `'+str(valid_repo)+'`\n')
            (vault/'execution/repomap.py').write_text('from pathlib import Path\nimport sys\nif Path(sys.argv[1]).name=="demo":\n p=Path(__file__).parents[1]/"context/projects/demo.md";p.write_bytes(p.read_bytes()+b"ConcurrentMarker\\n")\nprint("# Map\\nGeneratedMarker")')
            git('add','.');git('commit','-m','fixture');original=capsule.read_bytes()
            p=subprocess.run(['bash',str(EXEC/'refresh-project.sh'),'--all'],env=dict(os.environ,SECOND_BRAIN_DIR=str(vault)),text=True,capture_output=True,timeout=5)
            self.assertNotEqual(p.returncode,0,p.stderr);self.assertEqual(capsule.read_bytes(),original+b'ConcurrentMarker\n')
            self.assertIn(b'GeneratedMarker',valid.read_bytes());self.assertNotIn('committed: demo.md',p.stdout)
            self.assertEqual(git('show','--pretty=','--name-only','HEAD').strip(),'context/projects/valid.md')


if __name__ == '__main__':unittest.main()
