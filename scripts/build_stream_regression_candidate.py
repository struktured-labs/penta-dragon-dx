#!/usr/bin/env python3
"""Build the #23/#18/#31/#28 candidate from original cartridge and palette source.

Historical overlay contracts require their exact neutral Game Over parent.
Compile that parent using an explicitly recorded derived palette, authenticate
each historical stage, then apply the independently bounded new fixes. No
retained candidate ROM is used as an input. This is construction, not readiness.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'scripts/diagnostics')]
import build_restart_candidate as restart
import build_sara_atomic_pose as sara
import build_secret_chr_restore as graphics
import build_secret_palette_sources as secret_palette
import build_gameover_color as gameover
import build_native_projectile_templates as projectiles
import build_continue_input as continuation


def digest(data):
    return hashlib.sha256(data).hexdigest()


# Release lock 2026-10-01: defer #14 (doorway helper timing) and #34 (select
# buffer). #14 is since fixed by the cycle-identical sara-overhang-priority
# stage at the end of the return-fade chain. Every remaining stage is re-pinned with byte-identical change sets;
# evidence in docs/audit/release-lock-20261001-repin.md.
PINS = {
    False: dict(presentation='d744124d3d161247e0584bb39e8db1243ade4e428cbc15f82a85c10d0a4ac4d5',
                arena='585f5830daa32e59c000f5ddd6b57aab545e55375b46574286702db9fc28e4db',
                completion='d901357a105036469b8debbff138fb63e87afb3a0cfbe5a24eeaafa91353910a',
                secret_alias='665a33b6b26d0a8ec1622a7c897d4fc10bdf7c8c5e0e5a2edaae98df0dafe0e7',
                chunks='2b797a6af30598141d874a8a272e9a7c77012044fe82f649f1b3e9142d31f306',
                initial='916ebb1858c6b9e91491081d82e93d00d283180ef44323f1f29c37a033e48deb',
                fade='f938ae85785b4bc30133dad1c39e5f45ee0bcbea249d94f160132970ce22be29',
                deadline='8ac7fbe3b290f4743280961541fb81746046e89bbdabde6f2b914e73fd60888c',
                compact='126dd0b7fff1e03eb6b224f818b85398593c7109ffb676cc538c1bd90742304b'),
    True: dict(presentation='9ca97f860289a3d1a0e420ff4a7243ddb56550a23d8608d0f055781e24c8a05b',
               arena='1b3bbf845a096dd5e5818b4f98fe68cb00f95468ad1a7ad8926c4946d3f2ed4e',
               completion='d90f5fc7245091d6f42404f04eab02672474a4cf559897a0bcfb397f592c81f0',
               secret_alias='e48091478df6248fca9b45fa25aa8d9402daf18981bb26840a6ffaf1a3d62eed',
               chunks='f23d6d091211a754aff9eaab0694b59e258a89de5e2e1569c53d6d50008214bc',
               initial='4d8f3fad9cb57f24cdd442402a5b4d2a67f9aeea683e20328d4ed8fd02645f8e',
               fade='2992a8a2dbef89d5070afd97c498c1db0ab1d8f6cc46f65cd0ecd4f6937415ed',
               deadline='3540f75e14b7634d0dda6afb5199e4abc6c9a47c03fbb09eb2b610dd23ac7241',
               compact='6ec44fe6b77dd59088c06a07e0631187737e8471365a68806c0d5aa407563b97',
               # Footer glyph GDMA only in a VRAM-accessible window (returned
               # title read "DX V3901" once #34 no longer masked the timing).
               title_glyph='792319cbe9db7d56ae6497018b727c8a0a8737c3c8c7a4a122713054677022db',
               # Continue into a miniboss reloads BG palettes (sequencer reload for scene
               # $0A) and the CRAM source writer can no longer straddle mode 3.
               continue_miniboss='db09de8d1b4293401f587fcce77689d8c13799eb009f13001487786c3accdcb8',
               # #14: Sara regains OBJ-to-BG priority under black ceiling overhangs
               # (fused flash/priority helper, cycle-identical quadrant flags).
               overhang_priority='ffc29f4e29f2c2f9995f132c08676624ad92a206b822b3afdf835be3ad072feb'),
}


def presentation_chain(source, reported, release_lock=False):
    """Rebuild the exact tested experimental chain; never promote implicitly."""
    import compose_stream_presentation_trial as composition
    import build_palette_window_trial as window
    import build_select_buffer_trial as select
    import build_handheld_palette_trial as handheld
    import build_title_local_guard_trial as title
    import build_ted_menu_reinstall_trial as ted
    import build_five_point_star_trial as star
    current, branches = composition.build(source, reported, defer_ceiling=release_lock)
    records = [dict(name='presentation-composition', parent_sha256=digest(source),
                    reported_sha256=digest(reported), candidate_sha256=digest(current),
                    branches=branches)]
    if release_lock:
        records[0]['deferred_issues'] = [14]
    for name, module in (('palette-window',window), ('select-buffer',select),
                         ('handheld-palette',handheld), ('title-local-guard',title),
                         ('ted-menu-reinstall',ted), ('five-point-star',star)):
        if release_lock and name == 'select-buffer':
            continue
        result = module.build(current)
        records.append(dict(name=name, parent_sha256=digest(current),
                            candidate_sha256=digest(result)))
        current = result
    if digest(current) != PINS[release_lock]['presentation']:
        raise ValueError('presentation chain differs from tested experimental pin')
    return current, records


def arena_alias_chain(parent, completion_safe=False, release_lock=False):
    """Reproduce #27 experiments explicitly; defaults remain unchanged."""
    import build_arena_sound_alias_trial as alias
    import build_arena_graphics_owner_trial as owner
    import build_arena_alias_fastpath_trial as fastpath
    records = []
    for name, module in (('arena-sound-alias',alias),
                         ('arena-graphics-owner',owner),
                         ('arena-alias-fastpath',fastpath)):
        result = module.build(parent)
        records.append(dict(name=name,parent_sha256=digest(parent),
                            candidate_sha256=digest(result),
                            builder=str(Path(module.__file__).resolve()),
                            builder_sha256=digest(Path(module.__file__).read_bytes())))
        parent = result
    if digest(parent) != PINS[release_lock]['arena']:
        raise ValueError('arena alias chain differs from tested experimental pin')
    if completion_safe:
        import build_arena_completion_safe_trial as completion
        result = completion.build(parent)
        records.append(dict(name='arena-completion-safe', parent_sha256=digest(parent),
                            candidate_sha256=digest(result),
                            builder=str(Path(completion.__file__).resolve()),
                            builder_sha256=digest(Path(completion.__file__).read_bytes())))
        parent = result
        if digest(parent) != PINS[release_lock]['completion']:
            raise ValueError('completion-safe chain differs from tested experimental pin')
    return parent, records


