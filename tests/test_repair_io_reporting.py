"""Staging failures leave destinations intact; replace failures report prefix."""
import contextlib
import importlib.util
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

SPEC = importlib.util.spec_from_file_location('repair_io_tests',
    Path(__file__).resolve().parents[1] / 'execution/repair_io.py')
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)


class RepairIOReports(unittest.TestCase):
    def fixture(self, root):
        plans = []
        for name in ('a.md', 'b.md', 'c.md'):
            note = root / name
            note.write_bytes(b'old')
            plans.append((note, b'old', b'new', ['repair']))
        return plans

    def apply(self, plans, root):
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr), contextlib.redirect_stdout(io.StringIO()):
            success = mod.apply_plans(plans, root)
        self.assertFalse(list(root.rglob('.sb-repair-*')))
        return success, stderr.getvalue()

    def test_second_replace_failure_reports_applied_prefix(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plans = self.fixture(root)
            replace = os.replace
            def fail_second(source, destination):
                if destination.name == 'b.md':
                    raise OSError('injected replace failure')
                return replace(source, destination)
            with mock.patch.object(mod.os, 'replace', fail_second):
                success, report = self.apply(plans, root)
            self.assertFalse(success)
            self.assertEqual([p.read_bytes() for p, _, _, _ in plans], [b'new', b'old', b'old'])
            for expected in ('WRITTEN: a.md', 'REPLACE OUTCOME UNVERIFIED: b.md',
                             'NOT REPLACED BY THIS RUN: c.md', 'no rollback performed'):
                self.assertIn(expected, report)

    def test_staging_failure_preserves_all_destinations(self):
        for operation in ('stage', 'fsync'):
            with self.subTest(operation=operation), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                plans = self.fixture(root)
                target = mod if operation == 'stage' else mod.os
                with mock.patch.object(target, operation, side_effect=OSError('disk failure')):
                    success, report = self.apply(plans, root)
                self.assertFalse(success)
                self.assertEqual([p.read_bytes() for p, _, _, _ in plans], [b'old'] * 3)
                self.assertIn('No destination writes attempted', report)

    def test_readonly_directory_symlink_and_changed_source_refused(self):
        for shape in ('readonly', 'directory', 'symlink', 'changed'):
            with self.subTest(shape=shape), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                plans = self.fixture(root)
                bad = plans[1][0]
                if shape == 'readonly':
                    bad.chmod(0o444)
                elif shape == 'directory':
                    bad.unlink(); bad.mkdir()
                elif shape == 'symlink':
                    bad.unlink(); bad.symlink_to(root / 'a.md')
                else:
                    bad.write_bytes(b'changed')
                with mock.patch.object(mod.os, 'replace') as replace:
                    success, report = self.apply(plans, root)
                    replace.assert_not_called()
                self.assertFalse(success)
                self.assertEqual(plans[0][0].read_bytes(), b'old')
                self.assertEqual(plans[2][0].read_bytes(), b'old')
                self.assertIn('b.md', report)
                self.assertNotIn('Traceback', report)

    def test_hardlinks_special_bits_and_xattrs_refuse_before_replacement(self):
        for shape in ('hardlink', 'setuid', 'setgid', 'sticky', 'xattr', 'xattr-error'):
            with self.subTest(shape=shape), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                plans = self.fixture(root)
                note = plans[1][0]
                if shape == 'hardlink':
                    os.link(note, root / 'alias.md')
                elif shape in ('setuid', 'setgid', 'sticky'):
                    note.chmod(0o644 | {'setuid': 0o4000, 'setgid': 0o2000, 'sticky': 0o1000}[shape])
                elif shape == 'xattr':
                    os.setxattr(note, 'user.test-repair', b'preserve me')
                inspector = contextlib.nullcontext()
                if shape == 'xattr-error':
                    inspector = mock.patch.object(mod.os, 'listxattr', side_effect=PermissionError('cannot inspect metadata'))
                with inspector, mock.patch.object(mod.os, 'replace') as replace:
                    success, report = self.apply(plans, root)
                    replace.assert_not_called()
                self.assertFalse(success)
                self.assertEqual([p.read_bytes() for p, _, _, _ in plans], [b'old'] * 3)
                self.assertNotIn('Traceback', report)
                if shape == 'xattr':
                    self.assertEqual(os.getxattr(note, 'user.test-repair'), b'preserve me')

    def test_owner_or_group_mismatch_refused(self):
        for field in ('uid', 'gid'):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                plans = self.fixture(root)
                function = 'geteuid' if field == 'uid' else 'getegid'
                current = getattr(os, function)()
                with mock.patch.object(mod.os, function, return_value=current + 12345), mock.patch.object(mod.os, 'replace') as replace:
                    success, report = self.apply(plans, root)
                    replace.assert_not_called()
                self.assertFalse(success)
                self.assertIn('ownership', report)

    def test_staged_inherited_metadata_refused_and_cleaned(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plans = self.fixture(root)
            stage = mod.stage
            def inherited(*args):
                with mock.patch.object(mod.os, 'listxattr', return_value=['system.posix_acl_access']):
                    return stage(*args)
            with mock.patch.object(mod, 'stage', inherited), mock.patch.object(mod.os, 'replace') as replace:
                success, report = self.apply(plans, root)
                replace.assert_not_called()
            self.assertFalse(success)
            self.assertIn('inherited extended metadata', report)
            self.assertEqual([p.read_bytes() for p, _, _, _ in plans], [b'old'] * 3)

    def test_success_preserves_mode_and_replaces_complete_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plans = self.fixture(root)
            plans[0][0].chmod(0o640)
            success, report = self.apply(plans, root)
            self.assertTrue(success, report)
            self.assertEqual([p.read_bytes() for p, _, _, _ in plans], [b'new'] * 3)
            self.assertEqual(plans[0][0].stat().st_mode & 0o777, 0o640)

    def test_change_while_staging_refuses_before_first_replace(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plans = self.fixture(root)
            stage = mod.stage
            def change_last(note, replacement, mode):
                result = stage(note, replacement, mode)
                if note.name == 'c.md':
                    plans[0][0].write_bytes(b'outside change')
                return result
            with mock.patch.object(mod, 'stage', change_last), mock.patch.object(mod.os, 'replace') as replace:
                success, report = self.apply(plans, root)
                replace.assert_not_called()
            self.assertFalse(success)
            self.assertEqual(plans[0][0].read_bytes(), b'outside change')
            self.assertEqual(plans[1][0].read_bytes(), b'old')


if __name__ == '__main__':
    unittest.main()
