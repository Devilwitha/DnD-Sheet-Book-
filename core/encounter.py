"""Schwierigkeit einer Begegnung (D&D 5e, Spielleiterhandbuch 2014), ohne Kivy.

Jeder Held hat je nach Stufe eine EP-Schwelle für leicht, mittel, schwer und tödlich; die Schwellen der Gruppe
sind die Summe. Die EP der Gegner werden zusammengezählt und je nach Anzahl der Gegner vervielfacht, weil
viele Gegner gefährlicher sind als ihre EP zeigen. Kleine Gruppen (unter drei Helden) rechnen eine Stufe
höher, große (ab sechs) eine Stufe niedriger. Die Werte sind Spielzahlen; der Text ist eigener.

  difficulty(hero_levels, monster_xps)   Bewertung als dict (siehe dort)
"""
from core.experience import number

# Stufe: (leicht, mittel, schwer, tödlich) in EP je Held
THRESHOLDS = {
    1: (25, 50, 75, 100), 2: (50, 100, 150, 200), 3: (75, 150, 225, 400), 4: (125, 250, 375, 500),
    5: (250, 500, 750, 1100), 6: (300, 600, 900, 1400), 7: (350, 750, 1100, 1700), 8: (450, 900, 1400, 2100),
    9: (550, 1100, 1600, 2400), 10: (600, 1200, 1900, 2800), 11: (800, 1600, 2400, 3600),
    12: (1000, 2000, 3000, 4500), 13: (1100, 2200, 3400, 5100), 14: (1250, 2500, 3800, 5700),
    15: (1400, 2800, 4300, 6400), 16: (1600, 3200, 4800, 7200), 17: (2000, 3900, 5900, 8800),
    18: (2100, 4200, 6300, 9500), 19: (2400, 4900, 7300, 10900), 20: (2800, 5700, 8500, 12700),
}
RATINGS = ('trivial', 'easy', 'medium', 'hard', 'deadly')
LABELS = {'trivial': 'Sehr leicht', 'easy': 'Leicht', 'medium': 'Mittel', 'hard': 'Schwer', 'deadly': 'Tödlich'}
HINTS = {
    'trivial': 'Kaum eine Gefahr; die Helden verbrauchen fast nichts.',
    'easy': 'Die Helden gewinnen ohne Mühe, vielleicht mit ein paar Kratzern.',
    'medium': 'Ein paar bange Momente; die Helden gewinnen meist ohne Verluste, brauchen danach aber Heilung.',
    'hard': 'Es kann übel ausgehen: Schwache Helden können fallen, und manch einer muss sich zurückziehen.',
    'deadly': 'Lebensgefahr! Ohne gute Taktik und etwas Glück kann ein Held sterben oder die Gruppe unterliegen.',
}
# Faktoren für die Anzahl der Gegner: 1, 2, 3–6, 7–10, 11–14, 15+ (davor/danach für kleine/große Gruppen)
STEPS = (0.5, 1, 1.5, 2, 2.5, 3, 4, 5)
_COUNT_STEP = ((1, 1), (2, 2), (6, 3), (10, 4), (14, 5))


def _level(value):
    return value if type(value) is int and 1 <= value <= 20 else None


def _xp(value):
    return value if type(value) is int and 0 <= value <= 10 ** 7 else 0


def multiplier(monsters, heroes):
    """Faktor auf die EP der Gegner nach Anzahl der Gegner und Größe der Gruppe."""
    if monsters < 1:
        return 1
    step = next((s for limit, s in _COUNT_STEP if monsters <= limit), 6)
    if heroes < 3:
        step += 1
    elif heroes >= 6:
        step -= 1
    return STEPS[max(0, min(len(STEPS) - 1, step))]


def party_thresholds(hero_levels):
    """Summe der Schwellen aller Helden: (leicht, mittel, schwer, tödlich)."""
    levels = [lvl for lvl in map(_level, hero_levels) if lvl]
    return tuple(sum(THRESHOLDS[lvl][i] for lvl in levels) for i in range(4))


def difficulty(hero_levels, monster_xps):
    """Bewertung der Begegnung.

    Liefert {'rating', 'label', 'hint', 'heroes', 'monsters', 'xp', 'multiplier', 'adjusted', 'thresholds',
    'next'}: rating aus RATINGS, xp = Summe der Gegner-EP (die die Helden bekommen), adjusted = xp × Faktor
    (nur zum Einschätzen), thresholds = Schwellen der Gruppe, next = (Bewertung, fehlende EP) bis zur nächsten
    Stufe oder None. Ohne Helden ist rating None.
    """
    levels = [lvl for lvl in map(_level, hero_levels) if lvl]
    xps = [_xp(x) for x in monster_xps]
    total = sum(xps)
    factor = multiplier(len(xps), len(levels))
    adjusted = int(total * factor)
    thresholds = party_thresholds(levels)
    out = {'heroes': len(levels), 'monsters': len(xps), 'xp': total, 'multiplier': factor, 'adjusted': adjusted,
           'thresholds': thresholds, 'rating': None, 'label': 'Keine Helden', 'hint': '', 'next': None}
    if not levels:
        return out
    reached = sum(1 for limit in thresholds if adjusted >= limit)
    rating = RATINGS[reached]
    out.update(rating=rating, label=LABELS[rating], hint=HINTS[rating])
    if reached < 4:
        out['next'] = (LABELS[RATINGS[reached + 1]], thresholds[reached] - adjusted)
    return out


def summary(result):
    """Mehrzeiliger Text für die Anzeige."""
    if result['rating'] is None:
        return 'Noch keine Helden in der Sitzung: Die Schwierigkeit hängt von ihren Stufen ab.'
    easy, medium, hard, deadly = (number(t) for t in result['thresholds'])
    lines = [f"{result['label']}: {result['hint']}",
             '',
             f"Gegner: {result['monsters']} mit zusammen {number(result['xp'])} EP",
             f"Angepasst (× {str(result['multiplier']).replace('.', ',')} für die Anzahl): "
             f"{number(result['adjusted'])} EP",
             f"Schwellen für {result['heroes']} {'Held' if result['heroes'] == 1 else 'Helden'}: "
             f"leicht {easy} · mittel {medium} · schwer {hard} · tödlich {deadly}"]
    if result['next']:
        label, missing = result['next']
        lines.append(f'Bis „{label}“ fehlen {number(missing)} EP (angepasst).')
    return '\n'.join(lines)
