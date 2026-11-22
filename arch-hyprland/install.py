#!/usr/bin/env python3
"""Copy only the exported allowlist. Dry-run unless --apply is supplied."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import tempfile

ROOT = Path(__file__).resolve().parent


def entries():
    return sorted(p for p in (ROOT / 'home').rglob('*') if p.is_file() or p.is_symlink())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', type=Path, default=Path.home())
    parser.add_argument('--apply', action='store_true', help='write files and back up conflicts')
    args = parser.parse_args()
    target = args.target.expanduser().resolve()
    if args.apply and os.geteuid() == 0:
        parser.error('Do not run with sudo/root')
    # Templates contain shell, Lua, Python and hyprlang paths. Restrict the
    # replacement rather than silently generating unsafe or malformed syntax.
    if not re.fullmatch(r'/[A-Za-z0-9_./-]+', str(target)):
        parser.error('Target must be an absolute path using ASCII letters, digits, _, ., / or -')
    if not target.is_dir():
        parser.error('Target directory must already exist')
    if 'XDG_CONFIG_HOME' in os.environ and Path(os.environ['XDG_CONFIG_HOME']) != target / '.config':
        parser.error('This snapshot requires the standard ~/.config location')
    operations = []
    # Preflight all parents before making any changes: never follow ~/.config
    # or another parent symlink into an unrelated directory.
    for source in entries():
        rel = source.relative_to(ROOT / 'home')
        output = target / rel
        for parent in output.parents:
            if parent == target:
                break
            if parent.is_symlink() or (parent.exists() and not parent.is_dir()):
                parser.error(f'Unsafe parent: {parent}')
        if output.exists() and output.is_dir() and not output.is_symlink():
            parser.error(f'File destination is a directory: {output}')
        if source.is_symlink():
            link = os.readlink(source)
            if not link.startswith('/usr/share/themes/adw-gtk3/'):
                parser.error(f'Unexpected source link: {source}')
            if args.apply and not Path(link).exists():
                parser.error(f'Install adw-gtk-theme first: {link}')
        operations.append((source, rel, output))
        print(f'{"BACKUP + COPY" if output.exists() or output.is_symlink() else "COPY"} {rel}')
    if not args.apply:
        print(f'\nPreview only: {len(operations)} entries. Add --apply to write to {target}.')
        return
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    backup = target / '.dotfiles-backups' / stamp
    if (target / '.dotfiles-backups').is_symlink():
        parser.error('Backup directory must not be a symlink')
    backup.mkdir(parents=True, mode=0o700)
    manifest = []
    for source, rel, output in operations:
        existed = output.exists() or output.is_symlink()
        if existed:
            saved = backup / 'files' / rel
            saved.parent.mkdir(parents=True, exist_ok=True)
            if output.is_symlink():
                saved.symlink_to(os.readlink(output))
            else:
                shutil.copy2(output, saved)
        # Save progress first so a failed installation can still be restored.
        manifest.append({'path': str(rel), 'existed': existed})
        (backup / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
        output.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix='.dotfiles-', dir=output.parent)
        os.close(fd)
        temporary = Path(temporary)
        try:
            if source.is_symlink():
                temporary.unlink()
                temporary.symlink_to(os.readlink(source))
            else:
                data = source.read_bytes()
                try:
                    data = data.decode('utf-8').replace('@HOME@', str(target)).encode('utf-8')
                except UnicodeDecodeError:
                    pass
                temporary.write_bytes(data)
                temporary.chmod(source.stat().st_mode & 0o777)
            temporary.replace(output)
        finally:
            if temporary.exists() or temporary.is_symlink():
                temporary.unlink()
    print(f'\nInstalled {len(operations)} entries. Backup: {backup}')
    print('No packages, services or running processes were changed.')


if __name__ == '__main__':
    main()
