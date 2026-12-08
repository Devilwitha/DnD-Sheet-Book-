"""Charaktererschaffung: Standardwerte, Punktekauf, Startausrüstung, Startgold und Unterarten."""
import pytest

from core import creation, items
from core.character import Character
from utils.data_manager import RACE_DATA


class Dice:
    def __init__(self, *values):
        self.values = list(values)

    def randint(self, lo, hi):
        return self.values.pop(0) if self.values else hi


def new_character(race='Mensch', char_class='Kämpfer', background='Soldat'):
    char = Character('Probe', race, char_class)
    char.background = background
    char.initialize_character()
    return char


# -- Standardwerte ------------------------------------------------------------------------
@pytest.mark.parametrize('char_class', sorted(creation.CLASS_PRIORITY))
def test_standard_assignment_uses_each_value_once_and_suits_the_class(char_class):
    scores = creation.standard_assignment(char_class)
    assert sorted(scores.values()) == sorted(creation.STANDARD_ARRAY)
    assert set(scores) == set(creation.ABILITIES)
    assert scores[creation.CLASS_PRIORITY[char_class][0]] == 15


def test_standard_step_swaps_with_the_neighbouring_value():
    scores = creation.standard_assignment('Magier')  # Intelligenz 15, Konstitution 14, Geschicklichkeit 13 …
    raised = creation.standard_step(scores, 'Geschicklichkeit', 1)
    assert raised['Geschicklichkeit'] == 14 and raised['Konstitution'] == 13
    lowered = creation.standard_step(scores, 'Stärke', -1)
    assert lowered == scores  # 8 ist schon der kleinste Wert
    assert creation.standard_step(scores, 'Intelligenz', 1) == scores


def test_standard_step_rejects_incomplete_values():
    with pytest.raises(ValueError):
        creation.standard_step({a: 10 for a in creation.ABILITIES}, 'Stärke', 1)


# -- Punktekauf ---------------------------------------------------------------------------
def test_point_buy_costs_and_budget():
    scores = creation.point_buy_start()
    assert creation.points_spent(scores) == 0
    for _ in range(7):
        scores = creation.point_buy_step(scores, 'Stärke', 1)
    assert scores['Stärke'] == 15 and creation.points_spent(scores) == 9
    with pytest.raises(ValueError, match='zwischen 8 und 15'):
        creation.point_buy_step(scores, 'Stärke', 1)
    with pytest.raises(ValueError, match='zwischen 8 und 15'):
        creation.point_buy_step(scores, 'Weisheit', -1)
    for ability in ('Geschicklichkeit', 'Konstitution'):
        for _ in range(7):
            scores = creation.point_buy_step(scores, ability, 1)
    assert creation.points_spent(scores) == 27
    with pytest.raises(ValueError, match='27 Punkte'):
        creation.point_buy_step(scores, 'Charisma', 1)


def test_free_values_stay_between_3_and_20():
    scores = {a: 20 for a in creation.ABILITIES}
    assert creation.free_step(scores, 'Stärke', 1)['Stärke'] == 20
    scores['Stärke'] = 3
    assert creation.free_step(scores, 'Stärke', -1)['Stärke'] == 3


def test_rolled_scores_drop_the_lowest_die():
    rng = Dice(*([1, 6, 6, 6] * 6))
    assert set(creation.roll_scores(rng).values()) == {18}


# -- Startausrüstung und Startgold ------------------------------------------------------------
@pytest.mark.parametrize('char_class', sorted(creation.STARTING_EQUIPMENT))
def test_every_package_item_exists_in_the_item_list(char_class):
    for name, count in creation.STARTING_EQUIPMENT[char_class]:
        assert items.lookup(name) is not None, name
        assert count >= 1


def test_package_is_added_and_armor_shield_and_weapon_are_equipped():
    char = new_character('Mensch', 'Kämpfer', 'Soldat')
    gold = creation.give_starting_package(char)
    names = {e['name']: e for e in char.inventory}
    assert gold == 10 and char.currency['GM'] == 10
    assert names['Kettenpanzer'].get('equipped') and names['Schild'].get('equipped')
    assert char.equipped_weapon == 'Langschwert'
    assert char.armor_class == 18  # Kettenpanzer 16 + Schild 2
    assert names['Armbrustbolzen (20)']['quantity'] == 20 if 'Armbrustbolzen (20)' in names else True


def test_package_text_lists_items_and_background_gold():
    lines = creation.package_lines('Schurke', 'Adliger')
    assert '2 × Dolch' in lines and lines[-1] == '25 Gold (Hintergrund)'
    assert creation.gold_formula('Mönch') == '5W4 Gold'
    assert creation.gold_formula('Kämpfer') == '5W4 × 10 Gold'


def test_starting_gold_is_rolled_by_class():
    char = new_character(char_class='Barbar')
    gold, rolls = creation.roll_starting_gold(char, Dice(3, 4))
    assert rolls == [3, 4] and gold == 70 and char.currency['GM'] == 70


# -- Unterarten -----------------------------------------------------------------------------------
NEW_SUBRACES = ('Zwerg (Bergzwerg)', 'Elf (Waldelf)', 'Elf (Dunkelelf)', 'Gnom (Waldgnom)', 'Halbling (Robuster Halbling)')


@pytest.mark.parametrize('race', NEW_SUBRACES)
def test_new_subraces_are_available_with_traits(race):
    assert race in RACE_DATA
    assert RACE_DATA[race]['traits']
    char = new_character(race, 'Kämpfer')
    assert char.race == race


def test_subrace_values_apply_to_the_character():
    mountain = new_character('Zwerg (Bergzwerg)')
    base = mountain.base_abilities
    assert mountain.abilities['Stärke'] == base['Stärke'] + 2
    assert mountain.abilities['Konstitution'] == base['Konstitution'] + 2
    assert 'Mittelschwere Rüstung' in mountain.proficiencies
    assert new_character('Elf (Waldelf)').speed == 7  # 10,5 m
    assert 'Handarmbrüste' in new_character('Elf (Dunkelelf)').proficiencies


def test_only_the_stout_halfling_resists_poison():
    assert 'Gift' in items.resistances(new_character('Halbling (Robuster Halbling)'))
    assert 'Gift' not in items.resistances(new_character('Halbling (Leichtfuß-Halbling)'))
    assert 'Gift' in items.resistances(new_character('Zwerg (Bergzwerg)'))


def test_every_race_has_traits():
    assert all(info.get('traits') for info in RACE_DATA.values())
