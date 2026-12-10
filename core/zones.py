"""Zauberflächen auf der Karte (Tödliche Wolke, Geisterwächter, Mondstrahl …): reine Daten, ohne Kivy.

``map_data['zones']`` ist eine Liste von Einträgen
  {'id': 3, 'spell': 'Tödliche Wolke', 'by': 'Lyra', 'center': [r, c], 'tiles': [[r, c], …], 'rounds': 100,
   'dc': 15, 'damage': '5d8', 'level': 5}
Was eine Fläche bewirkt, steht in core/spells.EFFECTS[spell]: 'zone' nennt die Auslöser ('start': wer seinen Zug
dort beginnt, 'enter': wer sie in einem Zug zum ersten Mal betritt, 'end': wer seinen Zug dort beendet). Flächen mit
'anchor' (Geisterwächter) folgen dem Zaubernden; ihre Felder berechnet zone_tiles aus seiner Position.
Rundenzähler und Konzentration beenden Flächen (core/game_abilities.py, core/game_features.py).
"""
import re

MAX_ZONES = 24
MAX_TILES = 700
TRIGGERS = ('start', 'enter', 'end')
_DICE = re.compile(r'^(\d{1,2}d\d{1,3}([+-]\d{1,3})?|\d{1,3})$')  # auch fester Schaden (Glaubenswächter: 20)
# Farbe der Fläche auf der Karte nach Schadensart (sonst nach Zustand)
COLORS = {
    'Feuer': (0.95, 0.45, 0.12, 0.30), 'Gift': (0.35, 0.75, 0.25, 0.30), 'Gleißend': (1.0, 0.92, 0.45, 0.30),
    'Stich': (0.55, 0.45, 0.25, 0.32), 'Wucht': (0.30, 0.20, 0.40, 0.34), 'Blitz': (0.55, 0.70, 1.0, 0.28),
    'Kälte': (0.65, 0.85, 1.0, 0.30), 'Psychisch': (0.80, 0.45, 0.85, 0.28),
}
DEFAULT_COLOR = (0.70, 0.75, 0.80, 0.26)


def _int(value, low, high):
    return value if type(value) is int and low <= value <= high else None


def _cell(value, rows, cols):
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        return None
    r, c = _int(value[0], 0, rows - 1), _int(value[1], 0, cols - 1)
    return None if r is None or c is None else [r, c]


def effect(spell):
    from core.spells import EFFECTS
    found = EFFECTS.get(spell)
    return found if isinstance(found, dict) and found.get('zone') else None


def normalize_zone(raw, rows, cols):
    """Eintrag aus Spielständen oder vom Netz prüfen; None bei ungültigen Werten."""
    if not isinstance(raw, dict) or not isinstance(raw.get('spell'), str) or effect(raw['spell']) is None:
        return None
    center = _cell(raw.get('center'), rows, cols)
    if center is None:
        return None
    tiles = []
    for cell in (raw.get('tiles') or [])[:MAX_TILES] if isinstance(raw.get('tiles'), list) else []:
        cell = _cell(cell, rows, cols)
        if cell is not None and cell not in tiles:
            tiles.append(cell)
    out = {'id': _int(raw.get('id'), 0, 10 ** 6) or 0, 'spell': raw['spell'], 'center': center, 'tiles': tiles,
           'rounds': _int(raw.get('rounds'), 0, 100000) or 0, 'dc': _int(raw.get('dc'), 1, 30) or 10,
           'level': _int(raw.get('level'), 0, 9) or 0, 'damage': ''}
    if isinstance(raw.get('damage'), str) and _DICE.match(raw['damage']):
        out['damage'] = raw['damage']
    if isinstance(raw.get('by'), str) and 0 < len(raw['by']) <= 120:
        out['by'] = raw['by']
    if _int(raw.get('dealt'), 1, 100000):  # Glaubenswächter: schon verteilter Schaden
        out['dealt'] = raw['dealt']
    return out


def normalize_zones(value, rows, cols):
    if not isinstance(value, list):
        return []
    return [z for z in (normalize_zone(v, rows, cols) for v in value[:MAX_ZONES]) if z]


def map_zones(map_data):
    md = map_data if isinstance(map_data, dict) else {}
    return [z for z in md.get('zones') or [] if isinstance(z, dict) and z.get('spell')]


def _open(map_data, tiles):
    """Felder ohne Wände: Wolken füllen Räume, nicht das Mauerwerk."""
    board = (map_data or {}).get('tiles') or {}
    return [[int(r), int(c)] for r, c in sorted(tuple(t) for t in tiles)
            if not (isinstance(board.get((r, c)), dict) and board[(r, c)].get('type') == 'Wall')][:MAX_TILES]


def _release(map_data, gone):
    """Zauberwände verschwinden mit ihrer Fläche: Steinwand & Co. werden wieder Boden, Kraftwand gibt den Weg frei."""
    ids = {z.get('id') for z in gone if isinstance(z, dict)}
    if not ids or not isinstance(map_data, dict):
        return
    for tile in (map_data.get('tiles') or {}).values():
        if isinstance(tile, dict) and tile.get('barrier') in ids:
            if tile.get('type') == 'Wall':
                tile['type'] = 'Floor'
            tile.pop('barrier', None)


def release_orphans(map_data):
    """Wandfelder ohne passende Fläche (verworfener oder gekürzter Spielstand) werden wieder Boden."""
    ids = {z.get('id') for z in map_zones(map_data)}
    orphans = {t.get('barrier') for t in ((map_data or {}).get('tiles') or {}).values()
               if isinstance(t, dict) and t.get('barrier') and t.get('barrier') not in ids}
    _release(map_data, [{'id': i} for i in orphans])


