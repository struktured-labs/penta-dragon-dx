-- Button-input-only STAGE 01 splash check after the real opening story.
-- Zero memory writes.
local OUT = assert(os.getenv("STAGE01_STORY_EXIT_OUT"))
local MODE = os.getenv("STAGE01_STORY_EXIT_MODE") or "cold"
local f = assert(io.open(OUT, "w"))
f:write("mode\toffset\tframe\tscene\tgreen\tyellow\tcyan\n")

local KEY_A = 0x01
local frame = 0
local saw15 = false
local splash = nil
local rows = 0

local function counts()
  local img = emu:screenshotToImage()
  local green, yellow, cyan = 0, 0, 0
  for y = 0, 143 do
    for x = 0, 159 do
      local c = img:getPixel(x, y) & 0xFFFFFF
      local r = (c >> 16) & 0xFF
      local g = (c >> 8) & 0xFF
      local b = c & 0xFF
      if g > 80 and g > r + 40 and g > b + 20 then green = green + 1 end
      if r > 180 and g > 150 and b < 80 then yellow = yellow + 1 end
      if b > 180 and g > 180 and r < 80 then cyan = cyan + 1 end
    end
  end
  return green, yellow, cyan
end

local function finish(status)
  f:close()
  local d = assert(io.open(OUT .. ".done", "w"))
  d:write(status .. "\n")
  d:close()
  os.exit(0)
end

callbacks:add("frame", function()
  frame = frame + 1
  local sc = emu:read8(0xD880)
  local keys = 0
  if MODE == "cold" and frame >= 180 and frame < 186 then
    keys = KEY_A
  end
  if MODE == "post" and frame > 8950 and sc == 0x01 and (frame % 60) < 4 then
    keys = KEY_A
  end
  if sc == 0x15 and (frame % 90) < 4 then
    keys = KEY_A
  end
  emu:setKeys(keys)
  sc = emu:read8(0xD880)
  if sc == 0x15 then saw15 = true end
  if splash == nil and saw15 and sc == 0x18 then
    splash = frame
  end
  if splash ~= nil and frame >= splash and frame <= splash + 6 then
    local green, yellow, cyan = counts()
    f:write(string.format("%s\t%d\t%d\t%02x\t%d\t%d\t%d\n", MODE, frame - splash, frame, sc, green, yellow, cyan))
    rows = rows + 1
    if frame == splash + 6 then
      finish(rows == 7 and "OK" or "SHORT")
    end
  end
  if frame > 24000 then
    finish("TIMEOUT")
  end
end)
