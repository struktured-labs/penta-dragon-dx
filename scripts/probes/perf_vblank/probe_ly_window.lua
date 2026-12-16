-- Issue #52: LY at 0D:7464 entry and at the bank-19 helper LY read (19:6C8E), with C4 request.
local OUT = os.getenv("VB_OUT") or "tmp/ly.tsv"
local FRAMES = tonumber(os.getenv("VB_FRAMES") or "9000")
local MODE = os.getenv("VB_INPUT") or "none"
local hist = {}
local frame = 0
local t7464 = nil
local function bump(k) hist[k] = (hist[k] or 0) + 1 end
emu:setBreakpoint(function() t7464 = emu:currentCycle(); bump(string.format("7464\tLY=%d", emu:read8(0xFF44))) end, 0x7464, 13)
emu:setBreakpoint(function()
  local req = emu:read8(0xFFC4) & 0x60
  local dt = t7464 and (emu:currentCycle() - t7464) or -1
  local bucket = dt < 0 and -1 or (dt // 100) * 100
  bump(string.format("6C8E\tLY=%d\treq=%02x\tdd09=%d\tdt_bucket=%d", emu:read8(0xFF44), req, emu:read8(0xDD09), bucket))
end, 0x6C8E, 0x19)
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
callbacks:add("frame", function()
  if frame < 0 then return end
  frame = frame + 1
  emu:setKeys(keys_for(frame))
  if frame >= FRAMES then
    local f = assert(io.open(OUT, "w"))
    local keys = {}
    for k in pairs(hist) do keys[#keys + 1] = k end
    table.sort(keys)
    for _, k in ipairs(keys) do f:write(k, "\t", hist[k], "\n") end
    f:close()
    local d = io.open(OUT .. ".done", "w"); d:write("OK\n"); d:close()
    frame = -1
  end
end)
