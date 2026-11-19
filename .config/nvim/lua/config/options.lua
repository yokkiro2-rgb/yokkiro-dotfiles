-- Настройки, общие для всех файлов.
local opt = vim.opt

-- Провайдеры Perl/Python/Ruby/Node не используются: LSP и плагины работают
-- напрямую. Отключаем их, чтобы не тратить время на проверки при старте.
vim.g.loaded_perl_provider = 0
vim.g.loaded_python3_provider = 0
vim.g.loaded_ruby_provider = 0
vim.g.loaded_node_provider = 0

-- ── Внешний вид ─────────────────────────────────────────────────────────────
-- Локальные инструменты (~/.local/bin) и Rust (~/.cargo/bin) должны быть видны
-- LSP даже при запуске Neovim из графического окружения.
for _, dir in ipairs({ "~/.local/bin", "~/.cargo/bin" }) do
  local path = vim.fn.expand(dir)
  if vim.fn.isdirectory(path) == 1 and not vim.env.PATH:find(path, 1, true) then
    vim.env.PATH = path .. ":" .. vim.env.PATH
  end
end

opt.termguicolors = true
opt.background = "dark"
opt.number = true
opt.relativenumber = true
opt.cursorline = true
opt.cursorlineopt = { "number", "line" }
opt.signcolumn = "yes:2"
opt.colorcolumn = "100"
opt.wrap = false
opt.linebreak = true
opt.breakindent = true
opt.scrolloff = 8
opt.sidescrolloff = 8
opt.splitright = true
opt.splitbelow = true
opt.showmode = false
opt.ruler = false
opt.laststatus = 3
opt.cmdheight = 1
opt.pumheight = 12
opt.pumblend = 10
opt.winblend = 0
opt.showtabline = 2
opt.fillchars = { eob = " ", fold = " ", vert = "│", diff = "╱" }
opt.list = true
opt.listchars = { tab = "▸ ", trail = "·", nbsp = "␣", extends = "›", precedes = "‹" }
opt.guicursor = "n-v-c:block,i-ci-ve:ver25,r-cr:hor20,o:hor50,a:Cursor/lCursor"
opt.foldmethod = "expr"
opt.foldexpr = "v:lua.vim.treesitter.foldexpr()"
opt.foldlevel = 99
opt.foldlevelstart = 99
opt.foldcolumn = "0"
opt.winborder = "rounded"

-- ── Поведение ───────────────────────────────────────────────────────────────
opt.mouse = "a"
opt.clipboard = "unnamedplus"
opt.undofile = true
opt.undolevels = 10000
opt.swapfile = false
opt.backup = false
opt.autoread = true
opt.confirm = true
opt.updatetime = 300
opt.timeoutlen = 400
opt.ttimeoutlen = 10
opt.redrawtime = 1500
opt.fileencoding = "utf-8"

-- ── Поиск ───────────────────────────────────────────────────────────────────
opt.ignorecase = true
opt.smartcase = true
opt.incsearch = true
opt.hlsearch = true
opt.inccommand = "split"
opt.path:append("**")
opt.wildmode = "longest:full,full"
opt.wildoptions = "pum"
opt.grepprg = "rg --vimgrep --smart-case --hidden --glob=!.git"
opt.grepformat = "%f:%l:%c:%m"

-- ── Отступы (значения по умолчанию; для отдельных языков — в autocmds) ──────
opt.expandtab = true
opt.tabstop = 4
opt.shiftwidth = 4
opt.softtabstop = 4
opt.smartindent = true
opt.shiftround = true

-- ── Дополнение ──────────────────────────────────────────────────────────────
opt.completeopt = { "menu", "menuone", "noselect" }
opt.shortmess:append({ c = true, C = true })
opt.diffopt:append("linematch:60")

-- Постоянная история изменений: файлы .un~ переживают перезапуск Neovim.
local undodir = vim.fn.stdpath("state") .. "/undo"
vim.fn.mkdir(undodir, "p")
opt.undodir = undodir

if
  vim.fn.executable("wl-copy") == 0
  and vim.fn.executable("xclip") == 0
  and vim.fn.executable("xsel") == 0
then
  vim.schedule(function()
    vim.notify(
      "Нет wl-copy/xclip: системный буфер обмена недоступен",
      vim.log.levels.WARN
    )
  end)
end

-- Автоформат при сохранении (переключается <Space>uf).
vim.g.autoformat = true
