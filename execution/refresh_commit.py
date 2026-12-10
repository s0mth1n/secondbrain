"""Commit an immutable generated blob, not mutable worktree contents.

Local bounded policy only. Ref and real-index publication are separate writes.
"""
import hashlib
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import refresh_recovery


class SnapshotError(Exception):
    pass


def git(repo, *args, data=None, env=None, allow=(0,)):
    result = subprocess.run(['git', '-C', str(repo), *args], input=data,
                            capture_output=True, env=env)
    if result.returncode not in allow:
        raise SnapshotError('Git ' + args[0] + ' failed: ' + result.stderr.decode(errors='replace').strip())
    return result.stdout


def config(repo, key):
    return git(repo, 'config', '--get', key, allow=(0, 1)).decode().strip()


def policy(repo, relative, own_lock=None):
    if any(os.environ.get(key) for key in ['GIT_INDEX_FILE', 'GIT_DIR', 'GIT_WORK_TREE', 'GIT_COMMON_DIR']):
        raise SnapshotError('Custom Git directory/index environment is unsupported')
    directory = Path(git(repo, 'rev-parse', '--absolute-git-dir').decode().strip())
    branch = git(repo, 'symbolic-ref', '-q', 'HEAD').decode().strip()
    if not branch.startswith('refs/heads/'):
        raise SnapshotError('A normal symbolic HEAD branch is required')
    for name in ['MERGE_HEAD', 'CHERRY_PICK_HEAD', 'REVERT_HEAD', 'REBASE_HEAD',
                 'rebase-merge', 'rebase-apply', 'sequencer', 'BISECT_LOG', 'index.lock', 'HEAD.lock']:
        if own_lock is not None and directory / name in own_lock:
            continue
        if (directory / name).exists() or (directory / name).is_symlink():
            raise SnapshotError('Unsupported Git operation or lock: ' + name)
    if git(repo, 'config', '--name-only', '--get-regexp', r'^core\.hookspath$', allow=(0, 1)).strip():
        raise SnapshotError('Configured hooksPath requires normal commit review')
    common = Path(git(repo, 'rev-parse', '--path-format=absolute', '--git-common-dir').decode().strip())
    for hook in (common / 'hooks').glob('*'):
        if not hook.name.endswith('.sample') and os.access(hook, os.X_OK):
            raise SnapshotError('Active Git hook requires normal commit review: ' + hook.name)
    for key in ['commit.gpgSign', 'core.sparseCheckout', 'core.splitIndex']:
        value = git(repo, 'config', '--bool', '--get', key, allow=(0, 1)).decode().strip()
        if value == 'true':
            raise SnapshotError('Unsupported configured Git policy: ' + key)
    if git(repo, 'rev-parse', '--is-shallow-repository').strip() != b'false':
        raise SnapshotError('Shallow repositories are unsupported')
    if git(repo, 'for-each-ref', '--format=%(refname)', 'refs/replace').strip() or (common / 'info/grafts').exists():
        raise SnapshotError('Replace refs and grafts are unsupported')
    if config(repo, 'core.autocrlf').lower() not in ['', 'false']:
        raise SnapshotError('Automatic CRLF conversion requires normal commit review')
    attributes = git(repo, 'check-attr', '-z', '--all', '--', relative).split(b'\0')
    if attributes[-1:] != [b''] or (len(attributes) - 1) % 3:
        raise SnapshotError('Unrecognized Git attribute response')
    # merge controls three-way merge only, not add/checkout byte conversion.
    # Accept merge-only policy from every effective source; no driver is run.
    for position in range(0, len(attributes) - 1, 3):
        if attributes[position] != os.fsencode(relative) or attributes[position + 1] != b'merge':
            raise SnapshotError('Capsule Git attributes/filters require normal commit review')
    if git(repo, 'rev-parse', '--shared-index-path').strip():
        raise SnapshotError('Split index is unsupported')
    return directory, branch


