"""Unsafe move-note must refuse before any move, rewrite, mkdir or link follow."""
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'


class MoveNoteDisabledTests(unittest.TestCase):
    def test_all_move_forms_refuse_without_filesystem_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / 'vault with spaces'
            (root / 'brain/notes').mkdir(parents=True)
            (root / 'brain/archive').mkdir()
            (root / 'brain/notes/old.md').write_bytes(b'Original\r\n[[old]]\r\n')
            (root / 'brain/existing.md').write_bytes(b'KeepDestination')
            (root / 'brain/nonutf8.md').write_bytes(b'\xe9 [[old]]')
            outside = base / 'outside.md'
            outside.write_bytes(b'External [[old]]')
            (root / 'brain/linked.md').symlink_to(outside)
            (root / 'escape').symlink_to(base, target_is_directory=True)
            ro = root / 'brain/readonly.md'
            ro.write_bytes(b'Cannot rewrite [[old]]')
            ro.chmod(0o444)
            os.mkfifo(root / 'brain/special.md')
            def snapshot():
                result = {}
                for path in [base, *base.rglob('*')]:
                    info = path.lstat()
                    result[str(path.relative_to(base))] = (
                        info.st_mode, info.st_size, info.st_mtime_ns, info.st_ino,
                        path.read_bytes() if stat.S_ISREG(info.st_mode) else
                        os.readlink(path) if stat.S_ISLNK(info.st_mode) else None)
                return result
            before = snapshot()
            cases = [[], ['brain/missing.md','brain/new.md'],
                     ['brain/notes/old.md','brain/new.md'],
                     ['brain/notes/old.md','brain/existing.md'],
                     ['brain/notes/old.md','brain/archive'],
                     ['brain/notes/old.md','brain/archive/'],
                     ['brain/notes','brain/new-directory'],
                     ['../outside.md','brain/new.md'],
                     ['brain/notes/old.md','../escaped.md'],
                     ['brain/linked.md','brain/new.md'],
                     ['brain/notes/old.md','escape/escaped.md'],
                     [str(outside),str(root / 'brain/new.md')],
                     ['brain/notes/old.md','new-parent/new.md']]
            for args in cases:
                with self.subTest(args=args):
                    p = subprocess.run(['bash', str(EXEC / 'move-note.sh'), *args],
                                       env=dict(os.environ, SECOND_BRAIN_DIR=str(root)),
                                       capture_output=True,text=True,timeout=3)
                    self.assertEqual(p.returncode,2)
                    self.assertEqual(p.stdout,'')
                    self.assertIn('disabled',p.stderr)
                    self.assertIn('No files were moved or rewritten',p.stderr)
                    self.assertEqual(snapshot(),before)


if __name__ == '__main__':unittest.main()
