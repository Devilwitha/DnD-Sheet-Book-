"""Zustände (Vergiftet, Liegend, Gelähmt …), Erschöpfung und Erfahrungspunkte."""
from unittest.mock import MagicMock

import pytest

from core import combat, conditions, experience
from core.character import Character
from core.enemy import ALLY, Enemy
from core.game_manager import GameManager
from tests.test_rules import battle
from tests.test_live_play import game, screen


def hero(name='Nara', hp=None):
    char = Character(name, 'Mensch', 'Kämpfer')
    char.initialize_character()
    if hp is not None:
        char.hit_points = hp
    return char


def goblin(name='Goblin', **kwargs):
    return Enemy(name, 10, 12, [{'name': 'Biss', 'damage': '1d4'}], **kwargs)


class Dice:
    """Feste W20-Würfe nacheinander, danach immer 1 (für Schaden)."""

    def __init__(self, *values):
        self.values = list(values)

    def __call__(self, lo, hi):
        return self.values.pop(0) if self.values else lo

    randint = __call__


# -- Datenmodell -----------------------------------------------------------------------
def test_normalize_drops_unknown_entries_and_bounds_numbers():
    raw = [{'key': 'poisoned', 'rounds': 3}, {'key': 'poisoned', 'rounds': 9}, {'key': 'flying'},
           {'key': 'prone', 'rounds': -4}, {'key': 'exhaustion', 'level': 9}, {'key': 'exhaustion', 'level': 2},
           'blinded', None]
    assert conditions.normalize(raw) == [{'key': 'poisoned', 'rounds': 3}, {'key': 'prone', 'rounds': 0},
                                         {'key': 'exhaustion', 'level': 2}]
    assert conditions.normalize('poisoned') == []


def test_conditions_and_experience_survive_save_and_load():
    char = hero()
    conditions.add(char, 'poisoned', 3)
    conditions.set_exhaustion(char, 2)
    char.experience = 450
    loaded = Character.from_dict(char.to_dict())
    assert loaded.conditions == [{'key': 'poisoned', 'rounds': 3}, {'key': 'exhaustion', 'level': 2}]
    assert loaded.experience == 450


def test_old_saves_without_new_fields_still_load():
    data = hero().to_dict()
    data.pop('conditions')
    data.pop('experience')
    loaded = Character.from_dict(data)
    assert loaded.conditions == [] and loaded.experience == 0


def test_enemy_conditions_survive_save_and_load():
    enemy = goblin()
    conditions.add(enemy, 'restrained')
    assert Enemy.from_dict(enemy.to_dict()).conditions == [{'key': 'restrained', 'rounds': 0}]
    assert Enemy.from_dict(goblin().to_dict()).conditions == []


def test_implied_conditions_and_unconscious_hero_at_zero():
    char = hero()
    conditions.add(char, 'paralyzed')
    assert {'paralyzed', 'incapacitated'} <= conditions.active_keys(char)
    assert not conditions.can_act(char) and conditions.speed_factor(char) == 0
    downed = hero(hp=0)
    assert {'unconscious', 'prone', 'incapacitated'} <= conditions.active_keys(downed)
    assert conditions.labels(downed) == ['Bewusstlos']


def test_selection_keeps_running_durations_and_sets_new_ones():
    old = [{'key': 'poisoned', 'rounds': 2}, {'key': 'blinded', 'rounds': 0}]
    new = conditions.apply_selection(old, {'poisoned', 'prone'}, rounds=10, exhaustion_level=1)
    assert new == [{'key': 'poisoned', 'rounds': 2}, {'key': 'prone', 'rounds': 10}, {'key': 'exhaustion', 'level': 1}]


def test_durations_count_down_at_the_end_of_the_own_turn():
    char = hero()
    conditions.add(char, 'poisoned', 2)
    conditions.add(char, 'prone')
    assert conditions.end_of_turn(char) == []
    assert conditions.labels(char) == ['Vergiftet (1 Runde)', 'Liegend']
    assert conditions.end_of_turn(char) == ['Vergiftet']
    assert conditions.labels(char) == ['Liegend']


def test_long_rest_lowers_exhaustion_by_one():
    char = hero()
    conditions.set_exhaustion(char, 3)
    char.long_rest()
    assert conditions.exhaustion(char) == 2


