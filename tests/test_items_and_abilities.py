"""Gegenstände, Ausrüstung, Schadensarten, Beute, Fraktionen, Spezialangriffe und Sprites."""
import random

import pytest

from core import combat, items, loot
from core.character import Character
from core.enemy import ALLY, FOE, NEUTRAL, Enemy
from core.game_manager import GameManager
from core.item_data import ITEMS
from utils.formats import decode_map, encode_map, validate_attacks


class FixedRng(random.Random):
    """Würfelt immer das Maximum (W20 = 20), außer ein fester Wert ist gesetzt."""

    def __init__(self, value=None):
        super().__init__(1)
        self.value = value

    def randint(self, a, b):
        return b if self.value is None else max(a, min(b, self.value))


def hero(name='Held', race='Mensch', cls='Kämpfer', **abilities):
    ch = Character(name, race, cls)
    ch.initialize_character()
    for ability, value in abilities.items():
        ch.base_abilities[ability] = value
    ch.refresh_item_effects()
    ch.hit_points = ch.max_hit_points
    return ch


def give(character, name, base=None, quantity=None, equip=False, attune=False):
    entry = items.add_to_inventory(character, items.new_entry(name, base=base, quantity=quantity))
    index = character.inventory.index(entry)
    if attune:
        items.attune(character, index)
    if equip:
        items.equip(character, index)
    character.refresh_item_effects()
    return index


def arena(rows=6, cols=10):
    tiles = {(r, c): {'type': 'Floor', 'object': None, 'furniture': None} for r in range(rows) for c in range(cols)}
    return {'rows': rows, 'cols': cols, 'tiles': tiles}


def session(*figures):
    """GameManager mit Figuren an festen Feldern: figures = [(Figur, (r, c)), …]."""
    gm = GameManager(lambda m: None)
    gm.map_data = arena()
    gm.offline_players = [f for f, _ in figures if isinstance(f, Character)]
    gm.enemies = [f for f, _ in figures if isinstance(f, Enemy)]
    for figure, pos in figures:
        gm.map_data['tiles'][pos]['object'] = figure.name
    gm.initiative_order = [(20 - i, f.name) for i, (f, _) in enumerate(figures)]
    gm.current_turn_index = 0
    gm.round_number = 1
    gm.start_next_turn()
    return gm


# -- Katalog ----------------------------------------------------------------------
def test_catalog_is_complete_and_consistent():
    from core.item_sprites import DRAW
    assert len(ITEMS) > 500
    for name, item in ITEMS.items():
        assert item['icon'] in DRAW, name
        assert item['category'] in items.CATEGORIES, name
        assert item['weight'] >= 0
        if item.get('base_kind'):
            assert items.base_options(item), name
    assert ITEMS['Langschwert']['weapon']['damage'] == '1d8'
    assert ITEMS['Plattenrüstung']['armor']['ac'] == 18
    assert ITEMS['Heiltrank']['effects']['heal'] == '2d4+2'


def test_new_entry_requires_matching_base_for_generic_magic_items():
    with pytest.raises(ValueError):
        items.new_entry('Waffe +1')
    entry = items.new_entry('Waffe +1', base='Langschwert')
    assert entry['name'] == 'Langschwert +1' and entry['base'] == 'Langschwert'
    assert items.new_entry('Pfeile (20)')['quantity'] == 20
    assert items.normalize_entry({'name': 'x' * 500}) is None or len(items.normalize_entry({'name': 'x'})['name']) == 1


# -- Ausrüstung und Werte ----------------------------------------------------------------
def test_armor_shield_and_ring_change_armor_class():
    ch = hero(**{'Geschicklichkeit': 14})
    base, _ = items.armor_class(ch)
    assert base == 12
    give(ch, 'Kettenhemd', equip=True)
    assert items.armor_class(ch)[0] == 13 + 2
    give(ch, 'Schild', equip=True)
    assert items.armor_class(ch)[0] == 17
    ring = give(ch, 'Ring des Schutzes', equip=True)
    assert items.armor_class(ch)[0] == 17  # wirkt erst eingestimmt
    items.attune(ch, ring)
    ch.refresh_item_effects()
    assert items.armor_class(ch)[0] == 18
    assert ch.armor_class == 18
    assert items.save_bonus(ch) == 1


