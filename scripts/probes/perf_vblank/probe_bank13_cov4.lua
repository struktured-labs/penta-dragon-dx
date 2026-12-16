-- Issue #52: coverage v4 over candidate zero spans only. Exec bp (bank 13) + unsegmented read wp,
-- not cleared (clearing inside a callback crashes this build); results flushed every 250 frames.
local OUT = os.getenv("VB_OUT") or "tmp/cov.tsv"
local FRAMES = tonumber(os.getenv("VB_FRAMES") or "9000")
local MODE = os.getenv("VB_INPUT") or "none"
local SPANS = {{0x6D4E,14},{0x6FFC,24},{0x7027,13},{0x70E0,32},{0x7470,4},{0x74FC,16},{0x76A8,6},{0x76BA,7},{0x7720,3},{0x78FF,33},{0x79BB,70}}
local touched, ids, errs, nset = {}, {}, {}, 0
local function hit(addr)
  return function()
    if touched[addr] then return end
    touched[addr] = true
  end
end
for _, s in ipairs(SPANS) do
  for a = s[1], s[1] + s[2] - 1 do
    ids[a] = {}
    local ok1, id1 = pcall(function() return emu:setBreakpoint(hit(a), a, 13) end)
    if ok1 and id1 then ids[a][#ids[a]+1] = id1; nset = nset + 1 elseif #errs < 3 then errs[#errs+1] = "bp " .. tostring(id1) end
    local ok2, id2 = pcall(function() return emu:setWatchpoint(hit(a), a, C.WATCHPOINT_TYPE.READ) end)
    if ok2 and id2 then ids[a][#ids[a]+1] = id2; nset = nset + 1 elseif #errs < 3 then errs[#errs+1] = "wp " .. tostring(id2) end
  end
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
local function dump(frame)
  local f = assert(io.open(OUT, "w"))
  f:write(string.format("# frame=%d set=%d errs=%s\n", frame, nset, table.concat(errs, " | ")))
  for _, s in ipairs(SPANS) do
    for a = s[1], s[1] + s[2] - 1 do if touched[a] then f:write(string.format("%04X\n", a)) end end
  end
  f:close()
end
local frame = 0
callbacks:add("frame", function()
  if frame < 0 then return end
  frame = frame + 1
  emu:setKeys(keys_for(frame))
  if frame % 250 == 1 then dump(frame) end
  if frame >= FRAMES then
    dump(frame)
    local d = io.open(OUT .. ".done", "w"); d:write("OK\n"); d:close()
    frame = -1
  end
end)
