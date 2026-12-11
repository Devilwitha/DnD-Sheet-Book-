"""Aufstellung vor dem Spiel (DM) und einfacher Karteneditor."""
from types import SimpleNamespace
from unittest.mock import MagicMock

from core.character import Character
from utils.formats import decode_map
from tests.test_live_play import game, screen


# -- Aufstellung ------------------------------------------------------------------------------------------
def setup_screen(md=None):
    gm, player = game()
    gm.initiative_order, gm.current_turn_index = [], -1
    borin = Character('Borin', 'Zwerg', 'Kleriker')
    borin.initialize_character()
    gm.offline_players = [borin]
    if md is not None:
        gm.map_data = md
    dm, addr = screen(gm, player)
    dm.map_setup = False
    dm.dm_selected_attacker = None
    dm.action_mode = 'inspect'
    dm._selector_updating = False
    dm.feed = MagicMock()
    return dm, addr, gm


def broadcasts(dm, kind):
    return [c.args[1] for c in dm.network_manager.broadcast_message.call_args_list if c.args[0] == kind]


def test_setup_hides_map_and_enemies_from_players_until_release():
    dm, _addr, gm = setup_screen()
    assert dm.begin_map_setup()
    assert dm.in_map_setup() and dm.dm_selected_attacker == 'Borin' and dm.action_mode == 'place'
    dm.broadcast_map_data()
    dm.broadcast_game_state()
    hidden = decode_map(broadcasts(dm, 'MAP_DATA')[-1])
    assert hidden['tiles'] == {} and (hidden['rows'], hidden['cols']) == (3, 4)
    state = broadcasts(dm, 'GAME_STATE_UPDATE')[-1]
    assert state['map_setup'] is True and 'Goblin #1' not in state['figures']

    dm.handle_left_click(2, 3)  # Borin aufstellen
    assert gm.find_object_pos('Borin') == (2, 3) and dm.action_mode == 'inspect'
    assert 'Karte freigeben' in dm._map_feedback
    assert dm.release_map() is None and not dm.in_map_setup()
    shown = decode_map(broadcasts(dm, 'MAP_DATA')[-1])
    assert shown['tiles'] and broadcasts(dm, 'GAME_STATE_UPDATE')[-1]['map_setup'] is False
    assert 'Goblin #1' in broadcasts(dm, 'GAME_STATE_UPDATE')[-1]['figures']  # in Sicht der Helden


def test_setup_places_heroes_one_after_another_and_reselects_without_moving_rules():
    dm, _addr, gm = setup_screen()
    gm.map_data['tiles'][(0, 0)]['object'] = None  # Nara steht noch nicht
    dm.begin_map_setup()
    assert dm.dm_selected_attacker == 'Nara'
    dm.handle_left_click(2, 0)
    assert gm.find_object_pos('Nara') == (2, 0)
    assert dm.dm_selected_attacker == 'Borin' and dm.action_mode == 'place'
    assert 'Jetzt Borin' in dm._map_feedback
    dm.handle_left_click(2, 1)
    dm.select_map_actor('Nara')
    assert dm.action_mode == 'place'  # umstellen, nicht laufen (keine Türen, Fallen oder Wege)
    dm.handle_left_click(1, 3)
    assert gm.find_object_pos('Nara') == (1, 3)


def test_players_cannot_act_during_setup_and_get_an_answer_for_their_request():
    dm, addr, gm = setup_screen()
    dm.begin_map_setup()
    request_id = 'a' * 32
    dm._handle_network_item((addr, {'type': 'MOVE_OBJECT',
                                    'payload': {'name': 'Nara', 'to_pos': [1, 1], 'request_id': request_id}}))
    kind, reply = dm.network_manager.send_message.call_args.args[1:]
    assert kind == 'ERROR' and reply['request_id'] == request_id and 'stellt gerade' in reply['message']
    assert gm.find_object_pos('Nara') == (0, 0)


def test_release_with_missing_hero_asks_first_and_initiative_waits_for_release():
    dm, _addr, gm = setup_screen()
    dm.begin_map_setup()
    assert dm.release_map() is not None  # Rückfrage: Borin steht noch nicht
    assert dm.in_map_setup()
    assert dm.roll_initiative_for_all() is not None
    assert dm.in_map_setup() and gm.initiative_order == []
    dm.release_map(confirmed=True)
    assert not dm.in_map_setup()


