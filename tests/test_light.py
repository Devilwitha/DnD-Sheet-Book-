"""Licht, Dunkelheit und Dunkelsicht: Grundlicht der Karte, Lichtquellen, Sinne, gemeinsame Sicht, Vorteil und
Nachteil bei Angriffen, Lichtzauber und Speichern."""
from core import class_features as cf
from core import conditions, light, race_traits, spells
from core.character import Character
from core.enemy import Enemy, enemy_from_data
from core.game_manager import GameManager
from tests.test_spells_in_combat import FixedRng, caster


def learn(char, *names):
    char.spells = {}
    for name in names:
        char.spells.setdefault(spells.spell_level(name), []).append(name)
    return char


def goblin(name='Goblin #1', hp=40, senses=None, **extra):
    enemy = Enemy(name, hp, 12, [{'name': 'Krummsäbel', 'to_hit': 4, 'damage': '1d6+2', 'type': 'Hieb'}],
                  senses=senses if senses is not None else {'darkvision': 12}, **extra)
    enemy.creature_type = 'humanoid'
    return enemy


def floor(rows, cols):
    return {(r, c): {'type': 'Floor', 'object': None, 'furniture': None} for r in range(rows) for c in range(cols)}


def dark_session(*figures, rows=5, cols=30, ambient='dunkel'):
    gm = GameManager(lambda m: None)
    gm.map_data = {'rows': rows, 'cols': cols, 'tiles': floor(rows, cols), 'light': ambient}
    gm.offline_players = [f for f, _ in figures if isinstance(f, Character)]
    gm.enemies = [f for f, _ in figures if isinstance(f, Enemy)]
    for figure, pos in figures:
        gm.map_data['tiles'][pos]['object'] = figure.name
    gm.initiative_order = [(20 - i, f.name) for i, (f, _) in enumerate(figures)]
    gm.current_turn_index = 0
    gm.round_number = 1
    gm.start_next_turn()
    return gm


def torch(figure):
    cf.add_effect(figure, 'Fackel', cf.LIGHT_ITEM, 600, bright=4, dim=4)
    return figure


# -- Lichtstufen ---------------------------------------------------------------------------------
def test_maps_without_a_setting_stay_bright_like_before():
    md = {'rows': 3, 'cols': 3, 'tiles': floor(3, 3)}
    field = light.LightField(md)
    assert light.ambient(md) == 'hell' and all(field.level(p) == light.BRIGHT for p in md['tiles'])


def test_a_torch_lights_bright_then_dim_and_walls_stop_it():
    tiles = floor(3, 20)
    tiles[(1, 6)] = {'type': 'Wall', 'object': None, 'furniture': None}
    md = {'rows': 3, 'cols': 20, 'tiles': tiles, 'light': 'dunkel'}
    field = light.LightField(md, [((1, 0), 4, 4)])
    assert field.level((1, 4)) == light.BRIGHT and field.level((0, 4)) == light.BRIGHT
    assert field.level((0, 8)) == light.DIM  # schwaches Licht bis 8 Felder
    assert field.level((0, 9)) == light.DARK
    assert field.level((1, 7)) == light.DARK  # hinter der Wand
    dim_map = dict(md, light='daemmrig')
    assert light.LightField(dim_map).level((1, 15)) == light.DIM


def test_furniture_like_wall_torches_and_campfires_give_light():
    tiles = floor(3, 20)
    tiles[(1, 10)]['furniture'] = {'type': 'campfire', 'is_mimic': False}
    tiles[(0, 0)]['furniture'] = {'type': 'Wandfackel', 'is_mimic': False}  # Anzeigename älterer Karten
    field = light.LightField({'rows': 3, 'cols': 20, 'tiles': tiles, 'light': 'dunkel'})
    assert field.level((1, 13)) == light.BRIGHT and field.level((1, 18)) == light.DIM
    assert field.level((0, 3)) == light.BRIGHT and field.level((2, 9)) == light.BRIGHT


def test_magical_darkness_spreads_around_corners_but_not_through_walls():
    tiles = floor(5, 5)
    for r in range(4):
        tiles[(r, 2)] = {'type': 'Wall', 'object': None, 'furniture': None}
    area = light.darkness_tiles(tiles, (0, 0), 3)
    assert (0, 1) in area and (0, 2) in area  # die Wand am Rand gehört dazu
    assert (0, 3) not in area and (2, 3) not in area  # Weg um die Wand ist länger als 3 Felder
    area = light.darkness_tiles(tiles, (3, 1), 3)
    assert (4, 3) in area and (3, 3) in area  # um das Wandende herum


