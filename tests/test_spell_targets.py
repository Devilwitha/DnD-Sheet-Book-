"""Mögliche Zauberziele auf der Karte: Markierung und Hinweis, wenn keines in Sicht ist (Tür zu)."""
import random

from core import spells
from core.game_manager import GameManager
from tests.test_spells_in_combat import caster, goblin, session
from utils.quick_encounter import build_quick_encounter


def test_target_side_by_kind():
    assert spells.target_side('Feuerpfeil') == 'foes'
    assert spells.target_side('Magisches Geschoss') == 'foes'
    assert spells.target_side('Person festhalten') == 'foes'
    assert spells.target_side('Heilendes Wort') == 'allies'
    assert spells.target_side('Die Sterbenden schonen') == 'allies'
    assert spells.target_side('Vergrößern/Verkleinern') == 'any'
    for name in ('Feuerball', 'Brennende Hände', 'Licht', 'Nebelschritt', 'Segen', 'Schild', 'Unbekannt', None):
        assert spells.target_side(name) is None, name
    assert spells.no_target_text('Feuerpfeil') == ('Feuerpfeil: Kein Gegner in Sicht und Reichweite. '
                                                   'Wände und geschlossene Türen verdecken die Sicht.')
    assert spells.no_target_text('Heilendes Wort').startswith('Heilendes Wort: Kein Verbündeter')


def test_spell_targets_in_range_and_sight():
    wizard = caster(spells_known={0: ['Feuerpfeil', 'Schockgriff'], 1: ['Heilendes Wort']})
    friend = caster(name='Brann', cls='Kämpfer')
    near, far = goblin('Goblin #1'), goblin('Goblin #2')
    gm = session((wizard, (0, 0)), (friend, (1, 1)), (near, (0, 1)), (far, (7, 11)))
    assert gm.spell_targets('Lyra', 'Feuerpfeil') == [(0, 1), (7, 11)]  # 24 Felder reichen über die ganze Karte
    assert gm.spell_targets('Lyra', 'Schockgriff') == [(0, 1)]  # Berührung: nur der Nachbar
    assert gm.spell_targets('Lyra', 'Heilendes Wort') == [(0, 0), (1, 1)]  # eigene Seite, auch sie selbst
    assert gm.spell_targets('Lyra', 'Feuerball') == []  # Fläche: freies Zielfeld, keine Markierung
    gm.map_data['tiles'][(6, 10)]['type'] = 'Wall'
    gm.map_data['tiles'][(7, 10)]['type'] = 'Wall'
    gm.map_data['tiles'][(6, 11)]['type'] = 'Wall'
    assert gm.spell_targets('Lyra', 'Feuerpfeil') == [(0, 1)]  # hinter Wänden: nicht markiert
    near.hp = 0
    assert gm.spell_targets('Lyra', 'Feuerpfeil') == []


def test_quick_encounter_door_hides_goblins_until_opened():
    """Probe-Abenteuer: Lyra steht hinter der geschlossenen Tür, Feuerpfeil hat erst nach dem Öffnen Ziele."""
    gm = GameManager(lambda m: None)
    build_quick_encounter(gm)
    names = [h.name for h in gm.offline_players] + [e.name for e in gm.enemies]
    gm.initiative_order = [(30 - i, n) for i, n in enumerate(['Lyra'] + [n for n in names if n != 'Lyra'])]
    gm.current_turn_index = 0
    gm.round_number = 1
    gm.start_next_turn()
    assert gm.spell_targets('Lyra', 'Feuerpfeil') == []
    goblin_pos = gm.find_object_pos('Goblin #1')
    result = gm.cast_spell_action('Lyra', 'Feuerpfeil', 0, goblin_pos, rng=random.Random(1))
    assert result == {'success': False, 'reason': 'No line of sight.'}
    assert gm.move_object('Lyra', (3, 8))[0]  # durch die Tür in die Halle
    targets = gm.spell_targets('Lyra', 'Feuerpfeil')
    assert goblin_pos in targets and len(targets) == 4
    assert gm.cast_spell_action('Lyra', 'Feuerpfeil', 0, goblin_pos, rng=random.Random(1))['success']


def test_player_map_marks_spell_targets_like_the_host():
    from ui.player_map_screen import PlayerMapScreen
    from utils.quick_encounter import demo_map
    screen = object.__new__(PlayerMapScreen)
    screen.map_data, _starts = demo_map()
    tiles = screen.map_data['tiles']
    for name, pos in (('Lyra', (3, 3)), ('Brann', (2, 2)), ('Goblin #1', (2, 14)), ('Goblin #2', (3, 14))):
        tiles[pos]['object'] = name
    screen.figures = {'Lyra': {'side': 'player'}, 'Brann': {'side': 'player'}}
    screen.is_my_turn = True
    screen._spell_choice = {'name': 'Feuerpfeil', 'level': 0}
    assert screen.spell_targets((3, 3)) == []  # Tür zu: kein Ziel
    tiles[(3, 6)]['open'] = True
    assert sorted(screen.spell_targets((3, 3))) == [(2, 14), (3, 14)]
    screen._spell_choice = {'name': 'Heilendes Wort', 'level': 1}
    assert sorted(screen.spell_targets((3, 3))) == [(2, 2), (3, 3)]
    screen._spell_choice = {'name': 'Feuerball', 'level': 3}
    assert screen.spell_targets((3, 3)) == []
    screen.is_my_turn = False
    screen._spell_choice = {'name': 'Feuerpfeil', 'level': 0}
    assert screen.spell_targets((3, 3)) == []


def test_dm_map_feedback_also_shows_on_the_map(monkeypatch):
    from types import SimpleNamespace

    from ui.dm_main_screen import DMMainScreen
    screen = object.__new__(DMMainScreen)
    toast = SimpleNamespace(text='', opacity=0)
    screen.ids = {'dm_map_toast': toast}
    shown = []
    screen.log_message = shown.append
    screen.update_map_view = lambda: None
    started = []

    class FakeAnimation:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

        def __add__(self, other):
            return self

        def start(self, widget):
            started.append(widget)

        @staticmethod
        def cancel_all(widget, *args):
            pass
    import sys
    monkeypatch.setitem(sys.modules, 'kivy.animation', SimpleNamespace(Animation=FakeAnimation))
    screen.map_feedback('No line of sight.')
    assert toast.text.startswith('Keine Sichtlinie') and toast.opacity == 1 and started == [toast]
    assert shown == [toast.text]
    screen.ids = SimpleNamespace()  # ohne Kartenmeldung (ältere Oberfläche): kein Fehler
    screen.map_feedback('Ziel außer Reichweite.')
