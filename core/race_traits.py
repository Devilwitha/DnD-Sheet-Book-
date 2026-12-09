"""Volksmerkmale, die die App ausrechnet (Werte nach dem Spielerhandbuch 2014, eigene Texte).

  hp_bonus(figure)            Zwergische Zähigkeit: +1 TP je Stufe (Hügelzwerg)
  save_advantage(...)         Vorteil auf Rettungswürfe gegen Gift, Bezauberung, Angst oder Magie
  luck(figure, die, rng)      Glückspilz: eine gewürfelte 1 neu würfeln (Halbling)
  d20(figure, rng, mode)      W20 mit Vorteil/Nachteil und Glückspilz
  savage(figure)              Wilde Angriffe: ein Schadenswürfel mehr bei kritischen Nahkampftreffern (Halbork)
  endure(figure)              Unerbittliche Ausdauer: einmal pro langer Rast mit 1 TP stehen bleiben (Halbork)
  breath(figure)              Odemwaffe der Drachenblütigen (Fläche, Schaden, Rettungswurf, SG)
  darkvision(figure)          Dunkelsicht in Feldern (18 m, Dunkelelf 36 m); sunlight_sensitive(figure)
  race_spells(figure)         Zauber aus dem Volk (Tiefling, Dunkelelf, Waldgnom, Hochelf-Zaubertrick)
  pending(figure)             offene Wahlen des Volks: Drachenabstammung, Zaubertrick des Hochelfen
  features(figure)            Einträge für den Charakterbogen (was die App rechnet und was nicht)

Ressourcen (Odemwaffe, Unerbittliche Ausdauer, Zauber aus dem Volk) stehen wie Klassenressourcen in
``used_resources`` und erholen sich mit der Rast (core/class_features.RESOURCES).
"""
import random

HILL_DWARF = 'Zwerg (Hügelzwerg)'
STOUT_HALFLING = 'Halbling (Robuster Halbling)'
HIGH_ELF = 'Elf (Hochelf)'
DROW = 'Elf (Dunkelelf)'
FOREST_GNOME = 'Gnom (Waldgnom)'
DRAGONBORN = 'Drachenblütiger'
HALF_ORC = 'Halbork'
TIEFLING = 'Tiefling'
HALF_ELF = 'Halbelf'

MENTAL = ('Intelligenz', 'Weisheit', 'Charisma')

# Drachenabstammung: Farbe -> (Schadensart, Form, Rettungswurf)
LINE, CONE = 'linie', 'kegel'
ANCESTRY = {
    'Schwarz': ('Säure', LINE, 'Geschicklichkeit'), 'Blau': ('Blitz', LINE, 'Geschicklichkeit'),
    'Messing': ('Feuer', LINE, 'Geschicklichkeit'), 'Bronze': ('Blitz', LINE, 'Geschicklichkeit'),
    'Kupfer': ('Säure', LINE, 'Geschicklichkeit'), 'Gold': ('Feuer', CONE, 'Geschicklichkeit'),
    'Grün': ('Gift', CONE, 'Konstitution'), 'Rot': ('Feuer', CONE, 'Geschicklichkeit'),
    'Silber': ('Kälte', CONE, 'Konstitution'), 'Weiß': ('Kälte', CONE, 'Konstitution'),
}
AREA = {LINE: {'shape': LINE, 'size': 6}, CONE: {'shape': CONE, 'size': 3}}  # 1,5 × 9 m bzw. 4,5 m (Felder)
AREA_TEXT = {LINE: 'Linie 1,5 × 9 m', CONE: 'Kegel 4,5 m'}

# Zauber aus dem Volk: (ab Stufe, Zauber, einmal pro langer Rast mit diesem Grad oder None für Zaubertricks)
RACE_SPELLS = {
    TIEFLING: ((1, 'Thaumaturgie', None), (3, 'Höllischer Tadel', 2), (5, 'Dunkelheit', 2)),
    DROW: ((1, 'Tanzende Lichter', None), (3, 'Feenfeuer', 1), (5, 'Dunkelheit', 2)),
    FOREST_GNOME: ((1, 'Kleine Illusion', None),),
}
RACE_SPELL_ABILITY = {TIEFLING: 'Charisma', DROW: 'Charisma', HIGH_ELF: 'Intelligenz', FOREST_GNOME: 'Intelligenz'}

def race(figure):
    return str(getattr(figure, 'race', '') or '')


def people(figure):
    """'Elf (Hochelf)' -> 'Elf', 'Halbling (Robuster Halbling)' -> 'Halbling'."""
    return race(figure).split(' ')[0]


