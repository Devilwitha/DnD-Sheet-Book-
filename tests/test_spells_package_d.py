"""Zauber auf der Karte, Gruppe 2: Schild, Magierrüstung, Nebelschritt, Unsichtbarkeit, Verschwimmen, Spiegelbild,
Hast, Verlangsamen, Göttliche Gunst, Heldenmut, Falsches Leben, Zeichen des Jägers und Magische Waffe."""
from core import class_features as cf
from core import combat, conditions, spells
from core.character import Character
from tests.test_class_features import Seq, goblin, hero, turn_of
from tests.test_spells_in_combat import FixedRng, caster, session


def learn(char, *names):
    char.spells = {}
    for name in names:
        char.spells.setdefault(spells.spell_level(name), []).append(name)
    return char


# -- Schild ------------------------------------------------------------------------------------
def test_shield_turns_a_near_hit_into_a_miss_and_lasts_until_the_next_own_turn():
    wizard = learn(caster(), 'Schild')
    gob = goblin(hp=30)
    gm = session((gob, (0, 1)), (wizard, (0, 0)))
    armor = combat.armor_class(wizard)
    slots = wizard.current_spell_slots['1']
    result = gm.handle_attack(gob.name, wizard.name, natural_roll=armor - 4 + 1, rng=FixedRng(3))  # trifft knapp
    assert result['success'] and not result['hit']
    assert 'wirkt Schild' in result['roll_detail']
    assert wizard.current_spell_slots['1'] == slots - 1 and gm.reaction_used(wizard)
    assert combat.armor_class(wizard) == armor + 5
    turn_of(gm, wizard.name)
    assert combat.armor_class(wizard) == armor and cf.effect(wizard, cf.SHIELD_SPELL) is None


def test_shield_is_not_wasted_on_clear_hits_or_without_a_slot():
    wizard = learn(caster(), 'Schild')
    gob = goblin(hp=30)
    gm = session((gob, (0, 1)), (wizard, (0, 0)))
    armor = combat.armor_class(wizard)
    slots = wizard.current_spell_slots['1']
    result = gm.handle_attack(gob.name, wizard.name, natural_roll=19, rng=FixedRng(3))  # 23: trifft trotz Schild
    assert result['hit'] and wizard.current_spell_slots['1'] == slots and not gm.reaction_used(wizard)
    wizard.current_spell_slots = {'1': 0}
    gm.reactions = {}
    result = gm.handle_attack(gob.name, wizard.name, natural_roll=armor - 4, dm_override=True, rng=FixedRng(3))
    assert result['hit'] and 'Schild' not in result['roll_detail']


def test_shield_is_a_reaction_spell_and_not_offered_in_the_spell_picker():
    wizard = learn(caster(), 'Schild', 'Magisches Geschoss')
    assert [e['name'] for e in spells.castable(wizard)] == ['Magisches Geschoss']
    assert spells.shield_slot(wizard) == 1


# -- Magierrüstung, Falsches Leben ---------------------------------------------------------------
def test_mage_armor_sets_13_plus_dex_but_not_over_worn_armor():
    wizard = learn(caster(), 'Magierrüstung')
    knight = hero('Kai', armor='Kettenhemd')
    gm = session((wizard, (0, 0)), (knight, (0, 1)))
    result = gm.cast_spell_action(wizard.name, 'Magierrüstung', 1, (0, 0))
    assert result['success'], result
    assert wizard.armor_class == 13 + 2  # GE 14
    wizard.current_spell_slots['1'] = 1
    gm.turn_action_state.update(action_used=False, attacks_left=1)
    before = knight.armor_class
    result = gm.cast_spell_action(wizard.name, 'Magierrüstung', 1, (0, 1))
    assert 'trägt Rüstung' in result['text'] and knight.armor_class == before
    assert cf.effect(knight, cf.MAGE_ARMOR) is None


def test_false_life_gives_temporary_hit_points_that_grow_with_the_slot():
    wizard = learn(caster(level=3), 'Falsches Leben')
    gm = session((wizard, (0, 0)))
    result = gm.cast_spell_action(wizard.name, 'Falsches Leben', 2, None, rng=FixedRng())
    assert result['success'] and wizard.temp_hp == 4 + 4 + 5
    gm.turn_action_state.update(action_used=False, attacks_left=1)
    result = gm.cast_spell_action(wizard.name, 'Falsches Leben', 1, None, rng=FixedRng(1))
    assert 'keine Wirkung' in result['text'] and wizard.temp_hp == 13
    assert 'temporäre TP für dich' in spells.summary(wizard, 'Falsches Leben', 1)


