"""Umwelt (core/environment.py, core/game_terrain.py, core/travel.py): Wetter auf der Karte, glattes und dünnes Eis,
eiskaltes Wasser, tiefer Schnee, klirrende Kälte, Gluthitze und große Höhe."""
from core import class_features as cf, conditions, environment, light, terrain, travel
from core.game_actions import passive_perception
from tests.test_class_features import FixedRng, goblin, hero, session
from tests.test_spells_in_combat import caster
from tests.test_terrain_rules import give, paint
from tests.test_travel_downtime import ration_hero
from utils.formats import decode_map, encode_map
from utils.map_actions import reachable_tiles


# -- Eis und Schnee ------------------------------------------------------------------------------------------------
def test_slippery_ice_is_difficult_and_a_failed_check_knocks_the_hero_prone():
    kira = hero()
    gm = session((kira, (2, 0)))
    paint(gm, [(2, 1), (2, 2)], 'eis')
    assert reachable_tiles(gm.map_data, (2, 0), 6, gm.move_profile(kira))[(2, 2)] == 4
    ok, text = gm.move_object('Kira', (2, 3), rng=FixedRng(1))
    assert ok and gm.find_object_pos('Kira') == (2, 1) and conditions.has(kira, 'prone')
    assert 'aufgehalten' in text
    assert any(e['type'] == 'slip' for e in gm.terrain_events)


def test_one_ice_check_per_turn_and_a_good_roll_keeps_the_balance():
    kira = hero()
    gm = session((kira, (2, 0)))
    paint(gm, [(2, 1), (2, 2), (2, 3)], 'eis')
    log = []
    gm.logger = log.append
    ok, _ = gm.move_object('Kira', (2, 3), rng=FixedRng(20))
    assert ok and gm.find_object_pos('Kira') == (2, 3) and not conditions.has(kira, 'prone')
    assert sum('Gleichgewicht' in line for line in log) == 1
    assert gm.turn_action_state['iced'] == ['Kira']


def test_boots_of_the_winterlands_ignore_ice_and_deep_snow():
    kira = hero()
    gm = session((kira, (2, 0)))
    paint(gm, [(2, 1)], 'eis')
    paint(gm, [(2, 2)], 'tiefschnee')
    give(kira, 'Stiefel der Winterlande', attune=True)
    assert terrain.winter_walk(kira) and gm.move_profile(kira).get('ice')
    assert reachable_tiles(gm.map_data, (2, 0), 6, gm.move_profile(kira))[(2, 2)] == 2
    ok, _ = gm.move_object('Kira', (2, 3), rng=FixedRng(1))
    assert ok and gm.find_object_pos('Kira') == (2, 3) and not conditions.has(kira, 'prone')


def test_deep_snow_slows_everyone_else():
    kira = hero()
    gm = session((kira, (2, 0)))
    paint(gm, [(2, 1)], 'tiefschnee')
    assert reachable_tiles(gm.map_data, (2, 0), 6, gm.move_profile(kira))[(2, 1)] == 2
    assert 'schwieriges Gelände' in terrain.describe({'type': 'Floor', 'style': 'tiefschnee'})


def test_thin_ice_breaks_under_too_much_weight_and_drops_the_hero_into_frigid_water():
    kira = hero()
    gm = session((kira, (2, 0)))
    paint(gm, [(2, 2), (2, 3), (3, 2), (3, 3)], 'duennes_eis')
    ok, text = gm.move_object('Kira', (2, 3), rng=FixedRng(1))  # trägt nur 3 × 5 kg
    assert ok and gm.find_object_pos('Kira') == (2, 2) and 'aufgehalten' in text
    tiles = gm.map_data['tiles']
    assert all(tiles[p]['style'] == 'eiswasser' for p in [(2, 2), (2, 3), (3, 2), (3, 3)])
    assert gm.underwater(kira) and kira.submerged
    assert any(e['type'] == 'ice' and 'Das dünne Eis bricht unter Kira' in e['text'] for e in gm.terrain_events)


