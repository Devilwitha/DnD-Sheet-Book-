"""Zauber auf der Karte, Gruppe 9: Wände und Gelände (Stachelwuchs, Windwall, Feuerwand, Klingenschranke,
Dornenwand, Kraftwand, Steinwand, Eiswand, Prismatische Wand, Erdbeben, Schweben, Schwerkraft umkehren, Elastische
Kugel, Kraftkäfig, Antimagisches Feld)."""
from core import combat, conditions, spells, zones
from tests.test_class_features import turn_of
from tests.test_spells_in_combat import FixedRng, goblin, session
from tests.test_spells_package_e import wizard
from utils.formats import decode_map, encode_map
from utils.map_actions import find_path
from utils.map_templates import tile_blocks
from utils.visibility import line_of_sight


def target(name='Goblin #1', hp=80, ac=5, **saves):
    foe = goblin(name, hp=hp, saves=saves)
    foe.armor_class = ac
    return foe


def wall_cells(gm, spell, caster):
    return sorted(tuple(c) for c in zones.find(gm.map_data, spell, caster.name)['tiles'])


# -- Form „Wand“ ------------------------------------------------------------------------------------------
def test_wall_shape_runs_across_the_line_from_the_caster():
    upright = combat.area_tiles((0, 0), (4, 5), {'shape': 'wand', 'size': 5}, 8, 12)
    assert upright == {(2, 5), (3, 5), (4, 5), (5, 5), (6, 5)}
    flat = combat.area_tiles((0, 5), (4, 5), {'shape': 'wand', 'size': 4}, 8, 12)
    assert flat == {(4, 4), (4, 5), (4, 6), (4, 7)}
    assert 'Wand 12 Felder' in spells.summary(wizard(7, 'Feuerwand'), 'Feuerwand', 4)


# -- Schadenswände ----------------------------------------------------------------------------------------
def test_wall_of_fire_burns_on_creation_and_when_entered():
    mage = wizard(7, 'Feuerwand')
    inside = target('Goblin #1', Geschicklichkeit=-10)
    walker = target('Goblin #2', Geschicklichkeit=-10)
    gm = session((mage, (4, 0)), (inside, (4, 5)), (walker, (5, 7)))
    result = gm.cast_spell_action(mage.name, 'Feuerwand', 4, (4, 5), rng=FixedRng(3))
    assert result['success'], result
    assert inside.hp == 80 - 15 and mage.concentration['spell'] == 'Feuerwand'
    cells = wall_cells(gm, 'Feuerwand', mage)
    assert cells == [(r, 5) for r in range(8)]  # 12 Felder lang, die Testkarte hat nur 8 Reihen
    turn_of(gm, walker.name)
    gm.walk_path(walker.name, [(5, 7), (5, 6), (5, 5)], FixedRng(3))
    assert walker.hp == 80 - 15
    gm.end_concentration(mage, 'Test')
    assert zones.find(gm.map_data, 'Feuerwand', mage.name) is None


def test_blade_barrier_hurts_only_from_the_next_turn_on():
    cleric = wizard(11, 'Klingenschranke')
    gob = target(Geschicklichkeit=-10)
    gm = session((cleric, (4, 0)), (gob, (4, 6)))
    result = gm.cast_spell_action(cleric.name, 'Klingenschranke', 6, (4, 6), rng=FixedRng(2))
    assert result['success'] and gob.hp == 80, result
    gm.zone_triggers(gob, 'start', FixedRng(2))
    assert gob.hp == 80 - 12


def test_spike_growth_hurts_on_every_tile_moved():
    druid = wizard(3, 'Stachelwuchs')
    gob = target(hp=80)
    gm = session((druid, (0, 0)), (gob, (4, 2)))
    assert gm.cast_spell_action(druid.name, 'Stachelwuchs', 2, (4, 6))['success']
    turn_of(gm, gob.name)
    gm.walk_path(gob.name, [(4, 2), (4, 3), (4, 4), (4, 5)], FixedRng(2))
    assert gob.hp == 80 - 3 * 4  # drei Felder in der Fläche, je 2W4


