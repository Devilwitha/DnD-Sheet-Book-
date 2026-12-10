"""Gegenstände nach D&D 5e (SRD 5.1): Inventar, Ausrüsten, Einstimmen, Verbrauchen und Regelwirkungen.

Reine Funktionen ohne Kivy, damit Host und Spieler identisch rechnen. Der Katalog steht in
core/item_data.py. Ein Inventareintrag ist ein dict:

  name      Anzeigename, z. B. „Langschwert +1“
  item      Katalogname; fehlt bei eigenen Gegenständen der Spielleitung
  base      Grundgegenstand magischer Waffen und Rüstungen, z. B. „Langschwert“
  quantity  Anzahl (bei Munition einzelne Pfeile)
  equipped  ausgerüstet: Waffe, Rüstung, Schild und getragene Gegenstände
  attuned   eingestimmt (höchstens drei Gegenstände)
  charges   verbleibende Ladungen bzw. Anwendungen
  healing   ältere eigene Heilgegenstände: {'count', 'dice'}
"""
import random
import re

from core import conditions
from core.item_data import ITEMS

UNARMED = 'Unbewaffneter Schlag'
DAMAGE_TYPES = ('Wucht', 'Stich', 'Hieb', 'Feuer', 'Kälte', 'Blitz', 'Donner', 'Gift', 'Säure', 'Nekrotisch',
                'Gleißend', 'Psychisch', 'Energie')
PHYSICAL = ('Wucht', 'Stich', 'Hieb')
MAX_ATTUNED = 3
SLOT_LIMITS = {'ring': 2, 'ioun': 10}
SLOT_LABELS = {'waffe': 'Waffe', 'ruestung': 'Rüstung', 'schild': 'Schild', 'ring': 'Ring', 'hals': 'Hals',
               'umhang': 'Umhang', 'fuesse': 'Füße', 'guertel': 'Gürtel', 'haende': 'Hände', 'arme': 'Arme',
               'kopf': 'Kopf', 'augen': 'Augen', 'ioun': 'Ioun-Stein'}
CATEGORIES = ('Waffen', 'Rüstungen', 'Munition', 'Abenteuerausrüstung', 'Ausrüstungspakete', 'Zauberfokusse',
              'Werkzeuge & Instrumente', 'Tränke', 'Schriftrollen', 'Magische Waffen', 'Magische Rüstungen', 'Ringe',
              'Zauberstäbe', 'Stäbe', 'Ruten', 'Wundersame Gegenstände')
RARITY_COLORS = {'gewöhnlich': 'c9c9d1', 'ungewöhnlich': '3cc98a', 'selten': '4b8bf0', 'sehr selten': 'b06ae8',
                 'legendär': 'f0a030', 'Artefakt': 'e85050', 'unterschiedlich': 'c9c9d1'}
CARRY_KG_PER_STR = 7.5          # Traglast: Stärke × 15 Pfund
COINS_PER_KG = 100              # 50 Münzen wiegen 1 Pfund
RACE_RESIST = {'Zwerg': ('Gift',), 'Tiefling': ('Feuer',)}
SUBRACE_RESIST = {'Halbling (Robuster Halbling)': ('Gift',)}  # Unterart statt ganzes Volk
HEAVY_ARMOR_RACES = ('Zwerg',)  # Zwerge werden durch schwere Rüstung nicht langsamer
PROF_WEAPONS = {
    'Keulen': 'Keule', 'Dolche': 'Dolch', 'Wurfpfeile': 'Wurfpfeil', 'Javelins': 'Wurfspeer', 'Wurfspeere': 'Wurfspeer',
    'Streitkolben': 'Streitkolben', 'Viertelstäbe': 'Kampfstab', 'Kampfstäbe': 'Kampfstab', 'Säbel': 'Krummsäbel',
    'Krummsäbel': 'Krummsäbel', 'Sicheln': 'Sichel', 'Schleudern': 'Schleuder', 'Speere': 'Speer',
    'Handarmbrüste': 'Handarmbrust', 'Kurzschwerter': 'Kurzschwert', 'Langschwerter': 'Langschwert',
    'Rapiere': 'Rapier', 'Leichte Armbrüste': 'Leichte Armbrust', 'Handäxte': 'Handaxt', 'Kampfäxte': 'Streitaxt',
    'Streitäxte': 'Streitaxt', 'Kriegshämmer': 'Kriegshammer', 'Leichte Hämmer': 'Leichter Hammer',
    'Kurzbögen': 'Kurzbogen', 'Langbögen': 'Langbogen',
}
CLASS_KEYWORDS = {'bard': 'Barde', 'cleric': 'Kleriker', 'druid': 'Druide', 'paladin': 'Paladin',
                  'ranger': 'Waldläufer', 'sorcerer': 'Zauberer', 'warlock': 'Hexenmeister', 'wizard': 'Magier'}
SPELLCASTERS = ('Barde', 'Kleriker', 'Druide', 'Paladin', 'Waldläufer', 'Zauberer', 'Hexenmeister', 'Magier')
PASSIVE_KEYS = ('ac', 'save', 'check', 'ac_unarmored', 'set', 'add', 'resist', 'immune', 'speed_min', 'speed_mult',
                'unarmored_base', 'ranged_damage', 'spell_attack', 'no_str_req', 'no_stealth_dis', 'crit_immune',
                'ac_min', 'swim', 'swim_easy', 'water_breathing', 'feather_fall', 'free_movement', 'disease_immune',
                'ice_walk')