# -- Nebelschritt --------------------------------------------------------------------------------
def test_misty_step_teleports_as_a_bonus_action_without_opportunity_attacks():
    wizard = learn(caster(level=3), 'Nebelschritt')
    gob = goblin(hp=30)
    gm = session((wizard, (2, 2)), (gob, (2, 3)))
    hp = wizard.hit_points
    assert not gm.cast_spell_action(wizard.name, 'Nebelschritt', 2, (2, 3))['success']  # besetzt
    assert not gm.cast_spell_action(wizard.name, 'Nebelschritt', 2, (2, 9))['success']  # zu weit
    result = gm.cast_spell_action(wizard.name, 'Nebelschritt', 2, (2, 8))
    assert result['success'], result
    assert gm.find_object_pos(wizard.name) == (2, 8) and wizard.hit_points == hp
    assert gm.turn_action_state['bonus_used'] and gm.action_ready()
    assert not gm.reaction_used(gob) and 'teleportiert' in result['text']


# -- Unsichtbarkeit, Verschwimmen, Spiegelbild ----------------------------------------------------
def test_invisibility_ends_when_the_target_attacks():
    wizard = learn(caster(level=3), 'Unsichtbarkeit')
    rogue = hero('Rin', 'Schurke', weapon='Dolch')
    gob = goblin(hp=30, ac=5)
    gm = session((wizard, (0, 0)), (rogue, (0, 1)), (gob, (0, 2)))
    result = gm.cast_spell_action(wizard.name, 'Unsichtbarkeit', 2, (0, 1))
    assert result['success'] and conditions.has(rogue, 'invisible')
    assert wizard.concentration['spell'] == 'Unsichtbarkeit'
    turn_of(gm, rogue.name)
    attack = gm.handle_attack(rogue.name, gob.name, rng=FixedRng(10))
    assert 'Unsichtbar (Rin)' in attack['roll_detail'] and not conditions.has(rogue, 'invisible')


def test_invisibility_ends_with_concentration():
    wizard = learn(caster(level=3), 'Unsichtbarkeit')
    gm = session((wizard, (0, 0)))
    gm.cast_spell_action(wizard.name, 'Unsichtbarkeit', 2, (0, 0))
    assert conditions.has(wizard, 'invisible')
    gm.end_concentration(wizard, 'Test')
    assert not conditions.has(wizard, 'invisible')


def test_blur_gives_attackers_disadvantage():
    wizard = learn(caster(level=3), 'Verschwimmen')
    gob = goblin(hp=30)
    gm = session((wizard, (0, 0)), (gob, (0, 1)))
    assert gm.cast_spell_action(wizard.name, 'Verschwimmen', 2, (5, 5))['success']  # Zielfeld egal: nur selbst
    assert cf.effect(wizard, cf.BLUR) is not None
    attack = gm.handle_attack(gob.name, wizard.name, dm_override=True, rng=FixedRng(10))
    assert 'Verschwimmen (Lyra)' in attack['roll_detail'] and 'Nachteil' in attack['roll_detail']


def test_mirror_image_decoys_soak_hits_and_vanish():
    wizard = learn(caster(level=3), 'Spiegelbild')
    gob = goblin(hp=30)
    gm = session((wizard, (0, 0)), (gob, (0, 1)))
    assert gm.cast_spell_action(wizard.name, 'Spiegelbild', 2, None)['success']
    hp = wizard.hit_points
    attack = gm.handle_attack(gob.name, wizard.name, dm_override=True, rng=Seq(15, 6))  # W20 15, Trugbild-Wurf 6
    assert attack['decoy'] and not attack['hit'] and wizard.hit_points == hp
    assert cf.effect(wizard, cf.MIRROR)['images'] == 2 and 'Trugbild' in attack['notes'][0]
    attack = gm.handle_attack(gob.name, wizard.name, dm_override=True, rng=Seq(15, 7))  # 7 < 8: echtes Ziel
    assert not attack.get('decoy') and attack['hit']


