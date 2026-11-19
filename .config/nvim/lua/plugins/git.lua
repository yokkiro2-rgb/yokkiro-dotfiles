return {
  {
    "lewis6991/gitsigns.nvim",
    event = { "BufReadPre", "BufNewFile" },
    opts = {
      signs = {
        add = { text = "▎" },
        change = { text = "▎" },
        delete = { text = "▎" },
        topdelete = { text = "▎" },
        changedelete = { text = "▎" },
        untracked = { text = "▎" },
      },
      signcolumn = true,
      current_line_blame = false,
      current_line_blame_opts = { delay = 600, virt_text_pos = "eol" },
      preview_config = { border = "rounded" },
      on_attach = function(bufnr)
        local gs = require("gitsigns")

        local function map(mode, lhs, rhs, desc)
          vim.keymap.set(mode, lhs, rhs, { buffer = bufnr, desc = desc })
        end

        map("n", "]c", function()
          gs.nav_hunk("next")
        end, "Следующий изменённый блок")
        map("n", "[c", function()
          gs.nav_hunk("prev")
        end, "Предыдущий изменённый блок")

        map("n", "<leader>hs", gs.stage_hunk, "Застейджить блок")
        map("v", "<leader>hs", function()
          local start = vim.fn.line("v")
          local finish = vim.fn.line(".")
          if start > finish then
            start, finish = finish, start
          end
          gs.stage_hunk({ start, finish })
        end, "Застейджить выделенные строки")
        map("n", "<leader>hr", gs.reset_hunk, "Откатить блок")
        map("v", "<leader>hr", function()
          local start = vim.fn.line("v")
          local finish = vim.fn.line(".")
          if start > finish then
            start, finish = finish, start
          end
          gs.reset_hunk({ start, finish })
        end, "Откатить выделенные строки")
        map("n", "<leader>hS", gs.stage_buffer, "Застейджить весь файл")
        map("n", "<leader>hR", gs.reset_buffer, "Откатить весь файл")
        map("n", "<leader>hp", gs.preview_hunk, "Посмотреть блок")
        map("n", "<leader>hb", function()
          gs.blame_line({ full = true })
        end, "Кто менял строку")
        map("n", "<leader>hB", function()
          gs.toggle_current_line_blame()
        end, "Blame для всех строк")
        map("n", "<leader>hd", gs.diffthis, "Diff текущего файла")
        map("n", "<leader>hD", function()
          gs.diffthis("~")
        end, "Diff с предыдущим коммитом")
        map("n", "<leader>hq", function()
          gs.setqflist("all")
        end, "Изменения в quickfix")
        map("n", "<leader>hQ", gs.setqflist, "Изменения буфера в quickfix")
      end,
    },
  },
}