# Geländeregeln magischer Gegenstände (core/terrain.py); der Katalog in core/item_data.py bleibt unberührt
TERRAIN_EFFECTS = {
    'Ring des Schwimmens': {'swim': True},
    'Umhang des Mantarochens': {'swim': True, 'water_breathing': True},
    'Handschuhe des Schwimmens und Kletterns': {'swim_easy': True},
    'Ring des Federfalls': {'feather_fall': True},
    'Ring der Bewegungsfreiheit': {'free_movement': True},
    'Trank der Wasseratmung': {'timed': {'rounds': 600, 'water_breathing': True}},
    'Talisman der Gesundheit': {'disease_immune': True},
    'Stiefel der Winterlande': {'ice_walk': True},  # Eis und tiefer Schnee behindern nicht (core/environment.py)
}


_POISON_ACTIONS = {}


def _poison_actions():
    """Gifte (core/afflictions.py): Verletzungs- und Kontaktgifte auf die Waffe auftragen, Atemgifte freisetzen.
    Speisegifte verabreicht die Spielleitung. Erst beim ersten Gebrauch gebaut (core.afflictions braucht items)."""
    if _POISON_ACTIONS:
        return _POISON_ACTIONS
    from core.afflictions import INHALED, POISONS, WEAPON_KINDS
    out = _POISON_ACTIONS
    for name, info in POISONS.items():
        if info['kind'] in WEAPON_KINDS:
            out[name] = {'action': {'kind': 'coat', 'poison': name, 'consume': True}}
        elif info['kind'] == INHALED:
            out[name] = {'action': {'kind': 'poison_cloud', 'poison': name, 'range': 1, 'consume': True}}
    return out
_GENERIC_BONUS = re.compile(r'^(Waffe|Rüstung|Geschosse) \+(\d)$')
_STACK_SUFFIX = re.compile(r' \(\d+\)$')
_DICE = re.compile(r'^(\d{1,3})d(\d{1,3})$')


# -- Katalog ---------------------------------------------------------------------
def lookup(name):
    return ITEMS.get(name) if isinstance(name, str) else None


def base_options(item):
    """Erlaubte Grundgegenstände für magische Waffen/Rüstungen wie „Waffe +1“ oder „Flammenzunge“."""
    item = lookup(item) if isinstance(item, str) else item
    kind = (item or {}).get('base_kind')
    if not kind:
        return []
    out = []
    for name, entry in ITEMS.items():
        if entry.get('magic'):
            continue
        weapon, armor = entry.get('weapon') or {}, entry.get('armor') or {}
        ok = {
            'weapon': entry['kind'] == 'waffe',
            'sword': weapon.get('group') == 'schwert',
            'axe': weapon.get('group') == 'axt',
            'axe_or_sword': weapon.get('group') in ('axt', 'schwert'),
            'slashing_sword': weapon.get('group') == 'schwert' and weapon.get('type') == 'Hieb',
            'armor': entry['kind'] == 'ruestung',
            'armor_mh': armor.get('type') in ('mittel', 'schwer'),
            'armor_mh_nohide': armor.get('type') in ('mittel', 'schwer') and name != 'Fellrüstung',
            'ammunition': entry['kind'] == 'munition',
        }.get(kind, False)
        if ok:
            out.append(name)
    return sorted(out)


def _short(name):
    return _STACK_SUFFIX.sub('', name)


def display_name(item_name, base=None):
    item = ITEMS[item_name]
    if base and item.get('base_kind'):
        match = _GENERIC_BONUS.match(item_name)
        if match:
            return f'{_short(base)} +{match.group(2)}'
        return f'{item_name} ({_short(base)})'
    return _short(item_name)


def new_entry(item_name, base=None, quantity=None):
    """Neuer Inventareintrag aus dem Katalog; quantity None = übliche Packungsgröße (z. B. 20 Pfeile)."""
    item = lookup(item_name)
    if item is None:
        raise ValueError('Unbekannter Gegenstand.')
    if item.get('base_kind'):
        if base not in base_options(item):
            raise ValueError(f'Für „{item_name}“ bitte einen passenden Grundgegenstand wählen.')
    else:
        base = None
    count = item.get('stack', 1) if quantity is None else quantity
    if type(count) is not int or not 1 <= count <= 9999:
        raise ValueError('Ungültige Anzahl.')
    entry = {'name': display_name(item_name, base), 'item': item_name, 'quantity': count}
    if base:
        entry['base'] = base
    charges = (item.get('effects') or {}).get('charges') or (item.get('effects') or {}).get('uses')
    if charges:
        entry['charges'] = charges
    return entry


def normalize_entry(entry):
    """Bereinigt einen Inventareintrag aus Spielständen oder vom Netzwerk; unbrauchbare Einträge → None."""
    if not isinstance(entry, dict) or not isinstance(entry.get('name'), str) or not entry['name'].strip():
        return None
    out = {'name': entry['name'].strip()[:120]}
    qty = entry.get('quantity', 1)
    out['quantity'] = qty if type(qty) is int and 0 <= qty <= 99999 else 1
    for key in ('item', 'base'):
        if isinstance(entry.get(key), str) and entry[key] in ITEMS:
            out[key] = entry[key]
    if 'item' not in out and out['name'] in ITEMS:
        out['item'] = out['name']
    for key in ('equipped', 'attuned', 'offhand'):
        if entry.get(key) is True:
            out[key] = True
    if type(entry.get('charges')) is int and 0 <= entry['charges'] <= 1000:
        out['charges'] = entry['charges']
    healing = entry.get('healing')
    if isinstance(healing, dict) and type(healing.get('count')) is int and type(healing.get('dice')) is int:
        out['healing'] = {'count': healing['count'], 'dice': healing['dice']}
    if isinstance(entry.get('note'), str):
        out['note'] = entry['note'][:300]
    return out


