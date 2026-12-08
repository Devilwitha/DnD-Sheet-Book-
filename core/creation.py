"""Charaktererschaffung: Standardwerte, Punktekauf, Startausrüstung und Startgold (Regeln nach SRD 5.1)."""
import random

ABILITIES = ('Stärke', 'Geschicklichkeit', 'Konstitution', 'Intelligenz', 'Weisheit', 'Charisma')
STANDARD_ARRAY = (15, 14, 13, 12, 10, 8)
POINT_COST = {8: 0, 9: 1, 10: 2, 11: 3, 12: 4, 13: 5, 14: 7, 15: 9}
POINT_BUDGET = 27
FREE_RANGE = (3, 20)

METHODS = {'standard': 'Standardwerte', 'points': 'Punktekauf', 'free': 'Würfeln oder frei'}

# Welche Attribute eine Klasse zuerst braucht (für den Vorschlag bei den Standardwerten)
CLASS_PRIORITY = {
    'Barbar': ('Stärke', 'Konstitution', 'Geschicklichkeit', 'Weisheit', 'Charisma', 'Intelligenz'),
    'Barde': ('Charisma', 'Geschicklichkeit', 'Konstitution', 'Weisheit', 'Intelligenz', 'Stärke'),
    'Kleriker': ('Weisheit', 'Konstitution', 'Stärke', 'Charisma', 'Geschicklichkeit', 'Intelligenz'),
    'Druide': ('Weisheit', 'Konstitution', 'Geschicklichkeit', 'Intelligenz', 'Charisma', 'Stärke'),
    'Kämpfer': ('Stärke', 'Konstitution', 'Geschicklichkeit', 'Weisheit', 'Charisma', 'Intelligenz'),
    'Mönch': ('Geschicklichkeit', 'Weisheit', 'Konstitution', 'Stärke', 'Intelligenz', 'Charisma'),
    'Paladin': ('Stärke', 'Charisma', 'Konstitution', 'Weisheit', 'Geschicklichkeit', 'Intelligenz'),
    'Waldläufer': ('Geschicklichkeit', 'Weisheit', 'Konstitution', 'Stärke', 'Intelligenz', 'Charisma'),
    'Schurke': ('Geschicklichkeit', 'Konstitution', 'Intelligenz', 'Weisheit', 'Charisma', 'Stärke'),
    'Hexenmeister': ('Charisma', 'Konstitution', 'Geschicklichkeit', 'Weisheit', 'Intelligenz', 'Stärke'),
    'Paktmagier': ('Charisma', 'Konstitution', 'Geschicklichkeit', 'Weisheit', 'Intelligenz', 'Stärke'),
    'Magier': ('Intelligenz', 'Konstitution', 'Geschicklichkeit', 'Weisheit', 'Charisma', 'Stärke'),
}

# Startausrüstung je Klasse: (Gegenstand, Anzahl); ausgerüstet werden Rüstung, Schild und die erste Waffe.
STARTING_EQUIPMENT = {
    'Barbar': (('Großaxt', 1), ('Handaxt', 2), ('Wurfspeer', 4), ('Entdeckerausrüstung', 1)),
    'Barde': (('Rapier', 1), ('Lederrüstung', 1), ('Dolch', 1), ('Laute', 1), ('Diplomatenausrüstung', 1)),
    'Kleriker': (('Streitkolben', 1), ('Schuppenpanzer', 1), ('Schild', 1), ('Leichte Armbrust', 1),
                 ('Armbrustbolzen (20)', 1), ('Amulett (heiliges Symbol)', 1), ('Priesterausrüstung', 1)),
    'Druide': (('Krummsäbel', 1), ('Lederrüstung', 1), ('Schild', 1), ('Holzstab (Druidenfokus)', 1),
               ('Entdeckerausrüstung', 1)),
    'Kämpfer': (('Langschwert', 1), ('Kettenpanzer', 1), ('Schild', 1), ('Leichte Armbrust', 1),
                ('Armbrustbolzen (20)', 1), ('Gewölbeforscherausrüstung', 1)),
    'Mönch': (('Kurzschwert', 1), ('Wurfpfeil', 10), ('Entdeckerausrüstung', 1)),
    'Paladin': (('Langschwert', 1), ('Kettenpanzer', 1), ('Schild', 1), ('Wurfspeer', 5),
                ('Amulett (heiliges Symbol)', 1), ('Priesterausrüstung', 1)),
    'Waldläufer': (('Kurzschwert', 2), ('Schuppenpanzer', 1), ('Langbogen', 1), ('Pfeile (20)', 1),
                   ('Gewölbeforscherausrüstung', 1)),
    'Schurke': (('Rapier', 1), ('Lederrüstung', 1), ('Kurzbogen', 1), ('Pfeile (20)', 1), ('Dolch', 2),
                ('Diebeswerkzeug', 1), ('Einbrecherausrüstung', 1)),
    'Hexenmeister': (('Leichte Armbrust', 1), ('Armbrustbolzen (20)', 1), ('Dolch', 2),
                     ('Materialkomponentenbeutel', 1), ('Gewölbeforscherausrüstung', 1)),
    'Paktmagier': (('Leichte Armbrust', 1), ('Armbrustbolzen (20)', 1), ('Lederrüstung', 1), ('Dolch', 2),
                   ('Materialkomponentenbeutel', 1), ('Gelehrtenausrüstung', 1)),
    'Magier': (('Kampfstab', 1), ('Zauberbuch', 1), ('Materialkomponentenbeutel', 1), ('Gelehrtenausrüstung', 1)),
}

