-- Горячие клавиши. Лидер — <Space>.
local map = vim.keymap.set

local function desc(d)
  return { noremap = true, silent = true, desc = d }
end

-- ── Файл ────────────────────────────────────────────────────────────────────
map({ "n", "v", "s" }, "<C-s>", "<cmd>w<cr><esc>", desc("Сохранить файл"))
map("i", "<C-s>", "<C-o><cmd>w<cr>", desc("Сохранить файл"))
map("n", "<leader>w", "<cmd>w<cr>", desc("Сохранить файл"))
map("n", "<leader>fn", "<cmd>enew<cr>", desc("Новый файл"))
map("n", "<leader>fp", function()
  local path = vim.fn.expand("%:p")
  if path == "" then
    vim.notify("У буфера нет имени", vim.log.levels.WARN)
    return
  end
  vim.fn.setreg("+", path)
  vim.notify("Путь скопирован: " .. path, vim.log.levels.INFO)
end, desc("Скопировать полный путь файла"))

-- ── Выход ───────────────────────────────────────────────────────────────────
map("n", "<leader>qq", "<cmd>qa<cr>", desc("Выйти из Neovim"))
map("n", "<leader>qw", "<cmd>wqa<cr>", desc("Сохранить всё и выйти"))
map("n", "<leader>qQ", "<cmd>qa!<cr>", desc("Выйти без сохранения"))
map("n", "<Esc>", "<cmd>nohlsearch<cr><Esc>", desc("Убрать подсветку поиска"))

-- ── Окна ────────────────────────────────────────────────────────────────────
map("n", "<C-h>", "<C-w>h", desc("Окно влево"))
map("n", "<C-j>", "<C-w>j", desc("Окно вниз"))
map("n", "<C-k>", "<C-w>k", desc("Окно вверх"))
map("n", "<C-l>", "<C-w>l", desc("Окно вправо"))
map("n", "<leader>ov", "<C-w>v", desc("Разделить вертикально"))
map("n", "<leader>oh", "<C-w>s", desc("Разделить горизонтально"))
map("n", "<leader>oc", "<C-w>c", desc("Закрыть окно"))
map("n", "<leader>oo", "<C-w>o", desc("Оставить только это окно"))
map("n", "<leader>o=", "<C-w>=", desc("Выровнять окна"))
map("n", "<C-Up>", "<cmd>resize +2<cr>", desc("Увеличить высоту окна"))
map("n", "<C-Down>", "<cmd>resize -2<cr>", desc("Уменьшить высоту окна"))
map(
  "n",
  "<C-Left>",
  "<cmd>vertical resize -2<cr>",
  desc("Уменьшить ширину окна")
)
map(
  "n",
  "<C-Right>",
  "<cmd>vertical resize +2<cr>",
  desc("Увеличить ширину окна")
)

-- ── Буферы (вкладки) ────────────────────────────────────────────────────────
map("n", "<Tab>", "<cmd>bnext<cr>", desc("Следующий буфер"))
map("n", "<S-Tab>", "<cmd>bprevious<cr>", desc("Предыдущий буфер"))
map("n", "<leader>bn", "<cmd>bnext<cr>", desc("Следующий буфер"))
map("n", "<leader>bp", "<cmd>bprevious<cr>", desc("Предыдущий буфер"))
map("n", "<leader>bd", "<cmd>bdelete<cr>", desc("Закрыть буфер"))
map(
  "n",
  "<leader>bo",
  "<cmd>BufferLineCloseOthers<cr>",
  desc("Закрыть другие буферы")
)
map(
  "n",
  "<leader>bl",
  "<cmd>BufferLineCloseRight<cr>",
  desc("Закрыть буферы справа")
)
map(
  "n",
  "<leader>bh",
  "<cmd>BufferLineCloseLeft<cr>",
  desc("Закрыть буферы слева")
)
for i = 1, 9 do
  map("n", "<leader>" .. i, "<cmd>BufferLineGoToBuffer " .. i .. "<cr>", desc("Буфер " .. i))
end

-- ── Файловое дерево ─────────────────────────────────────────────────────────
map("n", "<leader>e", function()
  require("neo-tree.command").execute({ toggle = true, reveal = true })
end, desc("Дерево файлов"))
map("n", "<leader>E", function()
  require("neo-tree.command").execute({ focus = true })
end, desc("Фокус в дерево файлов"))