def return_fade_chain(parent, release_lock=False):
    """#45 reproduce trial16 from the source-built secret-alias parent."""
    import build_secret_alias_chunk_trial as chunks
    import build_return_initial_map_trial as initial
    import build_return_cgb_fade_trial as fade
    import build_return_card_deadline_trial as deadline
    import build_return_card_compact_trial as compact
    records=[]
    pins=PINS[release_lock]
    stages=(
        ('secret-alias-chunks',chunks,chunks.build,pins['chunks']),
        ('return-initial-map',initial,initial.build,pins['initial']),
        ('return-cgb-fade',fade,lambda data: fade.build(data,return_scoped=True,
            isolated=True,combined_entry=True,scheduled_write=True,
            fused_setup=True,card_tail=True),pins['fade']),
        ('return-card-deadline',deadline,deadline.build,pins['deadline']),
        ('return-card-compact',compact,compact.build,pins['compact']))
    if release_lock:
        import build_title_glyph_window_trial as glyph
        import build_continue_miniboss_reload_trial as continue_reload
        import build_sara_overhang_priority as overhang
        stages+=(('title-glyph-window',glyph,glyph.build,pins['title_glyph']),
                 ('continue-miniboss-reload',continue_reload,continue_reload.build,
                  pins['continue_miniboss']),
                 ('sara-overhang-priority',overhang,overhang.build,
                  pins['overhang_priority']))
    for name,module,transform,expected in stages:
        result=transform(parent)
        if digest(result)!=expected:
            raise ValueError(f'{name} differs from tested experimental pin')
        records.append(dict(name=name,parent_sha256=digest(parent),
                            candidate_sha256=digest(result),
                            builder=str(Path(module.__file__).resolve()),
                            builder_sha256=digest(Path(module.__file__).read_bytes())))
        parent=result
    return parent,records


def late_return_fade_chain(parent):
    """#45 exact46eb trial, including its unresolved fixed-ROM allocation."""
    import build_initial_map_fastpath_trial as initial
    import build_fixed_fade_route_trial as route
    import build_final_fade_late_window_trial as window
    records = []
    for name, module, transform, expected in (
        ('initial-map-native-fastpath', initial, initial.build, route.PARENT),
        ('fixed-fade-stage-routing', route, route.build, window.PARENT),
        ('final-fade-late-window', window, lambda data: window.build(data)[0],
         '46eb95a0c0f770fb3cf8c3211b8030a9e881f59077e558b93703ba08da71d3fb'),
    ):
        result = transform(parent)
        if digest(result) != expected:
            raise ValueError(f'{name} differs from tested experimental pin')
        records.append(dict(name=name, parent_sha256=digest(parent),
                            candidate_sha256=digest(result),
                            builder=str(Path(module.__file__).resolve()),
                            builder_sha256=digest(Path(module.__file__).read_bytes())))
        parent = result
    return parent, records


