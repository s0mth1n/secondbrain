"""Auto-wire plans semantic links only; source body bytes stay unchanged."""
import contextlib
import importlib.util
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

EXEC = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(EXEC))
spec = importlib.util.spec_from_file_location('suggest_safe_tests', EXEC / 'suggest-links.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class SuggestWireSafety(unittest.TestCase):
    def fixture(self, root, metadata=b'title: Sample\nlinks: []\n', body=b'  Body\r\nkeep\r\n\n'):
        notes = root / 'brain/notes'; notes.mkdir(parents=True, exist_ok=True)
        target = notes / 'target.md'; target.write_bytes(b'---\ntitle: Target\n---\nTarget')
        note = notes / 'source.md'; note.write_bytes(b'---\n' + metadata + b'---\n' + body)
        return note, {'path': 'brain/notes/target.md', 'predicate': 'related_to', 'slug': 'target', 'title': 'Target'}

    def test_actual_insert_preserves_body_and_other_metadata(self):
        import yaml
        for metadata in (b'title: Sample\nlinks: []\n', b'title: Sample\n', b'title: Sample\nlinks:\n  - target: existing\n    rel: references\nnext: keep\n', b'title: Sample\nlinks:\n  - target: existing\n    rel: references\n'):
            for body in (b'  Body\r\nkeep\r\n\n', b'', 'café\n'.encode()):
                with self.subTest(metadata=metadata, body=body), tempfile.TemporaryDirectory() as temp:
                    root = Path(temp); note, suggestion = self.fixture(root, metadata, body)
                    original = note.read_bytes()
                    with contextlib.redirect_stdout(io.StringIO()):
                        self.assertTrue(mod.auto_wire_note(str(note), str(root), [suggestion], dry_run=True))
                    self.assertEqual(note.read_bytes(), original)
                    with contextlib.redirect_stdout(io.StringIO()):
                        self.assertTrue(mod.auto_wire_note(str(note), str(root), [suggestion]))
                    changed = note.read_bytes()
                    self.assertEqual(changed.split(b'\n---\n', 1)[1], body)
                    data = yaml.safe_load(changed.split(b'\n---\n', 1)[0][4:])
                    self.assertEqual(data['title'], 'Sample')
                    self.assertEqual(data['links'][-1], {'target': suggestion['path'], 'rel': suggestion['predicate']})
                    self.assertFalse(mod.auto_wire_note(str(note), str(root), [suggestion]))
                    self.assertEqual(note.read_bytes(), changed)

    def test_unsafe_metadata_suggestions_and_paths_refuse(self):
        shapes = (b'title: Duplicate\ntitle: Lost\n', b'links: null\n', b'links: [{target: existing}]\n', b'links: [] # keep\n', b'links:\n  - target: true\n')
        for metadata in shapes:
            with self.subTest(metadata=metadata), tempfile.TemporaryDirectory() as temp:
                root = Path(temp); note, suggestion = self.fixture(root, metadata)
                original = note.read_bytes()
                with self.assertRaises(ValueError): mod.auto_wire_note(str(note), str(root), [suggestion])
                self.assertEqual(note.read_bytes(), original)
        for value in ('../outside.md', '/tmp/outside.md', 'brain/../target.md', 'brain/missing.md'):
            with self.subTest(value=value), tempfile.TemporaryDirectory() as temp:
                root = Path(temp); note, suggestion = self.fixture(root); suggestion['path'] = value
                original = note.read_bytes()
                with self.assertRaises((ValueError, OSError)): mod.auto_wire_note(str(note), str(root), [suggestion])
                self.assertEqual(note.read_bytes(), original)

    def test_actual_all_caller_preflights_before_first_write(self):
        for dry_run in (False, True):
            with self.subTest(dry_run=dry_run), tempfile.TemporaryDirectory() as temp:
                root = Path(temp); note, suggestion = self.fixture(root)
                bad = note.with_name('z.md'); bad.write_bytes(b'---\nlinks: null\n---\nBad')
                before = {p: p.read_bytes() for p in (note, bad)}
                db = root / 'test.db'; db.touch()
                argv = ['suggest-links.py', '--all', '--auto-wire', '--min-links', '99'] + (['--dry-run'] if dry_run else [])
                with mock.patch.object(mod, 'VAULT_DIR', root), mock.patch.object(mod, 'FTS_DB', str(db)), mock.patch.object(mod.sqlite3, 'connect'), mock.patch.object(mod, 'suggest_for_note', side_effect=lambda conn, path, vault, **kw: [] if Path(path).name == 'target.md' else [{**suggestion, 'score': 1}]), mock.patch.object(sys, 'argv', argv), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    result = mod.main()
                self.assertEqual(result, 1)
                self.assertEqual({p: p.read_bytes() for p in before}, before)
                self.assertFalse(list(root.rglob('.sb-repair-*')))

    def test_single_caller_dry_run_never_invokes_shell_cleanup(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); note, suggestion = self.fixture(root)
            original = note.read_bytes(); db = root / 'test.db'; db.touch()
            with mock.patch.object(mod, 'VAULT_DIR', root), mock.patch.object(mod, 'FTS_DB', str(db)), mock.patch.object(mod.sqlite3, 'connect'), mock.patch.object(mod, 'suggest_for_note', return_value=[{**suggestion, 'shared_tags': [], 'score': 1}]), mock.patch.object(mod.os, 'system') as shell, mock.patch.object(sys, 'argv', ['suggest-links.py', str(note), '--auto-wire', '--dry-run']), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(mod.main(), 0)
                shell.assert_not_called()
            self.assertEqual(note.read_bytes(), original)


if __name__ == '__main__':
    unittest.main()
