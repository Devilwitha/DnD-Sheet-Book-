"""Ansehen und Durchsuchen: grüne Kreise auf der Karte und was man beim Antippen erfährt."""
from unittest.mock import MagicMock

from core import map_look
from utils.quick_encounter import demo_map

DOORS = [(3, 6), (6, 2), (8, 6)]


def test_quick_encounter_marks_what_is_worth_a_look():
    md, _starts = demo_map()
    marked = map_look.look_tiles(md, dm=True)
    # Türen, Bücherregal, zwei Fässer, Truhe, Mimic-Truhe und der Auslöser; Tisch, Stuhl und Bett nicht
    assert marked == sorted(DOORS + [(2, 9), (7, 11), (7, 12), (9, 12), (8, 4), (8, 2)])
    assert (8, 2) not in map_look.look_tiles(md, dm=False)  # Auslöser kennt nur die Spielleitung
    assert map_look.look_tiles(md, dm=False, seen={(3, 6), (4, 9)}) == [(3, 6)]
    # Benutzen: nur, was neben der Figur liegt
    assert map_look.use_tiles(md, (7, 10)) == [(7, 11)]
    assert map_look.use_tiles(md, (3, 5)) == [(3, 6)]
    assert map_look.use_tiles(md, (1, 1)) == []
    assert map_look.use_tiles(md) == sorted(DOORS + [(2, 9), (7, 11), (7, 12), (9, 12), (8, 4)])


def test_describe_doors_containers_traps_and_triggers():
    md, _starts = demo_map()
    tiles = md['tiles']
    assert map_look.describe(tiles[(3, 6)]).startswith('Tür: geschlossen')
    tiles[(3, 6)]['open'] = True
    assert map_look.describe(tiles[(3, 6)]).startswith('Tür: offen')
    assert map_look.describe(tiles[(9, 12)]).startswith('Truhe: noch nicht durchsucht')
    assert 'Mimic' in map_look.describe(tiles[(8, 4)])
    assert 'Mimic' not in map_look.describe(tiles[(8, 4)], dm=False)  # Spieler: nur eine Truhe
    assert map_look.describe(tiles[(8, 2)]).startswith('Auslöser (nur für die Spielleitung sichtbar): „Ein Boden')
    assert map_look.describe(tiles[(8, 2)], dm=False) == 'Freies Feld.'
    assert map_look.describe(tiles[(4, 9)]) == 'Tisch.'
    assert map_look.describe(tiles[(0, 0)]) == 'Wand.'
    assert map_look.describe(None) == 'Außerhalb der Karte.'
    chest = tiles[(9, 12)]['furniture']
    chest['contents'] = {'items': [{'name': 'Heiltrank', 'quantity': 2}], 'coins': {'GM': 12}}
    assert map_look.describe(tiles[(9, 12)]).startswith('Truhe: enthält Heiltrank ×2, 12 Gold.')
    assert map_look.describe(tiles[(9, 12)], dm=False).startswith('Truhe: kann durchsucht werden.')
    chest['contents'] = {'items': [], 'coins': {}}
    assert map_look.describe(tiles[(9, 12)]) == 'Truhe: leer.'
    trap = {'type': 'Floor', 'object': None, 'furniture': {'type': 'trap', 'is_mimic': False}}
    assert map_look.lookable(trap) and map_look.describe(trap).startswith('Verborgene Falle')
    assert 'harmlos' in map_look.describe({'type': 'Floor', 'furniture': {'type': 'trap_sprung'}})
    pile = {'type': 'Floor', 'furniture': {'type': 'loot', 'contents': {'items': [], 'coins': {'SP': 3}}}}
    assert map_look.usable(pile) and map_look.describe(pile, dm=False).startswith('Beutehaufen: Beute')
    lever = {'type': 'Floor', 'furniture': {'type': 'lever'}}
    assert map_look.usable(lever) and map_look.describe(lever).startswith('Hebel: Benutzen')
    stairs = {'type': 'Floor', 'furniture': {'type': 'stairs'}}
    assert map_look.lookable(stairs) and not map_look.usable(stairs)
    # Tisch mit festgelegtem Inhalt (Karteneditor) lässt sich durchsuchen
    table = {'type': 'Floor', 'furniture': {'type': 'Table', 'contents': {'items': [], 'coins': {'GM': 1}}}}
    assert map_look.searchable(table) and not map_look.searchable({'type': 'Floor', 'furniture': {'type': 'Table'}})


def look_screen():
    from tests.test_live_play import game, screen
    gm, player = game()
    md, _starts = demo_map()
    md['tiles'][(7, 10)]['object'] = 'Nara'
    md['tiles'][(4, 14)]['object'] = 'Goblin #1'
    gm.map_data = md
    dm, _addr = screen(gm, player)
    dm.map_setup = False
    dm.rules_mode = True
    dm.dm_selected_attacker = 'Nara'
    dm.action_mode = 'look'
    dm._selector_updating = False
    dm.feed = MagicMock()
    dm.show_map_toast = MagicMock()
    return dm, gm


