"""Volksmerkmale, die die App rechnet (core/race_traits.py)."""
import pytest

from core import class_features as cf
from core import combat, conditions, progression, race_traits, rules, spells
from core.character import Character
from tests.test_spell_effects import Dice
from tests.test_spells_in_combat import FixedRng, goblin, session


def hero(race, cls='Kämpfer', level=1, name='Held', **abilities):
    figure = Character(name, race, cls)
    figure.base_abilities = {'Stärke': 14, 'Geschicklichkeit': 14, 'Konstitution': 14, 'Intelligenz': 10,
                             'Weisheit': 10, 'Charisma': 12, **abilities}
    figure.level = level
    figure.initialize_character()
    return figure


# -- Zwergische Zähigkeit -------------------------------------------------------------------
def test_hill_dwarves_get_one_extra_hit_point_per_level():
    dwarf, mountain = hero('Zwerg (Hügelzwerg)'), hero('Zwerg (Bergzwerg)')
    # W10 + KO-Mod. (14 + 2 = 16 -> +3) + 1 aus dem Volk
    assert dwarf.max_hit_points == 14 and dwarf.hit_points == 14 and dwarf.race_hp == 1
    assert mountain.max_hit_points == 13 and mountain.race_hp == 0
    dwarf.level_up({'hp_roll': 5})
    assert dwarf.max_hit_points == 14 + 5 + 3 + 1 and dwarf.race_hp == 2
    assert any(f['name'] == 'Volk: Zwergische Zähigkeit' for f in dwarf.features)


def test_old_hill_dwarf_saves_get_the_missing_hit_points_once():
    raw = hero('Zwerg (Hügelzwerg)', level=3).to_dict()
    raw['max_hit_points'] -= 3
    raw['hit_points'] -= 3
    raw['race_hp'] = 0
    loaded = Character.from_dict(raw)
    assert loaded.max_hit_points == raw['max_hit_points'] + 3 and loaded.hit_points == raw['hit_points'] + 3
    again = Character.from_dict(loaded.to_dict())  # nur einmal
    assert again.max_hit_points == loaded.max_hit_points and again.race_hp == 3


# -- Rettungswürfe ----------------------------------------------------------------------------
@pytest.mark.parametrize('race, ability, against, magical, reason', [
    ('Zwerg (Bergzwerg)', 'Konstitution', ('poisoned',), False, 'Zwergische Unverwüstlichkeit'),
    ('Halbling (Robuster Halbling)', 'Konstitution', ('poisoned',), False, 'Widerstandskraft der Robusten'),
    ('Halbling (Leichtfuß-Halbling)', 'Konstitution', ('poisoned',), False, ''),
    ('Elf (Waldelf)', 'Weisheit', ('charmed', 'incapacitated'), True, 'Feenblut'),
    ('Halbelf', 'Weisheit', ('charmed',), True, 'Feenblut'),
    ('Halbling (Leichtfuß-Halbling)', 'Weisheit', ('frightened',), True, 'Tapfer'),
    ('Gnom (Felsengnom)', 'Intelligenz', (), True, 'Gnomische Gerissenheit'),
    ('Gnom (Felsengnom)', 'Intelligenz', (), False, ''),
    ('Gnom (Felsengnom)', 'Geschicklichkeit', (), True, ''),
    ('Mensch', 'Weisheit', ('charmed', 'frightened', 'poisoned'), True, ''),
])
def test_race_save_advantages(race, ability, against, magical, reason):
    assert cf.save_advantage(hero(race), ability, against, magical) == reason


def test_poison_damage_counts_as_poison_for_dwarven_resilience():
    dwarf = hero('Zwerg (Hügelzwerg)', name='Brann')
    ability = {'kind': 'save', 'save': 'Konstitution', 'dc': 30, 'damage': '1d4', 'type': 'Gift'}
    results = combat.resolve(None, ability, [(dwarf, (0, 0))], Dice(2, 19, 4))
    assert 'Zwergische Unverwüstlichkeit' in results[0]['roll'] + str(results[0].get('note', ''))
    assert results[0]['damage'] == 2  # Resistenz halbiert den Giftschaden


def test_gnomes_resist_magic_with_advantage_on_mental_saves():
    gnome = hero('Gnom (Waldgnom)')
    save = combat.roll_save(gnome, 'Weisheit', 15, Dice(3, 17), magical=True)
    assert save['advantage'] and save['die'] == 17 and save['note'] == 'Gnomische Gerissenheit'
    plain = combat.roll_save(gnome, 'Weisheit', 15, Dice(3, 17))
    assert not plain['advantage'] and plain['die'] == 3


