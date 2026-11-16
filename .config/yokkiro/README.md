# Yokkiro desktop configs

Приватный снапшот рабочего окружения Hyprland: `~/.config/{hypr,waybar,fuzzel,swaync,yokkiro}`,
`~/.local/bin`, `~/.local/lib/yokkiro`. Остальное (профили браузеров и т.п.) игнорируется
whitelist-файлом `~/.gitignore`.

## Пакеты системы

`pkglist.txt` — явные пакеты из официальных репозиториев, `pkglist-foreign.txt` — пакеты из AUR
(обновляются при каждом бэкапе). На новой машине после восстановления конфига:

```
sudo pacman -S --needed - < ~/.config/yokkiro/pkglist.txt
```

Пакеты из AUR ставятся вручную или через AUR-хелпер (на момент бэкапа — `happ`, `swaync-debug`).

## Сохранить изменения

```
yokkiro-backup
```

## Развернуть на новой машине

Нужны `git` и `github-cli` (`sudo pacman -S --needed git github-cli`), затем `gh auth login`.
Дальше — одна команда:

```
cd ~ && git init -q && git remote add origin https://github.com/yokkiro2-rgb/yokkiro-dotfiles.git \
  && git fetch -q && git checkout -q -f -B main origin/main
```

(Тот же алгоритм лежит в `.config/yokkiro/restore-dotfiles.sh` — скрипт уже внутри репозитория.)

После восстановления выйти из сеанса и зайти снова.

## Откатить отдельный файл к старому состоянию

```
git log --oneline -- .config/waybar/style.css   # посмотреть историю
git checkout <hash> -- .config/waybar/style.css # вернуть версию
```