def test_legacy_equipment_armor_still_blocks_unarmored_defense():
    barbarian = hero(cls='Barbar', **{'Konstitution': 16, 'Geschicklichkeit': 12})
    con, dex = (barbarian.abilities['Konstitution'] - 10) // 2, (barbarian.abilities['Geschicklichkeit'] - 10) // 2
    assert items.armor_class(barbarian)[0] == 10 + dex + con
    barbarian.equipment = {'Lederrüstung': 1}
    assert items.armor_class(barbarian)[0] == 10 + dex + 1


def test_two_handed_weapon_and_shield_exclude_each_other():
    ch = hero()
    shield = give(ch, 'Schild', equip=True)
    sword = give(ch, 'Großschwert')
    message = items.equip(ch, sword)
    assert 'Schild abgelegt' in message
    assert not ch.inventory[shield].get('equipped') and ch.equipped_weapon == 'Großschwert'
    items.equip(ch, shield)
    assert ch.equipped_weapon == items.UNARMED


def test_attunement_is_limited_to_three_and_respects_requirements():
    ch = hero(cls='Kämpfer')
    for name in ('Ring des Schutzes', 'Umhang des Schutzes', 'Glücksstein'):
        give(ch, name, attune=True)
    fourth = give(ch, 'Ring der Feuerresistenz')
    with pytest.raises(ValueError):
        items.attune(ch, fourth)
    wand = give(ch, 'Zauberstab der Feuerbälle')
    with pytest.raises(ValueError, match='Zauberwirkende'):
        items.attune(ch, wand)


def test_magic_weapon_profile_adds_bonus_and_extra_damage():
    ch = hero(**{'Stärke': 16})
    index = give(ch, 'Waffe +1', base='Langschwert', equip=True)
    profile = items.weapon_profile(ch)
    assert profile['magical'] and profile['damage'] == '1d10'  # vielseitig, Nebenhand frei
    give(ch, 'Schild', equip=True)
    assert items.weapon_profile(ch)['damage'] == '1d8'
    assert profile['damage_modifier'] == 3 + 1
    assert profile['to_hit'] == 3 + 2 + 1
    ch.inventory[index].pop('equipped')
    slayer = give(ch, 'Drachentöter', base='Langschwert', equip=True)
    assert ch.inventory[slayer]['equipped']
    extra = items.weapon_profile(ch)['extra']
    assert extra and extra[0]['vs'] == ['dragon']


def test_carrying_capacity_and_heavy_armor_speed():
    ch = hero(**{'Stärke': 9})
    assert items.carrying_capacity(ch) == ch.abilities['Stärke'] * 7.5 == 75.0
    fields = ch.speed
    give(ch, 'Plattenrüstung', equip=True)
    assert ch.speed == fields - 2  # Stärke unter 15
    for _ in range(3):
        give(ch, 'Amboss' if 'Amboss' in ITEMS else 'Plattenrüstung')
    assert items.carried_weight(ch) > items.carrying_capacity(ch)
    assert ch.speed == 1


def test_potions_heal_grant_effects_and_expire():
    ch = hero()
    ch.hit_points = 1
    potion = give(ch, 'Heiltrank', quantity=2)
    message = items.use(ch, potion, FixedRng())
    assert ch.hit_points == min(ch.max_hit_points, 1 + 10)
    assert '+' in message and ch.inventory[potion]['quantity'] == 1
    fire = give(ch, 'Trank der Feuerresistenz')
    items.use(ch, fire, FixedRng())
    assert 'Feuer' in items.resistances(ch)
    assert items.tick(ch, 600) and 'Feuer' not in items.resistances(ch)
    giant = give(ch, 'Trank der Hügelriesenstärke')
    items.use(ch, giant, FixedRng())
    ch.refresh_item_effects()
    assert ch.abilities['Stärke'] == 21


