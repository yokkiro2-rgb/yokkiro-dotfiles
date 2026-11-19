# Yokkiro · Hyprland dotfiles

Приватный снимок рабочего стола для **Arch Linux**. Конфиг использует Lua API **Hyprland 0.57.2**; старый `hyprland.conf` не подойдёт. В репозитории — Hyprland, блокировка и сон, Waybar, Fuzzel, SwayNC, настройки Kitty/GTK/Thunar, скрипты и Python-модули `yokkiro-*`, текущее фоновое изображение и шрифт Big Shoulders с лицензией. Профили приложений, пароли, история буфера, скриншоты и системные конфиги `/etc` не входят в снимок.

## Установка на Arch Linux

Команды рассчитаны на установленную Arch Linux с рабочими драйверами графики, `sudo` и доступом к репозиторию. Запускай от обычного пользователя. Сначала войди в GitHub и клонируй в отдельный каталог, не в корень домашней папки:

```bash
sudo pacman -Syu --needed git github-cli
gh auth login
gh repo clone yokkiro2-rgb/yokkiro-dotfiles ~/yokkiro-dotfiles
cd ~/yokkiro-dotfiles
```

Установи пакеты и разверни файлы:

```bash
sudo pacman -S --needed - < .config/yokkiro/pkglist.txt
bash .config/yokkiro/restore-dotfiles.sh --dry-run
bash .config/yokkiro/restore-dotfiles.sh
fc-cache -f
```

Список включает зависимости панелей, скриншотов, буфера обмена, PipeWire, сети и приложений из автозапуска и хоткеев. Для базовой установки **AUR не нужен**. Если `pacman` предложит заменить PulseAudio на `pipewire-pulse`, соглашайся только если хочешь переключить аудиостек. Скрипт не ставит пакеты, не удаляет посторонние файлы и сохраняет заменяемые файлы в `~/.yokkiro-backup.*`. Он подставляет путь к твоему `$HOME` вместо `/home/yokkiro/`; нужны стандартные `~/.config`, `~/.local` и обычный путь к домашнему каталогу без пробелов. Если системные профили уже создали эти каталоги как символьные ссылки, скрипт остановится до записи.

## Первый запуск

1. Если NetworkManager должен управлять сетью на этой машине, включи его: `sudo systemctl enable --now NetworkManager.service`. Не включай его поверх другого сетевого менеджера без перенастройки. Для Bluetooth отдельно: `sudo systemctl enable --now bluetooth.service`.
2. В менеджере входа выбери **Hyprland**. Если его нет, войди в локальную TTY и запусти `start-hyprland` (без `sudo`). Для установки поверх текущего Hyprland выйди и зайди снова: `hyprctl reload` не повторяет весь автозапуск.
3. Проверь `hyprctl configerrors` и `wpctl status`. Если PipeWire не запустился, из пользовательского сеанса выполни `systemctl --user enable --now pipewire.socket pipewire-pulse.socket wireplumber.service`. Если не открывается центр уведомлений, проверь `systemctl --user status swaync.service` и `journalctl --user -u swaync.service -b`.
4. Если на другом ПК обои не появились, найди разъём через `hyprctl monitors`. Замени `eDP-1` в `~/.config/hypr/hyprpaper.conf` и в правиле для рабочего стола 3 в `~/.config/hypr/hyprland.lua`. `hyprpaper.conf` здесь читает собственный слой обоев; запускать демон `hyprpaper` не нужно.

**Быстрый старт:** `Super+Enter` — терминал, `Super+Space` — лаунчер, `Super+H` — список клавиш, `Super+X` — центр управления, `Super+Alt+S` — настройки, `Super+Shift+S` — скриншот. Chromium, Telegram и Kitty открываются при входе; при необходимости убери соответствующие строки из блока `hyprland.start`.

## Дополнительно

- **Neovim.** Скрипт восстановления также копирует `~/.config/nvim`, включая `lazy-lock.json`. Для редактора на Arch установи `sudo pacman -S --needed neovim base-devel git curl python ripgrep fd` и запусти `nvim`. При первом запуске нужен интернет для плагинов. Установка LSP, форматтеров и парсеров описана в [инструкции Neovim](.config/nvim/README.md).
- **SwayNC без бага с CPU.** В исходном окружении использовался локально исправленный `swaync 0.12.6-3`. Если официальный `0.12.6-2` расходует CPU после нажатия кнопки, рецепт и патч сохранены в [`packaging/swaync`](packaging/swaync). Для Arch x86_64 установи `base-devel`, затем из `packaging/swaync` выполни `makepkg -si` от обычного пользователя. После замены пакета из сеанса выполни `systemctl --user restart swaync.service`. Не понижай более новую исправленную версию ради патча.
- **Профили питания.** Базовый рабочий стол не требует замены системного менеджера питания. Для повторения ноутбучной схемы с `tlp-pd` прочитай [инструкцию центра управления](.config/yokkiro/CONTROL-CENTER.md). `~/.local/bin/yokkiro-tlp-setup` меняет системные службы и заменяет `power-profiles-daemon`; запускай его только если хочешь этот переход.
- **Курсор Bibata.** Для точного оформления распакуй [Bibata-Modern-Ice](https://github.com/ful1e5/Bibata_Cursor/releases/download/v2.0.6/Bibata-Modern-Ice.tar.xz) и [Bibata-Modern-Ice-Right](https://github.com/ful1e5/Bibata_Cursor/releases/download/v2.0.6/Bibata-Modern-Ice-Right.tar.xz) в `~/.local/share/icons/`. Без этих тем используется системный курсор.

## Обновление и проверка

На новой машине обнови отдельный клон (`git pull --ff-only`) и снова запусти скрипт установки. Чтобы отправить изменения с новой машины, перенеси нужные файлы в отдельный клон, просмотри diff, затем закоммить и отправь их. На исходной машине, где `$HOME` уже является репозиторием, можно использовать `~/.local/bin/yokkiro-backup` после просмотра `git status`.

```bash
Hyprland --verify-config -c "$HOME/.config/hypr/hyprland.lua"
PYTHONDONTWRITEBYTECODE=1 /usr/bin/python -m unittest discover -s "$HOME/.local/lib/yokkiro"
```
