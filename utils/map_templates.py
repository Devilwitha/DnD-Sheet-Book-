"""Platzierbare Gegenstände und Raumvorlagen für die Spielfelder des Karteneditors.

Reines Python (ohne Kivy), damit Editor, Spielleitung, Gegner-KI und Tests dieselben Regeln nutzen:
welche Gegenstände Felder blockieren, welche nur die Spielleitung sieht und wie eine Vorlage
auf eine Karte gestempelt wird.
"""

# Schlüssel, Name, Gruppe, blockiert Bewegung, nur für die Spielleitung sichtbar
ITEMS = (
    ('table', 'Tisch', 'Möbel', True, False),
    ('chair', 'Stuhl', 'Möbel', True, False),
    ('bed', 'Bett', 'Möbel', True, False),
    ('bookcase', 'Bücherregal', 'Möbel', True, False),
    ('counter', 'Theke', 'Möbel', True, False),
    ('throne', 'Thron', 'Möbel', True, False),
    ('rug', 'Teppich', 'Möbel', False, False),
    ('chest', 'Truhe', 'Behälter', True, False),
    ('crate', 'Kiste', 'Behälter', True, False),
    ('barrel', 'Fass', 'Behälter', True, False),
    ('sarcophagus', 'Sarkophag', 'Behälter', True, False),
    ('altar', 'Altar', 'Tempel & Deko', True, False),
    ('statue', 'Statue', 'Tempel & Deko', True, False),
    ('pillar', 'Säule', 'Tempel & Deko', True, False),
    ('brazier', 'Feuerschale', 'Tempel & Deko', True, False),
    ('fountain', 'Brunnen', 'Tempel & Deko', True, False),
    ('weapon_rack', 'Waffenständer', 'Tempel & Deko', True, False),
    ('cauldron', 'Kessel', 'Tempel & Deko', True, False),
    ('cage', 'Käfig', 'Tempel & Deko', True, False),
    ('campfire', 'Lagerfeuer', 'Natur', True, False),
    ('tree', 'Baum', 'Natur', True, False),
    ('rock', 'Felsen', 'Natur', True, False),
    ('bush', 'Gebüsch', 'Natur', False, False),
    ('stairs', 'Treppe', 'Wege & Gefahren', False, False),
    ('lever', 'Hebel', 'Wege & Gefahren', True, False),
    ('bones', 'Knochen', 'Wege & Gefahren', False, False),
    ('trap', 'Falle (verborgen)', 'Wege & Gefahren', False, True),
)
# Zustände, die erst im Spiel entstehen (nicht in der Palette)
EXTRA_ITEMS = (('trap_sprung', 'Ausgelöste Falle', 'Wege & Gefahren', False, False),)

_ALL = {key: (label, group, blocks, hidden) for key, label, group, blocks, hidden in ITEMS + EXTRA_ITEMS}
# Ältere Karten speichern deutsche oder englische Anzeigenamen (Table, Bookcase, Truhe, …).
_ALIASES = {'truhe': 'chest', 'kiste': 'crate', 'fass': 'barrel', 'tisch': 'table', 'stuhl': 'chair',
            'bett': 'bed', 'regal': 'bookcase', 'bücherregal': 'bookcase', 'weapon rack': 'weapon_rack',
            'falle': 'trap', 'baum': 'tree', 'felsen': 'rock', 'säule': 'pillar', 'statue': 'statue'}
for _key, (_label, *_rest) in list(_ALL.items()):
    _ALIASES.setdefault(_label.casefold(), _key)
GROUPS = tuple(dict.fromkeys(group for _key, _label, group, _b, _h in ITEMS))
CONTAINERS = ('chest', 'crate', 'barrel', 'sarcophagus')
TRAP_DAMAGE = '2d6'


def item_key(kind):
    """Einheitlicher Schlüssel für einen Gegenstandstyp; unbekannte Typen bleiben (klein geschrieben) erhalten."""
    text = str(kind or '').strip()
    folded = text.casefold()
    if folded in _ALL:
        return folded
    return _ALIASES.get(folded, folded.replace(' ', '_'))


def _info(kind):
    return _ALL.get(item_key(kind))


