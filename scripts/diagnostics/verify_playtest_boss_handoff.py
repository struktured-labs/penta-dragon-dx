"""#27/#59: fresh assisted secret/boss/Stage2 checkpoints and broken control.

This is not an organic combat, audio, or complete visual-route qualification.
Both ROMs cold-boot independently; savestates are never retargeted.

#52: the low-health boss-to-Stage2 run uses --close-auto-menu and --hp-floor.
A faster VBlank shifts frame alignment against the frame-indexed route, so the
boss's hit pattern differs (gated HP 109->28 by frame 838; main never below 59).
Both ROMs run the identical recipe. The floor only raises Sara's DCBB to $20
(the low-health band floor) when it is below $20, only from the live boss
entry (frame 121) through the end of the run, i.e. through the Stage-2
capture, so a post-defeat hit cannot open the native low-health auto-menu inside
the Stage-2 check window (frames 3900-4200). It never lowers HP and never writes
when DCBB >= $20. Every write is logged
in hp-floor.tsv and in the transition receipt (hp_floor_writes). It touches no
palette, attribute, cache, scene or OAM state, so the checked Shalamar
transition and Stage-2 attribute output stay native.
"""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import build_boss_prelude_inline_rearm as layout
import check_boss_prelude_handoff as checker
import playtest_successor_lineage as lineage
import lowhealth_candidate_lineage
from prepare_native_replay import prepare as prepare_native

ROOT = Path(__file__).resolve().parents[2]


def return_checkpoint_frame(rows, available, replay_frames=240):
    """Select a captured card state before the observed secret-return edge."""
    if [int(row['frame']) for row in rows] != list(range(1, len(rows) + 1)):
        raise ValueError('missing or unordered cold-prefix frame')
    secret_seen = False
    boundaries = []
    for previous, current in zip(rows, rows[1:]):
        if previous['stage'] == '07' and previous['scene'] in ('09', '0A'):
            secret_seen = True
        if (secret_seen and previous['scene'] == '18' and previous['stage'] == '00'
                and current['scene'] == '02' and current['stage'] == '00'):
            boundaries.append(int(current['frame']))
    if len(boundaries) != 1:
        raise ValueError('one observed secret-return boundary required')
    boundary = boundaries[0]
    candidates = [int(row['frame']) for row in rows
                  if int(row['frame']) in available and row['scene'] == '18'
                  and row['stage'] == '00' and int(row['frame']) < boundary
                  and boundary - int(row['frame']) + 69 <= replay_frames]
    if not candidates:
        raise ValueError('no pre-return card checkpoint with complete initialization tail')
    return max(candidates), boundary


def select_return_checkpoint(prefix, rom):
    receipt = json.loads((prefix / 'receipt.json').read_text())
    if receipt['status'] != 0 or receipt['rom_sha256'] != hashlib.sha256(rom).hexdigest():
        raise ValueError('cold-prefix receipt does not identify a completed candidate run')
    trace = prefix / 'trace.tsv'
    rows = list(csv.DictReader(trace.open(), delimiter='\t'))
    if len(rows) != int(receipt['diagnostic_environment']['ENTRY_FRAMES']):
        raise ValueError('incomplete cold-prefix trace')
    available = {int(path.stem.split('-')[1]) for path in prefix.glob('frame-*.ss0')}
    frame, boundary = return_checkpoint_frame(rows, available)
    path = prefix / f'frame-{frame:04d}.ss0'
    raw = checker.state(path, rom)
    if raw[0x5C80] != 24 or raw[0x3BA] != 0:
        raise ValueError('selected state is not the observed Stage1 return card')
    return path, dict(checkpoint_frame=frame, observed_return_frame=boundary,
                      state_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                      trace_sha256=hashlib.sha256(trace.read_bytes()).hexdigest(),
                      receipt_sha256=hashlib.sha256((prefix / 'receipt.json').read_bytes()).hexdigest())


