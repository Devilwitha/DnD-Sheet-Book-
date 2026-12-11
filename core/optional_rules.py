"""Optionale Kampfregeln, die die Spielleitung einzeln einschaltet (Leitung → Optionale Regeln).

Eigene Zusammenfassung der Varianten aus dem Spielleiterhandbuch:

* Flankieren: Stehen ein Angreifer und ein kampffähiger Verbündeter auf gegenüberliegenden Seiten direkt neben
  einem Gegner, haben Nahkampfangriffe der beiden gegen ihn Vorteil.
* Entwaffnen: Statt eines Angriffs ein Waffenangriffswurf gegen Athletik oder Akrobatik des Ziels. Hält es die Waffe
  mit zwei Händen oder ist es größer, hat es Vorteil, ist es kleiner, Nachteil. Gewinnt der Angreifer, fällt die
  Waffe zu Boden: Bis zum Ende seines nächsten Zugs kämpft das Ziel ohne sie.
* Überrennen: Aktion oder Bonusaktion, Athletik gegen Athletik; wer größer ist, hat Vorteil, wer kleiner ist,
  Nachteil. Gewinnt der Held, darf er in diesem Zug einmal durch das Feld des Gegners laufen.
* Durchschlüpfen: wie Überrennen, aber Akrobatik gegen Akrobatik und ohne Größenregel.
* Massiver Schaden: Wer auf einen Schlag mindestens die Hälfte seiner maximalen TP verliert und noch steht, legt
  einen Konstitutionsrettungswurf gegen SG 15 ab. Misslingt er, folgt ein Systemschock (W10, SHOCK).

Bei Gleichstand eines Vergleichswurfs bleibt alles, wie es war (der Versuch misslingt)."""

RULES = {
    'flanking': ('Flankieren',
                 'Du und ein Verbündeter steht auf gegenüberliegenden Seiten direkt neben einem Gegner: Eure '
                 'Nahkampfangriffe gegen ihn haben Vorteil. Gilt auch für die Gegner.'),
    'disarm': ('Entwaffnen',
               'Statt eines Angriffs: Waffenangriff gegen Athletik oder Akrobatik des Ziels (Vorteil für das Ziel bei '
               'zweihändiger Waffe oder wenn es größer ist, Nachteil wenn es kleiner ist). Gelingt er, kämpft das '
               'Ziel bis zum Ende seines nächsten Zugs ohne seine Waffe.'),
    'overrun': ('Überrennen',
                'Aktion oder Bonusaktion: Athletik gegen Athletik (Vorteil, wenn du größer bist, Nachteil, wenn du '
                'kleiner bist). Gelingt es, darfst du in diesem Zug einmal durch das Feld des Gegners laufen.'),
    'tumble': ('Durchschlüpfen',
               'Aktion oder Bonusaktion: Akrobatik gegen Akrobatik. Gelingt es, darfst du in diesem Zug einmal durch '
               'das Feld des Gegners laufen.'),
    'massive_damage': ('Massiver Schaden',
                       'Wer auf einen Schlag mindestens die Hälfte seiner maximalen TP verliert und noch steht, legt '
                       'einen Konstitutionsrettungswurf gegen SG 15 ab. Misslingt er, folgt ein Systemschock (W10).'),
}
ORDER = tuple(RULES)
SHOCK_DC = 15
# Systemschock: (höchster W10-Wurf, Kennung, Text)
SHOCK = (
    (1, 'down', 'fällt auf 0 TP'),
    (3, 'stable', 'fällt auf 0 TP, ist aber stabil'),
    (5, 'stunned', 'ist bis zum Ende des nächsten eigenen Zugs betäubt'),
    (7, 'shaken', 'ist erschüttert: bis zum Ende des nächsten eigenen Zugs keine Reaktionen, Nachteil bei '
                  'Angriffen und Attributswürfen'),
    (10, 'reeling', 'ist benommen: bis zum Ende des nächsten eigenen Zugs keine Reaktionen'),
)
SIZES = ('Tiny', 'Small', 'Medium', 'Large', 'Huge', 'Gargantuan')

