"""Gegenstände nach SRD 5.1 (Objekte): Rüstungsklasse nach Material, Trefferpunkte nach Größe, Schlösser. Ohne Kivy.

Rüstungsklasse:  Stoff, Papier, Seil 11 · Kristall, Glas, Eis 13 · Holz, Knochen 15 · Stein 17 · Eisen, Stahl 19 ·
                 Mithral 21 · Adamant 23
Trefferpunkte:   zerbrechlich / widerstandsfähig: winzig 2 / 5, klein 3 / 10, mittelgroß 4 / 18, groß 5 / 27
Gegenstände sind immun gegen Gift- und psychischen Schaden.

Auf der Karte (im Spielstand, utils/formats.py):
  Tür (Feld mit type 'Door')   locked, lock_dc, arcane (Arkanes Schloss: Name des Zaubernden), damage, broken,
                                secret (Geheimtür), found (entdeckt), secret_dc (SG zum Finden)
  Möbel (tile['furniture'])     locked, lock_dc, arcane, damage, needle (Giftnadel im Schloss, core/traps.py)
Eine Geheimtür ist bis zur Entdeckung eine Wand: Sie hält auf, verdeckt die Sicht, und die Spieler sehen nur Wand.
Ein Schloss knackt man mit Diebeswerkzeug (Geschicklichkeit, Übung im Werkzeug zählt) oder bricht es auf (Stärke,
Athletik), beides gegen den SG des Schlosses (15, mit Arkanem Schloss +10), im Kampf als Aktion. Zerschlagen ist ein
Nahkampfangriff gegen die RK des Gegenstands; bei 0 TP ist eine Tür zerbrochen (offen), ein Möbelstück zerstört
(sein Inhalt bleibt als Beutehaufen liegen). Klopfen öffnet ein Schloss, Arkanes Schloss verschließt magisch.
"""
from utils.map_templates import furniture_type, item_key, item_label

SUBSTANCES = {'stoff': ('Stoff', 11), 'glas': ('Glas', 13), 'holz': ('Holz', 15), 'stein': ('Stein', 17),
              'eisen': ('Eisen', 19), 'mithral': ('Mithral', 21), 'adamant': ('Adamant', 23)}
SIZE_HP = {'Tiny': (2, 5), 'Small': (3, 10), 'Medium': (4, 18), 'Large': (5, 27)}
IMMUNE = ('Gift', 'Psychisch')
# Möbel aus dem Karteneditor: (Material, Größe, widerstandsfähig)
OBJECTS = {
    'table': ('holz', 'Medium', True), 'chair': ('holz', 'Small', False), 'bed': ('holz', 'Large', True),
    'bookcase': ('holz', 'Medium', True), 'counter': ('holz', 'Large', True), 'throne': ('holz', 'Medium', True),
    'shelf': ('holz', 'Medium', False), 'wardrobe': ('holz', 'Medium', True), 'desk': ('holz', 'Medium', True),
    'round_table': ('holz', 'Medium', True), 'bench': ('holz', 'Medium', False), 'stool': ('holz', 'Small', False),
    'candelabra': ('eisen', 'Small', False), 'chest': ('holz', 'Small', True), 'crate': ('holz', 'Medium', False),
    'barrel': ('holz', 'Medium', True), 'sarcophagus': ('stein', 'Large', True), 'sack': ('stoff', 'Small', False),
    'anvil': ('eisen', 'Medium', True), 'forge': ('stein', 'Large', True), 'cart': ('holz', 'Large', True),
    'hay': ('stoff', 'Medium', False), 'market_stall': ('holz', 'Large', False), 'well': ('stein', 'Large', True),
    'tent': ('stoff', 'Large', False), 'fence': ('holz', 'Medium', False), 'altar': ('stein', 'Large', True),
    'statue': ('stein', 'Large', True), 'pillar': ('stein', 'Large', True), 'brazier': ('eisen', 'Medium', True),
    'fountain': ('stein', 'Large', True), 'weapon_rack': ('holz', 'Medium', False),
    'cauldron': ('eisen', 'Medium', True), 'cage': ('eisen', 'Large', True), 'grave': ('stein', 'Medium', True),
    'tree': ('holz', 'Large', True), 'rock': ('stein', 'Large', True), 'pine': ('holz', 'Large', True),
    'dead_tree': ('holz', 'Large', True), 'stump': ('holz', 'Medium', True), 'log': ('holz', 'Medium', True),
    'stalagmite': ('stein', 'Medium', True), 'crystals': ('glas', 'Medium', False), 'lever': ('eisen', 'Small', True),
    # Belagerungsgerät: RK und TP aus core/siege.py
    'ballista': ('holz', 'Large', True), 'cannon': ('eisen', 'Large', True), 'mangonel': ('holz', 'Large', True),
    'trebuchet': ('holz', 'Large', True), 'hanging_cauldron': ('eisen', 'Large', True), 'ram': ('holz', 'Large', True),
    'webs': ('stoff', 'Medium', False),  # Spinnweben: RK 10, 15 TP (core/hazards.py)
}
DOOR = ('holz', 'Medium', True)  # Holztür: RK 15, 18 TP
LOCKABLE = ('chest', 'crate', 'barrel', 'sarcophagus', 'wardrobe', 'desk', 'cage')
SOFT = ('holz', 'stoff', 'glas')  # unverschlossen zerschlägt man nur Hindernisse aus diesen Stoffen
LOCK_DC = 15
ARCANE_BONUS = 10  # Arkanes Schloss: +10 auf den SG zum Knacken und Aufbrechen
TOOLS = 'Diebeswerkzeug'
MAX_HP = 150  # Tribok (core/siege.py); gewöhnliche Möbel höchstens 27

