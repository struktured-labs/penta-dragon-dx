# #94 Game Over -> title -> STAGE 01 menu card: scrambled tiles before the card

Build base: main 0fa0d631 (JP dae9f89d, EN 7a440b43). Emulator: patched libmgba
(mgba-cgb-latches-r454), headless, single-flight.

## Symptom
After a Game Over, starting again from the title (with or without a save)
fades out, then shows ~8 frames of scrambled glyph tiles (cyan/white garbage)
before the STAGE 01 / STAGE LOAD / TOP 3 menu card. JP and EN alike. The
original shows a blank screen there (BGP=00) and then fades the card in.

## Root cause
The title-to-menu code at 01:7393 (and the same pattern at 01:74BE) runs
CALL 0F33 (fade out to BGP=00), CALL 492B, CALL 109E, then builds the card
map (7653 ... 7525 -> 4B52) and fades in (0F51).

00:109E loads the card font: DE=9000, HL=0E:7800, BC=$0800, then the
HBlank-paced loop at 00:0D3D, which copies two bytes per iteration. BC counts
iterations, so it copies 4 KiB instead of the 2 KiB font. The second half
reads 8000-87FF (VRAM, past the end of the bank window) and writes those
sprite-tile bytes over both BG tile maps 9800-9FFF.

The original hides the whole 15-frame load behind BGP=00 (24 frames of white).
CGB ignores BGP and no CRAM write happens in that window, so DX shows it:
trace of main JP, death route f2019-2034:
- f2019-2026: 9000-97FF (font) written, the screen goes black;
- f2026-2033: 9800-9FFF overwritten with VRAM bytes -> scrambled glyphs;
- f2034-2035: 01:7525 / 4B52 rewrites the card map (card appears).
It is not the #91 first-call translator bug: the attribute translator and CRAM
are untouched here (CRAM is constant from f1960 to f2100).

## Fix (stage menu-font-map-guard, scripts/diagnostics/build_menu_font_map_guard.py)
- 01:7399 and 01:74BE: CALL 492B; CALL 109E -> LD A,$30; CALL 0061; NOP.
  The CALL 0061 return lands in bank $30 at 739E / 74C3 (free fill).
- Bank $30 body: push the bank-1 continuation (739F / 74C4), replay 492B and
  the native loader entry 10A7 with BC=$0400 (the 2 KiB font only) as return
  chains through the stock 00F3 re-entry, then run the other 1024 iterations
  of the identical 0D3D loop with each LD [DE],A replaced by NOP; NOP (same 8
  cycles). The HBlank-paced load keeps its length and the BG maps are no
  longer overwritten. Exit through 099A with the native exit registers (A=0,
  Z, BC=0, DE=9000, HL=7800) and bank 1 mapped.
- No CRAM, WRAM, or ISR changes; the attract demo never runs these sites.
- Candidate JP 83b68f3443eb1db127aeb41f2820d50143cb1dbcd50045069791c5507d6c328c,
  EN 245f3b172fc9622bb768945ea4cdb1a7f278ca920bb37cd27546a93746cf2968.

## Verification
- Death -> Game Over -> title -> menu route (saved game), JP: main vs fix
  differ only on f2019 (load starts two scanlines later) and f2027-2034, where
  the scrambled frames are now black like f2020-2026. Every other frame of the
  6002-frame run, including the card and the whole following stage, is
  pixel-identical. The BGP timeline is identical. EN: the same.
- Same route without a save (the plain STAGE 01 card, 01:74BE site), JP and EN:
  main vs fix differ only on f2019 and f2027-2034; the scrambled frames are
  black on the fix. All other frames of the 6002-frame runs are pixel-identical.
- Attract demo, 11,000 frames, main vs fix: JP byte-identical, EN byte-identical
  (every PNG compared byte for byte; state logs identical).
- Other bonus routes, main vs fix JP, all captured frames: Stage 1 secret
  (5006), Stage 3 door A (4224), Stage 3 door B (4905), Stage 6 (4209):
  pixel-identical, logs identical.
- Cave bonus route (Stage 2 door), main vs fix: JP and EN pixel-identical over
  3936 frames each (#91 fix intact), logs identical.
- Full deterministic suite (tmp/suite-i94): PASS, 100 serial gates, 0 failures,
  two byte-identical source builds of JP 83b68f34. Receipt
  docs/release/verification/latest.json.
- Run outputs: /mnt/data/tmp/pdx-i94/v1 on blackmage.

![#94 before/after](evidence/issue94/gameover_menu_before_after.png)
