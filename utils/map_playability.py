"""Spieltauglichkeit einer Karte: Prüfung vor der Übergabe an die Sitzung, Kampfkarten und Startfelder.

Reines Python (ohne Kivy). Der Karteneditor zeigt die Befunde an, die Spielleitung nutzt
dieselben Regeln beim Laden einer Karte.
"""
from collections import deque

from utils.map_document import LEVEL_LABELS, new_map
from utils.map_scale import FIELD_M, KEY, combat_scale, field_size_m
from utils.map_templates import furniture_type, item_blocks, start_tiles

ERROR, WARNING, HINT = 'error', 'warning', 'hint'
SEVERITY_LABELS = {ERROR: 'Fehler', WARNING: 'Warnung', HINT: 'Hinweis'}
BATTLE_ROWS, BATTLE_COLS = 20, 28
LARGE_MAP = 60
SCALE_TOLERANCE = 0.2


def new_battle_map(rows=BATTLE_ROWS, cols=BATTLE_COLS, title='Neue Kampfkarte'):
    """Leere Innenraum-Kampfkarte, bei der ein Feld 1,5 m (5 Fuß) misst."""
    data = new_map(rows, cols, 'interior')
    data[KEY] = combat_scale(rows, cols)
    data['editor_title'] = title
    return data


def _issue(severity, text, positions=(), fix=None):
    return {'severity': severity, 'text': text, 'positions': sorted(set(positions)), 'fix': fix}


def _passable(tile):
    """Begehbar für die Erreichbarkeit: Figuren zählen nicht (sie bewegen sich)."""
    if not isinstance(tile, dict) or tile.get('type') == 'Wall':
        return False
    kind = furniture_type(tile.get('furniture'))
    return not (kind and item_blocks(kind))


def _reachable(tiles, origins):
    seen = {p for p in origins if _passable(tiles.get(p))}
    queue = deque(seen)
    while queue:
        row, col = queue.popleft()
        for pos in ((row + 1, col), (row - 1, col), (row, col + 1), (row, col - 1)):
            if pos not in seen and _passable(tiles.get(pos)):
                seen.add(pos)
                queue.append(pos)
    return seen


def _names(positions_by_name, limit=4):
    names = sorted(positions_by_name)
    text = ', '.join(f'„{n}“' for n in names[:limit])
    return text + (f' und {len(names) - limit} weitere' if len(names) > limit else '')


