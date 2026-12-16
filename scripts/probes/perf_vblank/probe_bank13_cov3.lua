-- Issue #52: bank-13 coverage v3. Exec breakpoints (segment 13) + read watchpoints (no segment:
-- any bank's read of the address counts, a conservative over-approximation). First hit clears.
local OUT = os.getenv("VB_OUT") or "tmp/cov.tsv"
local FRAMES = tonumber(os.getenv("VB_FRAMES") or "9000")
local MODE = os.getenv("VB_INPUT") or "none"
local LO = tonumber(os.getenv('COV_LO') or '0x6C00'); local HI = tonumber(os.getenv('COV_HI') or '0x77FF')
local touched, ids, errs, nset = {}, {}, {}, 0
local function hit(addr) return function() touched[addr] = true end end
for a = LO, HI do
  local ok1, e1 = pcall(function() return emu:setBreakpoint(hit(a), a, 13) end)
  if ok1 then nset = nset + 1 elseif #errs < 3 then errs[#errs+1] = "bp " .. tostring(e1) end
  local ok2, e2 = pcall(function() return emu:setWatchpoint(hit(a), a, C.WATCHPOINT_TYPE.READ) end)
  if ok2 then nset = nset + 1 elseif #errs < 3 then errs[#errs+1] = "wp " .. tostring(e2) end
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
  if frame == 1 or frame >= FRAMES then
    local f = assert(io.open(OUT, "w"))
    f:write(string.format("# frame=%d set=%d errs=%s\n", frame, nset, table.concat(errs, " | ")))
    for a = LO, HI do if touched[a] then f:write(string.format("%04X\n", a)) end end
    f:close()
  end
  if frame >= FRAMES then
    local d = io.open(OUT .. ".done", "w"); d:write("OK\n"); d:close()
    frame = -1
  end
end)
