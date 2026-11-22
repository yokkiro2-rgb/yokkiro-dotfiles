#!/usr/bin/env python3
"""Restore one install.py backup. Preview unless --apply is supplied."""
import argparse
import json
import os
from pathlib import Path
import shutil


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('backup', type=Path)
    parser.add_argument('--target', type=Path, default=Path.home())
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    target = args.target.expanduser().resolve()
    backup = args.backup.expanduser().resolve()
    if args.apply and os.geteuid() == 0:
        parser.error('Do not run with sudo/root')
    if backup.parent != target / '.dotfiles-backups':
        parser.error('Backup must be directly inside TARGET/.dotfiles-backups')
    manifest = json.loads((backup / 'manifest.json').read_text())
    operations = []
    for entry in manifest:
        rel = Path(entry['path'])
        if rel.is_absolute() or '..' in rel.parts or not rel.parts:
            parser.error(f'Unsafe path: {rel}')
        output = target / rel
        saved = backup / 'files' / rel
        for parent in output.parents:
            if parent == target:
                break
            if parent.is_symlink() or (parent.exists() and not parent.is_dir()):
                parser.error(f'Unsafe parent: {parent}')
        if output.is_dir() and not output.is_symlink():
            parser.error(f'Refusing directory: {output}')
        if entry['existed'] and not (saved.is_file() or saved.is_symlink()):
            parser.error(f'Missing backup: {saved}')
        operations.append((entry['existed'], saved, output))
        print(f'{"RESTORE" if entry["existed"] else "REMOVE"} {rel}')
    if not args.apply:
        print('Preview only. Add --apply to restore.')
        return
    for existed, saved, output in operations:
        if output.is_symlink() or output.exists():
            output.unlink()
        if existed:
            output.parent.mkdir(parents=True, exist_ok=True)
            if saved.is_symlink():
                output.symlink_to(os.readlink(saved))
            else:
                shutil.copy2(saved, output)
    print('Restored. Backup retained.')


if __name__ == '__main__':
    main()
