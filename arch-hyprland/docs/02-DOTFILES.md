# 2. Установка конфига

Все команды — **на целевом Arch**, под обычным пользователем.
Не клонируй репозиторий прямо в `$HOME` и не запускай установщик через `sudo`.

## 1. Скачать репозиторий

```sh
sudo pacman -Syu --needed git python
mkdir -p ~/Projects
git clone https://github.com/yokkiro2-rgb/yokkiro-dotfiles.git ~/Projects/yokkiro-dotfiles
cd ~/Projects/yokkiro-dotfiles/arch-hyprland
```

Если репозиторий уже скачан, просто перейди в его `arch-hyprland/`.
Эти команды скачивания работают после публикации изменений владельцем.

## 2. Установить зависимости

```sh
mapfile -t packages < packages/desktop.txt
sudo pacman -Syu --needed "${packages[@]}"
pacman -Q hyprland swaync
```

Команды рассчитаны на Bash. Список содержит пакеты официальных репозиториев,
а не полный список личных программ автора. Не используй `pacman -Sy` без обновления.
Снимок исходно снят с **Hyprland 0.57.2**, swaync **0.12.6**.
Если Hyprland не поддерживает Lua-конфиг, остановись: старый `hyprland.conf`
не является заменой. Не понижай один пакет в обновлённой системе.

**Видеодрайвер — по своему оборудованию:**

| GPU | Пакеты |
|---|---|
| Intel | `sudo pacman -S --needed mesa vulkan-intel` |
| AMD | `sudo pacman -S --needed mesa vulkan-radeon` |
| NVIDIA | Подбери драйвер под GPU и ядро по [ArchWiki](https://wiki.archlinux.org/title/NVIDIA); универсальной команды нет |

Если нет звука на современном ноутбуке: проверь необходимость `sof-firmware`.

## 3. Проверить локали

```sh
locale -a
```

Нужны `en_US.utf8` и `ru_RU.utf8`. Если их нет:
раскомментируй соответствующие UTF-8 строки в `sudo nano /etc/locale.gen`,
затем выполни `sudo locale-gen`.

## 4. Посмотреть и применить

Сначала выйди из графического сеанса в TTY (`Ctrl+Alt+F3`) и войди там.

```sh
python install.py
python install.py --apply
fc-cache -f
```

Первая команда **только показывает план**. Вторая копирует файлы,
заменяет `@HOME@` на домашнюю папку и сохраняет заменённые файлы в
`~/.dotfiles-backups/ДАТА/`. Путь будет напечатан.
Нестандартные пути с пробелами/кириллицей и родительские симлинки
установщик отклоняет, чтобы не создать некорректные пути или записи вне цели.

Он не устанавливает пакеты, не включает службы и не перезапускает рабочий стол.
Симлинки GTK указывают на `/usr/share/themes/adw-gtk3/` из пакета `adw-gtk-theme`.

**Внимание:** заменяются в том числе `.bashrc`, `.bash_profile` и конфиг Neovim.
Остальные, отсутствующие в снимке файлы не удаляются. Для старой сильно изменённой
установки лучше сначала проверить конфиг в новой учётной записи.

## 5. Включить системные службы

```sh
sudo systemctl enable --now NetworkManager bluetooth
systemctl --user enable --now pipewire.socket pipewire-pulse.socket wireplumber.service
```

Профили энергопотребления — необязательны. На новой установке можно выбрать:

```sh
sudo pacman -S --needed power-profiles-daemon
sudo systemctl enable --now power-profiles-daemon
```

Не включай его одновременно с TLP / `tlp-pd`. Без сервиса профиль в меню
может быть недоступен. `yokkiro-tlp-setup` не нужен для обычной установки:
он отдельно меняет системные настройки, автоматически не запускается.

## 6. Первый запуск

Из TTY под обычным пользователем:

```sh
start-hyprland
```

Если запущен другой графический сеанс — сначала выйди из него.
При ошибке перейди в TTY (`Ctrl+Alt+F3`) и проверь:

```sh
hyprctl configerrors
journalctl --user -b -p warning
```

`hyprctl` работает только при запущенном Hyprland и в окружении его сеанса.
Если Lua API изменился, смотри [актуальную документацию Hyprland](https://wiki.hypr.land/).

## 7. Экран входа — необязательно

Пропусти, если уже установлен другой менеджер входа.
Не включай два менеджера входа одновременно.

```sh
sudo pacman -S --needed greetd greetd-tuigreet
sudo install -Dm644 system/greetd/config.toml /etc/greetd/config.toml
sudo systemctl enable greetd
```

Сначала сохрани существующий `/etc/greetd/config.toml`, если он есть.
Не используй `--now` внутри графического сеанса. После перезагрузки будет
экран входа tuigreet. Пароль — пароль Linux-пользователя.

## 8. Что настроить после входа

1. `Super+Enter` — терминал; `Super+Space` — запуск приложений.
2. `Super+Alt+S` — палитра, обои, панель, Wi-Fi, внешний вид.
3. `Alt+Shift` — переключение US/RU.
4. `Super+H` — полный список сочетаний.
5. При желании установи Obsidian: `sudo pacman -S obsidian` (`Super+O`).
6. Neovim: открой `nvim`, дождись установки плагинов; требуется интернет.
   `home/.config/nvim/scripts/install-tools.sh` скачивает дополнительные инструменты —
   изучи его перед отдельным запуском; установщик его не запускает.

Сохраняются автозапуск Chromium на столе 1 и Kitty на столе 2,
начальный стол 3, блокировка после 10 минут, отключение экрана после 15 минут,
сон от батареи после 30 минут. Пароль блокировки — пароль пользователя Linux.
Буфер обмена сохраняется локально через cliphist, **включая скопированные секреты**:
для очистки выполни `cliphist wipe`. Скриншоты сохраняются локально, в Git не добавляются.

## 9. Частые проблемы

| Проблема | Действие |
|---|---|
| Пустые квадраты вместо значков | Проверь `ttf-jetbrains-mono-nerd`, `otf-font-awesome`; выполни `fc-cache -f` |
| Не работает календарь | Проверь `ru_RU.utf8` через `locale -a` |
| Нет Wi-Fi | `systemctl status NetworkManager`; `rfkill list` |
| Нет Bluetooth | `systemctl status bluetooth`; `blueman-manager` |
| Нет звука | `wpctl status`; проверь PipeWire и WirePlumber |
| Ошибка панели уведомлений | `systemctl --user status swaync`; `journalctl --user -b -u swaync` |
| Неверная температура | Настрой модуль `temperature` в `~/.config/waybar/config.jsonc` под свой датчик |
| Нет батареи/яркости на ПК | Убери `battery`/`backlight` из списков модулей Waybar |
| Не подходят масштаб/мониторы | Измени `hl.monitor` в `~/.config/hypr/hyprland.lua` |

## 10. Откат файлов

Выйди из графического сеанса. Укажи **свой** каталог резервной копии:

```sh
python restore.py ~/.dotfiles-backups/ДАТА
python restore.py ~/.dotfiles-backups/ДАТА --apply
```

Первая команда показывает план, вторая восстанавливает старые файлы и удаляет
только файлы, впервые созданные той установкой. Изменения после установки будут
заменены: сначала сохрани нужное отдельно.
Пакеты, службы и системные настройки откат файлов не затрагивает.
