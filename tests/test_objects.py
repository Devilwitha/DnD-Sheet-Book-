"""Gegenstände nach SRD 5.1 (core/objects.py, core/game_objects.py): RK und TP, Schlösser knacken und aufbrechen,
Türen und Möbel zerschlagen, Klopfen und Arkanes Schloss."""
from core import loot, map_look, objects
from tests.test_class_features import FixedRng, hero, session
from tests.test_spells_in_combat import caster
from tests.test_terrain_rules import give
from utils.formats import decode_map, encode_map
from utils.map_actions import reachable_tiles


def door_at(gm, pos, **fields):
    tile = gm.map_data['tiles'][pos]
    tile.update({'type': 'Door', 'open': False, **fields})
    return tile


def furniture_at(gm, pos, kind, **fields):
    tile = gm.map_data['tiles'][pos]
    tile['furniture'] = {'type': kind, 'is_mimic': False, **fields}
    return tile


def test_objects_have_armor_class_by_material_and_hit_points_by_size():
    assert objects.stats({'type': 'Door'}) == {'ac': 15, 'hp': 18, 'material': 'Holz', 'size': 'Medium',
                                               'resilient': True}
    chest = {'type': 'Floor', 'furniture': {'type': 'chest'}}
    assert objects.stats(chest)['ac'] == 15 and objects.stats(chest)['hp'] == 10
    statue = {'type': 'Floor', 'furniture': {'type': 'statue'}}
    assert objects.stats(statue)['ac'] == 17 and objects.stats(statue)['hp'] == 27
    assert objects.stats({'type': 'Floor', 'furniture': {'type': 'chair'}})['hp'] == 3
    assert objects.stats({'type': 'Floor', 'furniture': {'type': 'rug'}}) is None
    assert 'RK' not in map_look.describe(chest, dm=False)  # gewöhnliche Truhe: kein Zusatz
    chest['furniture']['locked'] = True
    assert map_look.describe(chest, dm=False) == ('Truhe: verschlossen. Benutzen (daneben stehen): mit Diebeswerkzeug '
                                                  'knacken, aufbrechen (Stärke) oder zerschlagen. Holz: RK 15, 10 TP, '
                                                  'immun gegen Gift und psychischen Schaden.')
    assert 'Schloss: SG 15. Holz: RK 15, 10 TP' in map_look.describe(chest, dm=True)  # SG nur für die Spielleitung


def test_a_locked_door_blocks_the_way_until_the_lock_is_picked():
    kira = hero()
    give(kira, 'Diebeswerkzeug')
    gm = session((kira, (2, 1)))
    door = door_at(gm, (2, 2), locked=True)
    assert (2, 2) not in reachable_tiles(gm.map_data, (2, 1), 6, gm.move_profile(kira))
    ok, text = gm.toggle_door('Kira', (2, 2))
    assert not ok and 'verschlossen' in text
    keys = [key for key, _text in objects.choices(door)]
    assert keys == [objects.PICK, objects.FORCE, objects.SMASH] and objects.needs_choice(objects.choices(door))
    ok, text = gm.pick_lock('Kira', (2, 2), FixedRng(1))
    assert ok and 'nicht auf' in text and door['locked'] and not gm.action_ready()
    gm.turn_action_state.update(action_used=False, attacks_left=1)
    ok, text = gm.pick_lock('Kira', (2, 2), FixedRng(20))
    assert ok and 'knackt' in text and not door.get('locked')
    assert objects.choices(door) == [(objects.TOGGLE, 'Öffnen')] and not objects.needs_choice(objects.choices(door))
    assert gm.toggle_door('Kira', (2, 2))[0] and door['open']


def test_no_thieves_tools_no_picking_but_strength_forces_the_door_open():
    kira = hero()
    gm = session((kira, (2, 1)))
    door = door_at(gm, (2, 2), locked=True)
    ok, text = gm.pick_lock('Kira', (2, 2), FixedRng(20))
    assert not ok and 'Diebeswerkzeug' in text
    ok, text = gm.force_lock('Kira', (2, 2), FixedRng(20))
    assert ok and 'bricht auf' in text and door['open'] and not door.get('locked')


def test_smashing_a_door_until_it_breaks():
    kira = hero(weapon='Streitaxt')
    gm = session((kira, (2, 1)))
    door = door_at(gm, (2, 2), locked=True)
    hits = 0
    while not door.get('broken') and hits < 10:
        gm.turn_action_state.update(action_used=False, attacks_left=1)
        outcome = gm.smash_object('Kira', (2, 2), FixedRng(15))
        assert outcome['success'] and outcome['hit']
        hits += 1
    assert door['broken'] and door['open'] and not door.get('locked') and 2 <= hits <= 4
    assert 'zerbrochen' in map_look.describe(door)
    ok, text = gm.toggle_door('Kira', (2, 2))
    assert not ok and 'zerbrochen' in text
    assert gm.smash_object('Kira', (2, 2))['success'] is False  # nichts mehr zu zerschlagen


def test_smashing_costs_an_attack_and_misses_against_hard_armor():
    kira = hero(weapon='Streitaxt')
    gm = session((kira, (2, 1)))
    furniture_at(gm, (2, 2), 'barrel')
    outcome = gm.smash_object('Kira', (2, 2), FixedRng(2))
    assert outcome['success'] and not outcome['hit'] and gm.turn_action_state['attacks_left'] == 0
    assert gm.smash_object('Kira', (2, 2), FixedRng(20))['success'] is False  # kein Angriff mehr


