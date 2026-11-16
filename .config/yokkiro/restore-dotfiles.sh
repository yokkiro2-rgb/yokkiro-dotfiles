#!/bin/bash
# Deploy the desktop config from the private yokkiro-dotfiles repo.
# For a fresh machine: install git, run `gh auth login`, then run this script.
set -euo pipefail
repo="${1:-https://github.com/yokkiro2-rgb/yokkiro-dotfiles.git}"
cd "$HOME"
if [[ -e .git ]]; then
    echo "This home already has a dotfiles repo (.git); refusing to overwrite." >&2
    exit 1
fi
git init -q
git remote add origin "$repo"
git fetch -q origin
git checkout -q -f -B main origin/main
echo "Restored. Log out and back in (or reboot) so everything applies."