def build(output, presentation=False, arena_alias=False, arena_completion_safe=False,
          secret_sound_alias=False, return_fade=False, experimental_late_return_fade=False,
          release_lock=False, clean_stage_headers=False, score_card_cleanup=False,
          separate_enemy_projectiles=False, boss_prelude_rearm=False,
          later_lowhealth_timer=False, later_lowhealth_camera=False,
          title_glyph_read_window=False, title_glyph_retry_window=False,
          native_stage_records=False, soft_reset_cold_init=False,
          transition_palette_blanking=False, menu_open_map_hold=False,
          death_fade_white=False, menu_frame_reinstall=False,
          stage1_bronze_spike=False, arena_select_latch=False,
          cave_bonus_attribute_lut=False, menu_font_map_guard=False,
          boss_card_blanking=False,
          vblank_demo_gate=False, menu_close_attr=False, title_exit_palettes=False,
          opening_story_ffc1=False,
          stage01_story_exit=False):
    if menu_open_map_hold and not transition_palette_blanking:
        raise ValueError('menu-open map hold requires the transition-palette-blanking chain')
    if death_fade_white and not menu_open_map_hold:
        raise ValueError('death-fade white requires the menu-open-map-hold chain')
    if menu_frame_reinstall and not death_fade_white:
        raise ValueError('menu-frame reinstall requires the death-fade-white chain')
    if stage1_bronze_spike and not menu_frame_reinstall:
        raise ValueError('stage1 bronze spike requires the menu-frame-reinstall chain')
    if arena_select_latch and not stage1_bronze_spike:
        raise ValueError('arena select latch requires the stage1-bronze-spike chain')
    if cave_bonus_attribute_lut and not arena_select_latch:
        raise ValueError('cave-bonus attribute LUT fix requires the arena-select-latch chain')
    if menu_font_map_guard and not cave_bonus_attribute_lut:
        raise ValueError('menu font map guard requires the cave-bonus attribute LUT chain')
    if boss_card_blanking and not menu_font_map_guard:
        raise ValueError('boss card blanking requires the menu-font-map-guard chain')
    if vblank_demo_gate and not boss_card_blanking:
        raise ValueError('vblank demo gate requires the boss-card-blanking chain')
    if menu_close_attr and not vblank_demo_gate:
        raise ValueError('menu close attribute repair requires the vblank-demo-gate chain')
    if title_exit_palettes and not menu_close_attr:
        raise ValueError('title exit palettes requires the menu-close-attr chain')
    if opening_story_ffc1 and not title_exit_palettes:
        raise ValueError('opening story FFC1 fix requires the title-exit-palettes chain')
    if stage01_story_exit and not opening_story_ffc1:
        raise ValueError('stage01 story exit requires the opening-story-ffc1 chain')
    if transition_palette_blanking and not soft_reset_cold_init:
        raise ValueError('transition palette blanking requires the soft-reset cold-init chain')
    if soft_reset_cold_init and not native_stage_records:
        raise ValueError('soft-reset cold init requires the native stage-record chain')
    if native_stage_records and not (title_glyph_retry_window and clean_stage_headers):
        raise ValueError('native stage records require the exact title-retry chain')
    if title_glyph_read_window and title_glyph_retry_window:
        raise ValueError('title glyph experiments are mutually exclusive')
    if title_glyph_retry_window and not later_lowhealth_camera:
        raise ValueError('title glyph retry requires the exact low-health camera chain')
    if title_glyph_read_window and not later_lowhealth_camera:
        raise ValueError('title glyph read window requires the exact low-health camera chain')
    if later_lowhealth_camera and not later_lowhealth_timer:
        raise ValueError('low-health camera requires the exact Timer-yield chain')
    if later_lowhealth_timer and not boss_prelude_rearm:
        raise ValueError('later low-health compiler requires the exact boss-rearm chain')
    if boss_prelude_rearm and not separate_enemy_projectiles:
        raise ValueError('boss rearm requires the exact projectile chain')
    if separate_enemy_projectiles and not score_card_cleanup:
        raise ValueError('projectile separation requires the exact score-card chain')
    if score_card_cleanup and not clean_stage_headers:
        raise ValueError('score card cleanup requires clean stage headers')
    if clean_stage_headers and not release_lock:
        raise ValueError('clean stage headers requires the exact release-lock chain')
    if release_lock and not return_fade:
        raise ValueError('release lock re-pins the full return-fade chain only')
    if release_lock and experimental_late_return_fade:
        raise ValueError('release lock does not re-pin the late return fade chain')
    if experimental_late_return_fade and not return_fade:
        raise ValueError('late return fade requires explicit return fade chain')
    if return_fade and not secret_sound_alias:
        raise ValueError('return fade requires explicit secret sound alias chain')
    if secret_sound_alias and not arena_completion_safe:
        raise ValueError('secret sound alias requires explicit completion-safe chain')
    if arena_completion_safe and not arena_alias:
        raise ValueError('completion-safe chain requires explicit arena alias chain')
    if arena_alias and not presentation:
        raise ValueError('arena alias chain requires explicit presentation chain')
    output = output.resolve()
    if output.exists() or (ROOT / 'tmp').resolve() not in output.parents:
        raise ValueError('output must be fresh beneath repository tmp/')
    source = ROOT / 'palettes/penta_palettes_v097.yaml'
    source_bytes = source.read_bytes()
    document = yaml.safe_load(source_bytes)
    row = document['death_gameover_palette']['gameover_colors']
    encoded = b''.join(int(str(word), 16).to_bytes(2, 'little') for word in row)
    if encoded != gameover.NEW:
        raise ValueError('palette source differs from the reviewed color fix')
    document['death_gameover_palette']['gameover_colors'] = ['7FFF', '7FFF', '56B5', '294A']
    legacy_palette = ROOT / 'palettes/penta_palettes_restart_parent.yaml'
    parent_document = yaml.safe_load(legacy_palette.read_bytes())
    # Release v10 retunes the Stage-1 hazard row in v097 only; the restart
    # parent keeps the gold factory colors so r534 identity is unchanged.
    document['stage1_hazard_palettes'] = parent_document['stage1_hazard_palettes']
    if parent_document != document:
        raise ValueError('historical source profile differs outside the explicit Game Over row')
    output.mkdir(parents=True)
    parent_output = output / 'restart-source'
    restart.build(parent_output, legacy_palette)
    parent = (parent_output / 'candidate.gb').read_bytes()
    restart.verify_receipt(parent_output / 'build-receipt.json', parent, legacy_palette)
    records = []
    stock_path = ROOT / 'rom/Penta Dragon (J).gb'
    stock = stock_path.read_bytes()
    reported = None
    stages = [('sara-atomic', sara, lambda data: sara.build(data)),
              ('secret-stock-graphics', graphics, lambda data: graphics.build(data, stock)),
              ('secret-palette-source', secret_palette, secret_palette.build),
              ('gameover-accent', gameover, gameover.build),
              ('native-projectile-templates', projectiles,
               lambda data: projectiles.build(data, stock)),
              ('continue-input-after-visuals', continuation,
               lambda data: continuation.build(data, after_visuals=True))]
    for name, module, transform in stages:
        result = transform(parent)
        records.append(dict(name=name, parent_sha256=digest(parent),
                            candidate_sha256=digest(result),
                            builder=str(Path(module.__file__).resolve()),
                            builder_sha256=digest(Path(module.__file__).read_bytes())))
        parent = result
        if name == 'sara-atomic':
            reported = result
    if presentation:
        parent, presentation_records = presentation_chain(parent, reported, release_lock)
        records.extend(presentation_records)
    if arena_alias:
        parent, arena_records = arena_alias_chain(parent, completion_safe=arena_completion_safe,
                                                  release_lock=release_lock)
        records.extend(arena_records)
    if secret_sound_alias:
        import build_secret_sound_alias_fast_trial as secret_alias
        result = secret_alias.build(parent)
        if digest(result) != PINS[release_lock]['secret_alias']:
            raise ValueError('secret alias chain differs from experimental pin')
        records.append(dict(name='secret-sound-alias-fast', parent_sha256=digest(parent),
                            candidate_sha256=digest(result),
                            builder=str(Path(secret_alias.__file__).resolve()),
                            builder_sha256=digest(Path(secret_alias.__file__).read_bytes())))
        parent = result
    if return_fade:
        parent,return_records=return_fade_chain(parent, release_lock)
        records.extend(return_records)
    if experimental_late_return_fade:
        parent, late_records = late_return_fade_chain(parent)
        records.extend(late_records)
    if clean_stage_headers:
        import build_clean_stage_headers as clean_headers
        result = clean_headers.build(parent, stock)
        records.append(dict(name='clean-stage-headers', parent_sha256=digest(parent),
                            candidate_sha256=digest(result),
                            builder=str(Path(clean_headers.__file__).resolve()),
                            builder_sha256=digest(Path(clean_headers.__file__).read_bytes())))
        parent = result
    if score_card_cleanup:
        import build_score_oam_publish
        import build_score_attr_clear
        for name, module in [('score-oam-publish', build_score_oam_publish),
                             ('score-attribute-clear', build_score_attr_clear)]:
            result = module.build(parent)
            records.append(dict(name=name, parent_sha256=digest(parent),
                                candidate_sha256=digest(result),
                                builder=str(Path(module.__file__).resolve()),
                                builder_sha256=digest(Path(module.__file__).read_bytes())))
            parent = result
    if separate_enemy_projectiles:
        import build_enemy_projectile_palette as bullets
        result = bullets.build(parent)
        records.append(dict(name='enemy-projectile-palette', parent_sha256=digest(parent),
                            candidate_sha256=digest(result),
                            builder=str(Path(bullets.__file__).resolve()),
                            builder_sha256=digest(Path(bullets.__file__).read_bytes())))
        parent = result
    if boss_prelude_rearm:
        import build_boss_prelude_inline_rearm as rearm
        result = rearm.build(parent)
        records.append(dict(name='boss-prelude-rearm', parent_sha256=digest(parent),
                            candidate_sha256=digest(result),
                            builder=str(Path(rearm.__file__).resolve()),
                            builder_sha256=digest(Path(rearm.__file__).read_bytes())))
        parent = result
    if later_lowhealth_timer:
        import build_later_lowhealth_dispatch as lowhealth
        import build_later_compile_timer_yield as timer_yield
        for name, module in (('later-lowhealth-dispatch', lowhealth),
                             ('later-lowhealth-timer-yield', timer_yield)):
            result = module.build(parent)
            records.append(dict(name=name, parent_sha256=digest(parent),
                                candidate_sha256=digest(result),
                                builder=str(Path(module.__file__).resolve()),
                                builder_sha256=digest(Path(module.__file__).read_bytes())))
            parent = result
    if later_lowhealth_camera:
        import build_stage7_lowhealth_fastpath as fastpath
        import build_stage7_lowhealth_camera as camera
        for name, module in (('stage7-lowhealth-fastpath', fastpath),
                             ('stage7-lowhealth-camera', camera)):
            result = module.build(parent)
            records.append(dict(name=name, parent_sha256=digest(parent),
                                candidate_sha256=digest(result),
                                builder=str(Path(module.__file__).resolve()),
                                builder_sha256=digest(Path(module.__file__).read_bytes())))
            parent = result
    if title_glyph_read_window:
        import build_title_glyph_read_window as glyph_read
        result = glyph_read.build(parent)
        records.append(dict(name='title-glyph-read-window', parent_sha256=digest(parent),
                            candidate_sha256=digest(result),
                            builder=str(Path(glyph_read.__file__).resolve()),
                            builder_sha256=digest(Path(glyph_read.__file__).read_bytes())))
        parent = result
    if title_glyph_retry_window:
        import build_title_glyph_retry_window as glyph_retry
        result = glyph_retry.build(parent)
        records.append(dict(name='title-glyph-retry-window', parent_sha256=digest(parent),
                            candidate_sha256=digest(result),
                            builder=str(Path(glyph_retry.__file__).resolve()),
                            builder_sha256=digest(Path(glyph_retry.__file__).read_bytes())))
        parent = result
    if native_stage_records:
        # #54: restore the native bank-1 stage-record table/loader and move
        # the two colliding helpers to fixed-bank fill (cycle-identical).
        import build_native_stage_records as native_records
        result = native_records.build(parent, stock)
        records.append(dict(name='native-stage-records', parent_sha256=digest(parent),
                            candidate_sha256=digest(result),
                            builder=str(Path(native_records.__file__).resolve()),
                            builder_sha256=digest(Path(native_records.__file__).read_bytes())))
        parent = result
    if soft_reset_cold_init:
        # Post-ending soft reset: clear DF00-DFEF so the DX cold-boot init reruns.
        import build_soft_reset_cold_init as soft_reset
        result = soft_reset.build(parent, stock)
        records.append(dict(name='soft-reset-cold-init', parent_sha256=digest(parent),
                            candidate_sha256=digest(result),
                            builder=str(Path(soft_reset.__file__).resolve()),
                            builder_sha256=digest(Path(soft_reset.__file__).read_bytes())))
        parent = result
    if transition_palette_blanking:
        # #55/#83: CGB palette blanking/restore at stage fade-in and secret entry.
        import build_transition_palette_blanking as blanking
        result = blanking.build(parent, stock)
        records.append(dict(name='transition-palette-blanking', parent_sha256=digest(parent),
                            candidate_sha256=digest(result),
                            builder=str(Path(blanking.__file__).resolve()),
                            builder_sha256=digest(Path(blanking.__file__).read_bytes())))
        parent = result
    if menu_open_map_hold:
        # #81: clear FFC4 while the Select menu owns the window so a pending
        # packed-map commit cannot swap LCDC.3/.6 underneath it.
        import build_menu_open_map_hold as menu_hold
        result = menu_hold.build(parent, stock)
        records.append(dict(name='menu-open-map-hold', parent_sha256=digest(parent),
                            candidate_sha256=digest(result),
                            builder=str(Path(menu_hold.__file__).resolve()),
                            builder_sha256=digest(Path(menu_hold.__file__).read_bytes())))
        parent = result
    if death_fade_white:
        # #74: when gameplay death fade-out writes BGP=00, also white CGB CRAM.
        import build_death_fade_white as death_fade
        result = death_fade.build(parent, stock)
        records.append(dict(name='death-fade-white', parent_sha256=digest(parent),
                            candidate_sha256=digest(result),
                            builder=str(Path(death_fade.__file__).resolve()),
                            builder_sha256=digest(Path(death_fade.__file__).read_bytes())))
        parent = result
    if menu_frame_reinstall:
        # #73: reinstall the static 00:212E pause-menu chrome into C4E0 before 1F60.
        import build_menu_frame_reinstall as menu_frame
        result = menu_frame.build(parent, stock)
        records.append(dict(name='menu-frame-reinstall', parent_sha256=digest(parent),
                            candidate_sha256=digest(result),
                            builder=str(Path(menu_frame.__file__).resolve()),
                            builder_sha256=digest(Path(menu_frame.__file__).read_bytes())))
        parent = result
    if stage1_bronze_spike:
        # Stage-1 body/connectors/caps join the weathered-bronze BG7 teeth row.
        import build_stage1_bronze_spike_v10 as bronze_spike
        result = bronze_spike.build(parent, stock)
        records.append(dict(name='stage1-bronze-spike', parent_sha256=digest(parent),
                            candidate_sha256=digest(result),
                            builder=str(Path(bronze_spike.__file__).resolve()),
                            builder_sha256=digest(Path(bronze_spike.__file__).read_bytes())))
        parent = result
    if arena_select_latch:
        # #34: arena-only VBlank Select-edge latch delivered at the gameplay poll.
        import build_arena_select_latch as select_latch
        result = select_latch.build(parent, stock)
        records.append(dict(name='arena-select-latch', parent_sha256=digest(parent),
                            candidate_sha256=digest(result),
                            builder=str(Path(select_latch.__file__).resolve()),
                            builder_sha256=digest(Path(select_latch.__file__).read_bytes())))
        parent = result
    if cave_bonus_attribute_lut:
        # #91: keep B=$C6 (cave LUT page) when 15:4900 returns into the D400 translator.
        import build_cave_bonus_attribute_lut as cave_lut
        result = cave_lut.build(parent, stock)
        records.append(dict(name='cave-bonus-attribute-lut', parent_sha256=digest(parent),
                            candidate_sha256=digest(result),
                            builder=str(Path(cave_lut.__file__).resolve()),
                            builder_sha256=digest(Path(cave_lut.__file__).read_bytes())))
        parent = result
    if menu_font_map_guard:
        # #94: load only the 2 KiB card font at the title->menu 109E sites; keep the BG maps.
        import build_menu_font_map_guard as font_guard
        result = font_guard.build(parent, stock)
        records.append(dict(name='menu-font-map-guard', parent_sha256=digest(parent),
                            candidate_sha256=digest(result),
                            builder=str(Path(font_guard.__file__).resolve()),
                            builder_sha256=digest(Path(font_guard.__file__).read_bytes())))
        parent = result
    if boss_card_blanking:
        # #97: hide the bonus-exit BOSS ?? card load behind black CGB palettes (mirrors 00:0A16).
        import build_boss_card_blanking as boss_card
        result = boss_card.build(parent, stock)
        records.append(dict(name='boss-card-blanking', parent_sha256=digest(parent),
                            candidate_sha256=digest(result),
                            builder=str(Path(boss_card.__file__).resolve()),
                            builder_sha256=digest(Path(boss_card.__file__).read_bytes())))
        parent = result
    if vblank_demo_gate:
        # #52: exact-cycle demo-gated P2 (HL merge); attract timing unchanged, gameplay VBlank shorter.
        import build_vblank_demo_gate as vblank_gate
        result = vblank_gate.build(parent, stock)
        records.append(dict(name='vblank-demo-gate', parent_sha256=digest(parent),
                            candidate_sha256=digest(result),
                            builder=str(Path(vblank_gate.__file__).resolve()),
                            builder_sha256=digest(Path(vblank_gate.__file__).read_bytes())))
        parent = result
    if menu_close_attr:
        # Track B: repaint the window attribute rows the item menu clobbered, at menu close.
        import build_menu_close_attr as menu_close
        result = menu_close.build(parent, stock)
        records.append(dict(name='menu-close-attr', parent_sha256=digest(parent),
                            candidate_sha256=digest(result),
                            builder=str(Path(menu_close.__file__).resolve()),
                            builder_sha256=digest(Path(menu_close.__file__).read_bytes())))
        parent = result
    if title_exit_palettes:
        # Correct the initial title footer and hide the transition from the title to the banner.
        import build_title_exit_palettes as title_exit
        result = title_exit.build(parent, stock)
        records.append(dict(name='title-exit-palettes', parent_sha256=digest(parent),
                            candidate_sha256=digest(result),
                            builder=str(Path(title_exit.__file__).resolve()),
                            builder_sha256=digest(Path(title_exit.__file__).read_bytes())))
        parent = result
    if opening_story_ffc1:
        # Clear FFC1 on OPENING START (D880=$15) so per-picture story palettes load on every path.
        import build_opening_story_ffc1 as opening_story
        result = opening_story.build(parent, stock)
        records.append(dict(name='opening-story-ffc1', parent_sha256=digest(parent),
                            candidate_sha256=digest(result),
                            builder=str(Path(opening_story.__file__).resolve()),
                            builder_sha256=digest(Path(opening_story.__file__).read_bytes())))
        parent = result
    if stage01_story_exit:
        # Clear leftover story attributes on the real-story exit before STAGE 01.
        import build_stage01_story_exit as stage01
        result = stage01.build(parent, stock)
        records.append(dict(name='stage01-story-exit', parent_sha256=digest(parent),
                            candidate_sha256=digest(result),
                            builder=str(Path(stage01.__file__).resolve()),
                            builder_sha256=digest(Path(stage01.__file__).read_bytes())))
        parent = result
    if source.read_bytes() != source_bytes:
        raise ValueError('palette source changed during construction')
    (output / 'candidate.gb').write_bytes(parent)
    receipt = dict(schema='penta-stream-regressions-source-v1',
                   candidate_sha256=digest(parent), original_sha256=digest(stock),
                   palette_source=str(source), palette_sha256=digest(source_bytes),
                   derived_parent_palette_sha256=digest(legacy_palette.read_bytes()),
                   historical_palette_change='gameover_colors reset to exact gray parent before final purple overlay; stage1_hazard_palettes keep the gold factory parent, with the v10 bronze overlay applied after menu-frame-reinstall',
                   restart_receipt_sha256=digest((parent_output / 'build-receipt.json').read_bytes()),
                   stages=records, retained_candidate_inputs=False, release_qualified=False)
    # Includes transitive assembler/overlay helpers, not just direct imports.
    receipt['loaded_project_python_sources'] = {
        str(path.relative_to(ROOT)): digest(path.read_bytes())
        for module in tuple(sys.modules.values())
        if getattr(module, '__file__', None)
        for path in [Path(module.__file__).resolve()]
        if path.suffix == '.py' and ROOT in path.parents and path.is_file()
    }
    receipt['entrypoint_sha256'] = digest(Path(__file__).read_bytes())
    receipt['experimental_presentation_chain'] = presentation
    receipt['experimental_arena_alias_chain'] = arena_alias
    receipt['experimental_arena_completion_safe_chain'] = arena_completion_safe
    receipt['experimental_secret_sound_alias_chain'] = secret_sound_alias
    receipt['experimental_return_fade_chain'] = return_fade
    receipt['experimental_late_return_fade_chain'] = experimental_late_return_fade
    receipt['release_lock_chain'] = release_lock
    receipt['experimental_clean_stage_headers'] = clean_stage_headers
    receipt['experimental_score_card_cleanup'] = score_card_cleanup
    receipt['experimental_separate_enemy_projectiles'] = separate_enemy_projectiles
    receipt['experimental_boss_prelude_rearm'] = boss_prelude_rearm
    receipt['experimental_later_lowhealth_timer'] = later_lowhealth_timer
    receipt['experimental_later_lowhealth_camera'] = later_lowhealth_camera
    receipt['experimental_title_glyph_read_window'] = title_glyph_read_window
    receipt['experimental_title_glyph_retry_window'] = title_glyph_retry_window
    receipt['native_stage_records'] = native_stage_records
    receipt['soft_reset_cold_init'] = soft_reset_cold_init
    receipt['transition_palette_blanking'] = transition_palette_blanking
    receipt['menu_open_map_hold'] = menu_open_map_hold
    receipt['death_fade_white'] = death_fade_white
    receipt['menu_frame_reinstall'] = menu_frame_reinstall
    receipt['stage1_bronze_spike'] = stage1_bronze_spike
    receipt['arena_select_latch'] = arena_select_latch
    receipt['cave_bonus_attribute_lut'] = cave_bonus_attribute_lut
    receipt['menu_font_map_guard'] = menu_font_map_guard
    receipt['boss_card_blanking'] = boss_card_blanking
    receipt['vblank_demo_gate'] = vblank_demo_gate
    receipt['menu_close_attr'] = menu_close_attr
    receipt['title_exit_palettes'] = title_exit_palettes
    receipt['stage01_story_exit'] = stage01_story_exit
    receipt['opening_story_ffc1'] = opening_story_ffc1
    if release_lock:
        # #34 is closed by the arena-select-latch stage (the old select buffer stays out).
        receipt['deferred_issues'] = [] if arena_select_latch else [34]
    if secret_sound_alias:
        receipt['qualification_warning'] = 'Secret low-health audio comparison fails; experimental construction only, not deployment approval.'
    if return_fade:
        receipt['qualification_warning'] = 'Exact trial16 construction only. Bounded return audio passes do not qualify title timing, all routes or hardware; not deployment approval.'
    if experimental_late_return_fade:
        receipt['allocation_review_complete'] = False
        receipt['qualification_warning'] = (
            'Exact46eb experimental construction only. Fixed-ROM 00CF..00E0 allocation '
            'is not globally qualified; 414 full-route audio sample frames differ '
            'from the native-fade control. Broader routes and hardware remain '
            'unqualified; not deployment approval.')
    if later_lowhealth_timer:
        receipt['qualification_warning'] = (
            'Experimental issue59 low-health compiler trial03. Full-route audio '
            'and default Stage7 route comparisons remain unresolved; source '
            'reproduction is not release qualification or deployment approval.')
    if later_lowhealth_camera:
        receipt['qualification_warning'] = (
            'Experimental issue59/66 camera candidate: sampled visible maps and '
            'settled patrol cadence pass; native-start timing and full-route audio '
            'remain unresolved. Not release qualification or deployment approval.')
    (output / 'build-receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    return receipt


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--presentation', action='store_true',
                        help='include the exact experimental presentation/star chain; not release promotion')
    parser.add_argument('--arena-alias', action='store_true',
                        help='with --presentation, include experimental #27 graphics-owner repair')
    parser.add_argument('--arena-completion-safe', action='store_true',
                        help='with --presentation --arena-alias, use direct scene resolution and preserve legacy completion; not release promotion')
    parser.add_argument('--secret-sound-alias', action='store_true',
                        help='requires all arena flags; experimental #26 low-health secret copier fix; audio NOT qualified')
    parser.add_argument('--return-fade', action='store_true',
                        help='requires all preceding chain flags; reproduce exact experimental return trial16, not release promotion')
    parser.add_argument('--experimental-late-return-fade', action='store_true',
                        help='requires --return-fade; reproduce46eb for offline testing; fixed-ROM allocation unqualified')
    parser.add_argument('--release-lock', action='store_true',
                        help='requires --return-fade; defer #14 and #34 with re-pinned downstream stages')
    parser.add_argument('--clean-stage-headers', action='store_true',
                        help='with --release-lock, isolate native stage data from live DX helpers (#54); experimental')
    parser.add_argument('--score-card-cleanup', action='store_true',
                        help='requires --clean-stage-headers; clear stale boss sprites and attributes on score cards (#60)')
    parser.add_argument('--separate-enemy-projectiles', action='store_true',
                        help='requires --score-card-cleanup; enemy bullets use stable red OBJ3, independent of weapon OBJ0 (#57)')
    parser.add_argument('--boss-prelude-rearm', action='store_true',
                        help='requires --separate-enemy-projectiles; rearm scene setup after miniboss history (#27/#59), experimental')
    parser.add_argument('--later-lowhealth-timer', action='store_true',
                        help='requires --boss-prelude-rearm; experimental #59 compiler with Timer service; not release promotion')
    parser.add_argument('--later-lowhealth-camera', action='store_true',
                        help='requires --later-lowhealth-timer; experimental Stage7 alias/camera correction, not release promotion')
    parser.add_argument('--title-glyph-read-window', action='store_true',
                        help='requires --later-lowhealth-camera; guard returned-title footer VRAM predicates (#8), experimental')
    parser.add_argument('--title-glyph-retry-window', action='store_true',
                        help='requires --later-lowhealth-camera; retry blocked footer predicate while preserving successful-path timing (#8), experimental')
    parser.add_argument('--native-stage-records', action='store_true',
                        help='requires --title-glyph-retry-window; restore the native bank-1 stage records/loader and move the colliding helpers (#54)')
    parser.add_argument('--soft-reset-cold-init', action='store_true',
                        help='requires --native-stage-records; clear DF00-DFEF on the post-ending soft reset so DX cold init reruns')
    parser.add_argument('--transition-palette-blanking', action='store_true',
                        help='requires --soft-reset-cold-init; CGB palette blanking/restore at stage fade-in and secret entry (#55, #83)')
    parser.add_argument('--menu-open-map-hold', action='store_true',
                        help='requires --transition-palette-blanking; clear FFC4 while the Select menu owns the window (#81)')
    parser.add_argument('--death-fade-white', action='store_true',
                        help='requires --menu-open-map-hold; white CGB palettes when the gameplay death fade hits BGP=00 (#74)')
    parser.add_argument('--menu-frame-reinstall', action='store_true',
                        help='requires --death-fade-white; reinstall the static pause-menu chrome before 1F60 (#73)')
    parser.add_argument('--stage1-bronze-spike', action='store_true',
                        help='requires --menu-frame-reinstall; Stage-1 spike body/connectors/caps use the weathered-bronze BG7 row')
    parser.add_argument('--arena-select-latch', action='store_true',
                        help='requires --stage1-bronze-spike; boss-arena VBlank Select-edge latch delivered at the gameplay poll (#34)')
    parser.add_argument('--cave-bonus-attribute-lut', action='store_true',
                        help='requires --stage1-bronze-spike; keep the cave attribute LUT page in B on the first D400 translator call (#91)')
    parser.add_argument('--menu-font-map-guard', action='store_true',
                        help='requires --cave-bonus-attribute-lut; title->menu card font load stops overwriting the BG maps (#94)')
    parser.add_argument('--boss-card-blanking', action='store_true',
                        help='requires --menu-font-map-guard; bonus-exit BOSS ?? card load hidden behind black CGB palettes (#97)')
    parser.add_argument('--vblank-demo-gate', action='store_true',
                        help='requires --boss-card-blanking; exact-cycle demo-gated VBlank fast path (#52)')
    parser.add_argument('--menu-close-attr', action='store_true',
                        help='requires --vblank-demo-gate; repaint menu-clobbered window attribute rows at menu close')
    parser.add_argument('--title-exit-palettes', action='store_true',
                        help='requires --menu-close-attr; correct initial title footer and black out the title exit')
    parser.add_argument('--opening-story-ffc1', action='store_true',
                        help='requires --title-exit-palettes; clear FFC1 on OPENING START so story palettes load on every path')
    parser.add_argument('--stage01-story-exit', action='store_true',
                        help='requires --opening-story-ffc1; clear leftover story attributes before the STAGE 01 splash')
    args = parser.parse_args()
    print(json.dumps(build(args.output, presentation=args.presentation, arena_alias=args.arena_alias,
                           arena_completion_safe=args.arena_completion_safe,
                           secret_sound_alias=args.secret_sound_alias,
                           return_fade=args.return_fade,
                           experimental_late_return_fade=args.experimental_late_return_fade,
                           release_lock=args.release_lock,
                           clean_stage_headers=args.clean_stage_headers,
                           score_card_cleanup=args.score_card_cleanup,
                           separate_enemy_projectiles=args.separate_enemy_projectiles,
                           boss_prelude_rearm=args.boss_prelude_rearm,
                           later_lowhealth_timer=args.later_lowhealth_timer,
                           later_lowhealth_camera=args.later_lowhealth_camera,
                           title_glyph_read_window=args.title_glyph_read_window,
                           title_glyph_retry_window=args.title_glyph_retry_window,
                           native_stage_records=args.native_stage_records,
                           soft_reset_cold_init=args.soft_reset_cold_init,
                           transition_palette_blanking=args.transition_palette_blanking,
                           menu_open_map_hold=args.menu_open_map_hold,
                           death_fade_white=args.death_fade_white,
                           menu_frame_reinstall=args.menu_frame_reinstall,
                           stage1_bronze_spike=args.stage1_bronze_spike,
                           arena_select_latch=args.arena_select_latch,
                           cave_bonus_attribute_lut=args.cave_bonus_attribute_lut,
                           menu_font_map_guard=args.menu_font_map_guard,
                           boss_card_blanking=args.boss_card_blanking,
                           vblank_demo_gate=args.vblank_demo_gate,
                           menu_close_attr=args.menu_close_attr,
                           title_exit_palettes=args.title_exit_palettes,
                           opening_story_ffc1=args.opening_story_ffc1,
                           stage01_story_exit=args.stage01_story_exit), indent=2))