# -- Hast und Verlangsamen -----------------------------------------------------------------------
def test_haste_doubles_speed_adds_armor_and_an_extra_attack():
    wizard = learn(caster(level=5), 'Hast')
    knight = hero('Kai', weapon='Langschwert')
    gob = goblin(hp=100, ac=5)
    gm = session((wizard, (0, 0)), (knight, (0, 1)), (gob, (0, 2)))
    armor = knight.armor_class
    result = gm.cast_spell_action(wizard.name, 'Hast', 3, (0, 1))
    assert result['success'] and knight.armor_class == armor + 2
    turn_of(gm, knight.name)
    assert gm.turn_action_state['movement_left'] == 2 * gm.movement_tiles(knight)
    assert gm.handle_attack(knight.name, gob.name, rng=FixedRng(10))['success']
    assert not gm.handle_attack(knight.name, gob.name, rng=FixedRng(10))['success']  # Aktion verbraucht
    assert gm.use_feature(knight.name, 'haste_action', 0)['success']
    assert gm.handle_attack(knight.name, gob.name, rng=FixedRng(10))['success']
    assert not gm.use_feature(knight.name, 'haste_action', 1)['success']  # nur eine zusätzliche Aktion
    save = combat.roll_save(knight, 'Geschicklichkeit', 10, FixedRng(5))
    assert 'Hast' in save['note']


def test_when_haste_ends_the_target_loses_its_next_turn():
    wizard = learn(caster(level=5), 'Hast')
    knight = hero('Kai', weapon='Langschwert')
    gm = session((wizard, (0, 0)), (knight, (0, 1)))
    gm.cast_spell_action(wizard.name, 'Hast', 3, (0, 1))
    ended = gm.end_concentration(wizard, 'Test')
    assert 'Lethargie' in ended[0] and conditions.has(knight, 'incapacitated')
    turn_of(gm, knight.name)
    assert gm.turn_action_state['movement_left'] == 0 and not gm.action_ready()
    gm.end_turn()
    assert not conditions.has(knight, 'incapacitated')


def test_slow_halves_speed_lowers_armor_and_takes_reactions_and_extra_attacks():
    wizard = learn(caster(level=5), 'Verlangsamen')
    gobs = [goblin(f'Goblin #{i}', hp=30) for i in range(1, 8)]
    figures = [(wizard, (0, 0))] + [(g, (4, 2 + i)) for i, g in enumerate(gobs)]
    gm = session(*figures)
    result = gm.cast_spell_action(wizard.name, 'Verlangsamen', 3, (4, 5), rng=FixedRng(1))
    assert result['success'] and len(result['results']) == 6  # höchstens sechs Kreaturen
    slowed = [g for g in gobs if conditions.has(g, 'slowed')]
    assert len(slowed) == 6
    gob = slowed[0]
    assert combat.armor_class(gob) == gob.armor_class - 2 and gm.reaction_used(gob)
    assert conditions.speed_factor(gob) == 0.5
    save = combat.roll_save(gob, 'Geschicklichkeit', 30, FixedRng(10))
    assert 'Verlangsamt −2' in save['note']
    gob.actions_per_turn = 2
    turn_of(gm, gob.name)
    assert gm.turn_action_state['attacks_left'] == 1


def test_slowed_heroes_get_an_action_or_a_bonus_action_not_both():
    knight = hero('Kai', 'Kämpfer', weapon='Langschwert')
    gob = goblin(hp=100, ac=5)
    gm = session((knight, (0, 0)), (gob, (0, 1)))
    conditions.add_from_spell(knight, 'slowed', 10, 'Verlangsamen')
    turn_of(gm, knight.name)
    assert gm.use_feature(knight.name, 'second_wind')['success']
    attack = gm.handle_attack(knight.name, gob.name, rng=FixedRng(10))
    assert not attack['success'] and 'Verlangsamt' in attack['reason']


# -- Göttliche Gunst, Heldenmut, Zeichen des Jägers, Magische Waffe --------------------------------
def test_divine_favor_adds_radiant_damage_to_weapon_hits():
    paladin = learn(hero('Ada', 'Paladin', level=2, weapon='Langschwert'), 'Göttliche Gunst')
    gob = goblin(hp=100, ac=5)
    gm = session((paladin, (0, 0)), (gob, (0, 1)))
    assert gm.cast_spell_action(paladin.name, 'Göttliche Gunst', 1, None)['success']
    assert gm.turn_action_state['bonus_used'] and paladin.concentration['spell'] == 'Göttliche Gunst'
    attack = gm.handle_attack(paladin.name, gob.name, rng=FixedRng(10))
    assert any(n.startswith('Göttliche Gunst 1W4 +') for n in attack['notes'])