def test_dm_look_shows_what_the_chosen_figure_sees():
    dm, gm = look_screen()
    # Regeln an: nur, was Nara in der Halle sieht; Nebenraum mit Mimic und Auslöser bleibt verborgen
    assert dm.marked_look_tiles('Nara', (7, 10), True) == [(2, 9), (3, 6), (7, 11), (7, 12), (8, 6), (9, 12)]
    assert 'Nara' in dm.look_hint('Nara')
    dm.handle_left_click(8, 4)
    assert dm._map_feedback.startswith('Nara sieht dieses Feld nicht') and dm.action_mode == 'look'
    dm.handle_left_click(9, 12)
    assert dm._map_feedback.startswith('Truhe: kann durchsucht werden')  # Inhalt kennt Nara nicht
    assert dm.show_map_toast.call_args.args[0] == dm._map_feedback
    dm.handle_left_click(4, 14)  # Figur: beschreiben, nicht auswählen (sonst wechselt die Sicht)
    assert dm._map_feedback == 'Goblin #1 (Gegner): unverletzt.' and dm.dm_selected_attacker == 'Nara'
    # Ohne Regeln: Die Spielleitung sieht alles, auch den Mimic, und nichts wird ausgelöst
    dm.rules_mode = False
    assert dm.marked_look_tiles('Nara', (7, 10), False) == map_look.look_tiles(gm.map_data, dm=True)
    dm.handle_left_click(8, 4)
    assert 'Mimic' in dm._map_feedback and dm.action_mode == 'look'
    assert gm.map_data['tiles'][(8, 4)]['furniture']['is_mimic'] and not gm.find_object_pos('Mimic #1')
    dm.action_mode = 'interact'
    assert len(dm.marked_look_tiles('Nara', (7, 10), False)) == 8  # freie DM-Steuerung: alles Benutzbare
    dm.rules_mode = True
    assert dm.marked_look_tiles('Nara', (7, 10), True) == [(7, 11)]  # Regeln: nur daneben
    dm.action_mode = 'move'
    assert dm.marked_look_tiles('Nara', (7, 10), True) == []
    dm.action_mode = 'inspect'
    dm.handle_left_click(3, 6)  # auch ohne „Ansehen“: Tür in Sicht antippen erklärt sie
    assert dm._map_feedback.startswith('Tür: geschlossen')
    dm.handle_left_click(8, 4)  # außer Sicht: nichts verraten
    assert dm._map_feedback.startswith('Zuerst eine Figur')
    dm.map_setup = True
    dm.action_mode = 'look'
    assert dm.marked_look_tiles('Nara', (7, 10), True) == []  # Aufstellung: keine Kreise


def test_closed_door_hides_the_hall_from_lyra():
    """Probe-Abenteuer: Lyra steht vor der geschlossenen Tür und sieht das Bücherregal in der Halle nicht."""
    from core.game_manager import GameManager
    from utils.quick_encounter import build_quick_encounter
    gm = GameManager(lambda m: None)
    build_quick_encounter(gm)
    assert gm.move_object('Lyra', (3, 5), dm_override=True)[0]
    seen = gm.figure_view('Lyra')
    assert (3, 6) in seen and (2, 9) not in seen  # die Tür selbst ja, dahinter nichts
    assert map_look.look_tiles(gm.map_data, dm=False, seen=seen) == [(3, 6), (6, 2)]
    gm.map_data['tiles'][(3, 6)]['open'] = True
    assert (2, 9) in map_look.look_tiles(gm.map_data, dm=False, seen=gm.figure_view('Lyra'))
    assert gm.figure_view('Niemand') is None


def test_figure_knowledge_hides_secrets():
    trap = {'type': 'Floor', 'furniture': {'type': 'trap', 'is_mimic': False}}
    assert map_look.lookable(trap) and not map_look.lookable(trap, dm=False)
    assert map_look.describe(trap, dm=False) == 'Freies Feld.'
    table = {'type': 'Floor', 'furniture': {'type': 'Table', 'contents': {'items': [], 'coins': {'GM': 1}}}}
    assert map_look.usable(table) and not map_look.usable(table, dm=False)
    assert map_look.describe(table, dm=False) == 'Tisch.'
    assert map_look.describe_figure('Brann', {'side': 'player', 'hp': 5, 'max_hp': 12}) == 'Brann (Held): 5/12 TP.'
    assert map_look.describe_figure('Ork', {'side': 'enemy', 'hp': 4, 'max_hp': 15, 'conditions': ['Vergiftet']}) == (
        'Ork (Gegner): schwer verletzt, Vergiftet.')
    assert map_look.describe_figure('Goblin #2', None) == 'Goblin #2 (Gegner).'


def test_player_use_marks_and_german_descriptions():
    from ui.player_map_screen import PlayerMapScreen
    screen = object.__new__(PlayerMapScreen)
    screen.map_data, _starts = demo_map()
    screen.map_data['tiles'][(8, 4)]['furniture'].pop('is_mimic')  # so kommt die Karte beim Spieler an
    screen._fog = None
    screen.is_my_turn = True
    screen.action_mode = 'interact'
    assert screen.use_targets((8, 5)) == [(8, 4), (8, 6)]
    screen._fog = {'visible': {(8, 4)}, 'explored': set()}
    assert screen.use_targets((8, 5)) == [(8, 4)]
    screen.action_mode = 'move'
    assert screen.use_targets((8, 5)) == []
    screen.action_mode, screen.is_my_turn, screen._pending, screen._feedback = 'inspect', False, False, ''
    screen.update_ui = lambda: None
    screen.on_tile_click(9, 12)
    assert screen._feedback.startswith('Truhe: kann durchsucht werden')  # früher: „Chest“

