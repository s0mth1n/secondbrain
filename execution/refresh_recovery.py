"""Private evidence retention only. No recovery replay or Git/worktree repair."""
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile

PREFIX = 'sb-refresh-recovery-'


def unresolved(directory):
    # Do not follow, parse, authenticate or remove entries from earlier runs.
    # Even an incomplete, stale or tampered entry requires manual inspection.
    return sorted(path.name for path in Path(directory).iterdir()
                  if path.name.startswith(PREFIX))


def write_private(path, payload):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL |
                 getattr(os, 'O_NOFOLLOW', 0), 0o600)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        # Leave partial files as evidence, never silently discard failed writes.
        raise
    return {'inode': path.lstat().st_ino, 'sha256': hashlib.sha256(payload).hexdigest()}


def prepare(directory, prepared, record):
    packet = Path(tempfile.mkdtemp(prefix=PREFIX, dir=directory))
    packet.chmod(0o700)
    owned = {}
    try:
        owned['prepared-index'] = write_private(packet / 'prepared-index', prepared)
        record = dict(record, format_version=1,
                      state='prepared; ref and index publication outcome unconfirmed',
                      prepared_index_sha256=hashlib.sha256(prepared).hexdigest(),
                      notice='Evidence only. Do not replay automatically. May be stale or incomplete.')
        owned['manifest.json'] = write_private(packet / 'manifest.json',
                                               (json.dumps(record, indent=2) + '\n').encode())
        fd = os.open(packet, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
        return packet, packet.lstat().st_ino, owned
    except BaseException as exc:
        # A crash/write failure can leave an incomplete packet, but no ref has
        # been attempted yet. A later refresh still flags it for inspection.
        raise OSError('Recovery evidence preparation failed before ref attempt; inspect ' + str(packet)) from exc


def remove_owned(packet, inode, owned):
    info = packet.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_ino != inode or
            info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700):
        raise OSError('Recovery packet directory changed; retained for inspection')
    if {entry.name for entry in packet.iterdir()} != set(owned):
        raise OSError('Unexpected recovery packet entry; retained for inspection')
    for name, expected in owned.items():
        info = (packet / name).lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_ino != expected['inode'] or
                info.st_uid != os.geteuid() or info.st_nlink != 1 or
                stat.S_IMODE(info.st_mode) != 0o600):
            raise OSError('Recovery packet file changed; retained for inspection')
        if hashlib.sha256((packet / name).read_bytes()).hexdigest() != expected['sha256']:
            raise OSError('Recovery packet content changed; retained for inspection')
    for name in owned:
        (packet / name).unlink()
    packet.rmdir()
