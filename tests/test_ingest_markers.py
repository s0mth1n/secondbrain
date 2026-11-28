"""Fresh ingestion publishes validated map ownership compatible with refresh."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
BEGIN = '<!-- secondbrain:generated-repomap:begin -->'
END = '<!-- secondbrain:generated-repomap:end -->'


class IngestMarkerTests(unittest.TestCase):
    def fixture(self,base,generated=None):
        vault=base/'vault';repo=base/'demo';repo.mkdir()
        (vault/'context/projects').mkdir(parents=True)
        (vault/'.venv/bin').mkdir(parents=True)
        (vault/'.venv/bin/python3').symlink_to('/usr/bin/python3')
        (vault/'execution').mkdir()
        (vault/'execution/repomap.py').write_text('print('+repr(generated or '# Repomap for: demo\nGeneratedMarker')+')')
        (vault/'INDEX.md').write_text('# Index\n## Active Projects\n')
        return vault,repo

    def ingest(self,vault,repo):
        return subprocess.run(['bash',str(EXEC/'ingest-project.sh'),str(repo)],env=dict(os.environ,SECOND_BRAIN_DIR=str(vault)),capture_output=True,text=True,timeout=5)

    def test_fresh_ingest_then_actual_refresh_without_migration(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault,repo=self.fixture(Path(tmp))
            def git(*args):
                return subprocess.run(['git','-C',str(vault),*args],check=True,text=True,capture_output=True).stdout
            git('init');git('config','user.name','Fixture');git('config','user.email','fixture@example.invalid');git('add','.');git('commit','-m','base')
            p=self.ingest(vault,repo)
            self.assertEqual(p.returncode,0,p.stderr)
            capsule=vault/'context/projects/demo.md'
            initial=capsule.read_bytes()
            self.assertEqual(initial.count(BEGIN.encode()),1)
            self.assertEqual(initial.count(END.encode()),1)
            with capsule.open('ab') as f:f.write(b'\nCuratedTailMarker\r\n')
            (vault/'execution/repomap.py').write_text('print("# Repomap for: demo\\nChangedMapMarker")')
            p=subprocess.run(['bash',str(EXEC/'refresh-project.sh'),'demo'],env=dict(os.environ,SECOND_BRAIN_DIR=str(vault)),capture_output=True,text=True,timeout=5)
            self.assertEqual(p.returncode,0,p.stderr)
            self.assertIn(b'ChangedMapMarker',capsule.read_bytes())
            self.assertNotIn(b'\nGeneratedMarker\n',capsule.read_bytes())
            self.assertTrue(capsule.read_bytes().endswith(b'CuratedTailMarker\r\n'))

    def test_generation_failure_and_invalid_output_publish_nothing(self):
        for generated in [BEGIN,END,'```python\nUnclosed','~~~text\nUnclosed',None]:
            with self.subTest(generated=generated),tempfile.TemporaryDirectory() as tmp:
                vault,repo=self.fixture(Path(tmp),generated)
                if generated is None:(vault/'execution/repomap.py').write_text('raise SystemExit(3)')
                before=(vault/'INDEX.md').read_bytes()
                p=self.ingest(vault,repo)
                self.assertNotEqual(p.returncode,0)
                self.assertFalse((vault/'context/projects/demo.md').exists())
                self.assertEqual((vault/'INDEX.md').read_bytes(),before)
                self.assertFalse((repo/'.agents').exists())
                self.assertEqual(list((vault/'context/projects').glob('.ingest-*')),[])

    def test_missing_index_refuses_before_capsule_or_setup(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);vault=base/'vault';repo=base/'demo';repo.mkdir();vault.mkdir()
            p=self.ingest(vault,repo)
            self.assertEqual(p.returncode,2,p.stderr)
            self.assertIn('INDEX.md is required',p.stderr)
            self.assertFalse((vault/'.venv').exists())
            self.assertFalse((vault/'context').exists())
            self.assertFalse((repo/'.agents').exists())


if __name__ == '__main__':unittest.main()
