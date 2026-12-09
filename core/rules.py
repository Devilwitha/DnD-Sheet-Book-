"""D&D-5e-Regeln, die Charakterbogen, DM und Netzwerkspiel gemeinsam nutzen.

Reine Funktionen ohne Kivy: auf Host und Spielern identisch und testbar.
Würfe nehmen einen Zufallsgenerator entgegen (Standard: random), damit
Tests feste Ergebnisse vorgeben können.
"""
import random

from utils.data_manager import CLASS_DATA, SKILL_LIST, WEAPON_DATA
from utils.non_ui_helpers import parse_dice

ABILITIES = ('Stärke', 'Geschicklichkeit', 'Konstitution', 'Intelligenz', 'Weisheit', 'Charisma')
ABILITY_SHORT = {'Stärke': 'ST', 'Geschicklichkeit': 'GE', 'Konstitution': 'KO',
                 'Intelligenz': 'IN', 'Weisheit': 'WE', 'Charisma': 'CH'}
_SAVE_PREFIXES = ('rettungswurf:', 'saving throw:')

# Attribut, mit dem eine Klasse zaubert (Zauber-SG und Zauberangriff)
SPELLCASTING_ABILITY = {
    'Barde': 'Charisma', 'Kleriker': 'Weisheit', 'Druide': 'Weisheit', 'Paladin': 'Charisma',
    'Waldläufer': 'Weisheit', 'Zauberer': 'Charisma', 'Hexenmeister': 'Charisma',
    'Magier': 'Intelligenz',
}

# Finesse: Angriff und Schaden wahlweise mit Stärke oder Geschicklichkeit (der bessere Wert)
FINESSE_WEAPONS = frozenset({'Dolch', 'Rapier', 'Krummsäbel', 'Kurzschwert', 'Peitsche', 'Wurfpfeil'})

# Normale Reichweite in Feldern zu 1,5 m. Wurf- und Fernkampfwaffen nach SRD,
# Waffen mit Reichweite 3 m = 2 Felder. Alles andere: 1 Feld (Nahkampf).
WEAPON_RANGE = {
    'Dolch': 4, 'Handaxt': 4, 'Leichter Hammer': 4, 'Speer': 4, 'Dreizack': 4, 'Wurfpfeil': 4,
    'Wurfspeer': 6, 'Schleuder': 6, 'Handarmbrust': 6, 'Blasrohr': 5,
    'Kurzbogen': 16, 'Leichte Armbrust': 16, 'Schwere Armbrust': 20, 'Langbogen': 30,
    'Glefe': 2, 'Hellebarde': 2, 'Lanze': 2, 'Pike': 2, 'Peitsche': 2,
}

RANGED_WEAPONS = frozenset({'Kurzbogen', 'Leichte Armbrust', 'Schwere Armbrust', 'Langbogen', 'Schleuder',
                            'Handarmbrust', 'Blasrohr'})

NORMAL, ADVANTAGE, DISADVANTAGE = 'normal', 'advantage', 'disadvantage'
MODE_LABELS = {NORMAL: 'Normal', ADVANTAGE: 'Vorteil', DISADVANTAGE: 'Nachteil'}
DICE_SIDES = (4, 6, 8, 10, 12, 20, 100)


# -- Grundwerte ------------------------------------------------------------
def modifier(score):
    return (int(score) - 10) // 2


def proficiency_bonus(level):
    return 2 + (max(1, min(20, int(level or 1))) - 1) // 4


def signed(value):
    return f'{value:+d}'


def _score(character, ability):
    try:
        return int((getattr(character, 'abilities', None) or {}).get(ability, 10))
    except (TypeError, ValueError):
        return 10


def ability_modifier(character, ability):
    return modifier(_score(character, ability))


# -- Rettungswürfe und Fertigkeiten -----------------------------------------
def saving_throw_proficiencies(character):
    """Attribute mit Übung im Rettungswurf (aus Klasse und Kompetenzen)."""
    entries = list(getattr(character, 'proficiencies', None) or [])
    entries += CLASS_DATA.get(getattr(character, 'char_class', ''), {}).get('proficiencies', [])
    found = set()
    for entry in entries:
        text = str(entry).strip()
        lowered = text.casefold()
        for prefix in _SAVE_PREFIXES:
            if lowered.startswith(prefix):
                ability = text[len(prefix):].strip()
                if ability in ABILITIES:
                    found.add(ability)
    return found


