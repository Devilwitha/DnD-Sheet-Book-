"""Betragseingabe (TP, Münzen), DM-Würfel, Gruppenrast und die Auswahl „Keine“ im Karteneditor."""
from unittest.mock import MagicMock

import pytest

from core import loot
from core.character import Character
from core.character_actions import apply_hp_amount
from tests.test_live_play import game, screen


def hero(name='Nara', hp=None):
    char = Character(name, 'Mensch', 'Kämpfer')
    char.initialize_character()
    if hp is not None:
        char.hit_points = hp
    return char


def dm_screen():
    gm, char = game()
    dm, addr = screen(gm, char)
    dm.checkpoint_archive = MagicMock()
    dm.broadcast_map_data = MagicMock()
    dm.broadcast_game_state = MagicMock()
    dm.feed = MagicMock()
    dm.map_feedback = MagicMock()
    dm._map_widget = lambda: None
    dm.dm_selected_attacker = None
    return dm, addr, char


# -- Betrag eintippen ---------------------------------------------------------------
def test_parse_amount_accepts_positive_numbers_and_explains_mistakes():
    from ui.amount_dialog import parse_amount
    assert parse_amount(' 12 ') == 12
    for text, hint in (('', 'Betrag'), ('abc', 'ganze Zahl'), ('0', '1 bis'), ('-3', '1 bis')):
        with pytest.raises(ValueError, match=hint):
            parse_amount(text)
    with pytest.raises(ValueError, match='1 bis 100'):
        parse_amount('101', limit=100)


def test_damage_uses_temporary_hit_points_first():
    char = hero()
    char.hit_points, char.temp_hp = 10, 4
    message = apply_hp_amount(char, 'damage', 6)
    assert (char.temp_hp, char.hit_points) == (0, 8)
    assert '4 davon fangen temporäre TP ab' in message and 'jetzt 8 TP' in message


def test_damage_at_zero_counts_as_failed_death_save():
    char = hero(hp=0)
    message = apply_hp_amount(char, 'damage', 3)
    assert char.hit_points == 0 and char.death_saves['failures'] == 1
    assert 'Todesrettungswurf' in message


def test_heal_stops_at_maximum_and_full_health_is_reported():
    char = hero()
    char.hit_points = char.max_hit_points - 2
    assert '+2 TP' in apply_hp_amount(char, 'heal', 50)
    assert char.hit_points == char.max_hit_points
    with pytest.raises(ValueError, match='bereits voll'):
        apply_hp_amount(char, 'heal', 1)


def test_temporary_hit_points_do_not_stack():
    char = hero()
    apply_hp_amount(char, 'temp', 5)
    assert char.temp_hp == 5
    with pytest.raises(ValueError, match='addieren sich nicht'):
        apply_hp_amount(char, 'temp', 3)
    apply_hp_amount(char, 'temp', 8)
    assert char.temp_hp == 8


@pytest.mark.parametrize('amount', [0, -1, 2.5, '3'])
def test_hp_amount_must_be_a_positive_integer(amount):
    with pytest.raises(ValueError):
        apply_hp_amount(hero(), 'damage', amount)


def test_coins_add_remove_and_set():
    purse = {'GM': 5}
    assert loot.change_coins(purse, 'GM', 3, 'add') == 8
    assert loot.change_coins(purse, 'GM', 8, 'remove') == 0
    assert loot.change_coins(purse, 'SP', 12, 'set') == 12
    assert purse == {'GM': 0, 'SP': 12}


def test_coins_cannot_go_negative_or_overflow():
    purse = {'KP': 2}
    with pytest.raises(ValueError, match='Nicht genug Kupfer: vorhanden sind 2'):
        loot.change_coins(purse, 'KP', 3, 'remove')
    with pytest.raises(ValueError, match='Geldbeutel'):
        loot.change_coins(purse, 'KP', loot.MAX_COINS, 'add')
    with pytest.raises(ValueError):
        loot.change_coins(purse, 'XX', 1, 'add')
    assert purse == {'KP': 2}


def test_purse_total_is_shown_in_gold():
    assert loot.purse_total_text({}) == '0 Gold'
    assert loot.purse_total_text({'GM': 12, 'SP': 3, 'KP': 4}) == '12,34 Gold'
    assert loot.purse_total_text({'PP': 1, 'EP': 1}) == '10,5 Gold'


# -- DM: TP als Betrag ----------------------------------------------------------------
def test_dm_damage_amount_goes_through_the_host_commit():
    dm, addr, char = dm_screen()
    before = char.hit_points
    assert dm.change_hp_by_amount(char.name, 'damage', 3) is None
    changed = dm.game_manager.online_players[char.name]
    assert changed is not char and changed.hit_points == before - 3
    assert dm.network_manager.clients[addr]['character'] is changed
    dm.checkpoint_archive.assert_called()
    dm.broadcast_map_data.assert_called_once()


def test_dm_amount_errors_keep_the_popup_open():
    dm, _addr, char = dm_screen()
    assert 'bereits voll' in dm.change_hp_by_amount(char.name, 'heal', 5)
    assert 'nicht mehr' in dm.change_hp_by_amount('Niemand', 'damage', 5)
    assert 'temporären' in dm.change_hp_by_amount('Goblin #1', 'temp', 5)


