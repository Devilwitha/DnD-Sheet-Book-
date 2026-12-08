"""Klassenmerkmale im Kampf nach SRD 5.1: Ressourcen, Zusatzangriffe, Kampfstile und Klassenaktionen.

Reine Logik ohne Kivy. Verbrauchte Ressourcen stehen in ``Character.used_resources`` ({Schlüssel: Anzahl}).
Das Maximum ergibt sich immer aus Klasse und Stufe, damit ein Stufenaufstieg nichts durcheinanderbringt.
Zeitlich begrenzte Merkmale (Kampfrausch, Ausweichen, Rücksichtsloser Angriff, Bardeninspiration) liegen
als Wirkung mit dem Feld ``feature`` in ``Character.active_effects`` und laufen dort wie Tränke ab.
"""
import random

from core import conditions

BARBARIAN, BARD, CLERIC, DRUID = 'Barbar', 'Barde', 'Kleriker', 'Druide'
FIGHTER, MONK, PALADIN, RANGER = 'Kämpfer', 'Mönch', 'Paladin', 'Waldläufer'
ROGUE, SORCERER, WARLOCK, WIZARD = 'Schurke', 'Hexenmeister', 'Paktmagier', 'Magier'
_ENGLISH = {'Barbarian': BARBARIAN, 'Bard': BARD, 'Cleric': CLERIC, 'Druid': DRUID, 'Fighter': FIGHTER,
            'Monk': MONK, 'Paladin': PALADIN, 'Ranger': RANGER, 'Rogue': ROGUE, 'Sorcerer': SORCERER,
            'Warlock': WARLOCK, 'Wizard': WIZARD}

# Kampfstile: gespeichert wird der englische Schlüssel aus fighting_styles.json
ARCHERY, DEFENSE, DUELING, GREAT_WEAPON = 'Archery', 'Defense', 'Dueling', 'Great Weapon Fighting'
STYLE_NAMES = {ARCHERY: 'Bogenschießen', DEFENSE: 'Verteidigung', DUELING: 'Duellieren',
               GREAT_WEAPON: 'Kampf mit großen Waffen', 'Protection': 'Schutz',
               'Two-Weapon Fighting': 'Kampf mit zwei Waffen'}
CLASS_STYLES = {FIGHTER: (ARCHERY, DEFENSE, DUELING, GREAT_WEAPON, 'Protection'),
                PALADIN: (DEFENSE, DUELING, GREAT_WEAPON, 'Protection'),
                RANGER: (ARCHERY, DEFENSE, DUELING)}

SHORT, LONG = 'short', 'long'
RESOURCES = {  # Schlüssel: (Anzeige, Erholung)
    'second_wind': ('Zweite Luft', SHORT),
    'action_surge': ('Aktionsschub', SHORT),
    'indomitable': ('Unbezwingbar', LONG),
    'rage': ('Kampfrausch', LONG),
    'ki': ('Ki-Punkte', SHORT),
    'bardic': ('Bardeninspiration', LONG),
    'channel': ('Göttliche Macht kanalisieren', SHORT),
    'lay_on_hands': ('Handauflegen (TP)', LONG),
    'sorcery': ('Zauberpunkte', LONG),
    'arcane_recovery': ('Arkane Erholung', LONG),
}
# Markierungen in active_effects (siehe utils/formats.py)
RAGE, DODGE, RECKLESS, BARDIC = 'rage', 'dodge', 'reckless', 'bardic'
MARKERS = (RAGE, DODGE, RECKLESS, BARDIC)
FONT_COST = {1: 2, 2: 3, 3: 5, 4: 6, 5: 7}  # Flexibles Wirken: Zauberpunkte je Zauberplatz
PHYSICAL = ('Wucht', 'Stich', 'Hieb')

ACTION, BONUS, FREE = 'Aktion', 'Bonusaktion', 'frei'


def class_of(figure):
    cls = str(getattr(figure, 'char_class', '') or '')
    return _ENGLISH.get(cls, cls)


def level_of(figure):
    try:
        return max(1, min(20, int(getattr(figure, 'level', 1) or 1)))
    except (TypeError, ValueError):
        return 1


