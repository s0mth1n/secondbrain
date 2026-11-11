"""Raw capture FD boundary tests. Synthetic files only, not whole-hook safety."""
import datetime
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


class RawCapturePaths(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.vault = self.root / 'vault'
        self.vault.mkdir()
        self.state = self.vault / '.secondbrain'
        self.captures = self.state / 'captures'
        self.outside = self.root / 'synthetic-other'
        self.outside.mkdir()
        self.day = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d') + '.jsonl'
        source = Path(os.environ.get('SB_TEST_SOURCE', ROOT)) / 'execution/harness.py'
        spec = importlib.util.spec_from_file_location('raw_path_harness', source)
        self.h = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.h)

    def tearDown(self):
        self.tmp.cleanup()

    def capture(self):
        return self.h.capture(str(self.vault), 'synthetic', 'session', 'project', 'prompt', 'answer')

    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.outside.iterdir() if p.is_file()}

    def test_absent_read_has_no_effect_and_size_cap_creates_no_daily_file(self):
        self.assertEqual(list(self.h._iter_captures(str(self.vault))), [])
        self.assertFalse(self.state.exists())
        cfg = dict(self.h.DEFAULTS)
        cfg['max_capture_file_bytes'] = 1
        self.assertIsNone(self.h.capture(str(self.vault), 'test', 's', 'p', 'prompt', 'answer', cfg=cfg))
        self.assertFalse((self.captures / self.day).exists())

    def test_fifo_lock_is_refused_without_blocking(self):
        self.state.mkdir()
        os.mkfifo(self.state / 'captures.lock')
        with self.assertRaises(OSError):
            self.capture()
        self.assertFalse(self.captures.exists())

    def test_regular_capture_retry_and_read_still_work(self):
        cid = self.capture()
        before = (self.captures / self.day).read_bytes()
        self.assertEqual(self.capture(), cid)
        self.assertEqual((self.captures / self.day).read_bytes(), before)
        self.assertEqual(list(self.h._iter_captures(str(self.vault)))[0]['id'], cid)

    def test_capture_refuses_linked_state_directory_lock_and_day(self):
        for kind in ('state', 'directory', 'lock', 'day'):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as d:
                vault = Path(d) / 'vault'; vault.mkdir()
                state = vault / '.secondbrain'; captures = state / 'captures'
                sentinel = self.outside / 'sentinel'; sentinel.write_text('SYNTHETIC\n')
                if kind == 'state':
                    state.symlink_to(self.outside, target_is_directory=True)
                else:
                    state.mkdir()
                    if kind == 'directory':
                        captures.symlink_to(self.outside, target_is_directory=True)
                    else:
                        captures.mkdir()
                        (state / 'captures.lock' if kind == 'lock' else captures / self.day).symlink_to(sentinel)
                before = self.snapshot()
                with self.assertRaises(OSError):
                    self.h.capture(str(vault), 'test', 's', 'p', 'prompt', 'answer')
                self.assertEqual(self.snapshot(), before)

    def test_reader_and_dedup_refuse_outside_record(self):
        cid = self.capture()
        data = (self.captures / self.day).read_bytes()
        target = self.outside / 'outside.jsonl'; target.write_bytes(data)
        (self.captures / self.day).unlink()
        (self.captures / self.day).symlink_to(target)
        with self.assertRaises(OSError):
            list(self.h._iter_captures(str(self.vault)))
        with self.assertRaises(OSError):
            self.h._existing_ids(str(self.vault))
        with self.assertRaises(OSError):
            self.capture()
        self.assertEqual(target.read_bytes(), data)
        self.assertTrue(cid)

    def test_fifo_and_hardlink_are_refused_without_blocking(self):
        self.captures.mkdir(parents=True)
        target = self.captures / self.day
        os.mkfifo(target)
        with self.assertRaises(OSError):
            self.capture()
        with self.assertRaises(OSError):
            list(self.h._iter_captures(str(self.vault)))
        target.unlink()
        sentinel = self.outside / 'sentinel'; sentinel.write_text('SYNTHETIC\n')
        os.link(sentinel, target)
        with self.assertRaises(OSError):
            self.capture()
        self.assertEqual(sentinel.read_text(), 'SYNTHETIC\n')

    def test_size_scan_refuses_link_not_in_recent_dedup_window(self):
        self.captures.mkdir(parents=True)
        for name in ('2099-01-01.jsonl', '2099-01-02.jsonl'):
            (self.captures / name).write_text('{}\n')
        sentinel = self.outside / 'sentinel'; sentinel.write_text('SYNTHETIC\n')
        (self.captures / '1900-01-01.jsonl').symlink_to(sentinel)
        with self.assertRaises(OSError):
            self.capture()
        self.assertEqual(sentinel.read_text(), 'SYNTHETIC\n')

    def test_replacing_capture_path_after_open_cannot_redirect_append(self):
        self.capture()
        old_dir = self.state / 'original-captures'
        real = self.h._capture_records
        def swap(dfd, days=None):
            rows = list(real(dfd, days))
            self.captures.rename(old_dir)
            self.captures.symlink_to(self.outside, target_is_directory=True)
            return iter(rows)
        with mock.patch.object(self.h, '_capture_records', side_effect=swap):
            self.h.capture(str(self.vault), 'synthetic', 'another-session', 'project', 'new', 'answer')
        self.assertEqual(list(self.outside.iterdir()), [])
        self.assertEqual(len((old_dir / self.day).read_text().splitlines()), 2)


if __name__ == '__main__':
    unittest.main()