def test_long_rest_restores_charges_and_clears_effects():
    ch = hero(cls='Magier')
    wand = give(ch, 'Zauberstab der magischen Geschosse', attune=False)
    ch.inventory[wand]['charges'] = 1
    ch.temp_hp = 5
    ch.active_effects = [{'name': 'Test', 'rounds': 10}]
    ch.long_rest()
    assert ch.inventory[wand]['charges'] == ITEMS['Zauberstab der magischen Geschosse']['effects']['charges']
    assert ch.temp_hp == 0 and ch.active_effects == []


def test_race_resistance_and_character_round_trip():
    dwarf = hero(race='Zwerg (Hügelzwerg)')
    assert 'Gift' in items.resistances(dwarf)
    give(dwarf, 'Heiltrank')
    dwarf.temp_hp = 4
    dwarf.active_effects = [{'name': 'Trank der Feuerresistenz', 'rounds': 30, 'resist': ['Feuer']}]
    restored = Character.from_dict(dwarf.to_dict())
    assert restored.temp_hp == 4 and restored.active_effects[0]['rounds'] == 30
    assert restored.inventory[-1]['item'] == 'Heiltrank'


# -- Schaden und Flächen ----------------------------------------------------------------
def test_damage_types_respect_resistance_immunity_and_vulnerability():
    skeleton = Enemy('Skelett #1', 13, 13, [], vulnerable=['Wucht'], immune=['Gift'])
    golem = Enemy('Golem #1', 50, 15, [], resist_nonmagical=['Hieb', 'Stich', 'Wucht'])
    assert combat.adjust_damage(skeleton, 7, 'Wucht', False)[0] == 14
    assert combat.adjust_damage(skeleton, 7, 'Gift', False)[0] == 0
    assert combat.adjust_damage(golem, 9, 'Hieb', False)[0] == 4
    assert combat.adjust_damage(golem, 9, 'Hieb', True)[0] == 9


def test_area_shapes_cover_expected_tiles():
    ball = combat.area_tiles((0, 0), (5, 5), {'shape': 'kugel', 'size': 1}, 10, 10)
    assert len(ball) == 9 and (5, 5) in ball
    cone = combat.area_tiles((5, 0), (5, 1), {'shape': 'kegel', 'size': 3}, 10, 10)
    assert (5, 3) in cone and (5, 0) not in cone and (2, 1) not in cone
    line = combat.area_tiles((0, 0), (0, 1), {'shape': 'linie', 'size': 5}, 10, 10)
    assert line == {(0, c) for c in range(1, 6)}


def test_temp_hp_absorb_damage_before_hit_points():
    ch = hero()
    ch.temp_hp = 5
    before = ch.hit_points
    dealt = combat.apply_damage(ch, 8)
    assert dealt['absorbed'] == 5 and ch.hit_points == before - 3 and ch.temp_hp == 0


# -- Beute -----------------------------------------------------------------------------
def test_enemy_loot_contains_gear_and_coins_for_humanoids():
    goblin = Enemy('Goblin #1', 7, 15, [], creature_type='humanoid', loot=['Krummsäbel', 'Kurzbogen', 'Unbekannt'],
                   cr_value=0.25)
    contents = loot.enemy_loot(goblin, FixedRng())
    assert [e['name'] for e in contents['items']][:2] == ['Krummsäbel', 'Kurzbogen']
    assert contents['coins']
    wolf = Enemy('Wolf #1', 11, 13, [], creature_type='beast')
    assert loot.is_empty(loot.enemy_loot(wolf, FixedRng()))


def test_container_loot_fits_theme_and_survives_map_round_trip():
    rng = random.Random(4)
    for kind in loot.CONTAINERS:
        contents = loot.container_loot(kind, 5, rng)
        for entry in contents['items']:
            assert entry['item'] in ITEMS
    md = arena(2, 2)
    md['tiles'][(0, 0)]['furniture'] = {'type': 'shelf', 'is_mimic': False,
                                         'contents': {'items': [items.new_entry('Heiltrank'), {'name': 5}],
                                                      'coins': {'GM': 12, 'XX': 3, 'SP': -1}}}
    md['tiles'][(0, 1)]['style'] = 'gras'
    md['tiles'][(1, 0)]['type'] = 'Wall'
    md['tiles'][(1, 0)]['style'] = 'gras'  # Bodenmaterial auf einer Wand fällt weg
    decoded = decode_map(encode_map(md))
    furniture = decoded['tiles'][(0, 0)]['furniture']
    assert [e['name'] for e in furniture['contents']['items']] == ['Heiltrank']
    assert furniture['contents']['coins'] == {'GM': 12}
    assert decoded['tiles'][(0, 1)]['style'] == 'gras'
    assert 'style' not in decoded['tiles'][(1, 0)]


