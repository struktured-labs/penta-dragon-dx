# VBlank cost follow-up (issue #52) on main 46ec5d90

Status: **analysis and tooling only. Shipping build unchanged.** Nothing
qualifies under the #52 rules yet, because every trim that saves VBlank cycles
changes attract-demo frames versus main.

## What changed since #49 in the VBlank path
- Main 46ec5d90 builds candidate 83b68f34... (stream-source v10 chain).
- In bank 13, the only byte change versus 760a2d0f (db348784...) is 0D:6F41..6F5A.
  That is the #34 joypad sampler rewrite (FF93-relative reads plus three
  LD A,(HL) of padding). #91 and #94 change bank 0/$30, not the bank-13 VBlank
  chain.
- All four #49 prototype patches (P1 0:082E, P2 0D:76EE + 0D:76A8 helper move,
  P3 0D:6EF4, P4 0D:6F82) still match their exact preimages on 83b68f34. None of
  them touches the #34 sampler.
- No-input cold boot (title -> attract) on 46ec5d90 is byte-identical to
  760a2d0f: per-frame screen hashes and VBlank costs over 9000 frames match.

## Measurements (probe_vblank_cost.lua)
Setup: cold boot, 9000 frames. Costs are emu:currentCycle units summed over
06D1 -> RETI 081D, OAM DMA (FF80..FF90) excluded, as a mean per frame for each
scene (D880).

| ROM | title 1b | attract gameplay 02 | 1c | identical frames vs main | first diff |
|---|---|---|---|---|---|
| main 83b68f34 | 6273.2 | 5254.4 | 5067.8 | - | - |
| P2 only (d4c01ff0) | 6273.2 | 5030.8 (-223.6) | 5067.8 | 6928/9000 | 6471 (attract gameplay starts 6456) |
| P1+P2+P3+P4 (fa686b6a) | 6217.4 (-55.8) | 4857.8 (-396.6) | 5011.6 (-56.2) | 3440/9000 | 34 (title) |

Earlier single-patch runs on 760a2d0f (same bytes in these regions), first
differing frame: P1 81, P3 128, P4 128.

Scripted-input game run (6000 frames, 760a2d0f): scene 02 non-OAM mean went
from 5359.3 (main) to 4950.0 (all), a 409-unit saving (about 0.29% of a
140448-unit frame). The run diverged at frame 34.

## Why nothing ships yet
- Attract-demo timing must stay byte-identical to main. Every variant that
  saves cycles shifts main-loop/LY-sensitive timing, and the shift reaches the
  attract frames:
  - P2 fires only in gameplay, so the title stays identical, but the attract
    demo diverges 15 frames after it starts.
  - P1, P3 and P4 shift the title from frame 34 on.
- The savings are also small: about 224 units/frame for P2 and about 400 for
  all four together. That is roughly 7-12% of the ~3300-unit DX-vs-stock
  VBlank gap. Under #49, the Stage-7 v3 gate could not resolve gains this size.

## Next lever (not implemented)
Demo-gate the trims so the attract path runs cycle-for-cycle what main runs:
- take the fast path only when the attract demo is not playing;
- pay for the gate check from existing dead cycles, such as the 7 NOPs at
  0D:6F85 and the INC HL/DEC HL pairs at 0D:6EF4 and 0D:6EFA, so that the demo
  path's cycle count stays exactly the same.

This needs:
1. the native demo-mode flag. The probe's HRAM candidates (FFDA, FFEB, FFEA,
   FF91, FFE4) read the same in attract and real play, so they are not it.
   DD09 at 00:00A8 is the next candidate to check.
2. a cycle-exact proof for both paths.
3. byte-identical attract frames (probe_vblank_cost.lua, idle 9000f).
4. the full deterministic suite.

The real gap (the $6E80 chain plus the bank-13 per-frame dispatch) still needs
amortizing across frames, which is a design change.

## Reproduce
    python3 scripts/probes/perf_vblank/patch_vblank_fastpaths.py <83b68f34.gb> tmp/i52/P2-46/candidate.gb --only P2
    scripts/probes/perf_vblank/run_vblank_cost.sh <rom> tmp/i52/vb/idle-X.tsv 9000 none   # waits for a quiet host, singleflight, headless
    python3 scripts/probes/perf_vblank/vblank_cost_summary.py tmp/i52/vb/idle-base46.tsv tmp/i52/vb/idle-X.tsv
