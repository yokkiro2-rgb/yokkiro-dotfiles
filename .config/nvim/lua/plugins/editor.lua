return {
  -- Комментирование: gcc / gbc / gc в визуальном режиме.
  {
    "numToStr/Comment.nvim",
    lazy = false,
    opts = {
      padding = true,
      sticky = true,
      mappings = { basic = true, extra = true },
      toggler = { line = "gcc", block = "gbc" },
      opleader = { line = "gc", block = "gb" },
    },
  },

  -- Автоматические парные скобки и кавычки.
  {
    "windwp/nvim-autopairs",
    lazy = false,
    opts = {
      check_ts = true,
      enable_check_bracket_line = false,
    },
  },

  -- Окружение текста: ys, cs, ds и S в визуальном режиме.
  {
    "kylechui/nvim-surround",
    lazy = false,
    version = "*",
    opts = {},
  },

  -- Мгновенный переход к любому месту на экране по меткам.
  {
    "folke/flash.nvim",
    event = "VeryLazy",
    opts = {
      labels = "asdfghjklqwertyuiopzxcvbnm",
      jump = { nohlsearch = true },
    },
    keys = {
      {
        "s",
        mode = { "n", "x", "o" },
        function()
          require("flash").jump()
        end,
        desc = "Быстрый переход по меткам",
      },
      {
        "<C-s>",
        mode = "c",
        function()
          require("flash").toggle()
        end,
        desc = "Подсветка поиска в командной строке",
      },
    },
  },

  -- Подсветка TODO / FIXME / HACK.
  {
    "folke/todo-comments.nvim",
    lazy = false,
    opts = {
      signs = true,
      sign_priority = 8,
    },
    keys = {
      { "<leader>ft", "<cmd>TodoTelescope<cr>", desc = "TODO / FIXME в проекте" },
      { "<leader>xt", "<cmd>TodoTelescope<cr>", desc = "TODO / FIXME в проекте" },
    },
  },
}
