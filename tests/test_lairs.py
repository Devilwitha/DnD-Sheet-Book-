"""Hortaktionen (core/lairs.py, core/game_lairs.py)."""
from core import conditions, lairs
from tests.test_class_features import FixedRng, goblin, hero, session
from utils.formats import decode_map, encode_map

LEGENDARY = {'per_round': 3, 'actions': [{'name': 'Schwanzhieb', 'cost': 1, 'attack': 'Krummsäbel'}]}


def dragon(name='Adult Red Dragon #1', hp=200):
    enemy = goblin(name, hp=hp, creature='dragon')
    enemy.legendary = dict(LEGENDARY)
    return enemy


def test_only_legendary_creatures_with_a_known_lair_get_lair_actions():
    assert lairs.family(dragon()) == 'dragon:Red'
    assert lairs.family(dragon('Ancient White Dragon')) == 'dragon:White'
    assert lairs.family(dragon('Lich #2')) == 'Lich'
    assert lairs.family(dragon('Vampire, Vampire Form')) == 'Vampire'
    assert lairs.family(dragon('Androsphinx')) == 'Sphinx'
    assert lairs.family(dragon('Solar')) is None  # legendär, aber ohne Hort
    assert lairs.family(goblin('Lich')) is None  # ohne legendäre Aktionen kein Hort
    for key in ('dragon:Red', 'dragon:Black', 'Lich', 'Mummy Lord', 'Vampire', 'Aboleth', 'Kraken', 'Sphinx'):
        names = [a['name'] for a in lairs.actions(key)]
        assert len(names) == 3 and len(set(names)) == 3


def test_lair_acts_on_initiative_twenty_losing_ties():
    assert lairs.due(22, 15, False) and lairs.due(20, 19, False)
    assert not lairs.due(25, 21, False) and not lairs.due(15, 12, False) and not lairs.due(19, 18, False)
    assert lairs.due(None, 18, True)  # alle unter 20: vor dem ersten Zug
    assert not lairs.due(None, 23, True)  # kommt später in der Runde
    assert lairs.due(21, 24, True)  # alle ab 20: am Ende der Runde
    assert not lairs.due(12, 23, True)  # schon mitten in der Runde gewirkt


def lair_session():
    kira, red = hero(), dragon()
    gm = session((kira, (2, 2)), (red, (2, 8)))
    gm.initiative_order = [(22, 'Kira'), (15, red.name)]
    gm.current_turn_index = 0
    gm.start_next_turn()
    return gm, kira, red


def test_no_lair_actions_unless_the_map_is_a_lair():
    gm, _kira, _red = lair_session()
    gm.end_turn()
    assert not [e for e in getattr(gm, 'trap_events', []) if e.get('prefix') == 'Hortaktion!']
    gm.end_turn()  # Drache fertig, neue Runde
    gm.set_lair(True)
    gm.end_turn()  # Kira (22) -> Drache (15): Initiative 20
    events = [e for e in gm.trap_events if e.get('prefix') == 'Hortaktion!']
    assert events and events[-1]['text']


def test_the_same_lair_action_never_comes_twice_in_a_row():
    gm, _kira, red = lair_session()
    gm.set_lair(True)
    first = gm.lair_action(red, FixedRng(1))
    second = gm.lair_action(red, FixedRng(1))
    assert first and second
    assert first[0]['label'] != second[0]['label']


def test_lair_ground_turns_into_difficult_terrain_around_a_hero():
    gm, _kira, red = lair_session()
    gm.set_lair(True)
    events = gm.lair_action(red, FixedRng(1), action_name='Hortgelände')
    assert events and 'schwieriges Gelände' in events[0]['text']
    assert gm.map_data['tiles'][(2, 2)]['style'] == 'geroell' and gm.map_data['tiles'][(3, 3)]['style'] == 'geroell'
    assert gm.map_data['tiles'][(2, 8)].get('style') != 'geroell'


def test_lair_blast_hurts_only_the_owners_foes():
    kira, red, imp = hero(), dragon(), goblin('Kobold #1')
    gm = session((kira, (2, 2)), (red, (2, 8)), (imp, (2, 3)))
    gm.set_lair(True)
    before = imp.hp
    events = gm.lair_action(red, FixedRng(1), action_name='Feuerausbruch')
    assert [e['name'] for e in events] == ['Kira'] and 'Feuer' in events[0]['text']
    assert kira.hit_points < kira.max_hit_points and imp.hp == before


def test_lich_hands_restrain_with_a_save_at_the_end_of_each_turn():
    kira, lich = hero(), dragon('Lich #1')
    gm = session((kira, (2, 2)), (lich, (2, 8)))
    gm.set_lair(True)
    events = gm.lair_action(lich, FixedRng(1), action_name='Geisterhände')
    assert events and 'festgesetzt' in events[0]['text']
    assert conditions.has(kira, 'restrained')
    assert conditions.repeat_saves(kira) == {'Geisterhände': ('Stärke', lairs.DC)}


def test_lair_flag_survives_saving_and_the_switch_logs():
    gm, _kira, _red = lair_session()
    text = gm.set_lair(True)
    assert 'Hort des roten Drachen' in text
    assert decode_map(encode_map(gm.map_data)).get('lair') is True
    assert 'kein Hort' in gm.set_lair(False) and 'lair' not in decode_map(encode_map(gm.map_data))
