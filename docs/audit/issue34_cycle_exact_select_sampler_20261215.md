# #34 cycle-exact Select sampler (cand4) — 2026-12-15

Candidate: 9b6c942d69775939e7fba42a7fd50ccc14128777fbf0b519582125344036d9d2 (parent db348784…, base origin/main cd4480d5).
Supersedes the cand2 arena latch design recorded in issue34_arena_select_latch_20261213.md.

## Design
The VBlank joypad sampler 0D:6F3D..6F62 spends redundant JOYP reads as settle delays
(one read = 3 M-cycles on the D-pad half, six reads = 18 M-cycles on the button half).
They are replaced by an equal-length, equal-time, branch-free computation that keeps
the previous sample's Select bit alive until a gameplay poll has seen it:

    6F41  LD HL,FF93                      (was LDH A,[FF00] settle read)
    6F50  LD A,[HL+] / INC HL             ; A = previous FF93, HL = FF95
          OR [HL] / XOR [HL]              ; A = old & ~seen
          AND 04 / OR B / LD B,A          ; fold Select into the D-pad nibble
          LD A,[HL] x3                    ; pure delay, A reloaded by the JOYP read
    6F5B  LDH A,[FF00] ... E0 93          (unchanged tail and addresses)

The unchanged tail (CPL / AND 0F / OR B / LDH [FF93],A) merges the kept bit into the
new sample. 38 bytes, 50 M-cycles before and after, no branches, so every ISR path
(gameplay, boss arena, menu, title, attract) is cycle-identical to stock for any input.
The gameplay poll 00:0A56 is not modified at all. With no pending Select the stored
FF93 is bit-identical to stock. Only HL differs inside the ISR; it is restored by POP HL
at 0D:6F8C.

## Evidence (headless mGBA r454 latches build)
- Attract 11,000 frames from power-on: per-frame RAM (C000-DFFF, OAM, HRAM) byte-identical
  to main; all 515 attract polls at identical frame/LY.
- No-press gameplay from all 9 boss entry states, 900 frames each: per-frame RAM identical
  and every 0A56 poll at identical frame/LY.
- playtest_secret_boss_handoff alone: PASS; traces identical to main (scene 18@140, 0C@301).
- Trimmed rt5 sweep (replay_boss_menu_roundtrips, third entry 700..740 step 4; Shalamar,
  Penta Dragon, Crystal Dragon, Riff; 44 runs per hold):
  - round-trip PASS, 1-frame press: main 4/44, cand4 30/44
  - round-trip PASS, 6-frame press: main 30/44, cand4 30/44 (same result on every run)
  - Select delivered exactly once, 1-frame: main 7/44, cand4 43/44; 6-frame: main 43/44, cand4 44/44
  - Crystal Dragon fails "intermediate hold must last four frames" identically on main and
    cand4 (same endpoint frames), so it is not a cand4 regression.
- Full deterministic suite: PASS 100 serial gates, two byte-identical builds
  (tmp/suite-issue34-cand4-try3; receipt docs/release/verification/latest.json).

Scope: a 1-frame Select press on a VBlank where the ISR does not sample JOYP at all is
still never seen (secondary cause, present on main too).
