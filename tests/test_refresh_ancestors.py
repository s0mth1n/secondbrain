"""Refuse preexisting symlink capsule ancestors before outside-vault writes."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import test_refresh_project_markers as prior

EXEC=Path(__file__).resolve().parents[1]/'execution'


class RefreshAncestorTests(unittest.TestCase):
    def run_refresh(self,vault,argument):
        return subprocess.run(['bash',str(EXEC/'refresh-project.sh'),argument],env=dict(os.environ,SECOND_BRAIN_DIR=str(vault)),text=True,capture_output=True,timeout=5)

    def test_preexisting_context_or_projects_symlink_refuses_all_entrypoints(self):
        for ancestor in ['context','context/projects']:
            for mode in ['demo','--all','repo-path']:
                with self.subTest(ancestor=ancestor,mode=mode),tempfile.TemporaryDirectory() as tmp:
                    base=Path(tmp);helper=prior.RefreshProjectMarkerTests();vault,capsule,git=helper.fixture(base,'CuratedMarker\r\n')
                    outside=base/'outside';source=vault/ancestor;source.rename(outside);source.symlink_to(outside,target_is_directory=True)
                    external=outside/'projects/demo.md' if ancestor=='context' else outside/'demo.md'
                    before=external.read_bytes();info=external.stat();head=git('rev-parse','HEAD');index=git('ls-files','--stage')
                    # Generator sentinel proves refusal precedes generation.
                    (vault/'execution/repomap.py').write_text('raise RuntimeError("GeneratorShouldNotRun")')
                    argument=str(base/'demo') if mode=='repo-path' else mode
                    p=self.run_refresh(vault,argument);self.assertNotEqual(p.returncode,0,p.stderr)
                    self.assertIn('Refresh path refused',p.stderr);self.assertNotIn('GeneratorShouldNotRun',p.stderr)
                    self.assertEqual(external.read_bytes(),before);self.assertEqual(external.stat().st_ino,info.st_ino);self.assertEqual(external.stat().st_mtime_ns,info.st_mtime_ns)
                    self.assertEqual(git('rev-parse','HEAD'),head);self.assertEqual(git('ls-files','--stage'),index)
                    self.assertEqual(list(outside.rglob('.refresh-capsule.*')),[])

    def test_vault_root_symlink_refuses(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);helper=prior.RefreshProjectMarkerTests();vault,capsule,git=helper.fixture(base,'CuratedMarker\n');alias=base/'alias';alias.symlink_to(vault,target_is_directory=True)
            before=capsule.read_bytes();p=self.run_refresh(alias,'demo');self.assertNotEqual(p.returncode,0,p.stderr);self.assertEqual(capsule.read_bytes(),before)

    def test_nested_or_parent_escape_name_refuses_before_external_lookup(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);helper=prior.RefreshProjectMarkerTests();vault,capsule,git=helper.fixture(base,'CuratedMarker\n')
            outside=vault/'context/outside.md';outside.write_bytes(capsule.read_bytes());before=outside.read_bytes()
            for argument in ['../outside','nested/demo']:
                with self.subTest(argument=argument):
                    p=self.run_refresh(vault,argument);self.assertNotEqual(p.returncode,0);self.assertIn('direct Markdown child',p.stderr);self.assertEqual(outside.read_bytes(),before)

    def test_projects_changed_during_generator_refuses_before_external_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);helper=prior.RefreshProjectMarkerTests();vault,capsule,git=helper.fixture(base,'CuratedMarker\r\n')
            outside=base/'outside';outside.mkdir();external=outside/'demo.md';external.write_bytes(capsule.read_bytes());before=external.read_bytes();head=git('rev-parse','HEAD');index=git('ls-files','--stage')
            (vault/'execution/repomap.py').write_text('from pathlib import Path\nimport sys\nb=Path(sys.argv[1]).parent;v=b/"vault/context/projects"\nv.rename(v.with_name("saved-projects"));v.symlink_to(b/"outside",target_is_directory=True)\nprint("# Map\\nGeneratedMarker")')
            p=self.run_refresh(vault,'demo');self.assertNotEqual(p.returncode,0,p.stderr)
            self.assertEqual(external.read_bytes(),before);self.assertEqual(git('rev-parse','HEAD'),head);self.assertEqual(git('ls-files','--stage'),index)
            self.assertEqual(list(outside.glob('.refresh-capsule.*')),[])


if __name__ == '__main__':unittest.main()