def resolve(entry):
    """Regelsicht auf einen Eintrag: Katalog, Grundgegenstand, Waffe, Rüstung, Wirkungen."""
    item = lookup(entry.get('item')) or lookup(entry.get('name'))
    base = lookup(entry.get('base') or (item or {}).get('base'))
    effects = dict((item or {}).get('effects') or {})
    effects.update(TERRAIN_EFFECTS.get((item or {}).get('name'), {}))
    effects.update(_poison_actions().get((item or {}).get('name'), {}))
    if not item and isinstance(entry.get('healing'), dict):
        h = entry['healing']
        effects['heal'] = f"{h.get('count', 1)}d{h.get('dice', 4)}"
    weapon = (item or {}).get('weapon') or ((base or {}).get('weapon') if base else None)
    armor = (item or {}).get('armor') or ((base or {}).get('armor') if base else None)
    slot = (item or {}).get('slot')
    if base and not slot:
        slot = base.get('slot')
    stack = (item or {}).get('stack', 1)
    weight = (base or item or {}).get('weight', 0) if base else (item or {}).get('weight', 0)
    return {
        'name': entry.get('name', ''), 'item': item, 'base': base, 'weapon': weapon, 'armor': armor,
        'effects': effects, 'slot': slot, 'magic': bool((item or {}).get('magic')),
        'attune': bool((item or {}).get('attune')), 'unit_weight': (weight or 0) / max(1, stack),
        'icon': (item or {}).get('icon', 'beutel'), 'consumable': bool((item or {}).get('consumable'))
        or 'heal' in effects, 'kind': (item or {}).get('kind', 'eigen'),
    }


def describe(entry):
    """Kurze Regelzeile für Listen: Schaden, RK, Ladungen, Gewicht."""
    info = resolve(entry)
    parts = []
    weapon, armor = info['weapon'], info['armor']
    bonus = info['effects'].get('bonus', 0)
    if weapon:
        dmg = weapon['damage'].replace('d', 'W')
        if bonus:
            dmg += f'+{bonus}'
        parts.append(f"{dmg} {weapon.get('type', '')}".strip())
        if weapon.get('versatile'):
            parts.append(f"zweihändig {weapon['versatile'].replace('d', 'W')}")
        props = [p for p in weapon.get('properties', []) if p not in ('Vielseitig', 'Mönch')]
        if props:
            parts.append(', '.join(props))
    if armor:
        if armor['type'] == 'schild':
            parts.append(f'RK +{2 + bonus}')
        else:
            dex = {None: ' + GE', 2: ' + GE (max. 2)', 0: ''}.get(armor.get('dex_max'), '')
            parts.append(f"RK {armor['ac'] + bonus}{dex}")
            if armor.get('str_min') and not info['effects'].get('no_str_req'):
                parts.append(f"ST {armor['str_min']}")
    if 'heal' in info['effects']:
        parts.append('Heilt ' + info['effects']['heal'].replace('d', 'W'))
    if 'charges' in entry:
        parts.append(f"{entry['charges']} Ladungen")
    if info['attune']:
        parts.append('eingestimmt' if entry.get('attuned') else 'Einstimmung nötig')
    weight = info['unit_weight'] * entry.get('quantity', 1)
    if weight:
        parts.append(f'{weight:.2f}'.rstrip('0').rstrip('.').replace('.', ',') + ' kg')
    return ' · '.join(p for p in parts if p)


# -- Wirkungen -------------------------------------------------------------------
def _inventory(character):
    return [e for e in (getattr(character, 'inventory', None) or []) if isinstance(e, dict)]


def is_active(entry, info=None):
    info = info or resolve(entry)
    if entry.get('quantity', 1) <= 0:
        return False
    if info['slot'] and not entry.get('equipped'):
        return False
    return not info['attune'] or bool(entry.get('attuned'))


def active_effects(character):
    """Alle gerade wirkenden Dauerwirkungen: getragene/eingestimmte Gegenstände und Tränke auf Zeit."""
    out = []
    for entry in _inventory(character):
        info = resolve(entry)
        if info['consumable'] or not is_active(entry, info):
            continue
        effects = {k: v for k, v in info['effects'].items() if k in PASSIVE_KEYS}
        if effects:
            out.append(effects)
    for effect in getattr(character, 'active_effects', None) or []:
        if isinstance(effect, dict):
            out.append({k: v for k, v in effect.items() if k in PASSIVE_KEYS})
    return out


def total(character, key):
    value = 0
    for effects in active_effects(character):
        try:
            value += int(effects.get(key, 0) or 0)
        except (TypeError, ValueError):
            continue
    return value


def has_flag(character, key):
    return any(effects.get(key) for effects in active_effects(character))


def _race_key(character):
    return str(getattr(character, 'race', '') or '').split(' ')[0]


def resistances(character):
    from core import class_features
    found = set(RACE_RESIST.get(_race_key(character), ()))
    found.update(SUBRACE_RESIST.get(str(getattr(character, 'race', '') or ''), ()))
    from core import race_traits
    found.update(race_traits.resistances(character))  # Drachenabstammung
    for effects in active_effects(character):
        found.update(t for t in effects.get('resist', []) if t in DAMAGE_TYPES)
    found.update(t for t in class_features.damage_resistances(character) if t in DAMAGE_TYPES)
    return found


