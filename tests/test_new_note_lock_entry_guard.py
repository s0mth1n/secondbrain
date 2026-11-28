"""new-note must not truncate a lock target or follow an existing symlink."""
from pathlib import Path
import os
import stat
import subprocess
import sys
import tempfile
import unittest
SCRIPT=Path(os.environ.get('NEW_NOTE_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/new-note.sh')))
class NewNoteLockEntryGuardTests(unittest.TestCase):
    def run_case(self,kind):
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp);v=r/'vault';(v/'brain/notes').mkdir(parents=True);(v/'execution').symlink_to(SCRIPT.parent);(v/'INDEX.md').write_text('# Index\n\n| Note | Scope | Topic |\n|---|---|---|\n');(v/'BOOT_INDEX.md').write_text('# Boot\n');(v/'.gitignore').write_text('.secondbrain/\n');outside=r/'outside';outside.write_bytes(b'PRIVATE');state=v/'.secondbrain'
            if kind=='state_symlink':external=r/'state';external.mkdir();state.symlink_to(external,target_is_directory=True)
            else:state.mkdir()
            lock=state/'write.lock'
            if kind in ('filelink','state_symlink'):lock.symlink_to(outside)
            elif kind=='dangling':lock.symlink_to(r/'missing')
            elif kind=='fifo':os.mkfifo(lock)
            elif kind=='directory':lock.mkdir()
            elif kind=='regular':lock.write_bytes(b'LOCK SENTINEL')
            existed=lock.exists() or lock.is_symlink();ino=lock.lstat().st_ino if existed else None
            env=dict(os.environ,SECOND_BRAIN_DIR=str(v),PATH=str(Path(sys.executable).parent)+os.pathsep+os.environ['PATH'],GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
            def git(*args):return subprocess.check_output(['git','-C',str(v),*args],env=env)
            for args in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid'],['add','.'],['commit','-qm','fixture']):git(*args)
            head=git('rev-parse','HEAD');x=subprocess.run(['bash',str(SCRIPT),'note','fresh'],env=env,capture_output=True,text=True,timeout=3)
            self.assertEqual(outside.read_bytes(),b'PRIVATE');self.assertFalse((r/'missing').exists())
            if kind in ('regular','absent'):
                self.assertEqual(x.returncode,0,x.stdout+x.stderr);self.assertTrue((v/'brain/notes/fresh.md').exists());self.assertNotEqual(git('rev-parse','HEAD'),head)
                if kind=='regular':self.assertEqual(lock.read_bytes(),b'LOCK SENTINEL');self.assertEqual(lock.stat().st_ino,ino)
                else:self.assertTrue(lock.is_file())
            else:
                self.assertEqual(x.returncode,3,x.stdout+x.stderr);self.assertIn('Refusing',x.stderr);self.assertEqual(x.stdout,'');self.assertFalse((v/'brain/notes/fresh.md').exists());self.assertFalse((state/'vault.fts5.db').exists());self.assertEqual(git('rev-parse','HEAD'),head);self.assertEqual(lock.lstat().st_ino,ino)
    def test_symlink_special_lock_and_symlinked_state_refuse(self):
        for kind in ('filelink','dangling','fifo','directory','state_symlink'):
            with self.subTest(kind=kind):self.run_case(kind)
    def test_regular_lock_bytes_inode_and_absent_lock_success(self):
        for kind in ('regular','absent'):
            with self.subTest(kind=kind):self.run_case(kind)
if __name__=='__main__':unittest.main()