def is_hero(figure):
    return hasattr(figure, 'char_class') and hasattr(figure, 'hit_points')


def _mod(figure, ability):
    return ((getattr(figure, 'abilities', None) or {}).get(ability, 10) - 10) // 2


def proficiency(figure):
    return (level_of(figure) - 1) // 4 + 2


# -- Zusatzangriffe und Würfel ----------------------------------------------------------
def attacks_per_action(figure):
    """Angriffe je Angriffsaktion: Zusätzlicher Angriff ab Stufe 5 (Kämpfer 11: 3, Kämpfer 20: 4)."""
    if not is_hero(figure):
        return 1
    cls, lvl = class_of(figure), level_of(figure)
    if cls == FIGHTER:
        return 4 if lvl >= 20 else 3 if lvl >= 11 else 2 if lvl >= 5 else 1
    if cls in (BARBARIAN, MONK, PALADIN, RANGER) and lvl >= 5:
        return 2
    return 1


def martial_die(level):
    return 4 if level < 5 else 6 if level < 11 else 8 if level < 17 else 10


def rage_bonus(level):
    return 2 if level < 9 else 3 if level < 16 else 4


def rage_uses(level):
    return 2 if level < 3 else 3 if level < 6 else 4 if level < 12 else 5 if level < 17 else 6 if level < 20 else 99


def bardic_die(level):
    return 6 if level < 5 else 8 if level < 10 else 10 if level < 15 else 12


def song_die(level):
    return 0 if level < 2 else 6 if level < 9 else 8 if level < 13 else 10 if level < 17 else 12


def sneak_dice(figure):
    return (level_of(figure) + 1) // 2 if is_hero(figure) and class_of(figure) == ROGUE else 0


def brutal_dice(figure):
    if not is_hero(figure) or class_of(figure) != BARBARIAN:
        return 0
    lvl = level_of(figure)
    return 3 if lvl >= 17 else 2 if lvl >= 13 else 1 if lvl >= 9 else 0


def smite_dice(slot_level, undead_or_fiend=False):
    """Göttlicher Schlag: 2W8 auf Grad 1, +1W8 je Grad darüber (höchstens 5W8), +1W8 gegen Untote und Unholde."""
    return min(5, 1 + int(slot_level)) + (1 if undead_or_fiend else 0)


def ki_dc(figure):
    return 8 + proficiency(figure) + _mod(figure, 'Weisheit')


def channel_dc(figure):
    return 8 + proficiency(figure) + _mod(figure, 'Weisheit')


def destroy_undead_cr(figure):
    """Untote zerstören: höchster HG, der sofort vergeht (Kleriker 5/8/11/14/17)."""
    if class_of(figure) != CLERIC:
        return None
    lvl = level_of(figure)
    for need, cr in ((17, 4), (14, 3), (11, 2), (8, 1), (5, 0.5)):
        if lvl >= need:
            return cr
    return None


def evasion(figure):
    return is_hero(figure) and class_of(figure) in (ROGUE, MONK) and level_of(figure) >= 7


def uncanny_dodge(figure):
    return is_hero(figure) and class_of(figure) == ROGUE and level_of(figure) >= 5


def deflect_missiles(figure):
    return is_hero(figure) and class_of(figure) == MONK and level_of(figure) >= 3


def aura_of_protection(figure):
    """(Reichweite in Feldern, Bonus) der Aura des Schutzes; (0, 0) ohne Aura."""
    if not is_hero(figure) or class_of(figure) != PALADIN or level_of(figure) < 6:
        return 0, 0
    return (6 if level_of(figure) >= 18 else 2), max(1, _mod(figure, 'Charisma'))


def jack_of_all_trades(figure):
    return is_hero(figure) and class_of(figure) == BARD and level_of(figure) >= 2


def speed_bonus(figure, heavy_armor=False, armor=False, shield=False):
    """Zusätzliche Felder: Schnelle Bewegung (Barbar 5) und Ungepanzerte Bewegung (Mönch 2)."""
    cls, lvl = class_of(figure), level_of(figure)
    if cls == BARBARIAN and lvl >= 5 and not heavy_armor:
        return 2
    if cls == MONK and lvl >= 2 and not armor and not shield:
        return 2 + (lvl >= 6) + (lvl >= 10) + (lvl >= 14) + (lvl >= 18)
    return 0