def saving_throw_bonus(character, ability):
    bonus = ability_modifier(character, ability)
    if ability in saving_throw_proficiencies(character):
        bonus += proficiency_bonus(character.level)
    from core.items import save_bonus  # Ring/Umhang des Schutzes, Glücksstein …
    return bonus + save_bonus(character)


def skill_proficient(character, skill):
    return skill in (getattr(character, 'proficiencies', None) or [])


def skill_bonus(character, skill):
    ability = SKILL_LIST.get(skill, 'Stärke')
    bonus = ability_modifier(character, ability)
    from core import class_features
    if skill_proficient(character, skill):
        bonus += proficiency_bonus(character.level)
        if skill in class_features.expertise(character):  # Expertise: doppelte Übung
            bonus += proficiency_bonus(character.level)
    else:
        half = proficiency_bonus(character.level) // 2 if class_features.jack_of_all_trades(character) else 0
        if ability in ('Stärke', 'Geschicklichkeit', 'Konstitution'):  # Champion: Bemerkenswerter Athlet
            half = max(half, class_features.athlete_bonus(character))
        bonus += half
    from core.items import check_bonus  # Glücksstein
    return bonus + check_bonus(character)


def passive_perception(character):
    return 10 + skill_bonus(character, 'Wahrnehmung')


# -- Zauber -------------------------------------------------------------------
def spellcasting_ability(character, spell=None):
    """Zauberattribut. Bei Mehrfachklassen das der Klasse, über die der Zauber gelernt wurde."""
    primary = SPELLCASTING_ABILITY.get(getattr(character, 'char_class', ''))
    if spell is None:
        return primary
    from core import class_features, progression
    for cls in class_features.class_levels(character):
        if cls not in SPELLCASTING_ABILITY:
            continue
        names = progression.spell_list(cls, character)
        if any(spell in group for group in names.values()) or spell in progression.subclass_spells(character):
            return SPELLCASTING_ABILITY[cls]
    if primary:
        return primary
    return next((SPELLCASTING_ABILITY[c] for c in class_features.class_levels(character)
                 if c in SPELLCASTING_ABILITY), None)


def spell_save_dc(character):
    ability = spellcasting_ability(character)
    if ability is None:
        return None
    return 8 + proficiency_bonus(character.level) + ability_modifier(character, ability)


def spell_attack_bonus(character):
    ability = spellcasting_ability(character)
    if ability is None:
        return None
    return proficiency_bonus(character.level) + ability_modifier(character, ability)


# -- Waffen -------------------------------------------------------------------
def weapon_profile(character, weapon_name=None):
    """Angriffsbonus, Schaden und Reichweite der Waffe für diesen Charakter.

    Waffen aus dem Gegenstandskatalog (core/items.py) bringen Eigenschaften wie Vielseitig, Finesse,
    Wurfweite, Schadensart, Übung und magische Boni mit; ältere Namen fallen auf weapons.json zurück.
    Klassenmerkmale (Kampfkünste, Kampfstil, Kampfrausch …) rechnet core/class_features.py hinzu.
    """
    from core import class_features
    return class_features.adjust_profile(character, _base_weapon_profile(character, weapon_name))


def _base_weapon_profile(character, weapon_name=None):
    from core import items
    inventory = [e for e in (getattr(character, 'inventory', None) or []) if isinstance(e, dict)]
    if weapon_name is None:
        profile = items.weapon_profile(character)
        if profile:
            return profile
    else:
        for entry in inventory:
            if entry.get('name') == weapon_name and items.resolve(entry)['weapon']:
                return items.weapon_profile(character, entry)
    name = weapon_name or getattr(character, 'equipped_weapon', None) or 'Unbewaffneter Schlag'
    catalog = items.lookup(name)
    if catalog and catalog.get('weapon'):
        return items.weapon_profile(character, {'name': name, 'item': name, 'quantity': 1, 'equipped': True})
    if name not in WEAPON_DATA:
        name = 'Unbewaffneter Schlag'
    info = WEAPON_DATA.get(name) or {'damage': '1', 'ability': 'Stärke'}
    ability = info.get('ability') or 'Stärke'
    if name in FINESSE_WEAPONS:
        ability = max(('Stärke', 'Geschicklichkeit'), key=lambda a: _score(character, a))
    mod = ability_modifier(character, ability)
    try:
        reach = int(info.get('range') or WEAPON_RANGE.get(name, 1))
    except (TypeError, ValueError):
        reach = WEAPON_RANGE.get(name, 1)
    return {
        'name': name,
        'damage': str(info.get('damage') or '1'),
        'ability': ability,
        'damage_modifier': mod,
        'to_hit': mod + proficiency_bonus(getattr(character, 'level', 1)),
        'range': max(1, reach),
        'finesse': name in FINESSE_WEAPONS,
        'type': 'Wucht' if name == 'Unbewaffneter Schlag' else '',
        'magical': False,
        'ranged': name in RANGED_WEAPONS,
    }