def test_exhaustion_4_halves_the_hit_point_maximum():
    char = hero()
    char.max_hit_points = char.hit_points = 25
    conditions.set_exhaustion(char, 3)
    assert conditions.max_hp(char) == 25 and conditions.max_hp_label(char) == '25'
    conditions.set_exhaustion(char, 4)
    assert conditions.max_hp(char) == 12 and char.hit_points == 12  # zu hohe TP sinken sofort
    assert conditions.max_hp_label(char) == '12 (halbiert)' and char.max_hit_points == 25
    char.hit_points = 5
    assert combat.heal(char, 20) == 7 and char.hit_points == 12  # Heilung nur bis zum halbierten Maximum
    assert combat.heal(char, 5) == 0
    char.hit_points = 3
    healed = char.short_rest(char.hit_dice)
    assert char.hit_points <= 12 and healed == char.hit_points - 3
    char.long_rest()  # senkt auf Stufe 3: danach wieder volle TP
    assert conditions.exhaustion(char) == 3 and char.hit_points == 25
    conditions.set_exhaustion(char, 5)
    char.long_rest()  # Stufe 4 bleibt: nur das halbierte Maximum
    assert conditions.exhaustion(char) == 4 and char.hit_points == 12


def test_exhaustion_4_on_enemies_and_hit_point_display():
    enemy = goblin(max_hp=10)
    conditions.set_exhaustion(enemy, 4)
    assert enemy.hp == 5 and conditions.max_hp(enemy) == 5
    enemy.hp = 1
    assert combat.heal(enemy, 10) == 4
    tiny = Enemy('Wicht', 1, 12, [{'name': 'Biss', 'damage': '1'}])
    conditions.set_exhaustion(tiny, 4)
    assert conditions.max_hp(tiny) == 1 and tiny.hp == 1  # mindestens 1
    char = hero()
    char.max_hit_points = char.hit_points = 20
    conditions.set_exhaustion(char, 4)
    over = char.hit_points = 15  # z. B. von außen gesetzt: Heilung senkt nicht
    assert combat.heal(char, 3) == 0 and char.hit_points == over
    char.hit_points = 4
    from core.character_actions import apply_hp_amount
    assert apply_hp_amount(char, 'heal', 50) == f'{char.name}: +6 TP, jetzt 10 TP.'


# -- Angriffe und Rettungswürfe ---------------------------------------------------------------
def test_attack_mode_from_conditions():
    a, t = hero('A'), goblin('T')
    conditions.add(a, 'poisoned')
    assert conditions.combine(*conditions.attack_mode(a, t, 1)) == conditions.DISADVANTAGE
    conditions.add(t, 'restrained')
    assert conditions.combine(*conditions.attack_mode(a, t, 1)) == conditions.NORMAL  # heben sich auf
    conditions.remove(a, 'poisoned')
    assert conditions.combine(*conditions.attack_mode(a, t, 1)) == conditions.ADVANTAGE


def test_prone_target_depends_on_distance():
    a, t = hero('A'), goblin('T')
    conditions.add(t, 'prone')
    assert conditions.combine(*conditions.attack_mode(a, t, 1)) == conditions.ADVANTAGE
    assert conditions.combine(*conditions.attack_mode(a, t, 4)) == conditions.DISADVANTAGE
    assert conditions.combine(*conditions.attack_mode(a, t, None)) == conditions.NORMAL


def test_poisoned_attacker_takes_the_lower_die(monkeypatch):
    gm, held = battle('Langschwert', (0, 1))
    conditions.add(held, 'poisoned')
    monkeypatch.setattr('core.game_manager.random.randint', Dice(18, 3))
    result = gm.handle_attack('Held', 'Goblin')
    assert result['roll_detail'].startswith('W20: 3 ')
    assert 'Nachteil (Vergiftet (Held))' in result['roll_detail']


def _frighten(figure, source):
    conditions.add_from_spell(figure, 'frightened', 10, 'Furcht', save='Weisheit', dc=13, by=source)


