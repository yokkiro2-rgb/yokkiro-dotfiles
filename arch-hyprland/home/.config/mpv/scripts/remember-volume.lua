local path = mp.command_native({
  "expand-path",
  "~~/saved-volume.txt",
})

-- Восстанавливаем громкость при запуске.
local file = io.open(path, "r")
if file then
  local volume = tonumber(file:read("*a"))
  file:close()
  if volume then
    mp.set_property_number("volume", volume)
  end
end

-- Запоминаем громкость при закрытии.
mp.register_event("shutdown", function()
  local file = io.open(path, "w")
  if file then
    file:write(tostring(mp.get_property_number("volume", 100)))
    file:close()
  end
end)
