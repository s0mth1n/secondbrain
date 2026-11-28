"""Recent notes use the explicitly selected or installed repository vault."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest
SCRIPT=Path(__file__).resolve().parents[1]/'execution/recent_memory.sh'

class RecentMemoryVaultTests(unittest.TestCase):
    def test_explicit_vault_overrides_home_and_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);home=root/'home';(home/'secondbrain').mkdir(parents=True)
            (home/'secondbrain/wrong-home.md').write_text('wrong')
            vault=root/'chosen space';vault.mkdir();(vault/'right-choice.md').write_text('right')
            env=dict(os.environ,HOME=str(home),SECOND_BRAIN_DIR=str(vault))
            r=subprocess.run(['bash',str(SCRIPT),'10'],env=env,text=True,capture_output=True)
            self.assertEqual(r.returncode,0,r.stderr);self.assertIn('right-choice.md',r.stdout);self.assertNotIn('wrong-home',r.stdout)

    def test_default_installed_repo_and_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);repo=root/'installed space';exe=repo/'execution';exe.mkdir(parents=True)
            script=exe/'recent_memory.sh';shutil.copy2(SCRIPT,script)
            (repo/'right-repo.md').write_text('right');home=root/'home';(home/'secondbrain').mkdir(parents=True)
            (home/'secondbrain/wrong-home.md').write_text('wrong')
            link=root/'recent-link';link.symlink_to(script);env=dict(os.environ,HOME=str(home));env.pop('SECOND_BRAIN_DIR',None)
            for entry in [script,link]:
                r=subprocess.run(['bash',str(entry),'10'],env=env,text=True,capture_output=True)
                self.assertEqual(r.returncode,0,r.stderr);self.assertIn('right-repo.md',r.stdout);self.assertNotIn('wrong-home',r.stdout)

    def test_limit_and_missing_selected_vault_no_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);home=root/'home';(home/'secondbrain').mkdir(parents=True);(home/'secondbrain/wrong.md').write_text('wrong')
            env=dict(os.environ,HOME=str(home),SECOND_BRAIN_DIR=str(root/'missing'))
            r=subprocess.run(['bash',str(SCRIPT),'10'],env=env,text=True,capture_output=True);self.assertNotEqual(r.returncode,0);self.assertNotIn('wrong.md',r.stdout)
            env['SECOND_BRAIN_DIR']=str(home/'secondbrain')
            r=subprocess.run(['bash',str(SCRIPT),'nonsense'],env=env,text=True,capture_output=True);self.assertEqual(r.returncode,1)
            r=subprocess.run(['bash',str(SCRIPT),'0'],env=env,text=True,capture_output=True);self.assertEqual(r.returncode,0);self.assertEqual(r.stdout,'')

if __name__=='__main__':unittest.main()
