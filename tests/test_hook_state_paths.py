"""Descriptor-scoped generic hook state/log checks with synthetic files only."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(os.environ.get('SB_TEST_SOURCE', ROOT))


class HookStatePaths(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.vault = self.root / 'vault'; self.vault.mkdir()
        self.outside = self.root / 'synthetic-other'; self.outside.mkdir()
        self.state = self.vault / '.secondbrain'
        spec = importlib.util.spec_from_file_location('state_path_harness', SOURCE / 'execution/harness.py')
        self.h = importlib.util.module_from_spec(spec); spec.loader.exec_module(self.h)

    def tearDown(self):
        self.tmp.cleanup()

    def cli(self, event='prompt', session_id='s'):
        return subprocess.run([sys.executable, str(SOURCE / 'execution/harness.py'), 'hook',
                               '--vault', str(self.vault), '--event', event],
                              input=json.dumps({'session_id':session_id, 'prompt':'synthetic-u', 'assistant':'synthetic-a'}),
                              capture_output=True, text=True, timeout=4)

    def test_cli_symlinked_state_never_creates_outside_state_or_log(self):
        self.state.symlink_to(self.outside, target_is_directory=True)
        for event in ('prompt', 'turn_end', 'session_start'):
            with self.subTest(event=event):
                result = self.cli(event)
                self.assertEqual(result.returncode, 0)
                self.assertEqual(list(self.outside.rglob('*')), [])

    def test_anonymous_hook_refuses_redirected_root_before_other_work(self):
        self.state.symlink_to(self.outside, target_is_directory=True)
        for event in ('prompt', 'session_start', 'turn_end', 'pre_compress'):
            with self.subTest(event=event):
                result = self.cli(event, session_id='')
                self.assertEqual(result.returncode, 0)
                self.assertEqual(list(self.outside.rglob('*')), [])

    def test_cli_symlinked_state_directory_and_locks_refused(self):
        self.state.mkdir()
        (self.state / 'hook-state').symlink_to(self.outside, target_is_directory=True)
        result = self.cli()
        self.assertEqual(result.returncode, 0)
        self.assertEqual(list(self.outside.iterdir()), [])
        (self.state / 'hook-state').unlink()
        sentinel = self.outside / 'sentinel'; sentinel.write_text('SYNTHETIC\n')
        (self.state / 'hook-state.lock').unlink()
        (self.state / 'hook-state.lock').symlink_to(sentinel)
        result = self.cli()
        self.assertEqual(result.returncode, 0)
        self.assertEqual(sentinel.read_text(), 'SYNTHETIC\n')

    def test_load_and_save_refuse_linked_state_record(self):
        directory = self.state / 'hook-state'; directory.mkdir(parents=True)
        target = self.outside / 'state.json'; target.write_text('{"last_prompt":"OUTSIDE"}')
        name = Path(self.h._state_path(str(self.vault), 's')).name
        (directory / name).symlink_to(target)
        self.assertEqual(self.h._load_state(str(self.vault), 's'), {})
        with self.assertRaises(OSError):
            self.h._save_state(str(self.vault), 's', {'last_prompt':'new'})
        self.assertEqual(target.read_text(), '{"last_prompt":"OUTSIDE"}')
        self.assertTrue((directory / name).is_symlink())

    def test_log_link_fifo_and_hardlink_refused_without_outside_write(self):
        self.state.mkdir()
        target = self.outside / 'sentinel'; target.write_text('SYNTHETIC\n')
        log = self.state / 'hook.log'
        for variant in ('link', 'fifo', 'hardlink'):
            with self.subTest(variant=variant):
                if variant == 'link': log.symlink_to(target)
                elif variant == 'fifo': os.mkfifo(log)
                else: os.link(target, log)
                self.h._log(str(self.vault), 'fixed error')
                self.assertEqual(target.read_text(), 'SYNTHETIC\n')
                log.unlink()

    def test_log_rotation_refuses_linked_backup_and_normal_rotation_works(self):
        self.state.mkdir()
        log = self.state / 'hook.log'; log.write_text('x' * 20)
        target = self.outside / 'sentinel'; target.write_text('SYNTHETIC\n')
        backup = self.state / 'hook.log.1'; backup.symlink_to(target)
        with mock.patch.dict(self.h.DEFAULTS, {'max_log_bytes':10}):
            self.h._log(str(self.vault), 'fixed error')
        self.assertEqual(target.read_text(), 'SYNTHETIC\n')
        self.assertEqual(log.read_text(), 'x' * 20)
        backup.unlink()
        with mock.patch.dict(self.h.DEFAULTS, {'max_log_bytes':10}):
            self.h._log(str(self.vault), 'fixed error')
        self.assertEqual(backup.read_text(), 'x' * 20)
        self.assertIn('fixed error', log.read_text())

    def test_state_directory_swap_does_not_redirect_atomic_save(self):
        self.h._save_state(str(self.vault), 's', {'value':'old'})
        directory = self.state / 'hook-state'; old = self.state / 'old-state'
        original = os.replace
        def swap(src, dst, **kwargs):
            directory.rename(old); directory.symlink_to(self.outside, target_is_directory=True)
            return original(src, dst, **kwargs)
        with mock.patch.object(self.h.os, 'replace', side_effect=swap):
            self.h._save_state(str(self.vault), 's', {'value':'new'})
        self.assertEqual(list(self.outside.iterdir()), [])
        name = Path(self.h._state_path(str(self.vault), 's')).name
        self.assertEqual(json.loads((old / name).read_text()), {'value':'new'})

    def test_lock_fifo_refuses_without_waiting_and_prune_never_follows_link(self):
        self.state.mkdir(); os.mkfifo(self.state / 'hook-state.lock')
        with self.assertRaises(OSError):
            with self.h._lock(str(self.vault), 'hook-state.lock'): pass
        directory = self.state / 'hook-state'; directory.mkdir()
        target = self.outside / 'old.json'; target.write_text('SYNTHETIC\n')
        os.utime(target, (0,0)); (directory / 'old.json').symlink_to(target)
        self.h._prune_state(str(self.vault))
        self.assertEqual(target.read_text(), 'SYNTHETIC\n')
        self.assertTrue((directory / 'old.json').is_symlink())


if __name__ == '__main__':
    unittest.main()