# -- Ressourcen ---------------------------------------------------------------------------
def resource_max(figure, key):
    if not is_hero(figure):
        return 0
    cls, lvl = class_of(figure), level_of(figure)
    if key == 'second_wind':
        return 1 if cls == FIGHTER else 0
    if key == 'action_surge':
        return (2 if lvl >= 17 else 1) if cls == FIGHTER and lvl >= 2 else 0
    if key == 'indomitable':
        return (3 if lvl >= 17 else 2 if lvl >= 13 else 1) if cls == FIGHTER and lvl >= 9 else 0
    if key == 'rage':
        return rage_uses(lvl) if cls == BARBARIAN else 0
    if key == 'ki':
        return lvl if cls == MONK and lvl >= 2 else 0
    if key == 'bardic':
        return max(1, _mod(figure, 'Charisma')) if cls == BARD else 0
    if key == 'channel':
        return (3 if lvl >= 18 else 2 if lvl >= 6 else 1) if cls == CLERIC and lvl >= 2 else 0
    if key == 'lay_on_hands':
        return 5 * lvl if cls == PALADIN else 0
    if key == 'sorcery':
        return lvl if cls == SORCERER and lvl >= 2 else 0
    if key == 'arcane_recovery':
        return 1 if cls == WIZARD else 0
    return 0


def _used(figure):
    used = getattr(figure, 'used_resources', None)
    if not isinstance(used, dict):
        used = {}
        figure.used_resources = used
    return used


def resource_left(figure, key):
    try:
        spent = int(_used(figure).get(key, 0) or 0)
    except (TypeError, ValueError):
        spent = 0
    return max(0, resource_max(figure, key) - spent)


def spend(figure, key, amount=1):
    """Verbraucht ``amount``; False (ohne Änderung), wenn nicht genug übrig ist."""
    if amount <= 0 or resource_left(figure, key) < amount:
        return False
    used = _used(figure)
    used[key] = min(resource_max(figure, key), int(used.get(key, 0) or 0) + amount)
    return True


def regain(figure, key, amount):
    used = _used(figure)
    left = max(0, int(used.get(key, 0) or 0) - max(0, amount))
    if left:
        used[key] = left
    else:
        used.pop(key, None)


def recover(figure, rest):
    """Kurze oder lange Rast: passende Ressourcen zurück. Bardeninspiration ab Stufe 5 schon nach kurzer Rast."""
    used = _used(figure)
    for key in list(used):
        timing = RESOURCES.get(key, ('', LONG))[1]
        if key == 'bardic' and level_of(figure) >= 5:
            timing = SHORT
        if rest == LONG or timing == SHORT:
            used.pop(key, None)
    for key in list(used):
        if key not in RESOURCES:
            used.pop(key, None)


def resource_lines(figure):
    """[(Name, übrig, Maximum)] für den Charakterbogen."""
    out = []
    for key, (label, _rest) in RESOURCES.items():
        maximum = resource_max(figure, key)
        if maximum and maximum < 99:
            out.append((label, resource_left(figure, key), maximum))
        elif maximum:
            out.append((label, 99, 99))
    return out


def arcane_recovery_slots(figure):
    """Arkane Erholung: Zauberplätze mit zusammen höchstens Stufe/2 (aufgerundet), keiner über Grad 5."""
    budget = (level_of(figure) + 1) // 2
    current = {str(k): int(v) for k, v in (getattr(figure, 'current_spell_slots', None) or {}).items()}
    maximum = {str(k): int(v) for k, v in (getattr(figure, 'max_spell_slots', None) or {}).items()}
    regained = {}
    for level in range(min(5, budget), 0, -1):
        key = str(level)
        while budget >= level and current.get(key, 0) + regained.get(key, 0) < maximum.get(key, 0):
            regained[key] = regained.get(key, 0) + 1
            budget -= level
    return regained


