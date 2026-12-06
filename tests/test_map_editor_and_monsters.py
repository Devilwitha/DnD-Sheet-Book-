"""Karteneditor-Vorlagen und Gegenstände, Fallen, Kampagnenwelt, Monsterliste (SRD 5.1) und Gegner-Sprites."""
import json
import random
from pathlib import Path

import pytest

from core.character import Character
from core.enemy import Enemy, enemy_from_data
from core.game_manager import GameManager
from utils.enemy_catalog import (ALL_TYPES, ATTACK_LABELS, TYPE_LABELS, attack_label, cr_value, describe,
                                 numbered_name, search, type_options)
from utils.map_templates import (CHARS, ITEMS, TEMPLATES, apply_template, item_blocks, item_hidden, item_key,
                                 item_label, palette, rotate_rows, template_cells, template_size, tile_blocks)

ROOT = Path(__file__).resolve().parents[1]
NO_ATTACK = {'Frog', 'Rug of Smothering', 'Sea Horse', 'Shrieker', 'Vampire, Mist Form'}
ENEMIES = json.loads((ROOT / 'utils/data/json_data/enemies.json').read_text(encoding='utf-8'))


def floor_map(rows=20, cols=24):
    tiles = {(r, c): {'type': 'Floor', 'object': None, 'furniture': None} for r in range(rows) for c in range(cols)}
    return {'rows': rows, 'cols': cols, 'tiles': tiles}


# -- Raumvorlagen ---------------------------------------------------------------
@pytest.mark.parametrize('tpl', TEMPLATES, ids=lambda t: t['key'])
def test_templates_are_well_formed(tpl):
    rows = tpl['rows']
    assert len({len(r) for r in rows}) == 1, 'alle Zeilen gleich breit'
    allowed = set(CHARS) | set('#.+! ') | set(tpl.get('enemies', {}))
    assert ('!' in ''.join(rows)) == bool(tpl.get('trigger')), 'Auslöser nur mit Meldung'
    assert set(''.join(rows)) <= allowed
    for ch in tpl.get('enemies', {}):
        assert ch in ''.join(rows)
    for name in tpl.get('enemies', {}).values():
        assert name in ENEMIES
    assert tpl['label'] and tpl['description'] and tpl['group']


def test_rotation_turns_template_and_four_turns_are_identity():
    rows = TEMPLATES[0]['rows']
    assert rotate_rows(rows, 4) == list(rows)
    key = 'corridor'
    height, width = template_size(key)
    assert template_size(key, 1) == (width, height)
    assert len(template_cells(key, 1)) == len(template_cells(key))


def test_apply_template_builds_room_numbers_enemies_and_keeps_figures():
    md = floor_map()
    md['tiles'][(10, 12)]['object'] = 'Held'
    first = apply_template(md, 'goblin_lair', (10, 12))
    second = apply_template(md, 'goblin_lair', (10, 12))
    assert first['changed'] > 20 and not first['clipped']
    assert md['tiles'][(10, 12)]['object'] == 'Held'
    assert not tile_blocks(md['tiles'][(10, 12)]) or md['tiles'][(10, 12)]['object']
    names = [t['object'] for t in md['tiles'].values() if t.get('object') and t['object'] != 'Held']
    assert len(names) == len(set(names)), 'jede Figur einmalig benannt'
    assert {n.split(' #')[0] for n in names} <= {'Goblin', 'Bugbear'}
    assert second['enemies'] == [] or all(n not in first['enemies'] for n in second['enemies'])
    assert any(t['type'] == 'Wall' for t in md['tiles'].values())


def test_apply_template_clips_at_map_edge_and_validates_enemies():
    md = floor_map(8, 8)
    result = apply_template(md, 'crypt', (0, 0), valid_enemy=lambda name: False)
    assert result['clipped'] and result['enemies'] == []
    assert not any(t.get('object') for t in md['tiles'].values())
    with pytest.raises(ValueError):
        apply_template({}, 'crypt', (0, 0))


