-- Button-input-only probe for OPENING START after the attract loop returns to
-- the repeated title screen (frame > 8950, where FFC1=$01). Zero memory writes.
local OUT = assert(os.getenv("OPENING_STORY_FFC1_OUT"))
local f = assert(io.open(OUT, "w"))
f:write("art\tframe\tscene\tffc1\tdf49\tdf4a\tnz98\tunique_rgb\n")

local KEY_A = 0x01
local frame = 0
local snapped = {false, false, false}
local seen_art = {0, 0, 0}

local function count_nz98()
  local old_vbk = emu:read8(0xFF4F)
  emu:write8(0xFF4F, 1)
  local nz = 0
  for addr = 0x9800, 0x9BFF do
    if (emu:read8(addr) & 7) ~= 0 then
      nz = nz + 1
    end
  end
  emu:write8(0xFF4F, old_vbk)
  return nz
end

local function count_unique_rgb()
  local img = emu:screenshotToImage()
  local seen = {}
  local n = 0
  for y = 0, 79 do
    for x = 0, 159 do
      local c = img:getPixel(x, y) & 0xFFFFFF
      if not seen[c] then
        seen[c] = true
        n = n + 1
      end
    end
  end
  return n
end

local function finish(status)
  f:close()
  local d = assert(io.open(OUT .. ".done", "w"))
  d:write(status .. "\n")
  d:close()
  frame = -1
  os.exit(0)
end

callbacks:add("frame", function()
  if frame < 0 then return end
  frame = frame + 1
  local sc = emu:read8(0xD880)
  local keys = 0
  if frame > 8950 and sc == 0x01 and (frame % 60) < 4 then
    keys = KEY_A
  elseif sc == 0x15 and (frame % 90) < 4 then
    keys = KEY_A
  end
  emu:setKeys(keys)

  local dcf0 = emu:read8(0xDCF0)
  local dd07 = emu:read8(0xDD07)
  if sc == 0x15 and dcf0 >= 1 and dcf0 <= 3 and dd07 + 1 == dcf0 and not snapped[dcf0] then
    if seen_art[dcf0] == 0 then
      seen_art[dcf0] = frame
    elseif frame >= seen_art[dcf0] + 120 then
      local ffc1 = emu:read8(0xFFC1)
      local df49 = emu:read8(0xDF49)
      local df4a = emu:read8(0xDF4A)
      local nz98 = count_nz98()
      local uniq = count_unique_rgb()
      f:write(string.format("%d\t%d\t%02x\t%02x\t%02x\t%02x\t%d\t%d\n",
        dcf0, frame, sc, ffc1, df49, df4a, nz98, uniq))
      snapped[dcf0] = true
      if snapped[1] and snapped[2] and snapped[3] then
        finish("OK")
      end
    end
  end
  if frame >= 21000 then
    finish("TIMEOUT")
  end
end)
