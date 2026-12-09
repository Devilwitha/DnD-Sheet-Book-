"""Zauberflächen, die liegen bleiben (core/zones.py), und Zauber, die man in späteren Zügen weiterführt."""
from core import class_features as cf
from core import conditions, spells, zones
from tests.test_class_features import turn_of
from tests.test_spells_in_combat import FixedRng, caster, goblin, session
from utils import formats


def learn(char, *names):
    char.spells = {}
    for name in names:
        char.spells.setdefault(spells.spell_level(name), []).append(name)
    return char


def wizard(level, *names):
    return learn(caster(level=level), *names)


def next_round(gm, name):
    gm.round_number += 1
    turn_of(gm, name)


# -- Flächen mit Auslösern ------------------------------------------------------------------------
def test_cloudkill_hurts_at_turn_start_but_not_when_cast():
    mage = wizard(9, 'Tödliche Wolke')
    gob = goblin('Goblin #1', hp=60, saves={'Konstitution': -10})
    gm = session((mage, (0, 0)), (gob, (4, 6)))
    result = gm.cast_spell_action(mage.name, 'Tödliche Wolke', 5, (4, 6), rng=FixedRng(2))
    assert result['success'] and gob.hp == 60 and 'die Fläche liegt auf' in result['text']
    zone = zones.find(gm.map_data, 'Tödliche Wolke', mage.name)
    assert zone and (4, 6) in zones.zone_tiles(gm.map_data, zone) and zone['damage'] == '5d8'
    gm.start_of_turn_effects(gob, rng=FixedRng(2))
    assert gob.hp == 50  # 5W8 mit lauter Zweien
    gm.start_of_turn_effects(gob, rng=FixedRng(2))
    assert gob.hp == 50  # einmal je Zug


def test_entering_a_cloud_on_the_move_triggers_it_once_per_turn():
    mage = wizard(9, 'Insektenplage')
    gob = goblin('Goblin #1', hp=80, saves={'Konstitution': -10})
    gm = session((mage, (0, 0)), (gob, (7, 0)))
    gm.cast_spell_action(mage.name, 'Insektenplage', 5, (2, 8), rng=FixedRng(2))
    turn_of(gm, gob.name)
    gm.turn_action_state['movement_left'] = 30
    ok, _reason = gm.move_object(gob.name, (2, 6), rng=FixedRng(2))
    assert ok
    events = [e for e in gm.last_move['events'] if e['type'] == 'zone']
    assert len(events) == 1 and events[0]['spell'] == 'Insektenplage' and gob.hp == 80 - 8
    ok, _reason = gm.move_object(gob.name, (2, 7), rng=FixedRng(2))
    assert ok and gob.hp == 72 and not gm.last_move['events']


def test_incendiary_cloud_burns_at_the_end_of_the_turn():
    mage = wizard(15, 'Brandwolke')
    gob = goblin('Goblin #1', hp=200, saves={'Geschicklichkeit': -10})
    gm = session((mage, (0, 0)), (gob, (4, 6)))
    gm.cast_spell_action(mage.name, 'Brandwolke', 8, (4, 6), rng=FixedRng(2))
    assert gob.hp == 180  # beim Erscheinen: 10W8
    gm.end_of_turn_effects(gob, rng=FixedRng(2))
    assert gob.hp == 160


def test_a_foe_killed_by_a_cloud_at_its_turn_start_passes_the_turn_on():
    mage = wizard(9, 'Tödliche Wolke')
    doomed = goblin('Goblin #1', hp=5, saves={'Konstitution': -10})
    other = goblin('Goblin #2', hp=40)
    gm = session((mage, (0, 0)), (doomed, (4, 6)), (other, (0, 11)))
    gm.cast_spell_action(mage.name, 'Tödliche Wolke', 5, (4, 6), rng=FixedRng(2))
    gm.end_turn()
    assert doomed not in gm.enemies and gm.get_current_turn_info()['name'] == 'Goblin #2'


def test_concentration_and_time_end_the_zone():
    mage = wizard(9, 'Tödliche Wolke')
    gob = goblin('Goblin #1', hp=60)
    gm = session((mage, (0, 0)), (gob, (4, 6)))
    gm.cast_spell_action(mage.name, 'Tödliche Wolke', 5, (4, 6), rng=FixedRng(2))
    gm.end_concentration(mage, 'Test')
    assert not zones.map_zones(gm.map_data)
    zones.add_zone(gm.map_data, 'Tödliche Wolke', mage.name, (4, 6), [(4, 6)], rounds=1, dc=12, damage='5d8')
    gm.tick_round()
    assert not zones.map_zones(gm.map_data)


