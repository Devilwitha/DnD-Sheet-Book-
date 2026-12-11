"""Unterwegs: Orientierung (Verirren) und Zufallsbegegnungen, eigene Fassung. Ohne Kivy.

Orientierung  Abseits von Straßen und Pfaden würfelt der beste Kundschafter an jedem Reisetag Weisheit (Überleben)
              gegen den SG der Gegend: offenes Grasland 5; Hügel, Wüste und Arktis 10; Wald, Sumpf und Gebirge 15.
              Langsames Tempo gibt +5, schnelles −5. Mit einer guten Karte oder freier Sicht auf Sonne und Sterne
              würfelt er mit Vorteil. Misslingt der Wurf, läuft die Gruppe 1W6 Stunden in die falsche Richtung, ehe
              sie es merkt: Diese Stunden bringen sie dem Ziel nicht näher.
Begegnungen   Je Reisetag und je Nacht ein W20; ab der Schwelle der Gefahrenstufe (gering 20, mittel 18, hoch 15)
              kommt es zu einer Begegnung. Die App schlägt Gegner aus der Gegend vor, die zur Gruppe passen: mit 1–2
              auf einem W6 leicht, 3–5 mittel, 6 schwer (Schwellen aus core/encounter.py). Die Vorschläge sieht nur
              die Spielleitung.
"""
import random

from core import encounter

# Schlüssel: (Name, SG zum Orientieren oder None, mögliche Gegner aus den Werteblöcken)
REGIONS = {
    'strasse': ('Straße', None, (
        'Bandit', 'Guard', 'Thug', 'Scout', 'Wolf', 'Gnoll', 'Orc', 'Hobgoblin', 'Bugbear', 'Bandit Captain',
        'Ogre', 'Veteran', 'Knight', 'Werewolf, Human Form', 'Troll', 'Hill Giant', 'Mage', 'Assassin')),
    'grasland': ('Grasland', 5, (
        'Jackal', 'Hyena', 'Blood Hawk', 'Axe Beak', 'Elk', 'Boar', 'Wolf', 'Gnoll', 'Lion', 'Giant Hyena',
        'Centaur', 'Ankheg', 'Griffon', 'Hippogriff', 'Bulette', 'Triceratops', 'Gorgon', 'Chimera')),
    'huegel': ('Hügel', 10, (
        'Goblin', 'Giant Goat', 'Hobgoblin', 'Orc', 'Worg', 'Bugbear', 'Dire Wolf', 'Ogre', 'Hippogriff',
        'Griffon', 'Manticore', 'Ettin', 'Hill Giant', 'Wyvern', 'Stone Giant')),
    'wueste': ('Wüste', 10, (
        'Jackal', 'Vulture', 'Scorpion', 'Poisonous Snake', 'Giant Lizard', 'Giant Poisonous Snake', 'Gnoll',
        'Dust Mephit', 'Giant Hyena', 'Giant Scorpion', 'Blue Dragon Wyrmling', 'Mummy', 'Lamia', 'Gorgon',
        'Young Brass Dragon')),
    'arktis': ('Arktis', 10, (
        'Tribal Warrior', 'Ice Mephit', 'Berserker', 'Polar Bear', 'Saber-Toothed Tiger', 'White Dragon Wyrmling',
        'Winter Wolf', 'Mammoth', 'Young White Dragon', 'Frost Giant')),
    'wald': ('Wald', 15, (
        'Giant Wolf Spider', 'Wolf', 'Boar', 'Goblin', 'Black Bear', 'Bandit', 'Brown Bear', 'Dire Wolf',
        'Giant Spider', 'Dryad', 'Ettercap', 'Awakened Tree', 'Green Dragon Wyrmling', 'Owlbear', 'Phase Spider',
        'Green Hag', 'Shambling Mound', 'Young Green Dragon')),
    'sumpf': ('Sumpf', 15, (
        'Giant Frog', 'Stirge', 'Constrictor Snake', 'Lizardfolk', 'Crocodile', 'Swarm of Insects', 'Giant Toad',
        'Ghoul', "Will-o'-Wisp", 'Black Dragon Wyrmling', 'Green Hag', 'Shambling Mound', 'Giant Crocodile',
        'Troll', 'Young Black Dragon', 'Hydra')),
    'gebirge': ('Gebirge', 15, (
        'Giant Goat', 'Blood Hawk', 'Orc', 'Giant Eagle', 'Harpy', 'Griffon', 'Ogre', 'Red Dragon Wyrmling',
        'Manticore', 'Ettin', 'Wyvern', 'Stone Giant', 'Chimera', 'Frost Giant')),
}
DANGER = {'keine': None, 'gering': 20, 'mittel': 18, 'hoch': 15}  # W20 ab diesem Wert: Begegnung
DANGER_LABELS = {'keine': 'Keine Begegnungen', 'gering': 'Gering (20)', 'mittel': 'Mittel (18–20)',
                 'hoch': 'Hoch (15–20)'}