def immunities(character):
    from core import class_features
    found = set()
    for effects in active_effects(character):
        found.update(t for t in effects.get('immune', []) if t in DAMAGE_TYPES)
    found.update(t for t in class_features.damage_immunities(character) if t in DAMAGE_TYPES)
    return found


def adjust_abilities(character, abilities):
    """Attributswerte mit Gegenständen: „add“ (bis 20), danach „set“ (Mindestwert, z. B. Gürtel)."""
    out = dict(abilities)
    effects = active_effects(character)
    for eff in effects:
        for ability, amount in (eff.get('add') or {}).items():
            if ability in out and type(amount) is int and out[ability] < 20:
                out[ability] = min(20, out[ability] + amount)
    for eff in effects:
        for ability, value in (eff.get('set') or {}).items():
            if ability in out and type(value) is int:
                out[ability] = max(out[ability], value)
    return out


def _mod(character, ability):
    try:
        return (int((getattr(character, 'abilities', None) or {}).get(ability, 10)) - 10) // 2
    except (TypeError, ValueError):
        return 0


def equipped(character, slot):
    for index, entry in enumerate(_inventory(character)):
        if entry.get('equipped') and entry.get('quantity', 1) > 0 and resolve(entry)['slot'] == slot:
            return index, entry
    return None, None


def _proficiency_entries(character):
    from utils.data_manager import CLASS_DATA
    entries = list(getattr(character, 'proficiencies', None) or [])
    entries += CLASS_DATA.get(getattr(character, 'char_class', ''), {}).get('proficiencies', [])
    return {str(e).strip() for e in entries}


def weapon_proficient(character, info):
    weapon = info.get('weapon')
    if not weapon:
        return True
    from core import class_features
    if class_features.pact(character) == 'blade' and not weapon.get('ranged') and \
            'Geschosse' not in (weapon.get('properties') or []):
        return True  # Pakt der Klinge: geübt mit der Paktwaffe
    profs = _proficiency_entries(character)
    if weapon['category'] == 'einfach' and 'Einfache Waffen' in profs:
        return True
    if weapon['category'] == 'kriegs' and 'Kriegswaffen' in profs:
        return True
    name = (info.get('base') or info.get('item') or {}).get('name')
    return any(PROF_WEAPONS.get(p) == name for p in profs)


def armor_proficient(character, info):
    armor = info.get('armor')
    if not armor:
        return True
    profs = _proficiency_entries(character)
    if armor['type'] == 'schild':
        return 'Schilde' in profs
    if 'Alle Rüstungen' in profs:
        return True
    needed = {'leicht': ('Leichte Rüstung',), 'mittel': ('Mittelschwere Rüstung',), 'schwer': ('Schwere Rüstung',)}
    if (info.get('item') or {}).get('id') == 'elven-chain':
        return True
    return any(n in profs for n in needed.get(armor['type'], ()))


_LEGACY_ARMOR_WORDS = ('rüstung', 'armor', 'ketten', 'leder', 'platten', 'brustpanzer', 'schienen', 'schuppen')


def _legacy_gear(character):
    """Rüstung oder Schild in der älteren Ausrüstungsliste (Name → RK-Bonus)?"""
    names = [str(n).casefold() for n in (getattr(character, 'equipment', None) or {})]
    armored = any(any(word in name for word in _LEGACY_ARMOR_WORDS) for name in names)
    shield = any('schild' in name or 'shield' in name for name in names)
    return armored, shield


def armor_class(character):
    """(RK, Aufschlüsselung) nach Rüstung, Schild, Gegenständen und Klassenmerkmalen."""
    from core import class_features
    beast = class_features.beast_data(character)
    if beast is not None:  # Tiergestalt: RK des Tiers
        ac = int(beast.get('ac', 10) or 10)
        return ac, [f"Tiergestalt {class_features.wild_shape(character)['beast']} {ac}"]
    dex = _mod(character, 'Geschicklichkeit')
    parts = []
    _ai, armor_entry = equipped(character, 'ruestung')
    _si, shield_entry = equipped(character, 'schild')
    legacy_armor, legacy_shield = _legacy_gear(character)
    cls = getattr(character, 'char_class', '')
    if armor_entry:
        info = resolve(armor_entry)
        armor = info['armor'] or {'ac': 10, 'dex_max': None}
        dex_part = dex if armor.get('dex_max') is None else min(dex, armor['dex_max'])
        ac = armor['ac'] + dex_part
        parts.append(f"{armor_entry['name']} {armor['ac']}" + (f' + GE {dex_part}' if armor.get('dex_max') != 0 else ''))
        bonus = info['effects'].get('bonus', 0) if (not info['attune'] or armor_entry.get('attuned')) else 0
        if bonus:
            ac += bonus
            parts.append(f'magisch +{bonus}')
    else:
        from core import class_features
        base = 10
        robe = max((e.get('unarmored_base', 0) for e in active_effects(character)), default=0)
        natural = class_features.natural_armor(character)  # Drachenblut, Rüstung der Schatten: 13 + GE
        ability = class_features.unarmored_defense(character) or (
            'Konstitution' if cls in ('Barbar', 'Barbarian') else 'Weisheit' if cls in ('Mönch', 'Monk') else None)
        if ability == 'Konstitution' and legacy_armor:
            ability = None
        elif ability == 'Weisheit' and (shield_entry or legacy_armor or legacy_shield):
            ability = None
        defense = _mod(character, ability) if ability else 0
        if robe:
            base = robe
        if natural and natural > base + defense:  # verschiedene RK-Berechnungen zählen nicht zusammen
            base, ability = natural, None
        ac = base + dex
        parts.append(f'ohne Rüstung {base} + GE {dex}')
        if ability:
            ac += defense
            parts.append(f"Ungerüstete Verteidigung + {'KO' if ability == 'Konstitution' else 'WE'} {defense}")
    if shield_entry:
        info = resolve(shield_entry)
        bonus = 2 + (info['effects'].get('bonus', 0) if (not info['attune'] or shield_entry.get('attuned')) else 0)
        ac += bonus
        parts.append(f'Schild +{bonus}')
    from core.class_features import styles as _styles
    if armor_entry and 'Defense' in _styles(character):
        ac += 1
        parts.append('Kampfstil Verteidigung +1')
    extra = total(character, 'ac')
    if extra:
        ac += extra
        parts.append(f'Gegenstände +{extra}')
    if not armor_entry and not shield_entry and not legacy_armor and not legacy_shield:
        unarmored = total(character, 'ac_unarmored')
        if unarmored:
            ac += unarmored
            parts.append(f'ohne Rüstung und Schild +{unarmored}')
    for item, bonus in (getattr(character, 'equipment', None) or {}).items():
        try:
            bonus = int(bonus)
        except (TypeError, ValueError):
            continue
        if bonus:
            ac += bonus
            parts.append(f'{item} {bonus:+d}')
    floor = max([e['ac_min'] for e in active_effects(character) if type(e.get('ac_min')) is int] or [0])
    if floor > ac:  # Rindenhaut: RK mindestens 16
        ac = floor
        parts.append(f'Rindenhaut: mindestens {floor}')
    return ac, parts