def raise_wall(map_data, zone, opaque=False):
    """Felder einer Wand sperren (nur freier Boden: Figuren, Gegenstände und Türen bleiben frei). opaque: echte
    Mauer, die auch die Sicht nimmt (Steinwand, Eiswand). Liefert die Anzahl der gesperrten Felder."""
    tiles = (map_data or {}).get('tiles') or {}
    count = 0
    for cell in zone.get('tiles') or []:
        tile = tiles.get(tuple(cell))
        if not isinstance(tile, dict) or tile.get('type') != 'Floor' or tile.get('object') or tile.get('furniture'):
            continue
        tile['barrier'] = zone['id']
        if opaque:
            tile['type'] = 'Wall'
        count += 1
    return count


def add_zone(map_data, spell, by, center, tiles, *, rounds=0, dc=10, damage='', level=0):
    """Neue Fläche; eine ältere desselben Zaubers vom selben Zaubernden verschwindet. Liefert den Eintrag."""
    _release(map_data, [z for z in map_zones(map_data) if z['spell'] == spell and z.get('by') == by])
    kept = [z for z in map_zones(map_data) if not (z['spell'] == spell and z.get('by') == by)]
    zone = {'id': max([z.get('id', 0) for z in map_zones(map_data)] + [0]) + 1, 'spell': spell, 'by': by,
            'center': [int(center[0]), int(center[1])], 'tiles': _open(map_data, tiles),
            'rounds': int(rounds), 'dc': int(dc), 'damage': str(damage or ''), 'level': int(level)}
    every = kept + [zone]
    _release(map_data, every[:-MAX_ZONES])  # die älteste Fläche weicht, ihre Wand mit ihr
    map_data['zones'] = every[-MAX_ZONES:]
    return zone


def remove_zones(map_data, spell, by=None):
    """Flächen eines Zaubers entfernen (Konzentration verloren). Liefert die Anzahl."""
    if not isinstance(map_data, dict):
        return 0
    before = map_zones(map_data)
    kept = [z for z in before if not (z['spell'] == spell and (by is None or z.get('by') == by))]
    if len(kept) != len(before):
        _release(map_data, [z for z in before if z not in kept])
        map_data['zones'] = kept
    return len(before) - len(kept)


def remove_zone_id(map_data, zone_id):
    """Eine Fläche nach ihrer Nummer entfernen (Glaubenswächter nach 60 Schaden)."""
    if isinstance(map_data, dict):
        _release(map_data, [z for z in map_zones(map_data) if z.get('id') == zone_id])
        map_data['zones'] = [z for z in map_zones(map_data) if z.get('id') != zone_id]


def remove_by(map_data, name):
    """Alle Flächen eines Zaubernden, der die Karte verlässt oder fällt. Liefert die Zaubernamen."""
    before = map_zones(map_data)
    gone = [z['spell'] for z in before if z.get('by') == name]
    if gone:
        _release(map_data, [z for z in before if z.get('by') == name])
        map_data['zones'] = [z for z in before if z.get('by') != name]
    return gone


def tick_zones(map_data, rounds=1):
    """Flächen mit Dauer laufen ab. Liefert die Namen der beendeten Zauber."""
    keep, ended, gone = [], [], []
    for zone in map_zones(map_data):
        if zone.get('rounds'):
            zone = dict(zone, rounds=zone['rounds'] - rounds)
            if zone['rounds'] <= 0:
                ended.append(zone['spell'])
                gone.append(zone)
                continue
        keep.append(zone)
    _release(map_data, gone)
    if isinstance(map_data, dict) and (ended or map_data.get('zones')):
        map_data['zones'] = keep
    return ended


def move_zone(map_data, zone_id, center, tiles):
    """Mondstrahl, Flammende Kugel: Fläche an einen neuen Mittelpunkt verschieben."""
    for zone in map_zones(map_data):
        if zone.get('id') == zone_id:
            zone['center'] = [int(center[0]), int(center[1])]
            zone['tiles'] = _open(map_data, tiles)
            return zone
    return None


def find(map_data, spell, by):
    return next((z for z in map_zones(map_data) if z['spell'] == spell and z.get('by') == by), None)


def anchor_pos(map_data, name):
    for pos, tile in ((map_data or {}).get('tiles') or {}).items():
        if isinstance(tile, dict) and name in (tile.get('object'), tile.get('mount')):
            return tuple(pos)
    return None


def zone_tiles(map_data, zone):
    """Felder der Fläche als Menge von (Zeile, Spalte); Geisterwächter rund um den Zaubernden."""
    info = effect(zone.get('spell')) or {}
    if info.get('anchor'):
        here = anchor_pos(map_data, zone.get('by'))
        if here is None:  # Spielergerät ohne die Figur: die mitgeschickten Felder
            return {tuple(cell) for cell in zone.get('tiles') or []}
        from core import combat
        from utils.visibility import line_of_sight
        md = map_data or {}
        area = info.get('area') or {'shape': 'aura', 'size': 3}
        cells = combat.area_tiles(here, here, area, md.get('rows', 0), md.get('cols', 0))
        return {tuple(p) for p in _open(md, [p for p in cells if p != here and line_of_sight(md, here, p)])}
    return {tuple(cell) for cell in zone.get('tiles') or []}


def zones_at(map_data, pos):
    pos = tuple(pos)
    return [z for z in map_zones(map_data) if pos in zone_tiles(map_data, z)]


def color(zone):
    info = effect(zone.get('spell')) or {}
    if info.get('zone_color'):
        return tuple(info['zone_color'])
    return COLORS.get(info.get('type', ''), DEFAULT_COLOR)


def label(zone):
    from core.conditions import rounds_text
    rounds = zone.get('rounds') or 0
    return zone['spell'] + (f' ({rounds_text(rounds)})' if rounds else '')