def test_frightened_only_hinders_attacks_while_the_source_is_in_sight(monkeypatch):
    gm, held = battle('Langbogen', (0, 4))
    gm.enemies.append(Enemy('Banshee', 20, 12, [{'name': 'Hauch', 'damage': '1d6'}]))
    gm.map_data['tiles'][(6, 6)]['object'] = 'Banshee'
    _frighten(held, 'Banshee')
    assert conditions.fear_source(held) == 'Banshee'
    monkeypatch.setattr('core.game_manager.random.randint', Dice(18, 3))
    result = gm.handle_attack('Held', 'Goblin')
    assert 'Verängstigt (Held)' in result['roll_detail']  # Banshee in Sicht: Nachteil
    for r in range(8):  # Wand zwischen Held und Banshee
        gm.map_data['tiles'][(r, 5)]['type'] = 'Wall'
    gm.map_data['tiles'][(0, 4)]['object'] = None
    gm.map_data['tiles'][(0, 3)]['object'] = 'Goblin'
    gm.current_turn_index = 0
    gm.start_next_turn()
    monkeypatch.setattr('core.game_manager.random.randint', Dice(18, 3))
    result = gm.handle_attack('Held', 'Goblin')
    assert 'Verängstigt' not in result['roll_detail'] and result['roll_detail'].startswith('W20: 18')
    # ohne Karte oder ohne bekannte Quelle (von der Spielleitung gesetzt) gilt der Zustand immer
    assert conditions.fear_in_sight(held) is True
    other = hero('Ohne')
    conditions.add(other, 'frightened')
    assert conditions.fear_source(other) is None
    assert conditions.fear_in_sight(other, sees=lambda name: False) is True
    assert conditions.fear_in_sight(hero('Mutig')) is False


def test_frightened_figures_do_not_move_closer_to_the_source():
    gm, held = battle('Langschwert', (0, 4))
    _frighten(held, 'Goblin')
    ok, reason = gm.move_object('Held', (0, 1))
    assert not ok and 'verängstigt' in reason and 'Goblin' in reason
    ok, _ = gm.move_object('Held', (1, 0))  # gleich weit weg: erlaubt
    assert ok
    assert gm.move_object('Held', (0, 2), dm_override=True)[0]  # die Spielleitung darf


@pytest.mark.parametrize('afraid', [False, True])
def test_frightened_enemy_ai_keeps_its_distance(afraid):
    gm, held = battle('Langschwert', (0, 4))
    if afraid:
        _frighten(gm.get_character_or_enemy_by_name('Goblin'), 'Held')
    gm.current_turn_index = 1
    gm.start_next_turn()
    gm.auto_turn()
    spot = gm.find_object_pos('Goblin')
    distance = max(abs(spot[0]), abs(spot[1]))
    assert distance >= 4 if afraid else distance == 1  # ohne Angst läuft er heran und greift an


def test_hit_on_paralyzed_target_in_melee_is_critical(monkeypatch):
    gm, held = battle('Langschwert', (0, 1))
    target = gm.get_character_or_enemy_by_name('Goblin')
    conditions.add(target, 'paralyzed')
    monkeypatch.setattr('core.game_manager.random.randint', Dice(15, 15))
    result = gm.handle_attack('Held', 'Goblin')
    assert result['hit'] and result['critical']


def test_incapacitated_figures_cannot_attack_or_move_but_the_dm_can_override():
    gm, held = battle('Langschwert', (0, 1))
    conditions.add(held, 'stunned')
    result = gm.handle_attack('Held', 'Goblin')
    assert not result['success'] and 'kann nicht handeln' in result['reason']
    ok, reason = gm.move_object('Held', (1, 0))
    assert not ok and 'kann sich nicht bewegen' in reason
    assert gm.handle_attack('Held', 'Goblin', attack_roll=1, dm_override=True)['success']


def test_turn_start_applies_conditions_to_movement_and_actions():
    gm, held = battle('Langschwert', (0, 3))
    full = gm.movement_tiles(held)
    conditions.add(held, 'prone')
    gm.current_turn_index = 0
    gm.start_next_turn()
    assert gm.turn_action_state['movement_left'] == full // 2
    assert not conditions.has(held, 'prone')  # steht auf
    conditions.add(held, 'grappled')
    gm.start_next_turn()
    assert gm.turn_action_state['movement_left'] == 0 and gm.turn_action_state['attacks_left'] == 1
    conditions.remove(held, 'grappled')
    conditions.add(held, 'unconscious')
    gm.start_next_turn()
    assert {k: gm.turn_action_state[k] for k in ('movement_left', 'attacks_left')} == {'movement_left': 0,
                                                                                        'attacks_left': 0}


def test_ending_the_turn_counts_down_the_actor_conditions():
    gm, held = battle('Langschwert', (0, 3))
    conditions.add(held, 'blinded', 1)
    gm.end_turn()
    assert conditions.entries(held) == []


def test_saves_fail_or_get_disadvantage_from_conditions():
    target = goblin()
    conditions.add(target, 'paralyzed')
    result = combat.roll_save(target, 'Geschicklichkeit', 1, rng=Dice(20))
    assert not result['success'] and 'automatisch' in result['note']
    assert combat.roll_save(target, 'Weisheit', 5, rng=Dice(20))['success']
    other = goblin('Zwei')
    conditions.add(other, 'restrained')
    assert combat.roll_save(other, 'Geschicklichkeit', 10, rng=Dice(18, 2))['die'] == 2


