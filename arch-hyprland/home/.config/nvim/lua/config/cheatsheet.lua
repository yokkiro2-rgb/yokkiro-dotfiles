-- Плавающая шпаргалка по горячим клавишам: <F1> / :Cheatsheet
local M = {}

local content = [[
# Neovim — шпаргалка

`<Space>` — лидер-клавиша. `:q` — выход, `q` — закрыть это окно, `j/k` — прокрутка.
`<F1>` или `<Space>?` — эта шпаргалка.

## Выход и файлы
- `:q` — закрыть окно
- `:qa` — выйти из Neovim
- `:qa!` — выйти без сохранения
- `<Space>qq` — выйти · `<Space>qw` — сохранить и выйти
- `<C-s>` или `<Space>w` — сохранить
- `<Space>fn` — новый файл · `<Space>fp` — скопировать путь

## Поиск и файлы
- `<Space>e` — дерево файлов (Neo-tree)
- `<C-p>` / `<Space>ff` — найти файл
- `<Space>fr` — недавние файлы
- `<Space>fo` — умный поиск: все, свежие, папки, конфиги
- `<Space>fm` — свежие файлы · `<Space>fD` — только папки
- `<Space>fc` — конфиг Neovim · `<Space>fC` — все конфиги `~/.config`
- `<Space>fg` — поиск по проекту (grep)
- `<Space>fw` — искать слово под курсором
- `<Space>/` — поиск в текущем буфере
- `<Space>sr` — замена по проекту (grug-far)
- `<Space>sw` — заменить слово под курсором
- `<Space>sb` — замена в текущем файле
- `<Space>fd` — диагностика проекта · `<Space>fh` — справка
- `<Space>fS` — символы проекта · `<Space>fq` — quickfix
- `/` `n` `N` — обычный поиск и переход по совпадениям
- `s` — прыжок по меткам (Flash): нажми `s`, затем 2 символа
- `<Space>fk` — все горячие клавиши Neovim

## Буферы и окна
- `Tab` / `Shift-Tab` — следующий / предыдущий буфер
- `<Space>1…9` — перейти к буферу по номеру
- `<Space>bd` — закрыть буфер · `<Space>bo` — закрыть остальные
- `<C-h>` `<C-j>` `<C-k>` `<C-l>` — переход между окнами
- `<Space>ov` — разделить вертикально · `<Space>oh` — горизонтально
- `<Space>oc` — закрыть окно · `<Space>oo` — оставить одно

## Код и LSP
- `gd` — к определению · `gI` — к реализации · `gy` — к типу
- `K` — документация под курсором
- `<Space>rn` или `F2` — переименовать символ
- `<Space>ca` — действия кода (быстрое исправление)
- `<Space>lr` — все ссылки · `<Space>ls` — символы файла
- `<Space>lw` — символы проекта · `<Space>ld` — диагностика строки
- `[d` / `]d` — предыдущая / следующая ошибка
- `<Space>cf` — форматировать файл
- `<Space>xx` — панель всех ошибок · `<Space>xX` — ошибки буфера
- `<Space>xs` — структура файла · `<Space>xl` — LSP-объекты
- `<Space>xt` — все TODO / FIXME · `<Space>xq` — quickfix
- `<Space>uh` — подсказки типов (inlay hints)

## Дополнение и сниппеты
- `Ctrl-Space` — открыть меню дополнения
- `Ctrl-n` / `Ctrl-p` — выбрать вариант
- `Enter` — подтвердить · `Ctrl-e` — закрыть меню
- `Tab` / `Shift-Tab` — переход по сниппету (когда он активен)

## Git
- `]c` / `[c` — следующий / предыдущий изменённый кусок
- `<Space>gs` — статус · `<Space>gc` — коммиты · `<Space>gb` — ветки
- `<Space>hp` — посмотреть изменение · `<Space>hs` — застейджить хунк
- `<Space>hr` — откатить хунк · `<Space>hb` — кто менял строку
- `<Space>hB` — blame для всех строк · `<Space>hd` — diff текущего файла
- `<Space>hq` — изменения в quickfix

## Терминал
- `<Space>tt` — плавающий терминал · `<Space>th` — снизу · `<Space>tv` — справа
- `Esc Esc` — выйти из режима терминала
- `<C-h/j/k/l>` — перейти из терминала в другое окно
- `i` — снова войти в терминал

## Редактирование
- `gcc` — закомментировать строку · `gbc` — блочный комментарий
- `gc` в визуальном режиме — закомментировать выделение
- `ys` `cs` `ds` — добавить / изменить / удалить окружение (кавычки, скобки)
- `Alt-j` / `Alt-k` — переместить строку или блок
- `y` — копировать · `p` — вставить · `<Space>p` — вставить последний янк
- `u` / `Ctrl-r` — отменить / повторить
- `gg` / `G` — начало / конец файла · `0` / `$` — начало / конец строки
- `zz` — центрировать экран · `za` — свернуть/развернуть блок

## Текст и вид
- `<Space>us` — проверка орфографии
- `<Space>uw` — перенос строк · `<Space>un` — относительные номера
- `<Space>ul` — показать невидимые символы
- `<Space>um` — включить/выключить красивый Markdown
- `<Space>ut` — контекст функции сверху
- `<Space>uf` — автоформат при сохранении

## Полезное
- `:Tutor` — интерактивный учебник по Vim (30 минут)
- `:help` — справка · `:help <тема>` — конкретный раздел
- `:Lazy` — менеджер плагинов · `:checkhealth` — диагностика
- `:Config` — открыть конфиг Neovim
- `:w` — сохранить · `:q` — выйти · `:wq` — сохранить и выйти
]]

