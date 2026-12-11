"""Belagerungsgerät (core/siege.py, core/game_siege.py)."""
from core import objects, siege
from tests.test_class_features import FixedRng, goblin, hero, session
from tests.test_objects import door_at, furniture_at
from utils.formats import decode_map, encode_map
from utils.map_templates import ITEMS, item_blocks


def keys(gm, pos, who='Kira'):
    return [k for k, _t in objects.choices(gm.map_data['tiles'][pos], who=who)]


def fresh(gm, name='Kira'):
    """Neuer Zug für dieselbe Figur (Aktion wieder frei)."""
    gm.current_turn_index = [n for _i, n in gm.initiative_order].index(name)
    gm.start_next_turn()


def test_siege_gear_is_in_the_palette_with_its_own_armor_and_hit_points():
    palette = {key for key, *_rest in ITEMS}
    assert set(siege.KINDS) <= palette
    assert not item_blocks('hanging_cauldron') and item_blocks('trebuchet')
    tile = {'type': 'Floor', 'furniture': {'type': 'ballista'}}
    assert objects.stats(tile)['ac'] == 15 and objects.stats(tile)['hp'] == 50
    assert objects.stats({'type': 'Floor', 'furniture': {'type': 'cannon'}})['ac'] == 19
    assert objects.stats({'type': 'Floor', 'furniture': {'type': 'ram'}})['threshold'] == 5
    assert siege.long_range('ballista', (0, 0), (0, 30)) and not siege.long_range('ballista', (0, 0), (0, 20))
    assert siege.in_reach('mangonel', (0, 0), (0, 5)).startswith('zu nah')


def test_a_ballista_is_loaded_aimed_and_fired_one_action_each():
    kira, gob = hero(), goblin(hp=60)
    gm = session((kira, (2, 2)), (gob, (2, 9)))
    furniture_at(gm, (2, 3), 'ballista')
    assert keys(gm, (2, 3)) == [objects.LOAD, objects.AIM, objects.SMASH]
    ok, text = gm.siege_load('Kira', (2, 3))
    assert ok and 'geladen' in text and not gm.action_ready()
    assert gm.siege_aim('Kira', (2, 3), 'Goblin #1')[0] is False  # die Aktion ist verbraucht
    fresh(gm)
    assert gm.siege_targets((2, 3), 'Kira') == [('Goblin #1', 6)]
    ok, text = gm.siege_aim('Kira', (2, 3), 'Goblin #1')
    assert ok and 'Goblin #1' in text
    assert keys(gm, (2, 3)) == [objects.AIM, objects.FIRE, objects.SMASH]
    fresh(gm)
    out = gm.siege_fire('Kira', (2, 3), rng=FixedRng(15))
    assert out['success'] and out['hit'] and out['damage'] == 30 and gob.hp == 30
    furniture = gm.map_data['tiles'][(2, 3)]['furniture']
    assert 'loaded' not in furniture and 'aimed' not in furniture  # vor dem nächsten Schuss neu laden und zielen


def test_mangonel_needs_two_actions_to_load_and_aim_and_cannot_hit_close_targets():
    kira, gob = hero(), goblin()
    gm = session((kira, (2, 2)), (gob, (2, 9)))
    furniture_at(gm, (2, 3), 'mangonel')
    gm.siege_load('Kira', (2, 3))
    assert 'Laden (Aktion, 1/2)' in dict(objects.choices(gm.map_data['tiles'][(2, 3)]))[objects.LOAD]
    fresh(gm)
    gm.siege_load('Kira', (2, 3))
    assert siege.ready(gm.map_data['tiles'][(2, 3)]['furniture']) == (True, False)
    fresh(gm)
    ok, text = gm.siege_aim('Kira', (2, 3), 'Goblin #1')
    assert not ok and 'zu nah' in text
    assert gm.siege_targets((2, 3), 'Kira') == []


def test_boiling_oil_hits_the_two_by_two_square_below_the_cauldron():
    kira, gob, far = hero(), goblin(hp=40), goblin('Goblin #2', hp=40)
    gm = session((kira, (1, 3)), (gob, (3, 4)), (far, (5, 5)))
    furniture_at(gm, (2, 3), 'hanging_cauldron')
    assert keys(gm, (2, 3)) == [objects.LOAD, objects.SMASH]
    gm.siege_load('Kira', (2, 3))
    assert keys(gm, (2, 3)) == [objects.FIRE, objects.SMASH]
    fresh(gm)
    out = gm.siege_fire('Kira', (2, 3), rng=FixedRng(6))
    assert out['success'] and 'Goblin #1 18 Feuer' in out['text'] and gob.hp == 22 and far.hp == 40
    assert sorted(out['area']) == [(2, 3), (2, 4), (3, 3), (3, 4)]
    assert keys(gm, (2, 3)) == [objects.LOAD, objects.SMASH]  # leer


def test_the_ram_needs_four_bearers_and_breaks_a_locked_door():
    kira = hero()
    gm = session((kira, (2, 2)))
    furniture_at(gm, (2, 3), 'ram')
    door = door_at(gm, (2, 4), locked=True)
    out = gm.siege_ram('Kira', (2, 3), rng=FixedRng())
    assert not out['success'] and 'mindestens 4' in out['reason']
    for name, spot in (('Bo', (1, 2)), ('Cid', (1, 3)), ('Dan', (3, 3))):
        mate = hero(name)
        gm.offline_players.append(mate)
        gm.map_data['tiles'][spot]['object'] = name
    out = gm.siege_ram('Kira', (2, 3), rng=FixedRng())
    assert out['success'] and out['destroyed'] and door.get('broken') and door.get('open')


def test_siege_state_survives_saving_and_shows_when_looking():
    kira, gob = hero(), goblin()
    gm = session((kira, (2, 2)), (gob, (2, 9)))
    furniture_at(gm, (2, 3), 'trebuchet', loaded=2, aimed=1, target='Goblin #1')
    back = decode_map(encode_map(gm.map_data))['tiles'][(2, 3)]['furniture']
    assert back['loaded'] == 2 and back['aimed'] == 1 and back['target'] == 'Goblin #1'
    from core import map_look
    text = map_look.describe(gm.map_data['tiles'][(2, 3)], dm=False)
    assert 'Belagerungsgerät' in text and 'Geladen' in text and 'Zielt auf Goblin #1: 1/2' in text
    assert 'RK 15, 150 TP' in text