def test_treasury_contains_mimic_chest_and_hidden_trap():
    md = floor_map()
    apply_template(md, 'treasury', (10, 12))
    furniture = [t['furniture'] for t in md['tiles'].values() if t.get('furniture')]
    assert any(f['type'] == 'chest' and f['is_mimic'] for f in furniture)
    assert any(f['type'] == 'trap' for f in furniture)


# -- Gegenstände -----------------------------------------------------------------
def test_item_lookup_accepts_german_and_legacy_names():
    assert item_key('Truhe') == 'chest'
    assert item_key('Chest') == 'chest'
    assert item_key(item_label('weapon_rack')) == 'weapon_rack'
    assert item_label('bookcase') and item_label('trap')
    assert len(ITEMS) >= 25
    assert all(key in dict(palette()) for key, *_ in ITEMS)
    assert palette('Natur') and all(key in dict(palette()) for key, _l in palette('Natur'))


def test_passability_of_items_and_tiles():
    assert item_blocks('chest') and item_blocks('unbekanntes Ding')
    assert not item_blocks('rug') and not item_blocks('trap') and not item_blocks('stairs')
    assert item_hidden('trap') and not item_hidden('chest')
    assert tile_blocks({'type': 'Wall'})
    assert tile_blocks({'type': 'Floor', 'object': 'Goblin #1'})
    assert tile_blocks({'type': 'Floor', 'furniture': {'type': 'Table'}})
    assert not tile_blocks({'type': 'Floor', 'furniture': {'type': 'rug'}})
    assert not tile_blocks({'type': 'Door', 'furniture': None})


def trap_game(enemy_hp=30):
    gm = GameManager(lambda m: None)
    hero = Character('Held', 'Mensch', 'Kämpfer')
    hero.initialize_character()
    gm.offline_players = [hero]
    goblin = Enemy('Goblin #1', enemy_hp, 15, [{'name': 'Scimitar', 'to_hit': 4, 'damage': '1d6+2'}], speed=6)
    gm.enemies = [goblin]
    gm.map_data = floor_map(3, 8)
    gm.map_data['tiles'][(1, 0)]['object'] = hero.name
    gm.map_data['tiles'][(1, 5)]['object'] = goblin.name
    gm.map_data['tiles'][(1, 4)]['furniture'] = {'type': 'trap', 'is_mimic': False}
    gm.initiative_order = [(20, goblin.name), (5, hero.name)]
    gm.current_turn_index = 0
    gm.round_number = 1
    gm.start_next_turn()
    return gm, hero, goblin


def test_stepping_on_hidden_trap_springs_it(monkeypatch):
    gm, hero, goblin = trap_game()
    monkeypatch.setattr(random, 'randint', lambda a, b: 3)
    ok, _reason = gm.move_object(goblin.name, (1, 4))
    assert ok
    assert gm.map_data['tiles'][(1, 4)]['furniture']['type'] == 'trap_sprung'
    assert goblin.hp == 30 - 6
    event = gm.trap_events[-1]
    assert event['name'] == goblin.name and event['damage'] == 6 and not event['defeated']
    # Ein zweites Betreten löst nichts mehr aus.
    gm.move_object(goblin.name, (1, 3))
    gm.move_object(goblin.name, (1, 4))
    assert goblin.hp == 24


def test_blocking_furniture_stops_movement():
    gm, hero, goblin = trap_game()
    gm.map_data['tiles'][(1, 4)]['furniture'] = {'type': 'chest', 'is_mimic': False}
    ok, _reason = gm.move_object(goblin.name, (1, 4))
    assert not ok
    assert gm.find_object_pos(goblin.name) == (1, 5)


