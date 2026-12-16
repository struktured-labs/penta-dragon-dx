-- Stage-7 state-keyed patrol wrapper for probe_stage_speed.lua.
--
-- The stock frame/loop patrols change direction as a function of time or loop
-- count. A ROM with different renderer cadence therefore consumes a different
-- movement sequence. This wrapper changes direction only at exact world-X
-- endpoints, while observing the native $0ABB input join. During play,
-- emu:setKeys is the sole stimulus.
--
-- Equal-world mode (STAGE7_WORLD_IMAGE): at the first play-phase input join
-- both ROMs receive the same native world image (D800-D8FF scene/player
-- state, DC00-DCFF entity tables, FFD4-FFD5 frame counters) captured from the
-- stock ROM, then the RNG cursor FFD1 is set to STAGE7_WORLD_SEED. Stock and
-- DX therefore start with these sampled fields equal, NOT complete machine
-- state parity (other WRAM, audio and hardware phase remain native). Every
-- run dumps the post-injection image to OUT .. '.world.bin' so the verifier
-- can check equality of exactly those copied fields.

local base_path = assert(os.getenv("STAGE7_STATE_PATROL_BASE_PROBE"))
local file = assert(io.open(base_path, "r"))
local source = file:read("*a")
file:close()

local count
source, count = source:gsub(
  '    if phase == "sync" then\n.-\n    end\n    if phase == "play" then',
  '    if phase == "sync" then return end\n    if phase == "play" then')
assert(count == 1, "checked main-loop sync anchor changed")