def test_perception_follows_light_and_senses():
    assert light.perceive({}, 5, light.BRIGHT) == light.SEEN
    assert light.perceive({}, 5, light.DIM) == light.SEEN_DIM
    assert light.perceive({}, 5, light.DARK) == 0
    assert light.perceive({'darkvision': 12}, 12, light.DARK) == light.SEEN_DIM
    assert light.perceive({'darkvision': 12}, 13, light.DARK) == 0
    assert light.perceive({'darkvision': 24}, 2, light.MAGIC_DARK) == 0
    assert light.perceive({'devils_sight': 24}, 20, light.MAGIC_DARK) == light.SEEN
    assert light.perceive({'blindsight': 2}, 2, light.MAGIC_DARK, blinded=True) == light.SEEN
    assert light.perceive({'truesight': 24}, 3, light.BRIGHT, blinded=True) == 0


# -- Sinne ---------------------------------------------------------------------------------------
def test_race_darkvision_and_drow_sunlight_sensitivity():
    dwarf, drow, human = caster('Brom'), caster('Elva'), caster('Mia')
    dwarf.race, drow.race = 'Zwerg (Hügelzwerg)', 'Elf (Dunkelelf)'
    assert race_traits.darkvision(dwarf) == 12 and race_traits.darkvision(drow) == 24
    assert race_traits.darkvision(human) == 0
    assert race_traits.sunlight_sensitive(drow) and not race_traits.sunlight_sensitive(dwarf)
    names = [f['name'] for f in race_traits.features(drow)]
    assert 'Volk: Überlegene Dunkelsicht' in names and 'Volk: Empfindlichkeit gegen Sonnenlicht' in names


def test_monsters_get_senses_from_the_srd_data():
    from utils.data_manager import ENEMY_DATA
    gob = enemy_from_data('Goblin #1', ENEMY_DATA['Goblin'])
    assert light.figure_senses(gob) == {'darkvision': 12}
    imp = enemy_from_data('Imp', ENEMY_DATA['Imp'])
    assert light.figure_senses(imp)['devils_sight'] == imp.senses['darkvision']
    dragon = enemy_from_data('Drache', ENEMY_DATA['Adult Black Dragon'])
    assert dragon.senses == {'darkvision': 24, 'blindsight': 12}
    assert light.figure_senses(enemy_from_data('Bandit', ENEMY_DATA['Bandit'])) == {}
    assert enemy_from_data('Kobold', ENEMY_DATA['Kobold']).traits.get('sunlight_sensitivity')


def test_warlocks_with_devils_sight_see_through_magical_darkness():
    warlock = caster('Vex', 'Hexenmeister', level=2)
    warlock.class_choices = {'invocations': ['devils_sight']}
    assert light.figure_senses(warlock)['devils_sight'] == 24


# -- Gemeinsame Sicht ----------------------------------------------------------------------------
def test_in_the_dark_a_human_sees_only_what_a_torch_lights():
    mia = caster('Mia')
    gm = dark_session((mia, (2, 2)))
    assert gm.party_visible() == {(2, 2)}
    torch(mia)
    seen = gm.party_visible()
    assert (2, 10) in seen and (2, 11) not in seen
    assert (2, 7) in gm.party_dim() and (2, 5) not in gm.party_dim()
    assert {(2, 10)} <= gm.explored()


def test_darkvision_sees_twelve_tiles_in_the_dark_and_shares_the_view():
    mia, brom = caster('Mia'), caster('Brom')
    brom.race = 'Zwerg (Hügelzwerg)'
    gm = dark_session((mia, (2, 0)), (brom, (2, 1)))
    seen = gm.party_visible()
    assert (2, 13) in seen and (2, 14) not in seen
    assert (2, 13) in gm.party_dim()  # Dunkelsicht: nur schwach, in Grautönen


def test_a_blinded_hero_sees_nothing_but_his_own_tile():
    mia = torch(caster('Mia'))
    gm = dark_session((mia, (2, 2)), ambient='hell')
    conditions.add(mia, 'blinded')
    assert gm.party_visible() == {(2, 2)}


def test_enemies_in_the_dark_stay_hidden_from_players():
    mia = torch(caster('Mia'))
    gob = goblin()
    gm = dark_session((mia, (2, 0)), (gob, (2, 12)))
    assert (2, 12) not in gm.party_visible()
    assert gm.pop_sightings() == []


