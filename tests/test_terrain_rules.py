"""Gelände nach SRD 5.1 (core/terrain.py, core/game_terrain.py): schwieriges Gelände, tiefes Wasser, Gruben und
Abgründe, Stürze mit Federfall und Langsamem Fall, Luft anhalten und Unterwasserkampf."""
from core import class_features as cf, combat, conditions, items, terrain, zones
from core.enemy import Enemy, enemy_from_data
from tests.test_class_features import FixedRng, goblin, hero, session, turn_of
from tests.test_spells_in_combat import caster
from utils.data_manager import ENEMY_DATA
from utils.map_actions import find_path, reachable_tiles


def paint(gm, cells, style):
    for pos in cells:
        gm.map_data['tiles'][pos]['style'] = style
    gm.refresh_terrain()


def give(character, name, attune=False):
    items.add_to_inventory(character, items.new_entry(name))
    index = len(character.inventory) - 1
    if items.resolve(character.inventory[index])['slot']:
        items.equip(character, index)
    if attune:
        items.attune(character, index)
    return index


def test_difficult_terrain_costs_double_except_for_flyers_and_land_stride():
    kira = hero()
    gm = session((kira, (0, 0)))
    paint(gm, [(0, 1), (0, 2)], 'geroell')
    reach = reachable_tiles(gm.map_data, (0, 0), 6, gm.move_profile(kira))
    assert reach[(0, 1)] == 2 and reach[(0, 2)] == 4
    assert reachable_tiles(gm.map_data, (0, 0), 6, {'air': True})[(0, 2)] == 2
    assert reachable_tiles(gm.map_data, (0, 0), 6, {'stride': True})[(0, 2)] == 2
    budget = gm.turn_action_state['movement_left']
    ok, _ = gm.move_object('Kira', (0, 2))
    assert ok and gm.turn_action_state['movement_left'] == budget - 4
    druid = hero('Dara', cls='Druide', level=6)
    druid.subclass = 'land'
    assert terrain.land_stride(druid) == cf.has_sub(druid, cf.DRUID, 'land', 6)


def test_the_cheapest_way_walks_around_rubble():
    kira = hero()
    gm = session((kira, (1, 0)))
    paint(gm, [(1, 1), (1, 2), (1, 3)], 'schlamm')
    path = find_path(gm.map_data, (1, 0), (1, 4), gm.move_profile(kira))
    assert not any(gm.map_data['tiles'][p].get('style') for p in path)
    assert gm._path_cost((1, 0), (1, 4), 10, gm.move_profile(kira)) == 6


def test_web_and_spirit_guardians_slow_movement_but_freedom_of_movement_ignores_them():
    kira = hero()
    cleric = goblin('Priester', hp=30)
    gm = session((kira, (4, 0)), (cleric, (4, 9)))
    zones.add_zone(gm.map_data, 'Netz', 'Kira', (4, 2), [(4, 1), (4, 2)])
    assert reachable_tiles(gm.map_data, (4, 0), 6, gm.move_profile(kira))[(4, 2)] == 4
    cf.add_effect(kira, 'Bewegungsfreiheit', cf.FREEDOM, 600)
    assert reachable_tiles(gm.map_data, (4, 0), 6, gm.move_profile(kira))[(4, 2)] == 2
    cf.remove_effect(kira, cf.FREEDOM)
    zones.add_zone(gm.map_data, 'Geisterwächter', 'Priester', (4, 9), [])
    assert gm.move_profile(kira)['hindered'] == ['Priester']
    reach = reachable_tiles(gm.map_data, (4, 5), 6, gm.move_profile(kira))
    assert reach[(4, 6)] == 2  # in der Aura des Gegners
    assert 'hindered' not in gm.move_profile(cleric)


