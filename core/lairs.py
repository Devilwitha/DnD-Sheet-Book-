"""Hortaktionen legendärer Kreaturen (eigene Fassung der Hortregeln).

Ist die Karte als Hort markiert (``map_data['lair']``), wirkt der Hort einmal pro Runde bei Initiative 20 und
verliert dabei Gleichstände. Er handelt für eine legendäre Kreatur, die wach, kampfbereit und auf der Karte ist.
Dieselbe Hortaktion kommt nie zweimal hintereinander. Die Wirkungen treffen nur Feinde des Hortherrn.

Eine Aktion ist ein dict:
  name, text   Anzeige
  save, dc     Rettungswurf (fehlt bei reinen Geländeaktionen)
  damage, type, half   Schaden (optional)
  conditions, rounds, repeat   Zustände bei misslungenem Wurf; repeat: neuer Wurf am Ende jedes eigenen Zugs
  radius       Felder um das Zielfeld (0 = nur das Zielfeld)
  terrain      Bodenart (core/terrain.py), zu der die Fläche wird: schwieriges Gelände
"""
import re

LAIR_INIT = 20  # Initiative der Hortaktion (verliert Gleichstände)
DC = 15


def _blast(name, text, save, damage, kind, radius=1, half=True):
    return {'name': name, 'text': text, 'save': save, 'dc': DC, 'damage': damage, 'type': kind, 'half': half,
            'radius': radius}


def _hold(name, text, save, condition, radius=1, rounds=1, repeat=False, damage='', kind=''):
    out = {'name': name, 'text': text, 'save': save, 'dc': DC, 'conditions': [condition], 'rounds': rounds,
           'repeat': repeat, 'radius': radius}
    if damage:
        out.update(damage=damage, type=kind, half=False)
    return out


def _ground(name, text, style, radius=1):
    return {'name': name, 'text': text, 'terrain': style, 'radius': radius}


# Drachen: Farbe -> (Farbe im Text, Element, Bodenart, Bild für den Ausbruch)
DRAGONS = {
    'Black': ('schwarzen', 'Säure', 'schlamm', 'Säure sprudelt aus dem Boden'),
    'Blue': ('blauen', 'Blitz', 'geroell', 'Blitze zucken aus dem Gestein'),
    'Brass': ('messingfarbenen', 'Feuer', 'geroell', 'Glühender Sand schießt empor'),
    'Bronze': ('bronzenen', 'Blitz', 'wasser', 'Ein Blitz fährt durch die Gischt'),
    'Copper': ('kupfernen', 'Säure', 'geroell', 'Ätzender Schlamm spritzt aus Felsritzen'),
    'Gold': ('goldenen', 'Feuer', 'geroell', 'Goldene Flammen lodern aus dem Boden'),
    'Green': ('grünen', 'Gift', 'dickicht', 'Giftige Sporen quellen aus dem Moos'),
    'Red': ('roten', 'Feuer', 'geroell', 'Magma bricht aus einem Spalt'),
    'Silver': ('silbernen', 'Kälte', 'tiefschnee', 'Eisiger Nebel fällt herab'),
    'White': ('weißen', 'Kälte', 'eis', 'Eissplitter regnen von der Decke'),
}
GROUND_WORDS = {'schlamm': 'zäher Schlamm', 'geroell': 'Geröll', 'wasser': 'knietiefes Wasser',
                'dickicht': 'Dornenranken', 'tiefschnee': 'tiefer Schnee', 'eis': 'glattes Eis'}


def _dragon(color):
    adjective, element, style, burst = DRAGONS[color]
    save = 'Konstitution' if element == 'Gift' else 'Geschicklichkeit'
    return (
        _hold('Hortbeben', f'Der Hort des {adjective} Drachen bebt: Wer einen Geschicklichkeitswurf SG {DC} verfehlt, '
                           'stürzt zu Boden.', 'Geschicklichkeit', 'prone', radius=2, rounds=0),
        _blast(f'{element}ausbruch', f'{burst}: {save} SG {DC}, 3W6 {element} (halb bei Erfolg).', save, '3d6',
               element),
        _ground('Hortgelände', f'Der Boden wird zu {GROUND_WORDS[style]}: schwieriges Gelände.', style),
    )