def item_label(kind):
    """Deutscher Anzeigename (z. B. „Truhe“); unbekannte Typen behalten ihren Text."""
    info = _info(kind)
    if info:
        return info[0].replace(' (verborgen)', '')
    return str(kind or '').strip() or 'Gegenstand'


def item_blocks(kind):
    """Blockiert der Gegenstand das Feld? Unbekannte (eigene) Typen blockieren wie bisher."""
    info = _info(kind)
    return True if info is None else info[2]


def item_hidden(kind):
    """Nur die Spielleitung sieht den Gegenstand (verborgene Fallen)."""
    info = _info(kind)
    return bool(info and info[3])


def furniture_type(furniture):
    return furniture.get('type') if isinstance(furniture, dict) else furniture


def tile_blocks(tile):
    """Kann keine weitere Figur das Feld betreten? (Wand, Figur oder blockierender Gegenstand)"""
    if not isinstance(tile, dict) or tile.get('type') == 'Wall' or tile.get('object'):
        return True
    furniture = tile.get('furniture')
    return bool(furniture) and item_blocks(furniture_type(furniture))


def palette(group=None):
    """Gegenstände der Editor-Palette als (Schlüssel, Name), optional nur eine Gruppe."""
    return [(key, label) for key, label, grp, _b, _h in ITEMS if group in (None, grp)]


# --------------------------------------------------------------------------- Raumvorlagen
# Zeichen: # Wand, . Boden, + Tür, Leerzeichen = Feld bleibt unverändert,
# Ziffern = Gegner aus "enemies", m = Truhe, die ein Mimic ist; übrige Zeichen siehe CHARS.
CHARS = {
    'T': 'table', 'c': 'chair', 'B': 'bed', 'R': 'bookcase', 'h': 'counter', 'H': 'throne', '=': 'rug',
    'C': 'chest', 'k': 'crate', 'b': 'barrel', 'X': 'sarcophagus', 'A': 'altar', 'S': 'statue',
    'P': 'pillar', 'F': 'brazier', 'O': 'fountain', 'W': 'weapon_rack', 'K': 'cauldron', 'Z': 'cage',
    'L': 'campfire', 'Y': 'tree', 'r': 'rock', 'v': 'bush', '>': 'stairs', 'l': 'lever', 'x': 'bones',
    '^': 'trap', 'm': 'chest',
}

