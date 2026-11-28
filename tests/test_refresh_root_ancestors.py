"""Vault ancestors are part of the same bounded no-symlink path policy."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import test_refresh_project_markers as prior

EXEC=Path(__file__).resolve().parents[1]/'execution'


class RefreshRootAncestorTests(unittest.TestCase):
    def test_symlink_above_vault_refuses_single_all_and_empty_all(self):
        for empty in [False,True]:
            with self.subTest(empty=empty),tempfile.TemporaryDirectory() as tmp:
                base=Path(tmp);actual=base/'actual';actual.mkdir();helper=prior.RefreshProjectMarkerTests();vault,capsule,git=helper.fixture(actual,'CuratedMarker\r\n')
                alias=base/'alias';alias.symlink_to(actual,target_is_directory=True);lexical=alias/'vault'
                if empty:
                    import shutil
                    shutil.rmtree(vault/'context')
                before=None if empty else capsule.read_bytes();head=git('rev-parse','HEAD');index=git('ls-files','--stage')
                for option in ['demo','--all']:
                    p=subprocess.run(['bash',str(EXEC/'refresh-project.sh'),option],env=dict(os.environ,SECOND_BRAIN_DIR=str(lexical)),text=True,capture_output=True,timeout=5)
                    self.assertNotEqual(p.returncode,0,p.stderr);self.assertIn('Refresh path refused',p.stderr)
                    self.assertNotIn('nothing to refresh',p.stdout)
                    if not empty:self.assertEqual(capsule.read_bytes(),before)
                    self.assertEqual(git('rev-parse','HEAD'),head);self.assertEqual(git('ls-files','--stage'),index)

    def test_above_root_switch_during_generator_refuses_before_external_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);actual=base/'actual';actual.mkdir();helper=prior.RefreshProjectMarkerTests();vault,capsule,git=helper.fixture(actual,'CuratedMarker\r\n')
            # On generator completion, the lexical parent becomes a symlink to
            # the moved original tree. Bounded checks refuse even same target.
            before=capsule.read_bytes()
            (vault/'execution/repomap.py').write_text('from pathlib import Path\nimport sys\nb=Path(sys.argv[1]).parent\nm=b.with_name("moved");b.rename(m);b.symlink_to(m,target_is_directory=True)\nprint("# Map\\nGeneratedMarker")')
            p=subprocess.run(['bash',str(EXEC/'refresh-project.sh'),'demo'],env=dict(os.environ,SECOND_BRAIN_DIR=str(vault)),text=True,capture_output=True,timeout=5)
            self.assertNotEqual(p.returncode,0,p.stderr);self.assertEqual(capsule.read_bytes(),before)
            self.assertEqual(list(capsule.parent.glob('.refresh-capsule.*')),[])


if __name__ == '__main__':unittest.main()
