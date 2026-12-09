"""2D-Spielsitzung: Runden, Gegner-KI, Wegfindung, Probe-Abenteuer, Figurendaten und Pixel-Sprites."""
import copy

import pytest

from core.character import Character
from core.enemy import Enemy
from core.game_manager import GameManager
from tests.test_live_play import game, screen
from utils.formats import decode_map, decode_session, encode_map, encode_session
from utils.map_actions import chebyshev, distance_field, find_path, furniture_label


def corridor(rows=3, cols=8):
    tiles = {(r, c): {'type': 'Floor', 'object': None, 'furniture': None} for r in range(rows) for c in range(cols)}
    return {'rows': rows, 'cols': cols, 'tiles': tiles}


def duel(enemy_speed=30, hero_hp=20, distance=5):
    gm = GameManager(lambda m: None)
    hero = Character('Held', 'Mensch', 'Kämpfer')
    hero.initialize_character()
    hero.hit_points = hero.max_hit_points = hero_hp
    gm.offline_players = [hero]
    goblin = Enemy('Goblin #1', 7, 15, [{'name': 'Krummsäbel', 'to_hit': 4, 'damage': '1d6+2'}], speed=enemy_speed)
    gm.enemies = [goblin]
    gm.map_data = corridor()
    gm.map_data['tiles'][(1, 0)]['object'] = hero.name
    gm.map_data['tiles'][(1, distance)]['object'] = goblin.name
    gm.initiative_order = [(20, goblin.name), (5, hero.name)]
    gm.current_turn_index = 0
    gm.round_number = 1
    gm.start_next_turn()
    return gm, hero, goblin


# -- Runden und Bewegung --------------------------------------------------------
def test_round_counter_advances_when_initiative_wraps():
    gm, player = game()
    gm.roll_initiative_for_all(players=[player])
    assert gm.round_number == 1
    for _ in range(len(gm.initiative_order)):
        gm.end_turn()
    assert gm.round_number == 2
    snap = gm.capture_snapshot()
    gm.end_turn()
    gm.restore_snapshot(snap)
    assert gm.round_number == 2


def test_round_number_survives_session_save_and_load():
    gm, player = game()
    gm.round_number = 4
    s, _ = screen(gm, player)
    s.session_metadata = {}
    from types import SimpleNamespace
    s.ids = SimpleNamespace(log_output=SimpleNamespace(text=''))
    saved = decode_session(encode_session(s.session_snapshot()))
    assert saved['round_number'] == 4
    restored = GameManager(lambda m: None)
    restored.apply_session(saved)
    assert restored.round_number == 4
    legacy = dict(saved)
    legacy.pop('round_number')
    restored.apply_session(legacy)
    assert restored.round_number == (1 if legacy['current_turn_index'] >= 0 else 0)


def test_enemy_speed_in_feet_is_converted_to_tiles():
    assert GameManager.movement_tiles(Enemy('Goblin', 7, 15, [], speed=30)) == 6
    assert GameManager.movement_tiles(Enemy('Zombie', 22, 8, [], speed=20)) == 4
    assert GameManager.movement_tiles(Enemy('Alt', 7, 15, [], speed=6)) == 6
    hero = Character('Zwergin', 'Zwerg (Hügelzwerg)', 'Kämpfer')
    hero.speed = 5
    assert GameManager.movement_tiles(hero) == 5
    gm, _, goblin = duel(enemy_speed=30)
    assert gm.turn_action_state['movement_left'] == 6


def test_enemy_keeps_maximum_hit_points():
    enemy = Enemy('Ork', 15, 13, [])
    enemy.hp = 4
    restored = Enemy.from_dict(enemy.to_dict())
    assert (restored.hp, restored.max_hp) == (4, 15)
    assert Enemy.from_dict({'name': 'Alt', 'hp': 9}).max_hp == 9


# -- Wegfindung ----------------------------------------------------------------
def test_find_path_walks_around_walls_and_figures():
    md = corridor(3, 5)
    for r in (0, 1):
        md['tiles'][(r, 2)]['type'] = 'Wall'
    md['tiles'][(2, 1)]['object'] = 'Fremd'
    path = find_path(md, (0, 0), (0, 4))
    assert path == []  # Wand und Figur versperren jeden Weg
    md['tiles'][(2, 1)]['object'] = None
    path = find_path(md, (0, 0), (0, 4))
    assert path[0] == (0, 0) and path[-1] == (0, 4)
    assert all(md['tiles'][p]['type'] != 'Wall' for p in path)
    assert all(abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1 for a, b in zip(path, path[1:]))
    assert distance_field(md, (0, 0))[(0, 4)] == len(path) - 1
    assert chebyshev((0, 0), (2, 1)) == 2


def test_furniture_labels_are_german():
    assert furniture_label('Chest') == 'Truhe'
    assert furniture_label('Bookcase') == 'Bücherregal'
    assert furniture_label('Altar') == 'Altar'


