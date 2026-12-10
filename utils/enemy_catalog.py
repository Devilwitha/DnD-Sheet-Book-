"""Gegnerkatalog: Suche, Filter und deutsche Beschriftungen für die Monsterliste (SRD 5.1).

Reines Python ohne Kivy, damit Suche und Sortierung testbar bleiben. Die Oberfläche
dazu steckt in ui/enemy_picker.py.
"""
import unicodedata

TYPE_LABELS = {
    'aberration': 'Aberration',
    'beast': 'Tier',
    'celestial': 'Himmlisches Wesen',
    'construct': 'Konstrukt',
    'dragon': 'Drache',
    'elemental': 'Elementar',
    'fey': 'Feenwesen',
    'fiend': 'Unhold',
    'giant': 'Riese',
    'humanoid': 'Humanoider',
    'monstrosity': 'Monstrosität',
    'ooze': 'Schleim',
    'plant': 'Pflanze',
    'undead': 'Untoter',
    'swarm': 'Schwarm',
}
SIZE_LABELS = {
    'Tiny': 'Winzig',
    'Small': 'Klein',
    'Medium': 'Mittelgroß',
    'Large': 'Groß',
    'Huge': 'Riesig',
    'Gargantuan': 'Gigantisch',
}
ALL_TYPES = 'Alle Typen'
SORTS = ('Name', 'Herausforderung')
LIMIT = 60


def _fold(text):
    """Kleinschreibung ohne Akzente, damit „Untoter“ auch „untoter“ und „Golem“ auch „golém“ findet."""
    text = unicodedata.normalize('NFKD', str(text or '').casefold())
    return ''.join(ch for ch in text if not unicodedata.combining(ch))


def type_key(data):
    """Kreaturentyp als Schlüssel aus TYPE_LABELS; Schwärme („swarm of Tiny beasts“) zählen als 'swarm'."""
    raw = str((data or {}).get('type') or '').strip().casefold()
    if raw.startswith('swarm'):
        return 'swarm'
    return raw if raw in TYPE_LABELS else ''


def type_label(data):
    key = type_key(data)
    if key:
        return TYPE_LABELS[key]
    return str((data or {}).get('type') or '').strip().capitalize()


def size_label(data):
    size = str((data or {}).get('size') or '').strip()
    return SIZE_LABELS.get(size, size)


def cr_value(data):
    """Herausforderungsgrad als Zahl zum Sortieren; unbekannt → ganz hinten."""
    value = (data or {}).get('cr_value')
    if isinstance(value, (int, float)):
        return float(value)
    cr = str((data or {}).get('cr') or '').strip()
    try:
        if '/' in cr:
            top, bottom = cr.split('/', 1)
            return int(top) / int(bottom)
        return float(cr)
    except (ValueError, ZeroDivisionError):
        return 99.0


def cr_label(data):
    cr = str((data or {}).get('cr') or '').strip()
    return f'HG {cr}' if cr and cr != '?' else 'HG ?'


def describe(data):
    """Kurzbeschreibung für eine Zeile: „HG 4 · Riese · Groß · 85 TP · RK 12“, bei Zauberkundigen und legendären
    Kreaturen mit dem Hinweis darauf."""
    data = data or {}
    parts = [cr_label(data)]
    for text in (type_label(data), size_label(data)):
        if text:
            parts.append(text)
    if data.get('hp') is not None:
        parts.append(f"{data['hp']} TP")
    if data.get('ac') is not None:
        parts.append(f"RK {data['ac']}")
    if data.get('spellcasting'):
        parts.append('zaubert')
    if data.get('legendary'):
        parts.append('legendäre Aktionen')
    return ' · '.join(parts)


