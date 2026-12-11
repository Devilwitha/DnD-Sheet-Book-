"""Belagerungswaffen (eigene Fassung der Regeln für Belagerungsgerät). Ohne Kivy.

Geschütze (Balliste, Kanone, Mangonel, Tribok) muss man vor jedem Schuss laden und zielen; jeder Schritt kostet eine
Aktion, beim Mangonel und Tribok je zwei. Mehrere Figuren können sich die Schritte teilen. Gefeuert wird mit dem
Angriffsbonus der Waffe; jenseits der normalen Reichweite mit Nachteil. Mangonel und Tribok treffen nichts, was
näher als 18 m steht. Der hängende Kessel wird gefüllt und erhitzt (eine Aktion) und dann ausgekippt: Siedendes Öl
trifft die 2 × 2 Felder, deren linke obere Ecke der Kessel ist. Den Rammbock tragen mindestens vier Figuren (die
angreifende und drei weitere daneben); er rammt eine Tür oder ein Hindernis neben sich.

Zustand auf dem Möbelstück (tile['furniture']): loaded (Ladeaktionen), aimed (Zielaktionen), target (Name des Ziels).
Reichweiten in Feldern zu 1,5 m.
"""
from utils.map_actions import chebyshev

GUNS = {
    'ballista': {'label': 'Balliste', 'ac': 15, 'hp': 50, 'load': 1, 'aim': 1, 'to_hit': 6, 'range': (24, 96),
                 'min': 0, 'damage': '3d10', 'type': 'Stich', 'shot': 'Bolzen', 'acc': 'die Balliste'},
    'cannon': {'label': 'Kanone', 'ac': 19, 'hp': 75, 'load': 1, 'aim': 1, 'to_hit': 6, 'range': (120, 480),
               'min': 0, 'damage': '8d10', 'type': 'Wucht', 'shot': 'Kanonenkugel', 'acc': 'die Kanone'},
    'mangonel': {'label': 'Mangonel', 'ac': 15, 'hp': 100, 'load': 2, 'aim': 2, 'to_hit': 5, 'range': (40, 160),
                 'min': 12, 'damage': '5d10', 'type': 'Wucht', 'shot': 'Stein', 'acc': 'den Mangonel'},
    'trebuchet': {'label': 'Tribok', 'ac': 15, 'hp': 150, 'load': 2, 'aim': 2, 'to_hit': 5, 'range': (60, 240),
                  'min': 12, 'damage': '8d10', 'type': 'Wucht', 'shot': 'Felsbrocken', 'acc': 'den Tribok'},
}
CAULDRON = 'hanging_cauldron'
RAM = 'ram'
OTHER = {
    CAULDRON: {'label': 'Hängender Kessel', 'ac': 19, 'hp': 20, 'load': 1, 'dc': 15, 'damage': '3d6',
               'type': 'Feuer'},
    RAM: {'label': 'Rammbock', 'ac': 15, 'hp': 100, 'threshold': 5, 'to_hit': 8, 'damage': '3d10', 'type': 'Wucht',
          'crew': 4},
}
STATS = {**GUNS, **OTHER}
KINDS = tuple(STATS)
MAX_HP = max(s['hp'] for s in STATS.values())


def kind_of(furniture):
    from utils.map_templates import furniture_type, item_key
    if not isinstance(furniture, dict):
        return None
    key = item_key(furniture_type(furniture))
    return key if key in STATS else None


def is_gun(furniture):
    return kind_of(furniture) in GUNS


def ready(furniture):
    """Geladen und gezielt: (geladen, gezielt) als Wahrheitswerte."""
    kind = kind_of(furniture)
    if kind is None:
        return False, False
    data = STATS[kind]
    loaded = int(furniture.get('loaded', 0) or 0) >= data['load'] if 'load' in data else True
    aimed = (int(furniture.get('aimed', 0) or 0) >= data.get('aim', 0) and bool(furniture.get('target'))
             if kind in GUNS else True)
    return loaded, aimed


