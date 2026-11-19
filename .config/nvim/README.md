# Neovim — конфигурация «как IDE»

Готовый конфиг для Neovim 0.11+ (проверен на 0.12.6): подсветка синтаксиса,
диагностика ошибок, автодополнение, файловое дерево, вкладки, поиск по проекту,
git-интеграция, терминал и форматирование при сохранении.

Лидер-клавиша — **`<Space>`**. Шпаргалка по всем хоткеям — **`<F1>`**,
**`<Space>?`** или команда **`:Cheatsheet`**.

---

## Самое первое: как выйти

| Действие | Клавиши |
|---|---|
| Закрыть текущее окно/файл | `:q` |
| Выйти из Neovim | `:qa` |
| Выйти без сохранения | `:qa!` |
| Сохранить и выйти | `:wq` |
| Сохранить | `<Ctrl-s>` или `<Space>w` |
| Выйти по хоткею | `<Space>qq` |
| Сохранить всё и выйти | `<Space>qw` |
| Выйти без сохранения по хоткею | `<Space>qQ` |

Если открыто несколько окон, `:q` закроет только активное. `:qa` закрывает
Neovim целиком. Если что-то «залипло», нажмите `Esc`, затем `:qa!`.

---

## Что уже настроено

- **Тема** tokyonight-night с прозрачным фоном.
- **Шрифт** JetBrainsMono Nerd Font (установлен в `~/.local/share/fonts`,
  kitty переключён на него).
- **Строки**: абсолютные и относительные номера, подсветка текущей строки,
  знаки диагностики, линии отступов, контекст функции сверху.
- **Подсветка синтаксиса** через Treesitter для 26 парсеров.
- **LSP-диагностика и автодополнение** для Lua, C/C++, Rust, Python, Bash,
  JSON, YAML, TOML, Markdown, TypeScript/JavaScript, CSS и HTML.
- **Форматирование при сохранении** (stylua, ruff, rustfmt, shfmt, prettier;
  для C/C++ — через clangd).
- **Поиск**: Telescope (файлы, grep, символы, буферы, git), режимы «свежие»,
  «папки» и «конфиги», Flash (прыжки по меткам), grug-far (поиск и замена по
  проекту).
- **Git**: gitsigns (изменения в полосе знаков, stage/reset, blame, diff).
- **Терминал**: toggleterm (плавающий, снизу, справа).
- **Markdown**: render-markdown, проверка орфографии, перенос строк.
- **Стартовый экран** alpha-nvim и подсказки which-key.

---

## Установка и обновление

Скрипт восстановления dotfiles копирует конфигурацию в `~/.config/nvim`.
Дальше установите инструменты и плагины:

```bash
# 1. Инструменты в ~/.local без sudo (LSP, форматтеры, Node, Rust, shellcheck)
bash ~/.config/nvim/scripts/install-tools.sh

# 2. Плагины Neovim из lazy-lock.json
nvim --headless "+Lazy! restore" +qa

# 3. Парсеры Treesitter (один раз; можно и через :TSUpdate в самом Neovim)
nvim --headless \
  "+Lazy! load nvim-treesitter" \
  "+TSInstallSync bash c cpp css diff dockerfile gitcommit gitignore html javascript json lua luadoc markdown markdown_inline python query regex rust toml tsx typescript vim vimdoc xml yaml" \
  +qa
```

При первом обычном запуске `nvim` плагины и парсеры можно доустановить
командами `:Lazy sync` и `:TSUpdate`.

Требования: Neovim 0.11+, `git`, `curl`, `tar`, `python3` для скрипта,
`gcc`/`make` для сборки, `rg` и `fd` для поиска, интернет при первой установке.
На Arch `rg` устанавливается пакетом `ripgrep`. Скрипт загрузки инструментов
рассчитан на Linux x86_64. Если Node.js и npm ещё нет, он ставит их в `~/.local`,
а Rust — через `rustup` в `~/.cargo` (rust-analyzer, rustfmt, rust-src).

---

## Горячие клавиши

Полная шпаргалка всегда под рукой: `<F1>`, `<Space>?`, `:Cheatsheet`.
Ниже — основные группы.

### Файлы и поиск