source, count = source:gsub(
  '  %-%- The two stock entries publish H[^\n]*',
  function()
    return [[
  local WORLD_RANGES = {{0xD800, 0x100}, {0xDC00, 0x100}, {0xFFCB, 1}, {0xFFD4, 2}}
  local coordinate = assert(io.open(OUT .. '.coordinate.tsv', 'w'))
  coordinate:write('ordinal\tloop\tframe\tconsumed\tplanned\thalf_cycles\troom\tx\ty\tly\n')
  local consumed_count = 0
  local planned_keys = 0
  local direction = KEY_RIGHT
  local half_cycles = 0
  local world_image = nil
  local world_seed = nil
  local image_path = os.getenv('STAGE7_WORLD_IMAGE')
  if image_path and image_path ~= '' then
    local handle = assert(io.open(image_path, 'rb'))
    world_image = handle:read('*a')
    handle:close()
    assert(#world_image == 515 or #world_image == 516, 'world image size mismatch')
    -- #66: accept the complete stock dump directly, retaining its observed
    -- RNG cursor when no explicit diagnostic seed override was requested.
    world_seed = tonumber(os.getenv('STAGE7_WORLD_SEED'))
      or (#world_image == 516 and world_image:byte(516))
    world_seed = assert(world_seed, 'equal-world mode requires a captured or explicit seed')
    world_image = world_image:sub(1, 515)
    assert(world_seed >= 0 and world_seed < 100 and world_seed % 1 == 0,
      'RNG cursor seed must be an integer in [0, 100)')
  end
  local last_consumed_loop = -1
  local last_consumed_keys = -1
  -- #52 timer-aligned RNG cursor. FFD1 is the RNG cursor: random() at 0:0D5D
  -- post-increments it and the timer ISR (0:0050 -> 0:0D79) increments it on
  -- every free-running timer tick, so each draw depends on how many ticks
  -- precede it. Injecting the seed at the play join alone lets a ROM whose
  -- main loop runs a few lines earlier or later land on the other side of a
  -- tick (one cursor step apart for the whole run). The timer runs on the
  -- same free-running grid in every ROM, so the seed is (re)written at a
  -- fixed point of that grid: on entry to the first timer interrupt at or
  -- after scanline RNG_ALIGN_LY of the join frame (or any later timer
  -- interrupt if the join itself is later), i.e. before that ISR increments
  -- it. RNG_ALIGN_LY = 20 is where the stock-cycle main loop (main/original
  -- reference) reaches the join, so the reference ROMs keep exactly the
  -- cursor phase the unaligned harness gave them, and a ROM whose main loop
  -- reaches the join earlier cannot pick up a tick the reference never saw.
  -- The join still writes the seed (the equal-start world image is
  -- unchanged); no RNG draw may happen in between (asserted), and the point
  -- used is logged to <output>.rng-align.tsv.
  local RNG_ALIGN_LY = 20
  local rng_align = {join_frame = nil, join_ly = nil, done = false, draws = 0}
  local rng_hooked = emu:read8(0x0D62) == 0xF0 and emu:read8(0x0D63) == 0xD1
    and emu:read8(0x0D79) == 0xF0 and emu:read8(0x0D7A) == 0xD1
  if world_image then
    assert(rng_hooked, 'timer-aligned RNG cursor requires the native 0D5D/0D79 cursor')
    emu:setBreakpoint(function()
      if rng_align.join_frame and not rng_align.done then
        rng_align.draws = rng_align.draws + 1
      end
    end, 0x0D62)
    emu:setBreakpoint(function()
      if rng_align.done or not rng_align.join_frame then return end
      local frame = emu:currentFrame()
      if frame < rng_align.join_frame then return end
      if frame == rng_align.join_frame and emu:read8(0xFF44) < RNG_ALIGN_LY then return end
      assert(rng_align.draws == 0, 'RNG draw before the timer-aligned seed point')
      emu:write8(0xFFD1, world_seed)
      rng_align.done = true
      local log = assert(io.open(OUT .. '.rng-align.tsv', 'w'))
      log:write('join_frame\tjoin_ly\talign_frame\talign_ly\tseed\n')
      log:write(string.format('%d\t%d\t%d\t%d\t%d\n', rng_align.join_frame,
        rng_align.join_ly, emu:currentFrame(), emu:read8(0xFF44), world_seed))
      log:close()
    end, 0x0050)
  end
  emu:setBreakpoint(function()
    if phase == 'sync' then
      if world_image then
        local offset = 1
        for _, range in ipairs(WORLD_RANGES) do
          for address = range[1], range[1] + range[2] - 1 do
            if address >= 0xD000 and address < 0xE000 then
              emu.memory.wram:write8(address - 0xC000, world_image:byte(offset))
            else
              emu:write8(address, world_image:byte(offset))
            end
            offset = offset + 1
          end
        end
        assert(offset == #world_image + 1, 'world image size mismatch')
        emu:write8(0xFFD1, world_seed)
        rng_align.join_frame = emu:currentFrame()
        rng_align.join_ly = emu:read8(0xFF44)
      end
      local dump = assert(io.open(OUT .. '.world.bin', 'wb'))
      for _, range in ipairs(WORLD_RANGES) do
        for address = range[1], range[1] + range[2] - 1 do
          local value = address >= 0xD000 and address < 0xE000
            and emu.memory.wram:read8(address - 0xC000) or emu:read8(address)
          dump:write(string.char(value))
        end
      end
      dump:write(string.char(emu:read8(0xFFD1)))
      dump:close()
      phase = 'play'
      play_frames = 0
      previous_scx = emu:read8(0xFF43)
      previous_scy = emu:read8(0xFF42)
      main_loop_hits = 1
      last_main_loop_frame = 0
    end
    if phase ~= 'play' then return end
    assert(INPUT_MODE == 'loop-patrol', 'state patrol requires loop-patrol mode')
    assert(emu:read8(0x0ABB) == 0xF0 and emu:read8(0x0ABC) == 0xEB,
      'native real/demo input convergence changed')
    local w = assert(emu.memory.wram)
    local sp = read_register('SP') & 0xFFFF
    assert(sp >= 0xC000 and sp < 0xDFFE, 'unexpected input stack')
    local keys = w:read8(sp + 1 - 0xC000)
    consumed_count = consumed_count + 1
    if consumed_count == 1 then
      assert(keys == 0, 'first consumed input not neutral')
    elseif main_loop_hits == last_consumed_loop then
      -- The native $0ABB frame-parity wait can re-enter the join inside one
      -- main-loop iteration without a new $00A8 sample. Such a duplicate
      -- observes the same stacked input as the first hit, which was planned
      -- before this loop's endpoint update; the verifier requires the
      -- duplicate row to equal the first one.
      assert(keys == last_consumed_keys, string.format(
        'state patrol duplicate join mismatch at loop %d: %02X/%02X',
        main_loop_hits, keys, last_consumed_keys))
    else
      assert(keys == planned_keys, string.format(
        'state patrol input mismatch at loop %d: %02X/%02X',
        main_loop_hits, keys, planned_keys))
    end
    last_consumed_loop = main_loop_hits
    last_consumed_keys = keys

    local world_x = w:read8(0x1C00) + 256 * w:read8(0x1C01)
    local world_y = w:read8(0x1C02) + 256 * w:read8(0x1C03)
    if direction == KEY_RIGHT and world_x >= 152 then
      direction = KEY_LEFT
      half_cycles = half_cycles + 1
    elseif direction == KEY_LEFT and world_x <= 92 then
      direction = KEY_RIGHT
      half_cycles = half_cycles + 1
    end
    planned_keys = direction
    emu:setKeys(planned_keys)
    coordinate:write(string.format(
      '%d\t%d\t%d\t%02X\t%02X\t%d\t%02X\t%d\t%d\t%d\n',
      consumed_count, main_loop_hits, play_frames, keys, planned_keys,
      half_cycles, emu:read8(0xFFBD), world_x, world_y, emu:read8(0xFF44)))
    coordinate:flush()
  end, 0x0ABB)
  -- The two stock entries publish H
]]
  end)
assert(count == 1, "checked input-observer insertion anchor changed")

source, count = source:gsub(
  'emu:setKeys%(%(main_loop_hits %- 1%) %% 30 < 15 and KEY_RIGHT or KEY_LEFT%)',
  '-- state patrol plans physical input at the native $0ABB join')
assert(count == 1, "checked loop-patrol input anchor changed")

assert(load(source, "@checked-stage-probe+stage7-state-patrol"))()
