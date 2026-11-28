"""Empty successful refresh output must not erase an owned map or commit it."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import test_refresh_project_markers as prior

EXEC=Path(__file__).resolve().parents[1]/'execution'
BEGIN=prior.BEGIN;END=prior.END


class RefreshEmptyMapTests(unittest.TestCase):
    def test_empty_refusal_preserves_capsule_head_index_and_retry(self):
        for generated in ['', ' \r\n\t', '\u2003\u2028\u2029']:
            for staged in [False,True]:
                with self.subTest(generated=generated,staged=staged),tempfile.TemporaryDirectory() as tmp:
                    helper=prior.RefreshProjectMarkerTests();vault,capsule,git=helper.fixture(Path(tmp),'\r\nCuratedBefore\r\n'+BEGIN+'\r\nOldMapMarker\r\n'+END+'\r\nCuratedAfter\r\n')
                    (vault/'execution/repomap.py').write_text('import sys\nsys.stdout.write('+repr(generated)+')')
                    if staged:
                        (vault/'user.md').write_bytes(b'StagedUserMarker');git('add','user.md')
                    before=capsule.read_bytes();info=capsule.stat();head=git('rev-parse','HEAD');index=git('ls-files','--stage');status=git('status','--porcelain')
                    p=helper.refresh(vault);self.assertNotEqual(p.returncode,0,p.stderr)
                    self.assertIn('generated map is empty',p.stderr)
                    self.assertEqual(capsule.read_bytes(),before);self.assertEqual(capsule.stat().st_ino,info.st_ino);self.assertEqual(capsule.stat().st_mtime_ns,info.st_mtime_ns)
                    self.assertEqual(git('rev-parse','HEAD'),head);self.assertEqual(git('ls-files','--stage'),index);self.assertEqual(git('status','--porcelain'),status)
                    (vault/'execution/repomap.py').write_text('print("# Repomap for: demo\\nCorrectedMapMarker")')
                    p=helper.refresh(vault);self.assertEqual(p.returncode,0,p.stderr)
                    self.assertIn(b'CorrectedMapMarker',capsule.read_bytes());self.assertIn(b'CuratedBefore\r\n',capsule.read_bytes());self.assertTrue(capsule.read_bytes().endswith(b'CuratedAfter\r\n'))
                    if staged:self.assertEqual(git('ls-files','--stage'),index);self.assertEqual(git('rev-parse','HEAD'),head)
                    else:self.assertNotEqual(git('rev-parse','HEAD'),head)

    def test_all_empty_refusal_preserves_dirty_capsule_valid_project_continues(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);helper=prior.RefreshProjectMarkerTests();vault,capsule,git=helper.fixture(base,BEGIN+'\nOldMapMarker\n'+END+'\nCuratedAfter\n')
            repo=base/'valid';repo.mkdir();valid=vault/'context/projects/valid.md';valid.write_text('# Valid\n**Path**: `'+str(repo)+'`\n')
            (vault/'execution/repomap.py').write_text('import sys\nfrom pathlib import Path\nprint("" if Path(sys.argv[1]).name=="demo" else "# Repomap for: valid\\nValidMapMarker")')
            git('add','.');git('commit','-m','fixtures');capsule.write_bytes(capsule.read_bytes()+b'DirtyUserMarker\n');before=capsule.read_bytes()
            p=subprocess.run(['bash',str(EXEC/'refresh-project.sh'),'--all'],env=dict(os.environ,SECOND_BRAIN_DIR=str(vault)),text=True,capture_output=True,timeout=5)
            self.assertNotEqual(p.returncode,0);self.assertIn('generated map is empty',p.stderr);self.assertEqual(capsule.read_bytes(),before)
            self.assertIn(b'ValidMapMarker',valid.read_bytes());self.assertNotIn('committed: demo.md',p.stdout)
            self.assertEqual(subprocess.check_output(['git','-C',str(vault),'show','HEAD:context/projects/demo.md']),before.removesuffix(b'DirtyUserMarker\n'))
            self.assertEqual(git('diff','--cached','--name-only'),'')
            self.assertEqual(git('show','--pretty=','--name-only','HEAD').strip(),'context/projects/valid.md')


if __name__ == '__main__':unittest.main()
