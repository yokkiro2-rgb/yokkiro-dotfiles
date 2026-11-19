return {
  -- Иконки для файлов, дерева, вкладок и статусной строки.
  {
    "nvim-tree/nvim-web-devicons",
    lazy = true,
    opts = { default = true },
  },

  -- Статусная строка.
  {
    "nvim-lualine/lualine.nvim",
    lazy = false,
    dependencies = { "nvim-tree/nvim-web-devicons" },
    config = function()
      require("lualine").setup({
        options = {
          theme = "tokyonight",
          globalstatus = true,
          component_separators = { left = "", right = "" },
          section_separators = { left = "", right = "" },
          disabled_filetypes = {
            statusline = { "alpha", "dashboard", "lazy", "mason", "notify" },
          },
          refresh = { statusline = 100 },
        },
        sections = {
          lualine_a = { "mode" },
          lualine_b = { "branch", "diff", "diagnostics" },
          lualine_c = {
            {
              "filename",
              path = 1,
              symbols = { modified = " ●", readonly = " ", unnamed = "[без имени]" },
            },
          },
          lualine_x = { "encoding", "fileformat", "filetype" },
          lualine_y = { "progress" },
          lualine_z = { "searchcount", "location" },
        },
        inactive_sections = {
          lualine_c = { { "filename", path = 1 } },
          lualine_x = { "location" },
        },
      })
    end,
  },

  -- Вкладки буферов сверху.
  {
    "akinsho/bufferline.nvim",
    lazy = false,
    dependencies = { "nvim-tree/nvim-web-devicons" },
    opts = {
      options = {
        mode = "buffers",
        mappings = false,
        style_preset = "no_italic",
        separator_style = "thin",
        show_buffer_icons = true,
        show_buffer_close_icons = true,
        show_close_icon = false,
        always_show_bufferline = true,
        color_icons = true,
        diagnostics = "nvim_lsp",
        diagnostics_indicator = function(count, level)
          local icon = level:match("error") and "✖" or "▲"
          return icon .. count
        end,
        indicator = { style = "underline" },
        modified_icon = "●",
        buffer_close_icon = "✕",
        close_icon = "✕",
        left_trunc_marker = "‹",
        right_trunc_marker = "›",
        max_name_length = 26,
        truncate_names = true,
        offsets = {
          {
            filetype = "neo-tree",
            text = " Файлы",
            highlight = "Directory",
            separator = true,
          },
        },
        custom_filter = function(buf)
          local ft = vim.bo[buf].filetype
          local hidden = {
            "alpha",
            "dashboard",
            "neo-tree",
            "Trouble",
            "trouble",
            "toggleterm",
            "lazy",
            "mason",
            "notify",
            "help",
            "man",
          }
          if vim.tbl_contains(hidden, ft) then
            return false
          end
          if vim.bo[buf].buftype ~= "" then
            return false
          end
          return true
        end,
      },
    },
  },

  -- Дерево файлов.
  {
    "nvim-neo-tree/neo-tree.nvim",
    branch = "v3.x",
    lazy = false,
    dependencies = {
      "nvim-lua/plenary.nvim",
      "MunifTanjim/nui.nvim",
      "nvim-tree/nvim-web-devicons",
    },
    config = function()
      require("neo-tree").setup({
        close_if_last_window = true,
        popup_border_style = "rounded",
        enable_git_status = true,
        enable_diagnostics = true,
        open_files_do_not_replace_types = { "terminal", "Trouble", "trouble", "qf" },
        sort_case_insensitive = true,
        default_component_configs = {
          indent = {
            indent_marker = "│",
            last_indent_marker = "└",
            highlight = "NeoTreeIndentMarker",
            expander_collapsed = "󰅂",
            expander_expanded = "󰅀",
          },
          icon = {
            folder_closed = "󰉋",
            folder_open = "󰝰",
            folder_empty = "󰉖",
            default = "󰈙",
          },
          modified = { symbol = "●", highlight = "NeoTreeModified" },
          git_status = {
            symbols = {
              added = "✚",
              modified = "●",
              deleted = "✖",
              renamed = "󰁕",
              untracked = "?",
              ignored = "◌",
              unstaged = "󰄱",
              staged = "✓",
              conflict = "!",
            },
          },
        },
        filesystem = {
          bind_to_cwd = false,
          follow_current_file = { enabled = true, leave_dirs_open = false },
          use_libuv_file_watcher = true,
          group_empty_dirs = true,
          filtered_items = {
            visible = false,
            hide_dotfiles = false,
            hide_gitignored = true,
            hide_by_name = {
              ".git",
              "node_modules",
              "__pycache__",
              ".venv",
              "target",
              ".cache",
            },
            never_show = { ".DS_Store" },
          },
          window = {
            width = 32,
            mappings = {
              ["<space>"] = "toggle_node",
              ["<cr>"] = "open",
              ["l"] = "open",
              ["h"] = "close_node",
              ["v"] = "open_vsplit",
              ["s"] = "open_split",
              ["a"] = "add",
              ["d"] = "delete",
              ["r"] = "rename",
              ["y"] = "copy_to_clipboard",
              ["x"] = "cut_to_clipboard",
              ["p"] = "paste_from_clipboard",
              ["q"] = "close_window",
              ["?"] = "show_help",
            },
          },
        },
        buffers = {
          follow_current_file = { enabled = true },
          window = { width = 32 },
        },
        git_status = { window = { width = 32 } },
        window = { position = "left" },
      })
    end,
  },

  -- Подсказки клавиш.
  {
    "folke/which-key.nvim",
    lazy = false,
    config = function()
      local wk = require("which-key")
      wk.setup({
        preset = "modern",
        delay = 250,
        win = { border = "rounded", padding = { 1, 2 } },
        layout = { spacing = 4, align = "center" },
        icons = { breadcrumb = "»", separator = "→", group = "+" },
      })
      wk.add({
        { "<leader>b", group = "Буферы" },
        { "<leader>c", group = "Код" },
        { "<leader>f", group = "Файлы и поиск" },
        { "<leader>g", group = "Git" },
        { "<leader>h", group = "Изменения Git" },
        { "<leader>l", group = "LSP" },
        { "<leader>o", group = "Окна" },
        { "<leader>q", group = "Выход" },
        { "<leader>s", group = "Поиск и замена" },
        { "<leader>t", group = "Терминал" },
        { "<leader>u", group = "Переключатели" },
        { "<leader>x", group = "Диагностика" },
      })
    end,
  },

  -- Стартовый экран.
  {
    "goolord/alpha-nvim",
    lazy = false,
    config = function()
      local alpha = require("alpha")
      local dashboard = require("alpha.themes.dashboard")

      dashboard.section.header.val = {
        "███╗   ██╗███████╗ ██████╗ ██╗   ██╗██╗███╗   ███╗",
        "████╗  ██║██╔════╝██╔═══██╗██║   ██║██║████╗ ████║",
        "██╔██╗ ██║█████╗  ██║   ██║██║   ██║██║██╔████╔██║",
        "██║╚██╗██║██╔══╝  ██║   ██║╚██╗ ██╔╝██║██║╚██╔╝██║",
        "██║ ╚████║███████╗╚██████╔╝ ╚████╔╝ ██║██║ ╚═╝ ██║",
        "╚═╝  ╚═══╝╚══════╝ ╚═════╝   ╚═══╝  ╚═╝╚═╝     ╚═╝",
      }

      dashboard.section.buttons.val = {
        dashboard.button("f", "󰍉  Найти файл", ":Telescope find_files<cr>"),
        dashboard.button("r", "󰋚  Недавние файлы", ":Telescope oldfiles<cr>"),
        dashboard.button("e", "󰉋  Дерево файлов", ":Neotree toggle<cr>"),
        dashboard.button("n", "󰝒  Новый файл", ":enew<cr>"),
        dashboard.button("h", "󰊄  Шпаргалка по хоткеям", ":Cheatsheet<cr>"),
        dashboard.button("c", "󰒓  Настроить Neovim", ":Config<cr>"),
        dashboard.button("q", "󰈆  Выйти", ":qa<cr>"),
      }

      dashboard.section.footer.val = {
        "Нажмите <Space> для меню команд  ·  <F1> — все хоткеи  ·  :q — выход",
      }

      dashboard.section.buttons.opts.spacing = 1
      dashboard.opts.layout = {
        { type = "padding", val = 2 },
        dashboard.section.header,
        { type = "padding", val = 2 },
        dashboard.section.buttons,
        { type = "padding", val = 1 },
        dashboard.section.footer,
      }
      alpha.setup(dashboard.opts)
    end,
  },

  -- Линии отступов.
  {
    "lukas-reineke/indent-blankline.nvim",
    event = "VeryLazy",
    main = "ibl",
    opts = {
      indent = { char = "│", tab_char = "│" },
      scope = {
        enabled = true,
        show_start = false,
        show_end = false,
        highlight = { "Function", "Label" },
      },
      exclude = {
        filetypes = {
          "alpha",
          "dashboard",
          "help",
          "lazy",
          "mason",
          "neo-tree",
          "Trouble",
          "trouble",
          "toggleterm",
          "markdown",
          "notify",
        },
      },
    },
  },

  -- Красивые уведомления.
  {
    "rcarriga/nvim-notify",
    lazy = false,
    config = function()
      local notify = require("notify")
      notify.setup({
        render = "compact",
        stages = "slide",
        timeout = 3000,
        max_width = 60,
        max_height = 12,
        top_down = true,
        background_colour = "#1f2335",
      })
      vim.notify = notify
    end,
  },

  -- Прогресс LSP в правом нижнем углу.
  {
    "j-hui/fidget.nvim",
    lazy = false,
    opts = {},
  },
}