def test_a_smashed_chest_leaves_its_contents_behind_and_poison_does_not_hurt_objects():
    kira = hero(weapon='Streitaxt')
    gm = session((kira, (2, 1)))
    contents = loot.normalize_contents({'coins': {'GM': 12}})
    tile = furniture_at(gm, (2, 2), 'chest', contents=contents)
    outcome = gm.smash_object('Kira', (2, 2), FixedRng(15), dm_override=True)
    assert outcome['destroyed']
    assert tile['furniture']['type'] == loot.LOOT_PILE and tile['furniture']['contents'] == contents
    crate = furniture_at(gm, (1, 2), 'crate')
    gm._select_attack = lambda *_a, **_k: {'name': 'Giftstachel', 'to_hit': 10, 'damage': '1d4', 'type': 'Gift'}
    outcome = gm.smash_object('Kira', (1, 2), FixedRng(15), dm_override=True)
    assert outcome['hit'] and outcome['damage'] == 0 and 'immun gegen Gift' in outcome['text']
    assert objects.hp_left(gm.map_data['tiles'][(1, 2)]) == 4 and crate['furniture']


def test_a_locked_chest_cannot_be_looted_and_the_dm_can_lock_and_unlock():
    kira = hero()
    gm = session((kira, (2, 1)))
    furniture_at(gm, (2, 2), 'chest', contents=loot.normalize_contents({'coins': {'GM': 5}}))
    ok, text = gm.set_lock((2, 2), True, dc=20)
    assert ok and 'SG 20' in text
    ok, text = gm.take_loot('Kira', (2, 2))
    assert not ok and 'verschlossen' in text
    tile = gm.map_data['tiles'][(2, 2)]
    assert [key for key, _t in objects.choices(tile, dm=True)][-1] == objects.UNLOCK
    assert gm.set_lock((2, 2), False)[0] and gm.take_loot('Kira', (2, 2))[0]
    assert not gm.set_lock((3, 3), True)[0]  # leeres Feld


def test_tables_can_be_smashed_but_open_chests_are_just_opened():
    table = {'type': 'Floor', 'furniture': {'type': 'table'}}
    chest = {'type': 'Floor', 'furniture': {'type': 'chest'}}
    statue = {'type': 'Floor', 'furniture': {'type': 'statue'}}
    assert not map_look.usable(table, dm=False)  # keine grünen Kreise um jeden Tisch
    assert [k for k, _t in objects.choices(table, can_use=False)] == ['smash']
    assert map_look.describe(table, dm=False) == 'Tisch.'
    assert [k for k, _t in objects.choices(chest, can_use=True)] == ['use']
    assert objects.choices(statue, can_use=False) == [] and not map_look.usable(statue, dm=False)


def test_locks_and_damage_survive_the_map_format():
    kira = hero()
    gm = session((kira, (2, 1)))
    door_at(gm, (2, 2), locked=True, lock_dc=18, arcane='Lyra', damage=5)
    door_at(gm, (3, 2), broken=True, open=True)
    furniture_at(gm, (4, 2), 'chest', locked=True, damage=3)
    again = decode_map(encode_map(gm.map_data))
    tiles = again['tiles']
    assert {k: tiles[(2, 2)][k] for k in ('locked', 'lock_dc', 'arcane', 'damage')} == {
        'locked': True, 'lock_dc': 18, 'arcane': 'Lyra', 'damage': 5}
    assert tiles[(3, 2)]['broken'] and tiles[(4, 2)]['furniture']['locked']
    assert tiles[(4, 2)]['furniture']['damage'] == 3
    assert objects.lock_dc(tiles[(2, 2)]) == 28  # Arkanes Schloss: +10


def test_knock_opens_and_arcane_lock_seals_for_everyone_but_the_caster():
    lyra = caster('Lyra', level=5, spells_known={2: ['Klopfen', 'Arkanes Schloss']})
    kira = hero()
    gm = session((lyra, (2, 1)), (kira, (4, 4)))
    door = door_at(gm, (2, 2), open=True)
    result = gm.cast_spell_action('Lyra', 'Arkanes Schloss', 2, (2, 2))
    assert result['success'] and door['locked'] and door['arcane'] == 'Lyra' and not door['open']
    assert objects.lock_dc(door) == 25
    assert objects.choices(door, who='Lyra') == [(objects.TOGGLE, 'Öffnen')]
    gm.map_data['tiles'][(3, 2)]['object'] = None
    assert gm.toggle_door('Lyra', (2, 2))[0] and door['open']  # die Zaubernde öffnet ihr Schloss
    assert gm.toggle_door('Lyra', (2, 2))[0] and not door['open'] and door['locked']
    far = door_at(gm, (6, 1), locked=True)
    gm.turn_action_state.update(action_used=False, attacks_left=1)
    result = gm.cast_spell_action('Lyra', 'Klopfen', 2, (6, 1))
    assert result['success'] and not far.get('locked') and far['open']
    gm.turn_action_state.update(action_used=False, attacks_left=1)
    result = gm.cast_spell_action('Lyra', 'Klopfen', 2, (6, 1))
    assert not result['success'] and 'nichts verschlossen' in result['reason']
