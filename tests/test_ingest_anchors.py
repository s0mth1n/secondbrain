"""Ingest anchors never replace authored paths or follow symlink ancestors."""
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest
import test_ingest_index as prior

EXEC=Path(__file__).resolve().parents[1]/'execution'


class IngestAnchorTests(unittest.TestCase):
    def test_existing_leaf_paths_preserved_without_reading_or_following(self):
        for leaf in ['.agents/rules/secondbrain.md','.hermes.md']:
            for kind in ['file','directory','symlink','dangling','fifo']:
                with self.subTest(leaf=leaf,kind=kind),tempfile.TemporaryDirectory() as tmp:
                    helper=prior.IngestIndexTests();base=Path(tmp);vault,repo=helper.fixture(base,b'## Active Projects\n');helper.generator(vault)
                    anchor=repo/leaf;anchor.parent.mkdir(parents=True,exist_ok=True)
                    victim=base/'victim';victim.write_bytes(b'VictimMarker\r\n')
                    if kind=='file':anchor.write_bytes(b'AuthoredMarker\r\n')
                    elif kind=='directory':anchor.mkdir()
                    elif kind=='symlink':anchor.symlink_to(victim)
                    elif kind=='dangling':anchor.symlink_to(base/'missing')
                    else:os.mkfifo(anchor)
                    before=anchor.lstat();value=anchor.read_bytes() if kind=='file' else os.readlink(anchor) if anchor.is_symlink() else None
                    p=helper.run_ingest(vault,repo);self.assertEqual(p.returncode,0,p.stderr)
                    after=anchor.lstat()
                    self.assertEqual((before.st_mode,before.st_ino,before.st_mtime_ns),(after.st_mode,after.st_ino,after.st_mtime_ns))
                    self.assertEqual(anchor.read_bytes() if kind=='file' else os.readlink(anchor) if anchor.is_symlink() else None,value)
                    self.assertEqual(victim.read_bytes(),b'VictimMarker\r\n');self.assertFalse((base/'missing').exists())
                    self.assertIn('Preserved existing anchor path',p.stdout)

    def test_symlink_or_non_directory_ancestor_refuses_before_setup(self):
        for rel in ['.agents','.agents/rules']:
            for kind in ['symlink','dangling','file','fifo']:
                with self.subTest(rel=rel,kind=kind),tempfile.TemporaryDirectory() as tmp:
                    base=Path(tmp);helper=prior.IngestIndexTests();vault,repo=helper.fixture(base,b'## Active Projects\n')
                    outside=base/'outside';outside.mkdir();path=repo/rel;path.parent.mkdir(parents=True,exist_ok=True)
                    if kind=='symlink':path.symlink_to(outside,target_is_directory=True)
                    elif kind=='dangling':path.symlink_to(base/'missing',target_is_directory=True)
                    elif kind=='file':path.write_bytes(b'AuthoredMarker')
                    else:os.mkfifo(path)
                    p=helper.run_ingest(vault,repo);self.assertEqual(p.returncode,2,p.stderr)
                    self.assertEqual(sorted(x.name for x in vault.iterdir()),['INDEX.md'])
                    self.assertEqual(list(outside.iterdir()),[]);self.assertFalse((base/'missing').exists())

    def test_fresh_anchors_private_and_actual_markdown_capsule_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            helper=prior.IngestIndexTests();vault,repo=helper.fixture(Path(tmp),b'## Active Projects\n');helper.generator(vault)
            p=helper.run_ingest(vault,repo);self.assertEqual(p.returncode,0,p.stderr)
            for name in ['.agents/rules/secondbrain.md','.hermes.md']:
                target=repo/name;self.assertEqual(target.stat().st_mode & 0o777,0o600)
                self.assertIn('context/projects/demo.md',target.read_text());self.assertNotIn('context/projects/demo.yaml',target.read_text())

    def test_existing_leaf_appearing_after_preflight_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            helper=prior.IngestIndexTests();vault,repo=helper.fixture(Path(tmp),b'## Active Projects\n')
            helper.generator(vault,'import sys\nfrom pathlib import Path\nr=Path(sys.argv[1]);(r/".hermes.md").write_bytes(b"RaceWinner")\nprint("MapMarker")')
            p=helper.run_ingest(vault,repo);self.assertEqual(p.returncode,0,p.stderr)
            self.assertEqual((repo/'.hermes.md').read_bytes(),b'RaceWinner')

    def test_ancestor_changed_during_generator_leaves_explicit_partial_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);helper=prior.IngestIndexTests();vault,repo=helper.fixture(base,b'## Active Projects\n')
            outside=base/'outside';outside.mkdir()
            helper.generator(vault,'import sys\nfrom pathlib import Path\nr=Path(sys.argv[1]);(r/".agents").symlink_to(r.parent/"outside",target_is_directory=True)\nprint("MapMarker")')
            p=helper.run_ingest(vault,repo);self.assertEqual(p.returncode,2,p.stderr)
            self.assertIn('No rollback performed',p.stderr)
            self.assertTrue((vault/'context/projects/demo.md').exists())
            self.assertIn('context/projects/demo.md',(vault/'INDEX.md').read_text())
            self.assertEqual(list(outside.iterdir()),[]);self.assertFalse((repo/'.hermes.md').exists())
            self.assertNotIn('Project ingested successfully',p.stdout)


if __name__ == '__main__':unittest.main()