# Waffen, die man einem Gegner aus der Hand schlagen kann (Angriffsnamen der Monsterdaten und deutsche Namen)
WEAPON_WORDS = (
    'axe', 'sword', 'club', 'dagger', 'glaive', 'crossbow', 'bow', 'harpoon', 'javelin', 'mace', 'maul',
    'morningstar', 'pike', 'quarterstaff', 'rapier', 'scimitar', 'sling', 'spear', 'war pick', 'warhammer', 'whip',
    'chain', 'fork', 'dart', 'trident', 'halberd', 'lance', 'flail', 'sickle', 'hammer',
    'axt', 'schwert', 'keule', 'dolch', 'glefe', 'armbrust', 'bogen', 'harpune', 'speer', 'streitkolben',
    'morgenstern', 'pike', 'kampfstab', 'rapier', 'säbel', 'schleuder', 'kriegspicke', 'hammer', 'peitsche',
    'kette', 'gabel', 'pfeil', 'dreizack', 'hellebarde', 'lanze', 'flegel', 'sichel', 'bihänder',
)
TWO_HANDED_WORDS = (
    'greataxe', 'greatsword', 'greatclub', 'maul', 'pike', 'glaive', 'halberd', 'heavy crossbow', 'light crossbow',
    'longbow', 'shortbow',
    'großaxt', 'zweihand', 'bihänder', 'zweihänder', 'großkeule', 'hellebarde', 'glefe', 'pike',
    'schwere armbrust', 'leichte armbrust', 'langbogen', 'kurzbogen',
)


def parse(value):
    """Gültige Regeln aus Text ('flanking,disarm') oder einer Liste, in fester Reihenfolge."""
    if isinstance(value, str):
        parts = value.split(',')
    elif isinstance(value, (list, tuple, set, frozenset)):
        parts = list(value)
    else:
        return []
    chosen = {p.strip() for p in parts if isinstance(p, str)}
    return [key for key in ORDER if key in chosen]


def to_text(rules):
    """Für die Einstellungen (Text statt Liste)."""
    return ','.join(parse(rules))


def label(key):
    return RULES[key][0]


def summary(rules):
    """'Flankieren, Massiver Schaden' oder 'keine'."""
    names = [label(key) for key in parse(rules)]
    return ', '.join(names) if names else 'keine'


def size_rank(size):
    return SIZES.index(size) if size in SIZES else SIZES.index('Medium')


def opposite(attacker_pos, target_pos):
    """Feld auf der anderen Seite des Ziels, von einem Nachbarfeld aus gesehen."""
    return (2 * target_pos[0] - attacker_pos[0], 2 * target_pos[1] - attacker_pos[1])


def is_weapon(attack):
    """Ist der Angriff eine Waffe (kein Biss, keine Klaue, kein Zauber)?"""
    name = str((attack or {}).get('name', '')).lower()
    if 'shield' in name or 'schild' in name:
        return False
    return any(word in name for word in WEAPON_WORDS)


def two_handed(attack):
    name = str((attack or {}).get('name', '')).lower()
    return any(word in name for word in TWO_HANDED_WORDS)


def shock_result(die):
    """(Kennung, Text) des Systemschocks für einen W10-Wurf."""
    for top, key, text in SHOCK:
        if die <= top:
            return key, text
    return SHOCK[-1][1], SHOCK[-1][2]


def massive(damage, max_hp):
    """Schaden auf einen Schlag von mindestens der Hälfte der maximalen TP?"""
    return max_hp > 0 and damage > 0 and damage * 2 >= max_hp


def through_tiles(map_data, names):
    """Felder der Figuren ``names`` (Überrennen, Durchschlüpfen: diese Felder darf man durchqueren)."""
    wanted = {n for n in (names or ()) if isinstance(n, str)}
    if not wanted:
        return []
    found = []
    for pos, tile in ((map_data or {}).get('tiles') or {}).items():
        if isinstance(tile, dict) and tile.get('object') in wanted:
            found.append(tuple(pos))
    return sorted(found)
