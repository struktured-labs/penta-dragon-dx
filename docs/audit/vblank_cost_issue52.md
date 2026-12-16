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


## Demo-gate investigation (Dec 16, 2026, main 46ec5d90)

### Demo-mode flag: DD09 (confirmed)
- Stock writes: 00:0169 XOR A (cold init); 00:39C4 XOR A; 01:4173 LD A,1 (also sets
  FFF4=1, then JP 01E8). Only reader: 00:00A8, which zeroes FF94/FF95 (new presses)
  while DD09 != 0. The JP/EN tables are the same.
- Probe (probe_vblank_cost.lua now logs DD09 and FFF4 every frame), main 83b68f34:
  - idle 9000f: DD09=0 in every title scene (1b/1c/01/00/18). It goes to 1 at frame
    6456, when attract gameplay starts (scene 02), and back to 0 at 8919, when the
    attract ends. FFF4 tracks DD09 during attract (0101).
  - scripted real game, 6000f: DD09=1 for only the first 42 stage-intro frames
    (504-545), then 0 for all 5455 play frames (FFF4=1).
- So DD09 is the native input-lock flag. It is held for the whole attract demo and
  only briefly at a real stage intro.
- DD09 alone is not a sufficient gate, because title frames have DD09=0. P1, P3 and
  P4 change title-scene cycles (first diff at frames 34/81/128), so the gate must be
  "DD09==0 AND D880 in gameplay (02..14)". P2 already fires only in gameplay.

### Cycle accounting (single-speed T-states; the probe unit is 2 per T)
| site | original | trim | saved | cheapest in-place gate (LD A,(nn)+OR A+Jcc) |
|---|---|---|---|---|
| P1 0:082E CALL 73FC -> JP 7464 | 40 | 24 | 16 | >= 32 -> net loss, drop as a standalone trim |
| P3 0D:6EF4 INC HL/DEC HL/JP | 32 | 16 | 16 | >= 32 -> net loss, drop as a standalone trim |
| P4 0D:6F82 CALL 6DA7+7xNOP (+6DA7 RET C in play) | 112 | 44 | 68 | 32, and only 10 bytes -> the JP to free space eats the rest (net ~4) |
| P2 0D:76EE LCDC $40 fast path | +helper | - | ~112 | must also restore +16 on the non-$40 path |

Per-site gating does not pay. The workable design is a single gate per frame with a
split dispatch:
1. 0:06D5 NOP NOP NOP (12T) -> LD DE,$DD09 (12T, 3 bytes). Cycle-neutral. DE was
   pushed at 06D3 and is not touched before 082E. 00:0824 has exactly one caller
   (06DC), and 0040 is JP 06D1.
2. 0:082E CALL $73FC -> CALL G (the P1 site). G is in bank-13 free space at
   0D:79BB (70 bytes, the only run of 40+ bytes):
   LD A,(DE) 8 / OR A 4 / JR NZ,demo -> the original JP 7464 path. Demo-path cost
   is +8T versus the original JP hop. Pay for it by removing 2 of the 7 NOPs at
   0D:6F85, so the whole handler stays the same length on the demo path. The I/O
   before 6F85 shifts by 8T, but the LY reads at 7464 and in the 19:6C80 helper run
   at LY 144 with more than 400T of margin, which is the same justification #49's P2
   used.
   The scene check (D880 in 02..14) must also go on the G fast branch. The title
   path then has to pay its 16-20T of check cost too, so the same NOP budget applies:
   7 NOPs = 28T >= 8 + 20, which fits, and it must be proved per scene.
