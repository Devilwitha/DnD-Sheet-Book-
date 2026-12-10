"""Berittener Kampf nach SRD 5.1 (core/game_mounts.py): Aufsitzen und Absitzen, gelenkte und eigenständige Reittiere,
Stürze vom Reittier, Gelegenheitsangriffe auf ein Gespann und das Gespann auf der Karte."""
from core import class_features as cf, conditions
from core.character import Character
from core.enemy import ALLY, Enemy, enemy_from_data
from tests.test_class_features import FixedRng, goblin, hero, session, turn_of
from tests.test_terrain_rules import paint
from utils import formats
from utils.data_manager import ENEMY_DATA
from utils.map_actions import reachable_tiles


def steed(name='Schlachtross', kind='Warhorse', faction=ALLY):
    return enemy_from_data(name, dict(ENEMY_DATA[kind], faction=faction, loot=[], xp=0))


def names(gm):
    return [n for _r, n in gm.initiative_order]


def mounted(kind='Warhorse', mode=0):
    kira, horse = hero(), steed(kind=kind)
    gm = session((kira, (2, 2)), (horse, (2, 3)))
    result = gm.use_feature('Kira', 'mount', mode, (2, 3))
    assert result['success'], result
    return gm, kira, horse


def test_mounting_costs_half_speed_and_the_controlled_mount_moves_in_the_riders_turn():
    gm, kira, horse = mounted()
    tile = gm.map_data['tiles'][(2, 3)]
    assert tile['object'] == 'Kira' and tile['mount'] == 'Schlachtross' and gm.map_data['tiles'][(2, 2)]['object'] is None
    assert gm.find_object_pos('Schlachtross') == (2, 3) and names(gm) == ['Kira']
    state = gm.turn_action_state
    assert state['movement_left'] == 12 and state['own_movement'] == gm.movement_tiles(kira) - 3
    assert state['riding'] == 'Schlachtross' and cf.effect(kira, cf.MOUNTED)['target'] == 'Schlachtross'
    keys = [e['key'] for e in cf.actions(kira)]
    assert 'mount' not in keys and keys[-4:] == ['dismount', 'mount_dash', 'mount_disengage', 'mount_dodge']
    ok, _ = gm.move_object('Kira', (2, 10))
    assert ok and gm.find_object_pos('Schlachtross') == (2, 10) and state['movement_left'] == 5
    assert gm.use_feature('Kira', 'mount_dash')['success'] and state['movement_left'] == 17
    assert not gm.use_feature('Kira', 'mount_dodge')['success']  # nur eine Aktion des Reittiers pro Zug
    paint(gm, [(1, 10)], 'grube')
    assert not gm.use_feature('Kira', 'dismount', None, (1, 10))['success']  # nicht freiwillig in die Grube
    result = gm.use_feature('Kira', 'dismount', None, (3, 10))
    assert result['success'] and gm.find_object_pos('Kira') == (3, 10)
    assert gm.map_data['tiles'][(2, 10)]['object'] == 'Schlachtross' and 'mount' not in gm.map_data['tiles'][(2, 10)]
    assert state['movement_left'] == 0 and 'riding' not in state and cf.effect(kira, cf.MOUNTED) is None
    assert names(gm) == ['Schlachtross', 'Kira']  # handelt erst in der nächsten Runde wieder selbst
    gm.end_turn()
    assert gm.get_current_turn_info()['name'] == 'Schlachtross'


def small_hero(name='Pip'):
    pip = Character(name, 'Halbling (Leichtfuß)', 'Schurke')
    pip.initialize_character()
    return pip