def test_player_map_hides_traps_and_mimics():
    from tests.test_live_play import game, screen
    gm, player = game()
    s, _addr = screen(gm, player)
    tiles = gm.map_data['tiles']
    free = [p for p, t in sorted(tiles.items()) if t.get('type') == 'Floor' and not t.get('object')]
    tiles[free[0]]['furniture'] = {'type': 'trap', 'is_mimic': False}
    tiles[free[1]]['furniture'] = {'type': 'chest', 'is_mimic': True}
    s.broadcast_map_data()
    from utils.formats import decode_map
    kind, payload = s.network_manager.broadcast_message.call_args[0]
    assert kind == 'MAP_DATA'
    sent = decode_map(payload)['tiles']
    assert sent[free[0]]['furniture'] is None
    assert sent[free[1]]['furniture']['type'] == 'chest' and not sent[free[1]]['furniture'].get('is_mimic')
    assert tiles[free[0]]['furniture']['type'] == 'trap', 'DM-Karte bleibt unverändert'


# -- Kampagnenwelt -----------------------------------------------------------------
def test_campaign_world_atlas_is_stored_and_validated(tmp_path, monkeypatch):
    monkeypatch.setenv('DND_DATA_DIR', str(tmp_path))
    from utils.campaign_store import CampaignStore
    store = CampaignStore()
    cid = store.create_campaign('Nordland', '')
    assert store.world_atlas(cid) is None
    store.set_world_atlas(cid, 'a' * 32)
    assert CampaignStore().world_atlas(cid) == 'a' * 32
    store.set_world_atlas(cid, 'b' * 32)
    assert store.world_atlas(cid) == 'b' * 32
    with pytest.raises(ValueError):
        store.set_world_atlas(cid, '../böse')
    with pytest.raises(ValueError):
        store.set_world_atlas('gibt-es-nicht', 'c' * 32)


# -- Monsterliste ------------------------------------------------------------------
def test_enemy_list_contains_all_srd_monsters_with_values():
    assert len(ENEMIES) >= 335
    for name in ('Goblin', 'Adult Red Dragon', 'Lich', 'Tarrasque', 'Swarm of Rats', 'Gelatinous Cube', 'Kraken'):
        assert name in ENEMIES
    for name, data in ENEMIES.items():
        assert int(data['hp']) > 0 and int(data['ac']) > 0, name
        # Wenige SRD-Kreaturen haben keinen Angriffswurf (Frosch, Kreischer, Vampir in Nebelgestalt …).
        assert data['attacks'] or name in NO_ATTACK, name
        for attack in data['attacks']:
            assert attack['name'] and attack['damage'], name
        assert data['type'].startswith('swarm') or data['type'] in TYPE_LABELS, name
        for step in data.get('routine') or []:
            assert step in {a['name'] for a in data['attacks']}, (name, step)


def test_enemy_from_data_converts_feet_to_tiles():
    goblin = enemy_from_data('Goblin #1', ENEMIES['Goblin'])
    assert goblin.speed == ENEMIES['Goblin']['speed'] // 5 == 6
    dragon = enemy_from_data('Adult Red Dragon #1', ENEMIES['Adult Red Dragon'])
    assert dragon.speed == 14, 'Tempo ist auf 14 Felder begrenzt'
    assert dragon.hp == ENEMIES['Adult Red Dragon']['hp']


# -- Gegnerauswahl -----------------------------------------------------------------
def test_search_finds_english_names_with_german_words():
    assert 'Skeleton' in search(ENEMIES, 'skelett')[0]
    assert search(ENEMIES, 'drache rot')[0][:1] and all('Red' in n for n in search(ENEMIES, 'drache rot')[0])
    assert 'Giant Spider' in search(ENEMIES, 'spinne')[0]
    assert search(ENEMIES, 'gob')[0][0] == 'Goblin', 'Namensanfang zuerst'
    assert search(ENEMIES, 'xyzzy') == ([], 0)


def test_search_filters_by_challenge_and_type_and_limits():
    names, total = search(ENEMIES, 'hg 1/4')
    assert 'Goblin' in names and all(ENEMIES[n]['cr'] == '1/4' for n in names)
    names, total = search(ENEMIES, '', 'Untoter', sort='Herausforderung')
    assert total >= 15 and all(ENEMIES[n]['type'] == 'undead' for n in names)
    assert [cr_value(ENEMIES[n]) for n in names] == sorted(cr_value(ENEMIES[n]) for n in names)
    names, total = search(ENEMIES, '', ALL_TYPES, limit=10)
    assert len(names) == 10 and total == len(ENEMIES)
    assert type_options(ENEMIES)[0] == ALL_TYPES and 'Drache' in type_options(ENEMIES)