def in_reach(kind, origin, pos):
    """'' wenn das Feld beschießbar ist, sonst der Grund. Ab der normalen Reichweite mit Nachteil."""
    data = GUNS[kind]
    distance = chebyshev(tuple(origin), tuple(pos))
    if distance < data['min']:
        return f"zu nah (mindestens {data['min'] * 1.5:g} m)"
    if distance > data['range'][1]:
        return 'zu weit entfernt'
    return ''


def long_range(kind, origin, pos):
    return chebyshev(tuple(origin), tuple(pos)) > GUNS[kind]['range'][0]


def targets(map_data, origin, exclude=()):
    """Mögliche Ziele eines Geschützes auf ``origin``: [(Name, Abstand in Feldern)] mit Sichtlinie und Reichweite.
    Auf Spielergeräten mit deren Karte (Figuren im Nebel fehlen dort)."""
    from utils.visibility import line_of_sight
    tiles = (map_data or {}).get('tiles') or {}
    kind = kind_of((tiles.get(tuple(origin)) or {}).get('furniture'))
    if kind not in GUNS:
        return []
    out = []
    for pos, tile in tiles.items():
        name = tile.get('object') if isinstance(tile, dict) else None
        if not name or name in exclude or in_reach(kind, origin, pos):
            continue
        if line_of_sight(map_data, tuple(origin), tuple(pos)):
            out.append((name, chebyshev(tuple(origin), tuple(pos))))
    return sorted(out, key=lambda item: (item[1], item[0]))


def cauldron_cells(pos):
    r, c = pos
    return [(r, c), (r, c + 1), (r + 1, c), (r + 1, c + 1)]


def label(furniture):
    kind = kind_of(furniture)
    return STATS[kind]['label'] if kind else ''


def state_text(furniture, dm=True):
    """Ladezustand für „Ansehen“ und das Benutzen-Menü."""
    kind = kind_of(furniture)
    if kind is None:
        return ''
    data = STATS[kind]
    if kind == RAM:
        return (f"Rammbock: Angriff +{data['to_hit']}, {data['damage'].replace('d', 'W')} Wucht gegen eine Tür oder ein "
                f"Hindernis daneben; mindestens {data['crew']} Figuren tragen ihn.")
    if kind == CAULDRON:
        full = int(furniture.get('loaded', 0) or 0) >= data['load']
        return ('Der Kessel ist voll siedendem Öl.' if full else 'Der Kessel ist leer.') + (
            f" Auskippen: Geschicklichkeit SG {data['dc']}, {data['damage'].replace('d', 'W')} Feuer (halb bei Erfolg) "
            'auf den 2 × 2 Feldern darunter.')
    loaded = min(int(furniture.get('loaded', 0) or 0), data['load'])
    aimed = min(int(furniture.get('aimed', 0) or 0), data['aim'])
    near, far = data['range']
    parts = [f"{data['label']}: Angriff +{data['to_hit']}, {data['damage'].replace('d', 'W')} {data['type']}, "
             f"Reichweite {near * 1.5:g}/{far * 1.5:g} m" + (f", nicht unter {data['min'] * 1.5:g} m" if data['min']
                                                              else '') + '.']
    parts.append('Geladen.' if loaded >= data['load'] else f"Laden: {loaded}/{data['load']} Aktionen.")
    if furniture.get('target'):
        parts.append(f"Gezielt auf {furniture['target']}." if aimed >= data['aim'] else
                     f"Letztes Ziel: {furniture['target']}." if not aimed else
                     f"Zielt auf {furniture['target']}: {aimed}/{data['aim']} Aktionen.")
    else:
        parts.append('Noch kein Ziel.')
    return ' '.join(parts)


def normalize_fields(raw, out):
    """Ladezustand aus Spielständen prüfen (utils/formats.py)."""
    if not isinstance(raw, dict) or kind_of(raw) is None:
        return out
    for key in ('loaded', 'aimed'):
        if type(raw.get(key)) is int and 0 < raw[key] <= 2:
            out[key] = raw[key]
    if isinstance(raw.get('target'), str) and 0 < len(raw['target']) <= 120:
        out['target'] = raw['target']
    return out
