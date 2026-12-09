"""Überraschung beim Kampfbeginn (SRD 5.1)."""
from core.game_manager import GameManager
from tests.test_class_features import arena, goblin, hero


def battle(*figures, walls=()):
    gm = GameManager(lambda m: None)
    gm.map_data = arena()
    for pos in walls:
        gm.map_data['tiles'][pos]['type'] = 'Wall'
    gm.offline_players = [f for f, _ in figures if not hasattr(f, 'hp')]
    gm.enemies = [f for f, _ in figures if hasattr(f, 'hp')]
    for figure, pos in figures:
        gm.map_data['tiles'][pos]['object'] = figure.name
    return gm


def play_until(gm, name):
    for _ in range(len(gm.initiative_order) + 1):
        if gm.get_current_turn_info()['name'] == name:
            return gm.turn_action_state
        gm.end_turn()
    raise AssertionError(name)


def test_unseen_enemies_are_surprised_and_lose_their_first_turn():
    kira = hero(weapon='Langschwert')
    seen, hidden = goblin('Goblin #1'), goblin('Goblin #2')
    walls = [(r, 6) for r in range(8)]  # Wand trennt den zweiten Goblin ab
    gm = battle((kira, (2, 1)), (seen, (2, 3)), (hidden, (2, 9)), walls=walls)
    gm.roll_initiative_for_all(players=[kira])
    assert gm.surprised == {hidden.name}
    assert gm.reaction_used(hidden) and not gm.reaction_used(seen)
    gm.alert(hidden)  # bemerkt die Helden noch in Runde 1, bleibt aber überrascht
    state = play_until(gm, hidden.name)
    assert state['surprised'] and state['movement_left'] == 0 and state['attacks_left'] == 0
    events = gm.auto_turn()
    assert events[0]['type'] == 'wait' and 'überrascht' in events[0]['reason']
    gm.end_turn()
    assert hidden.name not in gm.surprised and not gm.reaction_used(hidden)
    state = play_until(gm, hidden.name)
    assert not state.get('surprised') and state['attacks_left'] == 1


def test_ambush_surprises_the_heroes_until_their_turn_ends():
    kira, lia = hero(weapon='Langschwert'), hero('Lia', weapon='Langschwert')
    gob = goblin()
    gm = battle((kira, (2, 1)), (lia, (2, 2)), (gob, (2, 3)))
    gm.roll_initiative_for_all(players=[kira, lia], heroes_surprised=True)
    assert gm.surprised == {kira.name, lia.name}
    state = play_until(gm, kira.name)
    assert state['surprised'] and state['action_used'] and state['bonus_used']
    assert gm.move_object(kira.name, (3, 1))[1] == 'Target not reachable with remaining movement.'
    assert gm.handle_attack(kira.name, gob.name)['reason'] == 'No attacks left.'
    snap = gm.capture_snapshot()
    assert set(snap['surprised']) == gm.surprised
    gm.end_turn()
    assert kira.name not in gm.surprised


def test_surprise_ends_with_the_first_round_and_without_any_unaware_foe():
    kira = hero(weapon='Langschwert')
    gob = goblin()
    gm = battle((kira, (2, 1)), (gob, (2, 3)))
    gm.roll_initiative_for_all(players=[kira])
    assert gm.surprised == set()
    gm2 = battle((hero('Lia', weapon='Langschwert'), (2, 1)), (goblin('Goblin #2'), (2, 3)))
    gm2.roll_initiative_for_all(players=list(gm2.offline_players), heroes_surprised=True)
    for _ in range(len(gm2.initiative_order)):
        gm2.end_turn()
    assert gm2.round_number == 2 and gm2.surprised == set()
