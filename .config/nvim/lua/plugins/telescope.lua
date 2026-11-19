return {
  {
    "nvim-telescope/telescope.nvim",
    cmd = "Telescope",
    dependencies = {
      "nvim-lua/plenary.nvim",
      { "nvim-telescope/telescope-fzf-native.nvim", build = "make" },
      "nvim-telescope/telescope-ui-select.nvim",
    },
    keys = {
      { "<C-p>", "<cmd>Telescope find_files<cr>", desc = "Найти файл" },
      { "<leader>ff", "<cmd>Telescope find_files<cr>", desc = "Найти файл" },
      { "<leader>fr", "<cmd>Telescope oldfiles<cr>", desc = "Недавние файлы" },
      { "<leader>fg", "<cmd>Telescope live_grep<cr>", desc = "Поиск по проекту" },
      {
        "<leader>fw",
        "<cmd>Telescope grep_string<cr>",
        desc = "Слово под курсором",
      },
      {
        "<leader>/",
        "<cmd>Telescope current_buffer_fuzzy_find<cr>",
        desc = "Поиск в буфере",
      },
      { "<leader>fb", "<cmd>Telescope buffers<cr>", desc = "Буферы" },
      { "<leader>fh", "<cmd>Telescope help_tags<cr>", desc = "Справка Neovim" },
      { "<leader>fk", "<cmd>Telescope keymaps<cr>", desc = "Все горячие клавиши" },
      {
        "<leader>fd",
        "<cmd>Telescope diagnostics<cr>",
        desc = "Диагностика проекта",
      },
      {
        "<leader>fs",
        "<cmd>Telescope lsp_document_symbols<cr>",
        desc = "Символы файла",
      },
      {
        "<leader>fS",
        "<cmd>Telescope lsp_dynamic_workspace_symbols<cr>",
        desc = "Символы проекта",
      },
      { "<leader>fq", "<cmd>Telescope quickfix<cr>", desc = "Список quickfix" },
      {
        "<leader>fc",
        function()
          require("config.pickers").config_files()
        end,
        desc = "Файлы конфигурации Neovim",
      },
      {
        "<leader>fo",
        function()
          require("config.pickers").menu()
        end,
        desc = "Умный поиск (все/свежие/папки/конфиги)",
      },
      {
        "<leader>fm",
        function()
          require("config.pickers").recent_files()
        end,
        desc = "Свежие файлы (по времени изменения)",
      },
      {
        "<leader>fD",
        function()
          require("config.pickers").directories()
        end,
        desc = "Только папки",
      },
      {
        "<leader>fC",
        function()
          require("config.pickers").all_configs()
        end,
        desc = "Все конфиги ~/.config",
      },
      { "<leader>gs", "<cmd>Telescope git_status<cr>", desc = "Git: статус" },
      { "<leader>gc", "<cmd>Telescope git_commits<cr>", desc = "Git: коммиты" },
      { "<leader>gb", "<cmd>Telescope git_branches<cr>", desc = "Git: ветки" },
      { "<leader>gC", "<cmd>Telescope git_bcommits<cr>", desc = "Git: коммиты файла" },
      { "<leader>P", "<cmd>Telescope commands<cr>", desc = "Палитра команд" },
    },
    config = function()
      local telescope = require("telescope")
      local actions = require("telescope.actions")

      local find_command = nil
      if vim.fn.executable("fd") == 1 then
        find_command = {
          "fd",
          "--type",
          "f",
          "--strip-cwd-prefix",
          "--hidden",
          "--exclude",
          ".git",
          "--exclude",
          "node_modules",
          "--exclude",
          "__pycache__",
          "--exclude",
          ".venv",
        }
      end

      telescope.setup({
        defaults = {
          prompt_prefix = "󰍉 ",
          selection_caret = " ",
          entry_prefix = "  ",
          multi_icon = "󰄬 ",
          color_devicons = true,
          path_display = { "smart" },
          sorting_strategy = "ascending",
          layout_strategy = "horizontal",
          layout_config = {
            prompt_position = "top",
            width = 0.9,
            height = 0.85,
            horizontal = { preview_width = 0.55, results_width = 0.8 },
          },
          borderchars = { "─", "│", "─", "│", "╭", "╮", "╯", "╰" },
          mappings = {
            i = {
              ["<C-j>"] = actions.move_selection_next,
              ["<C-k>"] = actions.move_selection_previous,
              ["<C-q>"] = actions.send_to_qflist + actions.open_qflist,
              ["<Esc>"] = actions.close,
            },
            n = {
              ["q"] = actions.close,
              ["<C-q>"] = actions.send_to_qflist + actions.open_qflist,
            },
          },
          file_ignore_patterns = {
            "%.git/",
            "node_modules/",
            "%.cache/",
            "dist/",
            "build/",
            "__pycache__/",
            "%.venv/",
            "%.o$",
            "%.pyc$",
          },
          vimgrep_arguments = {
            "rg",
            "--color=never",
            "--no-heading",
            "--with-filename",
            "--line-number",
            "--column",
            "--smart-case",
            "--hidden",
            "--glob=!.git",
          },
        },
        pickers = {
          find_files = {
            hidden = true,
            find_command = find_command,
          },
          buffers = {
            sort_lastused = true,
            mappings = {
              i = { ["<C-d>"] = actions.delete_buffer },
              n = { ["<C-d>"] = actions.delete_buffer },
            },
          },
        },
        extensions = {
          fzf = {
            fuzzy = true,
            override_generic_sorter = true,
            override_file_sorter = true,
            case_mode = "smart_case",
          },
          ["ui-select"] = {
            require("telescope.themes").get_dropdown({}),
          },
        },
      })

      pcall(telescope.load_extension, "fzf")
      pcall(telescope.load_extension, "ui-select")
    end,
  },
}
