-- Cold-boot, no-input title and title-to-banner probe. Read-only.
local OUT = assert(os.getenv("TITLE_EXIT_OUT"))
local f = assert(io.open(OUT, "w"))
f:write("frame\tscene\thash\tnonblack\tdiff35\n")
local frame = 0
local px35 = nil
callbacks:add("frame", function()
  if frame < 0 then return end
  frame = frame + 1
  local scene = emu:read8(0xD880)
  local h, nonblack, diff35 = -1, -1, -1
  if frame == 35 or frame == 36 or (frame >= 971 and frame <= 1026) or frame == 1041 then
    local img = emu:screenshotToImage()
    h, nonblack = 2166136261, 0
    if frame == 35 then
      px35 = {}
      local idx = 1
      for y = 0, 143 do
        for x = 0, 159 do
          local c = img:getPixel(x, y) & 0xFFFFFF
          px35[idx] = c; idx = idx + 1
          if c ~= 0 then nonblack = nonblack + 1 end
          h = ((h ~ c) * 16777619) & 0xFFFFFFFF
        end
      end
    elseif frame == 36 and px35 ~= nil then
      diff35 = 0
      local idx = 1
      for y = 0, 143 do
        for x = 0, 159 do
          local c = img:getPixel(x, y) & 0xFFFFFF
          if c ~= px35[idx] then diff35 = diff35 + 1 end
          idx = idx + 1
          if c ~= 0 then nonblack = nonblack + 1 end
          h = ((h ~ c) * 16777619) & 0xFFFFFFFF
        end
      end
      px35 = nil
    else
      for y = 0, 143 do
        for x = 0, 159 do
          local c = img:getPixel(x, y) & 0xFFFFFF
          if c ~= 0 then nonblack = nonblack + 1 end
          h = ((h ~ c) * 16777619) & 0xFFFFFFFF
        end
      end
    end
  end
  f:write(string.format("%d\t%02x\t%d\t%d\t%d\n", frame, scene, h, nonblack, diff35))
  if frame >= 1041 then
    f:close()
    local d = assert(io.open(OUT .. ".done", "w")); d:write("OK\n"); d:close()
    frame = -1
    os.exit(0)
  end
end)