def test_strong_thin_ice_keeps_its_rolled_limit():
    imp = goblin('Kobold', hp=10)
    imp.size = 'Tiny'
    gm = session((imp, (2, 2)))
    paint(gm, [(2, 2), (2, 3)], 'duennes_eis')
    assert gm.check_thin_ice(FixedRng(1)) == []  # 2 kg auf 15 kg Tragkraft
    assert gm.ice_limits == {'1,1': 15}
    assert gm.check_thin_ice(FixedRng(10)) == [] and gm.ice_limits == {'1,1': 15}
    ogre = goblin('Oger', hp=60)
    ogre.size = 'Large'
    gm.enemies.append(ogre)
    gm.map_data['tiles'][(2, 3)]['object'] = 'Oger'
    events = gm.check_thin_ice(FixedRng(10))
    assert events and events[0]['names'] == ['Kobold', 'Oger'] and gm.ice_limits == {}


def test_frigid_water_costs_exhaustion_after_con_minutes_unless_resistant():
    kira = hero()  # Konstitution 14: 14 Minuten = 140 Runden
    gm = session((kira, (2, 2)))
    paint(gm, [(2, 2)], 'eiswasser')
    cf.add_effect(kira, 'Wasseratmung', cf.WATER_BREATHING, 10000)
    lines = gm.chill_turn(kira, FixedRng(1))
    assert 'Nach 14 Minuten' in lines[0]
    for _ in range(149):
        lines = gm.chill_turn(kira, FixedRng(1))
    assert gm.chill['Kira'] == 150 and 'Erschöpfung 1' in lines[0] and conditions.exhaustion(kira) == 1
    give(kira, 'Stiefel der Winterlande', attune=True)  # Resistenz gegen Kälte
    for _ in range(10):
        lines = gm.chill_turn(kira, FixedRng(1))
    assert 'trotzt' in lines[0] and conditions.exhaustion(kira) == 1
    gm.move_object('Kira', (2, 3), dm_override=True)
    assert gm.chill_turn(kira) == [] and 'Kira' not in gm.chill


def test_frigid_water_is_deep_water():
    tile = {'type': 'Floor', 'style': 'eiswasser'}
    assert terrain.deep_water(tile) and 'Eiskalt' in terrain.describe(tile)
    assert terrain.thin_ice({'type': 'Floor', 'style': 'duennes_eis'})


# -- Wetter -------------------------------------------------------------------------------------------------------
def test_strong_wind_hampers_ranged_weapons_but_not_melee():
    kira = hero(weapon='Langbogen')
    gob = goblin(hp=60)
    gm = session((kira, (2, 2)), (gob, (2, 7)))
    profile = gm._select_attack(kira, None)
    gm.set_weather(['wind'])
    adv, dis = [], []
    gm.terrain_modes(kira, gob, profile, 5, adv, dis)
    assert dis == ['starker Wind']
    adv, dis = [], []
    gm.terrain_modes(kira, gob, {'name': 'Kurzschwert', 'range': 1}, 1, adv, dis)
    assert dis == []


def test_wind_douses_torches_disperses_fog_and_grounds_wings():
    kira = hero()
    lyra = caster('Lyra', level=3)
    bat = goblin('Riesenfledermaus', hp=200)
    bat.flies = True
    gm = session((kira, (1, 1)), (lyra, (1, 4)), (bat, (4, 4)))
    paint(gm, [(4, 4)], 'abgrund')
    cf.add_effect(kira, 'Fackel', cf.LIGHT_ITEM, 600, bright=4, dim=4)
    cf.add_effect(lyra, 'Kapuzenlaterne', cf.LIGHT_ITEM, 3600, bright=6, dim=6)
    light.add_map_light(gm.map_data, (6, 6), 4, 0, dark=True, spell='Nebelwolke', by='Lyra', fog=True)
    lyra.concentration = {'spell': 'Nebelwolke', 'rounds': 600}
    lines = gm.set_weather(['wind'])
    assert cf.effect(kira, cf.LIGHT_ITEM) is None and cf.effect(lyra, cf.LIGHT_ITEM) is not None
    assert light.map_lights(gm.map_data) == [] and not lyra.concentration
    assert any('verweht Nebelwolke' in line for line in lines)
    assert bat.hp < 200 and bat.name in gm.fallen  # Flügel tragen nicht im Sturm
    assert 'air' not in terrain.profile_for(bat, weather=['wind'])
    cf.add_effect(kira, 'Fliegen', cf.FLY, 100)
    assert gm.aloft(kira)  # Magie fliegt auch im Sturm


