"""Create repository anchors without replacing existing paths.

Ancestor checks are bounded refusal, not protection against concurrent renames.
"""
import os
from pathlib import Path
import stat
import sys


def check_ancestors(repo):
    for directory in [repo / '.agents', repo / '.agents/rules']:
        try:
            mode = directory.lstat().st_mode
        except FileNotFoundError:
            continue
        if not stat.S_ISDIR(mode):
            raise ValueError(f'Anchor ancestor is not a real directory: {directory}')


def main():
    mode, root = sys.argv[1:]
    repo = Path(root)
    try:
        check_ancestors(repo)
        if mode == 'check':
            return
        if mode != 'create':
            raise ValueError('Unknown anchor operation')
        content = sys.stdin.buffer.read()
        (repo / '.agents/rules').mkdir(parents=True, exist_ok=True)
        check_ancestors(repo)
        for anchor in [repo / '.agents/rules/secondbrain.md', repo / '.hermes.md']:
            try:
                fd = os.open(anchor, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
            except FileExistsError:
                print(f'[INFO] Preserved existing anchor path: {anchor.name}')
                continue
            with os.fdopen(fd, 'wb') as stream:
                stream.write(content)
            print(f'[INFO] Created anchor: {anchor.name}')
    except (OSError, ValueError) as exc:
        print(f'[ERROR] Anchor operation failed: {exc}', file=sys.stderr)
        raise SystemExit(2)


if __name__ == '__main__':
    main()