def test_spirit_guardians_follow_the_cleric():
    cleric = learn(caster('Brom', 'Kleriker', level=5), 'Geisterwächter')
    gob = goblin('Goblin #1', hp=40, saves={'Weisheit': -10})
    gm = session((cleric, (3, 3)), (gob, (3, 9)))
    gm.cast_spell_action(cleric.name, 'Geisterwächter', 3, None, rng=FixedRng(2))
    zone = zones.find(gm.map_data, 'Geisterwächter', cleric.name)
    assert (3, 9) not in zones.zone_tiles(gm.map_data, zone) and (3, 6) in zones.zone_tiles(gm.map_data, zone)
    gm.map_data['tiles'][(3, 3)]['object'] = None
    gm.map_data['tiles'][(3, 7)]['object'] = cleric.name
    assert (3, 9) in zones.zone_tiles(gm.map_data, zone) and (3, 7) not in zones.zone_tiles(gm.map_data, zone)
    gm.start_of_turn_effects(gob, rng=FixedRng(2))
    assert gob.hp == 34


def test_sleet_storm_and_web_catch_creatures_that_start_inside():
    mage = wizard(5, 'Graupelsturm', 'Netz')
    gob = goblin('Goblin #1', hp=40, saves={'Geschicklichkeit': -10})
    gm = session((mage, (0, 0)), (gob, (4, 8)))
    gm.cast_spell_action(mage.name, 'Graupelsturm', 3, (4, 8), rng=FixedRng(1))
    assert not conditions.has(gob, 'prone')
    gm.start_of_turn_effects(gob, rng=FixedRng(1))
    assert conditions.has(gob, 'prone')
    spider = goblin('Goblin #2', hp=40, saves={'Geschicklichkeit': -10})
    gm = session((mage, (0, 0)), (spider, (4, 6)))
    mage.current_spell_slots['2'] = 2
    gm.cast_spell_action(mage.name, 'Netz', 2, (4, 6), rng=FixedRng(1))
    assert conditions.has(spider, 'restrained')
    log = []
    gm.logger = log.append
    gm.zone_hits = set()
    gm.start_of_turn_effects(spider, rng=FixedRng(1))
    assert not any('Netz' in line for line in log)  # wer schon festhängt, würfelt nicht noch einmal


def test_zones_survive_saving_and_loading_and_reject_rubbish():
    mage = wizard(9, 'Tödliche Wolke')
    gm = session((mage, (0, 0)), (goblin('Goblin #1'), (4, 6)))
    gm.cast_spell_action(mage.name, 'Tödliche Wolke', 5, (4, 6), rng=FixedRng(2))
    saved = formats.encode_map(gm.map_data)
    loaded = formats.decode_map(saved)
    assert loaded['zones'][0]['spell'] == 'Tödliche Wolke' and loaded['zones'][0]['tiles']
    bad = dict(saved, zones=[{'spell': 'Feuerball', 'center': [1, 1]}, {'spell': 'Tödliche Wolke', 'center': [99, 1]},
                             {'spell': 'Tödliche Wolke', 'center': [1, 1], 'damage': 'rm -rf', 'dc': 99}])
    loaded = formats.decode_map(bad)
    assert [z['spell'] for z in loaded['zones']] == ['Tödliche Wolke']
    assert loaded['zones'][0]['damage'] == '' and loaded['zones'][0]['dc'] == 10


# -- Weiterführen -----------------------------------------------------------------------------------
def test_moonbeam_moves_onto_a_foe_in_a_later_turn():
    druid = learn(caster('Mira', 'Druide', level=3), 'Mondstrahl')
    gob = goblin('Goblin #1', hp=40, saves={'Konstitution': -10})
    gm = session((druid, (0, 0)), (gob, (4, 10)))
    result = gm.cast_spell_action(druid.name, 'Mondstrahl', 2, (4, 4), rng=FixedRng(2))
    assert result['success'] and gob.hp == 40
    entry = cf.find_action(druid, 'sustain', 0)
    assert entry['timing'] == cf.ACTION and 'verschieben' in entry['text']
    gm.turn_action_state.update(action_used=False, attacks_left=1)
    refused = gm.use_feature(druid.name, 'sustain', 0, (4, 10), rng=FixedRng(2))
    assert not refused['success'] and 'späteren Zug' in refused['reason']
    next_round(gm, druid.name)
    slots = dict(druid.current_spell_slots)
    moved = gm.use_feature(druid.name, 'sustain', 0, (4, 10), rng=FixedRng(2))
    assert moved['success'], moved
    assert gob.hp == 36 and druid.current_spell_slots == slots and gm.turn_action_state['action_used']
    zone = zones.find(gm.map_data, 'Mondstrahl', druid.name)
    assert zone['center'] == [4, 10]