TEMPLATES = (
    {'key': 'small_room', 'label': 'Kleiner Raum', 'group': 'Räume',
     'description': 'Leerer Raum mit einer Tür – Grundlage für eigene Ideen.',
     'rows': ('#######',
              '#.....#',
              '#.....#',
              '#.....#',
              '#.....#',
              '#.....#',
              '###+###')},
    {'key': 'hall', 'label': 'Säulenhalle', 'group': 'Räume',
     'description': 'Großer Saal mit vier Säulen und Türen auf allen Seiten.',
     'rows': ('#####+#####',
              '#.........#',
              '#..P...P..#',
              '#.........#',
              '+.........+',
              '#.........#',
              '#..P...P..#',
              '#.........#',
              '#####+#####')},
    {'key': 'stair_room', 'label': 'Treppenraum', 'group': 'Räume',
     'description': 'Kleiner Raum mit Treppe nach oben oder unten.',
     'rows': ('#####',
              '#>..#',
              '#...#',
              '#...#',
              '##+##')},
    {'key': 'corridor', 'label': 'Gang', 'group': 'Gänge',
     'description': 'Gerader Gang; mit „Drehen“ auch senkrecht.',
     'rows': ('#########',
              '.........',
              '#########')},
    {'key': 'corner', 'label': 'Gang mit Ecke', 'group': 'Gänge',
     'description': 'Gang, der um die Ecke führt.',
     'rows': ('#####',
              '#....',
              '#.###',
              '#.#  ',
              '#.#  ')},
    {'key': 'crossing', 'label': 'Kreuzung', 'group': 'Gänge',
     'description': 'Vier Gänge treffen sich.',
     'rows': ('##.##',
              '##.##',
              '.....',
              '##.##',
              '##.##')},
    {'key': 'tavern', 'label': 'Taverne', 'group': 'Orte',
     'description': 'Schankraum mit Theke, Fässern, Tischen und Kamin.',
     'rows': ('############',
              '#bbk....F..#',
              '#.hhhhh....#',
              '#..........#',
              '#.cTc..cTc.#',
              '#..........#',
              '#.cTc..cTc.#',
              '#..........#',
              '#####++#####')},
    {'key': 'dormitory', 'label': 'Schlafsaal', 'group': 'Orte',
     'description': 'Betten mit Truhen, z. B. Kaserne oder Herberge.',
     'rows': ('#########',
              '#B.B.B.B#',
              '#C.C.C.C#',
              '#.......#',
              '#C.C.C.C#',
              '#B.B.B.B#',
              '####+####')},
    {'key': 'library', 'label': 'Bibliothek', 'group': 'Orte',
     'description': 'Regalreihen und ein Lesetisch.',
     'rows': ('#########',
              '#RRR.RRR#',
              '#.......#',
              '#RR...RR#',
              '#..cTc..#',
              '#RR...RR#',
              '#.......#',
              '####+####')},
    {'key': 'guard_room', 'label': 'Wachstube', 'group': 'Orte',
     'description': 'Tisch, Waffenständer und Vorräte der Wache.',
     'rows': ('########',
              '#W..b.k#',
              '#......#',
              '#.cTc..#',
              '#.cTc..#',
              '#......#',
              '###+####')},
    {'key': 'laboratory', 'label': 'Alchemielabor', 'group': 'Orte',
     'description': 'Kessel, Regale und Arbeitstische.',
     'rows': ('########',
              '#R.K.F.#',
              '#......#',
              '#.TTc.k#',
              '#......#',
              '#b....R#',
              '###+####')},
    {'key': 'throne_room', 'label': 'Thronsaal', 'group': 'Orte',
     'description': 'Langer Teppich zum Thron, Säulen und Feuerschalen.',
     'rows': ('###########',
              '#F..SHS..F#',
              '#....=....#',
              '#.P..=..P.#',
              '#....=....#',
              '#.P..=..P.#',
              '#....=....#',
              '#.P..=..P.#',
              '#....=....#',
              '#F...=...F#',
              '#####+#####')},
    {'key': 'temple', 'label': 'Tempel', 'group': 'Orte',
     'description': 'Altar mit Statuen, Feuerschalen und Bänken.',
     'rows': ('#########',
              '#S.FAF.S#',
              '#.......#',
              '#.P...P.#',
              '#.......#',
              '#.c.c.c.#',
              '#.c.c.c.#',
              '#.......#',
              '####+####')},
    {'key': 'prison', 'label': 'Kerker', 'group': 'Orte',
     'description': 'Drei Zellen und ein Wachbereich mit Hebel.',
     'rows': ('#############',
              '#x..#B..#..x#',
              '#...#...#...#',
              '##+###+###+##',
              '#...........#',
              '#W...cTc...l#',
              '######+######')},
    {'key': 'treasury', 'label': 'Schatzkammer', 'group': 'Abenteuer',
     'description': 'Truhen, eine davon ein Mimic, und eine verborgene Falle vor der Tür.',
     'rows': ('#######',
              '#C.S.C#',
              '#.....#',
              '#k.m.k#',
              '#.....#',
              '#..^..#',
              '###+###')},
    {'key': 'crypt', 'label': 'Gruft', 'group': 'Abenteuer',
     'description': 'Sarkophage, Knochen und zwei Skelette.',
     'enemies': {'1': 'Skeleton'},
     'rows': ('#########',
              '#X.X.X.X#',
              '#.......#',
              '#x.1...x#',
              '#...S...#',
              '#x...1.x#',
              '#.......#',
              '#X.F.F.X#',
              '####+####')},
    {'key': 'goblin_lair', 'label': 'Goblin-Versteck', 'group': 'Abenteuer',
     'description': 'Höhlenlager mit Lagerfeuer, drei Goblins und einem Grottenschrat.',
     'enemies': {'1': 'Goblin', '2': 'Bugbear'},
     'rows': ('###########',
              '#k.b..1..x#',
              '#....r....#',
              '#.1..L..1.#',
              '#.........#',
              '#..2...k..#',
              '##.......##',
              '###..C..###',
              '####...####')},
    {'key': 'cave', 'label': 'Höhle', 'group': 'Natur',
     'description': 'Unregelmäßige Höhle mit Felsen und Feuerstelle, unten offen.',
     'rows': ('  #######  ',
              ' ##.....## ',
              '##..r....##',
              '#.........#',
              '#..r...L..#',
              '#.........#',
              '##....r..##',
              ' ##.....## ',
              '  ##...##  ')},
    {'key': 'clearing', 'label': 'Waldlichtung', 'group': 'Natur',
     'description': 'Bäume, Gebüsch und ein Lagerfeuer unter freiem Himmel.',
     'rows': ('YY.....YY',
              'Y...r...Y',
              '...Y.....',
              '.r..L..v.',
              '.........',
              'v.......Y',
              'Y..r....Y',
              'YY..v..YY')},
)
TEMPLATE_BY_KEY = {t['key']: t for t in TEMPLATES}