def test_a_goblin_with_darkvision_notices_a_torch_bearer_from_the_dark():
    mia = caster('Mia')
    gob = goblin()
    gm = dark_session((mia, (2, 0)), (gob, (2, 20)))
    assert not gm.is_aware(gob)  # zu weit für Dunkelsicht, die Heldin trägt kein Licht
    torch(mia)
    assert gm.is_aware(gob)  # sieht das Licht aus 20 Feldern
    assert (2, 20) not in gm.party_visible() and gm.pop_sightings() == []


# -- Angriffe ------------------------------------------------------------------------------------
def test_attacking_an_unseen_target_in_the_dark_has_disadvantage():
    kira, gob = caster('Kira'), goblin()
    gm = dark_session((kira, (2, 0)), (gob, (2, 1)))
    result = gm.handle_attack(kira.name, gob.name, dm_override=True, rng=FixedRng(10))
    assert result['success']
    assert 'im Dunkeln nicht zu sehen (Goblin #1)' in result['roll_detail']
    assert 'Nachteil' in result['roll_detail']


def test_a_goblin_attacking_from_the_dark_has_advantage():
    kira, gob = caster('Kira'), goblin()
    gm = dark_session((gob, (2, 1)), (kira, (2, 0)))
    adv, dis = gm.light_modes(gob, kira)
    assert adv == ['Angriff aus dem Dunkeln (Goblin #1)'] and dis == []
    torch(kira)  # die Fackel erhellt auch den Goblin
    assert gm.light_modes(gob, kira) == ([], [])
    assert gm.light_modes(kira, gob) == ([], [])


def test_dim_light_does_not_change_attacks():
    kira, gob = caster('Kira'), goblin(senses={})
    gm = dark_session((kira, (2, 0)), (gob, (2, 1)), ambient='daemmrig')
    assert gm.light_modes(kira, gob) == ([], []) and gm.light_modes(gob, kira) == ([], [])


def test_spell_attacks_also_count_darkness():
    wizard = learn(caster(), 'Feuerpfeil')
    gob = goblin()
    gm = dark_session((wizard, (2, 0)), (gob, (2, 5)))
    result = gm.cast_spell_action(wizard.name, 'Feuerpfeil', 0, (2, 5), rng=FixedRng(10))
    assert result['success'], result
    assert 'im Dunkeln nicht zu sehen' in result['results'][0]['roll']


def test_sunlight_sensitivity_gives_disadvantage_in_sunlight_only():
    kira = caster('Kira')
    kobold = goblin('Kobold', traits={'sunlight_sensitivity': True})
    gm = dark_session((kobold, (2, 1)), (kira, (2, 0)), ambient='sonne')
    assert gm.light_modes(kobold, kira) == ([], ['Empfindlichkeit gegen Sonnenlicht (Kobold)'])
    gm.map_data['light'] = 'hell'
    assert gm.light_modes(kobold, kira) == ([], [])


def test_blindsight_and_see_invisibility_ignore_invisibility():
    kira = caster('Kira')
    bat = goblin('Fledermaus', senses={'blindsight': 12})
    conditions.add(kira, 'invisible')
    adv, dis = conditions.attack_mode(bat, kira, 1)
    assert not any('Unsichtbar' in reason for reason in dis)
    plain = goblin('Ork', senses={})
    assert 'Unsichtbar (Kira)' in conditions.attack_mode(plain, kira, 1)[1]
    cf.add_effect(plain, 'Unsichtbarkeit sehen', cf.SEE_INVISIBLE, 600)
    assert 'Unsichtbar (Kira)' not in conditions.attack_mode(plain, kira, 1)[1]


# -- Fackeln anzünden ----------------------------------------------------------------------------
def test_lighting_a_torch_costs_an_action_and_uses_one_torch():
    from core import items
    mia = caster('Mia')
    items.add_to_inventory(mia, items.new_entry('Fackel', quantity=3))
    gm = dark_session((mia, (2, 2)))
    entry = cf.find_action(mia, 'light_on', 0)
    assert entry['name'] == 'Fackel anzünden' and entry['timing'] == cf.ACTION
    result = gm.use_feature(mia.name, 'light_on', 0)
    assert result['success'], result
    assert 'zündet eine Fackel an' in result['text']
    assert next(e for e in mia.inventory if e['name'] == 'Fackel')['quantity'] == 2
    assert gm.turn_action_state['action_used'] and (2, 10) in gm.party_visible()
    assert cf.find_action(mia, 'light_on', 0) is None
    assert gm.use_feature(mia.name, 'light_off')['success']
    assert cf.effect(mia, cf.LIGHT_ITEM) is None and gm.party_visible() == {(2, 2)}


