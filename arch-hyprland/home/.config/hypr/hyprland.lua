-- =====================================================================
-- YOKKIRO / HYPRLAND 0.57.2 / ARCH LINUX
-- v3: predictable window management, NO scratchpad
-- Neutral pointer sensitivity.
-- =====================================================================

local terminal = "kitty"
local file_manager = "thunar"
local launcher = "fuzzel"
local browser = "chromium"

-- Display: preferred mode on any connected output.
hl.monitor({
    output = "",
    mode = "preferred",
    position = "auto",
    scale = "auto",
})

-- Use the packaged GTK/XCursor theme.
hl.env("XCURSOR_THEME", "Adwaita")
hl.env("XCURSOR_SIZE", "24")
hl.env("HYPRCURSOR_SIZE", "24")

-- Layout, colors, input
hl.config({
    cursor = {
        enable_hyprcursor = false,
    },
    -- Allow fullscreen games to bypass an extra compositing pass.
    render = {
        direct_scanout = 1,
    },
    general = {
        gaps_in = 3,
        gaps_out = 2,
        border_size = 1,
        layout = "dwindle",
        resize_on_border = true,
        col = {
            active_border = {
                colors = { "rgba(c0c9d8b3)", "rgba(a5acb873)" },
                angle = 45,
            },
            inactive_border = "rgba(e2e5ec24)",
        },
    },
    decoration = {
        rounding = 10,
        rounding_power = 2,
        active_opacity = 1.0,
        inactive_opacity = 1.0,
        shadow = {
            enabled = true,
            range = 4,
            render_power = 3,
            color = 0x6610141b,
        },
        blur = {
            enabled = true,
            size = 3,
            passes = 1,
            new_optimizations = true,
            -- Floating transparent windows reuse the blurred background too.
            xray = true,
        },
    },
    animations = { enabled = true },
    dwindle = { preserve_split = true },
    input = {
        kb_layout = "us,ru",
        kb_options = "grp:alt_shift_toggle",
        follow_mouse = 1,
        -- Neutral speed for the touchpad and other pointers.
        sensitivity = 0,
        accel_profile = "flat",
        touchpad = { natural_scroll = false },
    },
    misc = {
        force_default_wallpaper = -1,
        disable_hyprland_logo = false,
        -- Direct manipulation follows the pointer; opening/closing still animates.
        animate_mouse_windowdragging = false,
        animate_manual_resizes = false,
    },
})

-- Keep the original single-window size; use compact gaps for multiple tiles.
-- Count visible tiled windows only, so floating dialogs don't change the layout.
hl.workspace_rule({ workspace = "w[tv1]", gaps_in = 5, gaps_out = 14 })

-- Crisp motion with a gentler start and no long easing tail or overshoot.
hl.curve("crisp", {
    type = "bezier",
    points = { { 0.25, 0.1 }, { 0.25, 1 } },
})
hl.animation({ leaf = "global", enabled = true, speed = 2.5, bezier = "crisp" })
hl.animation({ leaf = "windows", enabled = true, speed = 2.8, bezier = "crisp" })
hl.animation({ leaf = "fade", enabled = true, speed = 1.8, bezier = "crisp" })
hl.animation({ leaf = "workspaces", enabled = true, speed = 2.4, bezier = "crisp", style = "fade" })

-- Laptop touchpad gesture
hl.gesture({ fingers = 3, direction = "horizontal", action = "workspace" })

-- Dialogs/tools are floating; other windows use normal tiling.
-- Let a little background show through Thunar in either GTK theme.
hl.window_rule({
    name = "thunar-transparency",
    match = { class = "^(thunar|Thunar)$" },
    opacity = "0.97 0.95",
})

hl.window_rule({
    name = "pavucontrol-floating",
    match = { class = "^pavucontrol$" },
    float = true,
    center = true,
})
hl.window_rule({
    name = "blueman-floating",
    match = { class = "^blueman-manager$" },
    float = true,
    center = true,
})
hl.window_rule({
    name = "nwg-look-floating",
    match = { class = "^nwg-look$" },
    float = true,
    center = true,
})
hl.window_rule({
    name = "yokkiro-settings-floating",
    match = { class = "^local[.]yokkiro[.]settings$" },
    float = true,
    center = true,
})

-- Only the terminal launched over an occupied workspace uses this class.
hl.window_rule({
    name = "quick-terminal-floating",
    match = { class = "^yokkiro-quick-terminal$" },
    float = true,
    center = true,
    size = { "monitor_w * 0.55", "monitor_h * 0.45" },
    suppress_event = "fullscreen maximize",
})

-- Open Obsidian above the tiled windows, with more room for notes.
hl.window_rule({
    name = "obsidian-floating",
    match = { class = "^([Oo]bsidian|md[.]obsidian[.]Obsidian)$" },
    float = true,
    center = true,
    size = { "monitor_w * 0.70", "monitor_h * 0.75" },
    fullscreen_state = "0 0",
    suppress_event = "maximize",
})

