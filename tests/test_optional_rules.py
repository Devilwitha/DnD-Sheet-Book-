"""Optionale Kampfregeln als Schalter der Spielleitung (core/optional_rules.py, core/game_options.py)."""
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from core import class_features as cf
from core import conditions, optional_rules
from tests.test_class_features import FixedRng, Seq, goblin, hero, session, turn_of


def ruled(gm, *rules):
    gm.set_optional_rules(list(rules))
    return gm


# -- Schalter -----------------------------------------------------------------------------------------------------
def test_rules_parse_from_settings_text_and_lists():
    assert optional_rules.parse('massive_damage, flanking,unbekannt') == ['flanking', 'massive_damage']
    assert optional_rules.parse(['tumble', 'disarm', 3]) == ['disarm', 'tumble']
    assert optional_rules.parse(None) == [] and optional_rules.parse({'flanking': True}) == []
    assert optional_rules.to_text({'overrun', 'flanking'}) == 'flanking,overrun'
    assert optional_rules.summary([]) == 'keine'
    assert optional_rules.summary(['massive_damage', 'flanking']) == 'Flankieren, Massiver Schaden'
    from utils.helpers import validated_settings
    defaults = {'optional_rules': ''}
    assert validated_settings(defaults, {'optional_rules': 'flanking'})['optional_rules'] == 'flanking'
    assert validated_settings(defaults, {'optional_rules': ['flanking']})['optional_rules'] == ''


def test_shock_table_and_weapon_words():
    assert [optional_rules.shock_result(d)[0] for d in range(1, 11)] == [
        'down', 'stable', 'stable', 'stunned', 'stunned', 'shaken', 'shaken', 'reeling', 'reeling', 'reeling']
    assert optional_rules.massive(5, 10) and not optional_rules.massive(4, 10) and not optional_rules.massive(3, 0)
    assert optional_rules.is_weapon({'name': 'Scimitar'}) and optional_rules.is_weapon({'name': 'Krummsäbel'})
    assert not optional_rules.is_weapon({'name': 'Bite'}) and not optional_rules.is_weapon({'name': 'Shield Bash'})
    assert optional_rules.two_handed({'name': 'Greataxe'}) and not optional_rules.two_handed({'name': 'Scimitar'})


def test_actions_menu_only_lists_switched_on_rules():
    kira = hero('Kira')
    assert not {'disarm', 'overrun', 'tumble'} & {e['key'] for e in cf.actions(kira)}
    entries = [(e['key'], e['option'], e['timing']) for e in cf.actions(kira, ['disarm', 'overrun', 'tumble'])]
    assert ('disarm', None, cf.ATTACK) in entries
    assert ('overrun', 0, cf.ACTION) in entries and ('overrun', 1, cf.BONUS) in entries
    assert ('tumble', 0, cf.ACTION) in entries and ('tumble', 1, cf.BONUS) in entries
    gm = session((kira, (3, 3)), (goblin(), (3, 4)))
    assert gm.use_feature('Kira', 'disarm', None, (3, 4))['reason'] == 'Dieses Merkmal hat die Figur nicht.'


# -- Flankieren ---------------------------------------------------------------------------------------------------
def _attack(gm, attacker, target, **kw):
    return gm.handle_attack(attacker, target, rng=FixedRng(10), dm_override=True, **kw)


def test_flanking_gives_advantage_only_from_opposite_sides():
    kira, mira = hero('Kira', weapon='Langschwert'), hero('Mira')
    gm = session((kira, (3, 3)), (goblin(hp=500), (3, 4)), (mira, (3, 5)))
    assert 'Flankiert' not in _attack(gm, 'Kira', 'Goblin #1')['roll_detail']  # Regel aus
    ruled(gm, 'flanking')
    assert 'Vorteil (Flankiert mit Mira)' in _attack(gm, 'Kira', 'Goblin #1')['roll_detail']
    gm.map_data['tiles'][(3, 5)]['object'] = None
    gm.map_data['tiles'][(2, 5)]['object'] = 'Mira'  # schräg daneben, aber nicht gegenüber
    assert 'Flankiert' not in _attack(gm, 'Kira', 'Goblin #1')['roll_detail']
    gm.map_data['tiles'][(2, 5)]['object'] = None
    gm.map_data['tiles'][(4, 5)]['object'] = 'Mira'  # diagonal gegenüber von (2, 3)
    gm.map_data['tiles'][(3, 3)]['object'] = None
    gm.map_data['tiles'][(2, 3)]['object'] = 'Kira'
    assert 'Flankiert mit Mira' in _attack(gm, 'Kira', 'Goblin #1')['roll_detail']
    mira.hit_points = 0  # bewusstlos: flankiert nicht
    assert 'Flankiert' not in _attack(gm, 'Kira', 'Goblin #1')['roll_detail']


