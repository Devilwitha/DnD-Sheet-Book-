"""Stufenaufstieg mit Wahlen: Unterklasse, Kampfstil, Expertise, Talent, Metamagie, Invokationen, Mehrfachklassen.

Reine Logik ohne Kivy.
  plan(character, cls)            was beim nächsten Aufstieg in der Klasse ``cls`` passiert (Merkmale, Wahlen)
  check_choices(character, ...)   prüft die Wahlen und liefert die bereinigte Fassung (ValueError bei Fehlern)
  apply_choices(character, ...)   trägt sie ein (aus Character.level_up, nachdem die Stufe gestiegen ist)
  spell_slots(character)          Zauberplätze, auch für Mehrfachklassen und Paktmagie
  pending_choices(character)      Wahlen früherer Stufen, die noch fehlen (alte Spielstände, neue Charaktere)
Eine Wahl („spec“) ist {'key', 'title', 'count', 'options': [(Wert, Name, Text)], 'text', 'only_if'}.
``only_if`` = (Schlüssel, Wert): Die Wahl gilt nur, wenn im selben Aufstieg (oder schon vorher) so gewählt wurde.
"""
from core import class_features as cf
from core import subclasses as sc
from core.class_features import (BARBARIAN, BARD, CLERIC, DRUID, FIGHTER, MONK, PALADIN, RANGER, ROGUE,
                                 SORCERER, WARLOCK, WIZARD)

ASI_NAME = 'Attributswerterhöhung'
REPLACERS = (BARD, SORCERER, WARLOCK, RANGER)  # dürfen beim Aufstieg einen bekannten Zauber tauschen
EXPERTISE_LEVELS = {ROGUE: (1, 6), BARD: (3, 10)}
SECRETS_LEVELS = (10, 14, 18)
FEAT_NONE = ''


def _data(cls):
    from utils.data_manager import CLASS_DATA
    return CLASS_DATA.get(cls, {})


def all_classes():
    from utils.data_manager import CLASS_DATA
    return list(CLASS_DATA)


def _prog(cls, level):
    progression = _data(cls).get('progression', {}) or {}
    return progression.get(level) or progression.get(str(level)) or {}


def hit_die_of(cls):
    return int(_data(cls).get('hit_die', 8) or 8)


def base_features(cls, level):
    features = _data(cls).get('features', {}) or {}
    return [dict(f) for f in (features.get(level) or features.get(str(level)) or [])]


def subclass_features(cls, key, level):
    return [dict(f) for f in sc.SUBCLASSES.get(cls, {}).get(key, {}).get('features', {}).get(level, [])]


def subclass_name(cls, key):
    return sc.SUBCLASSES.get(cls, {}).get(key, {}).get('name', '')


def is_asi(cls, class_level):
    return any(ASI_NAME in f.get('name', '') for f in base_features(cls, class_level))


def skill_names():
    from utils.data_manager import SKILL_LIST
    return list(SKILL_LIST)


def known_spells(character):
    return {s for spells in (getattr(character, 'spells', None) or {}).values() for s in spells}


def _spells_by_level():
    from utils.data_manager import SPELL_DATA
    out = {}
    for name, info in SPELL_DATA.items():
        level = info.get('level')
        if type(level) is int:
            out.setdefault(level, []).append(name)
    return out


def spell_list(cls, character=None):
    """{Grad: [Zauber]} der Klasse, beim Unhold mit erweiterter Liste."""
    raw = _data(cls).get('spell_list', {}) or {}
    out = {int(k): list(v) for k, v in raw.items() if str(k).isdigit()}
    if character is not None and cls == WARLOCK and cf.subclass(character, WARLOCK) == 'fiend':
        for level, names in sc.SUBCLASSES[WARLOCK]['fiend']['expanded'].items():
            bucket = out.setdefault(level, [])
            bucket.extend(n for n in names if n not in bucket)
    return out


# -- Mehrfachklassen ------------------------------------------------------------------------
def _needs_text(cls):
    groups = sc.MULTICLASS_NEEDS.get(cls, ())
    return ' und '.join(' oder '.join(f'{a} 13' for a in group) for group in groups)


