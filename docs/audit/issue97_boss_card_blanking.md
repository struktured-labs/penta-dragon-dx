# #97 Stage 6 bonus exit -> BOSS ?? (Angela) card: scrambled font/tile garbage

Build base: main 46ec5d90 (JP 83b68f34, EN 245f3b17). Emulator: patched libmgba
(CGB FF72-FF74 latch fix), headless.

## Symptom
When the Stage 6 bonus shooter (scene 09, FFBA 7) ends and the game loads the
BOSS ?? card before Angela (scene 09 -> 18), DX shows ~18 frames of the shooter
background progressively turning into font glyphs and scrambled tiles, then the
card. JP and EN alike. The original goes black there and fades the card in.
Route (harness): FFBA=5 written on the opening STAGE 01 card, Sara's position
written near the Stage 6 door, then real play through the bonus.

## Root cause
The boss dispatcher 00:1A2B calls the bank-1 boss card routine 01:759B:
CALL 492B; CALL 0A16; CALL 109E; CALL 75FF; SCX/SCY=0; LCDC map flip;
CALL 4B52; D880=18; fade in (0F47).
00:0A16 sets BGP = OBP0 = OBP1 = FF, so the original hides the whole load
behind black DMG palettes. CGB ignores them and nothing writes palette RAM in
that window, so DX keeps showing the shooter:
- 00:109E streams the card font into 9000-97FF: the shooter tiles become
  glyphs (~9 frames);
- its second half (BC=$0800 word iterations, the #94 overrun) copies VRAM
  8000-87FF over both BG maps 9800-9FFF (~9 frames of scrambled tiles).
So the #94 guard alone (copying only the 2 KiB font) would not fix this: the
font load into 9000-97FF is already visible. The fix has to hide the load.

Other 00:109E callers: 01:7399/01:74BE (#94, guarded), 01:75CD (secret-entry
STAGE ?? card, covered by #83 transition-palette-blanking via 00:159F),
01:4A62 (existing bank-$30 white fill), 01:7572 (bonus-entry STAGE ?? card,
black in the route captures), 00:3DC2 and 00:3310 (not on this path; not
changed). 01:759B is also called from 01:54FC (FFBA=8 path); the new body only
acts when D880 == 09, so that caller keeps its native flow.

## Fix (stage boss-card-blanking, scripts/diagnostics/build_boss_card_blanking.py)
Same treatment #83 gave the STAGE ?? card: mirror the original's black DMG
palettes in CGB palette RAM.
- 01:759B CALL 492B; CALL 0A16 -> LD A,$31; CALL 0061; NOP. The return lands in
  bank $31 at 75A0 (free fill): LD HL,7F00; PUSH HL; LD A,$30; JP 0061.
- Bank $30 7F00 body: if D880 != 09, replay CALL 492B; CALL 0A16 and resume at
  1:75A1. If D880 == 09: run 492B, black out BG0-7 and OBJ0-7 (paced writer of
  the #83 body), run 0A16/109E/75FF as return chains through the stock 00F3
  re-entry, do the card map flip (75A7-75B0) and 4B52 card map copy while
  palette RAM is black, then from the top of the next frame restore BG0-7 and
  OBJ0-7 with the #83 card restore, and resume at 1:75B5 (D880=18, fade in).
- VRAM ends as on main; no WRAM, ISR or attract changes. Attract never runs
  01:759B.

## Candidates
- JP 5adaabb485ef21c7e6a95d7db06d156712189af4453ee5ae6ce78adcee783870
- EN d45e2cd6375d8948d0d56cb5af3d16d4b8025b1c3fbbb73b523d2ded506f7aea

## Verification
- Angela BOSS ?? card route (box-local patched libmgba; harness route: FFBA=5 on
  the STAGE 01 card, position write near the Stage 6 door, real play): main vs
  fix, JP and EN. On main the ~18 frames before the card are glyph/scrambled
  garbage; on the fix those frames are black, as in the original. The BOSS ??
  card frames are pixel-identical to main, 3 frames later; the Angela arena
  entry is pixel-identical, 4 frames later.
- Timing vs the original (same route): the original is black for 24 frames,
  then fades the card in over 8 frames (fully lit 32 frames after black
  starts). Main shows the card at once at +16; the fix shows it at +19, still
  earlier than the original. Accepted as is.
- Death -> Game Over -> title -> menu route (saved game), JP and EN, 6002
  frames: fix vs main pixel-identical. EN vs the pre-#94 main differs only on
  f2019 and f2027-2034, the frames #94 fixed, so #94 stays fixed.
- Attract demo, 11,000 frames, main vs fix: JP byte-identical, EN
  byte-identical; state logs identical.
- Bonus routes, main vs fix, all captured frames, logs identical:
  - JP and EN: Stage 1 secret (5006), Stage 3 door B (4905), Stage 3 door A
    (4224), Stage 6 (4209): pixel-identical.
  - Cave bonus (Stage 2 door): JP and EN pixel-identical over 3936 frames each.
- Full deterministic suite (tmp/suite-i97): PASS, 100 serial gates, 0 failures,
  two byte-identical source builds of JP 5adaabb4. Receipt
  docs/release/verification/latest.json (status passed).
- Run outputs: /mnt/data/tmp/pdx-i97/v1 on blackmage.

![#97 before/after](evidence/issue97/boss_card_before_after.png)