# -- Wirkungen auf Zeit ------------------------------------------------------------------
def effect(figure, marker):
    for entry in getattr(figure, 'active_effects', None) or []:
        if isinstance(entry, dict) and entry.get('feature') == marker:
            return entry
    return None


def add_effect(figure, name, marker, rounds, **extra):
    remove_effect(figure, marker)
    entry = {'name': name, 'rounds': int(rounds), 'feature': marker}
    entry.update(extra)
    figure.active_effects = list(getattr(figure, 'active_effects', None) or []) + [entry]
    return entry


def remove_effect(figure, marker):
    before = list(getattr(figure, 'active_effects', None) or [])
    kept = [e for e in before if not (isinstance(e, dict) and e.get('feature') == marker)]
    if len(kept) != len(before):
        figure.active_effects = kept
        return True
    return False


def raging(figure):
    return is_hero(figure) and figure.hit_points > 0 and effect(figure, RAGE) is not None


def dodging(figure):
    return effect(figure, DODGE) is not None and conditions.can_act(figure) and \
        conditions.speed_factor(figure) > 0


def start_of_turn(figure):
    """Ausweichen und Rücksichtsloser Angriff gelten bis zum Beginn des nächsten eigenen Zugs."""
    ended = []
    for marker in (DODGE, RECKLESS):
        entry = effect(figure, marker)
        if entry and remove_effect(figure, marker):
            ended.append(entry.get('name', ''))
    return ended


def drop_to_zero(figure):
    """Bewusstlos: Kampfrausch endet."""
    return remove_effect(figure, RAGE)


# -- Rettungswürfe --------------------------------------------------------------------------
def save_advantage(figure, ability):
    """Grund für Vorteil auf diesen Rettungswurf oder ''."""
    if not is_hero(figure):
        return ''
    keys = conditions.active_keys(figure)
    if ability == 'Geschicklichkeit':
        if class_of(figure) == BARBARIAN and level_of(figure) >= 2 and not keys & {'blinded', 'deafened',
                                                                                    'incapacitated'}:
            return 'Gefahrensinn'
        if dodging(figure):
            return 'Ausweichen'
    if ability == 'Stärke' and raging(figure):
        return 'Kampfrausch'
    return ''


def use_indomitable(figure):
    """Unbezwingbar (Kämpfer 9): einen misslungenen Rettungswurf wiederholen."""
    return is_hero(figure) and spend(figure, 'indomitable')


def use_bardic(figure, missing, rng=random):
    """Bardeninspiration einsetzen, wenn der Würfel einen Fehlschlag noch retten kann. Liefert den Wurf oder 0."""
    entry = effect(figure, BARDIC)
    if entry is None or missing <= 0:
        return 0
    die = int(entry.get('die', 6) or 6)
    if missing > die:
        return 0
    remove_effect(figure, BARDIC)
    return rng.randint(1, die)


# -- Waffenwerte -------------------------------------------------------------------------------
def _equipped(figure, slot):
    from core import items
    return items.equipped(figure, slot)[1]


def monk_ready(figure):
    """Kampfkünste gelten ohne Rüstung und ohne Schild."""
    return class_of(figure) == MONK and not _equipped(figure, 'ruestung') and not _equipped(figure, 'schild')


def _avg(dice):
    from utils.non_ui_helpers import parse_dice
    try:
        count, sides, fixed = parse_dice(str(dice))
    except ValueError:
        return 0
    return count * (sides + 1) / 2 + fixed