def test_heroism_grants_temp_hit_points_each_turn_and_blocks_fear():
    cleric = learn(caster('Brom', 'Kleriker'), 'Heldenmut')
    knight = hero('Kai')
    gm = session((cleric, (0, 0)), (knight, (0, 1)))
    conditions.add(knight, 'frightened', 3)
    assert gm.cast_spell_action(cleric.name, 'Heldenmut', 1, (0, 1))['success']
    assert not conditions.has(knight, 'frightened') and gm.condition_blocked(knight, 'frightened') == 'Heldenmut'
    turn_of(gm, knight.name)
    assert knight.temp_hp == 3  # Weisheit 16


def test_hunters_mark_adds_a_d6_against_the_marked_target_and_moves_after_a_kill():
    ranger = learn(hero('Fenn', 'Waldläufer', level=2, weapon='Langschwert'), 'Zeichen des Jägers')
    first, second = goblin('Goblin #1', hp=1, ac=5), goblin('Goblin #2', hp=100, ac=5)
    gm = session((ranger, (0, 0)), (first, (0, 1)), (second, (1, 1)))
    assert gm.cast_spell_action(ranger.name, 'Zeichen des Jägers', 1, (1, 1))['success']
    assert cf.marked_target(ranger) == 'Goblin #2'
    assert not gm.use_feature(ranger.name, 'move_mark', None, (0, 1))['success']  # Ziel lebt noch
    attack = gm.handle_attack(ranger.name, second.name, rng=FixedRng(10))
    assert any(n.startswith('Zeichen des Jägers 1W6 +') for n in attack['notes'])
    second.hp = 0
    gm.handle_character_death(second.name)
    turn_of(gm, ranger.name)
    moved = gm.use_feature(ranger.name, 'move_mark', None, (0, 1))
    assert moved['success'] and cf.marked_target(ranger) == 'Goblin #1'


def test_magic_weapon_adds_to_hit_and_damage_and_scales_with_the_slot():
    wizard = learn(caster(level=7), 'Magische Waffe')
    knight = hero('Kai', weapon='Langschwert')
    gob = goblin(hp=100, ac=5)
    gm = session((wizard, (0, 0)), (knight, (0, 1)), (gob, (0, 2)))
    base = gm._select_attack(knight, None)['to_hit']
    assert gm.cast_spell_action(wizard.name, 'Magische Waffe', 4, (0, 1))['success']
    assert cf.effect(knight, cf.MAGIC_WEAPON)['bonus'] == 2
    turn_of(gm, knight.name)
    attack = gm.handle_attack(knight.name, gob.name, rng=FixedRng(10))
    assert f'Angriffsbonus: {base + 2:+d}' in attack['roll_detail'] and 'Magische Waffe +2' in attack['notes']
    assert '+2 auf Angriff' in spells.summary(wizard, 'Magische Waffe', 4)


def test_new_spell_effects_survive_saving_and_loading():
    from utils.formats import validate_character
    knight = hero('Kai')
    cf.add_spell_buff(knight, cf.MIRROR, 'Spiegelbild', 'Kai', 10)
    cf.add_spell_buff(knight, cf.HUNTERS_MARK, 'Zeichen des Jägers', 'Kai', 600, target='Goblin #1')
    cf.add_spell_buff(knight, cf.HEROISM, 'Heldenmut', 'Brom', 10, temp=3)
    cf.add_spell_buff(knight, cf.HASTE, 'Hast', 'Lyra', 10)
    again = Character.from_dict(validate_character(knight.to_dict()))
    assert cf.effect(again, cf.MIRROR)['images'] == 3
    assert cf.marked_target(again) == 'Goblin #1'
    assert cf.effect(again, cf.HEROISM)['temp'] == 3 and cf.hasted(again)
    wizard = caster()
    cf.add_spell_buff(wizard, cf.MAGE_ARMOR, 'Magierrüstung', 'Lyra', 4800)
    again = Character.from_dict(validate_character(wizard.to_dict()))
    again.refresh_item_effects()
    assert again.armor_class == 15


def test_haste_running_out_after_a_minute_still_causes_lethargy():
    wizard = learn(caster(level=5), 'Hast')
    knight = hero('Kai', weapon='Langschwert')
    gm = session((wizard, (0, 0)), (knight, (0, 1)))
    gm.cast_spell_action(wizard.name, 'Hast', 3, (0, 1))
    for _ in range(spells.MINUTE):
        gm.tick_round()
    assert not cf.hasted(knight) and conditions.has(knight, 'incapacitated')