def broken_control(rom):
    if not lineage.is_candidate(rom):
        raise ValueError('exact playtest candidate required')
    if rom[layout.HOOK:layout.HOOK + len(layout.NEW)] != layout.NEW:
        raise ValueError('unexpected rearm preimage')
    result = bytearray(rom)
    result[layout.HOOK:layout.HOOK + len(layout.OLD)] = layout.OLD
    result[0x14E:0x150] = ((sum(result[:0x14E]) + sum(result[0x150:])) & 65535).to_bytes(2, 'big')
    expected = layout.PARENT
    if lowhealth_candidate_lineage.is_candidate(rom):
        # #59: preserve each exact child's footer while reversing only rearm.
        # Replay authenticates all new owners before admitting the control.
        lowhealth_candidate_lineage.source_replay(rom)
        expected = {
            lowhealth_candidate_lineage.CANDIDATE_SHA:
                "a73288eb3ae486f8c431cde5ba69ba59d6932ccb3d579848926ef8bba01888fd",
            lowhealth_candidate_lineage.TITLE_CANDIDATE_SHA:
                "acc3d07674300458053942b2afc0c8ac9e6000b2c4c77b8a758619b68739ab60",
            lowhealth_candidate_lineage.TITLE_RETRY_SHA:
                "15264f4c19e649bf9c0c85e863e13d9b8f1586f4d5af574524046c1efff488fc",
            # #54 native stage records; rearm-only reversal of that child.
            lowhealth_candidate_lineage.NATIVE_RECORDS_SHA:
                "6ba11086f5c91d3beb162b86cfafe1d322c48eadfcead15ac2b557e3ce981184",
            # Post-ending soft-reset cold init; rearm-only reversal of that child.
            lowhealth_candidate_lineage.SOFT_RESET_SHA:
                "0a8dc562f14803e7bdc69a7b166883ee84c8195b5e3e1a027783ddab48f72298",
            # #55/#83 transition palette blanking; rearm-only reversal of that child.
            lowhealth_candidate_lineage.TRANSITION_SHA:
                "4ba52c52c2a911a9308a55eb4365248d4c024ab9b2711889d0218f2f7ed37b91",
            # #81 menu-open-map-hold; rearm-only reversal of that child.
            lowhealth_candidate_lineage.MENU_HOLD_SHA:
                "87ee6c18bd4ec2e15a2693c9264815556e549b04d6d9abbe237bee4d24c17f0a",
            # #74 death-fade-white; rearm-only reversal of that child.
            lowhealth_candidate_lineage.DEATH_FADE_SHA:
                "d4a54ea62e788da14ef1652c9851d5fb658595bdfb1a20ffffd1b3a0336bc754",
            # #73 menu-frame-reinstall; rearm-only reversal of that child.
            lowhealth_candidate_lineage.MENU_FRAME_SHA:
                "b6212496b3bdbb7c98669f0eabf2a79fbc671005005ef50af923576e3c0b62f3",
            # Stage-1 bronze-spike v10; rearm-only reversal of that child.
            lowhealth_candidate_lineage.BRONZE_SPIKE_SHA:
                "e721f6a9d243e8d1f8f5f3be087e8f975d55b35d53a4c3c1566f5e6e42ea02d2",
            # #34 arena-select-latch v11; rearm-only reversal of that child.
            lowhealth_candidate_lineage.ARENA_SELECT_SHA:
                "293e0464536412aa3a735ddced9ebfcaf8e327e9fa1098dc0bbc9a32a0a6e902",
            # #91 cave-bonus attribute LUT order; rearm-only reversal of that child.
            lowhealth_candidate_lineage.CAVE_LUT_SHA:
                "1513fc5756b7358983631de80c69f02cf4e1a7c05bc1177cddf777d6a63ea86a",
            # #94 menu-font-map-guard; rearm-only reversal of that child.
            lowhealth_candidate_lineage.MENU_FONT_SHA:
                "e197f447170a2c98c64cc1866a353caa20281b4184581cf5f4057f329b77f273",
            # #97 boss-card-blanking; rearm-only reversal of that child.
            lowhealth_candidate_lineage.BOSS_CARD_SHA:
                "98378692c79357c18d307e741f00b16734fba4537584e261d970de7d96ae8dd4",
            # #52 vblank-demo-gate; rearm-only reversal of that child.
            lowhealth_candidate_lineage.VBLANK_GATE_SHA:
                "59dfdc8476a75eefda724d931976cfe977919ac368613e4e2ab1aac3f22eb062",
            # Track B menu-close-attr; rearm-only reversal of that child.
            lowhealth_candidate_lineage.MENU_CLOSE_SHA:
                "a9d976ae86c3bee39b7f8d5c6748a4b9db04618f7273f18a897fa69183bf5878",
            # title-exit-palettes; rearm-only reversal of that child.
            lowhealth_candidate_lineage.TITLE_EXIT_SHA:
                "550ff91010b2c9edcb3263f8691f0820ea85397cceb2c32861833bb5b03d43b2",
            # opening-story-ffc1; rearm-only reversal of that child.
            lowhealth_candidate_lineage.OPENING_STORY_FFC1_SHA:
                "91abef7a48259acbeb7c1180e0d29e85822a330e98d6033417fd6e4651e48a31",
            # stage01-story-exit; rearm-only reversal of that child.
            lowhealth_candidate_lineage.STAGE01_STORY_EXIT_SHA:
                "6339d4e3e5c9ec9291fab2bd6ac0e8a6f7535e6cb848d499b03ec0d328835b6e",
        }[hashlib.sha256(rom).hexdigest()]
    # The experimental descendant's control retains all low-health changes:
    # revert only prelude rearm. It is not a historical played parent.
    if hashlib.sha256(result).hexdigest() != expected:
        raise ValueError('control is not the exact rearm-only reversal')
    return bytes(result)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('rom', type=Path)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    out = a.output.resolve()
    if out.exists() or (ROOT / 'tmp').resolve() not in out.parents:
        p.error('fresh repository tmp output required')
    rom = a.rom.read_bytes()
    control = broken_control(rom)
    out.mkdir(parents=True)
    report = dict(passed=False, scope=__doc__, roms={}, runs=[])
    try:
        for name, data in (('control', control), ('candidate', rom)):
            path = out / (name + '.gb')
            path.write_bytes(data)
            report['roms'][name] = hashlib.sha256(data).hexdigest()
            prefix = out / (name + '-secret')
            env = os.environ.copy()
            # Do not inherit unrelated interactive probe switches.
            env = {k: v for k, v in env.items() if not k.startswith(('ENTRY_', 'TRANSITION_'))}
            # #52: the cold prefix runs 7500 frames (was 7200). Transitions still
            # start from frame-7200.ss0. The faster VBlank shifts frame alignment
            # of the frame-indexed secret route, so the gated secret boss falls at
            # 7051 instead of 6917 and its Stage1 return edge (~7236) landed past a
            # 7200-frame trace. The extra 300 frames only let the existing
            # exactly-one-return-boundary check observe it; same on every ROM.
            env.update(ENTRY_ROM=str(path), ENTRY_FRAMES='7500', ENTRY_RETURN_WALK='1',
                       ENTRY_PULSE_A='1', ENTRY_KEYS='1', ENTRY_ASSIST_RESOURCE='1',
                       ENTRY_CONTINUOUS_SECRET='1', ENTRY_CAPTURE_EVERY='120',
                       # #52 pinned-RNG mode (probe_secret_entry.lua): the
                       # timer ISR does not advance the FFD1 RNG cursor, for
                       # control and candidate alike, so a main loop that runs
                       # a few scanlines earlier cannot change the secret
                       # boss's draws. Deadline and boundary checks unchanged.
                       ENTRY_RNG_PIN='1')
            subprocess.run([sys.executable, str(Path(__file__).with_name('run_secret_entry_probe.py')),
                            'cold', str(prefix)], cwd=ROOT, env=env, check=True)
            clean_env = {k: v for k, v in env.items() if not k.startswith(('ENTRY_', 'TRANSITION_'))}
            # #52: every replay in this gate runs in pinned-RNG mode (transitions,
            # repeat, low-health recipe, scroll and return replays alike).
            clean_env['ENTRY_RNG_PIN'] = '1'
            subprocess.run([sys.executable, str(Path(__file__).with_name('run_shalamar_transition.py')),
                            '--rom', str(path), '--state', str(prefix / 'frame-7200.ss0'),
                            '--output', str(out / (name + '-transition')), '--live-boss-entry',
                            '--defeat-frame', '900', '--frames', '3300'],
                           cwd=ROOT, env=clean_env, check=True)
            report['runs'].append(name)
        report['comparison'] = checker.compare(out / 'control-transition', out / 'candidate-transition')
        # #60/#67: repeat the exact candidate/state/inputs, require complete
        # native equality and clean score/card sprites and attributes.
        repeat = out / 'candidate-transition-repeat'
        subprocess.run([sys.executable, str(Path(__file__).with_name('run_shalamar_transition.py')),
                        '--rom', str(out / 'candidate.gb'),
                        '--state', str(out / 'candidate-secret/frame-7200.ss0'),
                        '--output', str(repeat), '--live-boss-entry',
                        '--defeat-frame', '900', '--frames', '3300'],
                       cwd=ROOT, env=clean_env, check=True)
        repeat_report = out / 'transition-repeat.json'
        subprocess.run([sys.executable, str(Path(__file__).with_name('check_shalamar_repeat.py')),
                        str(out / 'candidate-transition'), str(repeat),
                        '--output', str(repeat_report)], cwd=ROOT, check=True)
        report['transition_repeat'] = json.loads(repeat_report.read_text())
        # #59: normal-health soaks do not exercise raw scene0B. Keep the
        # dedicated low-health boss-to-Stage2 recipe in the release gate,
        # using this exact candidate's own independently captured cold state.
        low_env = {k: v for k, v in os.environ.items()
                   if not k.startswith(('ENTRY_', 'TRANSITION_'))}
        low_env['ENTRY_ONCE_HP'] = '109'
        low_env['ENTRY_RNG_PIN'] = '1'
        low = out / 'candidate-lowhealth-transition'
        subprocess.run([sys.executable, str(Path(__file__).with_name('run_shalamar_transition.py')),
                        '--rom', str(out / 'candidate.gb'),
                        '--state', str(out / 'candidate-secret/frame-7200.ss0'),
                        '--output', str(low), '--live-boss-entry',
                        # #52: faster VBlank shifts frame alignment, so the boss can
                        # land enough hits to cross DCBB<$20 and open the native
                        # auto-menu; close it with ordinary Select only if it opens.
                        '--close-auto-menu',
                        # #52: and keep Sara in the low-health band (DCBB >= $20) from
                        # the live boss entry through the Stage-2 capture, so the defeat
                        # stimulus and the checked transition/stage-2 output are reached
                        # on both ROMs without the auto-menu opening in the check window.
                        '--hp-floor',
                        '--defeat-frame', '1800', '--frames', '4200'],
                       cwd=ROOT, env=low_env, check=True)
        low_report = out / 'lowhealth-stage2-attributes.json'
        subprocess.run([sys.executable, str(Path(__file__).with_name('check_lowhealth_stage2_attributes.py')),
                        str(low), '--output', str(low_report)], cwd=ROOT, check=True)
        report['low_health_stage2'] = json.loads(low_report.read_text())
        # #59: exercise scrolling with actual water exposure, not just a
        # stationary settled map. Restore only this ROM's own checkpoint.
        scroll_env = {k: v for k, v in os.environ.items()
                      if not k.startswith(('ENTRY_', 'TRANSITION_'))}
        runtime_env = scroll_env.copy()
        report['scroll_native_runtime'] = prepare_native(out, runtime_env)
        scroll_env.update(ENTRY_ROM=str(out / 'candidate.gb'), ENTRY_FRAMES='240',
                          ENTRY_CAPTURE_EVERY='1', ENTRY_KEYS='16', ENTRY_RNG_PIN='1',
                          # #52: extend the low-health recipe's logged $20 HP
                          # floor through this replay. Below $20 the game
                          # correctly opens its MEDICAL auto-menu, which is not
                          # what this palette/scroll check measures; the
                          # palette and scroll assertions are unchanged.
                          ENTRY_HP_FLOOR='1',
                          ENTRY_NATIVE_TAP=runtime_env['LD_PRELOAD'])
        capture_id = Path(report['scroll_native_runtime']['capture_directory']).name
        scroll = out / ('candidate-lowhealth-scroll-' + capture_id)
        subprocess.run([sys.executable, str(Path(__file__).with_name('run_secret_entry_probe.py')),
                        str(low / 'frame-4200.ss0'), str(scroll)],
                       cwd=ROOT, env=scroll_env, check=True)
        scroll_report = out / 'lowhealth-stage2-scrolling.json'
        subprocess.run([sys.executable, str(Path(__file__).with_name('check_stage2_scrolling.py')),
                        str(scroll), '--output', str(scroll_report)], cwd=ROOT, check=True)
        report['low_health_stage2_scrolling'] = json.loads(scroll_report.read_text())
        # #45: every-frame return visibility, using this candidate's own cold
        # checkpoint. This replay adds no memory assistance or state retargeting.
        boundary_env = {k: v for k, v in os.environ.items()
                        if not k.startswith(('ENTRY_', 'TRANSITION_'))}
        boundary_env.update(ENTRY_ROM=str(out / 'candidate.gb'), ENTRY_FRAMES='240',
                            ENTRY_CAPTURE_EVERY='1', ENTRY_KEYS='1', ENTRY_PULSE_A='1',
                            ENTRY_RNG_PIN='1')
        boundary = out / 'candidate-return'
        return_state, report['return_checkpoint_selection'] = select_return_checkpoint(
            out / 'candidate-secret', rom)
        subprocess.run([sys.executable, str(Path(__file__).with_name('run_secret_entry_probe.py')),
                        str(return_state), str(boundary)],
                       cwd=ROOT, env=boundary_env, check=True)
        subprocess.run([sys.executable, str(Path(__file__).with_name('check_secret_return_visibility.py')),
                        str(boundary), '--output', str(out / 'return-visibility.json')],
                       cwd=ROOT, check=True)
        report['return_visibility'] = json.loads((out / 'return-visibility.json').read_text())
        report['passed'] = True
    finally:
        (out / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
