"""Staged per-file repair replacement, not a multi-file transaction.

All temp files are written and fsynced before the first destination replace.
A later replace failure can still leave an applied prefix. Path prechecks are
not a concurrent-adversary defense; no cross-file rollback is promised.
"""
import os
from pathlib import Path
import stat
import sys
import tempfile


def check_source(note, original, vault):
    root = Path(vault).resolve()
    relative = note.relative_to(root)
    current = root
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise OSError('Symlink repair path refused')
    # Inspect metadata and bytes through the same no-follow descriptor. A
    # nonblocking open prevents a swapped FIFO from waiting for a writer.
    fd = os.open(note, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        mode = info.st_mode
        if not stat.S_ISREG(mode):
            raise OSError('Repair source is not a regular file')
        if info.st_nlink != 1:
            raise OSError('Hard-linked repair source refused')
        if info.st_uid != os.geteuid() or info.st_gid != os.getegid():
            raise OSError('Repair source ownership cannot be preserved')
        if mode & (stat.S_ISUID | stat.S_ISGID | stat.S_ISVTX):
            raise OSError('Special permission bits on repair source refused')
        if not hasattr(os, 'listxattr'):
            raise OSError('Cannot inspect extended metadata on this platform')
        # ACLs and security labels may be xattrs. Inspect the open source,
        # not a possibly replaced pathname. Inspection failure refuses.
        if os.listxattr(fd):
            raise OSError('Extended attributes or ACLs on repair source refused')
        if not mode & 0o222:
            raise OSError('Read-only repair source refused')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            if stream.read() != original:
                raise OSError('Source changed during planning')
        current = note.stat(follow_symlinks=False)
        if (current.st_dev, current.st_ino) != (info.st_dev, info.st_ino):
            raise OSError('Source path changed during inspection')
        return stat.S_IMODE(mode)
    finally:
        os.close(fd)


def stage(note, replacement, mode):
    fd, name = tempfile.mkstemp(prefix='.sb-repair-', dir=note.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            info = os.fstat(stream.fileno())
            if info.st_uid != os.geteuid() or info.st_gid != os.getegid():
                raise OSError('Staged file inherited unsupported ownership')
            if os.listxattr(stream.fileno()):
                raise OSError('Staged file inherited extended metadata or ACLs')
            os.fchmod(stream.fileno(), mode)
            if stream.write(replacement) != len(replacement):
                raise OSError('Short staged write')
            stream.flush()
            os.fsync(stream.fileno())
        return Path(name)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise


def apply_plans(plans, vault):
    """Apply validated snapshots with staged replacements; return success."""
    staged = []
    completed = []
    active = None
    replacing = False
    try:
        for note, original, replacement, descriptions in plans:
            active = note
            mode = check_source(note, original, vault)
            staged.append((note, original, stage(note, replacement, mode), descriptions))
        # Refuse changed sources before the first replace, including changes
        # made while staging the final file. Still not an exclusion lock.
        for note, original, _, _ in staged:
            active = note
            check_source(note, original, vault)
        for note, original, temporary, descriptions in staged:
            active = note
            check_source(note, original, vault)
            replacing = True
            os.replace(temporary, note)
            replacing = False
            completed.append(note)
            print(f'  WROTE {note.relative_to(vault)}')
            for description in descriptions:
                print(f'    {description}')
        return True
    except OSError as exc:
        label = active.relative_to(vault) if active is not None else '(no path)'
        print(f'[FAIL] Repair I/O failed: {label}: {exc}', file=sys.stderr)
        if not completed and not replacing:
            print('No destination writes attempted.', file=sys.stderr)
        else:
            print('NONTRANSACTIONAL OUTCOME: no rollback performed.', file=sys.stderr)
            for previous in completed:
                print(f'  WRITTEN: {previous.relative_to(vault)}', file=sys.stderr)
            if replacing:
                print(f'  REPLACE OUTCOME UNVERIFIED: {label}', file=sys.stderr)
            for note, _, _, _ in plans:
                if note not in completed and not (replacing and note == active):
                    print(f'  NOT REPLACED BY THIS RUN: {note.relative_to(vault)}', file=sys.stderr)
        return False
    finally:
        for _, _, temporary, _ in staged:
            try:
                temporary.unlink(missing_ok=True)
            except OSError as exc:
                print(f'[WARN] Cannot remove staged file {temporary}: {exc}', file=sys.stderr)
