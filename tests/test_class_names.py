"""Klassennamen wie im Spielerhandbuch: Zauberer (Sorcerer) und Hexenmeister (Warlock).

Spielstände bis Version 0.29 nannten den Zauberer „Hexenmeister“ und den Hexenmeister „Paktmagier“;
sie werden beim Laden umgeschrieben."""
from core.character import Character
from tests.test_class_features import hero
from utils.data_manager import CLASS_DATA
from utils.formats import CLASS_NAMES, legacy_classes, validate_character


def legacy(char, renames, features=None):
    """Spielstand wie aus Version 0.29: alte Klassennamen und keine Angabe ``class_names``."""
    data = char.to_dict()
    data.pop('class_names')
    data['char_class'] = renames.get(data['char_class'], data['char_class'])
    data['subclasses'] = {renames.get(k, k): v for k, v in data['subclasses'].items()}
    data['multiclass'] = {renames.get(k, k): v for k, v in data['multiclass'].items()}
    for feature in data['features']:
        feature['name'] = (features or {}).get(feature['name'], feature['name'])
    return data


def test_rules_data_uses_the_players_handbook_names():
    assert 'Paktmagier' not in CLASS_DATA
    assert CLASS_DATA['Zauberer']['hit_die'] == 6
    assert CLASS_DATA['Hexenmeister']['hit_die'] == 8


def test_old_sorcerer_save_becomes_a_zauberer():
    sor = hero('Sora', 'Zauberer', level=3)
    assert any(f['name'] == 'Zauberwirken: Zauberer' for f in sor.features)
    data = legacy(sor, {'Zauberer': 'Hexenmeister'}, {'Zauberwirken: Zauberer': 'Zauberwirken: Hexenmeister'})
    old = Character.from_dict(data)
    assert old.char_class == 'Zauberer'
    assert old.subclasses == {'Zauberer': 'draconic'}
    names = [f['name'] for f in old.features]
    assert 'Zauberwirken: Zauberer' in names and 'Zauberwirken: Hexenmeister' not in names
    assert old.max_hit_points == sor.max_hit_points


def test_old_warlock_save_becomes_a_hexenmeister():
    war = hero('Wren', 'Hexenmeister', level=2)
    data = legacy(war, {'Hexenmeister': 'Paktmagier'})
    assert data['char_class'] == 'Paktmagier'
    old = Character.from_dict(data)
    assert old.char_class == 'Hexenmeister'
    assert old.subclasses == war.subclasses and 'Paktmagier' not in old.subclasses


def test_multiclass_keys_swap_without_mixing_up_the_two_classes():
    kira = hero(level=4)
    kira.multiclass = {'Zauberer': 1, 'Hexenmeister': 2}
    kira.subclasses = {'Kämpfer': 'champion', 'Zauberer': 'draconic', 'Hexenmeister': 'fiend'}
    data = legacy(kira, {'Zauberer': 'Hexenmeister', 'Hexenmeister': 'Paktmagier'})
    assert data['multiclass'] == {'Hexenmeister': 1, 'Paktmagier': 2}
    out = validate_character(data)
    assert out['char_class'] == 'Kämpfer'
    assert out['multiclass'] == {'Zauberer': 1, 'Hexenmeister': 2}
    assert out['subclasses'] == {'Kämpfer': 'champion', 'Zauberer': 'draconic', 'Hexenmeister': 'fiend'}


def test_new_saves_keep_their_names_and_round_trip():
    war = hero('Wren', 'Hexenmeister', level=2)
    data = war.to_dict()
    assert data['class_names'] == CLASS_NAMES
    assert legacy_classes(data) is data  # schon neu: nichts umschreiben
    again = Character.from_dict(Character.from_dict(data).to_dict())
    assert again.char_class == 'Hexenmeister' and again.subclasses == war.subclasses
    assert validate_character(validate_character(data))['char_class'] == 'Hexenmeister'


def test_migration_keeps_the_character_id_and_other_classes():
    data = hero('Kira', level=1).to_dict()
    data.pop('class_names')
    data.pop('character_id', None)
    first = validate_character(data)
    assert first['char_class'] == 'Kämpfer' and first['class_names'] == CLASS_NAMES
    assert validate_character(data)['character_id'] == first['character_id']  # stabile Ersatz-ID
    sor = legacy(hero('Sora', 'Zauberer'), {'Zauberer': 'Hexenmeister'})
    sor.pop('character_id', None)
    plain = dict(sor, class_names=CLASS_NAMES)  # gleiche Daten, schon als neu markiert
    assert validate_character(sor)['character_id'] == validate_character(plain)['character_id']
    assert validate_character(plain)['char_class'] == 'Hexenmeister'  # markierte Stände bleiben