def test_packs_provide_light_without_counting_their_contents():
    from core import items
    mia, brom = caster('Mia'), caster('Brom')
    items.add_to_inventory(mia, items.new_entry('Entdeckerausrüstung'))
    items.add_to_inventory(brom, items.new_entry('Kapuzenlaterne'))
    assert [s[0] for s in light.carried_lights(mia)] == ['Fackel']
    assert light.carried_lights(brom) == []  # ohne Öl
    items.add_to_inventory(brom, items.new_entry('Öl (Flasche)'))
    assert light.carried_lights(brom)[0][:5] == ('Kapuzenlaterne', 6, 6, 3600, 'Öl (Flasche)')
    gm = dark_session((mia, (2, 2)))
    assert gm.use_feature(mia.name, 'light_on', 0)['success']
    assert [e['name'] for e in mia.inventory] == ['Entdeckerausrüstung']


def test_a_torch_burns_down_after_an_hour_of_rounds():
    mia = caster('Mia')
    cf.add_effect(mia, 'Fackel', cf.LIGHT_ITEM, 2, bright=4, dim=4)
    gob = torch(goblin())
    gob.active_effects[0]['rounds'] = 1
    gm = dark_session((mia, (2, 2)), (gob, (2, 20)))
    gm.tick_round()
    assert cf.effect(mia, cf.LIGHT_ITEM) is not None and cf.effect(gob, cf.LIGHT_ITEM) is None
    gm.tick_round()
    assert cf.effect(mia, cf.LIGHT_ITEM) is None


# -- Zauber --------------------------------------------------------------------------------------
def test_light_on_an_ally_moves_with_him_and_a_new_casting_ends_the_old_one():
    wizard, kira = learn(caster(), 'Licht'), caster('Kira')
    gm = dark_session((wizard, (2, 0)), (kira, (2, 1)))
    result = gm.cast_spell_action(wizard.name, 'Licht', 0, (2, 1))
    assert result['success'], result
    assert 'Kira leuchtet' in result['text']
    assert cf.effect(kira, cf.LIGHT_SPELL)['bright'] == 4
    gm.turn_action_state.update(action_used=False, attacks_left=1)
    result = gm.cast_spell_action(wizard.name, 'Licht', 0, (2, 0))
    assert result['success'] and cf.effect(kira, cf.LIGHT_SPELL) is None
    assert cf.effect(wizard, cf.LIGHT_SPELL) is not None
    gm.turn_action_state.update(action_used=False, attacks_left=1)
    assert gm.cast_spell_action(wizard.name, 'Licht', 0, (3, 1))['success']  # freies Feld
    assert cf.effect(wizard, cf.LIGHT_SPELL) is None and len(light.map_lights(gm.map_data)) == 1


def test_light_cannot_be_put_on_an_enemy():
    wizard, gob = learn(caster(), 'Licht'), goblin()
    gm = dark_session((wizard, (2, 0)), (gob, (2, 1)))
    result = gm.cast_spell_action(wizard.name, 'Licht', 0, (2, 1))
    assert not result['success'] and 'eigenen Seite' in result['reason']


def test_darkness_blocks_darkvision_and_ends_with_concentration():
    tiefling = learn(caster('Zara', 'Hexenmeister', level=3), 'Dunkelheit')
    brom = caster('Brom')
    brom.race = 'Zwerg (Hügelzwerg)'
    gob = goblin()
    gm = dark_session((tiefling, (2, 0)), (brom, (2, 1)), (gob, (2, 8)), ambient='hell')
    assert (2, 8) in gm.party_visible()
    result = gm.cast_spell_action(tiefling.name, 'Dunkelheit', 2, (2, 8))
    assert result['success'], result
    assert 'magische Dunkelheit im Umkreis von 4,5 m' in result['text']
    assert tiefling.concentration['spell'] == 'Dunkelheit'
    assert gm.light_level((2, 8)) == light.MAGIC_DARK and (2, 8) not in gm.party_visible()
    assert 'im Dunkeln nicht zu sehen (Goblin #1)' in gm.light_modes(brom, gob)[1]
    assert gm.light_modes(gob, brom)[1] == ['im Dunkeln nicht zu sehen (Brom)']  # auch der Goblin sieht nichts
    gm.end_concentration(tiefling, 'Test')
    assert light.map_lights(gm.map_data) == [] and (2, 8) in gm.party_visible()


