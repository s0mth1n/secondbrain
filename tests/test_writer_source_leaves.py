"""Writer source rechecks use one regular no-follow/nonblocking descriptor."""
import contextlib
import importlib.util
import io
import multiprocessing
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest import mock

SPEC = importlib.util.spec_from_file_location('writer_source_tests',
    Path(__file__).resolve().parents[1] / 'execution/repair_io.py')
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)


def replacement_probe(shape, phase, timing, result):
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        note = root / 'note.md'
        note.write_bytes(b'old')
        other = root / 'other'
        other.write_bytes(b'old')
        real_open, real_attrs = os.open, os.listxattr
        calls = 0
        handle = None
        def change():
            nonlocal handle
            note.unlink()
            if shape == 'fifo':
                os.mkfifo(note)
            elif shape == 'symlink':
                note.symlink_to(other)
            elif shape == 'directory':
                note.mkdir()
            elif shape == 'socket':
                handle = socket.socket(socket.AF_UNIX)
                handle.bind(str(note))
            elif shape == 'regular':
                note.write_bytes(b'old')
            else:
                raise AssertionError(shape)
        def opening(path, flags, *args, **kwargs):
            nonlocal calls
            if Path(path) == note:
                calls += 1
                if calls == phase and timing == 'open':
                    change()
            return real_open(path, flags, *args, **kwargs)
        def attrs(path, *args, **kwargs):
            values = real_attrs(path, *args, **kwargs)
            if calls == phase and timing == 'metadata':
                change()
            return values
        try:
            stderr = io.StringIO()
            with mock.patch.object(mod.os, 'open', opening), mock.patch.object(mod.os, 'listxattr', attrs), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(stderr):
                success = mod.apply_plans([(note, b'old', b'new', ['repair'])], root)
            assert not success, (shape, phase, timing, stderr.getvalue())
            assert 'No destination writes attempted' in stderr.getvalue(), stderr.getvalue()
            assert other.read_bytes() == b'old'
            assert not list(root.glob('.sb-repair-*'))
            if shape == 'regular':
                assert note.read_bytes() == b'old'
            result.send(None)
        except BaseException as exc:
            result.send(repr(exc))
        finally:
            if handle is not None:
                handle.close()
            result.close()


class WriterSourceLeaves(unittest.TestCase):
    def test_leaf_swaps_refuse_bounded_at_all_three_rechecks(self):
        ctx = multiprocessing.get_context('fork')
        for timing in ('open', 'metadata'):
            shapes = ('fifo', 'symlink', 'directory', 'socket') if timing == 'open' else ('fifo', 'symlink', 'directory', 'socket', 'regular')
            for phase in (1, 2, 3):
                for shape in shapes:
                    with self.subTest(timing=timing, phase=phase, shape=shape):
                        parent, child = ctx.Pipe(duplex=False)
                        proc = ctx.Process(target=replacement_probe, args=(shape, phase, timing, child))
                        proc.start()
                        child.close()
                        proc.join(2)
                        if proc.is_alive():
                            proc.terminate(); proc.join()
                            self.fail('Writer recheck blocked')
                        self.assertEqual(proc.exitcode, 0)
                        self.assertTrue(parent.poll(), 'No probe result')
                        self.assertIsNone(parent.recv())
                        parent.close()

    def test_metadata_inspection_uses_read_descriptor(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            note = root / 'note.md'
            note.write_bytes(b'old')
            real = os.listxattr
            seen = []
            def inspect(fd):
                self.assertIsInstance(fd, int)
                seen.append(os.fstat(fd).st_ino)
                return real(fd)
            with mock.patch.object(mod.os, 'listxattr', inspect):
                mode = mod.check_source(note, b'old', root)
            self.assertEqual(seen, [note.stat().st_ino])
            self.assertEqual(mode, note.stat().st_mode & 0o777)


if __name__ == '__main__':
    unittest.main()