def check_map(map_data, level='interior', known_enemy=None, party=()):
    """Befunde zur Spieltauglichkeit, schwerste zuerst.

    known_enemy(name) sagt, ob es zu einem Gegnernamen Spielwerte gibt (Monsterliste);
    party sind die Namen der Helden der Sitzung (dürfen auf der Karte stehen).
    Jeder Befund: {'severity', 'text', 'positions', 'fix'}; fix ist z. B. 'scale'.
    """
    issues = []
    tiles = (map_data or {}).get('tiles') or {}
    rows, cols = (map_data or {}).get('rows') or 0, (map_data or {}).get('cols') or 0
    party = set(party or ())
    if level != 'interior':
        issues.append(_issue(WARNING, f'Dies ist eine {LEVEL_LABELS.get(level, level)}-Karte. Für Kämpfe eignet sich eine '
                                      'Innenraum-Karte (Stufe 4), bei der ein Feld 1,5 m misst.'))
    walkable = [pos for pos, tile in tiles.items() if _passable(tile)]
    if not walkable:
        issues.append(_issue(ERROR, 'Die Karte hat keine begehbaren Felder.'))
        return issues
    size = field_size_m(map_data)
    if level == 'interior' and size is not None and abs(size / FIELD_M - 1) > SCALE_TOLERANCE:
        issues.append(_issue(WARNING, f'Ein Feld misst laut Maßstab {size:.1f} m; das Spiel rechnet mit 1,5 m (5 Fuß). '
                                      'Bewegung und Reichweiten passen dann nicht zur Karte.', fix='scale'))

    figures = {tile['object']: pos for pos, tile in tiles.items() if isinstance(tile, dict) and tile.get('object')}
    definitions = {e.get('name') for e in (map_data or {}).get('enemies', []) if isinstance(e, dict)}
    heroes = {n: p for n, p in figures.items() if n in party}
    enemies = {n: p for n, p in figures.items() if n not in party}
    starts = start_tiles(map_data)

    blocked = {n: p for n, p in figures.items() if not _passable(tiles.get(p))}
    if blocked:
        issues.append(_issue(WARNING, f'{_names(blocked)} {"steht" if len(blocked) == 1 else "stehen"} auf einer Wand '
                                      'oder einem blockierenden Gegenstand und kann sich nicht bewegen.', blocked.values()))
    if known_enemy is not None:
        unknown = {n: p for n, p in enemies.items()
                   if n not in definitions and not known_enemy(str(n).split('#')[0].strip())}
        if unknown:
            issues.append(_issue(WARNING, f'{_names(unknown)} {"hat" if len(unknown) == 1 else "haben"} keine Spielwerte '
                                          '(nicht in der Monsterliste): Solche Figuren können weder handeln noch '
                                          'angegriffen werden.', unknown.values()))

    origins = starts + list(heroes.values())
    if not origins:
        issues.append(_issue(HINT, 'Keine Startfelder: Die Helden müssen in der Sitzung von Hand platziert werden. '
                                   'Startfelder gibt es unter „Gegenstände“ im Bereich „Wege & Gefahren“.'))
    else:
        if party and len(starts) + len(heroes) < len(party):
            issues.append(_issue(WARNING, f'{len(starts)} Startfelder für {len(party)} Helden: '
                                          'Nicht alle Helden finden einen Platz.', starts))
        reach = _reachable(tiles, origins)
        cut_off = {n: p for n, p in enemies.items() if p not in reach}
        if cut_off and _passable_somewhere(tiles, cut_off.values()):
            issues.append(_issue(WARNING, f'{_names(cut_off)} {"ist" if len(cut_off) == 1 else "sind"} von den '
                                          'Startfeldern aus nicht erreichbar (abgeschlossener Bereich ohne Tür).',
                                 cut_off.values()))
        lost_starts = [p for p in starts if p not in _reachable(tiles, starts[:1])] if len(starts) > 1 else []
        if lost_starts:
            issues.append(_issue(HINT, 'Die Startfelder liegen in getrennten Bereichen; die Gruppe beginnt aufgeteilt.',
                                 lost_starts))
    if not enemies:
        issues.append(_issue(HINT, 'Noch keine Gegner auf der Karte. Sie lassen sich auch später in der Sitzung '
                                   'hinzufügen.'))
    if max(rows, cols) > LARGE_MAP:
        issues.append(_issue(HINT, f'Große Karte ({rows} × {cols} Felder): Auf Handys werden die Felder sehr klein; '
                                   'zum Spielen zoomen und die Karte verschieben.'))
    order = {ERROR: 0, WARNING: 1, HINT: 2}
    issues.sort(key=lambda i: order[i['severity']])
    return issues


def _passable_somewhere(tiles, positions):
    """Nur melden, wenn die Figur selbst auf begehbarem Grund steht (Wand-Fälle meldet blocked)."""
    return any(_passable(tiles.get(p)) for p in positions)


def blocking_issues(issues):
    return [i for i in issues if i['severity'] in (ERROR, WARNING)]


def apply_fix(map_data, fix):
    """Schnellkorrektur zu einem Befund. 'scale': Maßstab so setzen, dass ein Feld 1,5 m misst."""
    if fix == 'scale':
        map_data[KEY] = combat_scale(map_data['rows'], map_data['cols'])
        return 'Maßstab angepasst: Jedes Feld misst jetzt 1,5 m (5 Fuß).'
    raise ValueError('Unbekannte Korrektur.')


def place_party_on_starts(map_data, names, is_placed):
    """Setzt Helden ohne Platz auf freie Startfelder. Liefert [(Name, Feld)] der gesetzten Helden."""
    tiles = (map_data or {}).get('tiles') or {}
    free = [p for p in start_tiles(map_data) if not tiles[p].get('object')]
    placed = []
    for name in names:
        if not free:
            break
        if is_placed(name):
            continue
        pos = free.pop(0)
        tiles[pos]['object'] = name
        placed.append((name, pos))
    return placed