# Deutsche Suchwörter für die englischen SRD-Namen (Teilwörter reichen: „spinn“ findet „spider“).
GERMAN_WORDS = {
    'drache': 'dragon', 'drachen': 'dragon', 'rot': 'red', 'blau': 'blue', 'grün': 'green', 'schwarz': 'black', 'weiß': 'white', 'silber': 'silver',
    'messing': 'brass', 'kupfer': 'copper', 'golden': 'gold', 'junges': 'young', 'jung': 'young',
    'erwachsen': 'adult', 'uralt': 'ancient', 'nestling': 'wyrmling', 'riesen': 'giant', 'riesig': 'giant',
    'skelett': 'skeleton', 'mumie': 'mummy', 'geist': 'ghost', 'gespenst': 'specter', 'schatten': 'shadow',
    'vampir': 'vampire', 'wolf': 'wolf', 'wölfe': 'wolf', 'bär': 'bear', 'spinne': 'spider', 'ratte': 'rat',
    'fledermaus': 'bat', 'schlange': 'snake', 'krokodil': 'crocodile', 'echse': 'lizard', 'frosch': 'frog',
    'kröte': 'toad', 'adler': 'eagle', 'eule': 'owl', 'falke': 'hawk', 'rabe': 'raven', 'krähe': 'crow',
    'pferd': 'horse', 'kriegspferd': 'warhorse', 'pony': 'pony', 'wildschwein': 'boar', 'eber': 'boar',
    'hai': 'shark', 'krake': 'octopus', 'tintenfisch': 'octopus', 'krabbe': 'crab', 'skorpion': 'scorpion',
    'käfer': 'beetle', 'wespe': 'wasp', 'tausendfüßler': 'centipede', 'katze': 'cat', 'löwe': 'lion',
    'tiger': 'tiger', 'affe': 'ape', 'elefant': 'elephant', 'hund': 'dog', 'schakal': 'jackal',
    'hyäne': 'hyena', 'ziege': 'goat', 'hirsch': 'elk', 'teufel': 'devil', 'dämon': 'demon',
    'engel': 'deva', 'elementar': 'elemental', 'feuer': 'fire', 'wasser': 'water', 'erde': 'earth',
    'luft': 'air', 'eis': 'ice', 'frost': 'frost', 'stein': 'stone', 'lehm': 'clay', 'fleisch': 'flesh',
    'eisen': 'iron', 'wache': 'guard', 'wächter': 'guard', 'ritter': 'knight', 'bandit': 'bandit',
    'priester': 'priest', 'magier': 'mage', 'erzmagier': 'archmage', 'meuchler': 'assassin',
    'kultist': 'cultist', 'gladiator': 'gladiator', 'adliger': 'noble', 'bauer': 'commoner',
    'späher': 'scout', 'spion': 'spy', 'schläger': 'thug', 'veteran': 'veteran', 'hexe': 'hag',
    'schleim': 'ooze', 'pudding': 'pudding', 'würfel': 'cube', 'baum': 'tree', 'strauch': 'shrub',
    'pilz': 'shrieker', 'rüstung': 'armor', 'schwert': 'sword', 'teppich': 'rug', 'zentaur': 'centaur',
    'greif': 'griffon', 'einhorn': 'unicorn', 'sphinx': 'sphinx', 'minotaurus': 'minotaur',
    'medusa': 'medusa', 'harpyie': 'harpy', 'oger': 'ogre', 'troll': 'troll', 'zwerg': 'duergar',
    'gnom': 'gnome', 'elf': 'elf', 'kobold': 'kobold', 'gnoll': 'gnoll', 'echsenmensch': 'lizardfolk',
    'fischmensch': 'merfolk', 'meermensch': 'merfolk', 'wurm': 'worm', 'purpurwurm': 'purple worm',
    'schwarm': 'swarm', 'hydra': 'hydra', 'chimäre': 'chimera', 'basilisk': 'basilisk', 'lich': 'lich',
    'werwolf': 'werewolf', 'werratte': 'wererat', 'wertiger': 'weretiger', 'wereber': 'wereboar',
    'werbär': 'werebear', 'nachtmahr': 'nightmare', 'höllenhund': 'hell hound', 'golem': 'golem',
}


def _alternatives(word):
    """Suchwort plus die englischen Entsprechungen deutscher Wörter, die damit beginnen."""
    found = {word}
    if len(word) >= 3:
        for german, english in GERMAN_WORDS.items():
            if _fold(german).startswith(word):
                found.add(english)
    return found


def type_options(enemy_data):
    """Spinner-Werte: „Alle Typen“ und die deutschen Typen, die in den Daten vorkommen."""
    present = {type_key(d) for d in (enemy_data or {}).values()} - {''}
    labels = sorted(TYPE_LABELS[k] for k in present)
    return [ALL_TYPES] + labels


def _type_from_label(label):
    if not label or label == ALL_TYPES:
        return ''
    return next((k for k, v in TYPE_LABELS.items() if v == label), '')


def search(enemy_data, query='', type_filter='', sort='Name', limit=LIMIT):
    """Gefilterte Namen und Gesamtzahl der Treffer: (namen[:limit], anzahl).

    Die Suche findet Teile des Namens (auch mehrere Wörter in beliebiger Reihenfolge),
    den deutschen Typ und „HG 5“. Namen, die mit der Suche beginnen, kommen zuerst.
    """
    enemy_data = enemy_data or {}
    words = _fold(query).split()
    wanted_type = type_filter if type_filter in TYPE_LABELS else _type_from_label(type_filter)
    cr_query = ''.join(words)
    alternatives = [_alternatives(w) for w in words]
    hits = []
    for name, data in enemy_data.items():
        if wanted_type and type_key(data) != wanted_type:
            continue
        folded = _fold(name)
        cr_text = _fold(cr_label(data))
        haystack = ' '.join((folded, _fold(type_label(data)), _fold(size_label(data)), cr_text))
        if cr_query.startswith('hg') and len(cr_query) > 2:
            if cr_text.replace(' ', '') != cr_query:
                continue
        elif words and not all(any(a in haystack for a in alts) for alts in alternatives):
            continue
        starts = 0 if words and folded.startswith(' '.join(words)) else 1
        if sort == 'Herausforderung':
            key = (cr_value(data), folded)
        else:
            key = (starts, folded)
        hits.append((key, name))
    hits.sort()
    names = [name for _key, name in hits]
    limit = max(1, int(limit or LIMIT))
    return names[:limit], len(names)