# Wahlmöglichkeiten beim Benutzen (Schlüssel, Text); 'use' ist das bisherige Benutzen
USE, TOGGLE, PICK, FORCE, SMASH, LOCK, UNLOCK = 'use', 'toggle', 'pick', 'force', 'smash', 'lock', 'unlock'
DISARM, STUDY, REACH, REVEAL = 'disarm', 'study', 'reach', 'reveal'  # Giftnadel, Steinfratze, Geheimtür
FREE = 'free'  # aus dem Fallnetz oder aus Spinnweben befreien (core/game_traps.py)
SCRAPE = 'scrape'  # Grünschleim abkratzen (core/game_hazards.py)
LOAD, AIM, FIRE, BATTER = 'load', 'aim', 'fire', 'batter'  # Belagerungsgerät (core/game_siege.py)
CHOICES = (USE, TOGGLE, PICK, FORCE, SMASH, LOCK, UNLOCK, DISARM, STUDY, REACH, REVEAL, FREE, SCRAPE, LOAD, AIM, FIRE,
           BATTER)
DM_ONLY = (LOCK, UNLOCK, REVEAL)  # nur die Spielleitung (nicht über das Netz von Spielern)


def is_door(tile):
    return isinstance(tile, dict) and tile.get('type') == 'Door' and not tile.get('furniture')


def hidden_door(tile):
    """Noch nicht entdeckte Geheimtür: für alle eine Wand."""
    return is_door(tile) and tile.get('secret') is True and not tile.get('found')


def secret_dc(tile):
    dc = tile.get('secret_dc') if isinstance(tile, dict) else None
    from core.traps import SECRET_DC
    return dc if type(dc) is int and 5 <= dc <= 30 else SECRET_DC


def holder(tile):
    """Wo die Angaben zum Gegenstand stehen: das Feld (Tür) oder das Möbelstück; sonst None."""
    if is_door(tile):
        return tile
    furniture = tile.get('furniture') if isinstance(tile, dict) else None
    return furniture if isinstance(furniture, dict) and item_key(furniture_type(furniture)) in OBJECTS else None


def kind_of(tile):
    if is_door(tile):
        return 'door'
    furniture = tile.get('furniture') if isinstance(tile, dict) else None
    return item_key(furniture_type(furniture)) if isinstance(furniture, dict) else None


def label_of(tile):
    if is_door(tile):
        return 'Tür'
    furniture = tile.get('furniture') if isinstance(tile, dict) else None
    return item_label(furniture_type(furniture)) if isinstance(furniture, dict) else 'Gegenstand'


def stats(tile):
    """{'ac', 'hp', 'material', 'size', 'resilient'} des Gegenstands auf dem Feld oder None."""
    kind = kind_of(tile)
    data = DOOR if kind == 'door' else OBJECTS.get(kind)
    if data is None:
        return None
    substance, size, resilient = data
    out = {'ac': SUBSTANCES[substance][1], 'hp': SIZE_HP[size][1 if resilient else 0],
           'material': SUBSTANCES[substance][0], 'size': size, 'resilient': resilient}
    from core import siege
    if kind in siege.STATS:  # Belagerungsgerät: eigene RK, TP und Schadensschwelle
        data = siege.STATS[kind]
        out.update(ac=data['ac'], hp=data['hp'], threshold=data.get('threshold', 0))
    from core import hazards
    if kind == hazards.WEBS:
        out.update(ac=hazards.WEB_AC, hp=hazards.WEB_HP, material='Spinnweben')
    return out


