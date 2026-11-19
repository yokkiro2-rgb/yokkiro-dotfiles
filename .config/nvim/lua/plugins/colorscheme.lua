return {
  {
    "folke/tokyonight.nvim",
    lazy = false,
    priority = 1000,
    config = function()
      require("tokyonight").setup({
        style = "night",
        transparent = true,
        terminal_colors = true,
        dim_inactive = true,
        lualine_bold = true,
        styles = {
          comments = { italic = true },
          keywords = { italic = true },
          sidebars = "transparent",
          floats = "dark",
        },
      })
      vim.cmd.colorscheme("tokyonight")

      -- Цвета стартового экрана.
      vim.api.nvim_set_hl(0, "DashboardHeader", { fg = "#7aa2f7", bold = true })
      vim.api.nvim_set_hl(0, "DashboardCenter", { fg = "#c0caf5" })
      vim.api.nvim_set_hl(0, "DashboardShortCut", { fg = "#7dcfff", bold = true })
      vim.api.nvim_set_hl(0, "DashboardFooter", { fg = "#565f89", italic = true })
    end,
  },
}