def _is_hero(figure):
    return hasattr(figure, 'death_saves') or hasattr(figure, 'max_hit_points')


def _level(figure):
    try:
        return max(1, int(getattr(figure, 'level', 1) or 1))
    except (TypeError, ValueError):
        return 1


def _mod(figure, ability):
    try:
        return (int((getattr(figure, 'abilities', None) or {}).get(ability, 10)) - 10) // 2
    except (TypeError, ValueError):
        return 0


def _choice(figure, key):
    data = getattr(figure, 'class_choices', None)
    return data.get(key) if isinstance(data, dict) else None


# -- Zwergische Zähigkeit ------------------------------------------------------------------
def hp_bonus(figure):
    """+1 maximale TP je Stufe für Hügelzwerge."""
    return _level(figure) if _is_hero(figure) and race(figure) == HILL_DWARF else 0


# -- Rettungswürfe ------------------------------------------------------------------------
def save_advantage(figure, ability, against=(), magical=False):
    """Grund für Vorteil aus dem Volk oder ''. ``against``: Zustände, die der Wurf abwehrt."""
    if not _is_hero(figure):
        return ''
    against = tuple(against or ())
    kin = people(figure)
    if 'poisoned' in against:
        if kin == 'Zwerg':
            return 'Zwergische Unverwüstlichkeit'
        if race(figure) == STOUT_HALFLING:
            return 'Widerstandskraft der Robusten'
    if 'charmed' in against and (kin == 'Elf' or race(figure) == HALF_ELF):
        return 'Feenblut'
    if 'frightened' in against and kin == 'Halbling':
        return 'Tapfer'
    if magical and kin == 'Gnom' and ability in MENTAL:
        return 'Gnomische Gerissenheit'
    return ''


def ignores_magic_sleep(figure):
    """Feenblut: magischer Schlaf wirkt nicht (Elfen und Halbelfen)."""
    return people(figure) == 'Elf' or race(figure) == HALF_ELF


# -- Dunkelsicht und Sonnenlicht ------------------------------------------------------------
DARKVISION_PEOPLE = ('Zwerg', 'Elf', 'Gnom')
DARKVISION_RACES = (HALF_ELF, HALF_ORC, TIEFLING)


def darkvision(figure):
    """Dunkelsicht in Feldern: 18 m (12 Felder), Dunkelelfen 36 m (24 Felder), sonst 0."""
    if not _is_hero(figure):
        return 0
    if race(figure) == DROW:
        return 24
    return 12 if people(figure) in DARKVISION_PEOPLE or race(figure) in DARKVISION_RACES else 0


def sunlight_sensitive(figure):
    """Empfindlichkeit gegen Sonnenlicht: Dunkelelfen; bei Gegnern das Merkmal aus dem SRD."""
    if _is_hero(figure):
        return race(figure) == DROW
    return bool((getattr(figure, 'traits', None) or {}).get('sunlight_sensitivity'))


# -- Glückspilz ---------------------------------------------------------------------------
def lucky(figure):
    return _is_hero(figure) and people(figure) == 'Halbling'


def luck(figure, die, rng=random):
    """Glückspilz: eine gewürfelte 1 einmal neu würfeln. Liefert (Wurf, neu gewürfelt)."""
    if die == 1 and lucky(figure):
        return rng.randint(1, 20), True
    return die, False


def d20(figure, rng=random, mode='normal'):
    """W20 mit Vorteil ('advantage') oder Nachteil ('disadvantage'). Glückspilz würfelt eine 1 neu,
    und zwar nur einen Würfel je Wurf. Liefert (behaltener Wurf, neu gewürfelt)."""
    first, again = luck(figure, rng.randint(1, 20), rng)
    if mode not in ('advantage', 'disadvantage'):
        return first, again
    second = rng.randint(1, 20)
    if not again:
        second, again = luck(figure, second, rng)
    return (max(first, second) if mode == 'advantage' else min(first, second)), again


LUCK_NOTE = 'Glückspilz: 1 neu gewürfelt'


# -- Halbork ------------------------------------------------------------------------------
def savage(figure):
    """Wilde Angriffe: kritische Treffer mit Nahkampfwaffen würfeln einen Waffenwürfel mehr."""
    return _is_hero(figure) and race(figure) == HALF_ORC