def meets_needs(character, cls):
    abilities = getattr(character, 'abilities', None) or {}
    return all(any(abilities.get(a, 10) >= 13 for a in group) for group in sc.MULTICLASS_NEEDS.get(cls, ()))


def multiclass_problem(character, cls):
    """'' wenn der Charakter eine Stufe in ``cls`` nehmen darf, sonst der Grund (SRD: je 13 in den Hauptattributen)."""
    if cls not in all_classes():
        return 'Unbekannte Klasse.'
    levels = cf.class_levels(character)
    if cls in levels:
        return ''
    for own in levels:
        if not meets_needs(character, own):
            return f'Für eine weitere Klasse braucht deine Klasse {own} {_needs_text(own)}.'
    if not meets_needs(character, cls):
        return f'{cls} braucht {_needs_text(cls)}.'
    return ''


def class_options(character):
    """[(Klasse, Stufe danach, Problem)]: eigene Klassen zuerst, dann neue Klassen."""
    levels = cf.class_levels(character)
    out = [(cls, lvl + 1, '') for cls, lvl in levels.items()]
    for cls in all_classes():
        if cls not in levels:
            out.append((cls, 1, multiclass_problem(character, cls)))
    return out


def multiclass_proficiencies(character):
    out = []
    for cls in list(cf.class_levels(character))[1:]:
        out.extend(sc.MULTICLASS_PROFS.get(cls, []))
    return out


# -- Zauberplätze und Trefferwürfel -------------------------------------------------------
def pact_slots(character):
    """(Grad, Anzahl) der Paktmagie oder (0, 0)."""
    lvl = cf.level_in(character, WARLOCK)
    if not lvl:
        return 0, 0
    prog = _prog(WARLOCK, lvl)
    slot_level = int(prog.get('slot_level', 1) or 1)
    count = int((prog.get('spell_slots') or {}).get(str(slot_level), 0) or 0)
    return slot_level, count


