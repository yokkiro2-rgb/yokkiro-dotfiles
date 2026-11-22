-- Умные способы поиска файлов: свежие, папки, конфиги.
local M = {}

local IGNORED = {
  ".git",
  "node_modules",
  "__pycache__",
  ".venv",
  "target",
  "dist",
  "build",
  ".cache",
}

local function fd_command(kind)
  local cmd = {
    "fd",
    "--hidden",
    "--color=never",
    "--strip-cwd-prefix",
    "--type",
    kind,
    "--max-results",
    "5000",
  }
  for _, dir in ipairs(IGNORED) do
    vim.list_extend(cmd, { "--exclude", dir })
  end
  return cmd
end

local function list_paths(kind, cwd)
  if vim.fn.executable("fd") == 0 then
    return {}
  end

  local ok, proc = pcall(vim.system, fd_command(kind), { cwd = cwd, text = true })
  if not ok or not proc then
    return {}
  end

  local result = proc:wait()
  if result.code ~= 0 or not result.stdout then
    return {}
  end

  local paths = {}
  for line in result.stdout:gmatch("[^\r\n]+") do
    if line ~= "" then
      local path = line:sub(1, 1) == "/" and line or (cwd .. "/" .. line)
      paths[#paths + 1] = vim.fs.normalize(path)
    end
  end
  return paths
end

local function file_entries(cwd)
  local files = list_paths("file", cwd)
  local entries = {}
  local uv = vim.uv or vim.loop

  for _, path in ipairs(files) do
    local stat = uv.fs_stat(path)
    entries[#entries + 1] = {
      path = path,
      mtime = stat and stat.mtime.sec or 0,
    }
  end

  return entries
end

local function telescope()
  local pickers = require("telescope.pickers")
  local finders = require("telescope.finders")
  local conf = require("telescope.config").values
  local actions = require("telescope.actions")
  local action_state = require("telescope.actions.state")

  return pickers, finders, conf, actions, action_state
end

-- Файлы, отсортированные по времени последнего изменения.
function M.recent_files(opts)
  opts = opts or {}
  local cwd = opts.cwd or vim.fn.getcwd()
  local items = file_entries(cwd)
  if #items == 0 then
    vim.notify("Не удалось найти файлы в " .. cwd, vim.log.levels.WARN)
    return
  end

  table.sort(items, function(a, b)
    return a.mtime > b.mtime
  end)

  local pickers, finders, conf, actions, action_state = telescope()
  pickers
    .new(opts, {
      prompt_title = "Свежие файлы",
      finder = finders.new_table({
        results = items,
        entry_maker = function(item)
          local rel = vim.fn.fnamemodify(item.path, ":.")
          return {
            value = item.path,
            path = item.path,
            display = string.format("%s  %s", os.date("%Y-%m-%d %H:%M", item.mtime), rel),
            ordinal = rel,
          }
        end,
      }),
      sorter = conf.generic_sorter(opts),
      previewer = conf.file_previewer(opts),
      attach_mappings = function(prompt_bufnr)
        actions.select_default:replace(function()
          actions.close(prompt_bufnr)
          local selection = action_state.get_selected_entry()
          if selection then
            vim.cmd.edit(vim.fn.fnameescape(selection.value))
          end
        end)
        return true
      end,
    })
    :find()
end

-- Папки. Enter открывает список файлов внутри выбранной папки.
function M.directories(opts)
  opts = opts or {}
  local cwd = opts.cwd or vim.fn.getcwd()
  local dirs = list_paths("directory", cwd)
  if #dirs == 0 then
    vim.notify("Не удалось найти папки в " .. cwd, vim.log.levels.WARN)
    return
  end

  table.sort(dirs)

  local pickers, finders, conf, actions, action_state = telescope()
  pickers
    .new(opts, {
      prompt_title = "Папки",
      finder = finders.new_table({
        results = dirs,
        entry_maker = function(path)
          local rel = vim.fn.fnamemodify(path, ":.")
          return {
            value = path,
            path = path,
            display = rel .. "/",
            ordinal = rel,
          }
        end,
      }),
      sorter = conf.generic_sorter(opts),
      previewer = false,
      attach_mappings = function(prompt_bufnr)
        actions.select_default:replace(function()
          actions.close(prompt_bufnr)
          local selection = action_state.get_selected_entry()
          if selection then
            require("telescope.builtin").find_files({
              cwd = selection.value,
              prompt_title = "Файлы: " .. vim.fn.fnamemodify(selection.value, ":~"),
            })
          end
        end)
        return true
      end,
    })
    :find()
end

function M.config_files()
  require("telescope.builtin").find_files({
    cwd = vim.fn.stdpath("config"),
    prompt_title = "Конфиг Neovim",
  })
end

function M.all_configs()
  require("telescope.builtin").find_files({
    cwd = vim.fn.expand("~/.config"),
    prompt_title = "Все конфиги ~/.config",
  })
end

function M.menu()
  local choices = {
    "Все файлы",
    "Свежие (по времени изменения)",
    "Только папки",
    "Конфиги Neovim",
    "Все конфиги ~/.config",
    "Недавние (oldfiles)",
  }

  vim.ui.select(choices, { prompt = "Поиск" }, function(choice)
    if choice == "Все файлы" then
      require("telescope.builtin").find_files()
    elseif choice == "Свежие (по времени изменения)" then
      M.recent_files()
    elseif choice == "Только папки" then
      M.directories()
    elseif choice == "Конфиги Neovim" then
      M.config_files()
    elseif choice == "Все конфиги ~/.config" then
      M.all_configs()
    elseif choice == "Недавние (oldfiles)" then
      require("telescope.builtin").oldfiles()
    end
  end)
end

return M