# -- Glückspilz --------------------------------------------------------------------------------
def test_halflings_reroll_a_natural_one_once():
    halfling, human = hero('Halbling (Leichtfuß-Halbling)'), hero('Mensch')
    assert race_traits.d20(halfling, Dice(1, 15)) == (15, True)
    assert race_traits.d20(human, Dice(1, 15)) == (1, False)
    assert race_traits.d20(halfling, Dice(1, 12, 5), 'disadvantage') == (5, True)
    assert race_traits.d20(halfling, Dice(1, 3, 1), 'disadvantage') == (1, True)  # nur ein Würfel
    assert race_traits.d20(halfling, Dice(8, 1, 6), 'advantage') == (8, True)


def test_lucky_applies_to_saves_attacks_and_death_saves():
    halfling = hero('Halbling (Leichtfuß-Halbling)', name='Mira')
    save = combat.roll_save(halfling, 'Geschicklichkeit', 10, Dice(1, 14))
    assert save['success'] and race_traits.LUCK_NOTE in save['note']
    target = goblin(hp=30)
    result = combat.resolve(halfling, {'kind': 'attack', 'to_hit': 5, 'damage': '1d4', 'type': 'Stich'},
                            [(target, (0, 1))], Dice(1, 18, 2), origin=(0, 0))
    assert result[0]['damage'] == 2 and race_traits.LUCK_NOTE in result[0]['roll']
    halfling.hit_points = 0
    outcome = rules.death_save(halfling, rng=Dice(1, 14))
    assert outcome['successes'] == 1 and outcome['failures'] == 0 and 'Glückspilz' in outcome['message']
    manual = rules.death_save(halfling, roll=1)  # eigener Wurf: kein Neuwurf durch die App
    assert manual['failures'] == 2


def test_lucky_rerolls_a_natural_one_on_weapon_attacks():
    halfling = hero('Halbling (Leichtfuß-Halbling)', name='Mira')
    target = goblin(hp=40)
    gm = session((halfling, (0, 0)), (target, (0, 1)))
    result = gm.handle_attack('Mira', target.name, rng=Dice(1, 19, 3, 3, 3))
    assert result['hit'], result


# -- Halbork ----------------------------------------------------------------------------------
def test_half_orcs_roll_an_extra_weapon_die_on_melee_crits():
    orc, human = hero('Halbork'), hero('Mensch')
    melee = {'name': 'Zweihandschwert', 'damage': '2d6', 'properties': ['Zweihändig']}
    assert cf.adjust_profile(orc, melee)['brutal'] == 1
    assert 'brutal' not in cf.adjust_profile(human, melee)
    assert 'brutal' not in cf.adjust_profile(orc, {'name': 'Langbogen', 'damage': '1d8', 'ranged': True})
    assert 'brutal' not in cf.adjust_profile(orc, {'name': 'Unbewaffneter Schlag', 'damage': '1'})


def test_relentless_endurance_keeps_a_half_orc_standing_once_per_long_rest():
    orc = hero('Halbork', name='Grosh')
    gm = session((orc, (0, 0)), (goblin(), (0, 3)))
    orc.hit_points = 0
    gm.after_damage(orc, 9)
    assert orc.hit_points == 1 and cf.resource_left(orc, 'orc_endurance') == 0
    orc.hit_points = 0
    gm.after_damage(orc, 9)
    assert orc.hit_points == 0
    orc.long_rest()
    assert cf.resource_left(orc, 'orc_endurance') == 1
    orc.hit_points, orc.death_saves = 0, {'successes': 0, 'failures': 1}  # lag schon bei 0 TP
    gm.after_damage(orc, 3)
    assert orc.hit_points == 0 and cf.resource_left(orc, 'orc_endurance') == 1


# -- Drachenblütige --------------------------------------------------------------------------
def test_dragonborn_choose_an_ancestry_for_resistance_and_breath():
    drake = hero('Drachenblütiger', level=6)
    assert 'race_dragon' in [s['key'] for s in progression.pending_choices(drake)]
    assert race_traits.breath(drake) is None and not cf.find_action(drake, 'breath')
    drake.apply_pending_choices({'race_dragon': 'Silber'})
    info = race_traits.breath(drake)
    # SG 8 + KO-Mod. 2 + Übung 3; ab Stufe 6 3W6, Kegel 4,5 m, Konstitution
    assert info['dc'] == 13 and info['damage'] == '3d6' and info['save'] == 'Konstitution'
    assert info['area'] == {'shape': 'kegel', 'size': 3} and info['type'] == 'Kälte'
    assert 'Kälte' in combat.defenses(drake)[0]
    assert cf.find_action(drake, 'breath')['target'] == 'tile'
    restored = Character.from_dict(drake.to_dict())
    assert race_traits.ancestry(restored) == 'Silber'