def test_deep_water_costs_double_without_a_swim_speed():
    kira = hero()
    shark = goblin('Hai', hp=30)
    shark.swims = True
    gm = session((kira, (0, 0)), (shark, (3, 0)))
    paint(gm, [(0, 1), (0, 2), (3, 1), (3, 2)], 'tiefwasser')
    assert reachable_tiles(gm.map_data, (0, 0), 6, gm.move_profile(kira))[(0, 2)] == 4
    assert reachable_tiles(gm.map_data, (3, 0), 6, gm.move_profile(shark))[(3, 2)] == 2
    give(kira, 'Ring des Schwimmens')
    assert gm.move_profile(kira).get('swim') and \
        reachable_tiles(gm.map_data, (0, 0), 6, gm.move_profile(kira))[(0, 2)] == 2
    assert enemy_from_data('Sahuagin #1', ENEMY_DATA['Sahuagin']).swims
    assert Enemy.from_dict(shark.to_dict()).swims


def test_fighting_underwater_gives_disadvantage_except_with_a_dagger_and_resists_fire():
    kira = hero(weapon='Langschwert')
    gob = goblin(hp=60)
    gm = session((kira, (2, 2)), (gob, (2, 3)))
    paint(gm, [(2, 2)], 'tiefwasser')
    log = []
    gm.logger = log.append
    gm.handle_attack('Kira', gob.name, rng=FixedRng(10))
    assert any('unter Wasser' in line for line in log)
    log.clear()
    turn_of(gm, 'Kira')
    give(kira, 'Dolch')
    kira.inventory[-1]['equipped'] = True
    profile = dict(gm._select_attack(kira, None), base='Dolch')
    adv, dis = [], []
    gm.terrain_modes(kira, gob, profile, 1, adv, dis)
    assert dis == []
    assert kira.submerged and combat.adjust_damage(kira, 10, 'Feuer')[0] == 5
    assert gm.underwater(kira) and not gm.underwater(gob)


def test_nobody_walks_into_a_pit_but_a_shove_drops_the_goblin_in():
    kira = hero()
    gob = goblin(hp=60)
    gm = session((kira, (2, 1)), (gob, (2, 2)))
    paint(gm, [(2, 3)], 'grube')
    assert (2, 3) not in reachable_tiles(gm.map_data, (2, 2), 6, gm.move_profile(gob))
    assert gm.push_away(kira, gob, 1) == 1
    assert gm.find_object_pos(gob.name) == (2, 3)
    assert 54 <= gob.hp <= 59 and conditions.has(gob, 'prone')
    assert gob.name in gm.fallen and gm.check_falls() == []  # stürzt nur einmal
    cost = reachable_tiles(gm.map_data, (2, 3), 6, gm.move_profile(gob))
    assert cost[(2, 4)] == terrain.CLIMB_OUT  # herausklettern


def test_falling_into_a_chasm_and_feather_fall_from_a_friend():
    kira = hero(level=5)
    lyra = caster('Lyra', level=3, spells_known={1: ['Federfall']})
    gm = session((kira, (1, 1)), (lyra, (1, 4)))
    slots = int(lyra.current_spell_slots.get('1', lyra.current_spell_slots.get(1, 0)))
    event = gm.fall(kira, 30, FixedRng(6))
    assert event['caster'] == 'Lyra' and event['damage'] == 0 and kira.hit_points == 50
    assert gm.reaction_used(lyra)
    assert int(lyra.current_spell_slots.get('1', lyra.current_spell_slots.get(1, 0))) == slots - 1
    event = gm.fall(kira, 30, FixedRng(6))  # Lyras Reaktion ist verbraucht
    assert event['damage'] == 60 and kira.hit_points == 0 and conditions.has(kira, 'prone')


def test_small_falls_do_not_waste_a_slot_and_the_ring_of_feather_falling_always_helps():
    kira = hero(level=5)
    lyra = caster('Lyra', level=3, spells_known={1: ['Federfall']})
    gm = session((kira, (1, 1)), (lyra, (1, 4)))
    event = gm.fall(kira, 3, FixedRng(4))
    assert 'caster' not in event and event['damage'] == 4
    give(kira, 'Ring des Federfalls', attune=True)
    event = gm.fall(kira, 60, FixedRng(6))
    assert event['damage'] == 0 and 'Ring des Federfalls' in event['text']


