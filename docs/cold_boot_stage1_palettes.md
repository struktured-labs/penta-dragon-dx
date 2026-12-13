# Cold-boot Stage-1 palette gate (2026-12-07)

Question: do the merged Stage-1 palettes (YAML bronze BG7, Sara OBJ) apply in
live play, or only in some paths?  Answer (main `760a2d0f`, JP sha256
`db348784914e4470db2878724c41073cd0fe564602e6788598706a3315fdd8af`):

* From a natural cold boot (title -> GAME START -> Stage 1, input only, no WRAM
  writes) the first gameplay frame is 491; BG7 = `7FFF 7E94 19B2 3D4A` (YAML
  `RotatingSpikeTeeth`) and OBJ2 = `0000 2EBE 511F 0842` (YAML `SaraWitch`) are
  live 6 frames later (the 6 blank frames are the colorized fade-in) and never
  regress across room changes (1500 frames, 0 regressions).
* The gray BG7 `7FFF 5294 2108 0000` / lime Sara seen in the `orb-item`,
  `turbo-powerup`, `spiral-powerup`, `dragon-powerup` fixtures is a **fixture
  artifact**: the states were saved before the first palette publish (the
  screenshot embedded in each state is already gray/lime).  v9 (`01f8e0b2`) and
  v10 behave identically on them: orb/turbo/dragon republish within 10-30
  frames; `spiral-powerup` has an uninitialised DX block (DF00-DFEF) and never
  republishes, so it is not a valid palette fixture.

`scripts/diagnostics/verify_cold_boot_stage1_palettes.py --rom ROM` makes this a
repeatable gate (negative control: the v9 gold-spike ROM fails it).
