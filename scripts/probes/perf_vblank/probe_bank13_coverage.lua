-- Issue #52: bank-13 execute/read coverage (first-hit, then cleared). Writes untouched spans.
local OUT = os.getenv("VB_OUT") or "tmp/cov.tsv"
local FRAMES = tonumber(os.getenv("VB_FRAMES") or "9000")
local MODE = os.getenv("VB_INPUT") or "none"
local touched = {}
local ids = {}
local nset, nfail = 0, 0
local LO = tonumber(os.getenv('COV_LO') or '0x7600'); local HI = tonumber(os.getenv('COV_HI') or '0x77FF')
local errs = {}
for a = LO, HI do
  local addr = a
  local ok1, id1 = pcall(function()
    return emu:setBreakpoint(function() touched[addr] = true; if ids[addr] then for _, i in ipairs(ids[addr]) do pcall(function() emu:clearBreakpoint(i) end) end ids[addr] = nil end end, addr, 13)
  end)
  local ok2, id2 = pcall(function()
    return emu:setWatchpoint(function() touched[addr] = true; if ids[addr] then for _, i in ipairs(ids[addr]) do pcall(function() emu:clearBreakpoint(i) end) end ids[addr] = nil end end, addr, C.WATCHPOINT_TYPE.READ, 13)
  end)
  ids[addr] = {}
  if ok1 and id1 then table.insert(ids[addr], id1); nset = nset + 1 else nfail = nfail + 1 end
  if ok2 and id2 then table.insert(ids[addr], id2); nset = nset + 1 else nfail = nfail + 1; if #errs < 3 then errs[#errs+1] = tostring(id2) end end
  if not ok1 and #errs < 3 then errs[#errs+1] = tostring(id1) end
end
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
local frame = 0
callbacks:add("frame", function()
  if frame < 0 then return end
  frame = frame + 1
  emu:setKeys(keys_for(frame))
  if frame >= FRAMES then
    local f = assert(io.open(OUT, "w"))
    f:write(string.format("# set=%d fail=%d errs=%s\n", nset, nfail, table.concat(errs, " | ")))
    for a = LO, HI do if touched[a] then f:write(string.format("%04X\n", a)) end end
    f:close()
    local d = io.open(OUT .. ".done", "w"); d:write("OK\n"); d:close()
    frame = -1
  end
end)