def test_wind_wall_knocks_down_arrows_but_not_blades():
    druid = wizard(5, 'Windwall')
    archer = target('Goblin #1', Stärke=-10)
    archer.attacks = [{'name': 'Kurzbogen', 'to_hit': 4, 'damage': '1d6', 'range': 16}]
    gm = session((druid, (4, 0)), (archer, (4, 8)))
    result = gm.cast_spell_action(druid.name, 'Windwall', 3, (4, 4), rng=FixedRng(2))
    assert result['success'] and zones.find(gm.map_data, 'Windwall', druid.name)
    turn_of(gm, archer.name)
    shot = gm.handle_attack(archer.name, druid.name, attack_name='Kurzbogen', rng=FixedRng(15))
    assert not shot['success'] and 'Windwall' in shot['reason']
    assert not gm.wind_blocks((0, 0), (0, 3))


# -- Sperrwände ---------------------------------------------------------------------------------------------
def test_wall_of_force_blocks_the_way_but_not_the_view():
    mage = wizard(9, 'Kraftwand')
    gob = target()
    gm = session((mage, (4, 0)), (gob, (4, 9)))
    assert gm.cast_spell_action(mage.name, 'Kraftwand', 5, (4, 5))['success']
    tiles = gm.map_data['tiles']
    assert tile_blocks(tiles[(4, 5)]) and tiles[(4, 5)]['type'] == 'Floor'
    assert line_of_sight(gm.map_data, (4, 0), (4, 9))
    assert find_path(gm.map_data, (4, 8), (4, 1)) in (None, [])
    assert gm.move_object(gob.name, (4, 5), dm_override=True) == (False, 'Target is blocked by a wall spell.')
    gm.end_concentration(mage, 'Test')
    assert not tile_blocks(tiles[(4, 5)]) and find_path(gm.map_data, (4, 8), (4, 1))


def test_wall_of_stone_is_a_real_wall_and_leaves_occupied_tiles_open():
    mage = wizard(9, 'Steinwand')
    gob = target()
    gm = session((mage, (4, 0)), (gob, (4, 5)))
    assert gm.cast_spell_action(mage.name, 'Steinwand', 5, (3, 5))['success']
    tiles = gm.map_data['tiles']
    assert tiles[(3, 5)]['type'] == 'Wall' and tiles[(4, 5)]['type'] == 'Floor'  # der Goblin steht dort
    assert not line_of_sight(gm.map_data, (3, 0), (3, 9))
    restored = decode_map(encode_map(gm.map_data))
    assert restored['tiles'][(3, 5)].get('barrier') == tiles[(3, 5)]['barrier']
    orphan = decode_map(encode_map(dict(gm.map_data, zones=[])))
    assert orphan['tiles'][(3, 5)]['type'] == 'Floor' and 'barrier' not in orphan['tiles'][(3, 5)]
    gm.end_concentration(mage, 'Test')
    assert tiles[(3, 5)]['type'] == 'Floor' and 'barrier' not in tiles[(3, 5)]


def test_the_oldest_zone_takes_its_wall_along_when_the_map_is_full():
    md = {'rows': 3, 'cols': 30, 'tiles': {(r, c): {'type': 'Floor'} for r in range(3) for c in range(30)}}
    wall = zones.add_zone(md, 'Steinwand', 'Lyra', (1, 0), [(1, 0)], rounds=100)
    zones.raise_wall(md, wall, True)
    assert md['tiles'][(1, 0)]['type'] == 'Wall'
    for i in range(zones.MAX_ZONES):
        zones.add_zone(md, 'Nebelwolke', f'Magier {i}', (0, i + 1), [(0, i + 1)], rounds=10)
    assert md['tiles'][(1, 0)]['type'] == 'Floor' and 'barrier' not in md['tiles'][(1, 0)]


def test_wall_of_ice_freezes_on_creation_and_melts_when_time_runs_out():
    mage = wizard(11, 'Eiswand')
    gob = target(Geschicklichkeit=-10)
    gm = session((mage, (4, 0)), (gob, (4, 6)))
    assert gm.cast_spell_action(mage.name, 'Eiswand', 6, (4, 6), rng=FixedRng(2))['success']
    assert gob.hp == 80 - 20 and mage.concentration['spell'] == 'Eiswand'  # SRD: Konzentration, 10 Minuten
    tiles = gm.map_data['tiles']
    assert tiles[(3, 6)]['type'] == 'Wall' and tiles[(4, 6)]['type'] == 'Floor'
    zones.tick_zones(gm.map_data, 100)
    assert tiles[(3, 6)]['type'] == 'Floor' and not zones.map_zones(gm.map_data)


