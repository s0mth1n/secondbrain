"""Project refresh must not commit or restage the user's existing index."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'


class RefreshProjectIndexTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.vault = self.base / 'vault with spaces'
        self.repo = self.base / 'demo'
        self.repo.mkdir()
        (self.vault / 'context/projects').mkdir(parents=True)
        (self.vault / '.venv/bin').mkdir(parents=True)
        (self.vault / '.venv/bin/python3').symlink_to('/usr/bin/python3')
        (self.vault / 'execution').mkdir()
        (self.vault / 'execution/repomap.py').write_text('print("# Repomap for: demo\\nMapMarker")')
        self.capsule = self.vault / 'context/projects/demo.md'
        self.capsule.write_text('# Project\n\n**Path**: `' + str(self.repo) + '`\n')
        self.env = dict(os.environ, SECOND_BRAIN_DIR=str(self.vault))
        self.git('init')
        self.git('config','user.name','Fixture')
        self.git('config','user.email','fixture@example.invalid')
        self.git('add','.')
        self.git('commit','-m','base')
        self.head = self.git('rev-parse','HEAD').stdout

    def git(self,*args):
        return subprocess.run(['git','-C',str(self.vault),*args],check=True,capture_output=True,text=True)

    def refresh(self):
        return subprocess.run(['bash',str(EXEC / 'refresh-project.sh'),'demo'],env=self.env,capture_output=True,text=True,timeout=5)

    def test_unrelated_staged_blob_and_index_preserved(self):
        p = self.vault / 'unrelated.txt'
        p.write_text('StagedMarker')
        self.git('add','unrelated.txt')
        p.write_text('UnstagedMarker')
        index = self.git('ls-files','--stage').stdout
        staged = self.git('diff','--cached','--binary').stdout
        result = self.refresh()
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn('auto-commit deferred',result.stderr)
        self.assertEqual(self.git('rev-parse','HEAD').stdout,self.head)
        self.assertEqual(self.git('ls-files','--stage').stdout,index)
        self.assertEqual(self.git('diff','--cached','--binary').stdout,staged)
        self.assertEqual(p.read_text(),'UnstagedMarker')
        self.assertIn('MapMarker',self.capsule.read_text())

    def test_staged_capsule_blob_preserved(self):
        self.capsule.write_text(self.capsule.read_text() + '\nCuratedStagedMarker\n')
        self.git('add','context/projects/demo.md')
        staged = self.git('show',':context/projects/demo.md').stdout
        result = self.refresh()
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(self.git('rev-parse','HEAD').stdout,self.head)
        self.assertEqual(self.git('show',':context/projects/demo.md').stdout,staged)
        self.assertIn('MapMarker',self.capsule.read_text())

    def test_clean_index_commits_only_capsule(self):
        p = self.vault / 'unrelated.txt'
        p.write_text('UntrackedMarker')
        result = self.refresh()
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn('Updated repomap and committed',result.stdout)
        self.assertEqual(self.git('show','--format=','--name-only','HEAD').stdout.strip(),'context/projects/demo.md')
        self.assertIn('?? unrelated.txt',self.git('status','--porcelain').stdout)

    def test_non_git_refuses_before_capsule_generation(self):
        (self.vault / '.git').rename(self.vault / '.git-hidden')
        before = self.capsule.read_bytes()
        result = self.refresh()
        self.assertNotEqual(result.returncode,0)
        self.assertIn('Cannot inspect the Git index',result.stderr)
        self.assertNotIn('auto-commit deferred',result.stderr)
        self.assertEqual(self.capsule.read_bytes(),before)

    def test_second_index_check_error_is_not_staged_work(self):
        (self.vault / 'execution/repomap.py').write_text(
            'import os\nfrom pathlib import Path\n'
            'p=Path(os.environ["SECOND_BRAIN_DIR"])\n'
            '(p/".git").rename(p/".git-hidden")\n'
            'print("# Repomap for: demo\\nMapMarker")')
        result = self.refresh()
        self.assertNotEqual(result.returncode,0)
        self.assertIn('Git index inspection failed',result.stderr)
        self.assertNotIn('auto-commit deferred',result.stderr)
        self.assertNotIn('Updated repomap and committed',result.stdout)
        self.assertIn('MapMarker',self.capsule.read_text())

    def test_commit_failure_is_not_success(self):
        hook = self.vault / '.git/hooks/pre-commit'
        hook.write_text('#!/bin/sh\nexit 1\n')
        hook.chmod(0o755)
        result = self.refresh()
        self.assertNotEqual(result.returncode,0)
        self.assertIn('Git commit failed',result.stderr)
        self.assertNotIn('Updated repomap and committed',result.stdout)
        self.assertEqual(self.git('rev-parse','HEAD').stdout,self.head)
        self.assertIn('MapMarker',self.capsule.read_text())
        self.assertEqual(self.git('diff','--cached','--name-only').stdout.strip(),'')
        self.assertIn('Active Git hook requires normal commit review',result.stderr)


if __name__ == '__main__':unittest.main()