| Клавиши | Действие |
|---|---|
| `<Ctrl-p>` / `<Space>ff` | Найти файл |
| `<Space>fr` | Недавние файлы |
| `<Space>fo` | Умный поиск: все, свежие, папки, конфиги |
| `<Space>fm` | Свежие файлы (по времени изменения) |
| `<Space>fD` | Только папки |
| `<Space>fC` | Все конфиги `~/.config` |
| `<Space>fg` | Поиск по проекту (grep) |
| `<Space>fw` | Искать слово под курсором |
| `<Space>/` | Поиск в текущем буфере |
| `<Space>e` | Дерево файлов (Neo-tree) |
| `<Space>E` | Фокус в дерево файлов |
| `<Space>fn` | Новый файл |
| `<Space>fp` | Скопировать полный путь файла |
| `<Space>fc` | Файлы конфигурации Neovim |
| `<Space>fk` | Все горячие клавиши (Telescope) |
| `<Space>fh` | Справка Neovim |
| `<Space>fq` | Quickfix |
| `<Space>fd` | Диагностика проекта |
| `<Space>fs` / `<Space>fS` | Символы файла / проекта |
| `<Space>sr` | Поиск и замена по проекту (grug-far) |
| `<Space>sw` | Заменить слово под курсором |
| `<Space>sb` | Замена в текущем файле |
| `s` | Прыжок по меткам (Flash) |
| `/` `n` `N` | Обычный поиск и переход по совпадениям |

`<Space>fo` открывает меню режимов поиска. «Свежие» сортирует файлы по времени
изменения (самые новые сверху), «Папки» позволяет выбрать каталог и искать
файлы уже внутри него, «Конфиги» ищет в `~/.config` и в конфиге Neovim.

### Выход, буферы и окна

| Клавиши | Действие |
|---|---|
| `<Space>qq` / `<Space>qw` / `<Space>qQ` | Выйти / сохранить и выйти / выйти без сохранения |
| `Tab` / `Shift-Tab` | Следующий / предыдущий буфер |
| `<Space>1…9` | Перейти к буферу по номеру |
| `<Space>bd` | Закрыть буфер |
| `<Space>bo` | Закрыть другие буферы |
| `<Space>bl` / `<Space>bh` | Закрыть буферы справа / слева |
| `<Ctrl-h/j/k/l>` | Переход между окнами |
| `<Space>ov` / `<Space>oh` | Разделить вертикально / горизонтально |
| `<Space>oc` | Закрыть окно |
| `<Space>oo` | Оставить только текущее окно |
| `<Space>o=` | Выровнять окна |

### Код и LSP

| Клавиши | Действие |
|---|---|
| `gd` / `gI` / `gy` | К определению / реализации / типу |
| `K` | Документация под курсором |
| `<Space>rn` / `F2` | Переименовать символ |
| `<Space>ca` | Действия кода (быстрое исправление) |
| `<Space>lr` | Все ссылки на символ |
| `<Space>ls` / `<Space>lw` | Символы файла / проекта |
| `<Space>ld` | Диагностика текущей строки |
| `[d` / `]d` | Предыдущая / следующая ошибка |
| `<Space>cf` | Форматировать файл или выделение |
| `<Space>uh` | Подсказки типов (inlay hints) |
| `<Ctrl-Space>` | Открыть меню автодополнения |
| `<Ctrl-k>` (вставка) | Подсказка по аргументам функции |

### Ошибки и структура

| Клавиши | Действие |
|---|---|
| `<Space>xx` | Все ошибки проекта (Trouble) |
| `<Space>xX` | Ошибки текущего буфера |
| `<Space>xs` | Структура файла |
| `<Space>xl` | LSP-объекты |
| `<Space>xL` | Location list |
| `<Space>xq` | Quickfix |
| `<Space>xt` / `<Space>ft` | Все TODO / FIXME в проекте |

### Git

| Клавиши | Действие |
|---|---|
| `]c` / `[c` | Следующий / предыдущий изменённый кусок |
| `<Space>gs` | Статус репозитория |
| `<Space>gc` / `<Space>gC` | Коммиты / коммиты файла |
| `<Space>gb` | Ветки |
| `<Space>hp` | Посмотреть изменение |
| `<Space>hs` | Застейджить блок (в визуальном — выделенные строки) |
| `<Space>hr` | Откатить блок |
| `<Space>hS` / `<Space>hR` | Застейджить / откатить весь файл |
| `<Space>hb` / `<Space>hB` | Blame строки / включить blame для всех строк |
| `<Space>hd` / `<Space>hD` | Diff файла / diff с предыдущим коммитом |
| `<Space>hq` / `<Space>hQ` | Изменения в quickfix / quickfix буфера |