def test_the_mount_must_be_willing_adjacent_and_a_size_larger():
    kira, pip, pony, wolf, horse = hero(), small_hero(), steed('Pony', 'Pony'), steed('Wolf', 'Wolf', 'foe'), steed()
    gm = session((kira, (2, 2)), (pip, (1, 1)), (pony, (2, 3)), (wolf, (3, 2)), (horse, (2, 7)))
    assert 'zu klein' in gm.use_feature('Kira', 'mount', 0, (2, 3))['reason']
    assert 'williges' in gm.use_feature('Kira', 'mount', 0, (3, 2))['reason']
    assert 'nicht neben' in gm.use_feature('Kira', 'mount', 0, (2, 7))['reason']
    assert 'Helden' in gm.use_feature('Kira', 'mount', 0, (1, 1))['reason']
    gm.map_data['tiles'][(2, 7)]['object'], gm.map_data['tiles'][(1, 2)]['object'] = None, 'Schlachtross'
    gm.turn_action_state['movement_left'] = 2
    assert 'halbe Bewegung' in gm.use_feature('Kira', 'mount', 0, (1, 2))['reason']
    turn_of(gm, 'Pip')
    assert gm.use_feature('Pip', 'mount', 0, (1, 2))['success']
    assert 'sitzt schon' in gm.mount_problem(pip, pony, dm_override=True)
    assert 'Dieses Merkmal' in gm.use_feature('Pip', 'mount', 0, (2, 3))['reason']  # beritten: kein Aufsitzen
    pip2, pony2 = small_hero('Tilly'), steed('Pony', 'Pony')
    gm = session((pip2, (0, 0)), (pony2, (0, 1)))
    assert gm.use_feature('Tilly', 'mount', 0, (0, 1))['success']  # klein reitet mittelgroß


def test_an_independent_mount_keeps_its_turn_and_carries_the_rider():
    gm, kira, horse = mounted(mode=1)
    assert names(gm) == ['Kira', 'Schlachtross'] and gm.turn_action_state['movement_left'] == 0
    assert cf.effect(kira, cf.MOUNTED).get('independent')
    assert [e['key'] for e in cf.actions(kira)][-1] == 'dismount'
    gm.end_turn()
    assert gm.get_current_turn_info()['name'] == 'Schlachtross'
    ok, _ = gm.move_object('Schlachtross', (5, 8))
    assert ok and gm.find_object_pos('Kira') == (5, 8) == gm.find_object_pos('Schlachtross')
    gm.end_turn()
    state = gm.turn_action_state
    assert gm.get_current_turn_info()['name'] == 'Kira'
    assert state['movement_left'] == 0 and state['own_movement'] == gm.movement_tiles(kira)
    assert not gm.move_object('Kira', (5, 9))[0]


def test_a_knocked_down_rider_saves_or_falls_and_a_falling_mount_throws_the_rider():
    gm, kira, horse = mounted()
    conditions.add(kira, 'prone')
    gm.check_mounts(FixedRng(20))
    assert gm.mount_of('Kira') == 'Schlachtross' and not conditions.has(kira, 'prone')
    conditions.add(kira, 'prone')
    gm.check_mounts(FixedRng(1))
    assert gm.mount_of('Kira') is None and conditions.has(kira, 'prone')
    assert gm.find_object_pos('Kira') != gm.find_object_pos('Schlachtross') and 'Schlachtross' in names(gm)
    assert any(e['type'] == 'mount' for e in gm.terrain_events)

    gm, kira, horse = mounted()
    conditions.add(horse, 'prone')
    gm.check_mounts()
    assert gm.mount_of('Kira') is None and not conditions.has(kira, 'prone') and gm.reaction_used(kira)
    gm, kira, horse = mounted()
    gm.use_reaction(kira)
    conditions.add(horse, 'stunned')
    gm.check_mounts()
    assert gm.mount_of('Kira') is None and conditions.has(kira, 'prone')
    gm, kira, horse = mounted()
    kira.hit_points = 0
    gm.check_mounts()
    assert gm.mount_of('Kira') is None and gm.find_object_pos('Kira') != (2, 3)
    kira.hit_points = kira.max_hit_points
    conditions.long_rest(kira)
    assert not conditions.has(kira, 'prone')  # nach acht Stunden Rast liegt niemand mehr