FAMILIES = {
    'Lich': (
        _blast('Lebensentzug', f'Die Gruft saugt Leben aus: Konstitution SG {DC}, 3W6 nekrotisch (halb bei Erfolg).',
               'Konstitution', '3d6', 'Nekrotisch'),
        _hold('Geisterhände', f'Knochenhände greifen aus dem Boden: Stärke SG {DC} oder festgesetzt (neuer Wurf am '
                              'Ende jedes Zugs).', 'Stärke', 'restrained', rounds=10, repeat=True),
        _hold('Grauen der Gruft', f'Ein kaltes Grauen erfüllt den Raum: Weisheit SG {DC} oder bis zum Ende des '
                                  'nächsten Zugs verängstigt.', 'Weisheit', 'frightened', radius=2),
    ),
    'Mummy Lord': (
        _hold('Grabstaub', f'Uralter Staub wirbelt auf: Konstitution SG {DC} oder bis zum nächsten Zug blind.',
              'Konstitution', 'blinded'),
        _blast('Fluch der Grabkammer', f'Der Fluch der Kammer frisst am Leib: Weisheit SG {DC}, 3W6 nekrotisch '
                                       '(halb bei Erfolg).', 'Weisheit', '3d6', 'Nekrotisch'),
        _ground('Rieselnder Sand', 'Sand rieselt aus den Wänden und häuft sich: schwieriges Gelände.', 'geroell'),
    ),
    'Vampire': (
        _hold('Kriechende Schatten', f'Schatten packen zu: Stärke SG {DC} oder festgesetzt (neuer Wurf am Ende jedes '
                                     'Zugs).', 'Stärke', 'restrained', rounds=10, repeat=True),
        _blast('Schattenbiss', f'Die Dunkelheit beißt: Konstitution SG {DC}, 3W6 nekrotisch (halb bei Erfolg).',
               'Konstitution', '3d6', 'Nekrotisch'),
        _hold('Bann des Hausherrn', f'Eine fremde Stimme lockt: Weisheit SG {DC} oder bis zum nächsten Zug bezaubert.',
              'Weisheit', 'charmed'),
    ),
    'Aboleth': (
        _blast('Gedankenschrei', f'Ein Schrei hallt durch jeden Kopf: Intelligenz SG {DC}, 3W6 psychisch (halb bei '
                                 'Erfolg).', 'Intelligenz', '3d6', 'Psychisch', radius=2),
        _hold('Wassergriff', f'Eine Welle reißt die Beine weg: Stärke SG {DC} oder 2W6 Wucht und liegend.', 'Stärke',
              'prone', rounds=0, damage='2d6', kind='Wucht'),
        _ground('Schleimflut', 'Schleimiges Wasser steigt: schwieriges Gelände.', 'schlamm'),
    ),
    'Kraken': (
        _hold('Strudel', f'Ein Strudel zieht: Stärke SG {DC} oder 2W6 Wucht und liegend.', 'Stärke', 'prone', radius=2,
              rounds=0, damage='2d6', kind='Wucht'),
        _blast('Gewitter in der Tiefe', f'Blitze zucken durchs Wasser: Geschicklichkeit SG {DC}, 3W6 Blitz (halb bei '
                                        'Erfolg).', 'Geschicklichkeit', '3d6', 'Blitz'),
        _hold('Tintenwolke', f'Schwarze Tinte trübt alles: Konstitution SG {DC} oder bis zum nächsten Zug blind.',
              'Konstitution', 'blinded', radius=2),
    ),
    'Sphinx': (
        _hold('Zeitstrudel', f'Die Zeit dehnt sich: Weisheit SG {DC} oder bis zum nächsten Zug verlangsamt.',
              'Weisheit', 'slowed'),
        _blast('Rätsel des Alters', f'Ein unlösbares Rätsel brennt im Geist: Intelligenz SG {DC}, 3W6 psychisch '
                                    '(halb bei Erfolg).', 'Intelligenz', '3d6', 'Psychisch'),
        _hold('Sandschleier', f'Ein Sandschleier legt sich über den Raum: Konstitution SG {DC} oder bis zum nächsten '
                              'Zug blind.', 'Konstitution', 'blinded', radius=2),
    ),
}
FAMILY_LABELS = {'Lich': 'Lich', 'Mummy Lord': 'Mumienfürst', 'Vampire': 'Vampir', 'Aboleth': 'Aboleth',
                 'Kraken': 'Krake', 'Sphinx': 'Sphinx'}


def base_name(name):
    """'Adult Red Dragon #2' -> 'Adult Red Dragon'."""
    return re.sub(r'\s*#\d+$', '', str(name or '')).strip()


def family(figure):
    """Schlüssel der Hortaktionen einer Kreatur oder None. Nur legendäre Kreaturen haben einen Hort."""
    if not getattr(figure, 'legendary', None):
        return None
    name = base_name(getattr(figure, 'name', ''))
    match = re.match(r'(Adult|Ancient) (\w+) Dragon', name)
    if match and match.group(2) in DRAGONS:
        return f'dragon:{match.group(2)}'
    if name.endswith('sphinx'):
        return 'Sphinx'
    for key in FAMILIES:
        if name == key or name.startswith(key + ',') or name.startswith(key + ' '):
            return key
    return None


def actions(key):
    """Hortaktionen zu einem Schlüssel aus family()."""
    if not key:
        return ()
    if key.startswith('dragon:'):
        return _dragon(key.split(':', 1)[1])
    return FAMILIES.get(key, ())


def label(key):
    if not key:
        return ''
    if key.startswith('dragon:'):
        return f"Hort des {DRAGONS[key.split(':', 1)[1]][0]} Drachen"
    return f'Hort: {FAMILY_LABELS.get(key, key)}'


def is_lair(map_data):
    return isinstance(map_data, dict) and map_data.get('lair') is True


def due(prev_init, next_init, wrapped):
    """Fällt der Zugwechsel auf Initiative 20? prev_init: Initiative des endenden Zugs (None beim Kampfbeginn),
    next_init: des nächsten Zugs, wrapped: eine neue Runde beginnt."""
    if next_init is None:
        return False
    if not wrapped:
        return prev_init is not None and prev_init >= LAIR_INIT > next_init
    # neue Runde: alle unter 20 -> zu Rundenbeginn; alle ab 20 -> am Ende der alten Runde
    return next_init < LAIR_INIT or (prev_init is not None and prev_init >= LAIR_INIT)
