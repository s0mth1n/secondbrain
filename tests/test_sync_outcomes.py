"""Sync result records never conflate skipped/failed commits with snapshots."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import test_sync_v2 as helpers


class SyncOutcomes(helpers.SyncV2):
    # Reuse fixture helpers, not the base test methods in this subclass.
    def result(self, out):
        records = [json.loads(line[len('SYNC_RESULT '):]) for line in out.splitlines() if line.startswith('SYNC_RESULT ')]
        self.assertEqual(len(records), 1, out)
        return records[0]

    def test_hook_failure_then_guard_skip_preserves_exact_index(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); self.fixture(root)
            hook = root / '.git/hooks/pre-commit'
            hook.write_text('#!/bin/sh\nexit 9\n'); hook.chmod(0o755)
            (root / 'brain/note.md').write_text('pendingtoken')
            initial = self.git(root, 'rev-parse', 'HEAD')
            rc, out, err = self.finish(self.launch(root))
            self.assertEqual(rc, 1, err)
            self.assertEqual(self.result(out)['snapshot'], 'unverified')
            self.assertEqual(self.result(out)['reason'], 'commit_failed')
            self.assertEqual(self.git(root, 'rev-parse', 'HEAD'), initial)
            staged = self.git(root, 'show', ':brain/note.md')
            # Later staged work belongs to whoever put it there, not a guessed
            # continuation of our first attempt. Never erase it to auto-retry.
            (root / 'foreign.txt').write_text('separate staged work')
            self.git(root, 'add', 'foreign.txt')
            index = (root / '.git/index').read_bytes()
            rc, out, err = self.finish(self.launch(root))
            self.assertEqual(rc, 0, err)
            self.assertEqual(self.result(out), {'snapshot': 'skipped', 'reason': 'staged_work', 'retrieval': 'not_attempted'})
            self.assertEqual((root / '.git/index').read_bytes(), index)
            self.assertEqual(self.git(root, 'show', ':brain/note.md'), staged)
            self.assertEqual(self.git(root, 'show', ':foreign.txt'), 'separate staged work')
            self.assertEqual(self.git(root, 'rev-parse', 'HEAD'), initial)

    def test_hook_mutated_index_and_worktree_never_automatically_rolled_back(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); self.fixture(root)
            hook = root / '.git/hooks/pre-commit'
            hook.write_text('#!/bin/sh\nprintf "hook-staged" > hook.txt\ngit add hook.txt\nprintf "hook-worktree" > brain/note.md\nexit 1\n'); hook.chmod(0o755)
            (root / 'brain/note.md').write_text('original staged candidate')
            rc, out, err = self.finish(self.launch(root))
            self.assertEqual(rc, 1, err)
            self.assertEqual(self.result(out)['snapshot'], 'unverified')
            self.assertEqual(self.git(root, 'show', ':hook.txt'), 'hook-staged')
            self.assertEqual(self.git(root, 'show', ':brain/note.md'), 'original staged candidate')
            self.assertEqual((root / 'brain/note.md').read_text(), 'hook-worktree')

    def test_post_commit_hook_effective_snapshot(self):
        hooks = {
            'reset': ('git reset -q --soft HEAD~1', False),
            'extra': ('git -c core.hooksPath=/dev/null commit -q --no-verify --allow-empty -m extra', True),
            'edit': ('printf hookedit > brain/note.md', False),
            'substitute': ('printf other > brain/note.md; git add brain/note.md; git -c core.hooksPath=/dev/null commit -q --no-verify -m substitute', False),
            'fail': ('exit 1', True),
        }
        for kind, (body, success) in hooks.items():
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as temp:
                root = Path(temp); self.fixture(root)
                (root / 'brain/note.md').write_text('intended')
                hook = root / '.git/hooks/post-commit'
                hook.write_text('#!/bin/sh\n' + body + '\n'); hook.chmod(0o755)
                initial = self.git(root, 'rev-parse', 'HEAD')
                rc, out, err = self.finish(self.launch(root))
                record = self.result(out)
                if success:
                    self.assertEqual(rc, 0, err)
                    self.assertEqual(record['snapshot'], 'committed')
                    self.assertEqual(record['head'], self.git(root, 'rev-parse', 'HEAD'))
                    self.assertEqual(self.git(root, 'show', 'HEAD:brain/note.md'), 'intended')
                else:
                    self.assertEqual(rc, 5, err)
                    self.assertEqual(record['snapshot'], 'unverified')
                    self.assertEqual(record['reason'], 'verify_snapshot_failed')
                    self.assertNotIn('head', record)
                    if kind == 'reset':
                        self.assertEqual(self.git(root, 'rev-parse', 'HEAD'), initial)
                        self.assertEqual(self.git(root, 'show', ':brain/note.md'), 'intended')

    def test_explicit_verify_failures_emit_record_inside_function(self):
        import shutil
        real = shutil.which('git')
        for dirty in (False, True):
            for fail_command in ('head', 'tree', 'index', 'status'):
                with self.subTest(dirty=dirty, fail_command=fail_command), tempfile.TemporaryDirectory() as temp:
                    root = Path(temp); self.fixture(root)
                    if dirty: (root / 'brain/note.md').write_text('intended')
                    binpath = root / '.gate/bin'; binpath.mkdir()
                    wrapper = binpath / 'git'
                    # Fail only final verification calls, not staging or the
                    # explicit pre-commit tree capture.
                    match = {'head': '[ "$1 $2 $3" = "rev-parse --verify HEAD" ]', 'tree': '[ "$1 $2 $3" = "rev-parse --verify HEAD^{tree}" ]', 'index': '[ "$1" = write-tree ]', 'status': '[ "$1 $2 $3" = "status --porcelain --untracked-files=all" ]'}[fail_command]
                    arm = '' if not dirty else '[ -f .gate/committed ] && '
                    if dirty:
                        h = root / '.git/hooks/post-commit'; h.write_text('#!/bin/sh\ntouch .gate/committed\n'); h.chmod(0o755)
                    wrapper.write_text('#!/bin/sh\nif '+arm+match+'; then exit 128; fi\nexec '+real+' "$@"\n'); wrapper.chmod(0o755)
                    rc, out, err = self.finish(self.launch(root, extra={'PATH': str(binpath) + os.pathsep + os.environ['PATH']}))
                    self.assertEqual(rc, 128, err)
                    self.assertEqual(self.result(out)['snapshot'], 'unverified')
                    self.assertEqual(self.result(out)['reason'], ('verify_head' if fail_command == 'head' else 'verify_snapshot') + '_failed')

    def test_git_errors_do_not_become_skip_or_success(self):
        import shutil
        real = shutil.which('git')
        for command, phase in [('diff', 'initial_checks'), ('add', 'staging')]:
            with self.subTest(command=command), tempfile.TemporaryDirectory() as temp:
                root = Path(temp); self.fixture(root)
                (root / 'brain/note.md').write_text('pending')
                binpath = root / '.gate/bin'; binpath.mkdir()
                wrapper = binpath / 'git'
                wrapper.write_text('#!/bin/sh\nif [ "$1" = '+command+' ]; then exit 6; fi\nexec '+real+' "$@"\n'); wrapper.chmod(0o755)
                rc, out, err = self.finish(self.launch(root, extra={'PATH': str(binpath) + os.pathsep + os.environ['PATH']}))
                self.assertEqual(rc, 6, err)
                self.assertEqual(self.result(out)['snapshot'], 'unverified')
                self.assertEqual(self.result(out)['reason'], phase + '_failed')

    def test_index_lock_skip_and_status_failure_are_distinct(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); self.fixture(root)
            lock = root / '.git/index.lock'; lock.touch()
            rc, out, err = self.finish(self.launch(root))
            self.assertEqual(rc, 0, err)
            self.assertEqual(self.result(out)['reason'], 'git_index_lock')
            lock.unlink()
            # Real Git wrapper injects status failure while preserving other
            # calls, proving no false unchanged snapshot record is emitted.
            binpath = root / '.gate/bin'; binpath.mkdir()
            import shutil
            real = shutil.which('git')
            wrapper = binpath / 'git'
            wrapper.write_text('#!/bin/sh\nif [ "$1" = status ]; then exit 6; fi\nexec '+real+' "$@"\n'); wrapper.chmod(0o755)
            rc, out, err = self.finish(self.launch(root, extra={'PATH': str(binpath) + os.pathsep + os.environ['PATH']}))
            self.assertEqual(rc, 6, err)
            self.assertEqual(self.result(out)['reason'], 'status_failed')
            self.assertEqual(self.result(out)['snapshot'], 'unverified')


# Don't re-run unchanged inherited batteries through this helper subclass.
for name in list(vars(helpers.SyncV2)):
    if name.startswith('test_'):
        setattr(SyncOutcomes, name, None)


if __name__ == '__main__':
    unittest.main()
