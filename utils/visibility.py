"""Sichtlinien auf der Spielkarte: Wände und geschlossene Türen verdecken Figuren und Felder.

Eine Linie verläuft von Feldmitte zu Feldmitte. Jedes Feld, das sie dazwischen schneidet, muss durchsichtig sein.
Streift sie genau eine Ecke, ist die Sicht nur verdeckt, wenn beide Felder an der Ecke undurchsichtig sind. Die
Prüfung ist symmetrisch: Sieht A das Feld von B, sieht B auch das Feld von A. Darauf bauen Angriffe auf, denn
wer ein Ziel sehen kann, kann es auch angreifen.

Fehlende Felder (Spielergeräte kennen nur erkundete Felder) gelten als undurchsichtig.
"""


def blocks_sight(tile):
    """Wand oder geschlossene Tür (in einer Tür, in der eine Figur steht, ist sie offen)? Figuren und Gegenstände
    verdecken die Sicht nicht."""
    if not isinstance(tile, dict):
        return True
    kind = tile.get('type')
    return kind == 'Wall' or (kind == 'Door' and not tile.get('open') and not tile.get('object'))


def _tiles(map_or_tiles):
    if isinstance(map_or_tiles, dict) and isinstance(map_or_tiles.get('tiles'), dict):
        return map_or_tiles['tiles']
    return map_or_tiles if isinstance(map_or_tiles, dict) else {}


def _steps(a, b):
    """Felder zwischen a und b (ohne beide Endfelder) in Laufrichtung; Eckpunkte als ('corner', p, q)."""
    r0, c0 = a
    r1, c1 = b
    dr, dc = abs(r1 - r0), abs(c1 - c0)
    sr = 1 if r1 > r0 else -1
    sc = 1 if c1 > c0 else -1
    r, c, i, j = r0, c0, 0, 0
    while i < dr or j < dc:
        # Nächste Zeilengrenze bei (2i+1)/(2dr), nächste Spaltengrenze bei (2j+1)/(2dc) der Strecke.
        row_t, col_t = (2 * i + 1) * dc, (2 * j + 1) * dr
        if row_t == col_t:
            yield ('corner', (r + sr, c), (r, c + sc), (r + sr, c + sc) == (r1, c1))
            r, c, i, j = r + sr, c + sc, i + 1, j + 1
        elif row_t < col_t:
            r, i = r + sr, i + 1
        else:
            c, j = c + sc, j + 1
        if (r, c) != (r1, c1):
            yield (r, c)


def line_of_sight(map_or_tiles, a, b):
    """Können sich die Felder a und b sehen? Endfelder selbst dürfen undurchsichtig sein (Wände sieht man)."""
    tiles = _tiles(map_or_tiles)
    a, b = tuple(a), tuple(b)
    if a == b:
        return True
    wall_end = blocks_sight(tiles.get(b))
    for step in _steps(a, b):
        if step[0] == 'corner':
            if step[3] and wall_end:
                continue  # Raumecken: Die Wand selbst ist zu sehen, auch wenn die Linie ihre Ecke trifft.
            if blocks_sight(tiles.get(step[1])) and blocks_sight(tiles.get(step[2])):
                return False
        elif blocks_sight(tiles.get(step)):
            return False
    return True


def _neighbours8(r, c):
    return ((r - 1, c - 1), (r - 1, c), (r - 1, c + 1), (r, c - 1), (r, c + 1), (r + 1, c - 1), (r + 1, c),
            (r + 1, c + 1))


def visible_from(map_or_tiles, origin):
    """Alle Felder, die von origin aus zu sehen sind (einschließlich der Wände am Rand)."""
    tiles = _tiles(map_or_tiles)
    origin = tuple(origin)
    if origin not in tiles:
        return set()
    if not any(blocks_sight(t) for t in tiles.values()):
        return set(tiles)
    # Nur Felder, die über durchsichtige Felder (8er-Nachbarschaft) erreichbar sind, kommen in Frage.
    region, stack = {origin}, [origin]
    while stack:
        here = stack.pop()
        for pos in _neighbours8(*here):
            if pos not in region and pos in tiles and not blocks_sight(tiles[pos]):
                region.add(pos)
                stack.append(pos)
    candidates = set(region)
    for pos in region:
        candidates.update(p for p in _neighbours8(*pos) if p in tiles)
    return {pos for pos in candidates if line_of_sight(tiles, origin, pos)}


def party_view(map_or_tiles, origins):
    """Gemeinsame Sicht mehrerer Figuren (alle Helden teilen, was einer von ihnen sieht)."""
    seen = set()
    for origin in origins:
        if origin is not None:
            seen |= visible_from(map_or_tiles, origin)
    return seen