def adjust_profile(figure, profile):
    """Klassenmerkmale auf die Waffenwerte: Kampfkünste, Kampfstil, Kampfrausch, Ki-Schläge, Göttlicher Schlag."""
    if not is_hero(figure) or not isinstance(profile, dict):
        return profile
    profile = dict(profile)
    cls, lvl = class_of(figure), level_of(figure)
    props = list(profile.get('properties') or [])
    unarmed = profile.get('name') == 'Unbewaffneter Schlag'
    ranged = bool(profile.get('ranged')) or 'Geschosse' in props
    profile['ranged'] = ranged
    profile['melee'] = not ranged
    if unarmed:
        profile['type'] = profile.get('type') or 'Wucht'
    if cls == MONK and monk_ready(figure) and (unarmed or 'Mönch' in props):
        old = profile.get('ability', 'Stärke')
        best = max(('Stärke', 'Geschicklichkeit'), key=lambda a: _mod(figure, a))
        if best != old:
            delta = _mod(figure, best) - _mod(figure, old)
            profile['to_hit'] = int(profile.get('to_hit', 0)) + delta
            profile['damage_modifier'] = int(profile.get('damage_modifier', 0)) + delta
            profile['ability'] = best
        die = f'1d{martial_die(lvl)}'
        if unarmed or _avg(die) > _avg(profile.get('damage', '1')):
            profile['damage'] = die
        profile['martial_arts'] = True
        if lvl >= 6 and unarmed:
            profile['magical'] = True
    style = getattr(figure, 'fighting_style', None)
    two_handed = 'Zweihändig' in props or bool(profile.get('two_handed'))
    if style == ARCHERY and ranged:
        profile['to_hit'] = int(profile.get('to_hit', 0)) + 2
        profile['style'] = STYLE_NAMES[ARCHERY]
    elif style == DUELING and not ranged and not two_handed and not unarmed:
        profile['damage_modifier'] = int(profile.get('damage_modifier', 0)) + 2
        profile['style'] = STYLE_NAMES[DUELING]
    elif style == GREAT_WEAPON and not ranged and two_handed:
        profile['reroll_low'] = True
        profile['style'] = STYLE_NAMES[GREAT_WEAPON]
    if raging(figure) and not ranged and profile.get('ability') == 'Stärke':
        profile['damage_modifier'] = int(profile.get('damage_modifier', 0)) + rage_bonus(lvl)
        profile['rage'] = rage_bonus(lvl)
    if cls == PALADIN and lvl >= 11 and not ranged:
        profile['extra'] = list(profile.get('extra') or []) + [{'dice': '1d8', 'type': 'Gleißend'}]
    brutal = brutal_dice(figure)
    if brutal and not ranged:
        profile['brutal'] = brutal
    return profile


# -- Angriffsoptionen ------------------------------------------------------------------------
def attack_options(figure):
    """Mögliche Zusatzoptionen für den nächsten Angriff (für den Angriffsdialog)."""
    if not is_hero(figure):
        return {}
    cls, lvl = class_of(figure), level_of(figure)
    out = {}
    if cls == PALADIN and lvl >= 2:
        slots = sorted(int(k) for k, v in (getattr(figure, 'current_spell_slots', None) or {}).items()
                       if str(k).isdigit() and int(v) > 0 and int(k) >= 1)
        if slots:
            out['smite'] = slots
    if cls == MONK and lvl >= 5 and resource_left(figure, 'ki') > 0:
        out['stun'] = True
    if cls == BARBARIAN and lvl >= 2:
        out['reckless'] = True
    if getattr(figure, 'inspiration', False):
        out['inspiration'] = True
    return out


def check_options(figure, profile, options):
    """Prüft die gewählten Optionen. Liefert (bereinigte Optionen, Fehlertext oder '')."""
    if not options:
        return {}, ''
    if not isinstance(options, dict):
        return {}, 'Ungültige Angriffsoptionen.'
    allowed = attack_options(figure)
    out = {}
    smite = options.get('smite')
    if smite not in (None, 0, False):
        if type(smite) is not int or smite not in allowed.get('smite', ()):
            return {}, 'Göttlicher Schlag: Kein freier Zauberplatz auf diesem Grad.'
        if not profile.get('melee', True):
            return {}, 'Göttlicher Schlag geht nur mit Nahkampfwaffen.'
        out['smite'] = smite
    if options.get('stun'):
        if not allowed.get('stun'):
            return {}, 'Lähmschlag: keine Ki-Punkte übrig.'
        if not profile.get('melee', True):
            return {}, 'Lähmschlag geht nur mit Nahkampfangriffen.'
        out['stun'] = True
    if options.get('reckless'):
        if not allowed.get('reckless'):
            return {}, 'Rücksichtsloser Angriff ist nur für Barbaren ab Stufe 2.'
        if not profile.get('melee', True) or profile.get('ability') != 'Stärke':
            return {}, 'Rücksichtsloser Angriff gilt nur für Nahkampfangriffe mit Stärke.'
        out['reckless'] = True
    if options.get('inspiration'):
        if not allowed.get('inspiration'):
            return {}, 'Keine Inspiration vorhanden.'
        out['inspiration'] = True
    return out, ''