-- Keep workspace 3 as the initial desktop; it starts without an app.
-- Chromium and Kitty open silently on workspaces 1 and 2.
hl.workspace_rule({ workspace = "3", default = true })

-- One startup hook per session. Reloading doesn't duplicate apps.
require("@HOME@/.config/hypr/adaptive-wallpaper.lua")

-- Warm the switcher once; repeated serve calls reuse its existing instance.
hl.on("config.reloaded", function()
    hl.exec_cmd("hyprctl setcursor Adwaita 24")
    hl.exec_cmd("@HOME@/.local/bin/yokkiro-switcher serve")
    hl.exec_cmd("@HOME@/.local/bin/yokkiro-profiles watch")
end)
hl.layer_rule({ match = { namespace = "^yokkiro-switcher$" }, no_anim = true })

hl.on("hyprland.start", function()
    hl.exec_cmd("hyprctl setcursor Adwaita 24")
    hl.exec_cmd("/usr/bin/python @HOME@/.local/lib/yokkiro/palette_backend.py --sync-app-theme")
    hl.exec_cmd("@HOME@/.local/bin/yokkiro-switcher serve")
    hl.exec_cmd("@HOME@/.local/bin/yokkiro-profiles watch")
    hl.exec_cmd("waybar")
    hl.exec_cmd("hypridle")
    -- Make the services available even when launched from a plain TTY.
    hl.exec_cmd("dbus-update-activation-environment --systemd WAYLAND_DISPLAY XDG_CURRENT_DESKTOP && systemctl --user start swaync.service hyprpolkitagent.service")
    hl.exec_cmd("nm-applet")
    hl.exec_cmd("easyeffects --gapplication-service")
    hl.exec_cmd("sh -c 'wl-paste --type text --watch cliphist store'")
    hl.exec_cmd("@HOME@/.local/bin/yokkiro-clipboard-images")

    -- Start personal apps on separate workspaces, without stealing focus.
    hl.exec_cmd("chromium", { workspace = "1 silent" })
    hl.exec_cmd("kitty", { workspace = "2 silent" })
end)

-- Applications
-- Descriptions are the menu's source of truth. Keep the original key text
-- too: Lua binds can omit their symbolic key in legacy IPC output.
local function bind(keys, action, description, options)
    options = options or {}
    options.description = description .. " [" .. keys .. "]"
    return hl.bind(keys, action, options)
end

bind("SUPER + H", hl.dsp.exec_cmd("@HOME@/.local/bin/yokkiro-hotkeys"), "Система: Горячие клавиши")
bind("SUPER + X", hl.dsp.exec_cmd("@HOME@/.local/bin/yokkiro-quick-menu"), "Система: Центр управления")
bind("SUPER + ALT + S", hl.dsp.exec_cmd("@HOME@/.local/bin/yokkiro-settings"), "Система: Настройки рабочего стола")
bind("SUPER + ALT + A", hl.dsp.exec_cmd("@HOME@/.local/bin/yokkiro-audio"), "Система: Устройства и громкость")
bind("SUPER + ALT + P", hl.dsp.exec_cmd("@HOME@/.local/bin/yokkiro-profiles"), "Система: Профили ноутбука")
bind("SUPER + O", hl.dsp.exec_cmd("obsidian"), "Приложения: Obsidian")
bind("SUPER + Q", function()
    local workspace = hl.get_active_special_workspace() or hl.get_active_workspace()
    if workspace ~= nil and not workspace.is_empty then
        hl.exec_cmd(terminal .. " --class yokkiro-quick-terminal")
    else
        hl.exec_cmd(terminal)
    end
end, "Приложения: Быстрый терминал")
bind("SUPER + RETURN", hl.dsp.exec_cmd(terminal), "Приложения: Терминал Kitty")
bind("SUPER + SPACE", hl.dsp.exec_cmd(launcher), "Приложения: Поиск приложений")
bind("SUPER + F", hl.dsp.exec_cmd(file_manager), "Приложения: Файлы · Thunar")
bind("SUPER + B", hl.dsp.exec_cmd(browser), "Приложения: Браузер · Chromium")
bind("SUPER + C", hl.dsp.window.close(), "Окна: Закрыть окно")
bind("SUPER + V", hl.dsp.window.float({ action = "toggle" }), "Окна: Плавающий режим")
bind("SUPER + L", hl.dsp.exec_cmd("hyprlock"), "Система: Заблокировать экран")
bind("SUPER + N", hl.dsp.exec_cmd("swaync-client --toggle-panel"), "Система: Уведомления")

-- Clipboard history
bind("SUPER + ALT + V",
    hl.dsp.exec_cmd("@HOME@/.local/bin/yokkiro-clipboard"), "Система: История буфера обмена")

-- Existing logout shortcut, unchanged
bind("SUPER + SHIFT + M", hl.dsp.exit(), "Система: Выйти из сеанса")

-- Power menu
bind("SUPER + SHIFT + E",
    hl.dsp.exec_cmd("@HOME@/.local/bin/yokkiro-power"), "Система: Меню питания")