# -- Ziele und Gegner-KI -------------------------------------------------------
def test_attack_targets_respect_weapon_range_and_sides():
    gm, hero, goblin = duel(distance=3)
    assert gm.attack_targets(goblin.name) == []
    hero.equipped_weapon = 'Kurzbogen'
    assert gm.attack_targets(hero.name) == [(1, 3)]
    hero.equipped_weapon = 'Langschwert'
    assert gm.attack_targets(hero.name) == []
    hero.hit_points = 0
    gm.map_data['tiles'][(1, 3)]['object'] = None
    gm.map_data['tiles'][(1, 1)]['object'] = goblin.name
    assert gm.attack_targets(goblin.name) == []  # kampfunfähige Helden sind kein Ziel


def test_auto_turn_moves_next_to_hero_and_attacks(monkeypatch):
    gm, hero, goblin = duel(distance=5)
    monkeypatch.setattr('core.game_manager.random.randint', lambda a, b: b)
    events = gm.auto_turn()
    kinds = [e['type'] for e in events]
    assert kinds == ['move', 'attack']
    assert events[0]['path'][0] == (1, 5) and events[0]['path'][-1] == (1, 1)
    assert gm.find_object_pos(goblin.name) == (1, 1)
    assert events[1]['result']['hit'] and hero.hit_points < 20
    assert gm.turn_action_state['attacks_left'] == 0
    assert gm.turn_action_state['movement_left'] == 2


def test_auto_turn_approaches_when_hero_out_of_reach():
    gm, hero, goblin = duel(enemy_speed=4, distance=7)
    events = gm.auto_turn()
    assert [e['type'] for e in events] == ['move']
    assert gm.find_object_pos(goblin.name) == (1, 3)
    assert hero.hit_points == 20


def test_auto_turn_without_living_hero_waits_and_ignores_characters():
    gm, hero, goblin = duel()
    hero.hit_points = 0
    before = copy.deepcopy(gm.map_data)
    events = gm.auto_turn()
    assert [e['type'] for e in events] == ['wait']
    assert gm.map_data['tiles'] == before['tiles']
    gm.current_turn_index = 1
    gm.start_next_turn()
    assert gm.auto_turn() == []  # Heldenzüge spielt die KI nie


# -- Probe-Abenteuer -----------------------------------------------------------
def test_quick_encounter_builds_playable_session():
    from utils.data_manager import initialize_data
    initialize_data()
    from utils.quick_encounter import build_quick_encounter
    gm = GameManager(lambda m: None)
    intro = build_quick_encounter(gm)
    assert intro['title'] and intro['notes']
    assert [h.name for h in gm.offline_players] == ['Brann', 'Lyra', 'Mira']
    assert all(h.hit_points > 0 and h.appearance for h in gm.offline_players)
    assert sorted(e.name for e in gm.enemies) == ['Goblin #1', 'Goblin #2', 'Goblin #3', 'Orc #1']
    for figure in gm.offline_players + gm.enemies:
        assert gm.find_object_pos(figure.name) is not None
    assert all(GameManager.movement_tiles(e) == 6 for e in gm.enemies)
    roundtrip = decode_map(encode_map(gm.map_data))

    def view(md):
        return {p: (t['type'], t['object'], t['furniture'], t.get('trigger_message')) for p, t in md['tiles'].items()}
    assert roundtrip['rows'] == gm.map_data['rows'] and view(roundtrip) == view(gm.map_data)
    assert any((t.get('furniture') or {}).get('is_mimic') for t in gm.map_data['tiles'].values())
    gm.roll_initiative_for_all()
    assert gm.round_number == 1 and len(gm.initiative_order) == 7
    session = {'offline_players': [p.to_dict() for p in gm.offline_players],
               'enemies': [e.to_dict() for e in gm.enemies], 'map_data': gm.map_data,
               'initiative_order': gm.initiative_order, 'current_turn_index': gm.current_turn_index,
               'turn_action_state': gm.turn_action_state, 'round_number': gm.round_number}
    restored = GameManager(lambda m: None)
    restored.apply_session(decode_session(encode_session(session)))
    assert restored.offline_players[0].appearance == gm.offline_players[0].appearance


def test_quick_encounter_can_be_played_to_the_end(monkeypatch):
    from utils.data_manager import initialize_data
    initialize_data()
    import random
    from utils.quick_encounter import build_quick_encounter
    random.seed(11)
    gm = GameManager(lambda m: None)
    build_quick_encounter(gm)
    gm.roll_initiative_for_all()
    for _ in range(400):
        name = gm.get_current_turn_info()['name']
        if name is None:
            break
        actor = gm.get_character_or_enemy_by_name(name)
        if isinstance(actor, Enemy):
            gm.auto_turn()
        elif actor.hit_points > 0:
            targets = gm.attack_targets(name)
            if targets:
                target = gm.map_data['tiles'][targets[0]]['object']
                gm.handle_attack(name, target)
        if gm.get_current_turn_info()['name'] is None:
            break
        if not any(c.hit_points > 0 for c in gm.all_characters()):
            break
        gm.end_turn()
    assert gm.round_number >= 2
    assert not gm.enemies or not any(c.hit_points > 0 for c in gm.all_characters()) or gm.round_number > 2


