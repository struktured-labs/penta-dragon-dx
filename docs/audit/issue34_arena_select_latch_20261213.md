# #34 boss-arena Select latch — 2026-12-13 findings (not merged)

Branch: fix/issue-34-boss-select (base origin/main cd4480d5, candidate parent db348784…).
Full working diff: docs/audit/issue34_arena_select_latch_20261213.patch (apply with git apply).

## Root cause (confirmed)
Gameplay input is two-stage: VBlank samples JOYP into FF93 each frame; the main loop
(00:0A56 CALL 00A8) turns FF93 into FF94 edges once per iteration. A Select press that
is sampled and released entirely between two gameplay polls is lost. DX boss-arena
iterations reach 7 frames (stock max 6), so 6-frame and especially 1-frame presses
fall between polls. Secondary: some frames have no FF93 sample at all (DX VBlank
DCBB==0 skip / masked VBlanks); a 1-frame press on such a frame is never sampled.

## Design (cand2 = 87d33d4438f638c68c74aa2ba941bd2f6e756b0e045c4319bce00e8833e6dd83)
- Producer: arena-only VBlank branch 0D:711A rendezvous-calls bank 25h (erased bank)
  through the mapper-only 09BE ABI; latches Select rising edges (own free-running
  arena VBlank counter DF93 — FFD4 is cleared by native VBlank-wait loops and cannot be
  used as a stamp), owner scene, menu marker. SVBK-1 DF90-DF95.
- Consumer: dead stock bytes 00:0A63 (LDH A,[FF94]/AND 00/JR Z,+0) + CALL 5050 become a
  bank-25 call that ORs a missed Select edge into FF94, then tail-calls bank-1 5050.
- Neither site executes in attract (demo jumps 0B39->0ABB; never a boss arena).

## Measurements (headless mGBA r454 latches build)
- Attract identity: 11,000 frames from power-on, no input. Per-frame C000-DFFF + OAM +
  HRAM dumps byte-identical main vs cand2, and the 515 attract-loop polls (0B1D) occur at
  identical frame/LY. 0A56 never executes in attract.
- Dynamic checks (4 bosses x 2000 frames): FF99=01 and SVBK=1 at 0A63 on every poll;
  SVBK=1 at every producer call; zero foreign writes to DF90-DF95 (write watchpoints).
- replay_boss_menu_roundtrips phase sweep (third entry 700-740 step 2; Shalamar, Penta,
  Crystal, Riff; 84 runs per row):
  - 1-frame presses: menu round trip PASS main 12/84, cand2 79/84.
  - 6-frame presses: PASS main 57/84, cand2 82/84.
  - cand2 residual 1-frame misses (Shalamar f732, Penta f728/f734) land on frames with no
    FF93 sample (secondary cause; also present in main at similar rates).
  - cand2-only failures: Shalamar f716/f718 (both holds): cadence failure from a later
    native auto-MEDICAL (bank1 5050 sets FF94 bit 2 at HP<20h) after Sara reached
    low health; the latch never delivered (trace).

## Blocker (full suite tmp/suite-issue34)
playtest_secret_boss_handoff FAILS: the assisted low-health Shalamar->Stage2 recipe
(fixed inputs, no Select) diverges. Main reaches scene 18 at frame 140 and 0C at 301;
cand2 at 143 and 311 — the per-poll consumer cost (~100 M-cycles every gameplay
iteration, all stages) is amplified by DX safe-window waits into whole lag frames.
Sara then drops to HP 28, native auto-MEDICAL opens the menu, the recipe never closes
it, and the Stage-2 transition never happens. gameplay_speed_parity passed.

## Next design (needed before merge)
Make the gameplay poll cost-neutral: test an armed flag inline and call the bank-25
consumer only when armed (FA91DF B7 C4nnnn = 8 M-cycles, identical to the dead stock
AND 00 sequence), dropping per-poll bookkeeping: producer skips arming when FF95 shows
the last poll already saw Select; consumer rejects arms older than 8 arena VBlanks.
The 0A63 site is one byte short for that sequence, so this needs either an audited free
HRAM byte (candidates FF8B/FF8C/FF92/FFB1 show only data-byte hits in a static scan —
live audit required) or a 2-byte rewrite of the B check (CALL NZ, -2 M-cycles only on
B-press polls). Producer VBlank cost (~85 M-cycles per arena VBlank) should also be
reviewed against boss/Ted deadline gates.
