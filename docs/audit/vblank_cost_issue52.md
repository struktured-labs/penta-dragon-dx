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