def test_labels_and_numbering():
    assert describe(ENEMIES['Ettin']) == 'HG 4 · Riese · Groß · 85 TP · RK 12'
    assert numbered_name('Goblin', ['Goblin #1', 'Goblin Boss #4', 'Goblin #3']) == 'Goblin #4'
    assert numbered_name('Orc #2', []) == 'Orc #1'
    attack_names = {a['name'] for d in ENEMIES.values() for a in d['attacks']}
    untranslated = {n for n in attack_names if attack_label(n) == n and n.split(' (')[0] not in ATTACK_LABELS}
    assert not untranslated
    assert attack_label('Claws (Hag Form Only)') == 'Klauen (nur in Vettelgestalt)'
    assert attack_label('Langschwert') == 'Langschwert'


def test_attack_result_names_the_attack():
    gm, hero, goblin = trap_game()
    gm.map_data['tiles'][(1, 5)]['object'] = None
    gm.map_data['tiles'][(1, 1)]['object'] = goblin.name
    result = gm.handle_attack(goblin.name, hero.name, attack_roll=30, damage_roll=3)
    assert result['attack_name'] == 'Scimitar'
    from ui.dm_main_screen import DMMainScreen
    line = DMMainScreen._attack_line(goblin.name, hero.name, result)
    assert 'mit Krummsäbel' in line and '[b]3[/b]' in line


# -- Gegner-Sprites ----------------------------------------------------------------
def test_every_monster_has_its_own_full_sprite():
    from core.appearance import enemy_sprite
    seen = {}
    for name in ENEMIES:
        rows = enemy_sprite(name)
        assert len(rows) == 32 and all(len(r) == 32 for r in rows), name
        filled = sum(1 for r in rows for px in r if px is not None)
        assert filled >= 30, name
        key = tuple(tuple(tuple(px) if px else None for px in r) for r in rows)
        assert key not in seen, f'{name} sieht aus wie {seen.get(key)}'
        seen[key] = name
    assert enemy_sprite('Goblin #3') == enemy_sprite('Goblin')
    assert enemy_sprite('Kraken #2') == enemy_sprite('kraken')


# -- Bedienung: Changelog, Kartenhinweis, Spielerzug -------------------------------
def test_changelog_is_split_into_small_labels():
    from ui.changelog_screen import CHUNK_LINES, changelog_sections
    text = (ROOT / 'changelog.txt').read_text(encoding='utf-8')
    sections = changelog_sections(text)
    assert sections[0][0].startswith((ROOT / 'version.txt').read_text(encoding='utf-8').strip())
    assert all(chunk.count('\n') < CHUNK_LINES for _title, chunks in sections for chunk in chunks)
    shown = '\n'.join(c for _t, chunks in sections for c in chunks)
    assert 'Gegnerauswahl mit Suche' in shown and '=====' not in shown
    assert changelog_sections('') == []


class _FakeParent:
    def __init__(self):
        self.children = []

    def add_widget(self, widget):
        self.children.insert(0, widget)
        widget.parent = self

    def remove_widget(self, widget):
        self.children.remove(widget)
        widget.parent = None


class _FakeBox:
    def __init__(self):
        self.parent, self.opacity, self.disabled = None, 0, True
        self.proxy_ref = self


def test_hidden_map_hint_leaves_widget_tree_so_map_gets_touches():
    """Unsichtbar, aber deaktiviert, würde der Hinweis Berührungen in der Kartenmitte schlucken."""
    from ui.dm_main_screen import DMMainScreen
    screen = object.__new__(DMMainScreen)
    parent, box = _FakeParent(), _FakeBox()
    parent.add_widget(box)
    screen._show_empty_map_hint(box, False)
    assert box not in parent.children and box.parent is None
    screen._show_empty_map_hint(box, False)
    screen._show_empty_map_hint(box, True)
    assert parent.children == [box] and box.opacity == 1 and not box.disabled