def test_merge_stacks_identical_items_and_adds_coins():
    first = {'items': [items.new_entry('Fackel', quantity=2)], 'coins': {'GM': 3}}
    second = {'items': [items.new_entry('Fackel', quantity=1), items.new_entry('Heiltrank')], 'coins': {'GM': 2, 'SP': 1}}
    merged = loot.merge(first, second)
    assert [(e['name'], e['quantity']) for e in merged['items']] == [('Fackel', 3), ('Heiltrank', 1)]
    assert merged['coins'] == {'GM': 5, 'SP': 1}


def test_take_all_merges_into_inventory_and_purse():
    ch = hero()
    give(ch, 'Fackel', quantity=1)
    gold = ch.currency['GM']
    text = loot.take_all(ch, {'items': [items.new_entry('Fackel', quantity=2)], 'coins': {'GM': 7}})
    torches = [e for e in ch.inventory if e.get('item') == 'Fackel']
    assert len(torches) == 1 and torches[0]['quantity'] == 3
    assert ch.currency['GM'] == gold + 7 and 'Fackel' in text


# -- Spielsitzung ------------------------------------------------------------------------
def test_defeated_enemy_drops_loot_pile_that_heroes_can_take():
    ch = hero()
    goblin = Enemy('Goblin #1', 1, 5, [], creature_type='humanoid', loot=['Krummsäbel'])
    gm = session((ch, (2, 2)), (goblin, (2, 3)))
    ch.equipped_weapon = 'Langschwert'
    result = gm.handle_attack(ch.name, goblin.name, natural_roll=20)
    assert result['defeated'] and result['combat_result'] == 'VICTORY'
    pile = gm.map_data['tiles'][(2, 3)]['furniture']
    assert pile['type'] == loot.LOOT_PILE and pile['contents']['items'][0]['name'] == 'Krummsäbel'
    ok, message = gm.take_loot(ch.name, (2, 3))
    assert ok and 'Krummsäbel' in message
    assert gm.map_data['tiles'][(2, 3)]['furniture'] is None
    assert any(e.get('item') == 'Krummsäbel' for e in ch.inventory)


def test_chest_without_contents_is_filled_once_on_first_open():
    ch = hero()
    gm = session((ch, (1, 1)))
    gm.map_data['tiles'][(1, 2)]['furniture'] = {'type': 'chest', 'is_mimic': False}
    gm.map_data['tiles'][(1, 3)]['furniture'] = {'type': 'table', 'is_mimic': False}
    contents = gm.open_container((1, 2), random.Random(2))
    assert contents is not None and not loot.is_empty(contents)
    assert gm.open_container((1, 2)) is None  # bereits festgelegt
    assert gm.open_container((1, 3)) is None  # Tische füllen sich nicht von selbst
    ok, _ = gm.take_loot(ch.name, (1, 2))
    assert ok and loot.is_empty(gm.map_data['tiles'][(1, 2)]['furniture']['contents'])
    assert gm.take_loot(ch.name, (1, 2)) == (False, 'Leer.')


def test_typed_attack_damage_uses_vulnerability_and_extra_dice(monkeypatch):
    ch = hero(**{'Stärke': 10})
    skeleton = Enemy('Skelett #1', 200, 5, [], creature_type='undead', vulnerable=['Wucht'])
    gm = session((ch, (2, 2)), (skeleton, (2, 3)))
    give(ch, 'Streitkolben', equip=True)
    monkeypatch.setattr('core.game_manager.random.randint', lambda a, b: b)
    result = gm.handle_attack(ch.name, skeleton.name, natural_roll=10)
    assert result['hit'] and result['damage_type'] == 'Wucht'
    assert result['damage'] == 12 and any('anfällig' in n for n in result['notes'])