def damage_text(profile):
    count, sides, fixed = parse_dice(profile['damage'])
    base = f'{count}W{sides}' if sides else str(fixed)
    if sides and fixed:
        base += signed(fixed)
    mod = profile['damage_modifier']
    return f'{base}{signed(mod)}' if mod else base


# -- Würfe --------------------------------------------------------------------
def roll_d20(mode=NORMAL, rng=random):
    """Gibt (behaltener Wurf, alle Würfe) zurück; bei Vorteil/Nachteil zwei Würfe."""
    first = rng.randint(1, 20)
    if mode not in (ADVANTAGE, DISADVANTAGE):
        return first, [first]
    second = rng.randint(1, 20)
    kept = max(first, second) if mode == ADVANTAGE else min(first, second)
    return kept, [first, second]


def check(bonus, mode=NORMAL, rng=random):
    natural, rolls = roll_d20(mode, rng)
    return {'natural': natural, 'rolls': rolls, 'bonus': int(bonus),
            'total': natural + int(bonus), 'mode': mode if len(rolls) > 1 else NORMAL}


def describe_check(result):
    rolls = result['rolls']
    if len(rolls) > 1:
        text = f"W20 ({MODE_LABELS[result['mode']]}): {rolls[0]} und {rolls[1]}, zählt {result['natural']}"
    else:
        text = f"W20: {result['natural']}"
    text += f" {signed(result['bonus'])} = {result['total']}"
    if result['natural'] == 20:
        text += '\nNatürliche 20!'
    elif result['natural'] == 1:
        text += '\nNatürliche 1!'
    return text


def roll_dice(count, sides, bonus=0, mode=NORMAL, rng=random):
    """Freier Wurf für den Würfeldialog; Vorteil/Nachteil gilt nur für einen W20."""
    count = max(1, min(100, int(count)))
    sides = int(sides)
    if sides < 2 or sides > 1000:
        raise ValueError('Ungültiger Würfel.')
    if count == 1 and sides == 20 and mode in (ADVANTAGE, DISADVANTAGE):
        result = check(bonus, mode, rng)
        return {'label': f'1W20{signed(bonus) if bonus else ""}', 'total': result['total'],
                'text': describe_check(result)}
    rolls = [rng.randint(1, sides) for _ in range(count)]
    total = sum(rolls) + int(bonus)
    label = f'{count}W{sides}{signed(bonus) if bonus else ""}'
    shown = ', '.join(map(str, rolls[:30])) + (' …' if len(rolls) > 30 else '')
    text = f'{label}: [{shown}]'
    if bonus:
        text += f' {signed(bonus)}'
    return {'label': label, 'total': total, 'text': f'{text} = {total}'}


def attack(character, mode=NORMAL, rng=random, weapon_name=None):
    """Angriffswurf mit Schaden: natürliche 20 verdoppelt die Schadenswürfel, 1 verfehlt."""
    profile = weapon_profile(character, weapon_name)
    result = check(profile['to_hit'], mode, rng)
    result['profile'] = profile
    result['critical'] = result['natural'] == 20
    result['fumble'] = result['natural'] == 1
    result['damage'] = None if result['fumble'] else roll_damage(profile, result['critical'], rng)
    return result


def roll_damage(profile, critical=False, rng=random):
    count, sides, fixed = parse_dice(profile['damage'])
    dice = count * (2 if critical else 1)
    rolls = [rng.randint(1, sides) for _ in range(dice)] if sides else []
    total = max(0, sum(rolls) + fixed + profile['damage_modifier'])
    return {'rolls': rolls, 'fixed': fixed, 'modifier': profile['damage_modifier'],
            'total': total, 'critical': critical}