PACE_BONUS = {'schnell': -5, 'normal': 0, 'langsam': 5}
MAX_GROUP = 8
RATING_DIE = {1: 'easy', 2: 'easy', 3: 'medium', 4: 'medium', 5: 'medium', 6: 'hard'}


def region_label(region):
    return REGIONS[region][0]


def nav_dc(region):
    return REGIONS[region][1]


def navigate(navigator, bonus, region, pace, guided, rng=random):
    """Orientierung für einen Tag. Liefert (Stunden Umweg, Text) oder (0, '') auf Straßen und Pfaden."""
    dc = nav_dc(region)
    if dc is None or navigator is None:
        return 0, ''
    dice = [rng.randint(1, 20) for _ in range(2 if guided else 1)]
    total = max(dice) + bonus + PACE_BONUS.get(pace, 0)
    roll = f'Überleben {total} gegen SG {dc}' + (', mit Vorteil' if guided else '')
    if total >= dc:
        return 0, f'{navigator} findet den Weg ({roll}).'
    hours = rng.randint(1, 6)
    return hours, (f"{navigator} verliert die Richtung: {hours} {'Stunde' if hours == 1 else 'Stunden'} Umweg "
                   f'({roll}).')


def encounter_due(danger, rng=random):
    """Kommt es zu einer Begegnung? Liefert (ja, W20) oder (False, 0) ohne Gefahr."""
    limit = DANGER.get(danger)
    if limit is None:
        return False, 0
    die = rng.randint(1, 20)
    return die >= limit, die


def _monsters():
    from utils.data_manager import ENEMY_DATA
    return ENEMY_DATA


def suggest(region, hero_levels, rng=random, monsters=None):
    """Gegner aus der Gegend, die zur Gruppe passen. Liefert {'name', 'count', 'rating', 'label', 'xp', 'text'}
    oder None, wenn nichts passt (keine Helden oder keine Werte)."""
    monsters = _monsters() if monsters is None else monsters
    levels = [lvl for lvl in hero_levels if type(lvl) is int and 1 <= lvl <= 20]
    if not levels:
        return None
    wanted = RATING_DIE[rng.randint(1, 6)]
    pool = [name for name in REGIONS[region][2] if int((monsters.get(name) or {}).get('xp', 0) or 0) > 0]
    fits, fallback = [], []
    for name in pool:
        xp = int(monsters[name]['xp'])
        for count in range(1, MAX_GROUP + 1):
            rating = encounter.difficulty(levels, [xp] * count)['rating']
            if rating == wanted:
                fits.append((name, count))
            if count == 1 and encounter.RATINGS.index(rating) <= encounter.RATINGS.index(wanted):
                fallback.append((xp, name))
    if fits:
        name, count = fits[rng.randrange(len(fits))]
    elif fallback:
        name, count = max(fallback)[1], 1  # der Stärkste, der allein nicht zu schwer ist
    elif pool:
        name, count = min(pool, key=lambda n: int(monsters[n]['xp'])), 1
    else:
        return None
    result = encounter.difficulty(levels, [int(monsters[name]['xp'])] * count)
    text = f"{count} × {name} ({result['label']}, {encounter.number(result['xp'])} EP)"
    return {'name': name, 'count': count, 'rating': result['rating'], 'label': result['label'],
            'xp': result['xp'], 'text': text}


def rest_encounter(region, danger, hero_levels, rng=random, monsters=None):
    """Ein Begegnungswurf für eine Rast in der Wildnis. Liefert den Text für die Spielleitung."""
    due, die = encounter_due(danger, rng)
    if not die:
        return 'Keine Gefahrenstufe gewählt: Die Rast bleibt ungestört.'
    if not due:
        return f'W20: {die} – die Rast bleibt ungestört.'
    found = suggest(region, hero_levels, rng, monsters)
    return f'W20: {die} – Begegnung während der Rast' + (f": {found['text']}" if found else '') + '.'
