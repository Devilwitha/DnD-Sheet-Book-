"""Kampf mit zwei Waffen und der Kampfstil Schutz."""
import pytest

from core import class_features as cf
from core import items, progression
from core.character import Character
from core.character_actions import apply_character_action
from tests.test_class_features import FixedRng, goblin, hero, session


def dual(name='Rin', cls='Schurke', level=1, main='Kurzschwert', second='Dolch', **extra):
    char = hero(name, cls, level=level, weapon=main, **extra)
    items.add_to_inventory(char, items.new_entry(second))
    index = next(i for i, e in enumerate(char.inventory) if e['name'] == second)
    items.toggle_offhand(char, index)
    return char, index


def test_only_light_melee_weapons_go_into_the_second_hand():
    rin, index = dual()
    assert items.offhand_entry(rin)[1]['name'] == 'Dolch'
    knight = hero('Kai', weapon='Langschwert')
    items.add_to_inventory(knight, items.new_entry('Dolch'))
    dagger = next(i for i, e in enumerate(knight.inventory) if e['name'] == 'Dolch')
    with pytest.raises(ValueError, match='Hauptwaffe'):
        items.toggle_offhand(knight, dagger)
    bow = next(i for i, e in enumerate(rin.inventory) if e['name'] == 'Kurzschwert')
    items.add_to_inventory(rin, items.new_entry('Kurzbogen'))
    bow = next(i for i, e in enumerate(rin.inventory) if e['name'] == 'Kurzbogen')
    with pytest.raises(ValueError, match='leichte Nahkampfwaffen'):
        items.toggle_offhand(rin, bow)


def test_one_dagger_stack_needs_two_daggers_and_a_shield_takes_the_hand():
    rin = hero('Rin', 'Schurke', weapon='Dolch')
    index = next(i for i, e in enumerate(rin.inventory) if e['name'] == 'Dolch')
    with pytest.raises(ValueError, match='zweimal'):
        items.toggle_offhand(rin, index)
    rin.inventory[index]['quantity'] = 2
    assert 'zweiten Hand' in items.toggle_offhand(rin, index)
    items.add_to_inventory(rin, items.new_entry('Schild'))
    shield = next(i for i, e in enumerate(rin.inventory) if e['name'] == 'Schild')
    message = items.equip(rin, shield)
    assert 'aus der zweiten Hand genommen' in message and items.offhand_entry(rin) == (None, None)
    assert 'offhand' not in rin.inventory[index]


def test_offhand_attack_is_a_bonus_action_after_the_attack_without_ability_damage():
    rin, _index = dual(Geschicklichkeit=16)
    gob = goblin(hp=100, ac=5)
    gm = session((rin, (0, 0)), (gob, (0, 1)))
    entry = next(e for e in cf.actions(rin) if e['key'] == 'offhand_attack')
    assert entry['name'] == 'Zweitwaffe: Dolch' and 'ohne Attributsbonus' in entry['text']
    assert gm.use_feature(rin.name, 'offhand_attack')['reason'].startswith('Erst mit der Angriffsaktion')
    first = gm.handle_attack(rin.name, gob.name, rng=FixedRng(10))
    assert first['attack_name'] == 'Kurzschwert'
    assert gm.use_feature(rin.name, 'offhand_attack')['success'] and gm.turn_action_state['bonus_used']
    second = gm.handle_attack(rin.name, gob.name, rng=FixedRng(4))
    assert second['attack_name'] == 'Dolch' and second['hit']
    assert second['damage'] == 4  # 1W4 ohne GE-Bonus (Hinterhältiger Angriff nur einmal pro Zug)
    assert gm.handle_attack(rin.name, gob.name)['reason'] == 'No attacks left.'


def test_the_style_adds_the_modifier_and_blocks_dueling():
    fighter, _index = dual('Kai', 'Kämpfer', main='Kurzschwert', second='Handaxt', style=cf.TWO_WEAPON)
    gob = goblin(hp=100, ac=5)
    gm = session((fighter, (0, 0)), (gob, (0, 1)))
    gm.handle_attack(fighter.name, gob.name, rng=FixedRng(10))
    gm.use_feature(fighter.name, 'offhand_attack')
    result = gm.handle_attack(fighter.name, gob.name, rng=FixedRng(3))
    assert result['attack_name'] == 'Handaxt' and result['damage'] == 3 + 3  # 1W6 + ST 16
    assert 'Kampf mit zwei Waffen' in result['notes'][0]
    duelist, _ = dual('Dua', 'Kämpfer', main='Kurzschwert', second='Dolch', style=cf.DUELING)
    from core.rules import weapon_profile
    assert 'style' not in weapon_profile(duelist)  # zwei Waffen: kein Duellieren
    items.toggle_offhand(duelist, _)
    assert weapon_profile(duelist)['style'] == 'Duellieren'


def test_fighters_and_rangers_can_choose_two_weapon_fighting():
    for cls in ('Kämpfer', 'Waldläufer'):
        assert cf.TWO_WEAPON in cf.CLASS_STYLES[cls]
    assert cf.TWO_WEAPON not in cf.CLASS_STYLES['Paladin']
    fighter = Character('Kai', 'Mensch', 'Kämpfer')
    options = progression._style_options(fighter, 'Kämpfer')
    assert any(key == cf.TWO_WEAPON and name == 'Kampf mit zwei Waffen' and 'Zweitwaffe' in text
               for key, name, text in options)


def test_players_toggle_the_second_hand_through_the_host():
    rin = hero('Rin', 'Schurke', weapon='Kurzschwert')
    items.add_to_inventory(rin, items.new_entry('Dolch'))
    index = next(i for i, e in enumerate(rin.inventory) if e['name'] == 'Dolch')
    changed, message = apply_character_action(rin, 'offhand_item', {'index': index, 'name': 'Dolch'})
    assert changed.inventory[index].get('offhand') and 'zweiten Hand' in message
    assert not rin.inventory[index].get('offhand')  # das Original bleibt unverändert, bis der Host übernimmt
    again = Character.from_dict(changed.to_dict())
    assert again.inventory[index].get('offhand')


def test_protection_style_imposes_disadvantage_once_per_round():
    guard = hero('Gerd', 'Kämpfer', weapon='Langschwert', shield=True, style=cf.PROTECTION)
    ward = hero('Wanda', weapon='Langschwert')
    gob = goblin()
    gm = session((gob, (2, 3)), (ward, (2, 2)), (guard, (1, 2)))
    first = gm.handle_attack(gob.name, ward.name, rng=FixedRng(15))
    assert 'Schutz (Gerd)' in first['roll_detail'] and gm.reaction_used(guard)
    second = gm.handle_attack(gob.name, ward.name, dm_override=True, rng=FixedRng(15))
    assert 'Schutz' not in second['roll_detail']
    loner = hero('Lou', 'Kämpfer', weapon='Langschwert', style=cf.PROTECTION)  # ohne Schild
    ward2 = hero('Wim', weapon='Langschwert')
    gob2 = goblin('Goblin #2')
    gm = session((gob2, (2, 3)), (ward2, (2, 2)), (loner, (1, 2)))
    assert 'Schutz' not in gm.handle_attack(gob2.name, ward2.name, rng=FixedRng(15))['roll_detail']