# Startgold statt Ausrüstung: (Anzahl W4, Faktor) in Gold
STARTING_GOLD = {
    'Barbar': (2, 10), 'Barde': (5, 10), 'Kleriker': (5, 10), 'Druide': (2, 10), 'Kämpfer': (5, 10),
    'Mönch': (5, 1), 'Paladin': (5, 10), 'Waldläufer': (5, 10), 'Schurke': (4, 10), 'Hexenmeister': (3, 10),
    'Paktmagier': (4, 10), 'Magier': (4, 10),
}

# Gold aus dem Hintergrund (gehört zum Ausrüstungspaket)
BACKGROUND_GOLD = {
    'Akolyth': 15, 'Scharlatan': 15, 'Krimineller': 15, 'Unterhaltungskünstler': 15, 'Volksheld': 10,
    'Gildenkünstler': 15, 'Einsiedler': 5, 'Adliger': 25, 'Fremder': 10, 'Weiser': 10, 'Seemann': 10,
    'Soldat': 10, 'Straßenkind': 10,
}


def standard_assignment(char_class):
    """Standardwerte passend zur Klasse verteilt (höchster Wert aufs wichtigste Attribut)."""
    order = CLASS_PRIORITY.get(char_class, ABILITIES)
    return {ability: score for ability, score in zip(order, STANDARD_ARRAY)}


def standard_step(scores, ability, delta):
    """Standardwerte: + tauscht mit dem nächsthöheren Wert, − mit dem nächstniedrigeren. Alle Werte bleiben je einmal."""
    values = sorted(STANDARD_ARRAY)
    if sorted(scores.values()) != values or ability not in scores:
        raise ValueError('Die Standardwerte sind nicht vollständig.')
    index = values.index(scores[ability]) + (1 if delta > 0 else -1)
    if not 0 <= index < len(values):
        return dict(scores)
    other = next(a for a, v in scores.items() if v == values[index])
    out = dict(scores)
    out[ability], out[other] = scores[other], scores[ability]
    return out


def points_spent(scores):
    return sum(POINT_COST.get(v, 99) for v in scores.values())


def point_buy_start():
    return {ability: 8 for ability in ABILITIES}


def point_buy_step(scores, ability, delta):
    """Punktekauf: Werte 8 bis 15, zusammen höchstens 27 Punkte. Liefert die neuen Werte oder ValueError."""
    value = scores[ability] + (1 if delta > 0 else -1)
    if value not in POINT_COST:
        raise ValueError('Beim Punktekauf liegen die Werte zwischen 8 und 15.')
    out = dict(scores, **{ability: value})
    if points_spent(out) > POINT_BUDGET:
        raise ValueError(f'Alle {POINT_BUDGET} Punkte sind verteilt.')
    return out


def free_step(scores, ability, delta):
    lo, hi = FREE_RANGE
    return dict(scores, **{ability: max(lo, min(hi, scores[ability] + (1 if delta > 0 else -1)))})


def roll_scores(rng=random):
    """4W6, den niedrigsten Würfel streichen, für jedes Attribut."""
    out = {}
    for ability in ABILITIES:
        dice = sorted(rng.randint(1, 6) for _ in range(4))
        out[ability] = sum(dice[1:])
    return out


def package_lines(char_class, background=''):
    """Lesbare Liste des Startpakets, z. B. ['Langschwert', '2 × Dolch', ..., '10 Gold (Hintergrund)']."""
    lines = [name if count == 1 else f'{count} × {name}' for name, count in STARTING_EQUIPMENT.get(char_class, ())]
    gold = BACKGROUND_GOLD.get(background, 10)
    return lines + [f'{gold} Gold (Hintergrund)']


def gold_formula(char_class):
    count, factor = STARTING_GOLD.get(char_class, (4, 10))
    return f'{count}W4' + (f' × {factor}' if factor != 1 else '') + ' Gold'


def give_starting_package(character):
    """Klassenausrüstung ins Inventar (Rüstung, Schild und erste Waffe angelegt) plus Gold des Hintergrunds."""
    from core import items
    for name, count in STARTING_EQUIPMENT.get(character.char_class, ()):
        item = items.lookup(name)
        if item is None:
            continue
        quantity = count * (item.get('stack') or 1)
        entry = items.add_to_inventory(character, items.new_entry(name, quantity=quantity))
        info = items.resolve(entry)
        if info['slot'] in ('ruestung', 'schild') or (info['slot'] == 'waffe' and not items.equipped(character, 'waffe')[1]):
            if not entry.get('equipped'):
                items.equip(character, character.inventory.index(entry))
    gold = BACKGROUND_GOLD.get(character.background, 10)
    character.currency['GM'] = int(character.currency.get('GM', 0) or 0) + gold
    character.refresh_item_effects()
    return gold


def roll_starting_gold(character, rng=random):
    """Startgold nach Klasse auswürfeln und gutschreiben. Liefert (Gold, Würfe)."""
    count, factor = STARTING_GOLD.get(character.char_class, (4, 10))
    rolls = [rng.randint(1, 4) for _ in range(count)]
    gold = sum(rolls) * factor
    character.currency['GM'] = int(character.currency.get('GM', 0) or 0) + gold
    return gold, rolls