def breakable(tile):
    """Kann man den Gegenstand zerschlagen? (zerbrochene Türen und Mimics nicht)"""
    spot = holder(tile)
    if spot is None or stats(tile) is None:
        return False
    if is_door(tile):
        return not tile.get('broken')
    return not spot.get('is_mimic')


def hp_left(tile):
    info = stats(tile)
    if info is None:
        return 0
    damage = (holder(tile) or {}).get('damage', 0)
    return max(0, info['hp'] - (damage if type(damage) is int else 0))


def lockable(tile):
    if is_door(tile):
        return not tile.get('broken')
    return kind_of(tile) in LOCKABLE


def locked(tile, who=None):
    """Verschlossen? Wer das Arkane Schloss gewirkt hat (``who``), öffnet es trotzdem."""
    spot = holder(tile) if is_door(tile) or kind_of(tile) in LOCKABLE else None
    if not (spot and spot.get('locked')):
        return False
    return not (who and spot.get('arcane') == who)


def lock_dc(tile):
    """SG des Schlosses (Knacken und Aufbrechen), mit Arkanem Schloss +10."""
    spot = holder(tile) or {}
    dc = spot.get('lock_dc') if type(spot.get('lock_dc')) is int else LOCK_DC
    return dc + (ARCANE_BONUS if spot.get('arcane') else 0)


def smashable(tile, can_use=True, who=None):
    """Bietet Benutzen das Zerschlagen an? Verschlossenes immer; sonst nur Hindernisse aus Holz, Stoff oder Glas, die
    man nicht anders benutzt (Tisch, Fass, Zaun). Unverschlossene Türen öffnet man einfach."""
    if not breakable(tile):
        return False
    if locked(tile, who):
        return True
    from core import siege
    if kind_of(tile) in siege.STATS:  # Belagerungsgerät kann man immer zerschlagen
        return True
    if is_door(tile) or can_use:
        return False
    return OBJECTS[kind_of(tile)][0] in SOFT


def needs_choice(options):
    """Fragt Benutzen nach? Nur wenn es mehr gibt als das gewöhnliche Öffnen oder Benutzen. options: Paare
    (Schlüssel, Text) oder nur Schlüssel."""
    return any((item[0] if isinstance(item, tuple) else item) not in (USE, TOGGLE) for item in options)


def choices(tile, *, dm=False, can_use=True, who=None):
    """Was man mit dem Feld tun kann: [(Schlüssel, Text)]. dm: auch Abschließen und Aufschließen.
    can_use: Das bisherige Benutzen (Durchsuchen, Hebel, Falle entschärfen) ist möglich. who: Name der Figur (das
    eigene Arkane Schloss hält sie nicht auf)."""
    from core import traps
    out = []
    if not isinstance(tile, dict):
        return out
    if hidden_door(tile):  # für die Helden nur Wand; die Spielleitung kann sie aufdecken
        if not dm:
            return out
        out.append((REVEAL, 'Geheimtür aufdecken (Spielleitung)'))
    from core import siege
    if kind_of(tile) in siege.STATS:  # Belagerungsgerät (core/game_siege.py)
        return out + _siege_choices(tile)
    if kind_of(tile) == traps.FACE:  # Steinfratze mit der Kugel der Vernichtung
        if not (holder(tile) or {}).get('known'):
            out.append((STUDY, 'Untersuchen (Arkane Kunde)'))
        out.append((REACH, 'Hineingreifen'))
        return out
    shut = locked(tile, who)
    door = is_door(tile)
    if door:
        if not shut:
            out.append((TOGGLE, 'Schließen' if tile.get('open') else 'Öffnen'))
    elif can_use and not shut:
        out.append((USE, 'Benutzen'))
    if shut:
        dc = f', SG {lock_dc(tile)}' if dm else ''  # den SG kennt nur die Spielleitung
        out.append((PICK, f'Schloss knacken ({TOOLS}{dc})'))
        out.append((FORCE, f'Aufbrechen (Stärke{dc})'))
    furniture = tile.get('furniture')
    if traps.has_needle(furniture) and (furniture.get('needle_found') or dm):
        out.append((DISARM, f'Giftnadel entschärfen ({TOOLS})'))
    if smashable(tile, can_use, who):
        info = stats(tile)
        out.append((SMASH, f"Zerschlagen (RK {info['ac']}, {hp_left(tile)} TP)"))
    if dm and lockable(tile):
        out.append((UNLOCK, 'Aufschließen (Spielleitung)') if locked(tile) else (LOCK, 'Abschließen (Spielleitung)'))
    return out