def commit_snapshot(repo, filename, snapshot_file, expected, message):
    repo = Path(repo).absolute()
    path = Path(filename).absolute()
    try:
        relative = str(path.relative_to(repo))
    except ValueError as exc:
        raise SnapshotError('Capsule is outside repository') from exc
    payload = Path(snapshot_file).read_bytes()
    if hashlib.sha256(payload).hexdigest() != expected:
        raise SnapshotError('Generated snapshot hash mismatch')
    directory, branch = policy(repo, relative)
    pending = refresh_recovery.unresolved(directory)
    if pending:
        raise SnapshotError('UNRESOLVED REFRESH EVIDENCE: inspect Git directory entries before retry: ' + ', '.join(pending))
    head = git(repo, 'rev-parse', '--verify', 'HEAD').decode().strip()
    index = Path(git(repo, 'rev-parse', '--path-format=absolute', '--git-path', 'index').decode().strip())
    info = index.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.geteuid() or os.listxattr(index):
        raise SnapshotError('Unsupported index file shape, ownership or metadata')
    original = index.read_bytes()
    old_entry = git(repo, 'ls-tree', '-z', head, '--', relative)
    fields = old_entry.split(b'\t', 1)[0].split()
    if len(fields) != 3 or fields[0] not in [b'100644', b'100755'] or fields[1] != b'blob':
        raise SnapshotError('Existing tracked regular capsule required')
    mode = fields[0].decode()
    staged = git(repo, 'ls-files', '--stage', '-z', '--', relative)
    if staged.split(b'\t', 1)[0] != fields[0] + b' ' + fields[2] + b' 0':
        raise SnapshotError('Capsule index differs from HEAD; manual review required')
    lock = index.with_name(index.name + '.lock')
    fd = None
    acquired = False
    lock_inode = None
    ref_done = False
    commit = None
    temporary = None
    evidence = None
    ref_attempted = False
    index_done = False
    try:
        fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
        acquired = True
        lock_inode = os.fstat(fd).st_ino
        if git(repo, 'symbolic-ref', '-q', 'HEAD').decode().strip() != branch:
            raise SnapshotError('Symbolic HEAD changed before lock')
        if index.read_bytes() != original:
            raise SnapshotError('Real Git index changed before lock')
        temporary = Path(tempfile.mkdtemp(prefix='sb-snapshot-', dir=directory))
        private = temporary / 'commit-index'
        synchronize = temporary / 'sync-index'
        synchronize.write_bytes(original)
        env = dict(os.environ, GIT_INDEX_FILE=str(private))
        syncenv = dict(os.environ, GIT_INDEX_FILE=str(synchronize))
        git(repo, 'read-tree', head, env=env)
        oid = git(repo, 'hash-object', '-w', '--stdin', data=payload).decode().strip()
        if git(repo, 'cat-file', 'blob', oid) != payload:
            raise SnapshotError('Stored generated blob differs from verified bytes')
        cache = mode + ',' + oid + ',' + relative
        git(repo, 'update-index', '--add', '--cacheinfo', cache, env=env)
        tree = git(repo, 'write-tree', env=env).decode().strip()
        if tree == git(repo, 'rev-parse', head + '^{tree}').decode().strip():
            return 'unchanged'
        commit = git(repo, 'commit-tree', tree, '-p', head, '-m', message).decode().strip()
        if git(repo, 'show', commit + ':' + relative) != payload:
            raise SnapshotError('Commit payload verification failed')
        git(repo, 'update-index', '--add', '--cacheinfo', cache, env=syncenv)
        # No mutable worktree bytes are read for commit content or sync-index.
        synchronized = synchronize.read_bytes()
        if index.read_bytes() != original:
            raise SnapshotError('Real Git index changed despite index lock')
        if git(repo, 'symbolic-ref', '-q', 'HEAD').decode().strip() != branch:
            raise SnapshotError('Symbolic HEAD changed; refusing ref update')
        # Active policies are checked again, but concurrent config changes are
        # not locked and cannot be made atomic with reference publication.
        policy(repo, relative, own_lock={lock})
        view = memoryview(synchronized)
        while view:
            count = os.write(fd, view)
            if count <= 0:
                raise OSError('Short index lock write')
            view = view[count:]
        os.fchown(fd, info.st_uid, info.st_gid)
        os.fchmod(fd, stat.S_IMODE(info.st_mode))
        os.fsync(fd)
        evidence = refresh_recovery.prepare(directory, synchronized, {
            'branch': branch, 'old_head': head, 'generated_commit': commit,
            'capsule': relative, 'original_index_sha256': hashlib.sha256(original).hexdigest(),
            'original_index_mode': stat.S_IMODE(info.st_mode),
            'original_index_uid': info.st_uid, 'original_index_gid': info.st_gid,
        })
        ref_attempted = True
        git(repo, 'update-ref', '-m', message, branch, commit, head)
        ref_done = True
        if git(repo, 'symbolic-ref', '-q', 'HEAD').decode().strip() != branch:
            raise SnapshotError('Symbolic HEAD changed after ref publication')
        os.close(fd)
        fd = None
        os.replace(lock, index)
        acquired = False
        index_done = True
        return 'committed ' + commit
    except Exception as exc:
        if ref_done:
            raise SnapshotError('RECOVERY REQUIRED: branch ' + branch + ' advanced to ' + str(commit)
                                + ' but real index publication did not finish. Worktree left untouched; inspect branch and index before retry. Evidence: ' + str(evidence[0] if evidence else 'unavailable') + '. ' + str(exc)) from exc
        raise
    finally:
        if fd is not None:
            os.close(fd)
        # Only unlink our own lock. A preexisting lock is never removed.
        if acquired:
            try:
                if lock.lstat().st_ino == lock_inode:
                    lock.unlink()
            except FileNotFoundError:
                pass
        if temporary is not None:
            shutil.rmtree(temporary)
        if evidence is not None and (index_done or not ref_attempted):
            try:
                refresh_recovery.remove_owned(*evidence)
            except OSError as cleanup_error:
                print('[WARN] Git result already determined, recovery evidence retained: ' + str(cleanup_error), file=sys.stderr)
        elif evidence is not None:
            print('[WARN] Unconfirmed/partial publication evidence retained for manual inspection: ' + str(evidence[0]), file=sys.stderr)



if __name__ == '__main__':
    try:
        if len(sys.argv) == 3 and sys.argv[1] == '--check-recovery':
            directory = Path(git(sys.argv[2], 'rev-parse', '--absolute-git-dir').decode().strip())
            pending = refresh_recovery.unresolved(directory)
            if pending:
                raise SnapshotError('UNRESOLVED REFRESH EVIDENCE (may be incomplete, stale or tampered): inspect ' + str(directory) + ': ' + ', '.join(pending) + '. No repair or replay attempted.')
        else:
            print(commit_snapshot(*sys.argv[1:]))
    except (OSError, SnapshotError, subprocess.SubprocessError) as exc:
        print('[ERROR] Immutable snapshot commit refused or failed: ' + str(exc), file=sys.stderr)
        raise SystemExit(1)