def template(key):
    return TEMPLATE_BY_KEY.get(key) or TEMPLATES[0]


def rotate_rows(rows, turns=1):
    """Dreht ein Vorlagenraster in 90°-Schritten im Uhrzeigersinn."""
    rows = list(rows)
    for _ in range(turns % 4):
        width = max(len(r) for r in rows)
        rows = [r.ljust(width) for r in rows]
        rows = [''.join(row[c] for row in reversed(rows)) for c in range(width)]
    return rows


def template_rows(key, rotation=0):
    return rotate_rows(template(key)['rows'], rotation)


def template_size(key, rotation=0):
    rows = template_rows(key, rotation)
    return len(rows), max(len(r) for r in rows)


def template_origin(key, center, rotation=0):
    """Obere linke Ecke, wenn die Vorlage um das angetippte Feld zentriert wird."""
    height, width = template_size(key, rotation)
    return center[0] - height // 2, center[1] - width // 2


def _next_number(tiles, base):
    highest = 0
    for tile in tiles.values():
        obj = tile.get('object') if isinstance(tile, dict) else None
        if not obj or obj.split('#')[0].strip() != base:
            continue
        try:
            highest = max(highest, int(obj.split('#')[-1]))
        except ValueError:
            highest = max(highest, 1)
    return highest + 1


def apply_template(map_data, key, center, rotation=0, valid_enemy=None):
    """Stempelt eine Vorlage zentriert auf das Feld center in map_data['tiles'].

    Bestehende Figuren bleiben stehen (ihr Feld wird Boden), Felder außerhalb der Karte werden
    ausgelassen. Ergebnis: {'changed': Anzahl, 'enemies': [Namen], 'clipped': bool}.
    """
    tiles = map_data.get('tiles') if isinstance(map_data, dict) else None
    if not isinstance(tiles, dict):
        raise ValueError('Die Karte hat keine Spielfelder.')
    tpl = template(key)
    rows = template_rows(tpl['key'], rotation)
    top, left = template_origin(tpl['key'], center, rotation)
    enemies = tpl.get('enemies') or {}
    result = {'changed': 0, 'enemies': [], 'clipped': False}
    for dr, line in enumerate(rows):
        for dc, ch in enumerate(line):
            if ch == ' ':
                continue
            pos = (top + dr, left + dc)
            tile = tiles.get(pos)
            if not isinstance(tile, dict):
                result['clipped'] = True
                continue
            kind = 'Wall' if ch == '#' else 'Door' if ch == '+' else 'Floor'
            item = CHARS.get(ch)
            tile.pop('trigger_message', None)
            if tile.get('object'):
                # Figuren nie überschreiben: Feld begehbar lassen, passende Deko darunter legen.
                tile['type'] = 'Door' if kind == 'Door' else 'Floor'
                tile['furniture'] = {'type': item, 'is_mimic': False} if item and not item_blocks(item) else None
                result['changed'] += 1
                continue
            tile['type'] = kind
            tile['furniture'] = {'type': item, 'is_mimic': ch == 'm'} if item else None
            enemy = enemies.get(ch)
            if enemy and (valid_enemy is None or valid_enemy(enemy)):
                name = f'{enemy} #{_next_number(tiles, enemy)}'
                tile['object'] = name
                result['enemies'].append(name)
            result['changed'] += 1
    return result


def template_cells(key, rotation=0):
    """Vorschau: Liste (Zeile, Spalte, Zeichen) ohne unveränderte Felder."""
    return [(r, c, ch) for r, line in enumerate(template_rows(key, rotation))
            for c, ch in enumerate(line) if ch != ' ']