def endure(figure):
    """Unerbittliche Ausdauer: Fällt der Held auf 0 TP (ohne gleich zu sterben), bleibt er einmal pro langer
    Rast mit 1 TP stehen. True, wenn es gewirkt hat."""
    from core import class_features as cf
    if race(figure) != HALF_ORC or getattr(figure, 'hit_points', 1) > 0:
        return False
    saves = getattr(figure, 'death_saves', None) or {}
    if int(saves.get('failures', 0) or 0) > 0:  # lag schon bei 0 TP: kein neuer Sturz
        return False
    if not cf.spend(figure, 'orc_endurance'):
        return False
    figure.hit_points = 1
    figure.death_saves = {'successes': 0, 'failures': 0}
    return True


# -- Drachenblütige -----------------------------------------------------------------------
def ancestry(figure):
    value = _choice(figure, 'race_dragon') if race(figure) == DRAGONBORN else None
    return value if value in ANCESTRY else ''


def resistances(figure):
    """Schadensresistenz der Drachenabstammung."""
    color = ancestry(figure)
    return {ANCESTRY[color][0]} if color else set()


def breath_dice(level):
    return '5d6' if level >= 16 else '4d6' if level >= 11 else '3d6' if level >= 6 else '2d6'


def breath(figure):
    """Odemwaffe: {'name', 'type', 'save', 'dc', 'damage', 'area', 'area_text'} oder None ohne Abstammung."""
    color = ancestry(figure)
    if not color:
        return None
    from core.rules import proficiency_bonus
    dtype, shape, save = ANCESTRY[color]
    level = _level(figure)
    return {'name': f'Odemwaffe ({color})', 'type': dtype, 'save': save,
            'dc': 8 + _mod(figure, 'Konstitution') + proficiency_bonus(level), 'damage': breath_dice(level),
            'area': dict(AREA[shape]), 'area_text': AREA_TEXT[shape]}


# -- Zauber aus dem Volk -------------------------------------------------------------------
def race_spells(figure):
    """[(Zauber, Grad beim Wirken oder None, Ressource oder None)] nach der Stufe; dazu der Zaubertrick des
    Hochelfen."""
    out = []
    level = _level(figure)
    for need, name, cast_level in RACE_SPELLS.get(race(figure), ()):
        if level >= need:
            out.append((name, cast_level, f'race_spell_{need}' if cast_level else None))
    cantrip = _choice(figure, 'race_cantrip') if race(figure) == HIGH_ELF else None
    if cantrip:
        out.append((str(cantrip), None, None))
    return out


def race_spell_names(figure):
    return [name for name, _lvl, _key in race_spells(figure)]


def race_spell_entry(figure, name):
    """(Grad, Ressource) eines Volkszaubers oder None."""
    for spell, cast_level, key in race_spells(figure):
        if spell == name:
            return cast_level, key
    return None


def resource_label(figure, key):
    """'Höllischer Tadel (Volk)' statt 'Volkszauber ab Stufe 3' auf dem Bogen."""
    for need, name, cast_level in RACE_SPELLS.get(race(figure), ()):
        if cast_level and key == f'race_spell_{need}':
            return f'{name} (Volk)'
    return ''


def spell_ability(figure):
    return RACE_SPELL_ABILITY.get(race(figure), '')


def grant_spells(figure):
    """Trägt die Zauber des Volks in die Zauberliste ein (fehlende kommen dazu). Liefert die neuen Namen."""
    from utils.data_manager import SPELL_DATA
    spells = getattr(figure, 'spells', None)
    if not isinstance(spells, dict):
        return []
    known = {s for names in spells.values() for s in names}
    added = []
    for name in race_spell_names(figure):
        level = (SPELL_DATA.get(name) or {}).get('level')
        if type(level) is int and name not in known:
            spells.setdefault(level, []).append(name)
            added.append(name)
    return added


# -- Ressourcen ---------------------------------------------------------------------------
def resource_max(figure, key):
    if key == 'breath':
        return 1 if ancestry(figure) else 0
    if key == 'orc_endurance':
        return 1 if race(figure) == HALF_ORC else 0
    if key in ('race_spell_3', 'race_spell_5'):
        need = int(key.rsplit('_', 1)[1])
        return 1 if any(n == need and lvl for n, _name, lvl in RACE_SPELLS.get(race(figure), ())) \
            and _level(figure) >= need else 0
    return 0


# -- Wahlen --------------------------------------------------------------------------------
def pending(figure, wizard_cantrips=()):
    """Offene Wahlen des Volks als (Schlüssel, Titel, [(Wert, Anzeige, Text)])."""
    out = []
    if race(figure) == DRAGONBORN and not ancestry(figure):
        out.append(('race_dragon', 'Drachenabstammung', [
            (color, f'{color} ({dtype})', f'Odem: {AREA_TEXT[shape]}, Rettungswurf auf {save}')
            for color, (dtype, shape, save) in ANCESTRY.items()]))
    if race(figure) == HIGH_ELF and not _choice(figure, 'race_cantrip'):
        known = {s for names in (getattr(figure, 'spells', None) or {}).values() for s in names}
        options = [(n, n, 'Zaubertrick der Magier') for n in sorted(wizard_cantrips) if n not in known]
        if options:
            out.append(('race_cantrip', 'Zaubertrick des Hochelfen', options))
    return out