def describe_damage(damage):
    parts = []
    if damage['rolls']:
        parts.append(f"[{', '.join(map(str, damage['rolls']))}]")
    if damage['fixed']:
        parts.append(signed(damage['fixed']) if parts else str(damage['fixed']))
    if damage['modifier']:
        parts.append(signed(damage['modifier']))
    text = ' '.join(parts) or '0'
    suffix = ' (kritisch, doppelte Würfel)' if damage['critical'] else ''
    return f"{text} = {damage['total']} Schaden{suffix}"


# -- Todesrettungswürfe -------------------------------------------------------
def death_save_state(character):
    """Aktueller Stand; über 0 TP immer zurückgesetzt."""
    raw = getattr(character, 'death_saves', None) or {}
    if getattr(character, 'hit_points', 0) > 0:
        return {'successes': 0, 'failures': 0}
    try:
        successes = max(0, min(3, int(raw.get('successes', 0))))
        failures = max(0, min(3, int(raw.get('failures', 0))))
    except (TypeError, ValueError, AttributeError):
        successes = failures = 0
    return {'successes': successes, 'failures': failures}


def death_status(character):
    state = death_save_state(character)
    if getattr(character, 'hit_points', 0) > 0:
        return 'conscious'
    if state['failures'] >= 3:
        return 'dead'
    if state['successes'] >= 3:
        return 'stable'
    return 'dying'


def death_save(character, roll=None, rng=random):
    """Würfelt einen Todesrettungswurf und ändert den Charakter.

    10 oder mehr: Erfolg, darunter Fehlschlag, natürliche 1: zwei Fehlschläge,
    natürliche 20: der Charakter kommt mit 1 TP zu sich. Drei Erfolge = stabil,
    drei Fehlschläge = tot.
    """
    status = death_status(character)
    if status == 'conscious':
        raise ValueError('Todesrettungswürfe gibt es nur bei 0 TP.')
    if status == 'stable':
        raise ValueError(f'{character.name} ist bereits stabil.')
    if status == 'dead':
        raise ValueError(f'{character.name} ist tot.')
    lucky = beacon = False
    if roll is None:
        from core import race_traits
        from core.class_features import BEACON, effect
        roll, lucky = race_traits.luck(character, rng.randint(1, 20), rng)  # Glückspilz: eine 1 neu würfeln
        if effect(character, BEACON) is not None:  # Leuchtfeuer der Hoffnung: Vorteil
            other, again = race_traits.luck(character, rng.randint(1, 20), rng)
            beacon = True
            if other > roll:
                roll, lucky = other, again
    roll = int(roll)
    if not 1 <= roll <= 20:
        raise ValueError('Ungültiger Wurf.')
    state = death_save_state(character)
    if roll == 20:
        character.hit_points = 1
        character.death_saves = {'successes': 0, 'failures': 0}
        return {'roll': roll, 'successes': 0, 'failures': 0, 'status': 'conscious',
                'message': 'Natürliche 20: kommt mit 1 TP wieder zu sich!'}
    from core.class_features import bless_die
    blessed = bless_die(character, rng) if roll != 1 else 0  # Segen: +1W4, auch auf Todesrettungswürfe
    if roll == 1:
        state['failures'] = min(3, state['failures'] + 2)
        message = 'Natürliche 1: zwei Fehlschläge.'
    elif roll + blessed >= 10:
        state['successes'] = min(3, state['successes'] + 1)
        message = 'Erfolg.' if roll >= 10 else f'Erfolg dank Segen (+{blessed}).'
    else:
        state['failures'] = min(3, state['failures'] + 1)
        message = 'Fehlschlag.'
    character.death_saves = state
    status = death_status(character)
    if lucky:
        message = 'Glückspilz: die 1 wird neu gewürfelt. ' + message
    if beacon:
        message = 'Vorteil durch Leuchtfeuer der Hoffnung. ' + message
    if status == 'stable':
        message += ' Drei Erfolge: stabil.'
    elif status == 'dead':
        message += ' Drei Fehlschläge: tot.'
    return dict(state, roll=roll, status=status, message=message)


def damage_at_zero(character, critical=False):
    """Schaden bei 0 TP: ein Fehlschlag (kritischer Treffer: zwei); beendet Stabilität."""
    if getattr(character, 'hit_points', 0) > 0 or death_status(character) == 'dead':
        return death_status(character)
    state = death_save_state(character)
    if state['successes'] >= 3:
        state = {'successes': 0, 'failures': 0}
    state['failures'] = min(3, state['failures'] + (2 if critical else 1))
    character.death_saves = state
    return death_status(character)