def test_darkness_dispels_lesser_light_and_daylight_dispels_darkness():
    wizard = learn(caster('Lyra', level=5), 'Licht', 'Dunkelheit', 'Tageslicht')
    kira = caster('Kira')
    gm = dark_session((wizard, (2, 0)), (kira, (2, 1)))
    assert gm.cast_spell_action(wizard.name, 'Licht', 0, (2, 1))['success']
    gm.turn_action_state.update(action_used=False, attacks_left=1)
    result = gm.cast_spell_action(wizard.name, 'Dunkelheit', 2, (2, 10))
    assert result['success'] and 'bannt Licht' in result['text']
    assert cf.effect(kira, cf.LIGHT_SPELL) is None
    gm.turn_action_state.update(action_used=False, attacks_left=1)
    result = gm.cast_spell_action(wizard.name, 'Tageslicht', 3, (2, 4))
    assert result['success'] and 'bannt Dunkelheit' in result['text'], result
    assert not wizard.concentration and gm.light_level((2, 10)) == light.BRIGHT
    assert gm.light_level((2, 28)) == light.DIM  # 24 Felder: helles, dann schwaches Licht


def test_dancing_lights_need_concentration_and_give_dim_light():
    drow = learn(caster('Elva'), 'Tanzende Lichter')
    gm = dark_session((drow, (2, 0)))
    result = gm.cast_spell_action(drow.name, 'Tanzende Lichter', 0, (2, 20))
    assert result['success'], result
    assert drow.concentration['spell'] == 'Tanzende Lichter'
    assert gm.light_level((2, 20)) == light.DIM and gm.light_level((2, 23)) == light.DIM
    assert gm.light_level((2, 24)) == light.DARK and (2, 20) in gm.party_visible()


def test_darkvision_spell_and_true_seeing_change_what_a_hero_sees():
    wizard = learn(caster('Lyra', level=11), 'Dunkelsicht', 'Wahre Sicht')
    mia = caster('Mia')
    gm = dark_session((wizard, (2, 0)), (mia, (2, 1)))
    assert gm.cast_spell_action(wizard.name, 'Dunkelsicht', 2, (2, 1))['success']
    assert light.figure_senses(mia) == {'darkvision': 12} and (2, 13) in gm.party_visible()
    gm.turn_action_state.update(action_used=False, attacks_left=1)
    result = gm.cast_spell_action(wizard.name, 'Wahre Sicht', 6, (2, 0))
    assert result['success'], result
    assert light.figure_senses(wizard)['truesight'] == 24 and light.sees_invisible(wizard, 20)
    assert 'Konzentration' not in spells.summary(wizard, 'Dunkelsicht', 2)


def test_faerie_fire_makes_targets_glow_in_the_dark():
    gob = goblin()
    conditions.add(gob, 'outlined')
    assert light.figure_lights(gob) == [(0, 2)]
    kira = caster('Kira')
    gm = dark_session((kira, (2, 0)), (gob, (2, 5)))
    assert (2, 5) in gm.party_visible() and gm.light_modes(kira, gob)[1] == []


def test_light_spell_summaries_name_the_light():
    wizard = learn(caster(level=5), 'Licht', 'Dunkelheit', 'Tageslicht')
    assert spells.summary(wizard, 'Licht', 0).startswith('helles Licht 6 m, schwaches Licht weitere 6 m für 1 Stunde')
    assert 'magische Dunkelheit im Umkreis von 4,5 m' in spells.summary(wizard, 'Dunkelheit', 2)
    assert 'Konzentration' in spells.summary(wizard, 'Dunkelheit', 2)
    assert 'bannt Dunkelheit bis Grad 3' in spells.summary(wizard, 'Tageslicht', 3)


# -- Speichern -----------------------------------------------------------------------------------
def test_light_settings_spell_lights_and_effects_survive_saving():
    from utils.formats import decode_map, validate_character
    md = {'rows': 3, 'cols': 4, 'tiles': floor(3, 4), 'light': 'daemmrig',
          'lights': [{'pos': [1, 1], 'bright': 3, 'dim': 0, 'dark': True, 'spell': 'Dunkelheit', 'by': 'Zara',
                      'level': 2, 'rounds': 50}, {'pos': [9, 9], 'bright': 4}, {'pos': [0, 0]}]}
    out = decode_map(md)
    assert out['light'] == 'daemmrig' and len(out['lights']) == 1 and out['lights'][0]['dark']
    assert 'light' not in decode_map(dict(md, light='grell'))
    mia = torch(caster('Mia'))
    data = validate_character(mia.to_dict())
    assert data['active_effects'][0]['bright'] == 4 and data['active_effects'][0]['feature'] == cf.LIGHT_ITEM
    gob = torch(goblin())
    copy = Enemy.from_dict(gob.to_dict())
    assert copy.senses == {'darkvision': 12} and cf.effect(copy, cf.LIGHT_ITEM)['dim'] == 4
