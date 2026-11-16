-- The helper draws cached wallpaper pixels: blurred/dimmed on occupied desks,
-- sharp on empty ones. Bottom layers cannot use Hyprland's precomputed blur,
-- so never blur this layer live.
hl.layer_rule({
    match = { namespace = "^yokkiro-wallpaper-shade$" },
    blur = false,
    animation = "fade",
})

local pending = nil
local last_state = nil

local function update_wallpaper(reload_helper)
    pending = nil
    local rows = {}
    local windows = hl.get_windows()
    for _, monitor in ipairs(hl.get_monitors()) do
        local workspace = monitor.active_workspace
        local special = monitor.active_special_workspace
        local occupied = false
        for _, window in ipairs(windows) do
            if window.mapped and not window.hidden then
                local on_workspace = window.workspace and (
                    (workspace and window.workspace.id == workspace.id)
                    or (special and window.workspace.id == special.id))
                local pinned_here = window.pinned and window.monitor and window.monitor.id == monitor.id
                if on_workspace or pinned_here then
                    occupied = true
                    break
                end
            end
        end
        -- Connector names are restricted before passing state to the helper.
        local name = monitor.name
        if name:match("^[%w_.-]+$") then
            table.insert(rows, string.format("%s:%d:%d:%d", name, monitor.x, monitor.y, occupied and 1 or 0))
        end
    end
    table.sort(rows)
    local state = table.concat(rows, ";")
    if state ~= last_state or reload_helper then
        last_state = state
        if state ~= "" then
            local action = reload_helper and "reload " or ""
            hl.exec_cmd("/home/yokkiro/.local/bin/yokkiro-wallpaper " .. action .. "'" .. state .. "'")
        end
    end
end

local function schedule_update()
    if pending then
        return
    end
    pending = hl.timer(function() update_wallpaper(false) end, { timeout = 80, type = "oneshot" })
end

for _, event in ipairs({
    "hyprland.start", "workspace.active", "workspace.special_active",
    "window.open", "window.close", "window.destroy", "window.move_to_workspace",
    "window.pin", "window.minimize", "workspace.move_to_monitor",
    "monitor.added", "monitor.removed",
}) do
    hl.on(event, schedule_update)
end

-- Resolution/scale changes can keep the same connector and workspace state.
hl.on("monitor.layout_changed", function()
    last_state = nil
    schedule_update()
end)

-- Read the initial state directly: scheduling timers during --verify-config
-- can race the compositor's shutdown before its event loop has started.
hl.on("config.reloaded", function() update_wallpaper(true) end)