def test_release_forgets_what_heroes_saw_while_being_moved_around():
    md = {'rows': 3, 'cols': 9, 'tiles': {(r, c): {'type': 'Wall' if c == 4 else 'Floor', 'object': None}
                                          for r in range(3) for c in range(9)}}
    md['tiles'][(1, 1)]['object'] = 'Nara'
    dm, _addr, gm = setup_screen(md)
    gm.enemies = []
    dm.begin_map_setup()
    dm.select_map_actor('Nara')
    dm.handle_left_click(1, 7)  # kurz in den rechten Raum
    gm.party_visible()          # die Ansicht der Spielleitung merkt sich Sicht
    assert any(c > 4 for _r, c in gm.explored())
    dm.select_map_actor('Nara')
    dm.handle_left_click(1, 1)
    dm.release_map(confirmed=True)
    assert gm.explored() and all(c <= 4 for _r, c in gm.explored())
    shown = decode_map(broadcasts(dm, 'MAP_DATA')[-1])
    assert shown['tiles'] and all(c <= 4 for _r, c in shown['tiles'])


def test_setup_needs_a_map_and_only_new_maps_from_the_editor_start_it():
    dm, _addr, gm = setup_screen()
    current = gm.map_data
    gm.map_data = {'rows': 2, 'cols': 2, 'tiles': {}}
    assert not dm.begin_map_setup() and not dm.in_map_setup()
    gm.map_data = current
    dm.app = SimpleNamespace(game_manager=None, change_screen=MagicMock())
    dm.manager = MagicMock()
    dm._editor_callback(None, map_data=gm.map_data)  # „Aktuelle Karte bearbeiten“
    assert dm._setup_after_edit is False
    dm._editor_callback(None, map_data={'rows': 2, 'cols': 2, 'tiles': {}})  # neue oder andere Karte
    assert dm._setup_after_edit is True


def test_player_screen_shows_setup_and_blocks_own_turn_until_release():
    from ui.player_map_screen import PlayerMapScreen
    pm = object.__new__(PlayerMapScreen)
    pm.app = SimpleNamespace(character=SimpleNamespace(name='Nara', hit_points=10, max_hit_points=10,
                                                       armor_class=12, equipped_weapon=''))
    pm.figures, pm.initiative, pm.round_number = {}, [], 0
    pm._pending, pm._feedback, pm.action_mode = False, 'Die Spielleitung stellt gerade die Helden auf.', 'move'
    pm.map_setup = False
    pm.update_ui = MagicMock()
    pm._show_changes = MagicMock()
    pm.update_game_state({'map_setup': True, 'current_turn': 'Nara', 'figures': {}, 'initiative': []})
    assert pm.map_setup and not pm.is_my_turn and pm.action_mode == 'inspect'
    pm.update_game_state({'map_setup': False, 'current_turn': 'Nara', 'figures': {}, 'initiative': []})
    assert not pm.map_setup and pm.is_my_turn and pm._feedback == ''


# -- Einfacher Karteneditor ---------------------------------------------------------------------------------
class Ids(dict):
    """Wie Kivys ids: Zugriff als Schlüssel und als Attribut."""
    def __getattr__(self, key):
        try:
            return self[key]
        except KeyError:
            raise AttributeError(key) from None


def simple_editor(tool='template'):
    from ui.map_editor_screen import MapEditorScreen
    from utils.map_document import Atlas
    from utils.map_playability import new_battle_map
    ed = object.__new__(MapEditorScreen)
    ed.purpose = 'preparation'
    ed.atlas = Atlas(new_battle_map(6, 6), name='Kampf', level='interior')
    ed.map_data = ed.atlas.map
    ed._preparation_party = {'offline_players': [{'name': 'Held'}]}
    ed.ids = Ids({'enemy_spinner': SimpleNamespace(text='None'),
                  'tile_type_spinner': SimpleNamespace(text='Boden', values=['Boden', 'Wand'])})
    ed.tool, ed.item_kind_key = tool, 'chest'
    ed.simple_active, ed.simple_mode = True, True
    return ed


def test_simple_tools_map_onto_the_editor_tools():
    from ui.map_editor_placement import ERASE
    ed = simple_editor()
    assert ed.simple_key() == 'rooms' and ed.current_tool_title() == 'Räume'
    ed.tool = 'items'
    for kind, key in (('start', 'start'), (ERASE, 'erase'), ('chest', 'items')):
        ed.item_kind_key = kind
        assert ed.simple_key() == key
    ed.tool = 'tile'
    assert ed.simple_key() == 'ground'  # Boden malen (Boden & Gelände)
    ed.ids['tile_type_spinner'].text = 'Wand'
    assert ed.simple_key() == 'walls'
    ed.ids['enemy_spinner'].text = 'Goblin'
    assert ed.simple_key() == 'enemies' and ed.current_tool_title() == 'Gegner'
    ed.tool = 'hand'
    assert ed.simple_key() == 'move'
    ed.tool = 'brush'
    assert ed.simple_key() is None and ed.current_tool_title() == 'Pinsel'
    ed.simple_active = False
    ed.tool = 'template'
    assert ed.current_tool_title() == 'Vorlagen'


