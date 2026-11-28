"""Only participating refresh processes are excluded, not arbitrary editors."""
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
import test_refresh_project_markers as prior

EXEC=Path(__file__).resolve().parents[1]/'execution'


class RefreshCooperateTests(unittest.TestCase):
    def test_second_process_refuses_while_first_generates_then_retry_works(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);helper=prior.RefreshProjectMarkerTests();vault,capsule,git=helper.fixture(base,'CuratedMarker\n')
            entered=base/'entered';release=base/'release'
            (vault/'execution/repomap.py').write_text('from pathlib import Path\nimport sys,time\nb=Path(sys.argv[1]).parent\n(b/"entered").touch()\nwhile not (b/"release").exists():time.sleep(0.02)\nprint("# Repomap for: demo\\nMapMarker")')
            env=dict(os.environ,SECOND_BRAIN_DIR=str(vault));first=subprocess.Popen(['bash',str(EXEC/'refresh-project.sh'),'demo'],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                for _ in range(200):
                    if entered.exists():break
                    if first.poll() is not None:self.fail(first.communicate())
                    time.sleep(.01)
                self.assertTrue(entered.exists())
                before=capsule.read_bytes();head=git('rev-parse','HEAD');index=git('ls-files','--stage')
                for option in ['demo','--all']:
                    other=subprocess.run(['bash',str(EXEC/'refresh-project.sh'),option],env=env,text=True,capture_output=True,timeout=5)
                    self.assertNotEqual(other.returncode,0);self.assertIn('cooperating refresh holds',other.stderr)
                    self.assertEqual(capsule.read_bytes(),before);self.assertEqual(git('rev-parse','HEAD'),head);self.assertEqual(git('ls-files','--stage'),index)
                release.touch();out,err=first.communicate(timeout=5);self.assertEqual(first.returncode,0,err)
                again=helper.refresh(vault);self.assertEqual(again.returncode,0,again.stderr)
                self.assertEqual(list(vault.glob('*lock*')),[])
            finally:
                release.touch()
                if first.poll() is None:first.kill();first.communicate()

    def test_failed_generator_releases_exclusion_for_corrected_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            helper=prior.RefreshProjectMarkerTests();vault,capsule,git=helper.fixture(Path(tmp),'CuratedMarker\n')
            (vault/'execution/repomap.py').write_text('raise SystemExit(3)')
            p=helper.refresh(vault);self.assertNotEqual(p.returncode,0)
            (vault/'execution/repomap.py').write_text('print("# Repomap for: demo\\nMapMarker")')
            p=helper.refresh(vault);self.assertEqual(p.returncode,0,p.stderr)


if __name__ == '__main__':unittest.main()
