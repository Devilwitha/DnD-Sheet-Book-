"""Beispielkarten und Beispielkampagnen zum Ausprobieren, eigene Geschichten und Karten. Ohne Kivy.

Karten  ASCII-Raster wie bei den Raumvorlagen (utils/map_templates.py): # Wand, . Boden, + Tür, ! Auslöser; die
        übrigen Zeichen stehen in LEGEND (Gegenstände, Bodenmaterialien), Ziffern sind die Gegner der Karte.
        Jede Karte bekommt Startfelder für die Helden; Gegner stehen als Figuren auf der Karte und werden beim Start
        aus den Werteblöcken angelegt (wie Karten aus dem Editor).
Kampagnen  Mehrere vorbereitete Spielabende mit Karte, Notizen, Aufgaben, NPCs und Ausblick. „Beispielkampagne
        hinzufügen“ legt sie im Kampagnenspeicher an; danach sind es ganz normale, eigene Vorbereitungen.
"""
import copy

from core.loot import normalize_contents
from utils.map_templates import CHARS

# Zeichen, die auf jeder Karte gelten. type: Feldtyp; style: Bodenmaterial (core/tile_sprites.py); item: Gegenstand
LEGEND = {
    '#': {'type': 'Wall'}, '.': {}, '+': {'type': 'Door'}, '!': {'type': 'Trigger'},
    '~': {'style': 'wasser'}, 'w': {'style': 'tiefwasser'}, ':': {'style': 'geroell'}, ';': {'style': 'schlamm'},
    '%': {'style': 'dickicht'}, ',': {'style': 'gras'}, '_': {'style': 'erde'},
    **{ch: {'item': key} for ch, key in CHARS.items() if ch != 'm'},
    'm': {'item': 'chest', 'mimic': True},
    'M': {'item': 'brown_mold'}, 'y': {'item': 'yellow_mold'}, 'g': {'item': 'green_slime'}, 'n': {'item': 'webs'},
    'p': {'item': 'pine'}, 'd': {'item': 'dead_tree'}, 'u': {'item': 'stump'}, 'G': {'item': 'grave'},
    'e': {'item': 'tent'}, 'f': {'item': 'fence'}, 'a': {'item': 'anvil'}, 'E': {'item': 'forge'},
    'q': {'item': 'cart'}, 'Q': {'item': 'well'}, 'V': {'item': 'market_stall'}, 'j': {'item': 'hay'},
    'i': {'item': 'stalagmite'}, 't': {'item': 'crystals'}, 'z': {'item': 'mushrooms'}, 'U': {'item': 'tall_grass'},
    '*': {'item': 'loot'}, 'D': {'item': 'desk'}, 'J': {'item': 'sack'}, 'N': {'item': 'banner'},
    'I': {'item': 'wall_torch'}, '&': {'item': 'reeds'}, 'o': {'item': 'round_table'},
}

