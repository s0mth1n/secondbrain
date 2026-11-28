"""Later capsule work must not be silently absorbed into automatic commits."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import test_refresh_project_markers as prior

EXEC=Path(__file__).resolve().parents[1]/'execution'


class RefreshPostwriteGuardTests(unittest.TestCase):
    def test_detected_edit_before_stage_or_commit_refuses_without_absorbing_edit(self):
        for moment in ['before-stage']:
            with self.subTest(moment=moment),tempfile.TemporaryDirectory() as tmp:
                base=Path(tmp);helper=prior.RefreshProjectMarkerTests();vault,capsule,git=helper.fixture(base,'CuratedMarker\n')
                head=git('rev-parse','HEAD');index=git('ls-files','--stage');real=shutil.which('git');binpath=base/'bin';binpath.mkdir()
                wrapper=binpath/'git'
                # Run real Git first, then introduce an editor change at a
                # deterministic boundary after the generated write.
                wrapper.write_text('#!/usr/bin/env python3\nimport os,sys,subprocess\nfrom pathlib import Path\na=sys.argv[1:];r=subprocess.run([os.environ["REAL_GIT"],*a])\nb=Path(os.environ["BOUNDARY_BASE"]);p=Path(os.environ["CAPSULE_PATH"])\nif "diff" in a and "--cached" in a:\n c=b/"calls";n=int(c.read_text())+1 if c.exists() else 1;c.write_text(str(n))\n if os.environ["EDIT_MOMENT"]=="before-stage" and n==2:p.write_bytes(p.read_bytes()+b"ConcurrentPostwriteMarker\\n")\nif "add" in a and os.environ["EDIT_MOMENT"]=="after-stage":p.write_bytes(p.read_bytes()+b"ConcurrentPostwriteMarker\\n")\nsys.exit(r.returncode)\n');wrapper.chmod(0o755)
                env=dict(os.environ,SECOND_BRAIN_DIR=str(vault),PATH=str(binpath)+os.pathsep+os.environ['PATH'],REAL_GIT=real,BOUNDARY_BASE=str(base),CAPSULE_PATH=str(capsule),EDIT_MOMENT=moment)
                p=subprocess.run(['bash',str(EXEC/'refresh-project.sh'),'demo'],env=env,text=True,capture_output=True,timeout=5)
                self.assertNotEqual(p.returncode,0,p.stderr);self.assertEqual(git('rev-parse','HEAD'),head)
                self.assertIn(b'ConcurrentPostwriteMarker',capsule.read_bytes());self.assertIn(b'NewMapMarker',capsule.read_bytes())
                if moment=='before-stage':
                    self.assertIn('automatic staging and commit refused',p.stderr);self.assertEqual(git('ls-files','--stage'),index)
                else:
                    self.assertIn('no automatic commit',p.stderr)
                    staged=subprocess.check_output([real,'-C',str(vault),'show',':context/projects/demo.md'])
                    self.assertIn(b'NewMapMarker',staged);self.assertNotIn(b'ConcurrentPostwriteMarker',staged)


if __name__ == '__main__':unittest.main()
