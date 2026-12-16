# #91 Cave bonus (Stage 2 door): scrambled checkerboard tiles before the bonus mini-boss

Build base: main cd4480d5. Emulator: patched libmgba (mgba-cgb-latches-r454), headless.

## Symptom
Taking the Stage 2 secret door into the cave bonus (FFBA=8), around the shooter
(scene 09) -> bonus mini-boss (scene 0A) transition, 5 consecutive frames show
scrambled checkerboard tiles on white (DX JP and EN). The original DMG game only
flashes the palette.

## Root cause
The DX attribute translator is installed into WRAM bank 3 at D400 by 15:4900.
At 15:4918 LD B,$C6 loads the attribute LUT page (C600, zeros for the cave),
but 15:491A LD BC,$D400 (the pushed return address) immediately overwrites B.
The first CALL D400 after installation therefore runs the translator with
B=$D4 and indexes translator opcode bytes (1A 13 4F 0A 22) as the attribute
LUT. In the cave bonus that first call happens during the mini-boss warning:
garbage attributes are built in WRAM bank 3 D000, then HDMA'd into the 9C00
attribute map, producing the 5 bad frames. The BGP/mini-boss-warning palette
hypothesis was rejected: BGP is E4 and the BG palettes are constant across the
bad frames, while the 9C00 attribute map holds 518 garbage cells (normal: 4).

## Fix
Reorder three instructions at file offset 0x54918 (15:4918), same size and same
cycle count (36), header checksums unchanged:

    before: 06 C6  01 00 D4  C5     LD B,$C6 ; LD BC,$D400 ; PUSH BC
    after:  01 00 D4  C5  06 C6     LD BC,$D400 ; PUSH BC ; LD B,$C6

Implemented as source stage cave-bonus-attribute-lut
(scripts/diagnostics/build_cave_bonus_attribute_lut.py), stream profile v11.
On base cd4480d5 the candidate was JP 62ee9494...; after merging main 5c5161bd
(#92, arena-select-latch) the cave stage follows arena-select-latch, giving
candidate JP dae9f89dd531cc4df84f531e656e196f9902ca5f8dac2ded8055f943ec7bda02,
EN 7a440b4332cb5fec4df43bd05ebc73ba01f85dac1612ba9a76e1c6b7daabc459. The merged
JP and EN builds are pixel-identical to the earlier verified fix on the cave
route (3929 bonus frames).

## Verification
- Cave route, JP and EN: 9C00 attributes only the 4 normal cells from scene 0A
  onward; the 5 scrambled frames are gone.
- Other bonus routes (Stage 1 secret, Stage 3 doors A/B, Stage 6), main vs fix
  JP: pixel-identical for the full runs.
- Attract demo, 11,000 frames, main vs fix: JP identical, EN identical.
- Full deterministic suite: 100/100 serial gates, two byte-identical builds.

![cave bonus before/after](evidence/issue91/cave_bonus_before_after.png)

## #94 (Game Over -> STAGE 01 card) is not covered
Route: Stage 1, DCBB=0 death, scene 17 Game Over, title, START on the title,
score/selector screen, STAGE 01 card. DX JP and EN show a band of scrambled
glyph tiles just before the card; the original fades without it. The fix builds
are pixel-identical to main over the whole route (JP and EN), so #94 remains
open and is not claimed by this change.

![#94 Game Over to STAGE 01 card](evidence/issue91/gameover_stage01_issue94.png)