def test_dm_damage_amount_on_enemy_uses_the_enemy_rules():
    dm, _addr, _char = dm_screen()
    goblin = dm.game_manager.get_character_or_enemy_by_name('Goblin #1')
    assert dm.change_hp_by_amount('Goblin #1', 'damage', 7) is None
    assert goblin.hp == 23
    assert dm.change_hp_by_amount('Goblin #1', 'heal', 50) is None
    assert goblin.hp == 30
    assert 'bereits voll' in dm.change_hp_by_amount('Goblin #1', 'heal', 1)


# -- DM: Würfel ------------------------------------------------------------------------
def test_dice_input_is_checked():
    from ui.dice_dialog import parse_roll
    assert parse_roll('', '') == (1, 0)
    assert parse_roll('3', '-2') == (3, -2)
    for count, bonus in (('0', '0'), ('101', '0'), ('x', '0'), ('1', '1001')):
        with pytest.raises(ValueError):
            parse_roll(count, bonus)


def test_shared_dm_roll_reaches_every_approved_player(monkeypatch):
    dm, addr, _char = dm_screen()
    other = ('127.0.0.1', 9999)
    dm.network_manager.clients[other] = {'character': hero('Wartend'), 'approved': False}
    calls = {}
    monkeypatch.setattr('ui.dice_dialog.open_dice_roller',
                        lambda *a, **k: calls.update(args=a, kwargs=k))
    from collections import deque
    dm.dm_roll_history, dm.dm_roll_mode = deque(maxlen=12), 'normal'
    dm.show_dm_dice()
    assert calls['kwargs']['share_label'] == 'Den Spielern zeigen'
    report = calls['args'][3]
    report({'text': '1W20: 17', 'label': '1W20', 'total': 17}, False)
    dm.network_manager.send_message.assert_not_called()
    report({'text': '1W20: 12', 'label': '1W20', 'total': 12}, True)
    sent = dm.network_manager.send_message.call_args_list
    assert [c.args[0] for c in sent] == [addr]
    assert sent[0].args[1:] == ('TRIGGER_MESSAGE', {'message': 'Der DM würfelt 1W20: 12', 'title': 'Wurf des DM'})
    logged = [c.args[0] for c in dm.log_message.call_args_list]
    assert logged == ['DM würfelt verdeckt: 1W20: 17', 'DM würfelt offen: 1W20: 12']


# -- Gruppenrast -------------------------------------------------------------------------
def test_long_rest_plan_restores_everyone_without_touching_the_originals():
    from ui.group_rest_dialog import plan_rest
    a, b = hero('A', hp=1), hero('B', hp=3)
    a.hit_dice = 0
    changes, notes = plan_rest([a, b], 'long')
    assert not notes and [c.name for c, _m in changes] == ['A', 'B']
    assert all(c.hit_points == c.max_hit_points for c, _m in changes)
    assert changes[0][0].hit_dice == 1 and a.hit_dice == 0 and a.hit_points == 1


def test_short_rest_plan_rests_everyone_and_reports_missing_dice():
    from ui.group_rest_dialog import plan_rest, suggested_dice
    a, b, c = hero('A', hp=1), hero('B', hp=2), hero('C')
    b.hit_dice = 0
    assert (suggested_dice(a), suggested_dice(b), suggested_dice(c)) == (1, 0, 0)
    changes, notes = plan_rest([a, b, c], 'short', {a.character_id: 1, b.character_id: 1})
    assert [x.name for x, _m in changes] == ['A', 'C']  # C rastet ohne Trefferwürfel mit
    assert changes[0][0].hit_dice == a.hit_dice - 1
    assert changes[1][0].hit_dice == c.hit_dice and 'ohne Trefferwürfel' in changes[1][1]
    assert notes == ['B: Nicht genug Trefferwürfel für diese Rast.']


def test_dm_group_rest_commits_every_hero_and_tells_the_players():
    dm, addr, char = dm_screen()
    offline = hero('Bo', hp=2)
    dm.game_manager.offline_players = [offline]
    char.hit_points = 1
    assert dm.group_rest('long') is None
    gm = dm.game_manager
    assert gm.online_players[char.name].hit_points == char.max_hit_points
    assert gm.offline_players[0].hit_points == offline.max_hit_points
    sent = [c.args for c in dm.network_manager.send_message.call_args_list if c.args[1] == 'TRIGGER_MESSAGE']
    assert sent == [(addr, 'TRIGGER_MESSAGE', {'message': 'Die Gruppe macht eine lange Rast. Deine Werte sind aktualisiert.',
                                               'title': 'Lange Rast'})]


def test_dm_short_rest_without_dice_still_restores_class_resources():
    dm, _addr, char = dm_screen()
    gm_char = dm.game_manager.online_players[char.name]
    gm_char.used_resources = {'second_wind': 1}
    assert dm.group_rest('short', {char.character_id: 0}) is None
    assert dm.game_manager.online_players[char.name].used_resources == {}


# -- Karteneditor: „Keine“ ---------------------------------------------------------------
def test_none_choice_is_german_and_old_values_still_count_as_none():
    from ui.map_editor_drawing import NONE_CHOICE, is_none_choice
    assert NONE_CHOICE == 'Keine'
    assert all(is_none_choice(v) for v in ('Keine', 'None', '', None, ' keine '))
    assert not is_none_choice('Goblin')
