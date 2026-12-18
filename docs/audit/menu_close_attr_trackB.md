# Track B: stale window attributes after the item menu closes

Branch `fix/menu-close-attr` (parent main b7797c8f, JP 2a49dcb3, EN 7102edec).

## Bug
Each item-menu pass, 14:4031-407B writes the HUD attributes (table 14:4100) into rows 0-5,
columns 0-19 of the window page (VRAM bank 1, page = LCDC.6 ? 9C00 : 9800). The common
menu exit 01:7798 (callers 1DC8/1DE1/1B6F and the bank-1 handler exits 7819-78B6) only
clears C07C-7F / C17C-7F and calls 0013. The clobbered cells stay until the scene's native
full-attribute GDMA 17:6C9E (WRAM3 D000-D2FF -> page FFC4&FC) next targets that page.
In the stage-2 low-health auto-menu (playtest handoff candidate-lowhealth-transition/
frame-3660, DCBB=1F) 6C9E targets the other page first, so 9 stale cells on page 9800 are
displayed on frames 18-21, 26-28 and 33-36 after the state load (native repair at frame 41).

## Design decisions (Carmelo, 2026-12-16)
Option B (HBlank DMA at 01:7798, VBlank untouched) required a proven-free 192-byte bank-0
WRAM buffer. Per-state change survey over the suite states (tmp/tb/sv.lua, sv2) found every
192-byte span of C000-CFFF written somewhere (only 170 scattered bytes never changed), so the
proof failed and the approved fallback was taken: **Option C, DMA directly from WRAM3 D000
at 01:7798, waiting until the DMA finishes.**

Survey facts used (70 menu exits over the suite states plus a 9000-frame attract run):
- VBK=0 and SVBK=1 at every 01:7798 entry; no VBK, SVBK or HDMA5 write in the 40 lines
  after 7798 (only LCDC writes from 1F:6EF9 via 0013).
- Exit LY: 0-3 (40), 18 (1), 150-153 (29).
- Attract (9000 idle frames) never reaches 01:7798 or 14:7F00.
- 17:6C9E follows every exit except scene D880 = 09 (secret autoscroll, streamer-driven),
  so D000 is the authoritative image everywhere except D880 = 09, which is skipped.

## Change (scripts/diagnostics/build_menu_close_attr.py, release-chain stage after vblank-demo-gate)
- 01:7798-77A7: save DC09, far-call bank $2E (via 0:0061), restore DC09; the two native
  C07C/C17C clears move into the bank-$2E body; 77A8 CALL 0013 is native.
- 2E:4000 body: skip if D880 = 09; else save IE (stack) and set IE=0; keep VBK/SVBK in D/E
  (the stack is in banked WRAM DFxx, so nothing touches it while SVBK=3); SVBK=3, VBK=1;
  DMA D000 -> page row 0, 192 bytes: LCD off or LY 144-151 -> GDMA; LY 0-131 or 152-153 ->
  HBlank DMA and poll FF55; LY 132-143 -> wait for LY 144 then GDMA; restore SVBK, VBK, IE.
- 2E:779E CALL 0061 / 2E:77A1 JP 4000 trampolines. Bank $2E is 0xFF in JP and EN parents.


## Regression gate
scripts/diagnostics/verify_menu_close_attr.py (gate menu_close_attr_repro, appended last,
so the suite goes from 100 to 101 checks) loads playtest-boss-handoff
candidate-lowhealth-transition/frame-3660 and opens/closes the item menu with **Select
only** (probe_menu_close_attr.lua writes no game memory, #37/#41). The menu opens at
frame 8; both ROMs exit at 01:7798 on frame 34 (LY 0, scene 0B, clobbered page 9800).
- Unpatched parent (control): max visible stale 9 cells, 11 visible-stale frames,
  26 clobbered-stale frames.
- Candidate: 0 visible stale, 0 visible-stale frames, 0 clobbered-stale frames.
That repro's earlier form set DCBB=1F to trigger the low-health auto-menu; it was replaced
by the Select trigger, which reproduces the same stale cells without poking HP.

## Results (2026-12-17)
Candidate JP 89ce5a8239448797e2ebe135f4c31c5a4457afe00316b2b3cf721043c51150eb;
EN c72374dcf72784c27b8fdc395d24bea07c16bd09bde68613559edf4526f9b671.

- Attract, 9000 frames, JP and EN: main and candidate are byte-identical (cmp) and
  vblank_cost_summary.py reports identical frames 9000/9000, first diff none.
- Pinned-RNG A/B over 197 suite states (197 compared, 139 reach 01:7798): 67 states
  differ. Many differ only on the exit frame, but about 30 diverge later across all
  bands and do not line up with a +/-1 or 2 frame shift (for example stages 3-6, boss
  arenas 0/3/5, candidate-return, and D880=09 secret states, where the patch skips the
  DMA and only adds the far call). A rerun of main on 6 divergent states reproduced
  main exactly (0 differing frames), so this is real sensitivity to the extra cycles at
  the menu exit, not an added gameplay frame and not test noise.
  **Carmelo approved accepting this menu-exit cycle timing shift and asked for the
  101-check suite to be run on Option C, merging if it passes.**
- Full pinned deterministic suite (--stream-source, profile
  stream-release-lock-original-source-v11): PASS, 101/101 serial gates, two
  byte-identical builds, 0 failures. Receipt docs/release/verification/latest.json
  (source fingerprint 8619a798..., generated 2026-12-18T02:02Z).
