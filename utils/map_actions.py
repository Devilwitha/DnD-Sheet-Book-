"""Shared map geometry and user-facing action results."""
import heapq

from utils.map_templates import item_label, tile_blocks


def _dijkstra(map_data, start, profile=None, budget=None, goal=None, limit=None):
    """Wegsuche mit Geländekosten (core/terrain.py). Bei gleichen Kosten wie eine Breitensuche (gleiche Wege).
    Liefert (Kosten je Feld, Vorgänger)."""
    from core.terrain import Costs
    costs = Costs(map_data, profile)
    seen, parent = {start: 0}, {start: None}
    queue, counter = [(0, 0, start)], 1
    while queue:
        cost, _n, current = heapq.heappop(queue)
        if current == goal:
            break
        if cost > seen[current]:
            continue  # schon günstiger erreicht
        for pos in _neighbours(*current):
            step = costs.step(current, pos)
            if step is None:
                continue
            total = cost + step
            if (budget is not None and total > budget) or total >= seen.get(pos, total + 1):
                continue
            seen[pos], parent[pos] = total, current
            if limit is not None and len(seen) >= limit:
                return seen, parent
            heapq.heappush(queue, (total, counter, pos))
            counter += 1
    return seen, parent


def reachable_tiles(map_data, start, budget, profile=None):
    """{Feld: Bewegungskosten} aller Felder, die mit ``budget`` Feldern Bewegung erreichbar sind (ohne Start).
    ``profile``: Bewegungsprofil der Figur (core/terrain.profile_for) für Fliegen, Schwimmen usw."""
    tiles = (map_data or {}).get('tiles', {})
    if start not in tiles or budget <= 0:
        return {}
    seen, _parent = _dijkstra(map_data, start, profile, budget=budget)
    seen.pop(start, None)
    return seen


def path_cost(map_data, path, profile=None):
    """Bewegungskosten eines Wegs (Liste von Feldern); None, wenn ein Schritt nicht geht."""
    from core.terrain import Costs
    return Costs(map_data, profile).walk(list(path))


FURNITURE_LABELS = {'table': 'Tisch', 'chair': 'Stuhl', 'chest': 'Truhe', 'bed': 'Bett', 'barrel': 'Fass',
                    'bookcase': 'Bücherregal'}


def furniture_label(kind):
    """Deutscher Name eines Gegenstands aus dem Karteneditor (Table, Chest, brazier, …)."""
    return item_label(kind)


def chebyshev(a, b):
    """Abstand in Feldern, diagonale Nachbarn zählen als 1 (Reichweite von Angriffen)."""
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def _neighbours(row, col):
    return ((row + 1, col), (row - 1, col), (row, col + 1), (row, col - 1))


def find_path(map_data, start, goal, profile=None):
    """Günstigster Weg (4er-Nachbarschaft, mit Geländekosten) von start nach goal inklusive beider Felder, sonst []."""
    tiles = (map_data or {}).get('tiles', {})
    if start not in tiles or goal not in tiles:
        return []
    if start == goal:
        return [start]
    _seen, parent = _dijkstra(map_data, start, profile, goal=goal)
    if goal not in parent:
        return []
    path = [goal]
    while parent[path[-1]] is not None:
        path.append(parent[path[-1]])
    return path[::-1]


def distance_field(map_data, origin, limit=4096, profile=None):
    """Bewegungskosten von origin zu jedem erreichbaren Feld; Figuren und Möbel blockieren."""
    tiles = (map_data or {}).get('tiles', {})
    if origin not in tiles:
        return {}
    seen, _parent = _dijkstra(map_data, origin, profile, limit=limit)
    return seen


_REASONS = {
    'Cannot move out of turn.': 'Diese Figur ist gerade nicht am Zug.',
    'Cannot attack out of turn.': 'Diese Figur ist gerade nicht am Zug.',
    'No map loaded.': 'Zuerst eine Karte laden.',
    'Invalid target position.': 'Ungültiges Zielfeld.',
    'Target out of bounds.': 'Das Ziel liegt außerhalb der Karte.',
    'Target tile does not exist.': 'Dieses Feld existiert nicht.',
    'Target is a wall.': 'Eine Wand blockiert dieses Feld.',
    'Target is occupied.': 'Dieses Feld ist bereits besetzt.',
    'Target is blocked by furniture.': 'Ein Gegenstand blockiert dieses Feld.',
    'Target is blocked by a wall spell.': 'Eine magische Wand blockiert dieses Feld.',
    'Target not reachable with remaining movement.': 'Dieses Feld ist mit der übrigen Bewegung nicht erreichbar.',
    'No attacks left.': 'Für diesen Zug sind keine Angriffe mehr übrig.',
    'Attacker or target not found.': 'Angreifer oder Ziel ist nicht in der Sitzung vorhanden.',
    'Cannot attack self.': 'Wähle eine andere Figur als Ziel.',
    'Attacker or target not on map.': 'Angreifer und Ziel müssen auf der Karte stehen.',
    'Target out of range.': 'Das Ziel liegt außerhalb der Waffenreichweite.',
    'No line of sight.': 'Keine Sichtlinie: Eine Wand oder geschlossene Tür ist im Weg.',
    'Invalid attack roll.': 'Ungültiger Angriffswurf.',
    'Invalid damage roll.': 'Ungültiger Schadenswurf.',
}


def action_reason(reason):
    return _REASONS.get(reason, reason or 'Aktion nicht möglich.')


def attack_result_text(attacker, target, result, show_hp=True):
    """Ergebnistext eines Angriffs. show_hp=False für Spielergeräte: Lebenspunkte sieht nur die Spielleitung."""
    if not result.get('success'):
        return action_reason(result.get('reason'))
    detail = (result.get('roll_detail', '') + '\n') if result.get('roll_detail') else ''
    if not result.get('hit'):
        return detail + f'{attacker} verfehlt {target}.'
    remaining = f" {result['target_hp']} LP verbleiben." if show_hp else ''
    suffix = (' 0 TP – Figur bleibt auf der Karte; Zustand beim DM klären.' if result.get('incapacitated')
              else ' Ziel besiegt.' if result.get('defeated') else remaining)
    if result.get('critical'):
        detail += 'Kritischer Treffer.\n'
    dtype = result.get('damage_type')
    damage = f"{result['damage']} {dtype}-Schaden" if dtype else f"{result['damage']} Schaden"
    notes = f" ({'; '.join(result['notes'])})" if result.get('notes') else ''
    return detail + f"{attacker} trifft {target}: {damage}{notes}." + suffix
