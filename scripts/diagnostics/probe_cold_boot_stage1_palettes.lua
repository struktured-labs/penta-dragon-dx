-- Cold-boot title -> GAME START -> Stage 1 route with hands-off walking.
-- Logs per-frame live CRAM (BG7, OBJ1, OBJ2) so the Python verifier can prove
-- the YAML-owned Stage-1 palettes land within a few frames of the first
-- gameplay frame and stay installed across room changes.  Never writes game
-- state; only joypad input and read-only CRAM index peeks (index restored).
local OUT = assert(os.getenv("COLD_PAL_OUT"))
local MAX_FRAMES = tonumber(os.getenv("COLD_PAL_FRAMES") or "1500")
local SHOT = os.getenv("COLD_PAL_SHOT")
local A, B, START, RIGHT, DOWN, LEFT = 0x01, 0x02, 0x08, 0x10, 0x80, 0x20
local SCHEDULE = {
  {180, 186, DOWN}, {193, 199, A}, {241, 247, A}, {291, 297, A},
  {341, 347, START}, {391, 397, A},
}
local function cram(ctrl, data, pal)
  local old = emu:read8(ctrl)
  local words = {}
  for color = 0, 3 do
    local idx = pal * 8 + color * 2
    emu:write8(ctrl, idx); local lo = emu:read8(data)
    emu:write8(ctrl, idx + 1); local hi = emu:read8(data)
    words[#words + 1] = string.format("%04X", (hi << 8) | lo)
  end
  emu:write8(ctrl, old)
  return table.concat(words, " ")
end
local log = assert(io.open(OUT, "w"))
log:write("frame\td880\tffc1\tlcdc\tbg7\tobj1\tobj2\n")
local frame, shot_taken = 0, false
callbacks:add("frame", function()
  frame = frame + 1
  local keys = 0
  for _, s in ipairs(SCHEDULE) do
    if frame >= s[1] and frame < s[2] then keys = keys | s[3] end
  end
  if frame > 450 then
    local phase = (frame // 200) % 4
    if phase == 0 or phase == 1 then keys = keys | RIGHT
    elseif phase == 2 then keys = keys | DOWN else keys = keys | LEFT end
    if (frame // 10) % 2 == 0 then keys = keys | B end
    if (frame // 30) % 4 == 0 then keys = keys | A end
  end
  emu:setKeys(keys)
  local d880, ffc1 = emu:read8(0xD880), emu:read8(0xFFC1)
  log:write(string.format("%d\t%02X\t%02X\t%02X\t%s\t%s\t%s\n", frame, d880, ffc1,
    emu:read8(0xFF40), cram(0xFF68, 0xFF69, 7), cram(0xFF6A, 0xFF6B, 1),
    cram(0xFF6A, 0xFF6B, 2)))
  if SHOT and not shot_taken and d880 == 2 and ffc1 == 1 and frame > 520 then
    emu:screenshot(SHOT); shot_taken = true
  end
  if frame >= MAX_FRAMES then log:close(); os.exit(0) end
end)
