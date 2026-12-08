"""D&D-5e-Regeln aus core/rules.py und ihre Nutzung in Spielstand und Kampf."""
import pytest

from core import rules
from core.character import Character
from core.character_actions import apply_character_action, state_token
from core.enemy import Enemy
from core.game_manager import GameManager
from utils.formats import ValidationError, validate_character


class FixedRng:
    """Liefert vorgegebene Würfelergebnisse der Reihe nach."""

    def __init__(self, *values):
        self.values = list(values)

    def randint(self, low, high):
        value = self.values.pop(0)
        assert low <= value <= high, (value, low, high)
        return value


def make_character(char_class='Kämpfer', level=1, **scores):
    char = Character('Testheld', 'Mensch', char_class)
    for ability, score in scores.items():
        char.base_abilities[ability] = score
    char.initialize_character()
    char.level = level
    for ability, score in scores.items():
        char.abilities[ability] = score
    return char


def test_modifier_and_proficiency_bonus():
    assert [rules.modifier(s) for s in (1, 8, 9, 10, 11, 12, 20, 30)] == [-5, -1, -1, 0, 0, 1, 5, 10]
    assert [rules.proficiency_bonus(l) for l in (1, 4, 5, 8, 9, 13, 17, 20)] == [2, 2, 3, 3, 4, 5, 6, 6]


def test_saving_throws_use_class_proficiencies():
    fighter = make_character('Kämpfer', 5, **{'Stärke': 16, 'Geschicklichkeit': 14, 'Konstitution': 12})
    assert rules.saving_throw_proficiencies(fighter) == {'Stärke', 'Konstitution'}
    assert rules.saving_throw_bonus(fighter, 'Stärke') == 3 + 3
    assert rules.saving_throw_bonus(fighter, 'Geschicklichkeit') == 2
    rogue = make_character('Schurke')
    assert rules.saving_throw_proficiencies(rogue) == {'Geschicklichkeit', 'Intelligenz'}
    barbarian = make_character('Barbar')  # Daten verwenden "Rettungswurf:" statt "Saving Throw:"
    assert rules.saving_throw_proficiencies(barbarian) == {'Stärke', 'Konstitution'}


def test_skill_bonus_and_passive_perception():
    char = make_character('Kämpfer', 1, **{'Weisheit': 14, 'Geschicklichkeit': 15})
    char.proficiencies = sorted(set(char.proficiencies) | {'Wahrnehmung'})
    assert rules.skill_bonus(char, 'Wahrnehmung') == 2 + 2
    assert rules.skill_bonus(char, 'Akrobatik') == 2
    assert rules.passive_perception(char) == 14


def test_spell_save_dc_and_attack():
    wizard = make_character('Magier', 5, Intelligenz=16)
    assert rules.spellcasting_ability(wizard) == 'Intelligenz'
    assert rules.spell_save_dc(wizard) == 8 + 3 + 3
    assert rules.spell_attack_bonus(wizard) == 6
    fighter = make_character('Kämpfer')
    assert rules.spell_save_dc(fighter) is None
    assert rules.spell_attack_bonus(fighter) is None


def test_weapon_profile_finesse_and_range():
    char = make_character('Kämpfer', 1, **{'Stärke': 18, 'Geschicklichkeit': 12})
    dagger = rules.weapon_profile(char, 'Dolch')
    assert dagger['ability'] == 'Stärke' and dagger['finesse']  # Finesse nimmt den besseren Wert
    assert dagger['to_hit'] == 4 + 2 and dagger['damage_modifier'] == 4 and dagger['range'] == 4
    bow = rules.weapon_profile(char, 'Langbogen')
    assert bow['ability'] == 'Geschicklichkeit' and bow['range'] == 30 and not bow['finesse']
    assert rules.weapon_profile(char, 'Langschwert')['range'] == 1
    assert rules.weapon_profile(char, 'Hellebarde')['range'] == 2
    assert rules.weapon_profile(char, 'Gibt es nicht')['name'] == 'Unbewaffneter Schlag'
    assert rules.damage_text(rules.weapon_profile(char, 'Großschwert')) == '2W6+4'


