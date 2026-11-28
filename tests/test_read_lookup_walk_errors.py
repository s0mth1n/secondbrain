"""An incomplete alias scan cannot establish a unique note identity."""
from pathlib import Path
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(EXEC))
import store


class ReadLookupWalkErrorTests(unittest.TestCase):
    def test_unreadable_directory_refuses_alias_and_stem_but_exact_path_still_reads(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            note = root / 'good.md'
            note.write_text('---\ntitle: Shared Alias\n---\nVisible')
            blocked = root / 'blocked'
            blocked.mkdir()
            (blocked / 'other.md').write_text('---\ntitle: Shared Alias\nwiki_key: good\n---\nOther')
            blocked.chmod(0)
            try:
                for query in ('Shared Alias', 'good', 'absent'):
                    with self.subTest(query=query):
                        with self.assertRaisesRegex(store.ReadUnverifiedError, 'blocked'):
                            store.read_note(tmp, query)
                self.assertEqual(store.read_note(tmp, 'good.md')['content'], note.read_text())
            finally:
                blocked.chmod(0o700)
            for query in ('Shared Alias', 'good'):
                with self.assertRaisesRegex(ValueError, 'ambiguous note'):
                    store.read_note(tmp, query)

    def test_unreadable_vault_root_is_unverified_not_not_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'vault'
            root.mkdir()
            root.chmod(0)
            try:
                with self.assertRaises(store.ReadUnverifiedError):
                    store.read_note(str(root), 'Alias')
            finally:
                root.chmod(0o700)

    def test_excluded_directories_and_directory_symlinks_remain_outside_lookup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'good.md').write_text('---\ntitle: Shared Alias\n---\nVisible')
            blocked = []
            for name in ('.hidden', '.venv'):
                folder = root / name
                folder.mkdir()
                (folder / 'other.md').write_text('---\ntitle: Shared Alias\n---\nOther')
                folder.chmod(0)
                blocked.append(folder)
            (root / 'linked-directory').symlink_to(blocked[0], target_is_directory=True)
            try:
                self.assertEqual(store.read_note(tmp, 'Shared Alias')['path'], 'good.md')
            finally:
                for folder in blocked:
                    folder.chmod(0o700)


if __name__ == '__main__':
    unittest.main()