def carried_weight(character):
    weight = 0.0
    for entry in _inventory(character):
        weight += resolve(entry)['unit_weight'] * max(0, entry.get('quantity', 1))
    coins = sum(v for v in (getattr(character, 'currency', None) or {}).values() if type(v) is int)
    return round(weight + coins / COINS_PER_KG, 2)


def carrying_capacity(character):
    return round((getattr(character, 'abilities', None) or {}).get('Stärke', 10) * CARRY_KG_PER_STR, 1)


def adjust_speed(character, fields):
    """Bewegung in Feldern mit Rüstung (Mindeststärke), Traglast, Stiefeln und Tränken."""
    speed = fields
    _ai, armor_entry = equipped(character, 'ruestung')
    notes = []
    if armor_entry:
        info = resolve(armor_entry)
        armor = info['armor'] or {}
        str_min = armor.get('str_min') or 0
        if (str_min and (getattr(character, 'abilities', None) or {}).get('Stärke', 10) < str_min
                and not info['effects'].get('no_str_req') and _race_key(character) not in HEAVY_ARMOR_RACES):
            speed -= 2
            notes.append(f'Stärke unter {str_min}: −3 m')
    if carried_weight(character) > carrying_capacity(character):
        speed = min(speed, 1)
        notes.append('überladen')
    from core import class_features  # Schnelle Bewegung, Ungepanzerte Bewegung
    armor = (resolve(armor_entry)['armor'] or {}) if armor_entry else {}
    bonus = class_features.speed_bonus(character, heavy_armor=armor.get('type') == 'schwer',
                                       armor=bool(armor_entry), shield=bool(equipped(character, 'schild')[1]))
    if bonus:
        speed += bonus
        notes.append(f'Klassenmerkmal: +{bonus * 1.5:g} m')
    floor = max((e.get('speed_min', 0) for e in active_effects(character)), default=0)
    if floor and speed < floor:
        speed = floor
    mult = max((e.get('speed_mult', 1) for e in active_effects(character)), default=1)
    return max(0, int(speed * mult)), notes


def save_bonus(character):
    return total(character, 'save')


def check_bonus(character):
    return total(character, 'check')


def stealth_disadvantage(character):
    _ai, armor_entry = equipped(character, 'ruestung')
    if not armor_entry:
        return False
    info = resolve(armor_entry)
    return bool((info['armor'] or {}).get('stealth_dis')) and not info['effects'].get('no_stealth_dis')


# -- Waffen ----------------------------------------------------------------------
def weapon_entry(character):
    index, entry = equipped(character, 'waffe')
    if entry:
        return index, entry
    wanted = getattr(character, 'equipped_weapon', None)
    for index, entry in enumerate(_inventory(character)):
        if entry.get('name') == wanted and resolve(entry)['weapon'] and entry.get('quantity', 1) > 0:
            return index, entry
    return None, None