def test_player_turn_starts_in_move_mode():
    from types import SimpleNamespace
    from unittest.mock import MagicMock
    from ui.player_map_screen import PlayerMapScreen
    screen = object.__new__(PlayerMapScreen)
    screen.app = SimpleNamespace(character=SimpleNamespace(name='Nara'))
    screen.figures, screen.initiative, screen.round_number = {}, [], 1
    screen.is_my_turn, screen.action_mode = False, 'inspect'
    screen._pending, screen._feedback = False, ''
    screen.update_ui = MagicMock()
    screen.update_game_state({'current_turn': 'Goblin #1', 'turn_action_state': {}})
    assert screen.action_mode == 'inspect'
    screen._feedback = 'Zug beendet. Die nächste Figur ist am Zug.'
    screen.update_game_state({'current_turn': 'Nara', 'turn_action_state': {'movement_left': 6}})
    assert screen.action_mode == 'move'
    assert screen._feedback == '', 'die Meldung vom letzten Zug verschwindet zu Beginn des neuen Zugs'
    screen.action_mode = 'attack'
    screen.update_game_state({'current_turn': 'Nara', 'turn_action_state': {'movement_left': 6}})
    assert screen.action_mode == 'attack', 'eine bewusst gewählte Aktion bleibt im laufenden Zug'
    screen.update_game_state({'current_turn': 'Goblin #1', 'turn_action_state': {}})
    assert screen.action_mode == 'inspect'


class _Ids(dict):
    __getattr__ = dict.__getitem__


def _player_screen(hit_points):
    from types import SimpleNamespace
    from unittest.mock import MagicMock
    from ui.player_map_screen import PlayerMapScreen
    screen = object.__new__(PlayerMapScreen)
    screen.app = SimpleNamespace(character=SimpleNamespace(name='Nara', hit_points=hit_points),
                                 request_character_action=MagicMock())
    screen.ids = _Ids({k: SimpleNamespace(text='', disabled=False, background_color=None) for k in (
        'turn_status_label', 'move_button', 'attack_button', 'interact_button', 'item_button', 'end_turn_button',
        'action_hint')})
    screen.map_data = {'rows': 1, 'cols': 2, 'tiles': {(0, 0): {'type': 'Floor', 'object': 'Nara'},
                                                       (0, 1): {'type': 'Floor', 'object': None}}}
    screen.figures = {'Nara': {'side': 'player', 'hp': hit_points, 'down': hit_points <= 0}}
    screen.current_turn_name, screen.is_my_turn = 'Nara', True
    screen.turn_action_state = {'movement_left': 0, 'attacks_left': 0}
    screen.action_mode, screen._pending, screen._feedback = 'inspect', False, ''
    return screen


def test_knocked_out_player_gets_death_save_button_only():
    screen = _player_screen(0)
    assert screen.is_down()
    screen.update_turn_status_ui()
    ids = screen.ids
    assert 'K.O.' in ids.turn_status_label.text and ids.item_button.text == 'Todesrettungswurf'
    assert ids.move_button.disabled and ids.attack_button.disabled and ids.interact_button.disabled
    assert not ids.item_button.disabled and not ids.end_turn_button.disabled
    screen.choose_item_action()
    screen.app.request_character_action.assert_called_once_with('death_save')
    screen.turn_action_state['death_save_done'] = True
    screen.update_turn_status_ui()
    assert ids.item_button.disabled and 'Zug beenden' in ids.turn_status_label.text


def test_conscious_player_keeps_item_button():
    screen = _player_screen(7)
    screen.turn_action_state = {'movement_left': 6, 'attacks_left': 1}
    screen.update_turn_status_ui()
    assert not screen.is_down() and screen.ids.item_button.text == 'Gegenstand'
    assert not screen.ids.move_button.disabled and not screen.ids.attack_button.disabled