# -- Erfahrungspunkte ------------------------------------------------------------------------
@pytest.mark.parametrize('xp, level', [(0, 1), (299, 1), (300, 2), (899, 2), (900, 3), (355000, 20), (10 ** 6, 20)])
def test_level_thresholds(xp, level):
    assert experience.level_for(xp) == level


def test_progress_and_level_up_hint():
    char = hero()
    assert experience.progress_text(char) == '0 / 300 EP'
    message = experience.award(char, 350)
    assert char.experience == 350 and 'Stufenaufstieg möglich' in message
    assert experience.can_level_up(char)
    char.level = 20
    assert experience.progress_text(char) == '350 EP (höchste Stufe)'
    assert not experience.can_level_up(char)


def test_award_never_goes_below_zero_and_rejects_junk():
    char = hero()
    experience.award(char, -50)
    assert char.experience == 0
    with pytest.raises(ValueError):
        experience.award(char, '100')


def test_distribute_splits_evenly_on_copies():
    a, b, c = hero('A'), hero('B'), hero('C')
    share, changes = experience.distribute([a, b, c], 1000)
    assert share == 333
    assert [x.experience for x, _m in changes] == [333, 333, 333]
    assert a.experience == 0


def test_defeated_foes_fill_the_xp_pool_but_allies_do_not():
    gm = GameManager(lambda m: None)
    gm.enemies = [goblin('Feind', xp=50), goblin('Freund', xp=200, faction=ALLY), goblin('Zweiter', xp=25)]
    gm.handle_character_death('Feind')
    gm.handle_character_death('Freund')
    assert gm.xp_pool == 50
    snap = gm.capture_snapshot()
    gm.xp_pool = 0
    gm.restore_snapshot(snap)
    assert gm.xp_pool == 50


def test_xp_pool_is_kept_in_saved_sessions():
    from utils.formats import decode_session, encode_session
    assert decode_session(encode_session({'xp_pool': 75}))['xp_pool'] == 75
    gm = GameManager(lambda m: None)
    gm.apply_session(decode_session({'xp_pool': 75}))
    assert gm.xp_pool == 75


# -- Spielleitung ------------------------------------------------------------------------------
def dm_screen():
    gm, char = game()
    dm, addr = screen(gm, char)
    for name in ('checkpoint_archive', 'broadcast_map_data', 'broadcast_game_state', 'feed', 'map_feedback'):
        setattr(dm, name, MagicMock())
    return dm, addr, char


def test_dm_sets_conditions_through_the_host_commit_and_stops_the_active_figure():
    dm, addr, char = dm_screen()
    gm = dm.game_manager
    assert gm.get_current_turn_info()['name'] == char.name
    assert dm.set_conditions(char.name, [{'key': 'stunned', 'rounds': 1}]) is None
    changed = gm.online_players[char.name]
    assert changed is not char and changed.conditions == [{'key': 'stunned', 'rounds': 1}]
    assert dm.network_manager.clients[addr]['character'] is changed
    assert gm.turn_action_state['movement_left'] == 0 and gm.turn_action_state['attacks_left'] == 0
    infos = dm.figure_infos(public=True)
    assert infos[char.name]['conditions'] == ['Betäubt (1 Runde)']


def test_dm_sets_enemy_conditions_directly():
    dm, _addr, _char = dm_screen()
    assert dm.set_conditions('Goblin #1', [{'key': 'prone', 'rounds': 0}]) is None
    assert dm.figure_infos()['Goblin #1']['conditions'] == ['Liegend']
    assert 'nicht mehr' in dm.set_conditions('Niemand', [])


def test_dm_awards_xp_and_empties_the_pool():
    dm, addr, char = dm_screen()
    gm = dm.game_manager
    gm.xp_pool = 400
    offline = hero('Bo')
    gm.offline_players = [offline]
    assert dm.award_xp(400, [char, offline]) is None
    assert gm.online_players[char.name].experience == 200 and gm.offline_players[0].experience == 200
    assert gm.xp_pool == 0
    sent = [c.args[2] for c in dm.network_manager.send_message.call_args_list if c.args[1] == 'TRIGGER_MESSAGE']
    assert sent == [{'message': 'Jeder Held erhält 200 EP.', 'title': 'Erfahrungspunkte'}]