### Терминал

| Клавиши | Действие |
|---|---|
| `<Space>tt` | Плавающий терминал |
| `<Space>th` | Терминал снизу |
| `<Space>tv` | Терминал справа |
| `Esc Esc` | Выйти из режима терминала |
| `i` | Снова войти в терминал |
| `<Ctrl-h/j/k/l>` | Перейти из терминала в другое окно |

### Редактирование и вид

| Клавиши | Действие |
|---|---|
| `gcc` / `gbc` | Закомментировать строку / блочный комментарий |
| `gc` (визуально) | Закомментировать выделение |
| `ys` / `cs` / `ds` | Добавить / изменить / удалить окружение (кавычки, скобки) |
| `Alt-j` / `Alt-k` | Переместить строку или блок |
| `<Space>p` | Вставить последний янк |
| `u` / `<Ctrl-r>` | Отменить / повторить |
| `zz` | Центрировать экран |
| `za` | Свернуть/развернуть блок |
| `<Space>us` | Проверка орфографии |
| `<Space>uw` | Перенос строк |
| `<Space>un` | Относительные номера строк |
| `<Space>ul` | Показать невидимые символы |
| `<Space>um` | Красивый Markdown (render-markdown) |
| `<Space>ut` | Контекст функции сверху |
| `<Space>uf` | Автоформат при сохранении |

---

## Поддерживаемые языки

| Язык | LSP | Форматирование |
|---|---|---|
| Lua | lua-language-server + lazydev | stylua |
| C / C++ | clangd | clangd (LSP-фолбэк, стиль LLVM) |
| Rust | rust-analyzer | rustfmt |
| Python | ruff | ruff format |
| Bash | bash-language-server + shellcheck | shfmt |
| JSON / JSONC | vscode-json-language-server | prettier |
| YAML | yaml-language-server | prettier |
| TOML | taplo | — |
| Markdown | marksman | prettier (кроме автосохранения) |
| TypeScript / JavaScript | typescript-language-server (`ts_ls`) | prettier |
| CSS / SCSS | vscode-css-language-server | prettier |
| HTML | vscode-html-language-server | prettier |

Для C/C++ отдельный `clang-format` не нужен: форматирование выполняет clangd
через LSP-фолбэк (стиль LLVM, 2 пробела). Чтобы задать свой стиль, положите
`.clang-format` в корень проекта. Автоформат при сохранении отключён для
Markdown, текста и gitcommit; для файлов длиннее 5000 строк он тоже
пропускается.

Настройки отступов: 2 пробела для Lua, JSON, YAML, JS/TS, HTML, CSS, TOML и
shell-скриптов; 4 пробела для Python, C, C++, Rust, Java, Go; табы в Makefile.

---

## Как добавить новый язык

1. **LSP-сервер.** Установите его в `~/.local/bin` (или системно) и добавьте в
   таблицу `servers` в `lua/plugins/lsp.lua`:

   ```lua
   servers = {
       -- ...
       gopls = "gopls",
   }
   ```

   Сервер включится, только если исполняемый файл найден в `PATH`.

2. **Treesitter-парсер.** Добавьте язык в `ensure_installed` в
   `lua/plugins/treesitter.lua` и выполните `:TSInstall <язык>`.

3. **Форматтер.** Добавьте запись в `formatters_by_ft` в
   `lua/plugins/lsp.lua` (имя форматтера должно быть известно conform.nvim или
   описано в его `formatters`).

4. Перезапустите Neovim и проверьте: `:checkhealth vim.lsp` и
   `:lua =vim.lsp.get_clients()` (список подключённых серверов).

---

## Структура конфига

