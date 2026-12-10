"""Standardaktionen Helfen, Verstecken, Suchen und Bereithalten, verborgene Fallen (core/game_actions.py)."""
from core import class_features as cf
from core import conditions, items, map_look
from core.game_actions import passive_perception
from core.game_manager import GameManager
from tests.test_class_features import FixedRng, Seq, arena, goblin, hero, session, turn_of
from utils import formats


def wall(gm, *spots):
    for spot in spots:
        gm.map_data['tiles'][spot]['type'] = 'Wall'


def trap(gm, spot, dc=None, found=False):
    furniture = {'type': 'trap', 'is_mimic': False}
    if dc is not None:
        furniture['dc'] = dc
    if found:
        furniture['found'] = True
    gm.map_data['tiles'][spot]['furniture'] = furniture
    return furniture


def test_standard_actions_are_listed_for_every_hero():
    keys = [e['key'] for e in cf.actions(hero())]
    assert keys[-6:] == ['help', 'hide', 'search', 'ready', 'mount', 'mount']
    rogue = [e['key'] for e in cf.actions(hero('Rin', 'Schurke', level=2))]
    assert 'cunning_hide' in rogue


# -- Helfen -------------------------------------------------------------------------------------
def test_help_gives_the_next_ally_advantage_once_until_the_helpers_turn():
    kira, lia = hero(weapon='Langschwert'), hero('Lia', weapon='Langschwert')
    gob = goblin()
    gm = session((kira, (2, 2)), (lia, (3, 3)), (gob, (2, 3)))
    assert gm.use_feature(kira.name, 'help', None, (5, 5))['reason'] == 'Einen Gegner antippen, den du ablenkst.'
    result = gm.use_feature(kira.name, 'help', None, (2, 3))
    assert result['success'] and gm.turn_action_state['action_used'] and gm.helps == {gob.name: kira.name}
    assert gm.help_mode(kira, gob, consume=False) is None  # der Helfer selbst bekommt keinen Vorteil
    turn_of(gm, lia.name)
    first = gm.handle_attack(lia.name, gob.name, rng=Seq(2, 18, 3))
    assert 'Hilfe (Kira)' in first['roll_detail'] and first['hit']
    assert gm.helps == {}
    gm.helps[gob.name] = kira.name
    turn_of(gm, kira.name)  # zu Beginn des eigenen Zugs endet die Ablenkung
    assert gm.helps == {}


def test_help_needs_an_adjacent_foe():
    kira = hero()
    gob = goblin()
    gm = session((kira, (2, 2)), (gob, (2, 5)))
    assert gm.use_feature(kira.name, 'help', None, (2, 5))['reason'] == 'Helfen geht nur gegen einen Gegner direkt neben dir.'
    assert not gm.turn_action_state['action_used']


def test_help_also_counts_for_spell_attacks():
    kira, lia = hero(), hero('Lia')
    gob = goblin()
    gm = session((kira, (2, 2)), (lia, (2, 1)), (gob, (2, 3)))
    gm.helps[gob.name] = kira.name
    adv, _dis = gm.ability_modes(lia, gob)
    assert 'Hilfe (Kira)' in adv and gm.helps == {}


# -- Verstecken ---------------------------------------------------------------------------------
def test_hiding_in_plain_sight_is_refused():
    rin = hero('Rin', 'Schurke', level=2, weapon='Kurzschwert')
    gob = goblin()
    gm = session((rin, (2, 1)), (gob, (2, 6)))
    result = gm.use_feature(rin.name, 'hide')
    assert not result['success'] and 'Goblin #1 sieht die Figur deutlich' in result['reason']
    assert not gm.turn_action_state['action_used']


def test_hiding_behind_a_wall_beats_passive_perception_and_gives_advantage():
    rin = hero('Rin', 'Schurke', level=2, weapon='Kurzschwert')
    gob = goblin()
    gm = session((rin, (2, 1)), (gob, (2, 3)))
    wall(gm, (2, 2), (1, 2), (3, 2))
    result = gm.use_feature(rin.name, 'cunning_hide', rng=FixedRng(15))
    assert result['success'] and 'versteckt sich' in result['text']
    assert gm.turn_action_state['bonus_used'] and not gm.turn_action_state['action_used']
    stealth = conditions.stealth_of(rin)
    assert stealth >= 15 + 3 and passive_perception(gob) == 10
    assert 'Versteckt' in conditions.labels(rin, with_rounds=False)
    # der Goblin greift die Versteckte mit Nachteil an
    _adv, dis = conditions.attack_mode(gob, rin, 1, None)
    assert 'Versteckt (Rin)' in dis
    # aus dem Versteck: Vorteil, danach ist sie entdeckt
    gm.map_data['tiles'][(2, 2)]['type'] = 'Floor'
    gm.move_object(rin.name, (2, 2), dm_override=True)
    attack = gm.handle_attack(rin.name, gob.name, rng=Seq(3, 17, 3))
    assert 'Versteckt (Rin)' in attack['roll_detail']
    assert conditions.stealth_of(rin) is None