def test_breath_weapon_hits_the_cone_and_recovers_on_a_short_rest():
    drake = hero('Drachenblütiger', name='Rhog')
    drake.apply_pending_choices({'race_dragon': 'Rot'})
    near, side, far = goblin('Goblin #1', hp=20), goblin('Goblin #2', hp=20), goblin('Goblin #3', hp=20)
    gm = session((drake, (2, 2)), (near, (2, 3)), (side, (3, 4)), (far, (2, 8)))
    result = gm.use_feature('Rhog', 'breath', target_pos=(2, 3), rng=FixedRng(1))
    assert result['success'], result
    hit = {r['name']: r['damage'] for r in result['results']}
    assert hit == {'Goblin #1': 2, 'Goblin #2': 2}  # 2W6 mit Einsen, Rettungswurf misslingt
    assert far.hp == 20 and cf.resource_left(drake, 'breath') == 0
    gm.turn_action_state['action_used'] = False
    gm.turn_action_state['attacks_left'] = 1
    again = gm.use_feature('Rhog', 'breath', target_pos=(2, 3), rng=FixedRng(1), dm_override=True)
    assert not again['success'] and 'Rast' in again['reason']
    drake.short_rest(0)
    assert cf.resource_left(drake, 'breath') == 1


# -- Zauber aus dem Volk ---------------------------------------------------------------------
def test_tieflings_learn_their_spells_by_level_and_cast_them_once_per_long_rest():
    low, high = hero('Tiefling'), hero('Tiefling', level=5, name='Zed')
    assert race_traits.race_spell_names(low) == ['Thaumaturgie']
    assert {s for names in high.spells.values() for s in names} >= {'Thaumaturgie', 'Höllischer Tadel', 'Dunkelheit'}
    assert spells.casting_ability(high, 'Höllischer Tadel') == 'Charisma'
    assert spells.free_slot_levels(high, 'Höllischer Tadel') == [2]  # Kämpfer ohne Plätze: Grad 2 aus dem Volk
    assert spells.pay(high, 'Höllischer Tadel') == 'aus dem Volk, ohne Zauberplatz'
    with pytest.raises(ValueError):
        spells.pay(high, 'Höllischer Tadel')
    assert ('Höllischer Tadel (Volk)', 0, 1) in cf.resource_lines(high)
    high.long_rest()
    assert spells.free_slot_levels(high, 'Höllischer Tadel') == [2]


def test_drow_cast_faerie_fire_on_the_map_without_a_slot():
    drow = hero('Elf (Dunkelelf)', level=3, name='Vex', Charisma=16)
    target = goblin(hp=20)
    gm = session((drow, (0, 0)), (target, (3, 6)))
    result = gm.cast_spell_action('Vex', 'Feenfeuer', 1, (3, 6), rng=FixedRng(1))
    assert result['success'], result
    assert conditions.has(target, 'outlined') and drow.concentration.get('spell') == 'Feenfeuer'
    assert 'aus dem Volk' in result['name'] and cf.resource_left(drow, 'race_spell_3') == 0
    adv, _dis = conditions.attack_mode(hero('Mensch'), target, 3)
    assert any('Umrissen' in reason for reason in adv)
    conditions.add(target, 'invisible')
    _adv, dis = conditions.attack_mode(hero('Mensch'), target, 3)
    assert not any('Unsichtbar' in reason for reason in dis)


def test_high_elves_pick_a_wizard_cantrip():
    elf = hero('Elf (Hochelf)', Intelligenz=14)
    spec = next(s for s in progression.pending_choices(elf) if s['key'] == 'race_cantrip')
    assert 'Feuerpfeil' in [o[0] for o in spec['options']]
    elf.apply_pending_choices({'race_cantrip': 'Feuerpfeil'})
    assert 'Feuerpfeil' in elf.spells[0] and spells.casting_ability(elf, 'Feuerpfeil') == 'Intelligenz'
    assert not [s for s in progression.pending_choices(elf) if s['key'] == 'race_cantrip']


# -- Anzeige ----------------------------------------------------------------------------------
@pytest.mark.parametrize('race, expected', [
    ('Zwerg (Hügelzwerg)', 'Volk: Zwergische Zähigkeit'), ('Halbling (Robuster Halbling)', 'Volk: Glückspilz'),
    ('Elf (Waldelf)', 'Volk: Feenblut'), ('Gnom (Felsengnom)', 'Volk: Gnomische Gerissenheit'),
    ('Halbork', 'Volk: Unerbittliche Ausdauer'), ('Tiefling', 'Volk: Zauber aus dem Volk'),
    ('Drachenblütiger', 'Volk: Drachenabstammung'),
])
def test_the_sheet_lists_the_race_traits(race, expected):
    names = [f['name'] for f in hero(race).features]
    assert expected in names
    assert len(names) == len(set(names))
    assert [f['name'] for f in hero(race).features if f['name'].startswith('Volk:')] == \
        [f['name'] for f in race_traits.features(hero(race))]