def spell_slots(character):
    """Maximale Zauberplätze {"1": n, …}: eine Zauberklasse nach ihrer Tabelle, mehrere nach der Tabelle für
    Mehrfachklassen (Halbzauberer zählen halb), Paktmagie kommt dazu."""
    levels = cf.class_levels(character)
    casters = [c for c in levels if c in sc.FULL_CASTERS or c in sc.HALF_CASTERS]
    pact_level, pact_count = pact_slots(character)
    if len(casters) <= 1 and not (casters and pact_count):
        cls = casters[0] if casters else (WARLOCK if pact_count else None)
        if cls is None:
            return {}
        raw = _prog(cls, levels[cls]).get('spell_slots', {}) or {}
        return {str(k): int(v) for k, v in raw.items()}
    out = {str(k): 0 for k in range(1, 10)}
    if len(casters) == 1:
        raw = _prog(casters[0], levels[casters[0]]).get('spell_slots', {}) or {}
        out.update({str(k): int(v) for k, v in raw.items()})
    else:
        caster_level = sum(levels[c] for c in casters if c in sc.FULL_CASTERS) + \
            sum(levels[c] // 2 for c in casters if c in sc.HALF_CASTERS)
        for index, count in enumerate(sc.CASTER_SLOTS.get(caster_level, ()), start=1):
            out[str(index)] = count
    if pact_count:
        out[str(pact_level)] = out.get(str(pact_level), 0) + pact_count
    return out


def hit_die_pool(character):
    """Alle Trefferwürfel nach Größe (größte zuerst), einer je Stufe in der jeweiligen Klasse."""
    pool = []
    for cls, lvl in cf.class_levels(character).items():
        pool.extend([hit_die_of(cls)] * lvl)
    return sorted(pool, reverse=True) or [8]


def available_hit_dice(character):
    """Noch verfügbare Trefferwürfel; verbrauchte zählen von den größten an."""
    pool = hit_die_pool(character)
    left = max(0, min(len(pool), int(getattr(character, 'hit_dice', 0) or 0)))
    return pool[len(pool) - left:]


# -- Zauber der Unterklassen -------------------------------------------------------------
def subclass_spells(character):
    """Immer vorbereitete Zauber: Domänenzauber, Eid-Zauber und Zirkelzauber nach Klassenstufe."""
    out = []
    for cls, lvl in cf.class_levels(character).items():
        key = cf.subclass(character, cls)
        table = sc.SUBCLASSES.get(cls, {}).get(key, {}).get('spells', {})
        if cls == DRUID and key == 'land':
            table = sc.LANDS.get(cf.choice(character, 'land', ''), {})
        for need, names in table.items():
            if lvl >= need:
                out.extend(n for n in names if n not in out)
    return out


def grant_subclass_spells(character):
    """Trägt fehlende immer vorbereitete Zauber in ``spells`` ein. Liefert die neuen Namen."""
    from utils.data_manager import SPELL_DATA
    known = known_spells(character)
    added = []
    spells = getattr(character, 'spells', None)
    if not isinstance(spells, dict):
        return added
    for name in subclass_spells(character):
        level = (SPELL_DATA.get(name) or {}).get('level')
        if name in known or type(level) is not int:
            continue
        spells.setdefault(level, []).append(name)
        added.append(name)
    return added


def max_spell_level(cls, class_level):
    prog = _prog(cls, class_level)
    if cls == WARLOCK and prog.get('slot_level'):
        return int(prog['slot_level'])
    top = 0
    for level, count in (prog.get('spell_slots') or {}).items():
        if int(count or 0) > 0:
            top = max(top, int(level))
    return top


def spell_learning(character, cls):
    """Was beim Aufstieg in ``cls`` an Zaubern dazukommt: Anzahl Zaubertricks und Zauber, höchster Grad, Tausch."""
    old = cf.level_in(character, cls)
    new = old + 1
    old_prog = _prog(cls, old) if old else {}
    new_prog = _prog(cls, new)
    empty = {'cantrips': 0, 'spells': 0, 'max_level': 0, 'replace': False, 'list': {}, 'class_level': new}
    if not new_prog:
        return empty
    cantrips = max(0, new_prog.get('cantrips_known', 0) - old_prog.get('cantrips_known', 0))
    spells = max(0, new_prog.get('spells_known', 0) - old_prog.get('spells_known', 0))
    if cls in (CLERIC, DRUID):
        spells = 1 if old else max(1, cf._mod(character, 'Weisheit') + 1)
    elif cls == PALADIN:
        cha = cf._mod(character, 'Charisma')
        spells = max(0, (cha + new // 2) - (cha + old // 2))
        if new == 2:
            spells = max(1, cha + 1)
    return {'cantrips': cantrips, 'spells': spells, 'max_level': max_spell_level(cls, new),
            'replace': cls in REPLACERS and old >= 1, 'list': spell_list(cls, character), 'class_level': new}


# -- Wahlen beim Aufstieg -----------------------------------------------------------------
def _spec(key, title, options, count=1, text='', only_if=None):
    return {'key': key, 'title': title, 'count': count, 'options': options, 'text': text, 'only_if': only_if}


def _owned_skills(character):
    return set(getattr(character, 'proficiencies', None) or []) & set(skill_names())


def _subclass_gate(character, cls, class_level, key):
    """None: Wahl gilt nicht; (): gilt; ('subclass', key): gilt, wenn diese Unterklasse jetzt gewählt wird."""
    current = cf.subclass(character, cls)
    if current:
        return () if current == key else None
    if class_level >= sc.SUBCLASS_LEVEL.get(cls, 99) and key in sc.SUBCLASSES.get(cls, {}):
        return ('subclass', key)
    return None


def _style_options(character, cls):
    owned = set(cf.styles(character))
    return [(s, cf.STYLE_NAMES.get(s, s), _style_text(s)) for s in cf.CLASS_STYLES.get(cls, ()) if s not in owned]


def _style_text(style):
    from utils.data_manager import FIGHTING_STYLE_DATA
    return str(FIGHTING_STYLE_DATA.get(style, '') or '')


def _spell_options(character, max_level, cantrips=False):
    known = known_spells(character)
    by_level = _spells_by_level()
    levels = [0] if cantrips else range(0, max_level + 1)
    out = []
    for level in levels:
        for name in sorted(by_level.get(level, [])):
            if name not in known:
                out.append((name, name, 'Zaubertrick' if level == 0 else f'Grad {level}'))
    return out


def choice_specs(character, cls, class_level):
    """Alle Wahlen für den Aufstieg in ``cls`` auf ``class_level`` (siehe Moduldoku)."""
    specs = []
    primary = cf.class_of(character)
    multiclassing = cls != primary and cf.level_in(character, cls) == 0
    if class_level == sc.SUBCLASS_LEVEL.get(cls) and not cf.subclass(character, cls):
        options = [(k, v['name'], v['desc']) for k, v in sc.SUBCLASSES.get(cls, {}).items()]
        if options:
            specs.append(_spec('subclass', sc.SUBCLASS_TITLE.get(cls, 'Unterklasse'), options))

    def gated(key, spec):
        gate = _subclass_gate(character, cls, class_level, key)
        if gate is not None:
            spec['only_if'] = gate or None
            specs.append(spec)

    # Kampfstil: Kämpfer 1 (bei Mehrfachklassen), Paladin und Waldläufer 2, Champion 10
    if (cls == FIGHTER and class_level == 1 and multiclassing) or (cls in (PALADIN, RANGER) and class_level == 2):
        options = _style_options(character, cls)
        if options:
            specs.append(_spec('style', 'Kampfstil', options))
    if cls == FIGHTER and class_level == 10:
        gated('champion', _spec('style', 'Zusätzlicher Kampfstil', _style_options(character, FIGHTER)))
    # Expertise
    if class_level in EXPERTISE_LEVELS.get(cls, ()):
        have = cf.expertise(character)
        options = [(s, s, 'doppelte Übung') for s in sorted(_owned_skills(character)) if s not in have]
        if cls == ROGUE and 'Diebeswerkzeug' not in have:
            options.append(('Diebeswerkzeug', 'Diebeswerkzeug', 'doppelte Übung'))
        if options:
            specs.append(_spec('expertise', 'Expertise', options, count=min(2, len(options))))
    # Mehrfachklassen: eine Fertigkeit (Barde, Waldläufer, Schurke)
    if multiclassing and cls in sc.MULTICLASS_SKILLS:
        skills = (_data(cls).get('skill_choices') or {}).get('from') or skill_names()
        options = [(s, s, '') for s in skills if s not in _owned_skills(character)]
        if options:
            specs.append(_spec('mc_skill', 'Fertigkeit der neuen Klasse', options,
                               count=min(sc.MULTICLASS_SKILLS[cls], len(options))))
    # Barde
    if cls == BARD:
        if class_level == 3:
            options = [(s, s, '') for s in skill_names() if s not in _owned_skills(character)]
            gated('lore', _spec('lore_skills', 'Zusätzliche Übung (Kollegium des Wissens)', options,
                                count=min(3, len(options))))
        top = max_spell_level(BARD, class_level)
        if class_level in SECRETS_LEVELS:
            specs.append(_spec('secrets', 'Magische Geheimnisse', _spell_options(character, top), count=2,
                               text='Zwei Zauber aus den Listen aller Klassen.'))
        if class_level == 6:
            gated('lore', _spec('secrets', 'Zusätzliche magische Geheimnisse', _spell_options(character, top),
                                count=2, text='Zwei Zauber aus den Listen aller Klassen.'))
    # Druide: Land und zusätzlicher Zaubertrick
    if cls == DRUID and class_level == 2:
        gated('land', _spec('land', 'Land des Zirkels', [(k, k, ', '.join(v[3])) for k, v in sc.LANDS.items()]))
        cantrips = [(n, n, 'Zaubertrick') for n in sorted(spell_list(DRUID).get(0, []))
                    if n not in known_spells(character)]
        gated('land', _spec('land_cantrip', 'Zusätzlicher Zaubertrick', cantrips))
    # Zauberer (Hexenmeister): Drachenvorfahr, Metamagie
    if cls == SORCERER:
        if class_level == 1:
            gated('draconic', _spec('dragon', 'Drachenvorfahr',
                                    [(k, f'{k} ({v})', f'Schadensart {v}') for k, v in sc.DRAGONS.items()]))
        if class_level in sc.METAMAGIC_COUNT:
            have = set(cf.choice(character, 'metamagic', []) or [])
            before = max((n for lvl, n in sc.METAMAGIC_COUNT.items() if lvl < class_level), default=0)
            options = [(k, v[0], f'{v[1]} Zauberpunkte · {v[2]}' if v[1] else v[2])
                       for k, v in sc.METAMAGIC.items() if k not in have]
            specs.append(_spec('metamagic', 'Metamagie', options,
                               count=min(sc.METAMAGIC_COUNT[class_level] - before, len(options))))
    # Waldläufer: Jäger
    if cls == RANGER:
        for need, key, title, table in ((3, 'hunter_prey', 'Beute des Jägers', sc.HUNTER_PREY),
                                        (7, 'hunter_defense', 'Verteidigungstaktik', sc.HUNTER_DEFENSE),
                                        (11, 'hunter_multi', 'Mehrfachangriff', sc.HUNTER_MULTI),
                                        (15, 'hunter_superior', 'Überlegene Verteidigung des Jägers',
                                         sc.HUNTER_SUPERIOR)):
            if class_level == need:
                gated('hunter', _spec(key, title, [(k, v[0], v[1]) for k, v in table.items()]))
    # Paktmagier (Hexenmeister im Handbuch): Paktgeschenk, Invokationen, Teuflische Zähigkeit
    if cls == WARLOCK:
        if class_level == 3:
            specs.append(_spec('pact', 'Paktgeschenk', [(k, v[0], v[1]) for k, v in sc.PACT_BOONS.items()]))
            specs.append(_spec('tome_cantrips', 'Zaubertricks des Buchs', _spell_options(character, 0, True),
                               count=3, only_if=('pact', 'tome')))
        total = max((n for lvl, n in sc.INVOCATION_COUNT.items() if lvl <= class_level), default=0)
        have = list(cf.choice(character, 'invocations', []) or [])
        if total > len(have):
            options = invocation_options(character, class_level)
            specs.append(_spec('invocations', 'Schreckensinvokationen', options,
                               count=min(total - len(have), len(options))))
        if class_level == 10:
            gated('fiend', _spec('fiend_resist', 'Teuflische Zähigkeit',
                                 [(t, t, 'Resistenz') for t in sc.FIEND_RESIST]))
    # Attributswerterhöhung oder Talent
    if is_asi(cls, class_level):
        options = [(FEAT_NONE, 'Attributswerterhöhung', '+2 Attributspunkte verteilen')]
        for key, (name, need, text) in sc.FEATS.items():
            if key in (getattr(character, 'feats', None) or []):
                continue
            ok = (getattr(character, 'abilities', None) or {}).get('Stärke', 10) >= 13
            options.append((key, f'Talent: {name}', f'Voraussetzung {need}. {text}' + ('' if ok else ' (nicht erfüllt)')))
        specs.append(_spec('feat', 'Attributswerterhöhung oder Talent', options))
    return specs


def invocation_options(character, class_level):
    have = set(cf.choice(character, 'invocations', []) or [])
    known = known_spells(character)
    boon = cf.choice(character, 'pact', '')
    out = []
    for key, (name, need_level, need, text) in sc.INVOCATIONS.items():
        if key in have or need_level > class_level:
            continue
        if need == 'Schauriger Strahl' and need not in known:
            continue
        if need.startswith('Pakt') and sc.PACT_BOONS.get(boon, ('',))[0] != need:
            continue
        out.append((key, name, text + (f' (braucht {need})' if need else '')))
    return out


def plan(character, cls=None):
    """Überblick für den Aufstiegsbildschirm."""
    cls = cls or cf.class_of(character)
    levels = cf.class_levels(character)
    class_level = levels.get(cls, 0) + 1
    features = base_features(cls, class_level)
    sub = cf.subclass(character, cls)
    if not sub and class_level >= sc.SUBCLASS_LEVEL.get(cls, 99) and len(sc.SUBCLASSES.get(cls, {})) == 1:
        sub = next(iter(sc.SUBCLASSES[cls]))
    if sub:
        features += subclass_features(cls, sub, class_level)
    return {'class': cls, 'class_level': class_level, 'level': cf.level_of(character) + 1,
            'new_class': cls not in levels, 'hit_die': hit_die_of(cls), 'features': features,
            'asi': is_asi(cls, class_level), 'choices': choice_specs(character, cls, class_level),
            'problem': multiclass_problem(character, cls), 'spells': spell_learning(character, cls)}


# -- Prüfen und Übernehmen ---------------------------------------------------------------
def check_choices(character, cls, class_level, choices):
    """Prüft die Wahlen für den Aufstieg. Liefert {Schlüssel: Wert}; ValueError mit Text für die Anzeige."""
    choices = choices if isinstance(choices, dict) else {}
    picked = {}
    specs = choice_specs(character, cls, class_level)
    for spec in specs:  # erst die Werte, auf die sich only_if bezieht
        if spec['only_if'] is None:
            value = _check_one(spec, choices.get(spec['key']))
            if value is not None:
                picked[spec['key']] = value
    for spec in specs:
        gate = spec['only_if']
        if gate is None:
            continue
        gate_key, gate_value = gate
        current = picked.get(gate_key)
        if current is None and gate_key == 'subclass':
            current = cf.subclass(character, cls)
        if current is None and gate_key == 'pact':
            current = cf.choice(character, 'pact', '')
        if current != gate_value:
            continue
        value = _check_one(spec, choices.get(spec['key']))
        if value is not None:
            picked[spec['key']] = value
    feat = picked.get('feat', None)
    if feat:
        name, need, _text = sc.FEATS[feat]
        if (getattr(character, 'abilities', None) or {}).get('Stärke', 10) < 13:
            raise ValueError(f'Talent {name}: Voraussetzung {need} fehlt.')
    return picked


def _check_one(spec, value):
    options = [o[0] for o in spec['options']]
    if spec['key'] == 'feat':
        if value in (None, FEAT_NONE):
            return FEAT_NONE
        if value not in options:
            raise ValueError('Ungültiges Talent.')
        return value
    count = spec['count']
    if count <= 0 or not options:
        return None
    if value is None:  # ältere Aufrufe ohne Wahl: eindeutige Wahl setzen, sonst offen lassen (pending_choices)
        return options[0] if count == 1 and len(options) == 1 else None
    if count == 1:
        if isinstance(value, list) and len(value) == 1:
            value = value[0]
        if value not in options:
            raise ValueError(f"Bitte wählen: {spec['title']}.")
        return value
    if not isinstance(value, (list, tuple)) or len(value) != count or len(set(value)) != count:
        raise ValueError(f"Bitte genau {count} wählen: {spec['title']}.")
    for item in value:
        if item not in options:
            raise ValueError(f"Ungültige Wahl bei {spec['title']}: {item}")
    return list(value)


def apply_choices(character, cls, picked):
    """Trägt geprüfte Wahlen ein. ``character.level`` (und ``multiclass``) sind schon erhöht."""
    from utils.data_manager import SPELL_DATA
    data = dict(getattr(character, 'class_choices', None) or {})

    def add_list(key, values):
        data[key] = list(dict.fromkeys(list(data.get(key, []) or []) + list(values)))

    def learn(names):
        spells = character.spells
        known = known_spells(character)
        for name in names:
            level = (SPELL_DATA.get(name) or {}).get('level')
            if type(level) is int and name not in known:
                spells.setdefault(level, []).append(name)

    for key, value in picked.items():
        if key == 'subclass':
            subs = dict(getattr(character, 'subclasses', None) or {})
            subs[cls] = value
            character.subclasses = subs
        elif key == 'style':
            for style in value if isinstance(value, list) else [value]:
                if not getattr(character, 'fighting_style', None):
                    character.fighting_style = style
                elif style not in cf.styles(character):
                    add_list('styles', [style])
        elif key in ('expertise', 'lore_skills', 'metamagic', 'invocations', 'mc_skill', 'mc_skills'):
            add_list('mc_skills' if key == 'mc_skill' else key, value if isinstance(value, list) else [value])
        elif key in ('secrets', 'tome_cantrips'):
            names = value if isinstance(value, list) else [value]
            add_list(key, names)
            learn(names)
        elif key == 'land_cantrip':
            add_list('land_cantrip', [value])
            learn([value])
        elif key == 'feat':
            if value:
                character.feats = list(dict.fromkeys(list(getattr(character, 'feats', None) or []) + [value]))
        else:  # dragon, land, pact, hunter_*, fiend_resist
            data[key] = value
    character.class_choices = data


# -- Nachholen ---------------------------------------------------------------------------
def auto_subclasses(character):
    """Setzt die Unterklasse, sobald die Klasse ihre Stufe erreicht und es nur eine gibt. Liefert die Klassen."""
    subs = dict(getattr(character, 'subclasses', None) or {})
    added = []
    for cls, lvl in cf.class_levels(character).items():
        options = sc.SUBCLASSES.get(cls, {})
        if cls not in subs and lvl >= sc.SUBCLASS_LEVEL.get(cls, 99) and len(options) == 1:
            subs[cls] = next(iter(options))
            added.append(cls)
    if added:
        character.subclasses = subs
    return added


def _total(table, level):
    """Höchster Wert aus {Stufe: Gesamtzahl} bis ``level``."""
    return max((n for need, n in table.items() if level >= need), default=0)


def pending_choices(character):
    """Wahlen, die nach den jetzigen Klassenstufen fehlen, als Specs (Anzahl = was noch fehlt).

    Betrifft Spielstände von vor den Unterklassen und Wahlen der 1. Stufe (Expertise, Drachenvorfahr)."""
    levels = cf.class_levels(character)
    primary = cf.class_of(character)
    specs = []

    def have(key):
        value = cf.choice(character, key, None)
        if isinstance(value, list):
            return list(value)
        return [] if value in (None, '') else [value]

    def owe(key, title, options, count, owned=None, text='', only_if=None):
        owned = have(key) if owned is None else owned
        options = [o for o in options if o[0] not in owned]
        missing = count - len(owned)
        if missing > 0 and options:
            specs.append(_spec(key, title, options, count=min(missing, len(options)), text=text, only_if=only_if))

    # Kampfstile
    owed_styles, style_options = 0, []
    for cls, need in ((FIGHTER, 1), (PALADIN, 2), (RANGER, 2)):
        if levels.get(cls, 0) >= need:
            owed_styles += 1
            style_options += [o for o in _style_options(character, cls) if o[0] not in [x[0] for x in style_options]]
    if cf.has_sub(character, FIGHTER, 'champion', 10):
        owed_styles += 1
    owe('style', 'Kampfstil', style_options, owed_styles, owned=cf.styles(character))
    # Expertise
    owed = sum(sum(2 for need in EXPERTISE_LEVELS[cls] if levels.get(cls, 0) >= need) for cls in EXPERTISE_LEVELS)
    options = [(sk, sk, 'doppelte Übung') for sk in sorted(_owned_skills(character))]
    if ROGUE in levels:
        options.append(('Diebeswerkzeug', 'Diebeswerkzeug', 'doppelte Übung'))
    owe('expertise', 'Expertise', options, owed)
    # Fertigkeiten weiterer Klassen
    owed, options = 0, []
    for cls in levels:
        if cls != primary and cls in sc.MULTICLASS_SKILLS:
            owed += sc.MULTICLASS_SKILLS[cls]
            for sk in (_data(cls).get('skill_choices') or {}).get('from') or skill_names():
                if sk not in _owned_skills(character) and sk not in [o[0] for o in options]:
                    options.append((sk, sk, ''))
    owe('mc_skills', 'Fertigkeit der weiteren Klasse', options, owed)
    # Barde
    bard = levels.get(BARD, 0)
    if bard:
        if cf.has_sub(character, BARD, 'lore', 3):
            owe('lore_skills', 'Zusätzliche Übung (Kollegium des Wissens)',
                [(sk, sk, '') for sk in skill_names() if sk not in _owned_skills(character)], 3)
        owed = 2 * sum(1 for need in SECRETS_LEVELS if bard >= need) + (2 if cf.has_sub(character, BARD, 'lore', 6) else 0)
        owe('secrets', 'Magische Geheimnisse', _spell_options(character, max_spell_level(BARD, bard)), owed,
            text='Zauber aus den Listen aller Klassen.')
    # Druide
    if cf.has_sub(character, DRUID, 'land', 2):
        owe('land', 'Land des Zirkels', [(k, k, ', '.join(v[3])) for k, v in sc.LANDS.items()], 1)
        owe('land_cantrip', 'Zusätzlicher Zaubertrick',
            [(n, n, 'Zaubertrick') for n in sorted(spell_list(DRUID).get(0, [])) if n not in known_spells(character)], 1)
    # Zauberer (Hexenmeister)
    sorcerer = levels.get(SORCERER, 0)
    if cf.has_sub(character, SORCERER, 'draconic'):
        owe('dragon', 'Drachenvorfahr', [(k, f'{k} ({v})', f'Schadensart {v}') for k, v in sc.DRAGONS.items()], 1)
    if sorcerer:
        owe('metamagic', 'Metamagie', [(k, v[0], f'{v[1]} Zauberpunkte · {v[2]}' if v[1] else v[2])
                                       for k, v in sc.METAMAGIC.items()], _total(sc.METAMAGIC_COUNT, sorcerer))
    # Waldläufer: Jäger
    for need, key, title, table in ((3, 'hunter_prey', 'Beute des Jägers', sc.HUNTER_PREY),
                                    (7, 'hunter_defense', 'Verteidigungstaktik', sc.HUNTER_DEFENSE),
                                    (11, 'hunter_multi', 'Mehrfachangriff', sc.HUNTER_MULTI),
                                    (15, 'hunter_superior', 'Überlegene Verteidigung des Jägers', sc.HUNTER_SUPERIOR)):
        if cf.has_sub(character, RANGER, 'hunter', need):
            owe(key, title, [(k, v[0], v[1]) for k, v in table.items()], 1)
    # Paktmagier
    warlock = levels.get(WARLOCK, 0)
    if warlock >= 3:
        owe('pact', 'Paktgeschenk', [(k, v[0], v[1]) for k, v in sc.PACT_BOONS.items()], 1)
        boon = cf.choice(character, 'pact', '')
        if boon in ('', 'tome'):
            owe('tome_cantrips', 'Zaubertricks des Buchs', _spell_options(character, 0, True), 3,
                only_if=None if boon else ('pact', 'tome'))
    if warlock:
        owe('invocations', 'Schreckensinvokationen', invocation_options(character, warlock),
            _total(sc.INVOCATION_COUNT, warlock))
    if cf.has_sub(character, WARLOCK, 'fiend', 10):
        owe('fiend_resist', 'Teuflische Zähigkeit', [(t, t, 'Resistenz') for t in sc.FIEND_RESIST], 1)
    # Volk: Drachenabstammung, Zaubertrick des Hochelfen (core/race_traits.py)
    from core import race_traits
    for key, title, options in race_traits.pending(character, spell_list(WIZARD).get(0, [])):
        owe(key, title, options, 1)
    return specs


def check_pending(character, choices):
    """Prüft nachgeholte Wahlen. Nicht genannte bleiben offen; genannte müssen vollständig sein."""
    if not isinstance(choices, dict) or not choices:
        raise ValueError('Keine Wahl getroffen.')
    specs = pending_choices(character)
    keys = {spec['key'] for spec in specs}
    unknown = [key for key in choices if key not in keys]
    if unknown:
        raise ValueError('Diese Wahl ist nicht (mehr) offen. Anzeige bitte neu öffnen.')
    picked = {}
    for gated in (False, True):  # erst die Werte, auf die sich only_if bezieht
        for spec in specs:
            gate = spec['only_if']
            if bool(gate) != gated or choices.get(spec['key']) in (None, '', []):
                continue
            if gate and (picked.get(gate[0]) or cf.choice(character, gate[0], '')) != gate[1]:
                raise ValueError(f"{spec['title']}: gilt nur für {gate[1]}.")
            picked[spec['key']] = _check_one(spec, choices[spec['key']])
    if not picked:
        raise ValueError('Keine Wahl getroffen.')
    return picked