def weapon_profile(character, entry=None):
    """Angriffswerte der Waffe eines Charakters; None, wenn der Eintrag keine Katalogwaffe ist."""
    if entry is None:
        _i, entry = weapon_entry(character)
    if entry is None:
        return None
    info = resolve(entry)
    weapon = info['weapon']
    if not weapon:
        return None
    effects = info['effects']
    props = weapon.get('properties', [])
    if weapon.get('ranged'):
        ability = 'Geschicklichkeit'
    elif 'Finesse' in props:
        ability = max(('Stärke', 'Geschicklichkeit'), key=lambda a: _mod(character, a))
    else:
        ability = 'Stärke'
    mod = _mod(character, ability)
    bonus = (effects.get('bonus', 0) or 0) if (not info['attune'] or entry.get('attuned')) else 0
    prof = 0
    if weapon_proficient(character, info):
        from core.rules import proficiency_bonus
        prof = proficiency_bonus(getattr(character, 'level', 1))
    _si, shield = equipped(character, 'schild')
    damage = weapon['damage']
    if weapon.get('versatile') and not shield:
        damage = weapon['versatile']
    damage_bonus = mod + bonus
    if weapon.get('ranged') and (info.get('base') or info.get('item') or {}).get('name') in ('Kurzbogen', 'Langbogen'):
        damage_bonus += total(character, 'ranged_damage')
    reach = weapon.get('range', 1)
    if weapon.get('throw_range'):
        reach = max(reach, effects.get('throw_range', weapon['throw_range']))
    return {
        'name': entry['name'], 'damage': damage, 'ability': ability, 'damage_modifier': damage_bonus,
        'to_hit': mod + prof + bonus, 'range': max(1, reach), 'long_range': weapon.get('long_range'),
        'finesse': 'Finesse' in props, 'type': effects.get('damage_type') or weapon.get('type', ''),
        'magical': bool(info['magic']), 'extra': list(effects.get('extra') or []) if is_active(entry, info) or not
        info['attune'] else [], 'crit_extra': effects.get('crit_extra'), 'proficient': bool(prof),
        'properties': list(props), 'ranged': bool(weapon.get('ranged')),
        'two_handed': 'Zweihändig' in props or bool(weapon.get('versatile') and not shield),
        'base': (info.get('base') or info.get('item') or {}).get('name', ''),  # Unterwasserkampf (core/terrain.py)
    }


# -- Ausrüsten und Einstimmen --------------------------------------------------------
def _entry_at(character, index):
    inv = getattr(character, 'inventory', None) or []
    if type(index) is not int or not 0 <= index < len(inv) or not isinstance(inv[index], dict):
        raise ValueError('Gegenstand nicht mehr vorhanden.')
    return inv[index]


def _two_handed(entry):
    weapon = resolve(entry)['weapon'] or {}
    props = weapon.get('properties', [])
    return 'Zweihändig' in props or (resolve(entry)['item'] or {}).get('id') == 'lance'


def equip(character, index):
    """Ausrüsten oder ablegen; räumt belegte Plätze frei. Gibt eine Meldung zurück."""
    entry = _entry_at(character, index)
    info = resolve(entry)
    slot = info['slot']
    if not slot:
        raise ValueError(f"„{entry['name']}“ kann nicht ausgerüstet werden.")
    if entry.get('quantity', 1) <= 0:
        raise ValueError('Gegenstand nicht mehr vorhanden.')
    if (info['item'] or {}).get('base_kind') and not info['base']:
        raise ValueError('Dieser magische Gegenstand braucht einen Grundgegenstand.')
    if entry.get('equipped'):
        entry.pop('equipped', None)
        if slot == 'waffe':
            character.equipped_weapon = UNARMED
        dropped = _drop_bad_offhand(character)
        return f"{character.name} legt {entry['name']} ab." + (f' ({dropped})' if dropped else '')
    notes = []
    inv = _inventory(character)
    same = [e for e in inv if e is not entry and e.get('equipped') and resolve(e)['slot'] == slot]
    while len(same) >= SLOT_LIMITS.get(slot, 1):
        removed = same.pop(0)
        removed.pop('equipped', None)
        notes.append(f"{removed['name']} abgelegt")
    if slot == 'waffe' and _two_handed(entry):
        _si, shield = equipped(character, 'schild')
        if shield:
            shield.pop('equipped', None)
            notes.append(f"{shield['name']} abgelegt (Zweihandwaffe)")
    if slot == 'schild':
        _wi, weapon = equipped(character, 'waffe')
        if weapon and _two_handed(weapon):
            weapon.pop('equipped', None)
            character.equipped_weapon = UNARMED
            notes.append(f"{weapon['name']} abgelegt (braucht beide Hände)")
    entry['equipped'] = True
    if slot == 'waffe':
        character.equipped_weapon = entry['name']
    dropped = _drop_bad_offhand(character)
    if dropped:
        notes.append(dropped)
    if info['armor'] and not armor_proficient(character, info):
        notes.append('ohne Übung: Nachteil bei Stärke- und Geschicklichkeitswürfen, keine Zauber')
    if info['weapon'] and not weapon_proficient(character, info):
        notes.append('ohne Übung: kein Übungsbonus auf den Angriff')
    if info['attune'] and not entry.get('attuned'):
        notes.append('wirkt erst nach dem Einstimmen')
    text = f"{character.name} rüstet {entry['name']} aus."
    return text + (f" ({'; '.join(notes)})" if notes else '')


# -- Kampf mit zwei Waffen --------------------------------------------------------------
def light_melee(info):
    """Leichte Nahkampfwaffe (Dolch, Kurzschwert, Handaxt …)?"""
    weapon = (info or {}).get('weapon') or {}
    return bool(weapon) and not weapon.get('ranged') and 'Leicht' in (weapon.get('properties') or [])


def offhand_problem(character, entry):
    """'' wenn der Eintrag gerade als Zweitwaffe taugt, sonst der Grund."""
    if not isinstance(entry, dict) or entry.get('quantity', 1) <= 0:
        return 'Gegenstand nicht mehr vorhanden.'
    if not light_melee(resolve(entry)):
        return 'In die zweite Hand passen nur leichte Nahkampfwaffen.'
    _mi, main = weapon_entry(character)
    if main is None or not light_melee(resolve(main)):
        return 'Die Hauptwaffe muss ebenfalls eine leichte Nahkampfwaffe sein.'
    if main is entry and entry.get('quantity', 1) < 2:
        return 'Dafür brauchst du diese Waffe zweimal (Anzahl 2).'
    _si, shield = equipped(character, 'schild')
    if shield:
        return 'Mit Schild ist keine Hand für eine Zweitwaffe frei.'
    return ''


