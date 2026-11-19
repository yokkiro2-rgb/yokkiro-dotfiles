return {
  {
    "MagicDuck/grug-far.nvim",
    cmd = "GrugFar",
    keys = {
      {
        "<leader>sr",
        function()
          require("grug-far").open()
        end,
        desc = "Поиск и замена по проекту",
      },
      {
        "<leader>sw",
        function()
          require("grug-far").open({
            prefills = { search = vim.fn.expand("<cword>") },
          })
        end,
        desc = "Заменить слово под курсором",
      },
      {
        "<leader>sb",
        function()
          require("grug-far").open({
            prefills = { paths = vim.fn.expand("%") },
          })
        end,
        desc = "Поиск и замена в текущем файле",
      },
    },
    opts = {},
  },
}
