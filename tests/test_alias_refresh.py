"""Global alias changes require re-reading unchanged graph sources."""
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'


class AliasRefreshTests(unittest.TestCase):
    def note(self, root, rel, body='Body', alias=None):
        p = root / rel; p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text('---\ntitle: Note\n' + (f'wiki_key: {alias}\n' if alias else '') + '---\n' + body)
        return p

    def cli(self, root, *args):
        return subprocess.run([sys.executable, str(EXEC / 'indexer.py'), *args, str(root)], capture_output=True, text=True, timeout=8)

    def edges(self, root):
        with sqlite3.connect(root / '.secondbrain/vault.fts5.db') as c:
            return c.execute('SELECT source_path,target_path FROM edges ORDER BY 1,2').fetchall()

    def test_duplicate_creation_upsert_refuses_old_binding_then_qualified_retry(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); self.note(root, 'brain/a/shared.md'); source = self.note(root, 'brain/source.md', '[[shared]]')
            self.assertEqual(self.cli(root, '--rebuild').returncode, 0)
            prior = self.edges(root); duplicate = self.note(root, 'brain/b/shared.md')
            p = self.cli(root, '--upsert', str(duplicate))
            self.assertEqual(p.returncode, 3, p.stderr)
            self.assertIn('Ambiguous link', p.stderr)
            self.assertEqual(self.edges(root), prior)
            source.write_text(source.read_text().replace('[[shared]]', '[[brain/a/shared.md]]'))
            p = self.cli(root, '--upsert', str(duplicate))
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn('Vault-wide', p.stdout)
            self.assertEqual(self.edges(root), prior)

    def test_unique_alias_retarget_updates_unchanged_source_cli_and_hygiene(self):
        for route in ['cli', 'hygiene']:
            with self.subTest(route=route), tempfile.TemporaryDirectory() as temp:
                root = Path(temp); old = self.note(root, 'brain/a.md', alias='chosen'); new = self.note(root, 'brain/b.md')
                source = self.note(root, 'brain/source.md', '[[chosen]]')
                self.assertEqual(self.cli(root, '--rebuild').returncode, 0)
                before = source.stat().st_mtime_ns
                self.note(root, 'brain/a.md', alias='retired'); self.note(root, 'brain/b.md', alias='chosen')
                if route == 'cli': p = self.cli(root, '--upsert', str(new))
                else: p = subprocess.run(['bash', str(EXEC / 'clean-vault-body.sh')], env=dict(os.environ, SECOND_BRAIN_DIR=temp), capture_output=True, text=True, timeout=8)
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                self.assertEqual(source.stat().st_mtime_ns, before)
                self.assertEqual(self.edges(root), [('brain/source.md', 'brain/b.md')])

    def test_renamed_target_and_removed_target_refresh_unchanged_sources(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); old = self.note(root, 'brain/a.md', alias='chosen'); source = self.note(root, 'brain/source.md', '[[chosen]]')
            self.assertEqual(self.cli(root, '--rebuild').returncode, 0)
            new = root / 'brain/renamed.md'; old.rename(new)
            self.assertEqual(self.cli(root, '--upsert', str(new)).returncode, 0)
            self.assertEqual(self.edges(root), [('brain/source.md', 'brain/renamed.md')])
            new.unlink()
            self.assertEqual(self.cli(root, '--upsert', str(source)).returncode, 0)
            self.assertEqual(self.edges(root), [])

    def test_delete_remains_row_local_not_alias_refresh(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); old = self.note(root, 'brain/a.md', alias='chosen'); other = self.note(root, 'brain/b.md')
            self.note(root, 'brain/source.md', '[[chosen]]'); self.assertEqual(self.cli(root, '--rebuild').returncode, 0)
            old.unlink(); self.note(root, 'brain/b.md', alias='chosen')
            self.assertEqual(self.cli(root, '--delete', str(old)).returncode, 0)
            self.assertEqual(self.edges(root), [])
            self.assertEqual(self.cli(root, '--upsert', str(other)).returncode, 0)
            self.assertEqual(self.edges(root), [('brain/source.md', 'brain/b.md')])


if __name__ == '__main__': unittest.main()