def test_factions_decide_opponents_and_victory():
    ch = hero()
    foe = Enemy('Ork #1', 10, 10, [{'name': 'Axt', 'to_hit': 3, 'damage': '1d6'}])
    ally = Enemy('Wache #1', 10, 10, [{'name': 'Speer', 'to_hit': 3, 'damage': '1d6'}], faction=ALLY)
    villager = Enemy('Bauer #1', 4, 10, [], faction=NEUTRAL)
    gm = session((ally, (2, 2)), (foe, (2, 3)), (ch, (2, 0)), (villager, (5, 9)))
    assert gm.is_opponent(ally, foe) and not gm.is_opponent(ally, ch)
    assert not gm.is_opponent(foe, villager) and not gm.is_opponent(ch, villager)
    assert gm.attack_targets(ally.name) == [(2, 3)]
    events = gm.auto_turn()
    assert events and events[-1]['type'] == 'attack' and events[-1]['target'] == foe.name
    gm.enemies.remove(foe)
    gm.map_data['tiles'][(2, 3)]['object'] = None
    assert not gm.foes_left()
    gm.current_turn_index = 3
    gm.start_next_turn()
    assert gm.auto_turn()[0]['type'] == 'wait'


def test_enemy_breath_weapon_hits_several_heroes_and_recharges():
    a, b = hero('Anna'), hero('Bert')
    breath = {'name': 'Feuerodem', 'save': 'Geschicklichkeit', 'dc': 13, 'damage': '4d6', 'type': 'Feuer',
              'half': True, 'area': {'shape': 'kegel', 'size': 3}, 'recharge': 5}
    drake = Enemy('Drache #1', 60, 15, [{'name': 'Biss', 'to_hit': 5, 'damage': '1d10'}], specials=[breath])
    gm = session((drake, (2, 2)), (a, (2, 4)), (b, (2, 5)))
    special, target = gm.best_special(drake, (2, 2))
    assert special['name'] == 'Feuerodem'
    result = gm.use_special(drake.name, special, target, FixedRng(1))
    hit = {r['name'] for r in result['results'] if r['damage']}
    assert hit == {'Anna', 'Bert'}
    assert not gm.special_ready(drake, special)
    assert gm.recharge_specials(drake, FixedRng(6)) == ['Feuerodem']


def test_wand_of_fireballs_spends_charge_and_uses_action():
    mage = hero('Mira', cls='Magier')
    orcs = [Enemy(f'Ork #{i}', 5, 10, []) for i in (1, 2)]
    gm = session((mage, (0, 0)), (orcs[0], (3, 5)), (orcs[1], (3, 6)))
    wand = give(mage, 'Zauberstab der Feuerbälle', attune=True)
    charges = mage.inventory[wand]['charges']
    result = gm.use_item_action(mage.name, wand, (3, 5), rng=FixedRng(1))
    assert result['success'] and set(result['defeated']) == {'Ork #1', 'Ork #2'}
    assert result['combat_result'] == 'VICTORY'
    assert mage.inventory[wand]['charges'] == charges - 1
    assert gm.turn_action_state['attacks_left'] == 0
    assert gm.use_item_action(mage.name, wand, (3, 5))['success'] is False


def test_boots_of_speed_double_movement_as_bonus_action():
    ch = hero()
    gm = session((ch, (0, 0)))
    boots = give(ch, 'Stiefel der Schnelligkeit', equip=True, attune=True)
    before = gm.turn_action_state['movement_left']
    result = gm.use_item_action(ch.name, boots, None)
    assert result['success'] and gm.turn_action_state['movement_left'] == before * 2
    assert gm.turn_action_state['attacks_left'] > 0
    gm.tick_round()
    assert ch.active_effects and ch.active_effects[0]['rounds'] == 99


