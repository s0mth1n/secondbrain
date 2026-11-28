"""Observed archive source mutations fail without replacing the prior artifact."""
import importlib.util
import os
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest import mock

EXEC = Path(__file__).resolve().parents[1] / 'execution'
spec = importlib.util.spec_from_file_location('scan_backup', EXEC / 'backup-snapshot.py')
backup = importlib.util.module_from_spec(spec); spec.loader.exec_module(backup)


class BackupScanTests(unittest.TestCase):
    def setUp(self):
        # Exercise individual scan refusal unchanged; retry behavior has its
        # own complete-archive tests using the production two-attempt budget.
        patcher = mock.patch.object(backup, 'SCAN_ATTEMPTS', 1)
        patcher.start(); self.addCleanup(patcher.stop)

    def test_stat_open_mutations_refuse_preserve_prior(self):
        for kind in ('same_size', 'grow', 'shrink', 'replace', 'symlink', 'fifo', 'missing'):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as temp:
                root = Path(temp); vault = root / 'vault'; vault.mkdir()
                note = vault / 'note.md'; note.write_text('original!')
                outside = root / 'outside'; outside.write_text('OUTSIDE!!')
                output = root / 'output'; output.write_bytes(b'PRIOR')
                original = backup.CheckedTarFile.gettarinfo
                def swap(self, name, arcname=None, *args, **kwargs):
                    info = original(self, name, arcname, *args, **kwargs)
                    if Path(name) == note:
                        if kind == 'same_size': note.write_text('replaced!')
                        elif kind == 'grow': note.write_text('longer-than-original')
                        elif kind == 'shrink': note.write_text('short')
                        else:
                            note.unlink()
                            if kind == 'replace': note.write_text('replaced!')
                            elif kind == 'symlink': note.symlink_to(outside)
                            elif kind == 'fifo': os.mkfifo(note)
                    return info
                with mock.patch.object(backup.CheckedTarFile, 'gettarinfo', swap):
                    with self.assertRaises((ValueError, OSError)): backup.archive(vault, output)
                self.assertEqual(output.read_bytes(), b'PRIOR')
                self.assertFalse(list(root.glob('.sb-backup-*')))
                self.assertEqual(outside.read_text(), 'OUTSIDE!!')

    def test_open_race_regular_to_fifo_or_symlink_does_not_read(self):
        for kind in ('fifo', 'symlink'):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as temp:
                root = Path(temp); vault = root / 'vault'; vault.mkdir()
                note = vault / 'note.md'; note.write_text('original!')
                outside = root / 'outside'; outside.write_text('OUTSIDE!!')
                output = root / 'output'; output.write_bytes(b'PRIOR')
                real = os.open
                def opening(path, *args, **kwargs):
                    if Path(path) == note:
                        note.unlink()
                        if kind == 'fifo': os.mkfifo(note)
                        else: note.symlink_to(outside)
                    return real(path, *args, **kwargs)
                with mock.patch.object(backup.os, 'open', opening):
                    with self.assertRaises((ValueError, OSError)): backup.archive(vault, output)
                self.assertEqual(output.read_bytes(), b'PRIOR')

    def test_during_read_mutation_refused(self):
        for kind in ('same_size', 'grow', 'rename'):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as temp:
                root = Path(temp); vault = root / 'vault'; vault.mkdir()
                note = vault / 'note.md'; note.write_text('original!')
                output = root / 'output'; output.write_bytes(b'PRIOR')
                real = backup.CheckedTarFile.addfile
                def addfile(self, info, fileobj=None):
                    result = real(self, info, fileobj)
                    if info.name == './note.md':
                        if kind == 'same_size': note.write_text('replaced!')
                        elif kind == 'grow': note.write_text('longer-than-original')
                        else: note.rename(vault / 'moved.md')
                    return result
                with mock.patch.object(backup.CheckedTarFile, 'addfile', addfile):
                    with self.assertRaises((ValueError, OSError)): backup.archive(vault, output)
                self.assertEqual(output.read_bytes(), b'PRIOR')

    def test_directory_membership_change_during_scan_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); vault = root / 'vault'; vault.mkdir()
            (vault / 'file').write_text('bytes'); output = root / 'output'; output.write_bytes(b'PRIOR')
            real = backup.CheckedTarFile.addfile
            def addfile(self, info, fileobj=None):
                result = real(self, info, fileobj)
                if info.name == './file': (vault / 'late').write_text('late')
                return result
            with mock.patch.object(backup.CheckedTarFile, 'addfile', addfile):
                with self.assertRaisesRegex(ValueError, 'changed'): backup.archive(vault, output)
            self.assertEqual(output.read_bytes(), b'PRIOR')

    def test_static_links_modes_and_exclusions_match_legacy(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); vault = root / 'vault'; vault.mkdir()
            (vault / 'file').write_text('bytes'); (vault / 'file').chmod(0o640)
            os.link(vault / 'file', vault / 'hardlink')
            (vault / 'symbolic').symlink_to('file')
            (vault / 'dangling').symlink_to('missing')
            os.mkfifo(vault / 'fifo')
            for name in backup.EXCLUDED:
                (vault / name).mkdir(); (vault / name / 'secret').write_text('exclude')
            output = root / 'new'; backup.archive(vault, output)
            def filtered(info):
                return None if any(p in backup.EXCLUDED for p in Path(info.name).parts) else info
            with tarfile.open(root / 'legacy', 'w:gz') as t: t.add(vault, arcname='.', filter=filtered)
            def fields(path):
                with tarfile.open(path) as t:
                    return [(i.name, i.type, i.mode, i.size, i.linkname, t.extractfile(i).read() if i.isfile() else None) for i in t.getmembers()]
            self.assertEqual(fields(output), fields(root / 'legacy'))


if __name__ == '__main__': unittest.main()