def test_a_monk_slows_the_fall():
    monk = hero('Mo', cls='Mönch', level=5)
    gm = session((monk, (1, 1)))
    event = gm.fall(monk, 30, FixedRng(6))  # 10W6 = 60, Langsamer Fall −25
    assert event['damage'] == 35 and monk.hit_points == 15 and 'Langsamer Fall −25' in event['text']


def test_a_flyer_over_the_chasm_falls_when_knocked_prone():
    kira = hero()
    bat = goblin('Riesenfledermaus', hp=200)
    bat.flies = True
    gm = session((kira, (1, 1)), (bat, (3, 3)))
    paint(gm, [(3, 3)], 'abgrund')
    assert gm.check_falls() == [] and bat.hp == 200
    conditions.add(bat, 'prone')
    gm.end_turn()
    assert bat.hp < 200 and bat.name in gm.fallen


def test_the_dm_can_put_a_figure_into_a_pit_without_a_fall():
    kira = hero()
    gm = session((kira, (1, 1)))
    paint(gm, [(2, 2)], 'grube')
    ok, _ = gm.place_object('Kira', (2, 2))
    assert ok and kira.hit_points == 10 and gm.fallen == ['Kira']
    ok, _ = gm.move_object('Kira', (2, 2), dm_override=True)
    assert kira.hit_points == 10


def test_holding_breath_then_drowning_unless_water_breathing():
    kira = hero(level=3)  # Konstitution 14: 30 Runden Luft, danach noch 2 Runden
    gm = session((kira, (2, 2)))
    paint(gm, [(2, 2)], 'tiefwasser')
    lines = gm.breath_turn(kira)
    assert 'hält unter Wasser die Luft an (noch 30 Runden)' in lines[0]
    for _ in range(31):
        lines = gm.breath_turn(kira)
    assert 'geht unter Wasser die Luft aus' in lines[0] and kira.hit_points == 30
    lines = gm.breath_turn(kira)
    assert 'erstickt' in lines[0] and kira.hit_points == 0
    kira.hit_points = 30
    cf.add_effect(kira, 'Wasseratmung', cf.WATER_BREATHING, 100)
    gm.breath = {}
    assert gm.breath_turn(kira) == [] and gm.breath == {}


def test_water_breathing_potion_and_water_walk():
    kira = hero()
    gm = session((kira, (2, 1)))
    paint(gm, [(2, 2), (2, 3)], 'tiefwasser')
    index = give(kira, 'Trank der Wasseratmung')
    items.use(kira, index)
    assert terrain.breathes_water(kira)
    cf.add_effect(kira, 'Wasserwandeln', cf.WATER_WALK, 600)
    assert reachable_tiles(gm.map_data, (2, 1), 6, gm.move_profile(kira))[(2, 3)] == 2
    gm.move_object('Kira', (2, 3))
    assert not gm.underwater(kira)


def test_water_breathing_is_a_spell_with_a_map_effect_now():
    lyra = caster('Lyra', level=5, spells_known={3: ['Wasseratmung']})
    kira = hero()
    gm = session((lyra, (1, 1)), (kira, (1, 2)))
    result = gm.cast_spell_action('Lyra', 'Wasseratmung', 3, (1, 2))
    assert result.get('success'), result
    assert cf.effect(kira, cf.WATER_BREATHING) is not None


def test_looking_at_terrain_explains_the_rule():
    from core import map_look
    assert 'schwieriges Gelände' in map_look.describe({'type': 'Floor', 'style': 'geroell'})
    assert '10W6' in map_look.describe({'type': 'Floor', 'style': 'abgrund'})
    assert 'unter Wasser' in map_look.describe({'type': 'Floor', 'style': 'tiefwasser'})
    assert map_look.describe({'type': 'Floor'}) == 'Freies Feld.'
