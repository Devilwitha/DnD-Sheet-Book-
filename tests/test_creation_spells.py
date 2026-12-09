"""Startzauber bei der Charaktererstellung: nur wer auf Stufe 1 schon zaubert, bekommt die Auswahl."""
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from ui import character_creator
from ui.character_creator import CharacterCreator

CLASSES = {
    'Waldläufer': {'progression': {1: {'cantrips_known': 0, 'spells_known': 0}}, 'spell_list': {1: ['Gute Beeren']}},
    'Paladin': {'progression': {1: {'cantrips_known': 0, 'spells_known': 0}}, 'spell_list': {1: ['Segnen']}},
    'Magier': {'progression': {1: {'cantrips_known': 3, 'spells_known': 6}},
               'spell_list': {0: ['Feuerpfeil'], 1: ['Magisches Geschoss']}},
}


@pytest.fixture
def creator(monkeypatch):
    monkeypatch.setattr(character_creator, 'CLASS_DATA', CLASSES)
    popup = MagicMock()
    monkeypatch.setattr(character_creator, 'create_styled_popup', popup)
    monkeypatch.setattr(character_creator, 'apply_styles_to_widget', lambda *_: None)
    for widget in ('BoxLayout', 'GridLayout', 'Label', 'Button', 'CheckBox', 'ScrollView'):
        monkeypatch.setattr(character_creator, widget, MagicMock)
    screen = object.__new__(CharacterCreator)
    screen.finish_character_creation = MagicMock()
    return screen, popup


@pytest.mark.parametrize('cls', ['Waldläufer', 'Paladin'])
def test_half_casters_skip_the_empty_spell_choice_at_level_1(creator, cls):
    screen, popup = creator
    character = SimpleNamespace(char_class=cls, level=1, spells={})
    screen.show_initial_spell_selection_popup(character)
    screen.finish_character_creation.assert_called_once_with(character)
    popup.assert_not_called()


def test_wizard_still_chooses_starting_spells(creator):
    screen, popup = creator
    character = SimpleNamespace(char_class='Magier', level=1, spells={})
    screen.show_initial_spell_selection_popup(character)
    popup.assert_called_once()
    screen.finish_character_creation.assert_not_called()


def test_ranger_learns_spells_from_level_2():
    from core import progression
    from utils.data_manager import CLASS_DATA
    if 'Waldläufer' not in CLASS_DATA:
        pytest.skip('Klassendaten nicht geladen')
    ranger = SimpleNamespace(char_class='Waldläufer', level=1, hit_points=12, spells={},
                             abilities={'Weisheit': 14}, base_abilities={'Weisheit': 14})
    learning = progression.spell_learning(ranger, 'Waldläufer')
    assert learning['class_level'] == 2 and learning['spells'] == 2 and learning['max_level'] == 1