# -- Anzeige -------------------------------------------------------------------------------
def features(figure):
    """Volksmerkmale für den Charakterbogen: was die App ausrechnet, steht im Text."""
    out = []
    kin, full = people(figure), race(figure)

    def add(name, desc):
        out.append({'name': f'Volk: {name}', 'desc': desc})

    if full == HILL_DWARF:
        add('Zwergische Zähigkeit', f'+{hp_bonus(figure)} maximale TP (1 je Stufe), schon eingerechnet.')
    if kin == 'Zwerg':
        add('Zwergische Unverwüstlichkeit', 'Vorteil bei Rettungswürfen gegen Gift, Resistenz gegen Giftschaden. '
            'Wird im Kampf gerechnet.')
        add('Zwergische Rüstung', 'Schwere Rüstung macht dich nicht langsamer. Wird gerechnet.')
    if full == STOUT_HALFLING:
        add('Widerstandskraft der Robusten', 'Vorteil bei Rettungswürfen gegen Gift, Resistenz gegen Giftschaden. '
            'Wird im Kampf gerechnet.')
    if kin == 'Halbling':
        add('Glückspilz', 'Würfelt die App für dich eine 1 auf dem W20 (Angriff, Rettungswurf, Todesrettungswurf, '
            'Initiative, Packen), würfelt sie einmal neu.')
        add('Tapfer', 'Vorteil bei Rettungswürfen gegen Verängstigung. Wird im Kampf gerechnet.')
    if darkvision(figure):
        name = 'Überlegene Dunkelsicht' if full == DROW else 'Dunkelsicht'
        add(name, f'{darkvision(figure) * 1.5:g} m: Dunkelheit wie schwaches Licht. Wird auf der Karte gerechnet '
            '(Sicht, Nebel, Angriffe).')
    if full == DROW:
        add('Empfindlichkeit gegen Sonnenlicht', 'Nachteil bei Angriffen, wenn du oder dein Ziel im Sonnenlicht '
            'steht. Wird auf Karten mit Sonnenlicht gerechnet.')
    if kin == 'Elf' or full == HALF_ELF:
        add('Feenblut', 'Vorteil bei Rettungswürfen gegen Bezauberung; der Zauber Schlaf wirkt nicht. '
            'Wird im Kampf gerechnet.')
    if kin == 'Gnom':
        add('Gnomische Gerissenheit', 'Vorteil bei Rettungswürfen auf Intelligenz, Weisheit und Charisma gegen '
            'Magie. Wird im Kampf gerechnet.')
    if full == HALF_ORC:
        add('Unerbittliche Ausdauer', 'Fällst du auf 0 TP, bleibst du einmal pro langer Rast mit 1 TP stehen. '
            'Wird im Kampf gerechnet.')
        add('Wilde Angriffe', 'Kritische Treffer mit Nahkampfwaffen würfeln einen Waffenwürfel mehr. Wird gerechnet.')
    if full == TIEFLING:
        add('Höllische Resistenz', 'Resistenz gegen Feuerschaden. Wird gerechnet.')
    if full == DRAGONBORN:
        info = breath(figure)
        if info:
            add(f'Drachenabstammung: {ancestry(figure)}', f"Resistenz gegen {info['type']}schaden. Wird gerechnet.")
            add('Odemwaffe', f"{info['area_text']}, {info['damage'].replace('d', 'W')} {info['type']}, "
                f"Rettungswurf auf {info['save']} gegen SG {info['dc']} (halber Schaden bei Erfolg). "
                'Einmal bis zur kurzen oder langen Rast, als Aktion auf der Karte.')
        else:
            add('Drachenabstammung', 'Noch nicht gewählt: unter „Klassenwahlen“ nachholen. Sie bestimmt Odemwaffe '
                'und Resistenz.')
    spells = race_spells(figure)
    if spells:
        parts = [f'{name} (einmal pro langer Rast, Grad {lvl})' if lvl else name for name, lvl, _key in spells]
        ability = spell_ability(figure)
        add('Zauber aus dem Volk', ', '.join(parts) + (f'. Attribut: {ability}.' if ability else '.'))
    return out