# -- Gelände und Schweben -----------------------------------------------------------------------------------
def test_earthquake_knocks_creatures_prone_at_the_start_of_their_turn():
    cleric = wizard(15, 'Erdbeben')
    gob = target(Geschicklichkeit=-10)
    gm = session((cleric, (0, 0)), (gob, (4, 6)))
    assert gm.cast_spell_action(cleric.name, 'Erdbeben', 8, (4, 6), rng=FixedRng(2))['success']
    assert conditions.has(gob, 'prone')
    conditions.remove(gob, 'prone')
    gm.zone_hits = set()  # neuer Zug: die Fläche darf wieder wirken
    gm.zone_triggers(gob, 'start', FixedRng(2))
    assert conditions.has(gob, 'prone')


def test_levitate_keeps_a_foe_in_the_air_and_lifts_allies_without_a_save():
    mage = wizard(3, 'Schweben')
    gob = target(Konstitution=-10)
    friend = wizard(3)
    friend.name = 'Kai'
    gm = session((mage, (0, 0)), (gob, (4, 6)), (friend, (1, 1)))
    assert gm.cast_spell_action(mage.name, 'Schweben', 2, (4, 6))['success']
    assert conditions.has(gob, 'levitated') and conditions.speed_factor(gob) == 0
    turn_of(gm, mage.name)
    assert gm.cast_spell_action(mage.name, 'Schweben', 2, (1, 1))['success']
    assert conditions.has(friend, 'levitated') and not conditions.has(gob, 'levitated')  # neue Konzentration


def test_reverse_gravity_lifts_everyone_who_fails():
    mage = wizard(13, 'Schwerkraft umkehren')
    foes = [target(f'Goblin #{i}', Geschicklichkeit=-10) for i in (1, 2)]
    gm = session((mage, (0, 0)), (foes[0], (5, 6)), (foes[1], (5, 8)))
    assert gm.cast_spell_action(mage.name, 'Schwerkraft umkehren', 7, (5, 7))['success']
    assert all(conditions.has(f, 'levitated') for f in foes)


def test_resilient_sphere_shuts_a_creature_in():
    mage = wizard(7, 'Elastische Kugel')
    gob = target(Geschicklichkeit=-10)
    gm = session((mage, (0, 0)), (gob, (0, 1)))
    assert gm.cast_spell_action(mage.name, 'Elastische Kugel', 4, (0, 1))['success']
    assert conditions.has(gob, 'enclosed') and conditions.speed_factor(gob) == 0
    refused = gm.handle_attack(mage.name, gob.name, dm_override=True)
    assert not refused['success']
    turn_of(gm, gob.name)
    events = gm.auto_turn()
    assert events[0]['type'] == 'wait' and 'Kugel' in events[0]['reason']
    assert not gm.handle_attack(gob.name, mage.name, dm_override=True)['success']


def test_forcecage_traps_without_a_save():
    mage = wizard(13, 'Kraftkäfig')
    gob = target(Charisma=20)
    gm = session((mage, (0, 0)), (gob, (4, 6)))
    assert gm.cast_spell_action(mage.name, 'Kraftkäfig', 7, (4, 6))['success']
    assert conditions.has(gob, 'caged') and conditions.speed_factor(gob) == 0


def test_antimagic_field_stops_casting_for_the_caster_and_those_inside():
    mage = wizard(15, 'Antimagisches Feld', 'Feuerpfeil')
    other = wizard(5, 'Feuerpfeil')
    other.name = 'Mira'
    gob = target()
    gm = session((mage, (2, 2)), (other, (2, 3)), (gob, (6, 8)))
    assert gm.cast_spell_action(mage.name, 'Antimagisches Feld', 8, None)['success']
    turn_of(gm, mage.name)
    own = gm.cast_spell_action(mage.name, 'Feuerpfeil', 0, (6, 8))
    assert not own['success'] and 'antimagischen Feld' in own['reason']
    turn_of(gm, other.name)
    assert not gm.cast_spell_action(other.name, 'Feuerpfeil', 0, (6, 8))['success']


def test_terrain_summaries():
    mage = wizard(17, 'Kraftwand', 'Steinwand', 'Stachelwuchs', 'Windwall')
    assert 'man sieht hindurch' in spells.summary(mage, 'Kraftwand', 5)
    assert 'wie eine Mauer' in spells.summary(mage, 'Steinwand', 5)
    assert 'je Feld' in spells.summary(mage, 'Stachelwuchs', 2)
    assert 'verfehlen' in spells.summary(mage, 'Windwall', 3)
