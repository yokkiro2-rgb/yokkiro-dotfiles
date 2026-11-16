# Yokkiro · Hyprland dotfiles

> Приватный снапшот рабочего окружения: Hyprland, светлые Gtk-панели и все локальные скрипты — в одном месте.

## Что внутри

| Путь | Содержимое |
|---|---|
| `.config/hypr/` | Конфиг Hyprland, hypridle (idle/автосон от батареи), обоевый слой |
| `.config/waybar/` | Статус-бар в стиле «Soft Daylight» |
| `.config/fuzzel/` | Лаунчер (Super+Space) |
| `.config/swaync/` | Центр уведомлений |
| `.config/yokkiro/` | Стили окон, README, списки пакетов |
| `.local/bin/`, `.local/lib/yokkiro/` | Скрипты и Gtk-помощники (`yokkiro-*`) |

Остальное (профили браузеров и т.п.) не трекается — whitelist в `~/.gitignore`.

## Развернуть на новой машине

Нужны `git` и `github-cli`, затем одноразовый `gh auth login`:

```bash
sudo pacman -S --needed git github-cli
gh auth login
```

Восстановление конфигов — одна команда:

```bash
cd ~ && git init -q && git remote add origin https://github.com/yokkiro2-rgb/yokkiro-dotfiles.git \
  && git fetch -q && git checkout -q -f -B main origin/main
```

> Тот же алгоритм лежит в `.config/yokkiro/restore-dotfiles.sh` — скрипт едет внутри самого репозитория.

Затем пакеты (см. ниже), после — выйти из сеанса и зайти снова.

## Пакеты системы

`pkglist.txt` — явные пакеты из официальных репозиториев, `pkglist-foreign.txt` — пакеты из AUR.
Оба списка обновляются при каждом бэкапе.

```bash
sudo pacman -S --needed - < ~/.config/yokkiro/pkglist.txt
```

AUR-пакеты ставятся вручную или через AUR-хелпер (на момент снапшота — `happ`, `swaync-debug`).

## Сохранить изменения

```bash
yokkiro-backup
```

Коммитит и пушит одной командой; перед коммитом освежает списки пакетов.

## Откатить отдельный файл

```bash
git log --oneline -- .config/waybar/style.css    # история файла
git checkout <hash> -- .config/waybar/style.css  # вернуть версию
```