def test_mobile_menu_only_acts_on_a_real_choice_and_switches_views():
    from ui.map_editor_simple import LESS, MORE
    from utils.helpers import load_settings
    ed = simple_editor()
    ed.simple_action = MagicMock()
    assert ed.choose_simple_title('Räume') and not ed.simple_action.called  # Titel nur nachgezogen
    assert ed.choose_simple_title('Gegner')
    ed.simple_action.assert_called_once_with('enemies')
    assert not ed.choose_simple_title('Pinsel')  # gehört zur vollen Ansicht
    assert ed.choose_simple_title(MORE)
    assert not ed.simple_active and LESS in ed.tool_labels
    assert load_settings().get('editor_simple', True) is True, 'die Profi-Ansicht wird nicht gespeichert'
    assert not ed.choose_simple_title('Räume')
    assert ed.choose_simple_title(LESS)
    assert ed.simple_active
    ed.set_simple_mode(False)
    ed.load_simple_preference()  # nächstes Öffnen
    assert ed.simple_mode is True, 'der Editor startet immer in der einfachen Ansicht'


def test_simple_view_hides_layers_and_shows_only_what_the_tool_needs():
    ed = simple_editor('tile')
    ed._layer_block, ed._tool_heading = ['Ebene', 'Sichtbar'], 'Kopf'
    ed._tile_parts = {'walls': ['Typ', 'Form'], 'ground': ['Material', 'Form'], 'enemies': ['Gegnerwahl']}
    shown = ed.filter_inspector(['Kopf', 'Hinweis', 'Typ', 'Form', 'Material', 'Spieler', 'Ebene', 'Sichtbar'])
    assert shown[0] == 'Kopf' and shown[2:] == ['Material', 'Form']  # Boden & Gelände
    ed.ids['tile_type_spinner'].text = 'Wand'
    shown = ed.filter_inspector(['Kopf', 'Hinweis', 'Typ', 'Form', 'Material', 'Spieler', 'Ebene', 'Sichtbar'])
    assert shown[0] == 'Kopf' and shown[2:] == ['Typ', 'Form']
    ed.tool = 'template'
    assert ed.filter_inspector(['Kopf', 'Vorlage', 'Ebene']) == ['Kopf', 'Vorlage']
    ed.simple_active = False
    assert ed.filter_inspector(['Kopf', 'Ebene']) == ['Kopf', 'Ebene']


def test_erase_removes_items_and_enemies_but_keeps_heroes():
    from ui.map_editor_placement import ERASE
    ed = simple_editor('items')
    ed.item_kind_key = ERASE
    tiles = ed.map_data['tiles']
    tiles[(1, 1)]['object'] = 'Goblin #1'
    tiles[(1, 2)]['object'] = 'Held'
    tiles[(1, 3)]['furniture'] = {'type': 'start', 'is_mimic': False}
    ed._m = lambda: ed.map_data
    assert ed._put_item((1, 1)) and tiles[(1, 1)]['object'] is None
    assert not ed._put_item((1, 2)) and tiles[(1, 2)]['object'] == 'Held'
    assert ed._put_item((1, 3)) and tiles[(1, 3)]['furniture'] is None


def test_chosen_enemy_stays_selected_for_more_taps(monkeypatch):
    from ui.map_editor_drawing import DrawingTools
    ed = simple_editor('tile')
    ed.ids['enemy_spinner'].text = 'Goblin'
    placed = []

    def legacy_tile_down(self, x, y):
        placed.append((x, y))
        self.ids['enemy_spinner'].text = 'None'  # alter Ablauf: nach einem Gegner zurück auf „None“
        return True
    monkeypatch.setattr(DrawingTools, '_tile_down', legacy_tile_down)
    ed._on_tool_changed = MagicMock()
    ed._tile_down(1, 1)
    ed._tile_down(2, 1)
    assert placed == [(1, 1), (2, 1)] and ed.ids['enemy_spinner'].text == 'Goblin'
    ed.simple_active = False
    ed._tile_down(3, 1)
    assert ed.ids['enemy_spinner'].text == 'None'  # volle Ansicht: wie bisher


