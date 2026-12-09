"""Gelegenheitsangriffe und Rückzug auf der Karte (core/game_reactions.py)."""
from core import class_features as cf
from core import conditions, items
from tests.test_class_features import FixedRng, goblin, hero, session, turn_of


def test_leaving_reach_provokes_one_attack_and_uses_the_reaction():
    kira = hero(weapon='Langschwert')
    gob = goblin()
    gm = session((kira, (2, 2)), (gob, (2, 3)))
    ok, reason = gm.move_object(kira.name, (2, 0), rng=FixedRng(15))
    assert ok and reason == 'Move successful.'
    events = gm.last_move['events']
    assert [(e['attacker'], e['target'], e['pos']) for e in events] == [(gob.name, kira.name, (2, 2))]
    assert events[0]['result']['opportunity'] and events[0]['result']['hit']
    assert kira.hit_points == 10 - 8  # 1W6+2 mit Höchstwurf
    assert gm.find_object_pos(kira.name) == (2, 0) and gm.turn_action_state['movement_left'] == gm.movement_tiles(kira) - 2
    assert gm.reaction_used(gob)
    gm.move_object(kira.name, (3, 0))  # weit weg: keine Reichweite mehr, keine Reaktion
    assert gm.last_move['events'] == []


def test_moving_around_the_enemy_inside_its_reach_is_free():
    kira = hero(weapon='Langschwert')
    gob = goblin()
    gm = session((kira, (2, 2)), (gob, (2, 3)))
    gm.move_object(kira.name, (3, 2))  # diagonal immer noch neben dem Goblin
    assert gm.last_move['events'] == [] and not gm.reaction_used(gob)


def test_the_reaction_comes_back_at_the_start_of_the_own_turn():
    kira = hero(weapon='Langschwert', level=5)
    kira.max_hit_points = kira.hit_points = 200
    gob = goblin()
    gm = session((kira, (2, 2)), (gob, (2, 3)))
    gm.move_object(kira.name, (2, 1), rng=FixedRng(1))
    assert len(gm.last_move['events']) == 1
    gm.move_object(kira.name, (2, 2))
    gm.move_object(kira.name, (2, 1))
    assert gm.last_move['events'] == []  # Reaktion schon verbraucht
    turn_of(gm, gob.name)
    assert not gm.reaction_used(gob)


def test_disengage_and_cunning_action_prevent_opportunity_attacks():
    kira = hero(weapon='Langschwert')
    gob = goblin()
    gm = session((kira, (2, 2)), (gob, (2, 3)))
    result = gm.use_feature(kira.name, 'disengage')
    assert result['success'] and gm.turn_action_state['action_used']
    gm.move_object(kira.name, (2, 0))
    assert gm.last_move['events'] == [] and not gm.reaction_used(gob)

    rogue = hero('Rin', 'Schurke', level=2, weapon='Kurzschwert')
    gob2 = goblin('Goblin #2')
    gm = session((rogue, (2, 2)), (gob2, (2, 3)))
    names = [e['name'] for e in cf.actions(rogue)]
    assert 'Gewandtes Handeln: Rückzug' in names and 'Rückzug' in names
    assert gm.use_feature(rogue.name, 'cunning_disengage')['success']
    assert gm.turn_action_state['bonus_used'] and not gm.turn_action_state['action_used']
    gm.move_object(rogue.name, (2, 0))
    assert gm.last_move['events'] == []


def test_step_of_the_wind_can_disengage():
    monk = hero('Mei', 'Mönch', level=2)
    gob = goblin()
    gm = session((monk, (2, 2)), (gob, (2, 3)))
    ki = cf.resource_left(monk, 'ki')
    assert gm.use_feature(monk.name, 'step_of_wind', 1)['success']
    assert cf.resource_left(monk, 'ki') == ki - 1 and gm.turn_action_state['disengaged']
    gm.move_object(monk.name, (2, 0))
    assert gm.last_move['events'] == []