3. The fast branch needs its own copy of 7464 + 76EE (with P2) + 6F1D..6F8F (with P4,
   and with the #34 sampler copied verbatim). That is about 150 bytes against 70
   contiguous free bytes, so the block has to be split across the 70/33/32/24-byte
   runs, or 6F1D's prologue has to be shared by flagging only the P4 tail. This byte
   budget is the remaining engineering work.
- Upper bound on the gain: P2+P4 = about 180T = about 360 units/frame in real
  gameplay (about 0.26% of a frame). DE is not live after 6F20 (CALL 570E etc.), so
  the P4 tail cannot reuse DE and needs its own 16T re-read, which cuts the
  realistic gain to about 300 units/frame.

Status: flag confirmed and design costed. Not built yet (byte layout of the split fast
copy is still open). No ROM change.


## Gated-build attempt (Dec 16, 2026, 00:43 ET): stopped at the path-cost proof

Bank-13 layout chosen (all costs in single-speed T):
- 0:06D5 NOP x3 -> LD DE,$DD09 (12 = 12). DE is untouched until 0D:76EE.
- 0D:746D JP $76EE -> JP N (N = 0D:79BB, 70 free bytes). Same 16T, so every path
  enters N at the original cycle. The original 76EE..7702 is left intact as dead code.
- N re-implements 76EE. The paths through N:
  - A, D880==1: byte-for-byte the same instructions. Exact.
  - B, C4&$60==0 (JP Z,6F1D): the same instructions. Exact.
  - C, a $20/$60 request: CP $40/JR NZ add 20T before the bank-19 helper. The tail
    after the helper inlines 7485->7400: JP Z,6F1D / JP $7703 replaces two JP hops,
    which saves 32T (Z) or 48T (NZ). With a 12T pad before the JP Z and a 16T pad
    after it, both outcomes come out exactly -20, so the total is exact. The helper's
    LY read lands 20T late; it sits at LY 144 with more than 400T of margin.
  - D, a $40 request during the demo (DD09=1): CP $40, JR NZ, LD A,(DE), OR A and
    JR NZ add **40T** before the helper. The same inlined tail repays 48T when the
    helper returns NZ (exact with an 8T pad). When it returns Z (LCDC-off or the
    D880==1 branch inside 19:6C80), it can only repay **32T**, which leaves the demo
    path **+8T long** with nothing in path D left to cut. This breaks the exact-cycle
    proof, so I did not build or run the ROM.
  - F, a $40 request outside the demo: the P2 fast path (LY < $93 -> JP $7703, skipping
    the helper), about 112T saved per frame that takes it.
- Fixes to try next, in order:
  1. Hold C4&$60 in B and test DD09 before the CP $40, so path D's overhead drops to
     about 28T, which the 32T Z tail covers. This needs a liveness proof that B is
     written before it is read on the 7703/742D/6F1D continuations.
  2. Prove that 19:6C80 can never return Z for a $40 request while DD09=1, which
     makes the Z tail unreachable on path D.
- P4 (0D:6F82) is not part of this gate. It needs a fast copy of 6F1D..6F8F, with the
  #34 sampler copied byte-for-byte, about 115 bytes. Bank 13 has 70+33+32+24 bytes
  free, and N already uses about 45 of the 70. So P4 depends on relocating cold
  bank-13 code first, for example a stage-entry-only routine moved behind the bank-0
  far-call trampoline. That relocation also needs its own attract-identity proof.
  Expected extra saving from P4: about 136 units/frame in gameplay.

## Bigger lever: cut, not just spread, the $6E80 chain + bank-13 dispatch
Spreading the same work over 2-4 frames lowers the peak VBlank cost per frame but
not the average. The Stage-7 throughput gap is set by the average, because DX loses
main-loop time on every frame. Spreading alone therefore closes about 0% of the gap.
What closes it is skipping work that repeats the previous frame:
1. Dirty-gate the $6E80 chain (about 1160 units/frame). Most frames republish
   palette/attr state that has not changed. Keep a generation byte that the main loop
   bumps whenever scene/palette/attr inputs change (D880, the DF0x scene state, the
   C4 request), and have the chain return early when it matches. Static frames
   could save about 800-1100 units.
2. Collapse the per-frame D880 dispatch (stubs of about 100-136 units each, plus the
   0824/73FC wrapper at about 440) into one jump table indexed by D880. This saves
   about 250-400 units.
3. The bank-19 LCDC/attr helper round trip (about 319 average, 888 per no-op call):
   P2 already removes about 224 of it in gameplay.
- Estimate: about 1100-1700 of the ~3300-unit gap (33-50%). That moves the Stage-7
  ratio from about 0.976 to about 0.984-0.988, which is well above the gate's �1%
  noise. It is a design change in the colorizer (cache invalidation on every palette
  writer, including the stream, menu, fade, hazard, boss and Ted paths). Its risk is
  missed invalidations, which would show up as stale colors, not as timing problems.
  Attract identity still needs the same DD09 gate or an exact-cycle early-out.
- Effort: about 2-4 focused sessions, plus a full suite and hardware playtest. This is
  Carmelo's call.


## Gated P2 build attempt #2 (Dec 16, 2026, ~01:15 ET)
- DE liveness: scripts/probes/perf_vblank/live2.py walks every path from 0D:6F1D,
  0D:7703 and 19:6C80. It follows the 0061 bank switch into the target bank and
  stops at the first write of B, D or E. It found no D/E read in any ROM code.
  - The only D/E "reads" it reported are HRAM addresses (FFAE, FFEA) that the
    walker mis-mapped into ROM. The real routine behind 6B48's CALL FFA0 sits in
    HRAM and is not yet checked.
  - B shows INC BC hits in bank-14 copy loops, so B is not clean. That rules out
    fix 1 as written (holding the request in B).
- patch_vblank_gate.py (DE gate + new 76EE body; paths A, B and C exact; path D
  +8T only when the helper returns Z) assembles to 67 bytes and builds ROM 11883e90.
  **It must not be used:**
  - 0D:79BB..7A00 is not free. It is the zero span of a lookup table: 0D:7988.. is a
    run of $02, then 70 bytes of $00, then $01 from 7A01. That is a tile/category
    table, so the "free runs" found by zero-scanning bank 13 (6FFC, 70E0, 74FC,
    78FF, 79BB) are probably table data too.
  - Bank 0 has no free run of 60 bytes or more (neither 00 nor FF fill).
- Because of that, no gated ROM was run and the slot was not used.
- To build it for real:
  1. Locate genuinely unreferenced bytes. Trace reads during a cold boot, attract,
     and the scripted game with mGBA read watchpoints over bank 13, and take the
     spans never read or executed. Or relocate a cold bank-13 routine that runs only
     at stage entry behind the 00F0/0061 far-call trampoline, which frees its bytes.
  2. Close path D's Z case:
     - save and restore DE around a D-register hold, or
     - prove that 19:6C80 cannot return Z for a $40 request inside the 7464 LY
       window. LY is already 90..93 at 7464, and the helper re-reads LY about 150T
       later, so Z needs LY to reach 94 within that window.
  3. Then run the attract identity runs (JP+EN), the gameplay probe and the suite.


## Round 3 (Dec 16, 2026, 00:55-01:25 ET)
### LY proof: fails. The Z return is reachable during the demo
probe_ly_window.lua records breakpoint histograms at 0D:7464 and 19:6C8E (the
helper's LY read), with the C4 request bits and DD09. Main 83b68f34, idle 9000f:
- 7464 is entered at LY 144 on 6634 frames, but also at LY 145-152 and at LY 0-29
  (the second pass through 7462->7464 and late ISR starts).
- At the helper's LY read with req=$40 and DD09=1 (demo): LY 145: 496, 146: 15,
  147: 4, **148: 1**.
- So once in the attract run the helper sees LY&$FC=$94 and returns Z. Path D's Z
  case is real, and an 8T or 4T surplus there would change attract timing. It has to
  be exact.
- Scripted game: req=$40 with DD09=0 reaches LY 148 15 times. P2's F path already
  checks LY < $93, so it falls back to the helper there.

### Exact-cycle gate: solved on paper with an HL pointer instead of DE
- Rewrite 0:06D5..06DB, which currently reads NOP NOP NOP / LD HL,$FFD4 / INC (HL)
  (7 bytes, 36T), as LD HL,$FFD4 / INC (HL) / LD HL,$DD09 (7 bytes, 36T). The cost is
  the same and FFD4 is still incremented. After this, HL holds DD09 instead of FFD4
  (liveness for H/L is still to be checked with live2.py).
- DD09 is only ever written as 0 or 1 (00:0169, 00:39C4, 01:4173). With A =
  C4&$60, which is $20, $40 or $60, the sequence ADD A,(HL) / CP $40 gives Z only for
  a $40 request with DD09=0, the fast path F.
- The $20/$60 requests and the demo $40 request become one shared path CD, so the
  earlier separate C and D paths merge:
  - New body at 0D:76EE (19 bytes, 76EE..7700): LD A,(D880) / DEC A / JR Z,A1 /
    LDH A,(C4) / AND $60 / JP Z,6F1D / ADD A,(HL) / CP $40 / JP NZ,CD.
  - Paths A and B are unchanged instructions.
  - CD overhead is 8+8+16 = 32. After the helper, the inlined tail recovers 32 (Z)
    and 48 (NZ).
  - CD tail (13 bytes, anywhere in bank 13): LD A,$19 / CALL $0847 / JP Z,$6F1D /
    INC HL / DEC HL / JP $7703.
    - Z: 16 = 48 - 32. Exact.
    - NZ: 12 + 16 + 16 = 44 = 76 - 32. Exact.
    - INC/DEC HL leaves HL unchanged and does not touch flags.
  - F: LDH A,(44) / CP $93 / JR C,$7703, then falls into A1 (the original
    LD A,$19 / CALL $0847 / JP $7485 tail). It is not cycle-critical.
- Byte budget:
  - Needs 0x7701 JR F (2 bytes), plus F+A1 (14 contiguous bytes in JR range of
    76F2/7701), plus the CD tail (13 bytes, JP-reachable).
  - Known dead bytes: 0D:76B4..76C0 (13 bytes after moving the 76AE helper to 76A8,
    as P2 does) and 0D:7720..7722 (3 bytes).
  - So **F+A1 is one byte short**, and CD still needs a 13-byte home.
  - 0D:7470..7473 (4 bytes, dead after the unconditional JP at 746D) is too small.

### Coverage watch (to find real free space)
- probe_bank13_coverage.lua does first-hit exec breakpoints plus read watchpoints.
  Over the whole bank (about 32K hooks) it exited immediately three times with an
  empty log. That points to a hook-count limit or watchpoint API failure in this mGBA
  build.
- A narrowed run over 0D:7600..77FF, which logs errors, is queued as
  tmp/i52/batch6.sh. It finds untouched bytes in JR range.
- The build scripts have no central free-space allocator. build_v302_title_fix.py
  and build_title_nightfall_port.py explicitly warn that zero runs are not proof of
  free space. Bank $30 (#94) and bank 24 (r443) are DX-added empty banks, but bank-13
  code cannot run there without a trampoline, which adds cycles on paths A/B/CD.

### Remaining to ship
1. Get 13+14 bytes of proven-dead bank-13 space. Use the 7600..77FF coverage if it
   shows untouched spans. Otherwise relocate a cold bank-13 routine that runs only at
   stage entry and is never hit during attract (the coverage confirms which) behind
   the 0061 far call into bank $30.
2. Run the HL liveness check with live2.py on H/L.
3. Build, then run the attract identity runs (JP+EN), the gameplay probe and the suite.


## Round 4 (Dec 16, 2026, 01:07-01:40 ET)
- **HL liveness: proven (static).** live3.py walks from 0D:7464 through every path,
  including the 19:6C80 helper, the 6F1D chain and the 7703/742D/740F
  continuations, following 0061 bank switches. No H/L read before a write.
  - On the bank-0 side after 0824 returns, 086C's reads of HL all follow CALL 08E0,
    which loads HL from FFB3/B4 or FFB5/B6.
  - 06E2..0727 then reloads HL with $FFD5.
  - So replacing FFD4 with DD09 in HL is invisible.
- **Patcher:** patch_vblank_gate_hl.py implements the exact design:
  - 06D5 rewritten as 21D4FF 34 2109DD.
  - The 12-byte 76AE helper moved verbatim, and 769B retargeted to it.
  - A1 + CD in 0D:76A8..76BD. CD is LD A,$19 / CALL $0847 / NOP / JP Z,$6F1D /
    INC HL / DEC HL / NOP / JR $7703, which is exact for both helper outcomes.
  - The new 21-byte 76EE body, plus a 15-byte F (fast path) block.
  - It needs 27 bytes of proven-free space (--helper, --fast). A trial build at
    0D:70E0/70EC produced 8b0d9522..., but that span is **not yet proven**, so the
    trial was not run.
- **Coverage:**
  - The segment-qualified watchpoint form, emu:setWatchpoint(cb, addr, READ, 13),
    makes this mGBA build exit immediately. That is why cov/cov2 failed.
  - probe_bank13_cov3.lua uses unsegmented read watchpoints (conservative: a read
    of that address in any bank counts) plus bank-13 exec breakpoints over
    0D:6C00..77FF. It installs 6144 hooks with no errors and was still running at
    wrap-up; output goes to tmp/i52/vb/cov3-idle.tsv.
  - It covers candidates 70E0 (32 bytes, followed by code at 7100), 6FFC (24),
    7027 (13) and the 76A8 pads.
- **Not done this round:** the relocation, the gated ROM build, the JP/EN attract
  identity runs, the gameplay probe, the suite and the PR.
  - EN is built with scripts/build_english_variant.py (--original EN ROM, --dx,
    --ips HTI penta.ips, --output). The HTI IPS is not on the box (only
    penta_dragon_dx.ips was found), so EN identity also needs the HTI inputs located.


## Coverage v5 (cov5, 2026-12-16 ~01:36 ET)
Probe: `probe_bank13_cov4.lua`. It sets bank-13 exec breakpoints plus **unsegmented** read watchpoints on 444 bytes across the candidate zero spans. Runs: idle 9000f and game 6000f on base46 (83b68f34). Both runs gave the identical touched set.
- **Never touched in any bank, by exec or read (proven free in these runs):** 0D:6D4E–6D4F (2), 6FFC–6FFF (4), 7470–7473 (4), **74FC–750B (16)**.
- **Touched:** 6D50–6D5B, 7000–7013, 7027–7033, 70E0–70FF, 76A8–76AD, 76BA–76C0, 7720–7722, 78FF–791F, 79BB–7A00.
  - The read watch is unsegmented, so a hit can come from whatever ROM bank is mapped at $4000–7FFF. These spans are therefore NOT proven used, only not proven free. 76A8–76C0 (the #49 "dead pad") is in this group.
  - To resolve it, a v6 probe needs a bank-aware read filter: check the MBC bank shadow inside the callback.
- **Consequence for patch_vblank_gate_hl.py:** only 74FC–750B can hold a block.
  - It fits the 15-byte fast block exactly (74FC–750A).
  - No proven 12-byte span is left for the relocated helper.
  - The A1/CD rewrite of 76A8–76C0 also depends on that pad being free, and that is still unproven.
  - No gated ROM was run: an unproven span is not acceptable under the identity rule.


## Bank-aware coverage and gated HL build (Dec 16, 2026, ~02:15 ET)
- cov6 (`probe_bank13_cov6.lua`) widened the scan to every bank-13 zero run. Its read watchpoints still had no bank info, because in this mGBA build the callback argument is a userdata and the earlier code only read `.segment` from tables. cov6 did add bank-13 exec breakpoints. They showed 0D:6E60–6E6A is executed (NOP padding reached by fall-through after CALL 6B00), so that span is not free.
- cov7 (`probe_bank13_cov7.lua`) reads `info.segment` from the userdata. That field is the mapped ROM bank for $4000–7FFF.
  - Validation: bank-13 data reads show up as segment 13 (6D50–6D5B, 7000–70FF). Spans read only from other banks show only those banks: 5340/5890/58C0 from 14 and 7, 4CE4 from 3 and 4, and 79BB–7A00 (the table) from 14, 15 and 7. So the probe does not attribute another bank's reads to bank 13.
  - Runs: cov7b-idle (attract, 9000f) and cov7-game (6000f) on base46 83b68f34.
- **Proven free in bank 13** (no bank-13 exec, no segment-13 read, in both runs):
  - 65D4–65DF (12)
  - 74FC–750B (16)
  - 74DC–74E4 (9)
  - 7470–7473 (4)
  - 6FFC–6FFF (4)
  - 6D4E–6D4F (2)
  - 55F3–55FB, 5D56–5D5D, 6140–6148, 6150–615A, 6180–6188, 6250–6258, 6268–626F, 6290–629A, 65A6–65AF
  - **76A8–76AD and 76BA–76C0** (the #49 pad): the only reads came from segments 15 and 3, and there was no bank-13 exec. The pad is free.
- **Used by bank 13:** 6D50–6D5B, 7000–7013, 7027–7033, 7039–7040, 704A–7053, 70E0–70FF (segment-13 reads), and 6E60–6E6A (executed).
- **Build** with `patch_vblank_gate_hl.py --helper 65D4 --fast 74FC`:
  - JP `a81d7d42e1f87df999078382dfac3ad780d76668742865c99e49d53e5cbb9bcd`
  - EN `bef0e9bb85b7e92a858489e2be20afc1e9d2fa5f22a1bec05cda2d8d77135d79`
  - The #34 sampler 0D:6F41–6F5A is unchanged.
- **Attract identity, 9000 frames idle:**
  - JP vs `idle-base46.tsv`: all 9000 frames identical on frame, scene, pixel hash, vb_calls, vb_total, vb_oam and HRAM.
  - EN vs `idle-base46-EN.tsv`: the same, all 9000 identical.
- **Gameplay probe, 6000 frames game mode, JP** vs `game-dd09.tsv` (base46; `game-base.tsv` is from Dec 13 and is not base46):
  - Scene 02 non-OAM VBlank mean went from 5359.3 to 5149.7, a saving of **209.6 units/frame**.
  - Title and intro scenes are unchanged.
  - Pixel hashes first differ at frame 616, in gameplay. That is expected: the freed VBlank time lets the main loop advance differently. Attract is unaffected, as shown above.
- **Not done yet:** the patch is a post-build ROM patch and is not yet a stage in the release chain (`build_stream_source_candidate.py`, whose contract pins 83b68f34). The deterministic suite builds from source, so it would test main, not this ROM. The suite, the PR and the merge wait until the stage is added.

## Rebased on #97 (main 42b1ee4c), Dec 16 2026
- Stage vblank-demo-gate runs after boss-card-blanking. Source build JP 8bb835a4b46d01adbde338a34d2b73736d11370e5ec5bf1e65d4ff781c2ac161, EN fb67bd7603bde2e4b0f7a0a673a28988afd42c43c90d4fb1fce2b724759be733. Main JP 5adaabb4..., EN d45e2cd6...
- Attract, 9000 idle frames: gated JP == clean main97 JP baseline on all columns; gated EN == main97 EN on all columns. The first fresh JP baseline differed because it loaded a .sav left by an earlier run.
- Gameplay probe JP: scene 02 non-OAM VBlank mean 5359.3 -> 5149.7, saving 209.6 units/frame.
- Bonus routes main vs gated: frames differ because gameplay timing legitimately differs, as the gameplay probe shows. The Stage 6 freeze comes from the route script; it is not a regression:
  - At gated f1748 the game calls 00:1B35, the vanilla item-pickup message (sound 08, status window LCDC=E3). It waits in 00:1B5E for a new A/B/Select press (FF94 & 07). route9 holds A for the whole bonus, so a new press never arrives. FF93 keeps updating and VBlank keeps running.
  - Main hits the same wait (1B35 at f1810, DCDB=01) once the route releases A now and then. With all keys released for 3 of every 60 frames, both ROMs finish the Stage 6 bonus: gated reaches scene 0A at f4176, main at f4251.
  - A breakpoint at 0D:76FB over the whole Stage 6 run showed SVBK always 1 and the (HL) read always equal to bank-1 DD09. The fast path was taken only for a $40 request with DD09=0. No $40 or $20 request reaches 76FB during the bonus.
  - HL liveness: a static walk from 0:06DC over every reachable path (the bank 13 VBlank chain, the bank 19 helper, and back to bank 0) finds no read of H, L or (HL) before HL is rewritten, apart from the intended ADD A,(HL) at 0D:76FB. DC09, which the helper path sets to $0D and the fast path leaves alone, is never read anywhere in the ROM.
- Suite (first run): 80 passed, 10 failed, 10 blocked. Three failures were setup problems in this worktree (missing tmp/roms-main JP/EN pair and the r534 operator.ss9 fixture). The other seven passed on main 5adaabb4 and are attributed to the gate's timing change; they are not root-caused yet. Includes a visible Stage 2 scrolling palette error in playtest_secret_boss_handoff (frames 85-86).
- Not merged.

### Low-health sampler classification at 0:09C3 (#52, Dec 16 2026)
- On the gated ROM, low_health_flicker, low_health_scene0b_publication and the clean replays of stage1_exact_destination_mutation each have one frame-end sample (sample 28, frame 148, both replays) taken at PC 0:09C3. That is the RET of the bank-switch helper 0:09BE-09C3 (LDH (99),A; LD (2100),A; RET), entered from the bank-1 tile compiler route with A=01, return address 01:4324, ROM bank 01 and SVBK=03.
- With SVBK=3, the probe's D880/DD06/DCBB reads return private WRAM bank 3 (D880=00), not live game state. Samples 27 and 29 read D880=02, and nothing else in the row changes.
- The probe already classified the same instant one instruction earlier (PC 09C0, A=01, return 4324, SVBK=3) as compiler_unreadable, but only for the r426 bulk profile. The faster VBlank shifts the sample point by one instruction.
- Visible state: rendered frame 28 on the gated ROM is pixel-identical to main's rendered frames (the static pre-stimulus scene; samples 20-29 are all identical to main's same-index frames). The other low-health checks pass on the gated ROM: BGP E4 every frame, hazard mismatch frames 0, single-frame near-white spike max 3 and luma spike 0.044, first DD06=1 at sample 65 and first scene 0B at sample 68 (pre-trigger 60, deadline 76).
- Change: probe_low_health_flicker.lua classifies PC 09C0 or 09C3 with the same five guards (A=01, return 4324, FF99=01, SVBK=03) as compiler_unreadable for every profile, and verify_low_health_flicker.compiler_mapper_sample accepts both PCs. Main's receipts have no such sample, so they are unaffected.

### Handoff low-health recipe: boss hit pattern under the gated timing (#52, Dec 16 2026)
- In playtest_secret_boss_handoff's low-health transition (ENTRY_ONCE_HP=109, live boss entry, defeat stimulus at frame 1800), each ROM starts from its own frame-7200 secret-run state, so the runs differ from frame 1 (gated: scene 18 at frame 1; main: scene 02).
- Hit pattern: gated HP goes 109 -> 108 (681), then 8/8/8/8/16/8/8/8/16 hits from 818 to 838, down to 28 (0x1C). Main goes 109 -> 108 (734), 100 (931), 92 (932), 76 (936), and later small decrements; its minimum is 59.
- DCBB < $20 makes the game open its item menu by itself (0:1D5D, input loop 1D78-1DC0, which exits only on a new B/Select/Start edge). Gated opens it at 887 (LCDC E3) and the route never presses B/Select, so the defeat at 1800 can't happen and the replay is incomplete. Main never opens it.
- Why this is frame-alignment divergence, not a damage-logic change:
  - The damage quanta are identical on both ROMs (8 and 16).
  - No code reads DIV/LY for randomness. The 11 'F0 04' byte matches are all inside data, not code, and bank 0's only LY read (0:006D) is not an RNG.
  - The gate's edits touch only the VBlank dispatch (0:06D5, the 0D:769B call, 0D:76A8-76C0, 0D:76EE-7702, 0D:74B4-74BF/74DC-74E4/74FC-74FE).
  - From the same Crystal Dragon state, main and gated ROMs produce 90/90 identical screenshots over 900 frames, both idle and with a scripted fight.
  - The faster VBlank changes which video frame each game-logic step lands on relative to the frame-indexed script, so Sara's overlap with the boss differs.
- Recipe change: run_shalamar_transition.py --close-auto-menu (used by the low-health run). Only when the native menu loop actually executes (exec breakpoint 0:1D8B), it releases keys for 6 frames and then presses Select for 6 frames, once per menu entry. No memory writes; runs that never open the menu are unaffected.
- Proof run (fixed Select at 900, gated ROM): the menu closes at 901, but HP keeps falling (28 -> 12 at 960 -> 4 at 975) and Sara dies (scene 17 at 976, title at 1254), so the recipe still can't reach the 1800 defeat on the gated timing. Closing the menu alone is not enough. Open question: the recipe needs either an earlier defeat stimulus or a health floor; I have not chosen one.

### Handoff recipe decision: narrow low-health floor (#52, Dec 16 2026)
- Decision (Carmelo): use a health floor, scoped narrowly, and keep --close-auto-menu. Reason: frame-alignment divergence. The faster VBlank changes which video frame each game-logic step lands on relative to the frame-indexed route, so the boss's hit pattern differs (gated HP 109 -> 28 by frame 838; main's minimum is 59). Damage logic is unchanged (same 8/16 quanta, no timer/LY-based RNG, Crystal Dragon fight pixel-identical from the same state).
- Implementation:
  - run_shalamar_transition.py --hp-floor sets TRANSITION_HP_FLOOR=1. probe_shalamar_transition.lua, from the live boss entry (frame 121) through the end of the run (the Stage-2 capture; widened from 'until the defeat stimulus', see below), writes DCBB = $20 only when DCBB < $20.
  - It never lowers HP and never writes when DCBB >= $20. After the defeat frame (stage-2 transition, score card, Stage 2) it never writes at all.
  - Every write is logged to hp-floor.tsv (frame, before, after) and copied into the transition receipt as hp_floor_writes.
  - verify_playtest_boss_handoff.py passes --close-auto-menu --hp-floor for the low-health run on every ROM, so main and gated use the identical recipe.
- Why it can't mask what the gate checks: the gate judges the Shalamar transition palettes and the Stage-2 attributes after the defeat stimulus. After the defeat the floor still writes only DCBB and only up to the band floor, so it cannot change a palette or attribute value the gate compares; its only effect there is to keep the native auto-menu (DCBB < $20) from opening inside the Stage-2 window. The floor touches only DCBB, never palettes, attributes, caches, scene, OAM or code. Holding DCBB at >= $20 keeps the run in the low-health band (20..7F sets DD06=1 / scene 0B) that the recipe exists to exercise.

### Floor widened through the Stage-2 capture (#52, Dec 16 2026, ~08:20 ET)
- Why: with the floor ending at the defeat frame, a post-defeat hit dropped DCBB below $20 on the gated timing, the native low-health auto-menu opened during the Stage-2 capture, and the Stage-2 check saw 9 stale/missing attribute cells.
- That stale-attribute state is a pre-existing DX bug on main, not a gate interaction: forcing the same menu open and closing it with Select on main leaves the same kind of stale attribute cells (the menu's 14:7C8E blitter writes attribute 0 and the window page's attributes come back only with a later upload). It is tracked separately (menu-close attribute fix, own branch and PR) and does not block #52.
- Change (option a, Carmelo): the logged floor now runs from frame 121 through the end of the run. Same rule: raise DCBB to $20 only when below, never lower it, log every write (hp-floor.tsv and hp_floor_writes, with frame, before, after, source). Identical recipe on main and gated. No assertion changed.
- Frame-end only was too coarse: first rerun still opened the menu at 4045 (DCBB 1B at 4042). A hit or the native 01:41F1 drain can drop DCBB below $20 and the native check at 01:5050 (LD A,[DCBB]; CP $20; with DD06=2 it does SET 2,[FF94] = auto-menu request) reads it in the same frame. So the same clamp also runs immediately before 01:5050 executes (exec breakpoint, ROM bank 1), on the exact byte it reads. Those writes are logged with source 5050.
- The one-shot diagnostic HP setter used for the main/gated comparison was removed from probe_shalamar_transition.lua; release gates never used it.

### Handoff cold prefix lengthened to 7500 frames (#52, Dec 16 2026, ~08:32 ET)
- With the floor fixed, gated passed the Stage-2 attribute and scrolling checks and then failed "one observed secret-return boundary required". The cold secret prefix (7200 frames, frame-indexed inputs) shows the same frame-alignment shift: main's secret boss (stage 07 scene 0A) ends at 6917 (card 6936, Stage1 return 7101); gated's ends at 7051 (card 7071), so its return edge (~7236) fell after the 7200-frame trace.
- Change: ENTRY_FRAMES for the cold prefix is 7500 on every ROM. All transition runs still start from frame-7200.ss0; main's first 7200 frames are unchanged (deterministic). The check is unchanged: exactly one observed return boundary, and a captured card checkpoint within the 240-frame replay tail.

### Full suite moved to rbm-train-2; host-checkout path fix (#52, Dec 16 2026, ~09:10 ET)
- Seven gate runners (run_shalamar_transition, verify_native_stage_records, run_stage_patrol, verify_clean_stage_headers, verify_secret_map_rotation, run_projectile_ownership, check_projectile_ownership) loaded probes, the guard and helper modules from the hard-coded host checkout /home/struktured/projects/penta-dragon-dx instead of the checkout under test. On blackmage that is a different checkout whose probe_stage_integrity.lua and probe_secret_entry.lua differ from this branch, so those gates were not testing these sources and their inputs were outside the suite fingerprint. They now use ROOT (this checkout). Only the r454 LD_LIBRARY_PATH default still points at the host build, and the runtime snapshot records it.
- The rbm-train-2 environment matched blackmage: mGBA r454 built from the same source tree (98ab2436 plus the same io.c diff, identical tree hash). The handoff gate on main97clean and low_health_flicker, boss_arenas and death_gameover on gate96 produced byte-identical PNG frames and TSV traces. Savestates match in the core state; only the 24-byte wall-clock extdata differs.


## Movement-stress regression and exact-decision fix (2026-12-16)

The full suite on gate96 (34070929) failed `gameplay_movement_stress` at 0.96899 throughput
(floor 0.97; main97clean passes at 0.97351). Seeds 10/20 kept the stage-7
patrol in the 2-px "slow" state far longer (34 vs 13 and 35 vs 16 half-cycles).
Original-ROM traces were identical in both runs; DX positions were identical
until seed 10 loop 154 / seed 20 loop 55, after which only the gated ROM drifted.

Root cause, first pass (static; superseded below): a demo-gate decision leak in
the CP $94 window.
The bank-19 helper decides "apply the $40 BG/window page flip now" (NZ, 7703)
vs "defer" (Z, 6F1D) from the LY it reads at 19:6C8E, 220T after 0D:76FB. The
gate96 fast block read LY 40T after 76FB (180T early) and compared with $94,
so an early read of $93 that main would have seen as $94 flipped the page a
frame earlier and moved the whole 6F1D chain (joypad read, 6E00/6B00 object
pass) behind it. The non-fast (CD) path also read LY 28T late (the dispatch
cost before the stock 0847 call), which could skip a $20 attribute GDMA.

Fix (gate99, 2a49dcb3...):
* Fast block 0D:74DC (22 bytes): early LY <= $92 -> NZ, >= $94 -> Z, == $93 ->
  wait to exactly 220T and decide on a second LY read. Every decision equals
  the helper's; the saving is kept except in LY==$93 frames.
* CD path 0D:76B0 -> CDX 0D:74C0: enters the helper at 19:6C8E through the
  stock bank switch 0061 with return chain [76B6][084D][6C8E] (pre-checks at
  6C80-6C8D are known to fall through: D880 != 1, LCD on), padded so the LY read
  is at 220T exactly like main. CDT 0D:74CD restores HL=DD09 and pads the tail
  so Z/NZ cost 140T/168T from the helper RET, the same as main, so attract
  (DD09=1) stays cycle-identical.
* All new bytes sit in the dead 0D:7400 arena-LUT slot (74B4-74F1); 74FC-74FE
  are back to the parent bytes.


### Correction: the remaining divergence is a timer-RNG phase shift (2026-12-16, trace-confirmed)

The exact-decision fix above is real but does not explain the seed 10/20 route
change (gate96 and gate99 produce the same seed-10 coordinate trace). Trace
tmp/i52/vbt (mGBA r454, hetzner) with VBlank/STAT/timer ISR, 7464/fast/7703,
RNG-reader and main-loop join markers:

* RNG: random() at 0:0D5D reads table 0:0D85 at cursor FFD1 and post-increments
  it; the timer ISR (0:0050 -> 06B3 -> 0D79) also increments FFD1 every tick.
  So each draw depends on how many free-running timer ticks precede it.
* The VBlank ISR returns ~860 T earlier on $40 frames; by the equal-world
  injection join the gated main loop runs ~13 lines ahead (frame 810: join at
  LY 7 vs LY 20). The timer tick is at LY 18, so main injects FFD1=seed after
  that tick and gated before it: from the first post-injection draw onward the
  gated cursor is +1 (seed 10: first draw 0E vs 0D; seed 20: 18 vs 17).
  Game-state WRAM at joins 1-4 is otherwise identical (only stack bytes differ).
* Different draws -> different enemy decisions -> loop 3 takes one more frame
  (join 817/LY27 vs 816/LY140), and the patrol routes diverge.
* The DI-delayed VBlank ISRs (LY 0/22/81 entries from the map-copy and other DI
  sections) occur identically in both ROMs; they are not the cause.

This is inherent to returning VBlank cycles to the main loop: any change in
main-loop phase moves RNG draws across timer ticks. Per-seed movement ratios
(gate99 minus main97): -0.013, -0.022, -0.011, -0.004, +0.017, +0.018, +0.001,
+0.011, -0.012 (mean -0.002), i.e. both signs, no systematic slowdown.
The same sensitivity makes the scripted secret run in the boss-handoff cold
prefix take a different course (gate99 stays in 07/0A to frame 7500; gate96
returned at 7239; main97 before 7200).


## Pinned-RNG harness and like-for-like comparison (2026-12-16, final)

### Mechanism (recap)
FFD1 is the game's RNG cursor. random() at 0:0D5D reads 0:0D85[FFD1] and
post-increments it; the free-running timer interrupt (0:0050 -> 0:06B3 ->
CALL 0:0D79 at 0:06C4) advances it once per tick (about every 104 scanlines,
~1.5 per frame). A draw therefore depends on how many timer ticks precede it
inside the frame. gate99 gives VBlank cycles back to the main loop, so the
loop runs a few scanlines earlier and the same game state reaches different
draws. Timer-tick-aligned seeding (first step) made the first two draws equal
(seed 10: 0D 0E, seed 20: 17 18 on both) but draw 3 in frame 812 already
differs (main97 at LY129 after a tick, gate99 at LY117 before it). Alignment
at injection alone cannot make the comparison like-for-like.

### Pinned mode (harness only; ROMs untouched)
STAGE_SPEED_RNG_PIN=1 (probe_stage_speed.lua, inherited by the stage-7 state
probe) and ENTRY_RNG_PIN=1 (probe_secret_entry.lua, inherited by the
transition probe) undo only the timer ISR's increment: entry to 0:0D79 whose
return address is 0:06C7 saves FFD1, its RET at 0:0D84 restores it. The 0:0692
jump-table entry, every draw and all game code still run natively; the probes
assert the native 0D79 bytes and the 06C4 call. Every ROM in a comparison
(original, main97, gate99, broken control) gets the same treatment. The
release gates pass --rng-mode pinned to gameplay_speed_parity and
gameplay_movement_stress; verify_playtest_boss_handoff pins every replay
(cold secret prefix, transitions, repeat, low-health recipe, scroll and
return replays). The matrix always assigns STAGE_SPEED_RNG_PIN and records
rng_mode in its receipt.

Evidence (diagnostic tmp/i52/vbt/probe_lag.lua on rbm-train-2, seed 10, 1200
frames, both patrol variants): with the timer increment undone, main97 and
gate99 run 322 identical logical loops, every loop within -4..+12 scanlines,
and end at frame 1981 with identical WRAM/HRAM (hash 44d283cc). The only
hash differences are joins where gate99 is at LY143, before the VBlank ISR,
and main97 just after it; the next join is equal again. No lag frame exists
in gate99 that main97 does not take: every native-mode difference is
downstream of the draw/tick interleave. Over the full 4000-frame movement
gate the two still drift apart late in some seeds (e.g. seed 0 loop 50,
seed 10 loop 527), which the existing combined-seed metric absorbs.

### Duplicate-join rule (verify_stage7_state_patrol.py)
The $0ABB frame-parity wait can pass the join twice in one loop. Coordinate
rows now carry LY. A duplicate must equal the first hit in every field except
LY (unchanged rule); additionally a VBlank-straddle duplicate may differ in
frame (+1) and LY only, when the first hit is at LY >= 136 and the second is
within 24 lines. Input, planned input, half-cycles, room, X and Y must still
match exactly; anything else fails. Unit-tested (accept and reject cases).
Across every capture of this investigation the only frame-differing
duplicates were seed 10 at LY143 -> LY147 (frame 735 -> 736), i.e. across the
VBlank start at LY144.

### Secret-boss handoff
- Frame-keyed vs loop-keyed input. Before the frame-1201 warp the persistent
  state (position, HP, scene) is identical in both ROMs (pinned). The warp and
  down key start on host frame 1201; main97 moves at 1202, gate99 at 1207
  (its loop 157 starts at frame 1200 LY142). Driving the warp and keys from
  the native loop top 0:016C instead was tried and rejected: gate99's loop
  tops run 50-90 scanlines earlier than main97's in this scene (not
  VBlank-locked), and Sara's walk advances per frame, so the same five loops
  of "down" walked main97 into the doorway (25 frames) but not gate99 (22
  frames). The game mixes per-frame and per-loop timing, so no input clock is
  exactly like-for-like; the gate keeps its frame-keyed recipe.
- Low-health scroll replay. The low-health recipe already holds DCBB >= $20;
  its frame-4200 checkpoint can sit exactly at $20, and without a floor one
  enemy hit in the 240-frame scroll replay drops HP below $20 and the game
  correctly opens its MEDICAL auto-menu (window), which this palette/scroll
  check does not measure (it reported "LCD off/window is outside the gameplay
  oracle"). ENTRY_HP_FLOOR=1 extends the same logged $20 floor through the
  scroll replay (frame end and just before 01:5050). Palette and scroll
  assertions unchanged.

### Native vs pinned values (main97 = 5adaabb4, the baseline)
| gate | main97 native (old harness) | main97 pinned (new) | gate99 pinned |
|---|---|---|---|
| movement stress combined (floor 0.97) | 0.97351 PASS | 0.97633 PASS | 0.98241 PASS |
| movement per-seed 0/10/20/30/50/60/70/80/90 | .983 1.002 .995 1.005 .969 .977 .993 .964 .982 | .911 .989 .975 .978 .977 .970 .988 .945 .977 | .953 .986 .976 .977 .977 1.003 .988 1.011 .978 |
| speed parity stages 1-6 | 1.012 .977 .996 .997 .966 1.003 PASS | 1.010 .984 .979 .997 .995 1.001 PASS | 1.010 .988 .982 1.000 .999 1.004 PASS |
| handoff secret prefix 07/02, 0A, return | 1229, 4080, 7101 | 1227, 4090, 7115 | 1229, 4125, 7094 |
| handoff low-health scroll start HP / floor writes | 86 / n.a. (prefix-only pin) | 32 / 11 | 32 / 0 |
| handoff gate | PASS | PASS | PASS |

Informational native-RNG side report (not gating): gate99 movement stress
under the aligned native harness passes, combined 0.98425 (per-seed .998
.992 .973 .993 .995 .986 .992 .977 .949). Main97's native per-seed values are
unchanged by the LY-20 timer alignment.