SAMPLE_MAPS = (
    {'key': 'gasthaus', 'name': 'Gasthaus zum Krummen Kessel', 'floor': 'holz', 'wall': 'holz',
     'description': 'Schankraum mit Theke, Küche, Vorratskammer und drei Gästezimmern.',
     'enemies': {'1': 'Bandit', '2': 'Thug'},
     'legend': {'$': {'item': 'chest', 'contents': {'coins': {'GM': 12, 'SP': 40}}}},
     'rows': ('##############################',
              '#B.=#B.=#B.$#kbbk#K...K....T.#',
              '#...#...#...#....#.....T.....#',
              '##+###+###+###+######+########',
              '#............................#',
              '#..c.c.....c.c......hhhhhh...#',
              '#..cTc..1..cTc...........2...#',
              '#..c.c.....c.c...............#',
              '#.............==.........b.b.#',
              '#......1......==.............#',
              '#..c.c.....c.c......o......F.#',
              '#..cTc.....cTc.....c.o.c.....#',
              '#..c.c.....c.c.......1.......#',
              '#..s.........................#',
              '#.sss........................#',
              '###+##########################')},
    {'key': 'banditenlager', 'name': 'Lager am Wolfsbach', 'floor': 'gras', 'wall': 'palisade',
     'description': 'Waldlichtung mit Bach und Furt, dahinter ein Lager hinter einer Palisade.',
     'enemies': {'1': 'Bandit', '2': 'Wolf', '3': 'Thug'},
     'legend': {'$': {'item': 'chest', 'contents': {'coins': {'GM': 35, 'SP': 120}}},
                'Z': {'item': 'cage'}},
     'rows': ('YpY,,pY,Y~w~,Y,,pY,,Y,pY,YpY,Y,p',
              'Y,,,,,,pY~~~,,,,,,,,,,,,,,,,,,,Y',
              'p,,v,,,,,~w~,,Y,###############,',
              'Y,,,,,,,,~~w,,,,#ee...kk...e.e#,',
              'Y,,,r,,,,~ww,,v,#....1.......3#,',
              'pY,,,,,,,~w~,,,,#.............#,',
              'Y,,,,,,,,~w~,,,,#..2...L...1..#,',
              'Y,s,s,,,,~~~,,,,#......2......#,',
              ',,s,s,,,,~~~,,,1+.............#,',
              'Y,,,,,,,,~~~,,,,#..W..........#,',
              'Y,,v,,,,,w~~,,,,#.............#,',
              'pY,,,,,,,ww~,,Y,#Z.....1....b.#,',
              'Y,,,,,,r,,~w~,,,#.........b.bb#,',
              'Y,,,,,,,,~ww,,,,#e.e.....kk..$#,',
              'pY,,,,,,,~w~,,v,#ee....J..e.ee#,',
              'Y,,u,,,,Y~~w,,,,###############,',
              'YY,,,,pYY~w~,Y,,,,,,,,,,,,,,,,,p',
              'YpYY,YpYY~w~YpYYYpY,YpYY,YpYYpYY')},
    {'key': 'gruft', 'name': 'Gruft unter der Kapelle', 'floor': 'stein', 'wall': 'stein',
     'description': 'Grabkammern mit Sarkophagen, Beinhaus, Geheimnische und verschlossener Eisentür.',
     'enemies': {'1': 'Skeleton', '2': 'Zombie', '3': 'Swarm of Rats'},
     'legend': {'^': {'item': 'trap', 'trap': 'darts'}, '?': {'type': 'Door', 'secret': True, 'secret_dc': 15},
                'L': {'type': 'Door', 'locked': True, 'lock_dc': 15},
                '$': {'item': 'chest', 'contents': {'coins': {'GM': 60}, 'items': [{'name': 'Heiltrank',
                                                                                     'quantity': 2}]}},
                'v': {'item': 'trap', 'trap': 'pit'}},
     'rows': ('##############################',
              '#>s.#.........#xxx.x#........#',
              '#ss.+....^....+.x...#..X.X.X.#',
              '#.s.#.........#..3..#........#',
              '#####.........#x...x#..1...1.#',
              '#...######+####x.x.x+........#',
              '#.$.#.....#.........#.X.X.X.X#',
              '#...?.....#.........#....1...#',
              '#####:....+...2.....+........#',
              '#::::.....#.........#.X.X.X.X#',
              '#:::......#####+#####........#',
              '#::...2...#M.......M#........#',
              '#####+#####M........######+###',
              '#.......#.....v.....#........#',
              '#..A..x.#..b..k.....#..F...F.#',
              '#.......+...........+....S...#',
              '#.F...F.#..k..b.....#........#',
              '##########################L###')},
    {'key': 'ritualhalle', 'name': 'Halle des Grauen Bruders', 'floor': 'stein', 'wall': 'fels',
     'description': 'Höhlenhalle mit Säulen, Feuerschalen, Opferaltar und unterirdischem Becken.',
     'enemies': {'1': 'Cultist', '3': 'Ghoul', '4': 'Cult Fanatic'},
     'legend': {'$': {'item': 'chest', 'contents': {'coins': {'GM': 120, 'PM': 2},
                                                     'items': [{'name': 'Heiltrank', 'quantity': 1}]}}},
     'rows': ('##############################',
              '###########.ss.###############',
              '###########s..s###############',
              '#######............###########',
              '######...........P..##....$###',
              '#####..P....P....P...+....x###',
              '####.....F.......F..##...*####',
              '###......1...A...1...#########',
              '###..P.......4.......P..######',
              '###......1.......1.....:######',
              '####.....F.......F.....::#####',
              '#####..P....P....P...ww..#####',
              '######...........3..wwww.#####',
              '#######..x.....Z...~www~.#####',
              '########...x.........~~..#####',
              '##############################')},
    {'key': 'mine', 'name': 'Verlassene Mine von Grauklamm', 'floor': 'hoehle', 'wall': 'fels',
     'description': 'Stollen mit Loren, Geröll, Kristalladern, Braunschimmel und einer brüchigen Decke.',
     'enemies': {'1': 'Kobold', '2': 'Giant Wolf Spider', '3': 'Gray Ooze'},
     'legend': {'^': {'item': 'trap', 'trap': 'roof'},
                '$': {'item': 'crate', 'contents': {'coins': {'SP': 200}, 'items': [{'name': 'Brecheisen',
                                                                                      'quantity': 1}]}}},
     'rows': ('################################',
              '#>ss#######q.........###########',
              '#ss...........:::....##..t..t###',
              '#s..#####.....::::.....1....####',
              '#####...#..k......#####..t.....#',
              '####....#..k$.....#...#.....1..#',
              '###..q..##...^....#.M.#..i.....#',
              '###.....###......##.MM......####',
              '###..1....#.....##.......#######',
              '####.....:#.....+...i....#######',
              '#####..::::.....##.......:::####',
              '######.:::.....1.#####...:...###',
              '#######...........#...#........#',
              '########...i......#.3.#..2..t..#',
              '#########.....q...#...+........#',
              '##########........#####...2...##',
              '################################')},
    {'key': 'spinnenhoehle', 'name': 'Höhle der Weberin', 'floor': 'hoehle', 'wall': 'fels',
     'description': 'Tropfsteinhöhle voller Spinnweben, mit unterirdischem See und Beutehaufen.',
     'enemies': {'1': 'Ettercap', '2': 'Giant Spider', '3': 'Giant Wolf Spider'},
     'legend': {'*': {'item': 'loot', 'contents': {'coins': {'GM': 150, 'EM': 40},
                                                    'items': [{'name': 'Heiltrank', 'quantity': 2}]}}},
     'rows': ('################################',
              '#ss..####################nn#####',
              '#ss....###....nn.....###n..n####',
              '##...i...##..n..x..n...#.n..2..#',
              '###.......##...n...3.n.n...n..##',
              '####...z...+.n..i...n...n.n..###',
              '####..zz...#...n..n...i..x...###',
              '###.......##.....g..n.....n..###',
              '###..i....#..x...nnn....2...####',
              '####.....##..~~.n.1.n........###',
              '#####...##..~www~.nnn...i....###',
              '#####.....~wwwww~.....n.....x###',
              '######....~wwwww~..i.....n..####',
              '#######....~www~..3.....n.*..###',
              '########....~~~.....x..nn..n####',
              '##########.........#############',
              '################################')},
    {'key': 'zwergenschmiede', 'name': 'Die vergessene Schmiede', 'floor': 'stein', 'wall': 'stein',
     'description': 'Zwergenhalle mit Essen und Ambossen, Säulengang, Feuerstatuen und Thronsaal.',
     'enemies': {'1': 'Duergar', '2': 'Animated Armor', '3': 'Flying Sword'},
     'legend': {'^': {'item': 'trap', 'trap': 'fire'},
                '$': {'item': 'chest', 'contents': {'coins': {'GM': 300, 'PM': 10},
                                                     'items': [{'name': 'Kettenhemd', 'quantity': 1}]}}},
     'rows': ('###############################',
              '#ss.#...........#.............#',
              '#s..+..E.a...E..#..N..N..N..N.#',
              '#ss.#...........#.............#',
              '#####..E.a...E..#.S.......S...#',
              '#...#....1......+...^...^.....#',
              '#.W.+...........#.S.......S...#',
              '#.W.#..k.k...1..#.............#',
              '#####.....b.b...#...2.....2...#',
              '#########+#####+####.....######',
              '#P.P.P.P..#..........3...#$...#',
              '#..3......#.....P....P...+..H.#',
              '#.........#..........3...#....#',
              '#P.P.P.P.P#....1.........######',
              '#.........+..........P.....N..#',
              '###############################')},
    {'key': 'wegstation', 'name': 'Wegstation an der Salzstraße', 'floor': 'sand', 'wall': 'ziegel',
     'description': 'Ummauerter Rastplatz der Karawanen mit Brunnen, Stall, Schankstube und offenem Tor.',
     'enemies': {'1': 'Gnoll', '2': 'Hyena'},
     'rows': ('................................',
              '..r.....................r.......',
              '...##########..##############...',
              '...#jj.j.#..........#..c....#..2',
              '...#.....#.....q....#.cTc...#...',
              '...#j...j+....s.....+..c...h#.1.',
              '...#jj...#...s.s....#.......#...',
              '...#######....Q.....########..2.',
              '...#.k.k.....s......########.1..',
              '...#k.....b.........#.kk..b.#.2.',
              '...#..q...b.....s...+......k#1..',
              '...#................#.b..kk.#...',
              '...##########..##############...',
              '.......r........................',
              '..........................r.....',
              '................................')},
    {'key': 'oase', 'name': 'Oase der Echsen', 'floor': 'sand', 'wall': 'fels',
     'description': 'Wasserloch mit Schilf und Palmen zwischen Felsen, am Rand verfallene Zelte.',
     'enemies': {'1': 'Lizardfolk', '2': 'Crocodile'},
     'rows': ('########............############',
              '####......r...........r.....####',
              '##....Y.........,,,.........Y.##',
              '#..s.......,,,,,,&&,,,,...1....#',
              '#.s.s....,,,&&~~~~~~&&,,,......#',
              '#..s....,,&~~~wwwwww~~&,,..Y...#',
              '#......,,&~~wwwwwwwww~~&,......#',
              '#..r...,&~~wwww2wwwwww~&,,..1..#',
              '#......,&~~wwwwwwwwww~~&,......#',
              '#...Y..,,&~~~wwwwww~~~&,,...r..#',
              '##.....,,,&&~~~~~~~~&&,,,..1...#',
              '##.......,,,,&&&&&,,,,...Y.....#',
              '###..e.e....,,,,,,.....1.....###',
              '####.e.*.e...........r.....#####',
              '######..........Y.........######',
              '##########..........############')},
    {'key': 'grab', 'name': 'Grab der Sandkönigin', 'floor': 'stein', 'wall': 'stein',
     'description': 'Grabanlage mit Fallengang, Statuenhalle und der Grabkammer der Königin.',
     'enemies': {'1': 'Mummy', '2': 'Skeleton'},
     'legend': {'^': {'item': 'trap', 'trap': 'sphere'}, 'v': {'item': 'trap', 'trap': 'spikes'},
                'f': {'item': 'trap', 'trap': 'fire'},
                '$': {'item': 'sarcophagus', 'contents': {'coins': {'GM': 400, 'PM': 15},
                                                          'items': [{'name': 'Heiltrank', 'quantity': 3}]}}},
     'rows': ('##############################',
              '#ss.......^...........v......#',
              '#ss.##########+#############.#',
              '#...#S.......S#.....#......#.#',
              '##+##..2...2..#..x..#..2...#.#',
              '#...#.........+.....+......+.#',
              '#.k.#S...f...S#..x..#..2...#.#',
              '#...#.........#.....#......#.#',
              '#.k.#####+#####+##+#########.#',
              '#...+........................#',
              '#####P...P...P...P...P...P#+##',
              '#S..........................S#',
              '#....F.......=$=.......F.....#',
              '#S...........=1=............S#',
              '#....F.......===.......F.....#',
              '##############################')},
    {'key': 'dorfplatz', 'name': 'Dorfplatz von Eichenfurt', 'floor': 'kopfstein', 'wall': 'holz',
     'description': 'Marktplatz mit Brunnen und Ständen, Schmiede, Tempel und Wohnhäusern – ohne Gegner.',
     'enemies': {},
     'rows': ('###############################',
              '#B..R#....#..A..#,,Y,,#..a.E..#',
              '#....#.T..#.....#,,,,,#.......#',
              '#c...+...c#.S.S.#,v,,,#..W....#',
              '##+####+#####+#####+######+####',
              ',,..........................,,,',
              ',Y..V...V............V...V..,Y,',
              ',,..........................,,,',
              ',,.......f.f....Q....f.f....,,,',
              ',,...........s....s.........,,,',
              ',Y..q......s........s.....j.,Y,',
              ',,...........s....s.........,,,',
              '##+####+#####+#####+#####+#####',
              '#B..c#k..b#.....#..T.c#..o...B#',
              '#B...#kk..#..A..#.....#......B#',
              '###############################')},
    {'key': 'kanal', 'name': 'Abwasserkanal', 'floor': 'stein', 'wall': 'ziegel',
     'description': 'Gemauerte Kanäle mit tiefem Wasser, schmalen Stegen und einem Schmugglerversteck.',
     'enemies': {'1': 'Swarm of Rats', '2': 'Giant Rat', '3': 'Gray Ooze'},
     'legend': {'$': {'item': 'crate', 'contents': {'coins': {'GM': 25},
                                                     'items': [{'name': 'Diebeswerkzeug', 'quantity': 1}]}}},
     'rows': ('##############################',
              '#>ss.....#..............#k.$k#',
              '#ss......#..2......2....+....#',
              '#..www...+....wwwww.....#.kk.#',
              '##.www...####.wwwww.##########',
              '##.www......#.~~~~~.......1..#',
              '#..~~~....2.#.......#.wwwwww.#',
              '#...........#.......#.wwwwww.#',
              '#.wwwwww....+....3..+.~~~~~~.#',
              '#.wwwwww....#.......#........#',
              '#.~~~~~~..1.#..www..#..2.....#',
              '#...........#..www..#......2.#',
              '##############################')},
)
MAP_BY_KEY = {spec['key']: spec for spec in SAMPLE_MAPS}