-- ── Редактирование ──────────────────────────────────────────────────────────
map("n", "<A-j>", "<cmd>m .+1<cr>==", desc("Переместить строку вниз"))
map("n", "<A-k>", "<cmd>m .-2<cr>==", desc("Переместить строку вверх"))
map("v", "<A-j>", ":m '>+1<cr>gv=gv", desc("Переместить блок вниз"))
map("v", "<A-k>", ":m '<-2<cr>gv=gv", desc("Переместить блок вверх"))
map("v", "<", "<gv", desc("Отступ влево"))
map("v", ">", ">gv", desc("Отступ вправо"))
map("x", "p", '"_dP', desc("Вставить без потери регистра"))
map({ "n", "v" }, "<leader>p", '"0p', desc("Вставить последний янк"))
map("n", "J", "mzJ`z", desc("Соединить строки, сохранив курсор"))
map("n", "<C-d>", "<C-d>zz", desc("Прокрутить вниз"))
map("n", "<C-u>", "<C-u>zz", desc("Прокрутить вверх"))
map("n", "n", "nzzzv", desc("Следующее совпадение"))
map("n", "N", "Nzzzv", desc("Предыдущее совпадение"))
map("n", "]q", "<cmd>cnext<cr>", desc("Следующая запись quickfix"))
map("n", "[q", "<cmd>cprevious<cr>", desc("Предыдущая запись quickfix"))

-- ── Терминал ────────────────────────────────────────────────────────────────
map(
  "n",
  "<leader>tt",
  "<cmd>ToggleTerm direction=float<cr>",
  desc("Терминал (плавающий)")
)
map(
  "n",
  "<leader>th",
  "<cmd>ToggleTerm direction=horizontal<cr>",
  desc("Терминал снизу")
)
map(
  "n",
  "<leader>tv",
  "<cmd>ToggleTerm direction=vertical<cr>",
  desc("Терминал справа")
)
map("t", "<Esc><Esc>", "<C-\\><C-n>", desc("Выйти из режима терминала"))
map("t", "<C-h>", "<C-\\><C-n><C-w>h", desc("Из терминала в окно слева"))
map("t", "<C-j>", "<C-\\><C-n><C-w>j", desc("Из терминала в окно снизу"))
map("t", "<C-k>", "<C-\\><C-n><C-w>k", desc("Из терминала в окно сверху"))
map("t", "<C-l>", "<C-\\><C-n><C-w>l", desc("Из терминала в окно справа"))

-- ── Переключатели ───────────────────────────────────────────────────────────
map("n", "<leader>uf", function()
  vim.g.autoformat = not vim.g.autoformat
  vim.notify(
    "Автоформат при сохранении: "
      .. (vim.g.autoformat and "вкл" or "выкл")
  )
end, desc("Автоформат при сохранении"))

map("n", "<leader>uh", function()
  local ok, hints = pcall(function()
    return vim.lsp.inlay_hint
  end)
  if not ok or not hints then
    vim.notify("Inlay hints недоступны", vim.log.levels.WARN)
    return
  end
  local enabled = false
  pcall(function()
    enabled = hints.is_enabled({ bufnr = 0 })
  end)
  hints.enable(not enabled, { bufnr = 0 })
  vim.notify("Подсказки типов: " .. (not enabled and "вкл" or "выкл"))
end, desc("Подсказки типов (inlay hints)"))

map("n", "<leader>us", function()
  vim.opt.spell = not vim.opt.spell
  vim.notify(
    "Проверка орфографии: " .. (vim.opt.spell:get() and "вкл" or "выкл")
  )
end, desc("Проверка орфографии"))

map("n", "<leader>uw", function()
  vim.opt.wrap = not vim.opt.wrap
  vim.notify("Перенос строк: " .. (vim.opt.wrap:get() and "вкл" or "выкл"))
end, desc("Перенос строк"))

map("n", "<leader>un", function()
  vim.opt.relativenumber = not vim.opt.relativenumber
end, desc("Относительные номера строк"))

map("n", "<leader>ul", function()
  vim.opt.list = not vim.opt.list
end, desc("Показывать невидимые символы"))

-- ── Форматирование ──────────────────────────────────────────────────────────
map({ "n", "v" }, "<leader>cf", function()
  require("conform").format({ async = true, lsp_format = "fallback" })
end, desc("Форматировать файл/выделение"))

-- ── Помощь ──────────────────────────────────────────────────────────────────
map("n", "<F1>", function()
  require("config.cheatsheet").open()
end, desc("Шпаргалка по горячим клавишам"))
map("n", "<leader>?", function()
  require("config.cheatsheet").open()
end, desc("Шпаргалка по горячим клавишам"))
