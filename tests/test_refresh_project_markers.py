"""Generated map ownership is explicit; uncertain legacy tails are not deleted."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
BEGIN = '<!-- secondbrain:generated-repomap:begin -->'
END = '<!-- secondbrain:generated-repomap:end -->'


class RefreshProjectMarkerTests(unittest.TestCase):
    def fixture(self,base,tail):
        vault = base / 'vault'
        repo = base / 'demo'
        repo.mkdir()
        (vault / 'context/projects').mkdir(parents=True)
        (vault / 'execution').mkdir()
        (vault / '.venv/bin').mkdir(parents=True)
        (vault / '.venv/bin/python3').symlink_to('/usr/bin/python3')
        (vault / 'execution/repomap.py').write_text('print("# Repomap for: demo\\nNewMapMarker")')
        capsule = vault / 'context/projects/demo.md'
        capsule.write_bytes(('# Project\r\n\r\n**Path**: `' + str(repo) + '`\r\n' + tail).encode())
        def git(*args):
            return subprocess.run(['git','-C',str(vault),*args],check=True,capture_output=True,text=True).stdout
        git('init');git('config','user.name','Fixture');git('config','user.email','fixture@example.invalid');git('add','.');git('commit','-m','base')
        return vault,capsule,git

    def refresh(self,vault):
        return subprocess.run(['bash',str(EXEC / 'refresh-project.sh'),'demo'],env=dict(os.environ,SECOND_BRAIN_DIR=str(vault)),capture_output=True,text=True,timeout=5)

    def test_reserved_heading_and_fenced_examples_refuse_unchanged(self):
        for tail in ['\r\n## Structure of our product\r\nCuratedTail\r\n',
                     '\r\n```markdown\r\n# Repomap for: example\r\n```\r\nCuratedTail\r\n',
                     '\r\n```text\r\nKeepCode\r\n```\r\nCuratedTail\r\n']:
            with self.subTest(tail=tail), tempfile.TemporaryDirectory() as tmp:
                vault,capsule,git = self.fixture(Path(tmp),tail)
                before = capsule.read_bytes();head = git('rev-parse','HEAD');index = git('ls-files','--stage')
                p = self.refresh(vault)
                self.assertNotEqual(p.returncode,0)
                self.assertIn('uncertain',p.stderr)
                self.assertEqual(capsule.read_bytes(),before)
                self.assertEqual(git('rev-parse','HEAD'),head)
                self.assertEqual(git('ls-files','--stage'),index)

    def test_marker_region_replaced_preserving_curated_prefix_suffix_exactly(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefix = '\r\n## Structure of product\r\nCuratedBefore\r\n```text\r\nExample\r\n```\r\n'
            suffix = '\r\nCuratedAfter\r\n'
            vault,capsule,git = self.fixture(Path(tmp),prefix+BEGIN+'\r\nOldMap\r\n'+END+'\r\n'+suffix)
            before = capsule.read_bytes()
            left,right = before.split(BEGIN.encode(),1)[0],before.split(END.encode(),1)[1]
            p = self.refresh(vault)
            self.assertEqual(p.returncode,0,p.stderr)
            expected = left+(BEGIN+'\r\n# Repomap for: demo\r\nNewMapMarker\r\n'+END).encode()+right
            self.assertEqual(capsule.read_bytes(),expected)
            head = git('rev-parse','HEAD')
            p = self.refresh(vault)
            self.assertEqual(p.returncode,0,p.stderr)
            self.assertEqual(capsule.read_bytes(),expected)
            self.assertEqual(git('rev-parse','HEAD'),head)

    def test_malformed_duplicate_inline_and_fenced_markers_refuse(self):
        tails = [BEGIN+'\nOld\n',END+'\n'+BEGIN+'\n',BEGIN+'\n'+END+'\n'+BEGIN+'\n'+END+'\n',
                 'example '+BEGIN+'\n'+END+'\n','```markdown\n'+BEGIN+'\nOld\n'+END+'\n```\n',
                 BEGIN+'\n```text\nOld\n'+END+'\n```\n']
        for tail in tails:
            with self.subTest(tail=tail),tempfile.TemporaryDirectory() as tmp:
                vault,capsule,git = self.fixture(Path(tmp),tail)
                before = capsule.read_bytes();head = git('rev-parse','HEAD')
                p = self.refresh(vault)
                self.assertNotEqual(p.returncode,0)
                self.assertIn('Refusing refresh:',p.stderr)
                self.assertEqual(capsule.read_bytes(),before)
                self.assertEqual(git('rev-parse','HEAD'),head)

    def test_plain_unmarked_prose_is_retained_before_new_marked_map(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault,capsule,git = self.fixture(Path(tmp),'\r\nCuratedMarker\r\n')
            before = capsule.read_bytes()
            p = self.refresh(vault)
            self.assertEqual(p.returncode,0,p.stderr)
            self.assertTrue(capsule.read_bytes().startswith(before))
            self.assertEqual(capsule.read_bytes().count(BEGIN.encode()),1)
            self.assertIn(b'CuratedMarker',capsule.read_bytes())

    def test_generated_marker_collision_or_unclosed_fence_refuses_first_write(self):
        for generated in ['# Map\n'+END, '# Map\n'+BEGIN, '# Map\n```python\ncode', '# Map\n~~~text\ncode']:
            with self.subTest(generated=generated),tempfile.TemporaryDirectory() as tmp:
                vault,capsule,git = self.fixture(Path(tmp),'\r\nCuratedMarker\r\n')
                (vault / 'execution/repomap.py').write_text('print(' + repr(generated) + ')')
                before = capsule.read_bytes();head = git('rev-parse','HEAD');index = git('ls-files','--stage')
                p = self.refresh(vault)
                self.assertNotEqual(p.returncode,0)
                self.assertIn('Refusing refresh:',p.stderr)
                self.assertEqual(capsule.read_bytes(),before)
                self.assertEqual(git('rev-parse','HEAD'),head)
                self.assertEqual(git('ls-files','--stage'),index)

    def test_all_refusal_does_not_commit_dirty_capsule_valid_project_continues(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            vault,capsule,git = self.fixture(base,'\r\n## Structure authored\r\nCuratedMarker\r\n')
            valid_repo = base / 'valid'
            valid_repo.mkdir()
            valid = vault / 'context/projects/valid.md'
            valid.write_text('# Valid\n\n**Path**: `' + str(valid_repo) + '`\n')
            git('add','.');git('commit','-m','valid fixture')
            capsule.write_bytes(capsule.read_bytes()+b'UserDirtyMarker\r\n')
            before = capsule.read_bytes();head = git('rev-parse','HEAD')
            p = subprocess.run(['bash',str(EXEC / 'refresh-project.sh'),'--all'],env=dict(os.environ,SECOND_BRAIN_DIR=str(vault)),capture_output=True,text=True,timeout=5)
            self.assertNotEqual(p.returncode,0)
            self.assertIn('Refusing refresh:',p.stderr)
            self.assertNotIn('committed: demo.md',p.stdout)
            self.assertIn('committed: valid.md',p.stdout)
            self.assertEqual(capsule.read_bytes(),before)
            self.assertNotEqual(git('rev-parse','HEAD'),head)
            self.assertEqual(git('diff','--name-only',head.strip(),'HEAD').strip(),'context/projects/valid.md')
            self.assertEqual(git('diff','--cached','--name-only'),'')
            self.assertIn(' M context/projects/demo.md',git('status','--porcelain'))

    def test_all_failed_generator_never_stages_dirty_capsule(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault,capsule,git = self.fixture(Path(tmp),'\r\nCuratedMarker\r\n')
            (vault / 'execution/repomap.py').write_text('raise SystemExit(3)')
            capsule.write_bytes(capsule.read_bytes()+b'UserDirtyMarker\r\n')
            before = capsule.read_bytes();head = git('rev-parse','HEAD')
            p = subprocess.run(['bash',str(EXEC / 'refresh-project.sh'),'--all'],env=dict(os.environ,SECOND_BRAIN_DIR=str(vault)),capture_output=True,text=True,timeout=5)
            self.assertNotEqual(p.returncode,0)
            self.assertEqual(capsule.read_bytes(),before)
            self.assertEqual(git('rev-parse','HEAD'),head)
            self.assertEqual(git('diff','--cached','--name-only'),'')


if __name__ == '__main__':unittest.main()