def test_flanking_needs_melee_and_works_for_enemies_too():
    kira = hero('Kira')
    gm = ruled(session((kira, (3, 3)), (goblin(), (3, 2)), (goblin('Goblin #2'), (3, 4))), 'flanking')
    assert 'Flankiert mit Goblin #2' in _attack(gm, 'Goblin #1', 'Kira')['roll_detail']
    bow = {'name': 'Kurzbogen', 'to_hit': 4, 'damage': '1d6', 'range': 16, 'ranged': True}
    assert 'Flankiert' not in _attack(gm, 'Goblin #1', 'Kira', profile=bow)['roll_detail']


# -- Entwaffnen ---------------------------------------------------------------------------------------------------
def test_disarm_knocks_the_weapon_away_until_end_of_next_turn():
    kira = hero('Kira', weapon='Langschwert')
    gm = ruled(session((kira, (3, 3)), (goblin(), (3, 4))), 'disarm')
    result = gm.use_feature('Kira', 'disarm', None, (3, 4), rng=Seq(20, 1))
    assert result['success'], result
    gob = gm.get_character_or_enemy_by_name('Goblin #1')
    assert conditions.disarmed_weapons(gob) == {'Krummsäbel'}
    assert 'aus der Hand' in result['text'] and gm.turn_action_state['attacks_left'] == 0
    assert gm._select_attack(gob)['name'] == 'Waffenloser Schlag'
    assert gm._select_attack(gob, 'Krummsäbel')['name'] == 'Waffenloser Schlag'  # auch vom DM nicht wählbar
    turn_of(gm, 'Goblin #1')
    gm.end_turn()
    assert not conditions.disarmed_weapons(gob) and gm._select_attack(gob)['name'] == 'Krummsäbel'


def test_disarm_fails_against_two_handed_grip_or_natural_weapons():
    kira = hero('Kira', weapon='Langschwert')
    orc = goblin('Ork')
    orc.attacks = [{'name': 'Greataxe', 'to_hit': 5, 'damage': '1d12+3', 'type': 'Hieb'}]
    gm = ruled(session((kira, (3, 3)), (orc, (3, 4))), 'disarm')
    result = gm.use_feature('Kira', 'disarm', None, (3, 4), rng=Seq(12, 1, 20))  # Ork würfelt mit Vorteil
    assert result['success'] and 'misslungen' in result['text'] and not conditions.disarmed_weapons(orc)
    wolf = goblin('Wolf')
    wolf.attacks = [{'name': 'Bite', 'to_hit': 4, 'damage': '2d4+2', 'type': 'Stich'}]
    gm = ruled(session((hero('Kira', weapon='Langschwert'), (3, 3)), (wolf, (3, 4))), 'disarm')
    assert 'keine Waffe' in gm.use_feature('Kira', 'disarm', None, (3, 4), rng=Seq(20, 1))['reason']


# -- Überrennen und Durchschlüpfen ------------------------------------------------------------------------------------
def _gate(*figures):
    gm = session(*figures)
    for pos in ((2, 4), (4, 4)):
        gm.map_data['tiles'][pos]['type'] = 'Wall'
    return gm


def test_overrun_lets_the_hero_pass_through_once():
    kira = hero('Kira')
    gm = ruled(_gate((kira, (3, 3)), (goblin(), (3, 4))), 'overrun')
    gm.turn_action_state['movement_left'] = 6
    assert not gm.move_object('Kira', (3, 6))[0]  # der Goblin versperrt den Durchgang
    result = gm.use_feature('Kira', 'overrun', 0, (3, 4), rng=Seq(20, 1))
    assert result['success'] and 'überrennt' in result['text'], result
    assert gm.turn_action_state['pass_through'] == ['Goblin #1'] and gm.turn_action_state['action_used']
    ok, reason = gm.move_object('Kira', (3, 6), rng=FixedRng(1))
    assert ok, reason
    assert gm.find_object_pos('Kira') == (3, 6) and gm.find_object_pos('Goblin #1') == (3, 4)
    assert gm.turn_action_state['movement_left'] == 2  # das Feld des Goblins zählt doppelt
    assert gm.turn_action_state['pass_through'] == []
    assert not gm.move_object('Kira', (3, 3))[0]  # nur einmal pro Zug


def test_tumble_as_bonus_action_and_size_for_overrun():
    kira = hero('Kira')
    gm = ruled(_gate((kira, (3, 3)), (goblin(), (3, 4))), 'tumble', 'overrun')
    result = gm.use_feature('Kira', 'tumble', 1, (3, 4), rng=Seq(20, 1))
    assert 'schlüpft an Goblin #1 vorbei' in result['text']
    assert gm.turn_action_state['bonus_used'] and not gm.turn_action_state.get('action_used')
    big = goblin('Oger')
    big.size = 'Large'
    gm = ruled(_gate((hero('Kira'), (3, 3)), (big, (3, 4))), 'overrun')
    result = gm.use_feature('Kira', 'overrun', 0, (3, 4), rng=Seq(20, 1, 10))  # Nachteil: 1 zählt
    assert 'misslungen' in result['text'] and not gm.turn_action_state.get('pass_through')