def test_a_bad_stealth_roll_is_noticed():
    rin = hero('Rin', 'Schurke', level=2)
    gob = goblin()
    gm = session((rin, (2, 1)), (gob, (2, 3)))
    wall(gm, (2, 2), (1, 2), (3, 2))
    gm.alert(gob)  # hat die Helden schon bemerkt
    result = gm.use_feature(rin.name, 'hide', rng=FixedRng(1))
    assert result['success'] and 'bemerkt die Figur' in result['text']
    assert conditions.stealth_of(rin) is None and gm.turn_action_state['action_used']


def test_stepping_into_clear_view_ends_hiding_but_cover_keeps_it():
    rin = hero('Rin', 'Schurke', level=2)
    gob = goblin()
    gm = session((rin, (2, 1)), (gob, (2, 6)))
    wall(gm, (2, 3), (1, 3), (3, 3))
    gm.alert(gob)
    conditions.hide(rin, 20)
    gm.move_object(rin.name, (1, 1))  # weiter hinter der Mauer
    assert conditions.stealth_of(rin) == 20
    gm.move_object(rin.name, (5, 1))  # freie Sicht auf den Goblin
    assert conditions.stealth_of(rin) is None


def test_attacking_or_casting_reveals_the_hider():
    rin = hero('Rin', 'Schurke', level=2)
    gm = session((rin, (2, 1)), (goblin(), (2, 6)))
    conditions.hide(rin, 18)
    assert gm.reveal(rin) is False and conditions.stealth_of(rin) is None


def test_enemies_ignore_hidden_heroes_and_search_for_them():
    rin = hero('Rin', 'Schurke', level=2)
    gob = goblin()
    gm = session((rin, (2, 1)), (gob, (2, 6)))
    gm.map_data['tiles'][(2, 2)]['furniture'] = {'type': 'rock', 'is_mimic': False}  # halbe Deckung
    gm.alert(gob)
    conditions.hide(rin, 40)
    turn_of(gm, gob.name)
    gm.turn_action_state['movement_left'] = 0  # festgehalten: kann nur suchen
    events = gm.auto_turn()
    assert [e['type'] for e in events] == ['wait'] and events[0]['search']
    assert 'findet niemanden' in events[0]['reason'] and gm.turn_action_state['action_used']
    assert conditions.stealth_of(rin) == 40 and rin.hit_points == rin.max_hit_points
    conditions.hide(rin, 1)
    turn_of(gm, gob.name)
    gm.turn_action_state['movement_left'] = 0
    events = gm.auto_turn()
    assert events[0]['search'] and 'findet Rin' in events[0]['reason']
    assert conditions.stealth_of(rin) is None


def test_enemies_go_looking_for_a_hidden_hero_and_attack_once_they_see_her():
    rin = hero('Rin', 'Schurke', level=2)
    gob = goblin()
    gm = session((rin, (2, 1)), (gob, (2, 4)))
    wall(gm, (2, 3), (1, 3), (3, 3))
    gm.alert(gob)
    conditions.hide(rin, 40)
    turn_of(gm, gob.name)
    events = gm.auto_turn()
    assert events[0]['type'] == 'move' and conditions.stealth_of(rin) is None  # um die Mauer herum gesehen
    assert any(e['type'] == 'attack' and e['target'] == rin.name for e in events)


def test_a_hidden_party_sneaks_past_unaware_enemies():
    rin = hero('Rin', 'Schurke', level=2)
    gob = goblin()
    gm = GameManager(lambda m: None)
    gm.map_data = arena()
    gm.offline_players = [rin]
    gm.enemies = [gob]
    gm.map_data['tiles'][(2, 1)]['object'] = rin.name
    gm.map_data['tiles'][(2, 8)]['object'] = gob.name
    conditions.hide(rin, 15)
    assert not gm.is_aware(gob)
    gm.move_object(rin.name, (2, 6), dm_override=True)  # in Sicht, aber leise genug
    assert not gm.is_aware(gob) and conditions.stealth_of(rin) == 15
    conditions.remove(rin, conditions.HIDDEN)
    assert gm.is_aware(gob)