# -- Figurendaten für die Anzeige ----------------------------------------------
def test_figure_infos_hide_enemy_values_from_players():
    gm, player = game()
    s, _ = screen(gm, player)
    gm.enemies[0].hp = 10
    dm_view = s.figure_infos()
    public = s.figure_infos(public=True)
    assert dm_view['Goblin #1']['hp'] == 10 and dm_view['Goblin #1']['max_hp'] == 30
    assert 'hp' not in public['Goblin #1'] and 'ac' not in public['Goblin #1']
    assert 'ratio' not in public['Goblin #1'], 'Lebenspunkte sieht nur die Spielleitung'
    assert public[player.name]['side'] == 'player' and public[player.name]['look']
    assert not {'hp', 'max_hp'} & set(public[player.name]), 'auch die der Helden'
    assert public['Goblin #1']['hits'] == 0
    gm.enemies[0].hp = 4
    assert s.figure_infos(public=True)['Goblin #1']['hits'] == 1, 'Spieler sehen nur, dass getroffen wurde'
    public = s.figure_infos(public=True)
    s.broadcast_game_state()
    kind, state = s.network_manager.broadcast_message.call_args[0]
    assert kind == 'GAME_STATE_UPDATE' and state['figures'] == public and state['round'] == gm.round_number


def test_player_screen_cleans_untrusted_figure_data():
    from ui.player_map_screen import PlayerMapScreen
    clean = PlayerMapScreen._clean_figures({
        'Held': {'side': 'player', 'hp': 5, 'max_hp': 9, 'look': {'skin': 1, 'bad': [1]}, 'race': 'Elf', 'x': 1},
        'Goblin #1': {'side': 'boss', 'ratio': 7, 'hp': True},
        3: {'side': 'enemy'},
        'Fehler': 'kein dict',
    })
    assert clean['Held'] == {'side': 'player', 'hp': 5, 'max_hp': 9, 'race': 'Elf', 'look': {'skin': 1},
                             'down': False}
    assert clean['Goblin #1'] == {'side': 'neutral', 'ratio': 1.0, 'down': False}
    assert set(clean) == {'Held', 'Goblin #1'}


# -- Pixel-Sprites und Design-Einstellungen ------------------------------------
@pytest.mark.parametrize('race', ['Mensch', 'Elf (Hochelf)', 'Zwerg (Hügelzwerg)', 'Halbork', 'Tiefling',
                                  'Drachenblütiger', 'Gnom (Felsengnom)', 'Halbling (Leichtfuß-Halbling)', ''])
def test_every_race_renders_a_full_sprite(race):
    from core import appearance
    look = appearance.default_appearance(race, 'seed')
    assert appearance.normalize(look, race) == look
    image = appearance.render(look, race)
    assert image.size == (appearance.PORTRAIT, appearance.PORTRAIT)
    assert sum(image.getchannel('A').histogram()[1:]) > 20000
    assert len(appearance.to_rgba_bytes(image)) == appearance.PORTRAIT * appearance.PORTRAIT * 4
    rows = appearance.sprite_rows(look, race)  # das kleine Sprite gibt es weiterhin
    assert len(rows) == appearance.SIZE and all(len(r) == appearance.SIZE for r in rows)
    assert len(appearance.to_rgba_bytes(rows)) == appearance.SIZE * appearance.SIZE * 4


def test_appearance_is_deterministic_and_lenient():
    from core import appearance
    assert appearance.default_appearance('Elf', 'abc') == appearance.default_appearance('Elf', 'abc')
    broken = appearance.normalize({'hair_style': 'gibt es nicht', 'skin': 99, 'eyes': None}, 'Mensch', 'x')
    assert broken['hair_style'] in appearance.OPTIONS['hair_style']
    assert 0 <= broken['skin'] <= 31  # Index bleibt bei Rassenwechsel erhalten, render() rechnet modulo
    for name in ('Goblin #2', 'Skeleton', 'Wolf', 'Giant Spider', 'Dragon Wyrmling', 'Mimic #1', 'Banditenchef'):
        rows = appearance.enemy_sprite(name)
        assert len(rows) == appearance.SIZE
        size = appearance.image_size(appearance.enemy_image(name))
        assert size == (appearance.PORTRAIT if name in ('Goblin #2', 'Banditenchef') else appearance.SIZE), name


def test_theme_settings_are_validated():
    from utils.helpers import validated_settings
    defaults = {'ui_theme': 'nachtblau', 'ui_accent_enabled': False, 'custom_ui_accent_color': [0.5, 0.5, 1, 1],
                'ui_corner_radius': 12}
    good = validated_settings(defaults, {'ui_theme': 'smaragd', 'ui_accent_enabled': True,
                                         'custom_ui_accent_color': [1, 0, 0, 1], 'ui_corner_radius': 20.7})
    assert good == {'ui_theme': 'smaragd', 'ui_accent_enabled': True, 'custom_ui_accent_color': [1, 0, 0, 1],
                    'ui_corner_radius': 20}
    bad = validated_settings(defaults, {'ui_corner_radius': 99, 'custom_ui_accent_color': [2, 0, 0, 1],
                                        'ui_accent_enabled': 'ja'})
    assert bad == defaults
