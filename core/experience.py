"""Erfahrungspunkte (EP) und Stufengrenzen nach SRD 5.1."""

# EP, ab denen eine Stufe erreicht ist (Index 0 = Stufe 1)
THRESHOLDS = (0, 300, 900, 2700, 6500, 14000, 23000, 34000, 48000, 64000,
              85000, 100000, 120000, 140000, 165000, 195000, 225000, 265000, 305000, 355000)
MAX_XP = 10 ** 7


def _xp(value):
    return value if type(value) is int and 0 <= value <= MAX_XP else 0


def level_for(xp):
    """Stufe, die diese EP erlauben (1 bis 20)."""
    xp = _xp(xp)
    return max(level for level, need in enumerate(THRESHOLDS, start=1) if xp >= need)


def next_threshold(level):
    """EP für die nächste Stufe oder None ab Stufe 20."""
    return THRESHOLDS[level] if 1 <= level < len(THRESHOLDS) else None


def can_level_up(character):
    level = int(getattr(character, 'level', 1) or 1)
    need = next_threshold(level)
    return need is not None and _xp(getattr(character, 'experience', 0)) >= need


def progress_text(character):
    """'350 / 900 EP' oder '360000 EP (höchste Stufe)'. Zahlen mit Tausenderpunkt."""
    xp = _xp(getattr(character, 'experience', 0))
    need = next_threshold(int(getattr(character, 'level', 1) or 1))
    if need is None:
        return f'{number(xp)} EP (höchste Stufe)'
    return f'{number(xp)} / {number(need)} EP'


def number(value):
    return f'{value:,}'.replace(',', '.')


def award(character, amount):
    """EP gutschreiben (auch negativ zum Korrigieren, nie unter 0). Liefert die Meldung."""
    if type(amount) is not int or abs(amount) > MAX_XP:
        raise ValueError('Bitte eine ganze Zahl eingeben.')
    before = _xp(getattr(character, 'experience', 0))
    character.experience = max(0, min(MAX_XP, before + amount))
    message = f'{character.name}: {amount:+d} EP, jetzt {number(character.experience)} EP.'
    if can_level_up(character):
        message += f' Genug für Stufe {int(character.level) + 1}: Stufenaufstieg möglich.'
    return message


def split(total, count):
    """Gleichmäßig aufteilen (abgerundet), wie es das Spielerhandbuch vorschlägt."""
    if type(total) is not int or total < 0 or type(count) is not int or count < 1:
        raise ValueError('Ungültige Aufteilung.')
    return total // count


def distribute(heroes, total):
    """EP gleichmäßig auf Helden verteilen, ohne die Originale zu ändern. Liefert (Anteil, [(Kopie, Meldung)])."""
    import copy
    heroes = list(heroes)
    share = split(total, len(heroes))
    changes = []
    for hero in heroes:
        changed = copy.deepcopy(hero)
        changes.append((changed, award(changed, share)))
    return share, changes