def test_damage_text_for_fixed_damage_with_modifier():
    char = make_character('Kämpfer', 1, Geschicklichkeit=16)
    assert rules.damage_text(rules.weapon_profile(char, 'Blasrohr')) == '1+3'


def test_d20_advantage_disadvantage():
    assert rules.roll_d20(rules.NORMAL, FixedRng(7)) == (7, [7])
    assert rules.roll_d20(rules.ADVANTAGE, FixedRng(7, 15)) == (15, [7, 15])
    assert rules.roll_d20(rules.DISADVANTAGE, FixedRng(7, 15)) == (7, [7, 15])
    result = rules.check(3, rules.ADVANTAGE, FixedRng(20, 4))
    assert result['total'] == 23
    text = rules.describe_check(result)
    assert 'Vorteil' in text and 'Natürliche 20' in text and '= 23' in text


def test_free_dice_roll():
    result = rules.roll_dice(3, 6, 2, rng=FixedRng(1, 4, 6))
    assert result['total'] == 13 and result['label'] == '3W6+2'
    assert result['text'] == '3W6+2: [1, 4, 6] +2 = 13'
    adv = rules.roll_dice(1, 20, 0, rules.ADVANTAGE, FixedRng(3, 18))
    assert adv['total'] == 18 and 'Vorteil' in adv['text']
    with pytest.raises(ValueError):
        rules.roll_dice(1, 1)


def test_attack_critical_doubles_dice_and_fumble_misses():
    char = make_character('Kämpfer', 1, Stärke=16)
    char.equipped_weapon = 'Langschwert'
    crit = rules.attack(char, rng=FixedRng(20, 3, 5))
    assert crit['critical'] and crit['damage']['rolls'] == [3, 5] and crit['damage']['total'] == 3 + 5 + 3
    assert 'kritisch' in rules.describe_damage(crit['damage'])
    fumble = rules.attack(char, rng=FixedRng(1))
    assert fumble['fumble'] and fumble['damage'] is None


def down(char):
    char.hit_points = 0
    return char


def test_death_saves_follow_the_rules():
    char = down(make_character())
    assert rules.death_status(char) == 'dying'
    assert rules.death_save(char, 12)['message'] == 'Erfolg.'
    assert rules.death_save(char, 9)['message'] == 'Fehlschlag.'
    result = rules.death_save(char, 1)
    assert result['failures'] == 3 and result['status'] == 'dead'
    with pytest.raises(ValueError, match='tot'):
        rules.death_save(char, 15)

    char = down(make_character())
    for _ in range(3):
        result = rules.death_save(char, 10)
    assert result['status'] == 'stable'
    with pytest.raises(ValueError, match='stabil'):
        rules.death_save(char, 10)

    char = down(make_character())
    rules.death_save(char, 5)
    result = rules.death_save(char, 20)
    assert char.hit_points == 1 and result['status'] == 'conscious'
    assert rules.death_save_state(char) == {'successes': 0, 'failures': 0}
    with pytest.raises(ValueError, match='0 TP'):
        rules.death_save(char, 10)


def test_damage_at_zero_hp():
    char = down(make_character())
    assert rules.damage_at_zero(char) == 'dying'
    assert char.death_saves['failures'] == 1
    assert rules.damage_at_zero(char, critical=True) == 'dead'
    stable = down(make_character())
    stable.death_saves = {'successes': 3, 'failures': 2}
    assert rules.damage_at_zero(stable) == 'dying'
    assert stable.death_saves == {'successes': 0, 'failures': 1}