def _siege_choices(tile):
    from core import siege
    furniture = tile['furniture']
    kind = siege.kind_of(furniture)
    data = siege.STATS[kind]
    loaded, aimed = siege.ready(furniture)
    out = []
    if kind == siege.RAM:
        out.append((BATTER, f"Rammen (mindestens {data['crew']} Figuren am Rammbock)"))
    elif kind == siege.CAULDRON:
        out.append((FIRE, 'Siedendes Öl auskippen') if loaded else (LOAD, 'Füllen und erhitzen (Aktion)'))
    else:
        if not loaded:
            done = int(furniture.get('loaded', 0) or 0)
            out.append((LOAD, f"Laden (Aktion, {done}/{data['load']})" if data['load'] > 1 else 'Laden (Aktion)'))
        target = furniture.get('target')
        if target and not aimed:
            out.append((AIM, f"Weiter zielen auf {target} oder neues Ziel …"))
        else:
            out.append((AIM, 'Neues Ziel wählen …' if target else 'Zielen …'))
        if loaded and aimed:
            out.append((FIRE, f"Feuern auf {target} (Aktion)"))
    info = stats(tile)
    out.append((SMASH, f"Zerschlagen (RK {info['ac']}, {hp_left(tile)} TP)"))
    return out


def describe(tile, dm=True):
    """Zusatz für „Ansehen“: Schloss, dazu RK und TP, wenn es verschlossen oder schon beschädigt ist. Den SG des
    Schlosses sieht nur die Spielleitung, wie bei Fallen."""
    from core import siege
    info = stats(tile)
    gear = kind_of(tile) in siege.STATS
    if info is not None and not (locked(tile) or hp_left(tile) < info['hp'] or gear):
        info = None  # gewöhnliche Tür, offene Truhe, Tisch: kein Zusatz
    parts = [siege.state_text(tile['furniture'], dm)] if gear else []
    if locked(tile) and dm:  # „verschlossen“ sagt schon der Text davor (core/map_look.py)
        spot = holder(tile) or {}
        parts.append(f'Schloss: SG {lock_dc(tile)}' + (', Arkanes Schloss' if spot.get('arcane') else '') + '.')
    if is_door(tile) and tile.get('broken'):
        parts.append('Zerbrochen.')
    elif info is not None and breakable(tile):
        left = hp_left(tile)
        hp = f"{left}/{info['hp']}" if left < info['hp'] else str(info['hp'])
        limit = f", Schadensschwelle {info['threshold']}" if info.get('threshold') else ''
        parts.append(f"{info['material']}: RK {info['ac']}, {hp} TP{limit}, immun gegen Gift und psychischen Schaden.")
    return ' '.join(parts)


def normalize_fields(raw, out, door=False):
    """Schloss und Schaden aus Spielständen prüfen und nach ``out`` übernehmen."""
    if not isinstance(raw, dict):
        return out
    if raw.get('locked') is True:
        out['locked'] = True
    if type(raw.get('lock_dc')) is int and 5 <= raw['lock_dc'] <= 30:
        out['lock_dc'] = raw['lock_dc']
    if isinstance(raw.get('arcane'), str) and 0 < len(raw['arcane']) <= 120:
        out['arcane'] = raw['arcane']
    if type(raw.get('damage')) is int and 0 < raw['damage'] <= MAX_HP:
        out['damage'] = raw['damage']
    if door and raw.get('broken') is True:
        out['broken'] = True
    if door and raw.get('secret') is True:
        out['secret'] = True  # Geheimtür
        if raw.get('found') is True:
            out['found'] = True
        if type(raw.get('secret_dc')) is int and 5 <= raw['secret_dc'] <= 30:
            out['secret_dc'] = raw['secret_dc']
    return out
