"""Refuse unframed daily capture tails without destroying retained bytes."""
import datetime
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class CaptureFraming(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.vault = Path(self.tmp.name)
        self.directory = self.vault / '.secondbrain/captures'
        self.directory.mkdir(parents=True)
        self.day = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d') + '.jsonl'
        self.path = self.directory / self.day
        source = Path(os.environ.get('SB_TEST_SOURCE', ROOT)) / 'execution/harness.py'
        spec = importlib.util.spec_from_file_location('framing_harness', source)
        self.h = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.h)

    def tearDown(self):
        self.tmp.cleanup()

    def capture(self):
        return self.h.capture(str(self.vault), 'synthetic', 'session', 'project', 'prompt', 'answer')

    def test_unframed_partial_or_complete_record_refused_without_edit(self):
        for tail in (b'{"id":"partial', b'{"id":"old-complete"}', b' ', b'\r'):
            with self.subTest(tail=tail):
                self.path.write_bytes(tail)
                with self.assertRaisesRegex(ValueError, 'unframed capture tail'):
                    self.capture()
                self.assertEqual(self.path.read_bytes(), tail)

    def test_complete_unframed_duplicate_does_not_acknowledge_retry(self):
        cid = self.capture()
        unframed = self.path.read_bytes().rstrip(b'\n')
        self.path.write_bytes(unframed)
        with self.assertRaisesRegex(ValueError, 'unframed capture tail'):
            self.capture()
        self.assertEqual(self.path.read_bytes(), unframed)
        self.assertTrue(cid)

    def test_framed_old_bytes_preserved_new_id_retrievable_and_retry_exact(self):
        for prefix in (b'', b'{"id":"old"}\n', b'{"id":"partial\n', b'\n'):
            with self.subTest(prefix=prefix):
                self.path.write_bytes(prefix)
                cid = self.capture()
                after = self.path.read_bytes()
                self.assertTrue(after.startswith(prefix))
                self.assertTrue(after.endswith(b'\n'))
                records = list(self.h._iter_captures(str(self.vault)))
                self.assertEqual(sum(r.get('id') == cid for r in records), 1)
                self.assertEqual(self.capture(), cid)
                self.assertEqual(self.path.read_bytes(), after)

    def test_tail_refusal_precedes_cap_skip_and_preserves_file(self):
        original = b'{"id":"incomplete'
        self.path.write_bytes(original)
        cfg = dict(self.h.DEFAULTS)
        cfg['max_capture_file_bytes'] = 1
        with self.assertRaisesRegex(ValueError, 'unframed capture tail'):
            self.h.capture(str(self.vault), 'test', 's', 'p', 'prompt', cfg=cfg)
        self.assertEqual(self.path.read_bytes(), original)


if __name__ == '__main__':
    unittest.main()
