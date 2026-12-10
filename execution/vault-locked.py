#!/usr/bin/env python3
"""Run a cooperating vault command under the store's existing flock inode.

No environment-variable bypass or unlink-on-exit: waiters must share one inode.
The child inherits the held descriptor so killing this supervisor cannot drop
exclusion while the command remains alive. This does not lock external editors.
"""
import fcntl
import os
from pathlib import Path
import subprocess
import sys


def main():
    vault, script, *args = sys.argv[1:]
    # Preview does not mutate canonical state and must not create a lock file.
    if Path(script).name == 'clean-vault-body.sh' and args == ['--dry-run']:
        return subprocess.call(['bash', script, *args])
    root = Path(vault).resolve()
    state = root / '.secondbrain'
    if state.is_symlink():
        raise OSError('Refusing symlinked vault lock directory')
    state.mkdir(exist_ok=True)
    fd = os.open(state / 'write.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        return subprocess.call(['bash', script, *args], pass_fds=(fd,))
    finally:
        # Close, do not unlink or explicitly unlock a description still held
        # by descendants. Kernel releases it when the final descriptor closes.
        os.close(fd)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except OSError as exc:
        print(f'[FAIL] Vault exclusion unavailable: {exc}', file=sys.stderr)
        sys.exit(3)
