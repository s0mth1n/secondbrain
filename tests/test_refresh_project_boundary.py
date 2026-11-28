"""Refresh must not reclassify old generated map content as curated knowledge."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'


class RefreshProjectBoundaryTests(unittest.TestCase):
    def test_legacy_generated_boundary_refuses_without_changing_capsule_or_git(self):
        for prefix, old_map in [('', '# Repomap for: demo\nOldGeneratedMarker'),
                                ('## Curated knowledge\nKeepCuratedMarker\n', '# Repomap for: demo\nOldGeneratedMarker'),
                                ('## Curated knowledge\nKeepCuratedMarker\n', '## Structure\nOldGeneratedMarker'),
                                ('## Curated knowledge\nKeepCuratedMarker\n', '```text\nOldGeneratedMarker\n```')]:
            with self.subTest(prefix=prefix,old_map=old_map), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                vault = root / 'vault'
                repo = root / 'demo'
                repo.mkdir()
                (vault / 'context/projects').mkdir(parents=True)
                (vault / 'execution').mkdir()
                (vault / '.venv/bin').mkdir(parents=True)
                (vault / '.venv/bin/python3').symlink_to('/usr/bin/python3')
                (vault / 'execution/repomap.py').write_text('print("# Repomap for: demo\\nNewGeneratedMarker")')
                capsule = vault / 'context/projects/demo.md'
                capsule.write_text('# Project\n\n**Path**: `' + str(repo) + '`\n\n' + prefix + old_map + '\n')
                def git(*args):
                    return subprocess.run(['git','-C',str(vault),*args],check=True,capture_output=True,text=True).stdout
                git('init');git('config','user.name','Fixture');git('config','user.email','fixture@example.invalid')
                git('add','.');git('commit','-m','base')
                env = dict(os.environ, SECOND_BRAIN_DIR=str(vault))
                def refresh():
                    p = subprocess.run(['bash',str(EXEC / 'refresh-project.sh'),'demo'],env=env,text=True,capture_output=True,timeout=5)
                    self.assertEqual(p.returncode,0,p.stderr)
                    return p
                first = capsule.read_bytes()
                head = git('rev-parse','HEAD')
                index = git('ls-files','--stage')
                p = subprocess.run(['bash',str(EXEC / 'refresh-project.sh'),'demo'],env=env,text=True,capture_output=True,timeout=5)
                self.assertNotEqual(p.returncode,0)
                self.assertIn('boundary is uncertain',p.stderr)
                self.assertEqual(capsule.read_bytes(),first)
                self.assertEqual(git('rev-parse','HEAD'),head)
                self.assertEqual(git('ls-files','--stage'),index)

    def test_real_repomap_is_stable_on_same_day(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            vault = root / 'vault'
            repo = root / 'demo'
            repo.mkdir()
            (repo / 'sample.py').write_text('def example():\n    return 1\n')
            (vault / 'context/projects').mkdir(parents=True)
            (vault / 'execution').mkdir()
            shutil.copy2(EXEC / 'repomap.py', vault / 'execution/repomap.py')
            (vault / '.venv/bin').mkdir(parents=True)
            (vault / '.venv/bin/python3').symlink_to('/usr/bin/python3')
            capsule = vault / 'context/projects/demo.md'
            capsule.write_text('# Project\n\n**Path**: `' + str(repo) + '`\n')
            def git(*args):
                return subprocess.run(['git','-C',str(vault),*args],check=True,capture_output=True,text=True).stdout
            git('init');git('config','user.name','Fixture');git('config','user.email','fixture@example.invalid')
            git('add','.');git('commit','-m','base')
            result = []
            for _ in range(3):
                p = subprocess.run(['bash',str(EXEC / 'refresh-project.sh'),'demo'],env=dict(os.environ,SECOND_BRAIN_DIR=str(vault)),text=True,capture_output=True,timeout=8)
                self.assertEqual(p.returncode,0,p.stderr)
                result.append((capsule.read_bytes(),git('rev-parse','HEAD')))
            self.assertEqual(result[0],result[1])
            self.assertEqual(result[1],result[2])
            self.assertEqual(result[0][0].count(b'# Repomap for:'),1)
            self.assertIn(b'## Structure',result[0][0])


if __name__ == '__main__':unittest.main()
