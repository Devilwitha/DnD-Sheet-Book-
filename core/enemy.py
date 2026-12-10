from copy import deepcopy
MAX_TILE_SPEED = 14  # Bewegung in Feldern; größere Werte gelten als Fuß (ältere Spielstände)


def speed_tiles(feet):
    """Fuß aus den Regeldaten in Felder (5 Fuß je Feld), höchstens 14 Felder."""
    try:
        feet = int(feet or 0)
    except (TypeError, ValueError):
        return 6
    return 0 if feet <= 0 else max(1, min(MAX_TILE_SPEED, feet // 5))


def enemy_from_data(name, data):
    """Gegner aus einem Eintrag von enemies.json (Tempo in Fuß) mit allen Werten."""
    payload = dict(data or {}, name=name)
    payload['speed'] = speed_tiles(payload.get('speed', 30))
    if isinstance(payload.get('routine'), str):
        import json
        try:
            payload['routine'] = json.loads(payload['routine'])
        except ValueError:
            payload['routine'] = []
    return Enemy.from_dict(payload)


FOE, ALLY, NEUTRAL = 'feind', 'verbuendet', 'neutral'
FACTIONS = (FOE, ALLY, NEUTRAL)
FACTION_LABELS = {FOE: 'Feindlich', ALLY: 'Verbündet', NEUTRAL: 'Neutral'}
DAMAGE_TYPES = ('Wucht', 'Stich', 'Hieb', 'Feuer', 'Kälte', 'Blitz', 'Donner', 'Gift', 'Säure', 'Nekrotisch',
                'Gleißend', 'Psychisch', 'Energie')
ABILITIES = ('Stärke', 'Geschicklichkeit', 'Konstitution', 'Intelligenz', 'Weisheit', 'Charisma')
SHAPES = ('kugel', 'kegel', 'linie', 'wuerfel', 'aura', 'ziel')
RULE_FIELDS = ('creature_type', 'faction', 'resist', 'immune', 'vulnerable', 'resist_nonmagical', 'immune_nonmagical',
               'loot', 'saves', 'specials', 'traits', 'cr_value', 'xp', 'legendary_left', 'special_used', 'conditions',
               'senses', 'active_effects', 'summon', 'passive_perception', 'perception', 'stealth', 'presence',
               'legendary', 'spellcasting', 'condition_immune', 'flies', 'swims', 'size')
SIZES = ('Tiny', 'Small', 'Medium', 'Large', 'Huge', 'Gargantuan')  # Größe für das Reiten (core/game_mounts.py)
SPARE_KINDS = ('elf', 'undead', 'construct')  # Ausnahmen bei Zusatzwirkungen (Ghul: außer Elfen und Untoten)
TRAIT_KEYS = {'magic_resistance': bool, 'pack_tactics': bool, 'magic_weapons': bool, 'undead_fortitude': bool,
              'sunlight_sensitivity': bool, 'devils_sight': bool, 'legendary_resistance': int, 'regeneration': int}
SENSE_KEYS = ('darkvision', 'blindsight', 'truesight', 'tremorsense')  # Felder à 1,5 m (core/light.py)


def _int(value, lo, hi):
    return value if type(value) is int and lo <= value <= hi else None


def _dice(value):
    import re
    return isinstance(value, str) and re.fullmatch(r'\d{1,3}d\d{1,3}([+-]\d{1,4})?|\d{1,4}', value) is not None


def _special(raw):
    """Spezialangriff (z. B. Odemwaffe) aus Spielständen oder Regeldaten prüfen."""
    if not isinstance(raw, dict) or not isinstance(raw.get('name'), str) or not _dice(raw.get('damage')):
        return None
    area = raw.get('area') if isinstance(raw.get('area'), dict) else {}
    out = {'name': raw['name'][:60], 'damage': raw['damage'],
           'save': raw.get('save') if raw.get('save') in ABILITIES else 'Geschicklichkeit',
           'dc': _int(raw.get('dc'), 1, 40) or 10, 'type': raw.get('type') if raw.get('type') in DAMAGE_TYPES else '',
           'half': raw.get('half') is True,
           'area': {'shape': area.get('shape') if area.get('shape') in SHAPES else 'ziel',
                    'size': _int(area.get('size'), 1, 60) or 1}}
    for key, hi in (('recharge', 6), ('per_day', 9)):
        if _int(raw.get(key), 1, hi):
            out[key] = raw[key]
    return out


def on_hit_effects(raw):
    """Zusatzwirkungen eines Angriffs (core/game_monsters.py) prüfen."""
    from core.conditions import CONDITIONS
    out = []
    for e in raw[:3] if isinstance(raw, list) else []:
        if not isinstance(e, dict) or e.get('condition') not in CONDITIONS:
            continue
        item = {'condition': e['condition']}
        if e.get('save') in ABILITIES and _int(e.get('dc'), 1, 40):
            item.update(save=e['save'], dc=e['dc'])
        for key, hi in (('escape', 40), ('rounds', 1000)):
            if _int(e.get(key), 1, hi):
                item[key] = e[key]
        for key in ('restrain', 'repeat'):
            if e.get(key) is True:
                item[key] = True
        if isinstance(e.get('spare'), list):
            spare = [s for s in e['spare'] if s in SPARE_KINDS]
            if spare:
                item['spare'] = spare
        out.append(item)
    return out


def extra_damage(raw):
    """Zusatzschaden eines Angriffs: [{'dice': '2d6', 'type': 'Feuer'}]."""
    return [{'dice': e['dice'], 'type': e['type']} for e in (raw[:3] if isinstance(raw, list) else [])
            if isinstance(e, dict) and _dice(e.get('dice')) and e.get('type') in DAMAGE_TYPES]


def _legendary_special(raw):
    from core.conditions import CONDITIONS
    if not isinstance(raw, dict) or raw.get('save') not in ABILITIES or not _int(raw.get('dc'), 1, 40):
        return None
    damage = raw.get('damage', '0')
    if not _dice(damage):
        return None
    area = raw.get('area') if isinstance(raw.get('area'), dict) else {}
    out = {'save': raw['save'], 'dc': raw['dc'], 'damage': damage,
           'type': raw.get('type') if raw.get('type') in DAMAGE_TYPES else '', 'half': raw.get('half') is True,
           'area': {'shape': area.get('shape') if area.get('shape') in SHAPES else 'ziel',
                    'size': _int(area.get('size'), 1, 60) or 1},
           'range': _int(raw.get('range'), 1, 60) or 1}
    conds = [c for c in raw.get('conditions') or [] if c in CONDITIONS][:2] if isinstance(raw.get('conditions'), list) else []
    if conds:
        out['conditions'] = conds
        out['rounds'] = _int(raw.get('rounds'), 0, 1000) or 0
        out['repeat'] = raw.get('repeat') is True
    return out


def legendary_data(raw):
    """Legendäre Aktionen: {'per_round': 3, 'actions': [{'name', 'cost', 'attack' | 'special' | 'spell'}]}."""
    if not isinstance(raw, dict) or not isinstance(raw.get('actions'), list):
        return None
    actions = []
    for a in raw['actions'][:6]:
        if not isinstance(a, dict) or not isinstance(a.get('name'), str):
            continue
        item = {'name': a['name'][:60], 'cost': _int(a.get('cost'), 1, 3) or 1}
        if isinstance(a.get('attack'), str):
            item['attack'] = a['attack'][:80]
        elif a.get('spell') in ('cantrip', 'any'):
            item['spell'] = a['spell']
        else:
            special = _legendary_special(a.get('special'))
            if special is None:
                continue
            item['special'] = special
        actions.append(item)
    if not actions:
        return None
    return {'per_round': _int(raw.get('per_round'), 1, 5) or 3, 'actions': actions}


def spellcasting_data(raw):
    """Zauberwirken aus dem Werteblock: Zaubererstufe, Plätze und Zauber (deutsche Namen)."""
    if not isinstance(raw, dict) or not isinstance(raw.get('spells'), list):
        return None
    slots = {}
    for key, count in (raw.get('slots') or {}).items() if isinstance(raw.get('slots'), dict) else ():
        if str(key).isdigit() and 1 <= int(key) <= 9 and _int(count, 1, 9):
            slots[str(int(key))] = count
    spells = []
    for s in raw['spells'][:40]:
        if not isinstance(s, dict) or not isinstance(s.get('name'), str) or not s['name'].strip():
            continue
        item = {'name': s['name'][:60], 'level': _int(s.get('level'), 0, 9) or 0, 'dc': _int(s.get('dc'), 1, 40) or 10,
                'to_hit': _int(s.get('to_hit'), -10, 30) if _int(s.get('to_hit'), -10, 30) is not None else 2}
        if s.get('innate') is True:
            item['innate'] = True
            if _int(s.get('per_day'), 1, 9):
                item['per_day'] = s['per_day']
        spells.append(item)
    if not spells:
        return None
    return {'level': _int(raw.get('level'), 1, 20) or 1, 'slots': slots, 'spells': spells}


def _rule_fields(raw):
    out = {}
    if isinstance(raw.get('creature_type'), str):
        out['creature_type'] = raw['creature_type'][:40]
    if raw.get('faction') in FACTIONS:
        out['faction'] = raw['faction']
    for key in ('resist', 'immune', 'vulnerable', 'resist_nonmagical', 'immune_nonmagical'):
        if isinstance(raw.get(key), list):
            out[key] = sorted({t for t in raw[key] if t in DAMAGE_TYPES})
    if isinstance(raw.get('loot'), list):
        out['loot'] = [str(x)[:80] for x in raw['loot'] if isinstance(x, str)][:12]
    if isinstance(raw.get('saves'), dict):
        out['saves'] = {a: v for a, v in raw['saves'].items() if a in ABILITIES and _int(v, -10, 30) is not None}
    if isinstance(raw.get('specials'), list):
        out['specials'] = [s for s in (_special(x) for x in raw['specials'][:6]) if s]
    if isinstance(raw.get('traits'), dict):
        out['traits'] = {k: v for k, v in raw['traits'].items() if k in TRAIT_KEYS and type(v) is TRAIT_KEYS[k]}
    if isinstance(raw.get('cr_value'), (int, float)) and not isinstance(raw.get('cr_value'), bool):
        out['cr_value'] = max(0.0, min(30.0, float(raw['cr_value'])))
    if _int(raw.get('xp'), 0, 1000000) is not None:
        out['xp'] = raw['xp']
    if _int(raw.get('legendary_left'), 0, 9) is not None:
        out['legendary_left'] = raw['legendary_left']
    if isinstance(raw.get('conditions'), list):
        from core.conditions import normalize
        out['conditions'] = normalize(raw['conditions'])
    if isinstance(raw.get('special_used'), dict):
        out['special_used'] = {str(k)[:60]: v for k, v in raw['special_used'].items()
                               if type(v) is int and 0 <= v <= 9}
    if isinstance(raw.get('senses'), dict):
        out['senses'] = {k: v for k, v in raw['senses'].items() if k in SENSE_KEYS and _int(v, 1, 24)}
    for key in ('flies', 'swims'):  # Flug- und Schwimmbewegung (core/terrain.py)
        if raw.get(key) is True:
            out[key] = True
    if raw.get('size') in SIZES:
        out['size'] = raw['size']
    for key, lo, hi in (('passive_perception', 1, 40), ('perception', -10, 30), ('stealth', -10, 30)):
        if _int(raw.get(key), lo, hi) is not None:
            out[key] = raw[key]  # Wahrnehmung und Heimlichkeit aus dem Werteblock (core/game_actions.py)
    presence = raw.get('presence')
    if isinstance(presence, dict) and _int(presence.get('dc'), 1, 40):
        out['presence'] = {'dc': presence['dc'], 'range': _int(presence.get('range'), 1, 30) or 24}
    legendary = legendary_data(raw.get('legendary'))
    if legendary:
        out['legendary'] = legendary
    casting = spellcasting_data(raw.get('spellcasting'))
    if casting:
        out['spellcasting'] = casting
    if isinstance(raw.get('condition_immune'), list):
        from core.conditions import CONDITIONS
        immune = sorted({c for c in raw['condition_immune'] if c in CONDITIONS})
        if immune:
            out['condition_immune'] = immune
    if isinstance(raw.get('summon'), dict):  # beschworene Kreatur (core/summons.py)
        from core.summons import normalize
        summon = normalize(raw['summon'])
        if summon:
            out['summon'] = summon
    if isinstance(raw.get('active_effects'), list):  # Zauber und Licht auf Zeit (Hast, Fackel …)
        from utils.formats import ValidationError, _active_effects
        try:
            out['active_effects'] = _active_effects(raw['active_effects'])
        except ValidationError:
            pass
    return out


class Enemy:
    """A simple class to represent an enemy."""
    def __init__(self, name, hp, armor_class, attacks, speed=6, actions_per_turn=1, initiative=0, notes="", max_hp=None,
                 routine=None, **rules):
        self.name = name
        self.hp = hp
        self.max_hp = max(hp, max_hp) if isinstance(max_hp, int) and not isinstance(max_hp, bool) else hp
        self.armor_class = armor_class
        from copy import deepcopy
        self.attacks = deepcopy(attacks)
        self.speed = speed
        self.actions_per_turn = actions_per_turn
        self.initiative = initiative
        self.notes = notes
        # Reihenfolge des Mehrfachangriffs (Angriffsnamen), z. B. Biss, Klaue, Klaue
        self.routine = [str(r)[:80] for r in routine][:8] if isinstance(routine, (list, tuple)) else []
        # Regeldaten aus dem SRD (siehe RULE_FIELDS); fehlen bei älteren Spielständen
        clean = _rule_fields(rules)
        self.creature_type = clean.get('creature_type', '')
        self.faction = clean.get('faction', FOE)
        for key in ('resist', 'immune', 'vulnerable', 'resist_nonmagical', 'immune_nonmagical', 'loot'):
            setattr(self, key, clean.get(key, []))
        self.saves = clean.get('saves', {})
        self.specials = clean.get('specials', [])
        self.traits = clean.get('traits', {})
        self.cr_value = clean.get('cr_value', 0.0)
        self.xp = clean.get('xp', 0)
        self.conditions = clean.get('conditions', [])
        self.senses = clean.get('senses', {})
        self.flies = clean.get('flies', False)
        self.swims = clean.get('swims', False)
        self.size = clean.get('size', 'Medium')
        if clean.get('active_effects'):
            self.active_effects = clean['active_effects']
        if 'legendary_left' in clean:
            self.legendary_left = clean['legendary_left']
        if 'special_used' in clean:
            self.special_used = clean['special_used']
        if clean.get('summon'):
            self.summon = clean['summon']
        for key in ('passive_perception', 'perception', 'stealth', 'presence', 'legendary', 'spellcasting',
                    'condition_immune'):
            if key in clean:
                setattr(self, key, clean[key])

    def to_dict(self):
        """Serializes the enemy object to a dictionary."""
        return {
            "name": self.name,
            "hp": self.hp,
            "max_hp": getattr(self, 'max_hp', self.hp),
            "ac": self.armor_class, # Keep 'ac' for backward compatibility in saves
            "armor_class": self.armor_class,
            "attacks": self.attacks,
            "speed": self.speed,
            "actions_per_turn": self.actions_per_turn,
            "initiative": self.initiative,
            "notes": self.notes,
            "routine": list(getattr(self, 'routine', [])),
            **self.rule_dict(),
        }

    def rule_dict(self):
        out = {'creature_type': getattr(self, 'creature_type', ''), 'faction': getattr(self, 'faction', FOE)}
        for key in ('resist', 'immune', 'vulnerable', 'resist_nonmagical', 'immune_nonmagical', 'loot', 'specials',
                    'conditions', 'active_effects'):
            value = getattr(self, key, None)
            if value:
                out[key] = deepcopy(value)
        for key in ('presence', 'legendary', 'spellcasting', 'condition_immune'):
            value = getattr(self, key, None)
            if value:
                out[key] = deepcopy(value)
        for key in ('flies', 'swims'):
            if getattr(self, key, False):
                out[key] = True
        if getattr(self, 'size', 'Medium') in SIZES and self.size != 'Medium':
            out['size'] = self.size
        for key in ('passive_perception', 'perception', 'stealth'):
            if getattr(self, key, None) is not None:
                out[key] = getattr(self, key)
        for key in ('saves', 'traits', 'senses', 'summon'):
            value = getattr(self, key, None)
            if value:
                out[key] = dict(value)
        for key in ('cr_value', 'xp', 'legendary_left', 'special_used'):
            value = getattr(self, key, None)
            if value is not None:
                out[key] = deepcopy(value)
        return out

    @classmethod
    def from_dict(cls, data):
        """Creates an Enemy from a dict using a whitelist of fields and bounded numbers."""
        if not isinstance(data, dict):
            raise ValueError('Enemy data must be a dict')
        attacks = []
        raw = data.get('attacks', [])
        if isinstance(raw, (list, tuple)):
            for a in raw:
                if isinstance(a, dict):
                    attacks.append(dict(a))
                elif isinstance(a, str) and a.strip():
                    if ':' in a:
                        n, _, d = a.partition(':')
                        attacks.append({'name': n.strip() or 'Angriff', 'damage': d.strip()})
                    else:
                        attacks.append({'name': 'Angriff', 'damage': a.strip()})
        ac = data.get('armor_class', data.get('ac', 10))
        return cls(
            name=str(data.get('name', 'Unknown'))[:100],
            hp=cls._num(data.get('hp', 10), 10, -10000, 10000),
            armor_class=cls._num(ac, 10, 0, 100),
            attacks=attacks,
            speed=cls._num(data.get('speed', 6), 6, 0, 1000),
            actions_per_turn=cls._num(data.get('actions_per_turn', 1), 1, 0, 20),
            initiative=cls._num(data.get('initiative', 0), 0, -50, 50),
            notes=str(data.get('notes', '')),
            max_hp=cls._num(data.get('max_hp'), None, 1, 10000) if data.get('max_hp') is not None else None,
            routine=[r for r in data.get('routine') or [] if isinstance(r, str)] if isinstance(data.get('routine'), list) else None,
            **{k: data[k] for k in RULE_FIELDS if k in data},
            **({'creature_type': data['type']} if isinstance(data.get('type'), str) and 'creature_type' not in data
               else {}),
        )
    @staticmethod
    def _num(value, default, lo, hi):
        if isinstance(value, bool):
            return default
        try:
            n = int(float(value))
        except (TypeError, ValueError, OverflowError):
            return default
        return max(lo, min(hi, n))
