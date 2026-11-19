#!/bin/bash
# Install tracked desktop files from a checkout without putting Git in $HOME.
set -euo pipefail
umask 077

die() { printf '%s\n' "$*" >&2; exit 1; }
case "${1:-}" in
    '') dry_run=false ;;
    --dry-run) dry_run=true ;;
    *) die "Usage: $0 [--dry-run]" ;;
esac
(( $# <= 1 )) || die "Usage: $0 [--dry-run]"
(( EUID != 0 )) || die 'Run as the desktop user, not root.'
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)
home=$(cd -- "$HOME" && pwd -P)
[[ $HOME == "$home" && $home =~ ^(/[A-Za-z0-9_.-]+)+$ ]] ||
    die 'HOME must be an absolute, non-symlink path without spaces or shell metacharacters.'
[[ $repo != "$home" ]] || die 'Run this from a separate checkout, not the live home repository.'

tracked=$(git -C "$repo" ls-files -- \
    .gtkrc-2.0 .config/{hypr,waybar,fuzzel,swaync,yokkiro,kitty,gtk-3.0,gtk-4.0,xsettingsd,Thunar} \
    ':(glob).local/bin/yokkiro-*' ':(glob).local/lib/yokkiro/*.py' \
    .local/share/fonts/yokkiro-big-shoulders Pictures/wallpapers/clannadwal.png)
[[ -n $tracked ]] || die 'No desktop files found. Run this from a Git checkout.'
mapfile -t files <<< "$tracked"

# Check all destinations before writing anything. Never write through symlinks.
for path in "${files[@]}"; do
    [[ -f $repo/$path && ! -L $repo/$path ]] || die "Not a regular source file: $path"
    destination="$home/$path"
    [[ ! -L $destination && ( ! -e $destination || -f $destination ) ]] ||
        die "Not a regular destination file: $destination"
    parent=${destination%/*}
    while [[ $parent != "$home" ]]; do
        [[ ! -L $parent && ( ! -e $parent || -d $parent ) ]] ||
            die "Not a regular destination directory: $parent"
        parent=${parent%/*}
    done
done

render() {
    case "$1" in
        *.png|*.ttf) cat -- "$repo/$1" ;;
        *) sed "s|/home/yokkiro/|$home/|g" -- "$repo/$1" ;;
    esac
}

backup=''
temporary=''
trap '[[ -z $temporary ]] || rm -f -- "$temporary"' EXIT
for path in "${files[@]}"; do
    destination="$home/$path"
    if [[ -f $destination ]] &&
        { [[ ! -x $repo/$path ]] || [[ -x $destination ]]; } &&
        render "$path" | cmp -s -- "$destination" -; then
        continue
    fi
    if $dry_run; then
        if [[ -f $destination ]]; then
            printf 'Would back up and replace: %s\n' "$path"
        else
            printf 'Would install: %s\n' "$path"
        fi
        continue
    fi
    if [[ -f $destination ]]; then
        if [[ -z $backup ]]; then
            backup=$(mktemp -d "$home/.yokkiro-backup.XXXXXXXX")
            printf 'Backup: %s\n' "$backup"
        fi
        if [[ $path == */* ]]; then
            mkdir -p -- "$backup/${path%/*}"
        fi
        cp -p -- "$destination" "$backup/$path"
    fi
    mkdir -p -- "${destination%/*}"
    temporary=$(mktemp "${destination%/*}/.yokkiro-install.XXXXXXXX")
    render "$path" > "$temporary"
    if [[ -x $repo/$path ]]; then
        chmod u+x -- "$temporary"
    fi
    mv -T -- "$temporary" "$destination"
    temporary=''
    printf 'Installed: %s\n' "$path"
done
