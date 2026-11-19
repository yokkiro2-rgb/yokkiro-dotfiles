-- ============================================================================
--  Neovim — конфигурация «как IDE»
--  Лидер-клавиша: <Space>.  Шпаргалка: <F1> или :Cheatsheet
-- ============================================================================

vim.g.mapleader = " "
vim.g.maplocalleader = " "
vim.g.have_nerd_font = true

require("config.options")
require("config.keymaps")
require("config.autocmds")
require("config.lazy")