def test_heroes_strike_enemies_that_run_and_a_kill_stops_the_move():
    kira = hero(weapon='Langschwert')
    gob = goblin(hp=3)
    other = goblin('Goblin #2', hp=30)
    gm = session((gob, (2, 3)), (kira, (2, 2)), (other, (6, 10)))
    ok, reason = gm.move_object(gob.name, (2, 6), rng=FixedRng(15))
    assert ok and reason == f'{gob.name} wird unterwegs aufgehalten.'
    event = gm.last_move['events'][0]
    assert event['attacker'] == kira.name and event['result']['attack_name'] == 'Langschwert'
    assert event['result']['combat_result'] == 'DEFEATED'
    assert gob not in gm.enemies and gm.find_object_pos(gob.name) is None
    assert gm.get_current_turn_info()['name'] == kira.name  # der Nächste ist dran


def test_a_hero_with_a_bow_punches_and_a_downed_hero_stops():
    archer = hero('Ari', weapon='Langbogen')
    gob = goblin()
    gm = session((gob, (2, 3)), (archer, (2, 2)))
    gm.move_object(gob.name, (2, 6), rng=FixedRng(15))
    assert gm.last_move['events'][0]['result']['attack_name'] == 'Unbewaffneter Schlag'

    kira = hero(weapon='Langschwert')
    kira.hit_points = 3
    gob2 = goblin('Goblin #2')
    gm = session((kira, (2, 2)), (gob2, (2, 3)))
    ok, reason = gm.move_object(kira.name, (2, 0), rng=FixedRng(15))
    assert ok and gm.last_move['stopped'] and kira.hit_points == 0
    assert gm.find_object_pos(kira.name) == (2, 2) and gm.turn_action_state['movement_left'] == 0


def test_invisible_movers_blind_watchers_and_dm_moves_do_not_provoke():
    kira = hero(weapon='Langschwert')
    gob = goblin()
    gm = session((kira, (2, 2)), (gob, (2, 3)))
    conditions.add(kira, 'invisible', 10)
    gm.move_object(kira.name, (2, 0))
    assert gm.last_move['events'] == []

    kira2 = hero('Kim', weapon='Langschwert')
    gob2 = goblin('Goblin #2')
    gm = session((kira2, (2, 2)), (gob2, (2, 3)))
    conditions.add(gob2, 'blinded', 10)
    gm.move_object(kira2.name, (2, 0))
    assert gm.last_move['events'] == []

    gob3 = goblin('Goblin #3')
    kira3 = hero('Kai', weapon='Langschwert')
    gm = session((kira3, (2, 2)), (gob3, (2, 3)))
    gm.move_object(kira3.name, (2, 0), dm_override=True)
    assert gm.last_move['events'] == []


def test_reach_weapons_and_escape_the_horde():
    pike = hero('Pia', weapon='Hellebarde')
    gob = goblin()
    gm = session((gob, (2, 4)), (pike, (2, 2)))
    gm.move_object(gob.name, (2, 6), rng=FixedRng(15))  # verlässt 3 m Reichweite
    assert [e['attacker'] for e in gm.last_move['events']] == [pike.name]

    ranger = hero('Rana', 'Waldläufer', level=7, weapon='Kurzschwert')
    ranger.subclasses = {'Waldläufer': 'hunter'}
    ranger.class_choices = {'hunter_defense': 'escape'}
    gob2 = goblin('Goblin #2')
    gm = session((ranger, (2, 2)), (gob2, (2, 3)))
    gm.move_object(ranger.name, (2, 0), rng=FixedRng(15))
    detail = gm.last_move['events'][0]['result']['roll_detail']
    assert 'Der Horde entkommen' in detail and 'Nachteil' in detail


def test_enemy_ai_walks_away_and_the_hero_reacts():
    pike = hero('Pia', weapon='Hellebarde')
    gob = goblin(hp=60)
    far = hero('Lia', weapon='Langschwert')
    gm = session((gob, (2, 4)), (pike, (2, 2)), (far, (2, 10)))
    conditions.add_from_spell(gob, 'frightened', 10, 'Furcht', by=pike.name)  # nicht näher an Pia: läuft zu Lia
    events = gm.auto_turn()
    assert events[0]['type'] == 'move' and events[0]['path'][0] == (2, 4)
    reaction = [e for e in events if e.get('opportunity')]
    assert reaction and reaction[0]['attacker'] == pike.name and reaction[0]['pos'] == (2, 4)
    assert gm.reaction_used(pike)


def test_new_actions_survive_wild_shape_filter():
    druid = hero('Dara', 'Druide', level=2)
    assert any(e['key'] == 'disengage' for e in cf.actions(druid))
    assert items.UNARMED == 'Unbewaffneter Schlag'
