"""Beschwörungen: Kreaturen, die als Verbündete auf der Karte erscheinen (Tiere herbeizaubern, Tote beleben …).

Die Werte kommen aus enemies.json (englische SRD-Namen wie bei allen Gegnern, damit die Bilder passen); der
Treue Hund und belebte Gegenstände haben eigene Werte. Beschworene Kreaturen sind Gegnerfiguren der Fraktion
„verbündet“ mit dem Feld ``summon`` ({'by': Zaubernder, 'spell': Zauber, 'passive', 'untouchable'})."""

MAX_SUMMONS = 16  # mehr Figuren auf einmal passen selten auf die Karte

# Zauber -> Varianten (Monster in enemies.json, Anzahl auf dem Grundgrad, deutscher Name, Herausforderungsgrad)
TABLES = {
    'Tiere herbeizaubern': (
        ('Giant Boar', 1, 'Riesenkeiler', 'HG 2'), ('Polar Bear', 1, 'Eisbär', 'HG 2'),
        ('Saber-Toothed Tiger', 1, 'Säbelzahntiger', 'HG 2'), ('Dire Wolf', 2, 'Schreckenswolf', 'HG 1'),
        ('Brown Bear', 2, 'Braunbär', 'HG 1'), ('Giant Spider', 2, 'Riesenspinne', 'HG 1'),
        ('Giant Eagle', 2, 'Riesenadler', 'HG 1'), ('Black Bear', 4, 'Schwarzbär', 'HG 1/2'),
        ('Ape', 4, 'Menschenaffe', 'HG 1/2'), ('Wolf', 8, 'Wolf', 'HG 1/4'), ('Panther', 8, 'Panther', 'HG 1/4'),
        ('Giant Wolf Spider', 8, 'Riesenwolfsspinne', 'HG 1/4')),
    'Niedere Elementare herbeizaubern': (
        ('Azer', 1, 'Azer', 'HG 2'), ('Gargoyle', 1, 'Gargyl', 'HG 2'), ('Magma Mephit', 4, 'Magmamephit', 'HG 1/2'),
        ('Ice Mephit', 4, 'Eismephit', 'HG 1/2'), ('Dust Mephit', 4, 'Staubmephit', 'HG 1/2'),
        ('Magmin', 4, 'Magmin', 'HG 1/2'), ('Steam Mephit', 8, 'Dampfmephit', 'HG 1/4')),
    'Waldwesen herbeizaubern': (
        ('Sea Hag', 1, 'Meervettel', 'HG 2'), ('Dryad', 2, 'Dryade', 'HG 1'), ('Satyr', 4, 'Satyr', 'HG 1/2'),
        ('Blink Dog', 8, 'Blinkhund', 'HG 1/4'), ('Sprite', 8, 'Feengeist', 'HG 1/4')),
    'Elementar herbeizaubern': (
        ('Air Elemental', 1, 'Luftelementar', 'HG 5'), ('Earth Elemental', 1, 'Erdelementar', 'HG 5'),
        ('Fire Elemental', 1, 'Feuerelementar', 'HG 5'), ('Water Elemental', 1, 'Wasserelementar', 'HG 5')),
    'Fee herbeizaubern': (
        ('Green Hag', 1, 'Grüne Vettel', 'HG 3'), ('Mammoth', 1, 'Feengeist als Mammut', 'HG 6'),
        ('Triceratops', 1, 'Feengeist als Triceratops', 'HG 5'), ('Elephant', 1, 'Feengeist als Elefant', 'HG 4')),
    'Tote beleben': (('Skeleton', 1, 'Skelett', ''), ('Zombie', 1, 'Zombie', '')),
    'Untote erschaffen': (('Ghoul', 3, 'Ghul', ''), ('Ghast', 2, 'Ghast', 'ab Grad 8'),
                          ('Wight', 2, 'Grabunhold', 'ab Grad 8')),
    'Ross finden': (('Warhorse', 1, 'Schlachtross', ''), ('Pony', 1, 'Pony', ''), ('Mastiff', 1, 'Mastiff', '')),
    'Vertrauten finden': (('Owl', 1, 'Eule', ''), ('Cat', 1, 'Katze', ''), ('Bat', 1, 'Fledermaus', ''),
                          ('Hawk', 1, 'Falke', ''), ('Raven', 1, 'Rabe', ''), ('Spider', 1, 'Spinne', '')),
    'Phantomross': (('Riding Horse', 1, 'Phantomross', ''),),
    'Riesisch Insect': (('Giant Centipede', 10, 'Riesentausendfüßler', ''), ('Giant Spider', 3, 'Riesenspinne', ''),
                        ('Giant Wasp', 5, 'Riesenwespe', ''), ('Giant Scorpion', 1, 'Riesenskorpion', '')),
    'Conjure Celestisch': (('Couatl', 1, 'Couatl', 'HG 4'), ('Pegasus', 1, 'Pegasus', 'HG 2'),
                           ('Unicorn', 1, 'Einhorn', 'HG 5, nur auf Grad 9')),
}
# Mehr Kreaturen auf höherem Grad: Grad -> Faktor
MULTIPLY = {'Tiere herbeizaubern': {5: 2, 7: 3, 9: 4}, 'Niedere Elementare herbeizaubern': {6: 2, 8: 3},
            'Waldwesen herbeizaubern': {6: 2, 8: 3}}