def legend_for(spec):
    return {**LEGEND, **(spec.get('legend') or {}), **{ch: {'enemy': name} for ch, name in spec['enemies'].items()}}


def build_map(key):
    """Spielkarte (map_data) einer Beispielkarte: Felder, Startfelder, Gegner als Figuren."""
    spec = MAP_BY_KEY[key]
    legend = legend_for(spec)
    rows = spec['rows']
    tiles, counts, names = {}, {}, []
    for r, line in enumerate(rows):
        for c, ch in enumerate(line):
            entry = legend[ch]
            kind = entry.get('type', 'Floor')
            tile = {'type': kind, 'object': None, 'furniture': None, 'trigger_message': None}
            style = entry.get('style') or (spec['wall'] if kind == 'Wall' else spec['floor'])
            if style:
                tile['style'] = style
            if kind == 'Door':
                for field in ('locked', 'lock_dc', 'secret', 'secret_dc'):
                    if field in entry:
                        tile[field] = entry[field]
            if kind == 'Trigger':
                tile['trigger_message'] = spec.get('trigger') or 'Irgendwo klickt ein Mechanismus.'
            if 'item' in entry:
                furniture = {'type': entry['item'], 'is_mimic': bool(entry.get('mimic'))}
                if 'trap' in entry:
                    furniture['trap'] = entry['trap']
                if 'contents' in entry:
                    furniture['contents'] = normalize_contents(copy.deepcopy(entry['contents']))
                tile['furniture'] = furniture
            if 'enemy' in entry:
                base = entry['enemy']
                counts[base] = counts.get(base, 0) + 1
                tile['object'] = f'{base} #{counts[base]}'
                names.append(tile['object'])
            tiles[(r, c)] = tile
    return {'rows': len(rows), 'cols': len(rows[0]), 'tiles': tiles, 'enemies': names, 'look': 'spiel',
            'editor_title': spec['name']}


def sample_atlas(key):
    """Die Beispielkarte als Atlas mit einer Innenraumkarte (für die Kartenbibliothek)."""
    from utils.map_document import Atlas
    spec = MAP_BY_KEY[key]
    return Atlas(build_map(key), name=spec['name'], level='interior')