# -- Suchen und Fallen --------------------------------------------------------------------------
def test_search_finds_traps_in_sight_and_the_players_see_them():
    kira = hero()
    gm = session((kira, (2, 1)), (goblin(), (7, 11)))
    near = trap(gm, (2, 4), dc=12)
    far = trap(gm, (2, 10), dc=12)
    result = gm.use_feature(kira.name, 'search', rng=FixedRng(15))
    assert result['success'] and 'eine Falle 3 Felder entfernt' in result['text']
    assert near.get('found') and not far.get('found')
    tile = gm.map_data['tiles'][(2, 4)]
    assert map_look.lookable(tile, dm=False) and map_look.usable(tile, dm=False)
    assert map_look.describe(tile, dm=False).startswith('Entdeckte Falle:')
    assert not map_look.lookable(gm.map_data['tiles'][(2, 10)], dm=False)
    clean = formats._tile(tile)
    assert clean['furniture']['found'] is True and clean['furniture']['dc'] == 12


def test_a_failed_search_finds_nothing():
    kira = hero()
    gm = session((kira, (2, 1)), (goblin(), (7, 11)))
    hidden = trap(gm, (2, 4), dc=25)
    result = gm.use_feature(kira.name, 'search', rng=FixedRng(2))
    assert result['text'].endswith('findet nichts.') and not hidden.get('found')


def test_passive_perception_spots_a_trap_and_the_hero_stops_in_front_of_it():
    kira = hero()
    gm = session((kira, (2, 0)), (goblin(), (7, 11)))
    assert passive_perception(kira) >= 12
    found = trap(gm, (2, 4), dc=12)
    ok, text = gm.move_object(kira.name, (2, 4))
    assert ok and found.get('found') and found['type'] == 'trap'
    assert gm.find_object_pos(kira.name) == (2, 3) and kira.hit_points == kira.max_hit_points
    hidden = trap(gm, (5, 3), dc=30)  # zu gut versteckt: schnappt zu
    gm.move_object(kira.name, (5, 3))
    assert hidden['type'] == 'trap_sprung' and kira.hit_points < kira.max_hit_points


def test_disarming_a_found_trap_needs_thieves_tools():
    rin = hero('Rin', 'Schurke', level=2)
    gm = session((rin, (2, 2)), (goblin(), (7, 11)))
    furniture = trap(gm, (2, 3), dc=15, found=True)
    ok, text = gm.disarm_trap(rin.name, (2, 3))
    assert not ok and 'Diebeswerkzeug' in text
    items.add_to_inventory(rin, items.new_entry('Diebeswerkzeug'))
    ok, text = gm.disarm_trap(rin.name, (2, 3), rng=FixedRng(15))
    assert ok and 'entschärft' in text and furniture['type'] == 'trap_sprung' and furniture['disarmed']
    assert gm.turn_action_state['action_used']
    assert map_look.describe(gm.map_data['tiles'][(2, 3)], dm=False) == 'Entschärfte Falle: harmlos.'


def test_a_clumsy_disarm_springs_the_trap():
    rin = hero('Rin', 'Schurke', level=2)
    items.add_to_inventory(rin, items.new_entry('Diebeswerkzeug'))
    gm = session((rin, (2, 2)), (goblin(), (7, 11)))
    furniture = trap(gm, (2, 3), dc=20, found=True)
    ok, text = gm.disarm_trap(rin.name, (2, 3), rng=FixedRng(1))
    assert ok and 'löst die Falle' in text
    assert furniture['type'] == 'trap_sprung' and rin.hit_points < rin.max_hit_points


# -- Bereithalten -------------------------------------------------------------------------------
def test_a_readied_attack_hits_the_foe_that_comes_into_reach():
    kira = hero(weapon='Langschwert')
    gob = goblin()
    gm = session((kira, (2, 2)), (gob, (2, 6)))
    result = gm.use_feature(kira.name, 'ready')
    assert result['success'] and kira.name in gm.readied and gm.turn_action_state['action_used']
    turn_of(gm, gob.name)
    gm.move_object(gob.name, (2, 3), rng=FixedRng(15))
    events = gm.last_move['events']
    assert [(e['attacker'], e.get('readied')) for e in events] == [(kira.name, True)]
    assert events[0]['result']['readied'] and gm.reaction_used(kira) and kira.name not in gm.readied
    assert gob.hp < 40


def test_a_readied_attack_ends_at_the_next_own_turn():
    kira = hero(weapon='Langschwert')
    gob = goblin()
    gm = session((kira, (2, 2)), (gob, (2, 6)))
    gm.use_feature(kira.name, 'ready')
    turn_of(gm, kira.name)
    assert gm.readied == {}
    snap = gm.capture_snapshot()
    assert snap['readied'] == {} and snap['helps'] == {}