def test_death_saves_are_saved_and_validated():
    char = down(make_character())
    rules.death_save(char, 4)
    data = char.to_dict()
    assert data['death_saves'] == {'successes': 0, 'failures': 1}
    restored = Character.from_dict(data)
    assert rules.death_save_state(restored) == {'successes': 0, 'failures': 1}
    restored.hit_points = 5  # Heilung setzt den Stand zurück
    assert restored.to_dict()['death_saves'] == {'successes': 0, 'failures': 0}
    assert 'death_saves' in validate_character(make_character().to_dict())
    broken = make_character().to_dict()
    broken['death_saves'] = {'successes': 5, 'failures': 0}
    with pytest.raises(ValidationError):
        validate_character(broken)
    legacy = make_character().to_dict()
    del legacy['death_saves']
    assert validate_character(legacy)['death_saves'] == {'successes': 0, 'failures': 0}


def test_death_save_action_runs_on_host_copy():
    char = down(make_character())
    before = state_token(char)
    changed, message = apply_character_action(char, 'death_save', {})
    assert state_token(char) == before  # Original unverändert, Host übernimmt nur bei Erfolg
    assert 'Todesrettungswurf' in message
    assert rules.death_save_state(changed) != {'successes': 0, 'failures': 0} or changed.hit_points == 1
    with pytest.raises(ValueError):
        apply_character_action(make_character(), 'death_save', {})


def battle(weapon, enemy_pos):
    gm = GameManager(logger_func=lambda m: None)
    tiles = {(r, c): {'type': 'Floor', 'object': None, 'furniture': None} for r in range(8) for c in range(8)}
    gm.map_data = {'rows': 8, 'cols': 8, 'tiles': tiles}
    hero = make_character('Kämpfer', 1, **{'Stärke': 16, 'Geschicklichkeit': 16})
    hero.name = 'Held'
    hero.equipped_weapon = weapon
    gm.online_players['addr'] = hero
    gm.enemies = [Enemy('Goblin', 30, 10, [{'name': 'Biss', 'damage': '1d4'}])]
    tiles[(0, 0)]['object'] = 'Held'
    tiles[enemy_pos]['object'] = 'Goblin'
    gm.initiative_order = [(20, 'Held'), (1, 'Goblin')]
    gm.current_turn_index = 0
    gm.start_next_turn()
    return gm, hero


def test_ranged_weapon_reaches_distant_target_but_melee_does_not():
    gm, _ = battle('Langbogen', (0, 6))
    assert gm.handle_attack('Held', 'Goblin', natural_roll=15)['success'] is True
    gm, _ = battle('Langschwert', (0, 6))
    result = gm.handle_attack('Held', 'Goblin', natural_roll=15)
    assert result['success'] is False and 'range' in result['reason'].lower()


def test_finesse_weapon_uses_better_ability_in_combat():
    gm, hero = battle('Rapier', (0, 1))
    hero.abilities['Stärke'], hero.abilities['Geschicklichkeit'] = 8, 18
    assert gm._select_attack(hero)['to_hit'] == 4 + 2


def test_damage_to_downed_player_counts_as_failed_death_save():
    gm, hero = battle('Langschwert', (0, 6))
    hero.hit_points = 0
    gm.handle_attack('Goblin', 'Held', attack_roll=15, damage_roll=3, dm_override=True)
    assert hero.death_saves == {'successes': 0, 'failures': 1}  # aus der Ferne: normaler Treffer
    gm.handle_attack('Goblin', 'Held', natural_roll=20, dm_override=True)
    assert hero.death_saves['failures'] == 3
    assert rules.death_status(hero) == 'dead'


def test_melee_hit_on_downed_player_is_critical_and_costs_two_death_saves():
    gm, hero = battle('Langschwert', (0, 1))
    hero.hit_points = 0
    result = gm.handle_attack('Goblin', 'Held', attack_roll=15, damage_roll=3, dm_override=True)
    assert result['critical'] and 'wehrlos' in ' '.join(result.get('notes', []))
    assert hero.death_saves == {'successes': 0, 'failures': 2}