# -- Mitspieler platzieren, nicht nur eigene Charaktere -------------------------------------------------------
def test_preparation_editor_offers_co_players_from_the_planned_evening():
    from ui.map_editor_screen import MapEditorScreen
    ed = object.__new__(MapEditorScreen)
    ed._editing, ed.atlas, ed._library_last_id = False, None, None
    ed._undo, ed._redo = [], []
    ed.app = SimpleNamespace(edited_map_data=None)
    md = {'rows': 2, 'cols': 2, 'tiles': {}, 'offline_players': [{'name': 'Borin'}]}
    party = {'offline_players': [{'name': 'Borin'}], 'online_players': [{'name': 'Kira'}, {'name': 'Lio'}]}
    assert ed.begin_edit('preparation', md, party=party)
    assert sorted(ed.party_names()) == ['Borin', 'Kira', 'Lio']
    assert ed.begin_edit('library', md, party=party) and ed.party_names() == []


def tile_editor():
    ed = simple_editor('tile')
    ids = ed.ids
    ids.update({'player_spinner': SimpleNamespace(text='None', values=['None', 'Borin', 'Kira'], disabled=False),
                'furniture_spinner': SimpleNamespace(text='None'), 'mimic_checkbox': SimpleNamespace(active=False)})
    ids['tile_type_spinner'].text = 'Wand'
    ed.status = ''
    ed.update_grid_visuals = MagicMock()
    return ed


def test_editor_moves_a_hero_that_already_stands_instead_of_refusing():
    ed = tile_editor()
    hit = SimpleNamespace(collide_point=lambda *_: True)
    touch = SimpleNamespace(pos=(0, 0), button='left')
    tiles = ed.map_data['tiles']
    for pos in ((1, 1), (2, 2)):
        ed.ids['player_spinner'].text = 'Kira'
        ed.on_tile_touch_down(pos[0], pos[1], hit, touch)
    assert tiles[(2, 2)]['object'] == 'Kira' and tiles[(1, 1)]['object'] is None
    tiles[(3, 3)]['type'] = 'Wall'
    ed.ids['player_spinner'].text = 'Kira'
    ed.on_tile_touch_down(3, 3, hit, touch)
    assert tiles[(2, 2)]['object'] == 'Kira' and 'freies Feld' in ed.status


def test_simple_heroes_tool_places_one_hero_after_another(monkeypatch):
    from ui.map_editor_drawing import DrawingTools
    ed = tile_editor()
    ed.choose_placement = lambda key, value: setattr(ed, 'tool', 'tile')
    ed._on_tool_changed = MagicMock()
    ed.simple_action('heroes')
    assert ed.ids['player_spinner'].text == 'Borin' and ed.simple_key() == 'heroes'

    def legacy_tile_down(self, x, y):
        name = self.ids['player_spinner'].text
        self.ids['player_spinner'].text = 'None'
        self.map_data['tiles'][(int(y), int(x))]['object'] = name
        return True
    monkeypatch.setattr(DrawingTools, '_tile_down', legacy_tile_down)
    ed._tile_down(1, 1)
    assert ed.ids['player_spinner'].text == 'Kira' and 'Jetzt Kira' in ed.status
    ed._tile_down(2, 1)
    assert ed.ids['player_spinner'].text == 'Kira' and 'Alle Helden' in ed.status  # zum Umstellen gewählt
    ed.ids['player_spinner'].values, ed.ids['player_spinner'].text = ['None'], 'None'
    ed.tool = 'template'
    ed.simple_action('heroes')
    assert ed.tool == 'template' and 'keine Helden' in ed.status


def test_joining_co_player_is_offered_for_placement():
    dm, _addr, gm = setup_screen()
    kira = Character('Kira', 'Mensch', 'Kämpfer')
    kira.initialize_character()
    gm.online_players['Kira'] = kira
    assert dm.offer_placement('Kira')
    assert dm.dm_selected_attacker == 'Kira' and dm.action_mode == 'place'
    dm.handle_left_click(2, 2)
    assert gm.find_object_pos('Kira') == (2, 2) and dm.action_mode == 'inspect'
    assert not dm.offer_placement('Kira')  # steht schon

    dm2, _addr2, gm2 = setup_screen()
    gm2.map_data['tiles'][(2, 3)]['furniture'] = {'type': 'start', 'is_mimic': False}
    gm2.map_data['tiles'][(2, 1)]['furniture'] = {'type': 'start', 'is_mimic': False}
    gm2.place_party_on_starts()  # wie beim Laden der Karte: Borin kommt auf ein Startfeld
    dm2.begin_map_setup()
    gm2.online_players['Kira'] = kira  # Mitspieler tritt während der Aufstellung bei
    assert dm2.offer_placement('Kira')
    assert {gm2.find_object_pos('Borin'), gm2.find_object_pos('Kira')} == {(2, 1), (2, 3)}
