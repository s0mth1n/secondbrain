"""Referenced alias ambiguity refuses refresh, never silently binds a note."""
import contextlib
import importlib.util
import io
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(EXEC))
import indexer
import store


class IndexAmbiguityTests(unittest.TestCase):
    def note(self, root, rel, body='Body', wiki=None):
        p = root / rel; p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text('---\ntitle: ' + p.stem + '\n' + (f'wiki_key: {wiki}\n' if wiki else '') + '---\n' + body)
        return p

    def seed(self, root):
        self.note(root, 'brain/notes/shared.md')
        self.note(root, 'brain/decisions/shared.md')
        return self.note(root, 'brain/source.md')

    def snapshot(self, db):
        with sqlite3.connect(db) as c:
            return (c.execute('SELECT path,content FROM vault ORDER BY path').fetchall(), c.execute('SELECT * FROM nodes ORDER BY path').fetchall(), c.execute('SELECT * FROM edges ORDER BY source_path,target_path').fetchall())

    def env(self, root):
        return dict(os.environ, SECOND_BRAIN_DIR=str(root), HOME=str(root / 'home'), PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ['PATH'])

    def runcli(self, root, *args):
        return subprocess.run([sys.executable, str(EXEC / 'indexer.py'), *args, str(root)], capture_output=True, text=True, timeout=8)

    def test_unreferenced_duplicates_allowed_unique_alias_and_exact_priority(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); self.seed(root)
            self.note(root, 'brain/other.md', wiki='brain/notes/shared.md')
            self.note(root, 'brain/unique.md', wiki='Alias')
            m = indexer.build_slug_map(temp)
            self.assertIsInstance(m, dict)
            self.assertEqual(indexer.resolve_canonical_target('brain/notes/shared.md', m), 'brain/notes/shared.md')
            self.assertEqual(indexer.resolve_canonical_target('brain/notes/shared', m), 'brain/notes/shared.md')
            self.assertEqual(indexer.resolve_canonical_target('alias', m), 'brain/unique.md')
            for q in ['shared', 'shared.md', 'SHARED', '[[shared|Alias]]', 'shared#Heading']:
                with self.assertRaises(indexer.AmbiguousTargetError, msg=q): indexer.resolve_canonical_target(q, m)
            self.assertEqual(self.runcli(root, '--rebuild').returncode, 0)

    def test_rebuild_and_upsert_preserve_prior_rows_and_explicit_error(self):
        for mode in ['--rebuild', '--upsert']:
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as temp:
                root = Path(temp); note = self.seed(root); db = root / '.secondbrain/vault.fts5.db'
                self.assertEqual(self.runcli(root, '--rebuild').returncode, 0)
                before = self.snapshot(db)
                note.write_text(note.read_text() + '\n[[shared]]')
                p = self.runcli(root, mode, *([str(note)] if mode == '--upsert' else []))
                self.assertEqual(p.returncode, 3, p.stdout + p.stderr)
                for text in ['brain/source.md', 'brain/notes/shared.md', 'brain/decisions/shared.md', 'Ambiguous link']:
                    self.assertIn(text, p.stderr)
                self.assertNotIn('Traceback', p.stderr)
                self.assertNotIn('[OK]', p.stdout)
                self.assertEqual(self.snapshot(db), before)
                note.write_text(note.read_text().replace('[[shared]]', '[[brain/notes/shared.md]]'))
                fixed = self.runcli(root, mode, *([str(note)] if mode == '--upsert' else []))
                self.assertEqual(fixed.returncode, 0, fixed.stderr)
                with sqlite3.connect(db) as c:
                    self.assertEqual(c.execute('SELECT target_path FROM edges WHERE source_path=?', ('brain/source.md',)).fetchall(), [('brain/notes/shared.md',)])

    def test_hygiene_preflight_blocks_cleanup_and_preserves_index(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); note = self.seed(root); db = root / '.secondbrain/vault.fts5.db'
            self.assertEqual(self.runcli(root, '--rebuild').returncode, 0)
            before = self.snapshot(db); note.write_text(note.read_text() + '\n[[shared]]')
            ghost = root / 'brain/ghost.md'; ghost.touch()
            p = subprocess.run(['bash', str(EXEC / 'clean-vault-body.sh')], env=self.env(root), capture_output=True, text=True, timeout=10)
            self.assertEqual(p.returncode, 3, p.stdout + p.stderr)
            self.assertIn('Ambiguous link', p.stderr)
            self.assertTrue(ghost.exists())
            self.assertEqual(self.snapshot(db), before)
            self.assertNotIn('100% complete', p.stdout)

    def test_store_saved_once_retrieval_failed_and_prior_index_stale(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); note = self.seed(root); db = root / '.secondbrain/vault.fts5.db'
            self.assertEqual(self.runcli(root, '--rebuild').returncode, 0)
            before = self.snapshot(db)
            with contextlib.redirect_stderr(io.StringIO()) as errors:
                result = store.update_note(temp, 'brain/source.md', store.note_revision(str(note)), append='[[shared]]')
            self.assertEqual(result['write_outcome']['canonical'], 'written')
            self.assertEqual(result['write_outcome']['retrieval'], 'failed')
            self.assertIn('Ambiguous link', errors.getvalue())
            self.assertEqual(note.read_text().count('[[shared]]'), 1)
            self.assertEqual(self.snapshot(db), before)

    def test_build_incremental_search_and_sync_report_refusal(self):
        for script in ['build-fts.sh', 'incremental-index.sh', 'search-fts.sh', 'auto-sync-body.sh']:
            with self.subTest(script=script), tempfile.TemporaryDirectory() as temp:
                root = Path(temp); note = self.seed(root)
                shutil.copytree(EXEC, root / 'execution', ignore=shutil.ignore_patterns('__pycache__'))
                note.write_text(note.read_text() + '\n[[shared]]')
                args = ['needle'] if script == 'search-fts.sh' else ['--rebuild', temp] if script in ['build-fts.sh', 'incremental-index.sh'] else []
                if script == 'auto-sync-body.sh':
                    subprocess.run(['git', 'init', '-q', temp], check=True)
                    for key, val in [('user.email', 'test@invalid'), ('user.name', 'Test')]: subprocess.run(['git', '-C', temp, 'config', key, val], check=True)
                    (root / '.gitignore').write_text('.secondbrain/\n')
                    ci = root / 'execution/ci-validate.sh'; ci.write_text('#!/bin/sh\nexit 0\n'); ci.chmod(0o755)
                    subprocess.run(['git', '-C', temp, 'add', '.'], check=True)
                    subprocess.run(['git', '-C', temp, 'commit', '-qm', 'seed'], check=True)
                result = subprocess.run(['bash', str(root / 'execution' / script), *args], env=self.env(root), capture_output=True, text=True, timeout=12)
                self.assertEqual(result.returncode, 4 if script == 'auto-sync-body.sh' else 3, result.stdout + result.stderr)
                self.assertIn('Ambiguous link', result.stderr)
                if script == 'auto-sync-body.sh':
                    self.assertIn('"retrieval":"failed"', result.stdout)
                    self.assertIn('freshness is NOT confirmed', result.stderr)
                    self.assertNotIn('Retrieval refresh completed', result.stdout)
                self.assertIn('[[shared]]', note.read_text())

    def test_legacy_writers_warn_but_keep_canonical_success_semantics(self):
        for script in ['new-note.sh', 'write_concept.sh', 'add-edge.sh']:
            with self.subTest(script=script), tempfile.TemporaryDirectory() as temp:
                root = Path(temp); self.seed(root); (root / 'home').mkdir()
                shutil.copytree(EXEC, root / 'execution', ignore=shutil.ignore_patterns('__pycache__'))
                subprocess.run(['git', 'init', '-q', str(root)], check=True)
                for key, val in [('user.email', 'test@invalid'), ('user.name', 'Test')]: subprocess.run(['git', '-C', temp, 'config', key, val], check=True)
                # Existing staged work avoids unrelated auto-commit behavior.
                (root / 'staged.txt').write_text('keep'); subprocess.run(['git', '-C', temp, 'add', 'staged.txt'], check=True)
                if script == 'new-note.sh':
                    # The writer requires an existing regular INDEX input; keep
                    # this fixture focused on post-write retrieval ambiguity.
                    (root / 'INDEX.md').write_text('# Index\n\n| Note | Scope | Topic |\n|---|---|---|\n')
                    args = ['note', 'capture', '--body', '[[shared]]']
                elif script == 'write_concept.sh':
                    content = root / 'incoming.txt'; content.write_text('---\ntype: Concept\nwiki_key: capture\ntruth_state: active\nlinks: []\n---\n[[shared]]\n')
                    args = [str(root / 'brain/capture.md'), str(content)]
                else:
                    source = root / 'brain/source.md'
                    source.write_text(source.read_text() + '\n[[shared]]')
                    args = [str(source), 'references', 'brain/notes/shared.md']
                p = subprocess.run(['bash', str(root / 'execution' / script), *args], env=self.env(root), capture_output=True, text=True, timeout=12)
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                self.assertIn('Ambiguous link', p.stderr)
                self.assertIn('Canonical note saved, but index refresh failed; retrieval may be stale.', p.stderr)
                self.assertTrue(any('shared' in f.read_text() for f in (root / 'brain').rglob('*.md')))
                if script == 'add-edge.sh': self.assertIn('target: \"brain/notes/shared.md\"', (root / 'brain/source.md').read_text())
                elif script == 'write_concept.sh': self.assertIn('[[shared]]', (root / 'brain/capture.md').read_text())
                else: self.assertEqual(len([f for f in (root / 'brain').rglob('*capture.md') if '[[shared]]' in f.read_text()]), 1)


if __name__ == '__main__': unittest.main()