def test_rider_and_mount_part_when_one_of_them_falls():
    worg, gob = steed('Worg', 'Worg', faction='foe'), goblin(hp=7)
    kira = hero(weapon='Langschwert')
    gm = session((kira, (0, 0)), (worg, (4, 4)), (gob, (4, 6)))
    ok, text = gm.place_object(gob.name, (4, 4))
    assert ok and 'sitzt auf Worg auf' in text and gm.map_data['tiles'][(4, 4)]['mount'] == 'Worg'
    assert 'Worg' not in names(gm)
    worg.hp = 0
    gm.handle_character_death('Worg')
    tile = gm.map_data['tiles'][(4, 4)]
    assert tile['object'] == gob.name and 'mount' not in tile and gm.mount_of(gob.name) is None
    assert gm.reaction_used(gob)  # mit der Reaktion abgesprungen

    worg = steed('Worg', 'Worg', faction='foe')
    gob = goblin(hp=7)
    gm = session((kira, (0, 0)), (worg, (4, 4)), (gob, (4, 5)))
    gm.place_object(gob.name, (4, 4))
    gob.hp = 0
    gm.handle_character_death(gob.name)
    assert gm.map_data['tiles'][(4, 4)]['object'] == 'Worg' and 'Worg' in names(gm)


def test_opportunity_attacks_on_a_moving_stack_hit_the_easier_target():
    kira, horse, gob = hero(), steed(), goblin()
    gm = session((kira, (2, 2)), (horse, (2, 3)), (gob, (1, 4)))
    gm.use_feature('Kira', 'mount', 0, (2, 3))
    ok, _ = gm.move_object('Kira', (2, 8), rng=FixedRng(15))
    events = gm.last_move['events']
    assert ok and [e['target'] for e in events] == ['Schlachtross']  # RK 11 statt 13
    assert gm.find_object_pos('Kira') == (2, 8) == gm.find_object_pos('Schlachtross')


def test_shoving_the_mount_drags_the_rider_who_must_keep_the_saddle():
    gm, kira, horse = mounted()
    ogre = goblin('Oger', hp=60)
    gm.enemies.append(ogre)
    gm.map_data['tiles'][(2, 4)]['object'] = 'Oger'
    assert gm.push_away(ogre, horse, 1) == 1 and gm.find_object_pos('Schlachtross') == (2, 2)
    assert gm.mount_of('Kira') == 'Schlachtross' or (conditions.has(kira, 'prone') and gm.find_object_pos('Kira'))
    gm, kira, horse = mounted()
    gm.jostled('Schlachtross', FixedRng(20))
    assert gm.mount_of('Kira') == 'Schlachtross'
    gm.jostled('Schlachtross', FixedRng(1))
    assert gm.mount_of('Kira') is None and conditions.has(kira, 'prone')
    gm, kira, horse = mounted()
    gm.enemies.append(ogre)
    gm.map_data['tiles'][(2, 4)]['object'] = 'Oger'
    assert gm.push_away(ogre, kira, 1) == 1  # der Reiter wird vom Reittier gestoßen
    gm.check_mounts()
    assert gm.mount_of('Kira') is None and gm.map_data['tiles'][(2, 3)]['object'] == 'Schlachtross'
    assert gm.find_object_pos('Kira') == (2, 2)


def test_a_flying_mount_carries_its_rider_over_pits_and_water():
    gm, kira, griffon = mounted('Griffon')
    paint(gm, [(2, 4), (2, 5)], 'abgrund')
    paint(gm, [(2, 6)], 'tiefwasser')
    assert gm.move_profile(kira).get('air') and gm.aloft(kira)
    reach = reachable_tiles(gm.map_data, (2, 3), gm.turn_action_state['movement_left'], gm.move_profile(kira))
    assert (2, 5) in reach
    ok, _ = gm.move_object('Kira', (2, 5))
    assert ok and kira.hit_points == kira.max_hit_points and griffon.hp == griffon.max_hp
    gm.move_object('Kira', (2, 6))
    assert not gm.underwater(kira)
    gm.move_object('Kira', (2, 4))
    conditions.add(griffon, 'restrained')
    gm.after_terrain_move(FixedRng(1))
    assert griffon.hp < griffon.max_hp and kira.hit_points < kira.max_hit_points  # beide stürzen


