-- Issue #52 cov7: bank-aware (bank tracked through writes to $2100) coverage of bank-13 zero runs.
-- Exec bp segmented to bank 13. Unsegmented READ watchpoints; the callback receives
-- info.segment (= mapped ROM bank for $4000-$7FFF, from mGBA memory-debugger), so reads
-- are bucketed per segment. Nothing is cleared inside callbacks. Flush every 250 frames.
local OUT = os.getenv("VB_OUT") or "tmp/cov.tsv"
local FRAMES = tonumber(os.getenv("VB_FRAMES") or "9000")
local MODE = os.getenv("VB_INPUT") or "none"
local SPANS = {{0x4CE4,14},{0x5340,19},{0x5890,18},{0x58C0,18},{0x65D4,12},{0x6D4E,14},{0x6E60,11},{0x6FFC,24},{0x7027,13},{0x7039,8},{0x704A,10},{0x70E0,32},{0x7470,4},{0x74DC,9},{0x74FC,16},{0x76A8,6},{0x76BA,7},{0x7720,3},{0x78FF,33},{0x79BB,70}}
-- controls: bank-13 code / non-zero data (expect segment 13 hits), plus bytes that are zero in other banks
local CTRL = {{0x7464,4},{0x7703,4},{0x76AE,4},{0x79B0,4},{0x7A02,4},{0x4000,2}}
local exec13, rd, anyread, ids, errs, nset = {}, {}, {}, {}, {}, 0
local segseen = {}
local bank, nsw, infotypes = 1, 0, {}
local function wbank(info)
  nsw = nsw + 1
  local okn, nv = pcall(function() return info.newValue end)
  local oka, av = pcall(function() return info.address end)
  local t = type(info) .. ":new=" .. tostring(okn and nv) .. ":addr=" .. tostring(oka and av)
  infotypes["w " .. t] = (infotypes["w " .. t] or 0) + 1
  if okn and nv ~= nil then
    local v = nv % 256
    if v == 0 then v = 1 end
    bank = v
  end
end
local okw, idw = pcall(function() return emu:setWatchpoint(wbank, 0x2100, C.WATCHPOINT_TYPE.WRITE) end)
if not (okw and idw) then errs[#errs+1] = "wb " .. tostring(idw) end
local function rhit(addr)
  return function(info)
    anyread[addr] = (anyread[addr] or 0) + 1
    local s = bank
    local okv, ov = pcall(function() return info.oldValue end)
    local oks, sv = pcall(function() return info.segment end)
    local t = type(info) .. ":val=" .. tostring(okv and ov) .. ":seg=" .. tostring(oks and sv)
    infotypes["r " .. t] = (infotypes["r " .. t] or 0) + 1
    segseen[s] = (segseen[s] or 0) + 1
    rd[addr] = rd[addr] or {}
    rd[addr][s] = (rd[addr][s] or 0) + 1
  end
end
local function ehit(addr)
  return function() exec13[addr] = (exec13[addr] or 0) + 1 end
end
local all = {}
for _, s in ipairs(SPANS) do all[#all+1] = s end
for _, s in ipairs(CTRL) do all[#all+1] = s end
for _, s in ipairs(all) do
  for a = s[1], s[1] + s[2] - 1 do
    local ok1, id1 = pcall(function() return emu:setBreakpoint(ehit(a), a, 13) end)
    if ok1 and id1 then nset = nset + 1 elseif #errs < 4 then errs[#errs+1] = "bp " .. tostring(id1) end
    local ok2, id2 = pcall(function() return emu:setWatchpoint(rhit(a), a, C.WATCHPOINT_TYPE.READ) end)
    if ok2 and id2 then nset = nset + 1 elseif #errs < 4 then errs[#errs+1] = "wp " .. tostring(id2) end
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
  local ss = {}
  for s, c in pairs(segseen) do ss[#ss+1] = tostring(s) .. ":" .. c end
  table.sort(ss)
  f:write(string.format("# frame=%d set=%d errs=%s seghist=%s nsw=%d bank=%d info=%s\n", frame, nset, table.concat(errs, " | "), table.concat(ss, ","), nsw, bank, (function() local q = {} for k, v in pairs(infotypes) do q[#q+1] = k .. "=" .. v end table.sort(q) return table.concat(q, ",") end)()))
  for _, s in ipairs(all) do
    for a = s[1], s[1] + s[2] - 1 do
      if exec13[a] or rd[a] then
        local parts = {}
        if rd[a] then for sg, c in pairs(rd[a]) do parts[#parts+1] = tostring(sg) .. ":" .. c end end
        table.sort(parts)
        f:write(string.format("%04X exec13=%d reads=%s\n", a, exec13[a] or 0, table.concat(parts, ",")))
      end
    end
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