# -- Klassenaktionen -------------------------------------------------------------------------
def _entry(key, name, timing, text, option=None, target=None, cost=''):
    return {'key': key, 'option': option, 'name': name, 'timing': timing, 'text': text, 'target': target,
            'cost': cost}


def actions(figure):
    """Alle Klassenaktionen dieser Figur mit Beschreibung (ohne Prüfung des Zugs)."""
    if not is_hero(figure):
        return []
    cls, lvl = class_of(figure), level_of(figure)
    out = []
    if cls == FIGHTER:
        out.append(_entry('second_wind', 'Zweite Luft', BONUS, f'Heilt 1W10+{lvl} TP.',
                          cost=f"{resource_left(figure, 'second_wind')}/1 bis zur Rast"))
        if lvl >= 2:
            out.append(_entry('action_surge', 'Aktionsschub', FREE, 'Eine zusätzliche Aktion in diesem Zug.',
                              cost=f"{resource_left(figure, 'action_surge')}/{resource_max(figure, 'action_surge')}"
                                   ' bis zur Rast'))
    if cls == BARBARIAN:
        if raging(figure):
            out.append(_entry('end_rage', 'Kampfrausch beenden', BONUS, 'Beendet den Kampfrausch.'))
        else:
            uses = resource_max(figure, 'rage')
            out.append(_entry('rage', 'Kampfrausch', BONUS,
                              f'1 Minute: +{rage_bonus(lvl)} Schaden mit Stärke-Nahkampf, Resistenz gegen Wucht, '
                              'Stich und Hieb, Vorteil auf Stärke-Rettungswürfe.',
                              cost='unbegrenzt' if uses >= 99 else f"{resource_left(figure, 'rage')}/{uses} bis zur "
                                                                     'langen Rast'))
    if cls == MONK:
        die = martial_die(lvl)
        out.append(_entry('martial_arts', 'Kampfkunst-Schlag', BONUS,
                          f'Nach einem Angriff: ein waffenloser Schlag (1W{die}).'))
        if lvl >= 2:
            ki = f"{resource_left(figure, 'ki')}/{lvl} Ki"
            out.append(_entry('flurry', 'Schlaghagel', BONUS, 'Nach einem Angriff: zwei waffenlose Schläge.',
                              cost='1 Ki · ' + ki))
            out.append(_entry('patient_defense', 'Geduldige Verteidigung', BONUS,
                              'Ausweichen als Bonusaktion.', cost='1 Ki · ' + ki))
            out.append(_entry('step_of_wind', 'Schritt des Windes', BONUS, 'Spurt als Bonusaktion.',
                              cost='1 Ki · ' + ki))
    if cls == ROGUE and lvl >= 2:
        out.append(_entry('cunning_dash', 'Gewandtes Handeln: Spurt', BONUS, 'Zusätzliche Bewegung als Bonusaktion.'))
    if cls == PALADIN:
        pool = resource_left(figure, 'lay_on_hands')
        out.append(_entry('lay_on_hands', 'Handauflegen', ACTION,
                          'Heilt eine berührte Figur (oder dich) so weit wie nötig aus dem Vorrat.',
                          target='ally', cost=f'{pool}/{5 * lvl} TP im Vorrat'))
    if cls == CLERIC and lvl >= 2:
        cr = destroy_undead_cr(figure)
        text = f'Untote in 9 m: Weisheitsrettungswurf gegen SG {channel_dc(figure)} oder sie fliehen 1 Minute.'
        if cr is not None:
            text += f" Untote bis HG {'1/2' if cr == 0.5 else int(cr)} vergehen sofort."
        out.append(_entry('turn_undead', 'Untote vertreiben', ACTION, text,
                          cost=f"{resource_left(figure, 'channel')}/{resource_max(figure, 'channel')} bis zur Rast"))
    if cls == BARD:
        die = bardic_die(lvl)
        out.append(_entry('bardic', 'Bardeninspiration', BONUS,
                          f'Ein Verbündeter in 18 m erhält einen W{die} für einen Angriff oder Rettungswurf.',
                          target='ally', cost=f"{resource_left(figure, 'bardic')}/{resource_max(figure, 'bardic')}"))
    if cls == SORCERER and lvl >= 2:
        points = resource_left(figure, 'sorcery')
        slots = {str(k): int(v) for k, v in (getattr(figure, 'current_spell_slots', None) or {}).items()}
        maximum = {str(k): int(v) for k, v in (getattr(figure, 'max_spell_slots', None) or {}).items()}
        for level in range(1, 6):
            if slots.get(str(level), 0) > 0:
                out.append(_entry('slot_to_points', f'Zauberplatz Grad {level} → {level} Zauberpunkte', BONUS,
                                  'Flexibles Wirken.', option=level, cost=f'{points}/{lvl} Zauberpunkte'))
        for level, price in FONT_COST.items():
            if slots.get(str(level), 0) < maximum.get(str(level), 0):
                out.append(_entry('points_to_slot', f'{price} Zauberpunkte → Zauberplatz Grad {level}', BONUS,
                                  'Flexibles Wirken.', option=level, cost=f'{points}/{lvl} Zauberpunkte'))
    out.append(_entry('dash', 'Spurt', ACTION, 'Doppelte Bewegung in diesem Zug.'))
    out.append(_entry('dodge', 'Ausweichen', ACTION,
                      'Bis zum nächsten Zug: Angriffe gegen dich mit Nachteil, Vorteil auf Geschicklichkeits-'
                      'Rettungswürfe.'))
    return out


