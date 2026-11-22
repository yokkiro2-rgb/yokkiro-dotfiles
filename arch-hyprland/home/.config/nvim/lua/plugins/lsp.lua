return {
  -- Автодополнение в стиле VS Code.
  {
    "hrsh7th/nvim-cmp",
    event = "InsertEnter",
    dependencies = {
      "hrsh7th/cmp-nvim-lsp",
      "hrsh7th/cmp-buffer",
      "hrsh7th/cmp-path",
      "hrsh7th/cmp-cmdline",
      "L3MON4D3/LuaSnip",
      "saadparwaiz1/cmp_luasnip",
      "rafamadriz/friendly-snippets",
    },
    config = function()
      local cmp = require("cmp")
      local luasnip = require("luasnip")

      require("luasnip").config.setup({
        history = true,
        update_events = { "TextChanged", "TextChangedI" },
        enable_autosnippets = true,
      })
      require("luasnip.loaders.from_vscode").lazy_load()

      local kind_icons = {
        Text = "󰉿",
        Method = "󰊕",
        Function = "󰊕",
        Constructor = "󰒓",
        Field = "󰜢",
        Variable = "󰀫",
        Class = "󰠱",
        Interface = "󰜰",
        Module = "󰏗",
        Property = "󰜢",
        Unit = "󰑭",
        Value = "󰎠",
        Enum = "󰕘",
        Keyword = "󰌋",
        Snippet = "󰘦",
        Color = "󰏘",
        File = "󰈙",
        Reference = "󰈇",
        Folder = "󰉋",
        EnumMember = "󰕘",
        Constant = "󰏿",
        Struct = "󰙅",
        Event = "󰉆",
        Operator = "󰆕",
        TypeParameter = "󰅲",
      }

      cmp.setup({
        snippet = {
          expand = function(args)
            luasnip.lsp_expand(args.body)
          end,
        },
        window = {
          completion = cmp.config.window.bordered(),
          documentation = cmp.config.window.bordered(),
        },
        mapping = cmp.mapping.preset.insert({
          ["<C-b>"] = cmp.mapping.scroll_docs(-4),
          ["<C-f>"] = cmp.mapping.scroll_docs(4),
          ["<C-Space>"] = cmp.mapping.complete(),
          ["<C-e>"] = cmp.mapping.abort(),
          ["<CR>"] = cmp.mapping.confirm({ select = false }),
          ["<Tab>"] = cmp.mapping(function(fallback)
            if cmp.visible() then
              cmp.select_next_item()
            elseif luasnip.expand_or_jumpable() then
              luasnip.expand_or_jump()
            else
              fallback()
            end
          end, { "i", "s" }),
          ["<S-Tab>"] = cmp.mapping(function(fallback)
            if cmp.visible() then
              cmp.select_prev_item()
            elseif luasnip.jumpable(-1) then
              luasnip.jump(-1)
            else
              fallback()
            end
          end, { "i", "s" }),
        }),
        formatting = {
          fields = { "kind", "abbr", "menu" },
          format = function(entry, item)
            item.kind = kind_icons[item.kind] or item.kind
            item.menu = ({
              nvim_lsp = "[LSP]",
              luasnip = "[Snippet]",
              buffer = "[Buffer]",
              path = "[Path]",
              cmdline = "[Cmd]",
            })[entry.source.name]
            return item
          end,
        },
        sources = cmp.config.sources({
          { name = "nvim_lsp" },
          { name = "luasnip" },
          { name = "path" },
        }, {
          { name = "buffer" },
        }),
      })

      -- Поиск и командная строка.
      cmp.setup.cmdline({ "/", "?" }, {
        mapping = cmp.mapping.preset.cmdline(),
        sources = { { name = "buffer" } },
      })
      cmp.setup.cmdline(":", {
        mapping = cmp.mapping.preset.cmdline(),
        sources = cmp.config.sources({ { name = "path" } }, { { name = "cmdline" } }),
      })

      local ok, cmp_autopairs = pcall(require, "nvim-autopairs.completion.cmp")
      if ok then
        cmp.event:on("confirm_done", cmp_autopairs.on_confirm_done())
      end
    end,
  },

  -- LSP-серверы.
  {
    "neovim/nvim-lspconfig",
    event = { "BufReadPre", "BufNewFile" },
    dependencies = {
      "hrsh7th/cmp-nvim-lsp",
      {
        "folke/lazydev.nvim",
        ft = "lua",
        opts = {
          library = {
            { path = "${3rd}/luv/library", words = { "vim%.uv" } },
          },
        },
      },
    },
    config = function()
      local capabilities = require("cmp_nvim_lsp").default_capabilities()

      local function on_attach(client, bufnr)
        local function map(mode, lhs, rhs, description)
          vim.keymap.set(mode, lhs, rhs, { buffer = bufnr, desc = description })
        end

        map("n", "gd", vim.lsp.buf.definition, "К определению")
        map("n", "gI", vim.lsp.buf.implementation, "К реализации")
        map("n", "gy", vim.lsp.buf.type_definition, "К типу")
        map("n", "K", vim.lsp.buf.hover, "Документация")
        map("n", "<leader>rn", vim.lsp.buf.rename, "Переименовать символ")
        map("n", "<F2>", vim.lsp.buf.rename, "Переименовать символ")
        map("n", "<leader>ca", vim.lsp.buf.code_action, "Действия кода")
        map("n", "<leader>ld", vim.diagnostic.open_float, "Диагностика строки")
        map(
          "n",
          "<leader>lr",
          "<cmd>Telescope lsp_references<cr>",
          "Все ссылки на символ"
        )
        map(
          "n",
          "<leader>ls",
          "<cmd>Telescope lsp_document_symbols<cr>",
          "Символы файла"
        )
        map(
          "n",
          "<leader>lw",
          "<cmd>Telescope lsp_dynamic_workspace_symbols<cr>",
          "Символы проекта"
        )
        map("n", "[d", function()
          vim.diagnostic.jump({ count = -1, float = true })
        end, "Предыдущая ошибка")
        map("n", "]d", function()
          vim.diagnostic.jump({ count = 1, float = true })
        end, "Следующая ошибка")
        map(
          "i",
          "<C-k>",
          vim.lsp.buf.signature_help,
          "Подсказка по аргументам"
        )

        pcall(function()
          vim.lsp.inlay_hint.enable(true, { bufnr = bufnr })
        end)
      end

      vim.diagnostic.config({
        signs = {
          text = {
            [vim.diagnostic.severity.ERROR] = "✖",
            [vim.diagnostic.severity.WARN] = "▲",
            [vim.diagnostic.severity.INFO] = "ℹ",
            [vim.diagnostic.severity.HINT] = "➜",
          },
        },
        virtual_text = {
          spacing = 2,
          prefix = "●",
          source = "if_many",
        },
        underline = true,
        update_in_insert = false,
        severity_sort = true,
        float = {
          border = "rounded",
          source = true,
          header = "",
          prefix = "",
        },
      })

      vim.lsp.config("*", {
        capabilities = capabilities,
        on_attach = on_attach,
      })

      -- Lua: понимание API Neovim и runtime-библиотек.
      vim.lsp.config("lua_ls", {
        settings = {
          Lua = {
            runtime = { version = "LuaJIT" },
            workspace = {
              checkThirdParty = false,
              library = vim.api.nvim_get_runtime_file("", true),
            },
            diagnostics = {
              globals = { "vim" },
              disable = { "missing-fields" },
            },
            telemetry = { enable = false },
            completion = { callSnippet = "Replace" },
            hint = { enable = true, arrayIndex = "Disable", setType = false },
          },
        },
      })

      -- TypeScript: глобальный tsserver, установленный в ~/.local.
      local tsserver = vim.fn.expand("~/.local/lib/node_modules/typescript/lib/tsserver.js")
      if vim.fn.filereadable(tsserver) == 1 then
        vim.lsp.config("ts_ls", {
          init_options = { tsserver = { path = tsserver } },
        })
      end

      -- Rust: rust-analyzer из rustup, проверка проекта через cargo check.
      vim.lsp.config("rust_analyzer", {
        settings = {
          ["rust-analyzer"] = {
            checkOnSave = true,
            check = { command = "check" },
          },
        },
      })

      -- Включаем только те серверы, которые реально установлены.
      local servers = {
        lua_ls = "lua-language-server",
        clangd = "clangd",
        ruff = "ruff",
        bashls = "bash-language-server",
        jsonls = "vscode-json-language-server",
        yamlls = "yaml-language-server",
        taplo = "taplo",
        marksman = "marksman",
        ts_ls = "typescript-language-server",
        cssls = "vscode-css-language-server",
        html = "vscode-html-language-server",
        rust_analyzer = "rust-analyzer",
      }

      for server, exe in pairs(servers) do
        if vim.fn.executable(exe) == 1 then
          vim.lsp.enable(server)
        end
      end
    end,
  },

  -- Форматирование при сохранении и по команде.
  {
    "stevearc/conform.nvim",
    lazy = false,
    opts = {
      formatters_by_ft = {
        lua = { "stylua" },
        python = { "ruff_format" },
        sh = { "shfmt" },
        bash = { "shfmt" },
        json = { "prettier" },
        jsonc = { "prettier" },
        yaml = { "prettier" },
        markdown = { "prettier" },
        html = { "prettier" },
        css = { "prettier" },
        scss = { "prettier" },
        javascript = { "prettier" },
        javascriptreact = { "prettier" },
        typescript = { "prettier" },
        typescriptreact = { "prettier" },
        rust = { "rustfmt" },
      },
      formatters = {
        shfmt = { prepend_args = { "-i", "2", "-ci" } },
        stylua = {
          prepend_args = {
            "--indent-type",
            "Spaces",
            "--indent-width",
            "2",
            "--column-width",
            "100",
          },
        },
      },
      format_on_save = function(bufnr)
        if not vim.g.autoformat then
          return
        end
        local ft = vim.bo[bufnr].filetype
        if vim.tbl_contains({ "markdown", "text", "gitcommit" }, ft) then
          return
        end
        if vim.api.nvim_buf_line_count(bufnr) > 5000 then
          return
        end
        return { timeout_ms = 1200, lsp_format = "fallback" }
      end,
      notify_on_error = false,
    },
  },

  -- Панель ошибок, символов и quickfix.
  {
    "folke/trouble.nvim",
    cmd = "Trouble",
    dependencies = { "nvim-tree/nvim-web-devicons" },
    opts = {},
    keys = {
      {
        "<leader>xx",
        "<cmd>Trouble diagnostics toggle<cr>",
        desc = "Все ошибки проекта",
      },
      {
        "<leader>xX",
        "<cmd>Trouble diagnostics toggle filter.buf=0<cr>",
        desc = "Ошибки текущего буфера",
      },
      {
        "<leader>xs",
        "<cmd>Trouble symbols toggle focus=false<cr>",
        desc = "Структура файла",
      },
      {
        "<leader>xl",
        "<cmd>Trouble lsp toggle focus=false win.position=right<cr>",
        desc = "LSP-объекты",
      },
      { "<leader>xL", "<cmd>Trouble loclist toggle<cr>", desc = "Location list" },
      { "<leader>xq", "<cmd>Trouble qflist toggle<cr>", desc = "Quickfix" },
    },
  },
}