-- Focus, fullscreen, placement
-- Focus mode: fullscreen workspace, hidden Waybar and DND; repeat to restore.
bind("SUPER + SHIFT + D", hl.dsp.exec_cmd("@HOME@/.local/bin/yokkiro-focus"), "Система: Режим фокусировки")
bind("SUPER + M", hl.dsp.window.fullscreen({ action = "toggle", mode = "maximized" }), "Окна: Развернуть с панелью")
bind("SUPER + SHIFT + F", hl.dsp.window.fullscreen({ action = "toggle", mode = "fullscreen" }), "Окна: Полный экран")
bind("SUPER + TAB", hl.dsp.window.cycle_next(), "Окна: Следующее окно")
bind("ALT + TAB", hl.dsp.exec_cmd("@HOME@/.local/bin/yokkiro-switcher"), "Окна: Миниатюры · вперёд")
-- Alt+Shift switches the keyboard layout; use Alt+Escape to go back instead.
bind("ALT + ESCAPE", hl.dsp.exec_cmd("@HOME@/.local/bin/yokkiro-switcher back"), "Окна: Миниатюры · назад")
bind("SUPER + P", hl.dsp.window.pseudo(), "Окна: Псевдоплиточный режим")
bind("SUPER + J", hl.dsp.layout("togglesplit"), "Окна: Повернуть разделение")

for _, direction in ipairs({ "left", "right", "up", "down" }) do
    bind("SUPER + " .. direction, hl.dsp.focus({ direction = direction }), "Окна: Перейти к окну по направлению")
    bind("SUPER + SHIFT + " .. direction, hl.dsp.window.swap({ direction = direction }), "Окна: Поменять окна местами")
end

-- Workspaces: 1..9, and 0 means workspace 10.
-- SUPER + number         = go to workspace
-- SUPER + CTRL + number  = move active window AND follow it there
-- SUPER + SHIFT + number = send active window, stay on current workspace
-- These don't depend on the current mouse-button state (reliable in 0.57.x).
for i = 1, 10 do
    local key = i % 10
    bind("SUPER + " .. key, hl.dsp.focus({ workspace = i }), "Рабочие столы: Перейти на рабочий стол")
    bind("SUPER + CTRL + " .. key, hl.dsp.window.move({ workspace = i, follow = true }), "Рабочие столы: Перенести окно и перейти")
    bind("SUPER + SHIFT + " .. key, hl.dsp.window.move({ workspace = i, follow = false }), "Рабочие столы: Отправить окно без перехода")
end

-- Mouse: hold SUPER + LMB and drag to move; SUPER + RMB to resize.
bind("SUPER + mouse:272", hl.dsp.window.drag(), "Окна: Перетащить окно", { mouse = true })
bind("SUPER + mouse:273", hl.dsp.window.resize(), "Окна: Изменить размер", { mouse = true })

-- Screenshots and clipboard
bind("SUPER + SHIFT + S", hl.dsp.exec_cmd("@HOME@/.local/bin/yokkiro-screenshot"), "Система: Снимок области экрана")

-- Volume and laptop brightness
bind("XF86AudioRaiseVolume", hl.dsp.exec_cmd("@HOME@/.local/bin/yokkiro-osd volume up"), "Звук и яркость: Увеличить громкость", { locked = true, repeating = true })
bind("XF86AudioLowerVolume", hl.dsp.exec_cmd("@HOME@/.local/bin/yokkiro-osd volume down"), "Звук и яркость: Уменьшить громкость", { locked = true, repeating = true })
bind("XF86AudioMute", hl.dsp.exec_cmd("@HOME@/.local/bin/yokkiro-osd volume mute"), "Звук и яркость: Включить или выключить звук", { locked = true, repeating = true })
bind("XF86AudioMicMute", hl.dsp.exec_cmd("@HOME@/.local/bin/yokkiro-osd microphone mute"), "Звук и яркость: Включить или выключить микрофон", { locked = true, repeating = true })
bind("XF86MonBrightnessUp", hl.dsp.exec_cmd("@HOME@/.local/bin/yokkiro-osd brightness up"), "Звук и яркость: Увеличить яркость", { locked = true, repeating = true })
bind("XF86MonBrightnessDown", hl.dsp.exec_cmd("@HOME@/.local/bin/yokkiro-osd brightness down"), "Звук и яркость: Уменьшить яркость", { locked = true, repeating = true })

-- Playerctl media controls
bind("XF86AudioPlay", hl.dsp.exec_cmd("playerctl play-pause"), "Медиа: Воспроизведение или пауза", { locked = true })
bind("XF86AudioPause", hl.dsp.exec_cmd("playerctl play-pause"), "Медиа: Воспроизведение или пауза", { locked = true })
bind("XF86AudioNext", hl.dsp.exec_cmd("playerctl next"), "Медиа: Следующий трек", { locked = true })
bind("XF86AudioPrev", hl.dsp.exec_cmd("playerctl previous"), "Медиа: Предыдущий трек", { locked = true })

-- Settings writes only validated, optional overrides to this separate file.
require("@HOME@/.config/yokkiro/desktop-settings.lua")
require("@HOME@/.config/yokkiro/palette-border.lua")