def find_action(figure, key, option=None):
    for entry in actions(figure):
        if entry['key'] == key and (entry['option'] == option or entry['option'] is None and option is None):
            return entry
    return None


def status_labels(figure):
    """Kurze Anzeige auf der Figurenkarte: Kampfrausch, Ausweichen, Konzentration, Inspiration."""
    out = []
    for entry in getattr(figure, 'active_effects', None) or []:
        if isinstance(entry, dict) and entry.get('feature') in MARKERS:
            die = f" W{entry['die']}" if entry.get('feature') == BARDIC and entry.get('die') else ''
            out.append(f"{entry.get('name', '')}{die}")
    conc = getattr(figure, 'concentration', None) or {}
    if conc.get('spell'):
        out.append(f"Konzentration: {conc['spell']}")
    if getattr(figure, 'inspiration', False):
        out.append('Inspiration')
    return out


def summary_lines(figure):
    """Kurzer Text für den Charakterbogen: Ressourcen, Konzentration, Inspiration, aktive Merkmale."""
    lines = [f'{label}: {"unbegrenzt" if left >= 99 else f"{left}/{maximum}"}'
             for label, left, maximum in resource_lines(figure)]
    attacks = attacks_per_action(figure)
    if attacks > 1:
        lines.append(f'Zusätzlicher Angriff: {attacks} Angriffe je Aktion')
    if sneak_dice(figure):
        lines.append(f'Hinterhältiger Angriff: {sneak_dice(figure)}W6')
    if class_of(figure) == MONK:
        lines.append(f'Kampfkünste: 1W{martial_die(level_of(figure))}')
    style = getattr(figure, 'fighting_style', None)
    if style:
        lines.append(f'Kampfstil: {STYLE_NAMES.get(style, style)}')
    conc = getattr(figure, 'concentration', None) or {}
    if conc.get('spell'):
        lines.append(f"Konzentration: {conc['spell']}")
    if getattr(figure, 'inspiration', False):
        lines.append('Inspiration: ja')
    for entry in getattr(figure, 'active_effects', None) or []:
        if isinstance(entry, dict) and entry.get('feature') in MARKERS:
            lines.append(f"Aktiv: {entry.get('name')}")
    return lines
