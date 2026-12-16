-- Issue #52: per-frame VBlank handler cost + screen hash, cold boot.
-- VB_OUT: tsv path; VB_FRAMES: frames; VB_INPUT: "none" (title->attract) or "game"
local OUT = os.getenv("VB_OUT") or "tmp/vb.tsv"
local FRAMES = tonumber(os.getenv("VB_FRAMES") or "9000")
local MODE = os.getenv("VB_INPUT") or "none"
local f = assert(io.open(OUT, "w"))
f:write("frame\tscene\thash\tvb_calls\tvb_total\tvb_oam\thram_da_eb_ea_91_e4\tdd09_f4\n")
local frame = 0
local vb_start, oam_start = nil, nil
local vb_calls, vb_total, vb_oam = 0, 0, 0
emu:setBreakpoint(function() vb_start = emu:currentCycle() end, 0x06D1, -1)
emu:setBreakpoint(function()
  if vb_start then
    vb_total = vb_total + (emu:currentCycle() - vb_start); vb_calls = vb_calls + 1; vb_start = nil
  end
end, 0x081D, -1)
emu:setBreakpoint(function() if vb_start then oam_start = emu:currentCycle() end end, 0xFF80, -1)
emu:setBreakpoint(function()
  if oam_start then vb_oam = vb_oam + (emu:currentCycle() - oam_start); oam_start = nil end
end, 0xFF90, -1)
local function keys_for(n)
  if MODE == "game" then
    if n >= 180 and n < 186 then return 128 end
    if (n >= 193 and n < 199) or (n >= 300 and n < 306) then return 1 end
    if n < 600 then return 0 end
    local p = (n - 600) % 480
    local k = 0
    if p < 120 then k = 16 elseif p < 200 then k = 64 elseif p < 320 then k = 32 elseif p < 400 then k = 128 end
    if (n // 8) % 3 == 0 then k = k | 1 end
    return k
  end
  return 0
end
local function hash_screen()
  local img = emu:screenshotToImage()
  local h = 2166136261
  for y = 0, 143 do
    for x = 0, 159 do
      h = ((h ~ (img:getPixel(x, y) & 0xFFFFFF)) * 16777619) & 0xFFFFFFFF
    end
  end
  return h
end
callbacks:add("frame", function()
  if frame < 0 then return end
  frame = frame + 1
  emu:setKeys(keys_for(frame))
  local svbk = emu:read8(0xFF70)
  emu:write8(0xFF70, 1)
  local scene = emu:read8(0xD880)
  local dd09 = emu:read8(0xDD09)
  emu:write8(0xFF70, svbk)
  f:write(string.format("%d\t%02x\t%08x\t%d\t%d\t%d\t%02x%02x%02x%02x%02x\t%02x%02x\n", frame, scene, hash_screen(), vb_calls, vb_total, vb_oam, emu:read8(0xFFDA), emu:read8(0xFFEB), emu:read8(0xFFEA), emu:read8(0xFF91), emu:read8(0xFFE4), dd09, emu:read8(0xFFF4)))
  vb_calls, vb_total, vb_oam = 0, 0, 0
  if frame >= FRAMES then
    f:close()
    local d = io.open(OUT .. ".done", "w"); d:write("OK\n"); d:close()
    frame = -1
  end
end)