# Deutsche Namen der Monsterangriffe aus dem SRD (für Kampfprotokoll und Werte).
ATTACK_LABELS = {
    'Bite': 'Biss', 'Bites': 'Bisse', 'Claw': 'Klaue', 'Claws': 'Klauen', 'Tail': 'Schwanz', 'Slam': 'Hieb',
    'Hooves': 'Hufe', 'Beak': 'Schnabel', 'Beaks': 'Schnäbel', 'Shortsword': 'Kurzschwert',
    'Longsword': 'Langschwert', 'Longbow': 'Langbogen', 'Rock': 'Felsbrocken', 'Scimitar': 'Krummsäbel',
    'Talons': 'Krallen', 'Spear': 'Speer', 'Greataxe': 'Zweihandaxt', 'Gore': 'Aufspießen', 'Dagger': 'Dolch',
    'Ram': 'Rammen', 'Fist': 'Faust', 'Pseudopod': 'Pseudopodium', 'Sting': 'Stachel', 'Stinger': 'Stachel',
    'Javelin': 'Wurfspeer', 'Greatsword': 'Zweihandschwert', 'Club': 'Knüppel', 'Constrict': 'Würgen',
    'Morningstar': 'Morgenstern', 'Mace': 'Streitkolben', 'Hand Crossbow': 'Handarmbrust',
    'Shortbow': 'Kurzbogen', 'Heavy Crossbow': 'Schwere Armbrust', 'Light Crossbow': 'Leichte Armbrust',
    'Tentacle': 'Tentakel', 'Tentacles': 'Tentakel', 'Hurl Flame': 'Flammenwurf', 'Stomp': 'Stampfen',
    'Greatclub': 'Zweihandknüppel', 'Life Drain': 'Lebensentzug', 'Glaive': 'Glefe', 'Tusk': 'Hauer',
    'Tusks': 'Hauer', 'Horn': 'Horn', 'Horns': 'Hörner', 'Pincer': 'Schere', 'War Pick': 'Kriegspicke',
    'Touch': 'Berührung', 'Rotting Fist': 'Faulende Faust', 'Rotting Touch': 'Faulende Berührung',
    'Maul': 'Zweihandhammer', 'Rake': 'Kratzen', 'Warhammer': 'Kriegshammer', 'Whip': 'Peitsche',
    'Beard': 'Bart', 'Pike': 'Pike', 'Chain': 'Kette', 'Crush': 'Zermalmen', 'Poisoned Dart': 'Giftpfeil',
    'Quarterstaff': 'Kampfstab', 'Battleaxe': 'Streitaxt', 'Withering Touch': 'Verdorrende Berührung',
    'Shield Bash': 'Schildstoß', 'Spiked Bone Club': 'Stachelknochenkeule', 'Fork': 'Gabel',
    'Sword': 'Schwert', 'Sling': 'Schleuder', 'Paralyzing Touch': 'Lähmende Berührung',
    'Heavy Club': 'Schwerer Knüppel', 'Spiked Shield': 'Stachelschild', 'Tail Spike': 'Schwanzstachel',
    'Tail Stinger': 'Schwanzstachel', 'Snake Hair': 'Schlangenhaar', 'Harpoon': 'Harpune', 'Rapier': 'Rapier',
    'Strength Drain': 'Stärkeentzug', 'Slaying Longbow': 'Todbringender Langbogen', 'Blood Drain': 'Blutsaugen',
    'Unarmed Strike': 'Waffenloser Schlag', 'Shock': 'Schock',
}
_ATTACK_NOTES = {
    'Bite in Beast Form': 'Biss in Tiergestalt', 'Hag Form Only': 'nur in Vettelgestalt',
    'Oni Form Only': 'nur in Oni-Gestalt', 'Fiend Form Only': 'nur in Unholdgestalt',
}


def attack_label(name):
    """Deutscher Angriffsname; unbekannte (z. B. Waffen der Helden) bleiben, wie sie sind."""
    name = str(name or '').strip()
    base, sep, note = name.partition(' (')
    label = ATTACK_LABELS.get(base, base)
    if sep:
        note = note.rstrip(')')
        label += f' ({_ATTACK_NOTES.get(note, note)})'
    return label


def numbered_name(base, taken):
    """Freier Name „Goblin #3“: eine Nummer höher als die höchste vergebene."""
    base = str(base or '').split('#')[0].strip()
    highest = 0
    for name in taken or ():
        head, sep, tail = str(name).rpartition('#')
        if sep and head.strip() == base:
            try:
                highest = max(highest, int(tail))
            except ValueError:
                continue
    number = highest + 1
    taken = set(taken or ())
    while f'{base} #{number}' in taken:
        number += 1
    return f'{base} #{number}'
