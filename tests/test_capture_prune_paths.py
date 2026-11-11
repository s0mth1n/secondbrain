"""Manual capture retention refuses redirected paths; synthetic files only."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(os.environ.get('SB_TEST_SOURCE', ROOT))


class CapturePrunePaths(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name)
        self.vault = self.root / 'vault'; self.vault.mkdir()
        self.state = self.vault / '.secondbrain'; self.captures = self.state / 'captures'
        self.outside = self.root / 'synthetic-other'; self.outside.mkdir()
        spec = importlib.util.spec_from_file_location('prune_harness', SOURCE / 'execution/harness.py')
        self.h = importlib.util.module_from_spec(spec); spec.loader.exec_module(self.h)

    def tearDown(self): self.tmp.cleanup()

    def test_cli_refuses_redirected_capture_directory_without_deletion(self):
        self.state.mkdir(); self.captures.symlink_to(self.outside, target_is_directory=True)
        target = self.outside / '2000-01-01.jsonl'; target.write_text('SYNTHETIC\n')
        p = subprocess.run([sys.executable, str(SOURCE/'execution/harness.py'), 'captures', 'prune', '--days', '1'],
                           env={**os.environ,'SECOND_BRAIN_DIR':str(self.vault)}, capture_output=True,text=True,timeout=4)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn('refused', p.stderr)
        self.assertEqual(target.read_text(), 'SYNTHETIC\n')

    def test_state_parent_and_target_aliases_refused_before_any_delete(self):
        self.state.symlink_to(self.outside, target_is_directory=True)
        with self.assertRaises(OSError): self.h.prune_captures(str(self.vault),days=1)
        self.assertEqual(list(self.outside.iterdir()), [])
        self.state.unlink(); self.captures.mkdir(parents=True)
        safe = self.captures/'1999-01-01.jsonl'; safe.write_text('SAFE\n')
        outside = self.outside/'sentinel'; outside.write_text('SYNTHETIC\n')
        alias = self.captures/'2000-01-01.jsonl'; alias.symlink_to(outside)
        with self.assertRaises(OSError): self.h.prune_captures(str(self.vault),days=1)
        self.assertTrue(safe.exists()); self.assertEqual(outside.read_text(),'SYNTHETIC\n')

    def test_hardlink_fifo_targets_refused_without_deletion(self):
        self.captures.mkdir(parents=True)
        target = self.captures/'2000-01-01.jsonl'
        outside = self.outside/'sentinel'; outside.write_text('SYNTHETIC\n')
        for kind in ('fifo','hardlink'):
            with self.subTest(kind=kind):
                if kind=='fifo': os.mkfifo(target)
                else: os.link(outside,target)
                with self.assertRaises(OSError): self.h.prune_captures(str(self.vault),days=1)
                self.assertTrue(target.exists()); target.unlink()
        self.assertEqual(outside.read_text(),'SYNTHETIC\n')

    def test_missing_directory_no_effect_and_normal_retention_unchanged(self):
        self.assertEqual(self.h.prune_captures(str(self.vault), days=1), [])
        self.assertFalse(self.state.exists())
        self.captures.mkdir(parents=True)
        for name in ('2000-01-01.jsonl','2999-01-01.jsonl','notes.txt'):
            (self.captures/name).write_text('SYNTHETIC\n')
        self.assertEqual(self.h.prune_captures(str(self.vault),days=1),['2000-01-01.jsonl'])
        self.assertTrue((self.captures/'2999-01-01.jsonl').exists())
        self.assertTrue((self.captures/'notes.txt').exists())

    def test_directory_replacement_does_not_redirect_relative_unlink(self):
        self.captures.mkdir(parents=True)
        (self.captures/'2000-01-01.jsonl').write_text('OLD\n')
        outside = self.outside/'2000-01-01.jsonl'; outside.write_text('SYNTHETIC\n')
        old = self.state/'old-captures'; unlink=os.unlink; swapped=[]
        def swap(name,**kwargs):
            if name=='2000-01-01.jsonl' and not swapped:
                swapped.append(True); self.captures.rename(old)
                self.captures.symlink_to(self.outside,target_is_directory=True)
            return unlink(name,**kwargs)
        with mock.patch.object(self.h.os,'unlink',side_effect=swap):
            self.assertEqual(self.h.prune_captures(str(self.vault),days=1),['2000-01-01.jsonl'])
        self.assertEqual(outside.read_text(),'SYNTHETIC\n')
        self.assertFalse((old/'2000-01-01.jsonl').exists())


if __name__=='__main__': unittest.main()