function M.open()
  -- Не открывать дважды.
  for _, b in ipairs(vim.api.nvim_list_bufs()) do
    if vim.b[b].cheatsheet and vim.api.nvim_buf_is_loaded(b) then
      local w = vim.fn.bufwinid(b)
      if w ~= -1 then
        vim.api.nvim_set_current_win(w)
        return
      end
      vim.api.nvim_buf_delete(b, { force = true })
    end
  end

  local lines = vim.split(content, "\n", { plain = true })
  local buf = vim.api.nvim_create_buf(false, true)
  vim.api.nvim_buf_set_lines(buf, 0, -1, false, lines)
  vim.api.nvim_buf_set_name(buf, "Neovim Cheatsheet")
  vim.b[buf].cheatsheet = true
  vim.bo[buf].buftype = "nofile"
  vim.bo[buf].bufhidden = "wipe"
  vim.bo[buf].swapfile = false
  vim.bo[buf].modifiable = false

  local width = math.min(104, vim.o.columns - 8)
  local height = math.min(#lines + 1, vim.o.lines - 6)
  local row = math.floor((vim.o.lines - height) / 2) - 1
  local col = math.floor((vim.o.columns - width) / 2)

  local win = vim.api.nvim_open_win(buf, true, {
    relative = "editor",
    width = width,
    height = height,
    row = row,
    col = col,
    style = "minimal",
    border = "rounded",
    title = " Neovim · шпаргалка ",
    title_pos = "center",
  })
  vim.bo[buf].filetype = "markdown"
  vim.wo[win].spell = false
  vim.wo[win].wrap = true
  vim.wo[win].linebreak = true
  vim.wo[win].conceallevel = 2
  vim.wo[win].winblend = 0
  vim.wo[win].winhl = "Normal:NormalFloat,FloatBorder:FloatBorder"

  local function close()
    if vim.api.nvim_win_is_valid(win) then
      vim.api.nvim_win_close(win, true)
    end
  end
  for _, key in ipairs({ "q", "<Esc>", "<C-c>", "<F1>" }) do
    vim.keymap.set(
      "n",
      key,
      close,
      { buffer = buf, silent = true, desc = "Закрыть шпаргалку" }
    )
  end
end

return M