PASSIVE = ('Vertrauten finden', 'Phantomross')  # greifen nicht an
SINGLE = ('Vertrauten finden', 'Ross finden', 'Phantomross', 'Treuer Hund')  # neues Wirken ersetzt das alte
# Gegenstände beleben: Größe -> (Beschriftung, TP, RK, Angriff, Schaden, zählt als Gegenstände)
ANIMATED = {
    'winzig': ('Winzig', 20, 18, 8, '1d4+4', 1), 'klein': ('Klein', 25, 16, 6, '1d8+2', 1),
    'mittelgross': ('Mittelgroß', 40, 13, 5, '2d6+1', 2), 'gross': ('Groß', 50, 10, 6, '2d10+2', 4),
    'riesig': ('Riesig', 80, 10, 8, '2d12+4', 8)}
CUSTOM = ('Treuer Hund', 'Gegenstände beleben')


def _pretty(dice):
    return dice.replace('d', 'W')


def options(spell):
    """Auswahl beim Wirken: (Schlüssel, „Name: Anzahl …“)."""
    if spell == 'Gegenstände beleben':
        return tuple((key, f'{label}: {10 // count} Stück, Angriff +{hit}, {_pretty(dmg)} Wucht')
                     for key, (label, _hp, _ac, hit, dmg, count) in ANIMATED.items())
    if spell == 'Tote beleben':
        return tuple((key, f'{german}: 1, je höherem Grad 2 mehr') for key, _n, german, _cr in TABLES[spell])
    if spell == 'Untote erschaffen':
        return (('Ghoul', 'Ghul: 3, je höherem Grad 1 mehr'), ('Ghast', 'Ghast: ab Grad 8, 2 (Grad 9: 3)'),
                ('Wight', 'Grabunhold: ab Grad 8, 2 (Grad 9: 3)'))
    out = []
    for key, count, german, cr in TABLES.get(spell, ()):
        detail = ', '.join(p for p in (f'{count} ×' if count > 1 else '', cr) if p)
        out.append((key, f'{german} ({key})' + (f': {detail}' if detail else '')))
    return tuple(out)