def test_enemy_rule_fields_survive_save_and_network_validation():
    enemy = Enemy('Drache #1', 60, 15, [{'name': 'Biss', 'to_hit': 5, 'damage': '1d10', 'type': 'Stich'}],
                  creature_type='dragon', faction=ALLY, immune=['Feuer', 'Unsinn'],
                  specials=[{'name': 'Odem', 'damage': '4d6', 'save': 'Geschicklichkeit', 'dc': 13, 'recharge': 5,
                             'area': {'shape': 'kegel', 'size': 3}}],
                  traits={'magic_resistance': True, 'regeneration': 'viel'})
    restored = Enemy.from_dict(enemy.to_dict())
    assert restored.faction == ALLY and restored.immune == ['Feuer']
    assert restored.specials[0]['recharge'] == 5 and restored.traits == {'magic_resistance': True}
    attacks = validate_attacks([{'name': 'Biss', 'damage': '1d6', 'type': 'Stich',
                                 'rider': {'save': 'Konstitution', 'dc': 11, 'damage': '1d6', 'type': 'Gift'}},
                                {'name': 'Klaue', 'damage': '1d4', 'type': 'Laser'}])
    assert attacks[0]['type'] == 'Stich' and attacks[0]['rider']['type'] == 'Gift'
    assert 'type' not in attacks[1]
    assert Enemy('x', 1, 1, []).faction == FOE


def test_regeneration_heals_enemy_at_turn_start():
    troll = Enemy('Troll #1', 84, 15, [], traits={'regeneration': 10})
    troll.hp = 50
    ch = hero()
    gm = session((ch, (0, 0)), (troll, (5, 9)))
    gm.end_turn()
    assert troll.hp == 60


# -- Sprites und Editor-Daten ------------------------------------------------------------
def test_item_and_tile_sprites_are_16_by_16():
    from core.item_sprites import DRAW, icon_pixels
    from core.tile_sprites import FLOOR_STYLES, WALL_STYLES, tile_pixels, variant_for
    for icon in DRAW:
        px = icon_pixels(icon)
        assert len(px) == 16 and all(len(row) == 16 for row in px)
        assert sum(1 for row in px for p in row if p is not None) > 12, icon
    assert icon_pixels('gibt-es-nicht') == icon_pixels('beutel')
    assert icon_pixels('trank', 'c8323c', True) != icon_pixels('trank')
    for kind, styles in (('floor', FLOOR_STYLES), ('wall', WALL_STYLES)):
        for style in styles:
            for variant in range(4):
                rows = tile_pixels(kind, style, variant)
                assert len(rows) == 16 and all(len(r) == 16 and None not in r for r in rows)
    assert 0 <= variant_for(7, 3) < 4


def test_every_map_item_has_a_drawing_and_storage_has_a_loot_theme():
    from utils.map_templates import CONTAINERS, ITEMS as MAP_ITEMS, STORAGE, item_key, item_blocks
    import ast
    import pathlib
    source = pathlib.Path(__file__).resolve().parents[1].joinpath('ui', 'map_props.py').read_text(encoding='utf-8')
    tree = ast.parse(source)
    draw = next(node.value for node in tree.body if isinstance(node, ast.Assign)
                and getattr(node.targets[0], 'id', '') == 'DRAW')
    keys = {k.value for k in draw.keys}
    for key, _label, _group, blocks, _hidden in MAP_ITEMS:
        assert key in keys, key
        assert item_blocks(key) == blocks
    for kind in STORAGE:
        theme = loot.THEME_ALIASES.get(kind, kind)
        assert theme in loot.CONTAINER_THEMES, kind
    assert set(CONTAINERS) <= set(STORAGE)
    assert item_key('Regal') == 'bookcase' and item_key('shelf') == 'shelf'


def test_editor_material_helpers_map_labels_to_styles():
    from ui.map_editor_materials import DEFAULT, apply_style, style_key, style_values
    assert style_values('Wand')[0] == DEFAULT and 'Material: Ziegelmauer' in style_values('Wand')
    assert style_key('Boden', 'Material: Gras') == 'gras'
    assert style_key('Wall', 'Material: Ziegelmauer') == 'ziegel'
    assert style_key('Boden', DEFAULT) is None
    tile = {'type': 'Wall', 'style': 'gras'}
    apply_style(tile, 'gras')
    assert 'style' not in tile
    apply_style(tile, 'ziegel')
    assert tile['style'] == 'ziegel'
