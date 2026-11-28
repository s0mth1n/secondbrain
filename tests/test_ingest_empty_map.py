"""Empty successful generator output must not publish a stuck fresh capsule."""
from pathlib import Path
import tempfile
import unittest
import test_ingest_index as prior


class IngestEmptyMapTests(unittest.TestCase):
    def test_empty_or_whitespace_map_refuses_and_retry_can_succeed(self):
        for content in ['', ' \t\r\n', '\u2003\u2028\u2029', '\n\n']:
            with self.subTest(content=content),tempfile.TemporaryDirectory() as tmp:
                helper=prior.IngestIndexTests();vault,repo=helper.fixture(Path(tmp),b'## Active Projects\n')
                helper.generator(vault,'import sys\nsys.stdout.write('+repr(content)+')')
                before=(vault/'INDEX.md').stat();index=(vault/'INDEX.md').read_bytes()
                p=helper.run_ingest(vault,repo);self.assertNotEqual(p.returncode,0,p.stderr)
                self.assertIn('generated map is empty',p.stderr)
                self.assertEqual((vault/'INDEX.md').read_bytes(),index)
                self.assertEqual((vault/'INDEX.md').stat().st_ino,before.st_ino)
                self.assertEqual((vault/'INDEX.md').stat().st_mtime_ns,before.st_mtime_ns)
                self.assertFalse((vault/'context/projects/demo.md').exists())
                self.assertEqual(list((vault/'context/projects').iterdir()),[])
                self.assertEqual(list(repo.iterdir()),[])
                (vault/'execution/repomap.py').write_text('print("# Repomap for: demo")')
                p=helper.run_ingest(vault,repo);self.assertEqual(p.returncode,0,p.stderr)
                self.assertTrue((vault/'context/projects/demo.md').exists())

    def test_nonempty_minimal_map_remains_accepted_without_substantive_claim(self):
        with tempfile.TemporaryDirectory() as tmp:
            helper=prior.IngestIndexTests();vault,repo=helper.fixture(Path(tmp),b'## Active Projects\n');helper.generator(vault,'print("MinimalMarker")')
            p=helper.run_ingest(vault,repo);self.assertEqual(p.returncode,0,p.stderr)
            self.assertIn('MinimalMarker',(vault/'context/projects/demo.md').read_text())


if __name__ == '__main__':unittest.main()
