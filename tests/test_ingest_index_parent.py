"""Replacement access preflight refuses avoidable late INDEX parent failures."""
import os
from pathlib import Path
import stat
import tempfile
import unittest
import test_ingest_index as prior


class IngestIndexParentTests(unittest.TestCase):
    @unittest.skipIf(os.geteuid()==0,'requires real nonroot permission enforcement')
    def test_readonly_parent_writable_index_refuses_without_setup_or_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);helper=prior.IngestIndexTests();vault,repo=helper.fixture(base,b'## Active Projects\n')
            (vault/'INDEX.md').chmod(0o600);vault.chmod(0o500)
            try:
                def snapshot():
                    result={}
                    for p in [base,*base.rglob('*')]:
                        st=p.lstat();result[str(p.relative_to(base))]=(st.st_mode,st.st_ino,st.st_size,st.st_mtime_ns,p.read_bytes() if stat.S_ISREG(st.st_mode) else None)
                    return result
                before=snapshot();p=helper.run_ingest(vault,repo)
                self.assertEqual(p.returncode,2,p.stderr)
                self.assertIn('parent requires write and search access',p.stderr)
                self.assertEqual(before,snapshot())
            finally:vault.chmod(0o700)

    @unittest.skipIf(os.geteuid()==0,'requires real nonroot permission enforcement')
    def test_already_listed_works_without_parent_write_access(self):
        with tempfile.TemporaryDirectory() as tmp:
            helper=prior.IngestIndexTests();vault,repo=helper.fixture(Path(tmp),b'## Active Projects\n- [[context/projects/demo.md]] - existing\n');helper.generator(vault)
            (vault/'context/projects').mkdir(parents=True);vault.chmod(0o500)
            try:
                before=(vault/'INDEX.md').stat();p=helper.run_ingest(vault,repo)
                self.assertEqual(p.returncode,0,p.stderr)
                self.assertIn('Already listed in INDEX.md',p.stdout)
                self.assertEqual((vault/'INDEX.md').stat().st_ino,before.st_ino)
                self.assertEqual((vault/'INDEX.md').stat().st_mtime_ns,before.st_mtime_ns)
                self.assertTrue((vault/'context/projects/demo.md').exists())
            finally:vault.chmod(0o700)

    @unittest.skipIf(os.geteuid()==0,'requires real nonroot permission enforcement')
    def test_parent_changed_during_generation_reports_late_partial_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            helper=prior.IngestIndexTests();vault,repo=helper.fixture(Path(tmp),b'## Active Projects\n')
            helper.generator(vault,'from pathlib import Path\nPath(__file__).parents[1].chmod(0o500)\nprint("MapMarker")')
            try:
                p=helper.run_ingest(vault,repo)
                self.assertEqual(p.returncode,2,p.stderr)
                self.assertIn('No rollback performed',p.stderr)
                self.assertTrue((vault/'context/projects/demo.md').exists())
                self.assertEqual((vault/'INDEX.md').read_bytes(),b'## Active Projects\n')
                self.assertFalse((repo/'.agents').exists())
            finally:vault.chmod(0o700)


if __name__ == '__main__':unittest.main()