def offhand_entry(character):
    """(Index, Eintrag) der Zweitwaffe, wenn Kampf mit zwei Waffen gerade möglich ist, sonst (None, None)."""
    for index, entry in enumerate(getattr(character, 'inventory', None) or []):
        if isinstance(entry, dict) and entry.get('offhand'):
            return (index, entry) if not offhand_problem(character, entry) else (None, None)
    return None, None


def toggle_offhand(character, index):
    """Zweitwaffe in die zweite Hand nehmen oder wieder weglegen. Gibt eine Meldung zurück."""
    entry = _entry_at(character, index)
    if entry.get('offhand'):
        entry.pop('offhand', None)
        return f"{character.name} nimmt {entry['name']} aus der zweiten Hand."
    problem = offhand_problem(character, entry)
    if problem:
        raise ValueError(problem)
    for other in _inventory(character):
        other.pop('offhand', None)
    entry['offhand'] = True
    return f"{character.name} führt {entry['name']} in der zweiten Hand (Kampf mit zwei Waffen)."


def _drop_bad_offhand(character):
    """Nach dem Umrüsten: Eine Zweitwaffe, die nicht mehr passt (Schild, schwere Hauptwaffe), weglegen."""
    for entry in _inventory(character):
        if entry.get('offhand') and offhand_problem(character, entry):
            entry.pop('offhand', None)
            return f"{entry['name']} aus der zweiten Hand genommen"
    return ''


def attune_requirement(character, info):
    """None, wenn der Charakter sich einstimmen darf, sonst der Grund."""
    need = str((info.get('item') or {}).get('attune_by') or '').casefold()
    if not need:
        return None
    cls = getattr(character, 'char_class', '')
    from core import class_features
    owned = set(class_features.class_levels(character)) | {cls}
    if class_features.has_sub(character, class_features.ROGUE, 'thief', 13):
        return None  # Dieb 13: Magische Gegenstände nutzen
    if 'spellcaster' in need:
        return None if owned & set(SPELLCASTERS) else 'nur für Zauberwirkende'
    if 'dwarf' in need:
        return None if _race_key(character) == 'Zwerg' else 'nur für Zwerge'
    if 'good alignment' in need:
        return None if 'gut' in str(getattr(character, 'alignment', '')).casefold() else 'nur für gute Gesinnung'
    if 'evil alignment' in need:
        return None if 'böse' in str(getattr(character, 'alignment', '')).casefold() else 'nur für böse Gesinnung'
    allowed = [de for en, de in CLASS_KEYWORDS.items() if en in need]
    if allowed and not owned & set(allowed):
        return 'nur für ' + ', '.join(allowed)
    return None


def attune(character, index):
    entry = _entry_at(character, index)
    info = resolve(entry)
    if not info['attune']:
        raise ValueError(f"„{entry['name']}“ braucht keine Einstimmung.")
    if entry.get('attuned'):
        entry.pop('attuned', None)
        return f"{character.name} löst die Einstimmung auf {entry['name']}."
    reason = attune_requirement(character, info)
    if reason:
        raise ValueError(f"Einstimmung nicht möglich: {reason}.")
    count = sum(1 for e in _inventory(character) if e.get('attuned'))
    if count >= MAX_ATTUNED:
        raise ValueError('Schon auf drei Gegenstände eingestimmt (Höchstzahl). Erst eine Einstimmung lösen.')
    entry['attuned'] = True
    return f"{character.name} stimmt sich auf {entry['name']} ein (kurze Rast)."


# -- Verbrauchen -----------------------------------------------------------------
def roll(expression, rng=random, mod=0, reroll_low=0):
    """Würfelausdruck wie „2d4+2“, „1d8+MOD“ oder „10“.

    ``reroll_low``: so viele Würfel unter dem Durchschnitt werden einmal neu gewürfelt (Verstärkter Zauber)."""
    text = str(expression).replace(' ', '').replace('W', 'd').upper().replace('D', 'd')
    total_value = 0
    for sign, part in re.findall(r'([+-]?)([^+-]+)', text):
        factor = -1 if sign == '-' else 1
        if part.upper() == 'MOD':  # „MOD“ wird oben zu „MOd“, weil jedes D zum Würfel-d wird
            total_value += factor * mod
            continue
        match = _DICE.match(part)
        if match:
            count, sides = int(match.group(1)), int(match.group(2))
            if not (1 <= count <= 100 and 1 <= sides <= 100):
                raise ValueError('Ungültiger Würfelausdruck.')
            dice = [rng.randint(1, sides) for _ in range(count)]
            for index in sorted(range(count), key=lambda i: dice[i])[:max(0, reroll_low)]:
                if dice[index] < (sides + 1) / 2:
                    dice[index] = rng.randint(1, sides)
                    reroll_low -= 1
            total_value += factor * sum(dice)
        elif part.isdigit() and len(part) <= 5:
            total_value += factor * int(part)
        else:
            raise ValueError('Ungültiger Würfelausdruck.')
    return total_value


def _consume(character, index, entry, amount=1):
    entry['quantity'] = entry.get('quantity', 1) - amount
    if entry['quantity'] <= 0:
        character.inventory.pop(index)