def test_rain_or_wind_keep_torches_from_burning():
    kira = hero()
    give(kira, 'Fackel')
    gm = session((kira, (1, 1)))
    gm.set_weather(['rain'])
    sources = light.carried_lights(kira)
    torch = next(i for i, s in enumerate(sources) if s[0] == 'Fackel')
    result = gm._feature_light_on(kira, None, torch, None, False, FixedRng(10))
    assert not result['success'] and 'Laterne' in result['reason']


def test_heavy_rain_gives_disadvantage_on_perception():
    kira = hero()
    gob = goblin()
    gm = session((kira, (1, 1)), (gob, (1, 5)))
    assert gm.passive_of(gob) == passive_perception(gob)
    gm.set_weather(['rain'])
    assert gm.passive_of(gob) == passive_perception(gob) - 5
    die, note = gm.perception_die(FixedRng(7))
    assert die == 7 and 'Nachteil' in note


def test_weather_survives_the_map_format_and_can_end():
    kira = hero()
    gm = session((kira, (1, 1)))
    gm.set_weather(['rain', 'wind', 'hagel'])
    assert gm.map_data['weather'] == ['wind', 'rain']
    again = decode_map(encode_map(gm.map_data))
    assert again['weather'] == ['wind', 'rain']
    assert environment.weather_text(again) == 'Starker Wind, Starker Regen oder Schneefall'
    lines = gm.set_weather([])
    assert 'weather' not in gm.map_data and 'Das Wetter beruhigt sich.' in lines
    assert 'weather' not in decode_map(encode_map(gm.map_data))


# -- Reisen -------------------------------------------------------------------------------------------------------
def test_bitter_cold_costs_exhaustion_unless_warmly_dressed_or_resistant():
    base = {'pace': 'normal', 'hours': 3, 'days': 1, 'rest': False, 'climate': 'kalt'}
    changes, lines, _km = travel.plan_travel([ration_hero()], base, FixedRng(1))
    assert conditions.exhaustion(changes[0][0]) == 3
    assert any('klirrende Kälte, Stunde 3' in line for line in lines)
    changes, _lines, _km = travel.plan_travel([ration_hero()], dict(base, warm=True), FixedRng(1))
    assert conditions.exhaustion(changes[0][0]) == 0
    booted = ration_hero()
    give(booted, 'Stiefel der Winterlande', attune=True)
    changes, _lines, _km = travel.plan_travel([booted], base, FixedRng(1))
    assert conditions.exhaustion(changes[0][0]) == 0


def test_heat_only_hurts_without_enough_water_and_armor_makes_it_worse():
    base = {'pace': 'normal', 'hours': 3, 'days': 1, 'rest': False, 'climate': 'heiss'}
    changes, _lines, _km = travel.plan_travel([ration_hero()], base, FixedRng(1))
    assert conditions.exhaustion(changes[0][0]) == 0
    armored = ration_hero()
    give(armored, 'Schuppenpanzer')
    changes, lines, _km = travel.plan_travel([armored], dict(base, water='halb'), FixedRng(1))
    assert conditions.exhaustion(changes[0][0]) == 3  # halbe Wasserration, Stunde 2 und 3 (Stunde 1: 1 + 4 ≥ SG 5)
    assert any('Gluthitze ohne genug Wasser, Stunde 2' in line and 'SG 6' in line and 'Nachteil durch Rüstung' in line
               for line in lines)
    assert environment.heat_dc(1) == 5 and environment.heat_dc(4) == 8


def test_high_altitude_doubles_the_hours_for_a_forced_march():
    base = {'pace': 'normal', 'hours': 6, 'days': 1, 'rest': False, 'altitude': 'hoch'}
    changes, lines, _km = travel.plan_travel([ration_hero()], base, FixedRng(1))
    assert conditions.exhaustion(changes[0][0]) == 4  # 12 Stunden zählen: 9 bis 12 verfehlt
    assert any('Gewaltmarsch in großer Höhe, Stunde 12' in line for line in lines)
    changes, _lines, _km = travel.plan_travel([ration_hero()], dict(base, altitude='gewohnt'), FixedRng(1))
    assert conditions.exhaustion(changes[0][0]) == 0
    assert travel.check_options(dict(base, climate='lava'))[0] is None
