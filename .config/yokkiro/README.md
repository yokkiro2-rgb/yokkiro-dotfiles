# Yokkiro desktop configs

Приватный снапшот рабочего окружения Hyprland: `~/.config/{hypr,waybar,fuzzel,swaync,yokkiro}`,
`~/.local/bin`, `~/.local/lib/yokkiro`. Остальное (профили браузеров и т.п.) игнорируется
whitelist-файлом `~/.gitignore`.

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