def use(character, index, rng=random):
    """Trank trinken, Buch studieren usw. Gibt die Meldung zurück; ändert den Charakter."""
    entry = _entry_at(character, index)
    info = resolve(entry)
    effects = info['effects']
    if entry.get('quantity', 1) <= 0:
        raise ValueError('Gegenstand nicht mehr vorhanden.')
    usable = any(k in effects for k in ('heal', 'temp_hp', 'timed', 'learn', 'poison'))
    if not usable:
        raise ValueError(f"„{entry['name']}“ kann man nicht benutzen. Waffen und Zauberstäbe gibt es in der Sitzung "
                         'unter „Aktion“.')
    if character.hit_points <= 0 and 'heal' not in effects:
        raise ValueError('Bei 0 TP kann der Charakter nichts selbst benutzen.')
    parts = []
    if 'heal' in effects:
        before = character.hit_points
        amount = max(0, roll(effects['heal'], rng))
        character.hit_points = max(max(0, before), min(conditions.max_hp(character), max(0, before) + amount))
        if before <= 0 < character.hit_points:
            character.death_saves = {'successes': 0, 'failures': 0}
        parts.append(f'+{character.hit_points - max(0, before)} TP')
    if effects.get('temp_hp'):
        character.temp_hp = max(int(getattr(character, 'temp_hp', 0) or 0), int(effects['temp_hp']))
        parts.append(f"{effects['temp_hp']} temporäre TP")
    if isinstance(effects.get('timed'), dict):
        timed = dict(effects['timed'])
        timed['name'] = entry['name']
        timed['rounds'] = int(timed.get('rounds', 10))
        character.active_effects = [e for e in (getattr(character, 'active_effects', None) or [])
                                    if e.get('name') != entry['name']] + [timed]
        minutes = timed['rounds'] // 10
        parts.append(f'wirkt {minutes // 60} Stunde' if minutes >= 60 else f'wirkt {minutes} Minute(n)')
    for ability, amount in (effects.get('learn') or {}).items():
        base = character.base_abilities.get(ability, 10)
        character.base_abilities[ability] = min(30, base + int(amount))
        parts.append(f'{ability} +{character.base_abilities[ability] - base}')
    if effects.get('poison'):
        from core import combat
        result = combat.roll_save(character, 'Konstitution', 13, rng, against=('poisoned',))
        damage = roll(effects['poison'], rng)
        if result['success']:
            damage //= 2
        damage, _note = combat.adjust_damage(character, damage, 'Gift')
        character.hit_points = max(0, character.hit_points - damage)
        extra = f", {result['note']}" if result.get('note') else ''
        parts.append(f"Gift! {damage} Schaden (Rettungswurf {result['total']} gegen SG 13{extra})")
    uses = effects.get('uses')
    if uses:
        entry['charges'] = entry.get('charges', uses) - 1
        if entry['charges'] <= 0:
            _consume(character, index, entry)
    else:
        _consume(character, index, entry)
    return f"{character.name} benutzt {entry['name']}: {', '.join(parts)}."


# -- Aktionen in der Sitzung (Zauberstäbe, Wurfgegenstände, Heilerset) -----------------
def item_actions(character):
    """Auslösbare Gegenstandsaktionen: [{'index', 'name', 'action', 'charges'}]."""
    out = []
    for index, entry in enumerate(_inventory(character)):
        info = resolve(entry)
        action = info['effects'].get('action')
        if not isinstance(action, dict) or entry.get('quantity', 1) <= 0:
            continue
        if info['attune'] and not entry.get('attuned'):
            continue
        cost = action.get('cost', 1)
        if 'charges' in info['effects'] and entry.get('charges', 0) < cost:
            continue
        out.append({'index': index, 'name': entry['name'], 'action': dict(action),
                    'charges': entry.get('charges')})
    return out


def spend(character, index, action):
    entry = _entry_at(character, index)
    if action.get('consume'):
        _consume(character, index, entry)
    elif 'charges' in entry:
        entry['charges'] = max(0, entry['charges'] - int(action.get('cost', 1)))


def long_rest(character):
    """Lange Rast: Ladungen auffüllen, Wirkungen auf Zeit und temporäre TP enden."""
    for entry in _inventory(character):
        info = resolve(entry)
        maximum = info['effects'].get('charges')
        if maximum and not info['effects'].get('action', {}).get('consume'):
            entry['charges'] = maximum
    character.active_effects = []
    character.temp_hp = 0


def tick(character, rounds=1):
    """Wirkungen auf Zeit laufen ab; liefert die Namen der beendeten Wirkungen."""
    keep, ended = [], []
    for effect in getattr(character, 'active_effects', None) or []:
        left = int(effect.get('rounds', 0)) - rounds
        if left > 0:
            keep.append(dict(effect, rounds=left))
        else:
            ended.append(effect.get('name', 'Wirkung'))
    character.active_effects = keep
    return ended


def add_to_inventory(character, entry):
    """Fügt einen Eintrag hinzu; gleiche, nicht ausgerüstete Stapel werden zusammengelegt."""
    entry = normalize_entry(entry)
    if entry is None:
        raise ValueError('Ungültiger Gegenstand.')
    inv = character.inventory
    for other in inv:
        if (isinstance(other, dict) and other.get('name') == entry['name'] and other.get('item') == entry.get('item')
                and other.get('base') == entry.get('base') and 'charges' not in entry and 'charges' not in other
                and not other.get('healing') and not entry.get('healing')):
            other['quantity'] = other.get('quantity', 1) + entry['quantity']
            return other
    entry.pop('equipped', None)
    entry.pop('attuned', None)
    inv.append(entry)
    return entry


def price_text(gm):
    if not gm:
        return 'unbezahlbar'
    if gm >= 1:
        return f"{gm:g} Gold".replace('.', ',')
    if gm >= 0.1:
        return f'{round(gm * 10):d} Silber'
    return f'{round(gm * 100):d} Kupfer'