def test_flaming_sphere_rams_creatures_within_reach_of_its_new_spot():
    druid = learn(caster('Mira', 'Druide', level=3), 'Flammende Kugel')
    gob = goblin('Goblin #1', hp=40, saves={'Geschicklichkeit': -10})
    gm = session((druid, (0, 0)), (gob, (4, 9)))
    gm.cast_spell_action(druid.name, 'Flammende Kugel', 2, (4, 3), rng=FixedRng(2))
    next_round(gm, druid.name)
    too_far = gm.use_feature(druid.name, 'sustain', 0, (4, 10), rng=FixedRng(2))
    assert not too_far['success'] and '9 m' in too_far['reason']
    rammed = gm.use_feature(druid.name, 'sustain', 0, (4, 8), rng=FixedRng(2))
    assert rammed['success'] and gob.hp == 36 and 'trifft Goblin #1' in rammed['text']
    gm.end_of_turn_effects(gob, rng=FixedRng(2))
    assert gob.hp == 32  # Zugende neben der Kugel


def test_call_lightning_strikes_again_without_a_slot():
    druid = learn(caster('Mira', 'Druide', level=5), 'Blitz herbeirufen')
    gob = goblin('Goblin #1', hp=80, saves={'Geschicklichkeit': -10})
    gm = session((druid, (0, 0)), (gob, (4, 8)))
    gm.cast_spell_action(druid.name, 'Blitz herbeirufen', 3, (4, 8), rng=FixedRng(2))
    assert gob.hp == 74
    slots = dict(druid.current_spell_slots)
    next_round(gm, druid.name)
    result = gm.use_feature(druid.name, 'sustain', 0, (4, 8), rng=FixedRng(2))
    assert result['success'] and gob.hp == 68 and druid.current_spell_slots == slots
    gm.end_concentration(druid, 'Test')
    assert cf.find_action(druid, 'sustain', 0) is None


def test_heat_metal_only_burns_the_same_target_again():
    bard = learn(caster('Liri', 'Barde', level=3), 'Metall erhitzen')
    knight = goblin('Ritter', hp=40)
    other = goblin('Goblin #2', hp=40)
    gm = session((bard, (0, 0)), (knight, (0, 4)), (other, (0, 6)))
    gm.cast_spell_action(bard.name, 'Metall erhitzen', 2, (0, 4), rng=FixedRng(2))
    assert knight.hp == 36
    next_round(gm, bard.name)
    wrong = gm.use_feature(bard.name, 'sustain', 0, (0, 6), rng=FixedRng(2))
    assert not wrong['success'] and 'Ritter' in wrong['reason']
    right = gm.use_feature(bard.name, 'sustain', 0, (0, 4), rng=FixedRng(2))
    assert right['success'] and knight.hp == 32 and gm.turn_action_state['bonus_used']


def test_spiritual_weapon_attacks_again_without_concentration():
    cleric = learn(caster('Brom', 'Kleriker', level=3), 'Geisterwaffe', 'Segen')
    gob = goblin('Goblin #1', hp=60)
    gm = session((cleric, (0, 0)), (gob, (0, 4)))
    gm.cast_spell_action(cleric.name, 'Geisterwaffe', 2, (0, 4), rng=FixedRng(15))
    assert gob.hp < 60 and not cleric.concentration
    next_round(gm, cleric.name)
    gm.cast_spell_action(cleric.name, 'Segen', 1, (0, 0), rng=FixedRng(15))  # Konzentration auf etwas anderes
    before = gob.hp
    result = gm.use_feature(cleric.name, 'sustain', 0, (0, 4), rng=FixedRng(15))
    assert result['success'] and gob.hp < before


def test_spell_summaries_mention_zones_and_sustaining():
    druid = learn(caster('Mira', 'Druide', level=5), 'Mondstrahl', 'Blitz herbeirufen')
    moon = spells.summary(druid, 'Mondstrahl', 2)
    assert 'bleibt liegen und wirkt zu Zugbeginn darin und beim Betreten (nicht schon beim Wirken)' in moon
    assert 'Aktion in späteren Zügen: Fläche bis 18 m verschieben' in moon
    assert 'erneut wirken, ohne Zauberplatz' in spells.summary(druid, 'Blitz herbeirufen', 3)
