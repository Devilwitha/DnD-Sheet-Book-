"""Probe-Abenteuer: kleine Höhle mit drei Helden und Goblins für eine sofort spielbare Runde.

Alles ist ohne Netzwerk spielbar: Die Helden sind Offline-Spieler, die die Spielleitung
am selben Gerät steuert. Die Gegner übernimmt auf Wunsch die automatische Gegnerrunde.
"""
from core.character import Character
from core.enemy import enemy_from_data

TITLE = 'Probe-Abenteuer: Die Goblinhöhle'

# Legende: # Wand, . Boden, D Tür, ^ Auslöser, 1-3 Helden, g Goblin, o Ork,
# T Tisch, S Stuhl, K Bücherregal, B Fass, C Truhe, M Truhe (Mimic), E Bett
LAYOUT = (
    '####################',
    '#.....#............#',
    '#.1...#..K....g....#',
    '#..2..D.......g....#',
    '#.3...#..T.S....o..#',
    '#.....#.........g..#',
    '##D####............#',
    '#.....#....BB......#',
    '#.^.M.D............#',
    '#E....#.....C......#',
    '####################',
)

FURNITURE = {'T': 'Table', 'S': 'Chair', 'K': 'Bookcase', 'B': 'Barrel', 'C': 'Chest', 'M': 'Chest', 'E': 'Bed'}
TRIGGER_TEXT = 'Ein Bodenstein gibt nach – irgendwo klickt ein Mechanismus.'

HEROES = (
    # Name, Volk, Klasse, Waffe, Attribute (ST, GE, KO, IN, WE, CH), Aussehen
    ('Brann', 'Zwerg (Hügelzwerg)', 'Kämpfer', 'Streitaxt', (16, 12, 15, 10, 12, 8),
     {'skin': 2, 'outfit': 'platte', 'outfit_color': '4a4a52', 'accessory': 'helm', 'beard': 'lang', 'hair_color': 'a8381f',
      'mark': 'narbe'}),
    ('Lyra', 'Elf (Hochelf)', 'Magier', 'Leichte Armbrust', (8, 15, 13, 16, 12, 10),
     {'skin': 1, 'outfit': 'robe', 'outfit_color': '2e4a7a', 'accessory': 'stirnreif', 'hair_style': 'lang',
      'hair_color': 'd9b45a', 'beard': 'keiner', 'mark': 'keine'}),
    ('Mira', 'Halbling (Leichtfuß-Halbling)', 'Schurke', 'Rapier', (10, 16, 13, 12, 10, 14),
     {'skin': 1, 'outfit': 'leder', 'outfit_color': '2e6a4a', 'accessory': 'kapuze', 'hair_style': 'locken',
      'hair_color': '4a3222', 'beard': 'keiner', 'mark': 'sommersprossen'}),
)
ABILITIES = ('Stärke', 'Geschicklichkeit', 'Konstitution', 'Intelligenz', 'Weisheit', 'Charisma')
# Zauberbuch der Magierin: Kampfzauber für die Karte und ein paar Hilfszauber
SPELLS = {'Lyra': {0: ['Feuerpfeil', 'Kältestrahl', 'Magierhand', 'Licht'],
                   1: ['Magisches Geschoss', 'Brennende Hände', 'Donnerwelle', 'Schild', 'Magierrüstung', 'Schlaf']}}
ENEMY_FALLBACK = {
    'Goblin': {'hp': 7, 'ac': 15, 'speed': 30, 'attacks': [{'name': 'Krummsäbel', 'to_hit': 4, 'damage': '1d6+2'}]},
    'Orc': {'hp': 15, 'ac': 13, 'speed': 30, 'attacks': [{'name': 'Großaxt', 'to_hit': 5, 'damage': '1d12+3'}]},
}


def demo_map():
    rows, cols = len(LAYOUT), len(LAYOUT[0])
    tiles = {}
    starts = {}
    for r, line in enumerate(LAYOUT):
        for c, ch in enumerate(line):
            tile = {'type': 'Floor', 'object': None, 'furniture': None}
            if ch == '#':
                tile['type'] = 'Wall'
            elif ch == 'D':
                tile['type'] = 'Door'
            elif ch == '^':
                tile['type'] = 'Trigger'
                tile['trigger_message'] = TRIGGER_TEXT
            elif ch in FURNITURE:
                tile['furniture'] = {'type': FURNITURE[ch], 'is_mimic': ch == 'M'}
            elif ch != '.':
                starts.setdefault(ch, []).append((r, c))
            tiles[(r, c)] = tile
    return {'rows': rows, 'cols': cols, 'tiles': tiles, 'enemies': [], 'editor_title': TITLE}, starts


def demo_heroes():
    heroes = []
    for name, race, klass, weapon, scores, look in HEROES:
        hero = Character(name, race, klass)
        hero.base_abilities = dict(zip(ABILITIES, scores))
        hero.abilities = dict(hero.base_abilities)
        hero.equipped_weapon = weapon
        hero.background = 'Abenteurer'
        hero.initialize_character()
        if name in SPELLS:
            hero.spells = {level: list(names) for level, names in SPELLS[name].items()}
        from core.appearance import normalize
        hero.appearance = normalize(look, race, hero.character_id)
        heroes.append(hero)
    return heroes


def _enemy(kind, number):
    from utils.data_manager import ENEMY_DATA
    data = dict(ENEMY_DATA.get(kind) or ENEMY_FALLBACK[kind])
    return enemy_from_data(f'{kind} #{number}', data)


def build_quick_encounter(gm):
    """Füllt einen frischen GameManager mit Karte, Helden und Gegnern (ohne Initiative)."""
    map_data, starts = demo_map()
    heroes = demo_heroes()
    enemies = [_enemy('Goblin', i + 1) for i in range(len(starts.get('g', [])))]
    enemies += [_enemy('Orc', i + 1) for i in range(len(starts.get('o', [])))]
    for hero, key in zip(heroes, '123'):
        map_data['tiles'][starts[key][0]]['object'] = hero.name
    goblins = iter(starts.get('g', []))
    orcs = iter(starts.get('o', []))
    for enemy in enemies:
        pos = next(goblins) if enemy.name.startswith('Goblin') else next(orcs)
        map_data['tiles'][pos]['object'] = enemy.name
    gm.map_data = map_data
    gm.offline_players = heroes
    gm.enemies = enemies
    return {
        'title': TITLE,
        'notes': ('Drei Helden erkunden eine Goblinhöhle. In der Halle lauern drei Goblins und ihr Ork-Anführer. '
                  'Die Truhe im Nebenraum ist ein Mimic.'),
    }
