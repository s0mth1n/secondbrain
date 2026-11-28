"""Canonical hard duplicate checks read one bounded-open regular target."""
import importlib.util
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

EXEC = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(EXEC))
spec = importlib.util.spec_from_file_location('source_dedup', EXEC / 'dedup.py')
dedup = importlib.util.module_from_spec(spec); spec.loader.exec_module(dedup)


class DedupSourceTests(unittest.TestCase):
    def test_title_bytes_differential_preserves_legacy_and_file_symlinks(self):
        cases = [b'plain', b'---\ntitle: Last\n---\nbody', b'---\ntitle: First\ntitle: Last\n---\n', b'---\r\ntitle: CRLF\r\n---\r\n', b'---\ntitle:\n---\n', b'---\ntitle: bad\n', b'\xef\xbb\xbf---\ntitle: BOM\n---\n', b'---\ntitle: Caf\xc3\xa9\n---\n', b'---\ntitle: bad\xffutf\n---\n', b"---\ntitle: 'O'Brien'\n---\n"]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); vault = root / 'vault'; vault.mkdir()
            for index, data in enumerate(cases):
                with self.subTest(index=index):
                    note = vault / 'leaf.md'; note.write_bytes(data)
                    legacy = note.read_text(encoding='utf-8', errors='ignore')
                    self.assertEqual(dedup._read_canonical_title_source(note), legacy)
                    outside = root / 'outside'; outside.write_bytes(data)
                    note.unlink(); note.symlink_to(outside)
                    self.assertEqual(dedup._read_canonical_title_source(note), legacy)
                    note.unlink()
            (vault / 'outside-link.md').symlink_to(outside)
            # Last case: outside file symlink was historically followed.
            self.assertEqual(dedup._fs_title_scan(str(vault), dedup.normalize_title("O'Brien"))[0]['path'], 'outside-link.md')
            hidden = vault / '.hidden'; hidden.mkdir(); os.mkfifo(hidden / 'ignored.md')
            dotvenv = vault / '.venv'; dotvenv.mkdir(); os.mkfifo(dotvenv / 'ignored.md')
            target = root / 'dir'; target.mkdir(); os.mkfifo(target / 'not-followed.md'); (vault / 'dirlink').symlink_to(target, target_is_directory=True)
            self.assertEqual(len(dedup._fs_title_scan(str(vault), dedup.normalize_title("O'Brien"))), 1)

    def test_special_missing_and_unreadable_refuse_pathfully(self):
        for kind in ('fifo', 'socket', 'dangling', 'directory_link', 'permission'):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as temp:
                root = Path(temp); note = root / 'leaf.md'; sock = None
                if kind == 'fifo': os.mkfifo(note)
                elif kind == 'socket': sock = socket.socket(socket.AF_UNIX); sock.bind(str(note))
                elif kind == 'dangling': note.symlink_to(root / 'absent')
                elif kind == 'directory_link': note.symlink_to(root, target_is_directory=True)
                else: note.write_text('title'); note.chmod(0)
                try:
                    with self.assertRaisesRegex(ValueError, 'leaf.md'): dedup._read_canonical_title_source(note)
                finally:
                    if sock: sock.close()

    def test_substitution_at_open_and_after_read_refuses(self):
        for phase in ('open', 'after_read'):
            for kind in ('fifo', 'symlink', 'regular'):
                with self.subTest(phase=phase, kind=kind), tempfile.TemporaryDirectory() as temp:
                    root = Path(temp); note = root / 'leaf.md'; note.write_text('original')
                    outside = root / 'outside'; outside.write_text('outside')
                    opened = False; changed = False; real_open = os.open; real_fstat = os.fstat
                    def change():
                        nonlocal changed
                        if changed: return
                        changed = True; note.unlink()
                        if kind == 'fifo': os.mkfifo(note)
                        elif kind == 'symlink': note.symlink_to(outside)
                        else: note.write_text('new')
                    def opening(path, *args, **kwargs):
                        nonlocal opened
                        if Path(path) == note:
                            if phase == 'open': change()
                            opened = True
                        return real_open(path, *args, **kwargs)
                    count = 0
                    def inspected(fd):
                        nonlocal count
                        value = real_fstat(fd)
                        if opened:
                            count += 1
                            if phase == 'after_read' and count == 2: change()
                        return value
                    with mock.patch.object(dedup.os, 'open', opening), mock.patch.object(dedup.os, 'fstat', inspected):
                        with self.assertRaisesRegex(ValueError, 'leaf.md'): dedup._read_canonical_title_source(note)
                    self.assertEqual(outside.read_text(), 'outside')

    def test_actual_cli_capture_fifo_refuses_and_does_not_hold_lock(self):
        import fcntl
        for force in (False, True):
            with self.subTest(force=force), tempfile.TemporaryDirectory() as temp:
                root = Path(temp); (root / 'brain/notes').mkdir(parents=True); os.mkfifo(root / 'brain/notes/stuck.md')
                # Sparse existing DB bypasses index setup and reaches the same
                # canonical scan before/inside lock. No fixture mock of scan.
                import sqlite3
                (root / '.secondbrain').mkdir(); sqlite3.connect(root / '.secondbrain/vault.fts5.db').close()
                cmd = [sys.executable, str(EXEC / 'store.py'), '--vault', temp, 'capture', 'note', 'new', '--title', 'Unrelated', '--body', 'never written']
                if force: cmd.append('--force')
                result = subprocess.run(cmd, capture_output=True, text=True, timeout=3)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn('stuck.md', result.stdout)
                self.assertFalse((root / 'brain/notes/new.md').exists())
                fd = os.open(root / '.secondbrain/write.lock', os.O_CREAT | os.O_RDWR, 0o600)
                try: fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                finally: os.close(fd)


if __name__ == '__main__': unittest.main()
