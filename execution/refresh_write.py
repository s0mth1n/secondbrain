"""Bounded capsule replacement, complete staging before touching old bytes.

No lock or directory fsync. Concurrent ancestor renames remain outside this check.
"""
import os
import hashlib
import json
from pathlib import Path
import stat
import tempfile


def check_project_path(vault, filename=None, allow_missing=False):
    root = Path(os.path.abspath(vault))
    projects = root / 'context/projects'
    chain = [*reversed(root.parents), root, root / 'context', projects]
    for directory in chain:
        try:
            mode = directory.lstat().st_mode
        except FileNotFoundError:
            if allow_missing and directory in {root / 'context', projects}:
                return False
            raise ValueError(f'Refresh directory is missing: {directory.name}')
        if not stat.S_ISDIR(mode):
            raise ValueError('Refresh requires real vault/context/projects directories, not symlinks')
    if filename is not None:
        capsule = Path(os.path.abspath(filename))
        if capsule.parent != projects or capsule.suffix != '.md':
            raise ValueError('Refresh capsule must be a direct Markdown child of context/projects')
    # This bounded lstat chain is not protection from subsequent renames.
    return True


def metadata(path):
    if not path.parent.is_dir() or not os.access(path.parent, os.W_OK | os.X_OK):
        raise ValueError('Capsule parent requires write and search access')
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError('Capsule must be a single-link regular non-symlink file')
    if info.st_uid != os.geteuid() or not os.access(path, os.W_OK):
        raise ValueError('Capsule must be owned by this user and writable')
    if os.listxattr(path):
        raise ValueError('Capsule extended attributes require manual review')
    return info


def stable_metadata(info):
    if info is None:
        return None
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink, info.st_uid,
            info.st_gid, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def snapshot(filename, vault=None):
    if vault is not None:
        check_project_path(vault, filename)
    path = Path(filename)
    info = metadata(path)
    if info is None:
        return None, None
    raw = path.read_bytes()
    if stable_metadata(metadata(path)) != stable_metadata(info):
        raise ValueError('Capsule changed while reading')
    return raw, info


def fingerprint(raw, info):
    if info is None:
        return 'absent'
    fields = [info.st_dev, info.st_ino, info.st_mode, info.st_nlink,
              info.st_uid, info.st_gid, info.st_size, info.st_mtime_ns,
              info.st_ctime_ns, hashlib.sha256(raw).hexdigest()]
    return hashlib.sha256(json.dumps(fields).encode()).hexdigest()


def write_capsule(filename, updated, original, before, vault=None):
    if vault is not None:
        check_project_path(vault, filename)
    path = Path(filename)
    if stable_metadata(metadata(path)) != stable_metadata(before) or (before is not None and path.read_bytes() != original):
        raise ValueError('Capsule changed before replacement')
    if original == updated:
        return
    fd, temporary = tempfile.mkstemp(prefix='.refresh-capsule.', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(updated)
            stream.flush()
            os.fsync(stream.fileno())
            if before is not None:
                os.fchown(stream.fileno(), before.st_uid, before.st_gid)
                os.fchmod(stream.fileno(), stat.S_IMODE(before.st_mode))
        if Path(temporary).read_bytes() != updated:
            raise ValueError('Staged capsule verification failed')
        if stable_metadata(metadata(path)) != stable_metadata(before) or (before is not None and path.read_bytes() != original):
            raise ValueError('Capsule changed during replacement')
        if vault is not None:
            check_project_path(vault, filename)
        # Final check and replace are not a concurrent-writer lock.
        if before is None:
            os.link(temporary, path)
        else:
            os.replace(temporary, path)
        if path.read_bytes() != updated:
            raise ValueError('Capsule readback failed after publication')
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


if __name__ == '__main__':
    import sys
    try:
        args = sys.argv[1:]
        if args and args[0] == '--matches':
            vault, filename, expected = args[1:]
            raw, info = snapshot(filename, vault)
            if raw is None or hashlib.sha256(raw).hexdigest() != expected:
                raise ValueError('Capsule changed after generated write')
        elif args and args[0] == '--fingerprint':
            vault, filename = args[1:]
            print(fingerprint(*snapshot(filename, vault)))
        elif args and args[0] == '--allow-missing':
            exists = check_project_path(*args[1:], allow_missing=True)
            if not exists:
                print('[INFO] No project capsules directory; nothing to refresh.')
                raise SystemExit(3)
        else:
            check_project_path(*args)
    except (OSError, ValueError) as exc:
        print(f'[ERROR] Refresh path refused: {exc}', file=sys.stderr)
        raise SystemExit(2)