def count(spell, option, slot, base_level):
    """Anzahl der Kreaturen für Variante und Zauberplatz (höchstens MAX_SUMMONS). ValueError, wenn es die Variante
    auf diesem Grad nicht gibt."""
    slot = max(int(slot or base_level), base_level)
    if spell == 'Gegenstände beleben':
        size = ANIMATED[option][5]
        return max(1, min(MAX_SUMMONS, (10 + 2 * (slot - base_level)) // size))
    if spell == 'Tote beleben':
        return min(MAX_SUMMONS, 1 + 2 * (slot - base_level))
    if spell == 'Untote erschaffen':
        if option == 'Ghoul':
            return 3 + (slot - base_level)
        if slot < 8:
            raise ValueError('Ghast und Grabunhold gibt es erst ab Grad 8.')
        return 2 if slot == 8 else 3
    if spell == 'Conjure Celestisch' and option == 'Unicorn' and slot < 9:
        raise ValueError('Ein Himmlischer mit HG 5 erscheint erst auf Grad 9.')
    base = next((n for key, n, _g, _cr in TABLES.get(spell, ()) if key == option), 1)
    factor = max([f for lv, f in MULTIPLY.get(spell, {}).items() if slot >= lv] + [1])
    return min(MAX_SUMMONS, base * factor)


def german(spell, option):
    return next((g for key, _n, g, _cr in TABLES.get(spell, ()) if key == option), option)


def creatures(spell, option, slot, base_level, caster_bonus=0):
    """[(Grundname, Werte wie in enemies.json)] für die Beschwörung. ValueError bei unbekannten Kreaturen."""
    from copy import deepcopy

    from utils.data_manager import ENEMY_DATA
    if spell == 'Treuer Hund':  # unsichtbarer Wachhund: beißt mit deinem Zauberangriff
        data = {'hp': 10, 'ac': 14, 'speed': 0, 'type': 'celestial', 'size': 'Medium', 'senses': {'truesight': 6},
                'attacks': [{'name': 'Biss', 'to_hit': int(caster_bonus), 'damage': '4d8', 'type': 'Stich',
                             'range': 1, 'magical': True}]}
        return [('Treuer Hund', data)]
    if spell == 'Gegenstände beleben':
        label, hp, ac, hit, dmg, _size = ANIMATED[option]
        data = {'hp': hp, 'ac': ac, 'speed': 30, 'type': 'construct', 'size': label,
                'attacks': [{'name': 'Hieb', 'to_hit': hit, 'damage': dmg, 'type': 'Wucht', 'range': 1,
                             'magical': True}]}
        return [('Gegenstand', deepcopy(data)) for _ in range(count(spell, option, slot, base_level))]
    if option not in ENEMY_DATA:
        raise ValueError(f'{option} fehlt in der Monsterliste.')
    data = ENEMY_DATA[option]
    return [(option, deepcopy(data)) for _ in range(count(spell, option, slot, base_level))]


def describe(spell, slot, base_level, concentration):
    """Kurztext für das Auswahlfenster."""
    parts = ['erscheinen als Verbündete beim Zielfeld und handeln direkt nach dir']
    factor = max([f for lv, f in MULTIPLY.get(spell, {}).items() if (slot or base_level) >= lv] + [1])
    if factor > 1:
        parts.append(f'{factor}-fache Anzahl auf diesem Grad')
    if spell == 'Treuer Hund':
        parts = ['unsichtbarer Wachhund: unangreifbar, beißt Gegner neben sich (4W8 Stich mit deinem Zauberangriff)']
    if spell in PASSIVE:
        parts.append('greift nicht an')
    if concentration:
        parts.append('verschwinden, wenn die Konzentration endet')
    return ', '.join(parts)


def summon_of(figure):
    """Beschwörungsdaten einer Figur oder {}."""
    value = getattr(figure, 'summon', None)
    return value if isinstance(value, dict) else {}


def normalize(raw):
    """Feld ``summon`` aus Spielständen prüfen; {} bei ungültigen Werten."""
    if not isinstance(raw, dict) or not isinstance(raw.get('spell'), str) or not 0 < len(raw['spell']) <= 60:
        return {}
    out = {'spell': raw['spell']}
    if isinstance(raw.get('by'), str) and 0 < len(raw['by']) <= 120:
        out['by'] = raw['by']
    for flag in ('passive', 'untouchable'):
        if raw.get(flag) is True:
            out[flag] = True
    return out