def test_player_device_paths_through_an_overrun_enemy():
    from ui.player_map_screen import PlayerMapScreen
    screen = object.__new__(PlayerMapScreen)
    screen.app = SimpleNamespace(character=hero('Nara'))
    screen.figures, screen.initiative, screen.round_number = {}, [], 1
    screen.is_my_turn, screen.action_mode, screen.map_setup = False, 'inspect', False
    screen._pending, screen._feedback = False, ''
    screen.map_data = {'rows': 1, 'cols': 3, 'tiles': {(0, c): {'type': 'Floor', 'object': None, 'furniture': None}
                                                       for c in range(3)}}
    screen.map_data['tiles'][(0, 0)]['object'] = 'Nara'
    screen.map_data['tiles'][(0, 1)]['object'] = 'Goblin #1'
    screen.update_ui = MagicMock()
    screen.update_game_state({'current_turn': 'Nara', 'optional_rules': 'overrun',
                              'turn_action_state': {'movement_left': 6, 'pass_through': ['Goblin #1']}})
    assert screen.optional_rules == ['overrun']
    assert screen.move_profile()['through'] == [(0, 1)]
    from utils.map_actions import reachable_tiles
    assert reachable_tiles(screen.map_data, (0, 0), 6, screen.move_profile()).get((0, 2)) == 3


# -- Massiver Schaden ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize('die, check', [
    (1, lambda k, gm: k.hit_points == 0 and k.death_saves == {'successes': 0, 'failures': 0}),
    (3, lambda k, gm: k.hit_points == 0 and k.death_saves['successes'] == 3),
    (4, lambda k, gm: conditions.has(k, 'stunned')),
    (6, lambda k, gm: gm.reaction_used(k) and any('Erschüttert' in r for r in
                                                  conditions.attack_mode(k, goblin())[1])),
    (9, lambda k, gm: gm.reaction_used(k) and k.hit_points == 4 and not conditions.has(k, 'stunned')),
])
def test_system_shock_after_massive_damage(die, check):
    kira = hero('Kira')
    gm = ruled(session((goblin(), (3, 4)), (kira, (3, 3))), 'massive_damage')
    kira.hit_points = 4  # 6 von 10 TP auf einen Schlag
    assert gm.massive_damage(kira, 6, Seq(1, die)) == optional_rules.shock_result(die)[0]
    assert check(kira, gm)


def test_massive_damage_only_when_switched_on_and_big_enough():
    kira = hero('Kira')
    gm = session((kira, (3, 3)), (goblin(), (3, 4)))
    kira.hit_points = 4
    gm.after_damage(kira, 6, Seq(1, 1))
    assert kira.hit_points == 4  # Regel aus
    ruled(gm, 'massive_damage')
    assert gm.massive_damage(kira, 4, Seq(1, 1)) is None  # weniger als die Hälfte
    assert gm.massive_damage(kira, 6, FixedRng(20)) == 'saved'
    gm.after_damage(kira, 6, Seq(1, 4))
    entry = next(e for e in conditions.entries(kira) if e['key'] == 'stunned')
    assert entry['rounds'] == 2  # im eigenen Zug: bis zum Ende des nächsten
    gob = gm.get_character_or_enemy_by_name('Goblin #1')
    gob.hp = 15  # 25 von 40 TP
    assert gm.massive_damage(gob, 25, Seq(1, 1)) == 'down' and gob.hp == 0


def test_dm_broadcasts_rules_and_dialog_saves_them(monkeypatch):
    from tests.test_live_play import game, screen
    gm, player = game()
    s, _ = screen(gm, player)
    gm.set_optional_rules('flanking')
    s.broadcast_game_state()
    _kind, state = s.network_manager.broadcast_message.call_args[0]
    assert state['optional_rules'] == ['flanking']
    saved = {}
    monkeypatch.setattr('ui.optional_rules_dialog.load_settings', lambda: {'optional_rules': 'flanking', 'x': 1})
    monkeypatch.setattr('ui.optional_rules_dialog.save_settings', lambda data: saved.update(data))
    from ui import optional_rules_dialog
    assert optional_rules_dialog.change_rule(['flanking'], 'massive_damage', True) == ['flanking', 'massive_damage']
    assert saved == {'optional_rules': 'flanking,massive_damage', 'x': 1}
    assert optional_rules_dialog.change_rule(['flanking'], 'flanking', False) == []
    assert saved['optional_rules'] == ''
    calls = []
    monkeypatch.setattr(optional_rules_dialog, 'open_optional_rules', lambda current, done: calls.append((current, done)))
    s.open_optional_rules()
    current, done = calls[0]
    assert current == ['flanking']
    done(['flanking', 'disarm'])
    assert gm.optional_rules == ['flanking', 'disarm']
    assert 'Optionale Regeln: Flankieren, Entwaffnen.' in s.log_message.call_args[0][0]
    assert s.network_manager.broadcast_message.call_args[0][1]['optional_rules'] == ['flanking', 'disarm']