def test_the_stack_survives_saving_syncing_and_dm_moves():
    gm, kira, horse = mounted()
    tile = formats._tile({'type': 'Floor', 'object': 'Kira', 'mount': 'Schlachtross'})
    assert tile['mount'] == 'Schlachtross'
    assert 'mount' not in formats._tile({'type': 'Floor', 'object': None, 'mount': 'Schlachtross'})
    assert Enemy.from_dict(horse.to_dict()).size == 'Large'
    effects = formats._active_effects([{'name': 'Beritten', 'rounds': 100000, 'feature': cf.MOUNTED,
                                        'target': 'Schlachtross', 'independent': True}])
    assert effects[0]['independent'] and effects[0]['target'] == 'Schlachtross'
    snap = gm.capture_snapshot()
    gm.mounts = {}
    gm.restore_snapshot(snap)
    assert gm.mount_of('Kira') == 'Schlachtross'
    assert [f.name for f, _p in gm.figures_at([(2, 3)])] == ['Kira', 'Schlachtross']
    ok, _ = gm.move_object('Kira', (6, 6), dm_override=True)
    assert ok and gm.find_object_pos('Schlachtross') == (6, 6)
    ok, _ = gm.place_object('Kira', (0, 0))
    assert ok and gm.mount_of('Kira') is None and gm.map_data['tiles'][(6, 6)]['object'] == 'Schlachtross'
    assert 'Schlachtross' in names(gm)
    ok, text = gm.place_object('Kira', (6, 6))
    assert ok and gm.mount_of('Kira') == 'Schlachtross'


def test_the_controlled_mount_shares_the_riders_turn_effects():
    gm, kira, horse = mounted()
    gm.use_reaction(horse)
    conditions.add(horse, 'poisoned', 1)
    gm.end_turn()
    assert gm.get_current_turn_info()['name'] == 'Kira'  # das Reittier hat keinen eigenen Zug
    assert not gm.reaction_used(horse) and not conditions.has(horse, 'poisoned')


def test_single_target_spells_hit_one_of_the_stack_and_can_aim_at_the_mount():
    from tests.test_spells_in_combat import caster
    lyra = caster(spells_known={0: ['Feuerpfeil'], 1: ['Heilendes Wort']}, cls='Kleriker')
    worg, gob = steed('Worg', 'Worg', faction='foe'), goblin(hp=30)
    gm = session((lyra, (0, 0)), (worg, (0, 4)), (gob, (0, 5)))
    gm.place_object(gob.name, (0, 4))
    lyra.spells = {0: ['Feuerpfeil']}
    result = gm.cast_spell_action('Lyra', 'Feuerpfeil', 0, (0, 4), rng=FixedRng(20))
    assert result['success'] and [r['name'] for r in result['results']] == [gob.name]
    gm.turn_action_state.update(action_used=False, attacks_left=1)
    gm.focus_name = 'Worg'
    result = gm.cast_spell_action('Lyra', 'Feuerpfeil', 0, (0, 4), rng=FixedRng(20))
    assert result['success'] and [r['name'] for r in result['results']] == ['Worg']
    assert getattr(gm, 'focus_name', None) is None  # gilt nur für diese Handlung
    kira, horse = hero(), steed()
    gm = session((kira, (2, 2)), (horse, (2, 3)))
    gm.use_feature('Kira', 'mount', 0, (2, 3))
    assert gm.figure_on((2, 3)).name == 'Kira'
    gm.focus_name = 'Schlachtross'
    assert gm.figure_on((2, 3)).name == 'Schlachtross'
    gm.focus_name = None
    assert gm.figure_on((2, 3), lambda f: not isinstance(f, Character)).name == 'Schlachtross'


def test_a_loaded_session_rebuilds_the_stack_and_initiative_skips_controlled_mounts():
    gm, kira, horse = mounted()
    gm.mounts = {}
    gm.rebuild_mounts()
    assert gm.ride_of('Kira') == {'mount': 'Schlachtross', 'mode': 'gelenkt'}
    gm.roll_initiative_for_all()
    assert 'Schlachtross' not in names(gm) and 'Kira' in names(gm)