```
~/.config/nvim/
├── init.lua                  # точка входа, лидер
├── lazy-lock.json            # зафиксированные версии плагинов
├── README.md                 # этот файл
├── scripts/
│   └── install-tools.sh      # установка LSP/форматтеров/Node без sudo
└── lua/
    ├── config/
    │   ├── options.lua       # опции Neovim, PATH, clipboard, undo
    │   ├── keymaps.lua       # глобальные хоткеи
    │   ├── autocmds.lua      # filetype-настройки, :Cheatsheet, :Config
    │   ├── cheatsheet.lua    # плавающая шпаргалка
    │   ├── pickers.lua       # умный поиск: свежие, папки, конфиги
    │   └── lazy.lua          # загрузчик плагинов
    └── plugins/
        ├── colorscheme.lua   # tokyonight
        ├── ui.lua            # lualine, bufferline, neo-tree, which-key, alpha...
        ├── telescope.lua     # поиск
        ├── treesitter.lua    # подсветка и контекст
        ├── editor.lua        # Comment, autopairs, surround, flash, todo
        ├── git.lua           # gitsigns
        ├── lsp.lua           # cmp, LSP, conform, trouble
        ├── terminal.lua      # toggleterm
        ├── markdown.lua      # render-markdown
        └── search.lua        # grug-far
```

---

## Диагностика и решение проблем

**Плагины не установились.** Запустите `:Lazy sync` и посмотрите вывод.
Логи: `:Lazy log`. Если сборка `telescope-fzf-native` не удалась, проверьте
`gcc` и `make`.

**LSP не подключается.** Проверьте, что сервер есть в `PATH`:
`:lua print(vim.fn.executable("lua-language-server"))` (должно быть `1`).
Затем `:checkhealth vim.lsp`. Чтобы посмотреть лог: выполните
`:lua vim.lsp.set_log_level("debug")`, откройте проблемный файл и прочитайте
файл `:lua print(vim.lsp.get_log_path())`. Конфиг сам добавляет `~/.local/bin`
и `~/.cargo/bin` в `PATH`, но при запуске из другого окружения путь может
отличаться.

**Rust не подключается.** Проверьте `rustc --version`, `rust-analyzer --version`
и `rustfmt --version`. Если команд нет, выполните
`bash ~/.config/nvim/scripts/install-tools.sh`. Убедитесь, что `~/.cargo/bin`
есть в `:lua print(vim.env.PATH)`. rust-analyzer запускает `cargo check` при
сохранении, поэтому полная диагностика появляется после записи файла.

**Нет подсветки синтаксиса.** `:TSInstallInfo` покажет установленные парсеры.
Доустановите нужный: `:TSInstall <язык>`, затем `:TSUpdate`.

**Не работает буфер обмена.** Нужен `wl-copy` (Wayland) или `xclip`/`xsel`.
Проверка: `:lua print(vim.fn.executable("wl-copy"))`. В Neovim:
`"+yy` и `"+p`.

**Красивый Markdown не включается.** Он работает в буферах с `filetype=markdown`.
Переключение — `<Space>um` или `:RenderMarkdown toggle`.

**Шрифт с «квадратиками» вместо иконок.** Установите Nerd Font и перезапустите
kitty: `fc-cache -f`, затем `kitty +kitten choose-fonts` или проверьте
`font_family JetBrainsMono Nerd Font` в `~/.config/kitty/kitty.conf`.

**Хочу убрать прозрачность.** В `lua/plugins/colorscheme.lua` замените
`transparent = true` на `false`.

**Сбросить плагины к зафиксированным версиям.** `:Lazy restore`. Полная
переустановка: удалить `~/.local/share/nvim/lazy` и снова выполнить
`:Lazy sync`.

**Проверить всё сразу.** `:checkhealth` — предупреждение про `mini.icons`
не влияет на работу конфига (иконки даёт `nvim-web-devicons`). Провайдеры
Python/Perl/Ruby/Node отключены намеренно: они не используются.

---

## Полезные команды

| Команда | Назначение |
|---|---|
| `:Lazy` | Менеджер плагинов |
| `:Lazy sync` / `:Lazy update` | Установить / обновить плагины |
| `:TSUpdate` | Обновить парсеры Treesitter |
| `:checkhealth` | Общая диагностика |
| `:checkhealth vim.lsp` | Диагностика LSP |
| `:lua =vim.lsp.get_clients()` | Какие LSP подключены |
| `:lua print(vim.lsp.get_log_path())` | Путь к логу LSP |
| `:Tutor` | Интерактивный учебник по Vim |
| `:help` | Справка Neovim |
| `:Config` | Открыть `init.lua` |
| `:Cheatsheet` | Шпаргалка по хоткеям |
| `:qa` | Выйти |
