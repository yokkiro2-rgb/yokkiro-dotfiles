-- Автокоманды: поведение, зависящее от типа файла и событий.
local augroup = vim.api.nvim_create_augroup("UserConfig", { clear = true })

-- Вернуть курсор туда, где он был при прошлом закрытии файла.
vim.api.nvim_create_autocmd("BufReadPost", {
  group = augroup,
  callback = function(args)
    local mark = vim.api.nvim_buf_get_mark(args.buf, '"')
    local line_count = vim.api.nvim_buf_line_count(args.buf)
    if mark[1] > 0 and mark[1] <= line_count then
      pcall(vim.api.nvim_win_set_cursor, 0, mark)
      vim.cmd("normal! zz")
    end
  end,
})

-- Подсветка только что скопированного текста.
vim.api.nvim_create_autocmd("TextYankPost", {
  group = augroup,
  callback = function()
    vim.hl.on_yank({ higroup = "IncSearch", timeout = 160 })
  end,
})

-- Создавать недостающие каталоги при сохранении нового файла.
vim.api.nvim_create_autocmd("BufWritePre", {
  group = augroup,
  callback = function(args)
    if vim.bo[args.buf].buftype ~= "" then
      return
    end
    local dir = vim.fn.fnamemodify(vim.api.nvim_buf_get_name(args.buf), ":p:h")
    if dir ~= "" and vim.fn.isdirectory(dir) == 0 then
      vim.fn.mkdir(dir, "p")
    end
  end,
})

-- Проверять изменения файла на диске, когда окно терминала снова в фокусе.
vim.api.nvim_create_autocmd("FocusGained", {
  group = augroup,
  command = "checktime",
})

-- Аккуратно перестраивать окна при изменении размера терминала.
vim.api.nvim_create_autocmd("VimResized", {
  group = augroup,
  command = "tabdo wincmd =",
})

-- Настройки для конкретных языков.
vim.api.nvim_create_autocmd("FileType", {
  group = augroup,
  pattern = {
    "lua",
    "json",
    "jsonc",
    "yaml",
    "html",
    "css",
    "scss",
    "javascript",
    "typescript",
    "javascriptreact",
    "typescriptreact",
    "xml",
    "svg",
    "graphql",
    "toml",
    "sh",
    "bash",
    "zsh",
  },
  callback = function()
    vim.bo.expandtab = true
    vim.bo.shiftwidth = 2
    vim.bo.tabstop = 2
    vim.bo.softtabstop = 2
  end,
})

vim.api.nvim_create_autocmd("FileType", {
  group = augroup,
  pattern = { "python", "c", "cpp", "rust", "java", "go" },
  callback = function()
    vim.bo.expandtab = true
    vim.bo.shiftwidth = 4
    vim.bo.tabstop = 4
    vim.bo.softtabstop = 4
  end,
})

vim.api.nvim_create_autocmd("FileType", {
  group = augroup,
  pattern = "make",
  callback = function()
    vim.bo.expandtab = false
    vim.bo.shiftwidth = 4
    vim.bo.tabstop = 4
    vim.bo.softtabstop = 0
  end,
})

-- Текст: перенос строк и орфография.
vim.api.nvim_create_autocmd("FileType", {
  group = augroup,
  pattern = { "markdown", "text", "tex", "gitcommit", "asciidoc" },
  callback = function()
    vim.wo.wrap = true
    vim.wo.linebreak = true
    vim.wo.spell = true
    vim.wo.conceallevel = 2
  end,
})

-- Служебные окна без номеров строк.
vim.api.nvim_create_autocmd("FileType", {
  group = augroup,
  pattern = {
    "qf",
    "help",
    "man",
    "checkhealth",
    "lspinfo",
    "notify",
    "Trouble",
    "trouble",
    "neo-tree",
    "alpha",
    "snacks_dashboard",
  },
  callback = function()
    vim.wo.number = false
    vim.wo.relativenumber = false
    vim.wo.cursorline = false
    vim.wo.signcolumn = "no"
    vim.wo.foldcolumn = "0"
    vim.wo.wrap = true
  end,
})

vim.api.nvim_create_autocmd("FileType", {
  group = augroup,
  pattern = "terminal",
  callback = function()
    vim.wo.number = false
    vim.wo.relativenumber = false
    vim.wo.cursorline = false
    vim.wo.signcolumn = "no"
  end,
})

-- Дашборд не должен показывать панель вкладок и статусную строку.
vim.api.nvim_create_autocmd("FileType", {
  group = augroup,
  pattern = "alpha",
  callback = function()
    vim.opt.showtabline = 0
    vim.wo.statusline = ""
  end,
})

vim.api.nvim_create_autocmd("BufWinEnter", {
  group = augroup,
  callback = function()
    if vim.bo.filetype ~= "alpha" and vim.opt.showtabline:get() == 0 then
      vim.opt.showtabline = 2
    end
  end,
})

-- ── Пользовательские команды ────────────────────────────────────────────────
vim.api.nvim_create_user_command("Cheatsheet", function()
  require("config.cheatsheet").open()
end, { desc = "Шпаргалка по горячим клавишам" })

vim.api.nvim_create_user_command("Config", function()
  vim.cmd.edit(vim.fn.stdpath("config") .. "/init.lua")
end, { desc = "Открыть конфигурацию Neovim" })

-- Удобные опечатки-алиасы.
vim.api.nvim_create_user_command("Q", "qa", { desc = "Выйти из Neovim" })
vim.api.nvim_create_user_command("W", "write", { desc = "Сохранить файл" })
vim.api.nvim_create_user_command("Wq", "wq", { desc = "Сохранить и выйти" })
