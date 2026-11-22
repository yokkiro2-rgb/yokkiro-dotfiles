#!/usr/bin/env bash
# Установка инструментов для Neovim в ~/.local (без sudo).
# Скрипт идемпотентный: уже установленные инструменты пропускаются.
set -euo pipefail

BIN="$HOME/.local/bin"
SHARE="$HOME/.local/share"
TOOLS="$SHARE/nvim-tools"
TMP="$(mktemp -d /tmp/nvim-tools.XXXXXX)"
trap 'rm -rf "$TMP"' EXIT

mkdir -p "$BIN" "$SHARE" "$TOOLS"
export PATH="$BIN:$SHARE/node/bin:$HOME/.cargo/bin:$PATH"

log() { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m !!\033[0m %s\n' "$*" >&2; }

download() {
    curl -fL --retry 3 --retry-delay 2 --connect-timeout 20 -o "$2" "$1"
}

github_asset() {
    # $1 = owner/repo, $2 = regexp for asset name
    curl -fsSL \
        -H "Accept: application/vnd.github+json" \
        -H "User-Agent: nvim-setup-script" \
        "https://api.github.com/repos/$1/releases/latest" \
        | python3 -c '
import json, re, sys
data = json.load(sys.stdin)
pattern = re.compile(sys.argv[1])
for asset in data.get("assets", []):
    if pattern.search(asset["name"]):
        print(asset["browser_download_url"])
        break
' "$2"
}

extract_zip() {
    python3 -m zipfile -e "$1" "$2"
}

# ── Lua language server ─────────────────────────────────────────────────────
if ! command -v lua-language-server >/dev/null 2>&1; then
    log "LuaLS (lua-language-server)"
    url="$(github_asset LuaLS/lua-language-server 'linux-x64\.tar\.gz$')"
    download "$url" "$TMP/luals.tar.gz"
    rm -rf "$SHARE/lua-language-server"
    mkdir -p "$SHARE/lua-language-server"
    tar -xzf "$TMP/luals.tar.gz" -C "$SHARE/lua-language-server"
    chmod +x "$SHARE/lua-language-server/bin/lua-language-server"
    ln -sf "$SHARE/lua-language-server/bin/lua-language-server" "$BIN/lua-language-server"
else
    log "LuaLS уже установлен"
fi

# ── clangd + clang-format ───────────────────────────────────────────────────
if ! command -v clangd >/dev/null 2>&1; then
    log "clangd"
    url="$(github_asset clangd/clangd 'clangd-linux-.*\.zip$')"
    download "$url" "$TMP/clangd.zip"
    rm -rf "$SHARE/clangd"
    mkdir -p "$SHARE/clangd"
    extract_zip "$TMP/clangd.zip" "$SHARE/clangd"
    bindir="$(find "$SHARE/clangd" -type d -name bin | head -n1)"
    for tool in clangd clang-format clang-tidy; do
        if [ -f "$bindir/$tool" ]; then
            chmod +x "$bindir/$tool"
            ln -sf "$bindir/$tool" "$BIN/$tool"
        fi
    done
else
    log "clangd уже установлен"
fi

# ── ruff (LSP + форматтер Python) ───────────────────────────────────────────
if ! command -v ruff >/dev/null 2>&1; then
    log "ruff"
    url="$(github_asset astral-sh/ruff 'x86_64-unknown-linux-gnu\.tar\.gz$')"
    download "$url" "$TMP/ruff.tar.gz"
    mkdir -p "$TMP/ruff"
    tar -xzf "$TMP/ruff.tar.gz" -C "$TMP/ruff"
    find "$TMP/ruff" -type f -name ruff -exec install -m 755 {} "$BIN/ruff" \;
else
    log "ruff уже установлен"
fi

# ── stylua ──────────────────────────────────────────────────────────────────
if ! command -v stylua >/dev/null 2>&1; then
    log "stylua"
    url="$(github_asset JohnnyMorganz/StyLua 'stylua-linux-x86_64\.zip$')"
    download "$url" "$TMP/stylua.zip"
    rm -rf "$TMP/stylua"
    mkdir -p "$TMP/stylua"
    extract_zip "$TMP/stylua.zip" "$TMP/stylua"
    install -m 755 "$TMP/stylua/stylua" "$BIN/stylua"
else
    log "stylua уже установлен"
fi

# ── shfmt ───────────────────────────────────────────────────────────────────
if ! command -v shfmt >/dev/null 2>&1; then
    log "shfmt"
    url="$(github_asset mvdan/sh 'linux_amd64$')"
    download "$url" "$BIN/shfmt"
    chmod +x "$BIN/shfmt"
else
    log "shfmt уже установлен"
fi

# ── taplo (TOML LSP) ────────────────────────────────────────────────────────
if ! command -v taplo >/dev/null 2>&1; then
    log "taplo"
    url="$(github_asset tamasfe/taplo 'taplo-linux-x86_64\.gz$')"
    download "$url" "$TMP/taplo.gz"
    python3 - "$TMP/taplo.gz" "$BIN/taplo" <<'PY'
import gzip, shutil, sys
with gzip.open(sys.argv[1], "rb") as src, open(sys.argv[2], "wb") as dst:
    shutil.copyfileobj(src, dst)
PY
    chmod +x "$BIN/taplo"
else
    log "taplo уже установлен"
fi

# ── marksman (Markdown LSP) ─────────────────────────────────────────────────
if ! command -v marksman >/dev/null 2>&1; then
    log "marksman"
    url="$(github_asset artempyanykh/marksman 'marksman-linux-x64$')"
    download "$url" "$BIN/marksman"
    chmod +x "$BIN/marksman"
else
    log "marksman уже установлен"
fi

# ── fd (быстрый поиск файлов для Telescope) ─────────────────────────────────
if ! command -v fd >/dev/null 2>&1; then
    log "fd"
    url="$(github_asset sharkdp/fd 'x86_64-unknown-linux-gnu\.tar\.gz$')"
    download "$url" "$TMP/fd.tar.gz"
    mkdir -p "$TMP/fd"
    tar -xzf "$TMP/fd.tar.gz" -C "$TMP/fd"
    find "$TMP/fd" -type f -name fd -exec install -m 755 {} "$BIN/fd" \;
else
    log "fd уже установлен"
fi

# ── shellcheck (диагностика bash через bash-language-server) ─────────────────
if ! command -v shellcheck >/dev/null 2>&1; then
    log "shellcheck"
    url="$(github_asset koalaman/shellcheck 'linux\.x86_64\.tar\.xz$')"
    download "$url" "$TMP/shellcheck.tar.xz"
    mkdir -p "$TMP/shellcheck"
    tar -xJf "$TMP/shellcheck.tar.xz" -C "$TMP/shellcheck"
    find "$TMP/shellcheck" -type f -name shellcheck -exec install -m 755 {} "$BIN/shellcheck" \;
else
    log "shellcheck уже установлен"
fi

# ── Rust (rust-analyzer, rustfmt) ───────────────────────────────────────────
if command -v rustc >/dev/null 2>&1 \
    && command -v rust-analyzer >/dev/null 2>&1 \
    && command -v rustfmt >/dev/null 2>&1; then
    log "Rust уже установлен ($(rustc --version))"
else
    log "Rust (rustup: rust-analyzer + rustfmt)"
    if [ ! -x "$HOME/.cargo/bin/rustup" ]; then
        curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs \
            | sh -s -- -y --profile minimal --no-modify-path
    fi
    "$HOME/.cargo/bin/rustup" component add rust-analyzer rustfmt rust-src \
        || warn "не удалось добавить rust-analyzer/rustfmt/rust-src"
fi

# ── Node.js (для jsonls, yamlls, bashls, ts_ls, prettier) ───────────────────
if ! command -v node >/dev/null 2>&1; then
    log "Node.js 22 LTS"
    nodever="$(curl -fsSL https://nodejs.org/dist/index.json | python3 -c '
import json, sys
data = json.load(sys.stdin)
for release in data:
    if release["version"].startswith("v22."):
        print(release["version"])
        break
')"
    url="https://nodejs.org/dist/${nodever}/node-${nodever}-linux-x64.tar.xz"
    download "$url" "$TMP/node.tar.xz"
    rm -rf "$SHARE/node"
    mkdir -p "$SHARE/node" "$TMP/node"
    tar -xJf "$TMP/node.tar.xz" -C "$TMP/node" --strip-components=1
    cp -a "$TMP/node/." "$SHARE/node/"
    for tool in node npm npx; do
        ln -sf "$SHARE/node/bin/$tool" "$BIN/$tool"
    done
else
    log "Node.js уже установлен ($(node --version))"
fi

# ── npm-пакеты ──────────────────────────────────────────────────────────────
if ! command -v bash-language-server >/dev/null 2>&1 \
    || ! command -v yaml-language-server >/dev/null 2>&1 \
    || ! command -v vscode-json-language-server >/dev/null 2>&1 \
    || ! command -v typescript-language-server >/dev/null 2>&1 \
    || ! command -v prettier >/dev/null 2>&1; then
    log "npm: bashls, yamlls, jsonls/cssls/html, ts_ls, prettier"
    npm install -g --prefix "$HOME/.local" --no-fund --no-audit \
        bash-language-server \
        yaml-language-server \
        vscode-langservers-extracted \
        typescript@5.9 \
        typescript-language-server \
        prettier
else
    log "npm-пакеты уже установлены"
fi

log "Готово. Проверка:"
for tool in lua-language-server clangd ruff stylua shfmt taplo marksman fd node npm bash-language-server yaml-language-server vscode-json-language-server typescript-language-server prettier shellcheck rg rustc cargo rust-analyzer rustfmt; do
    if command -v "$tool" >/dev/null 2>&1; then
        printf '  ✓ %-32s %s\n' "$tool" "$(command -v "$tool")"
    else
        warn "не найден: $tool"
    fi
done
