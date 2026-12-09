"""Charakterbogen zum Mitnehmen: alle Werte eines Helden als reine Daten (ohne Kivy und ohne PDF-Bibliothek).

utils/sheet_pdf.py setzt daraus ein A4-PDF zum Ausdrucken oder Weitergeben. Gerechnet wird mit denselben
Funktionen wie auf dem Bogen in der App (core/rules.py, core/class_features.py, core/items.py), damit das PDF
nie etwas anderes zeigt als die App.

  sheet(character) -> {
      'name', 'subtitle', 'facts': [(Bezeichnung, Wert)], 'combat': [(Bezeichnung, Wert)],
      'abilities': [(Attribut, Wert, Mod., Rettungswurf, geübt)], 'skills': [(Fertigkeit, Kürzel, Bonus, Übung)],
      'attacks': [(Name, Angriff, Schaden, Hinweis)], 'spellcasting': {...} oder None,
      'resources': [Text], 'conditions': [Text], 'features': [(Name, Beschreibung)],
      'proficiencies': [Text], 'languages': [Text], 'equipment': [(Name, Menge, Regeltext, Status)],
      'currency': Text, 'personality': [(Bezeichnung, Text)], 'notes': Text, 'portrait': Charakterbild (PIL, 256 × 256) oder None,
  }
"""
import re

# Übung in Fertigkeiten: keine, geübt, Expertise (Zeichen, die auch Roboto im PDF hat)
SKILL_MARKS = ('', '•', '••')
TRAINED = '•'


def _signed(value):
    from core.rules import signed
    return signed(value)


def class_line(character):
    """'Kämpfer 5' oder 'Kämpfer 3 / Magier 2', mit Unterklasse in Klammern."""
    from core import class_features as cf
    from core import progression
    parts = []
    for cls, lvl in cf.class_levels(character).items():
        sub = cf.subclass(character, cls)
        name = progression.subclass_name(cls, sub) if sub else ''
        parts.append(f'{cls} {lvl}' + (f' ({name})' if name else ''))
    return ' / '.join(parts) or f"{getattr(character, 'char_class', '')} {getattr(character, 'level', 1)}"


def _facts(character):
    from core import experience
    out = []
    for label, value in (('Hintergrund', character.background), ('Gesinnung', character.alignment)):
        if value:
            out.append((label, value))
    out.append(('Erfahrung', experience.progress_text(character)))
    if getattr(character, 'inspiration', False):
        out.append(('Inspiration', 'ja'))
    return out


def _combat(character):
    from core import conditions, rules
    temp = int(getattr(character, 'temp_hp', 0) or 0)
    hp = f'{character.hit_points} / {conditions.max_hp_label(character)}' + (f' (+{temp} temporär)' if temp else '')
    die = _hit_die(character)
    out = [('Rüstungsklasse', str(character.armor_class)), ('Initiative', _signed(character.initiative)),
           ('Bewegung', f'{character.speed * 1.5:g} m'.replace('.', ',')), ('Trefferpunkte', hp),
           ('Trefferwürfel' + (f' {die}' if die else ''), f'{character.hit_dice} / {character.max_hit_dice}'),
           ('Übungsbonus', _signed(rules.proficiency_bonus(character.level))),
           ('Passive Wahrnehmung', str(rules.passive_perception(character)))]
    if character.hit_points <= 0:
        saves = rules.death_save_state(character)
        out.append(('Todesrettungswürfe', f"{saves['successes']} Erfolge, {saves['failures']} Fehlschläge"))
    return out


def _hit_die(character):
    from core import class_features as cf
    from utils.data_manager import CLASS_DATA
    dice = []
    for cls, lvl in cf.class_levels(character).items():
        sides = (CLASS_DATA.get(cls) or {}).get('hit_die')
        if sides:
            dice.append(f'{lvl}W{sides}')
    return ' + '.join(dice)


def _abilities(character):
    from core import rules
    trained = rules.saving_throw_proficiencies(character)
    out = []
    for ability in rules.ABILITIES:
        score = int(character.abilities.get(ability, 10))
        out.append((ability, score, _signed(rules.modifier(score)), _signed(rules.saving_throw_bonus(character, ability)),
                    ability in trained))
    return out


def _skills(character):
    from core import class_features as cf
    from core import rules
    from utils.data_manager import SKILL_LIST
    expert = cf.expertise(character)
    out = []
    for skill in sorted(SKILL_LIST):
        ability = SKILL_LIST[skill]
        mark = 2 if skill in expert and rules.skill_proficient(character, skill) else \
            1 if rules.skill_proficient(character, skill) else 0
        out.append((skill, rules.ABILITY_SHORT.get(ability, ability[:2].upper()),
                    _signed(rules.skill_bonus(character, skill)), SKILL_MARKS[mark]))
    return out


def _attacks(character):
    """Ausgerüstete Waffe und alle anderen Waffen aus dem Inventar."""
    from core import items, rules
    names = [getattr(character, 'equipped_weapon', None) or 'Unbewaffneter Schlag']
    for entry in getattr(character, 'inventory', None) or []:
        if isinstance(entry, dict) and items.resolve(entry)['weapon'] and entry.get('name') not in names:
            names.append(entry.get('name'))
    out = []
    for name in names[:8]:
        try:
            profile = rules.weapon_profile(character, None if name == names[0] else name)
        except (KeyError, TypeError, ValueError):
            continue
        damage = rules.damage_text(profile) + (f" {profile['type']}" if profile.get('type') else '')
        notes = []
        if profile.get('ranged') or int(profile.get('range', 1) or 1) > 1:
            notes.append(f"Reichweite {int(profile.get('range', 1)) * 1.5:g} m".replace('.', ','))
        if profile.get('magical'):
            notes.append('magisch')
        if name == names[0]:
            notes.append('ausgerüstet')
        out.append((profile.get('name', name), _signed(int(profile.get('to_hit', 0) or 0)), damage, ', '.join(notes)))
    return out


def _spellcasting(character):
    from core import race_traits, rules
    spells = {int(k): sorted(v) for k, v in (getattr(character, 'spells', None) or {}).items() if v}
    if not spells:
        return None
    ability = rules.spellcasting_ability(character)
    out = {'ability': ability or '', 'dc': rules.spell_save_dc(character),
           'attack': _signed(rules.spell_attack_bonus(character)) if ability else '',
           'slots': [], 'spells': spells, 'race': race_traits.race_spell_names(character), 'race_line': ''}
    for key in sorted((getattr(character, 'max_spell_slots', None) or {}), key=lambda k: int(k)):
        maximum = int(character.max_spell_slots.get(key, 0) or 0)
        if maximum:
            out['slots'].append((int(key), int(character.current_spell_slots.get(key, 0) or 0), maximum))
    race_ability = race_traits.spell_ability(character)
    if out['race'] and race_ability:
        mod = rules.ability_modifier(character, race_ability)
        prof = rules.proficiency_bonus(character.level)
        out['race_line'] = f'Zauber aus dem Volk: SG {8 + prof + mod} · Zauberangriff {_signed(prof + mod)} ({race_ability})'
    return out


def _equipment(character):
    from core import items
    out = []
    for entry in getattr(character, 'inventory', None) or []:
        if not isinstance(entry, dict) or not entry.get('name'):
            continue
        status = []
        if entry.get('equipped'):
            status.append('angelegt')
        if entry.get('attuned'):
            status.append('eingestimmt')
        try:
            rule = items.describe(entry)
        except (KeyError, TypeError, ValueError):
            rule = ''
        out.append((str(entry['name']), int(entry.get('quantity', 1) or 1), rule, ', '.join(status)))
    for slot, name in (getattr(character, 'equipment', None) or {}).items():
        if name and name not in [e[0] for e in out]:
            out.append((str(name), 1, '', f'angelegt ({slot})'))
    return out


def _currency(character):
    from core.loot import COIN_LABELS, CURRENCIES, purse_total_text
    coins = getattr(character, 'currency', None) or {}
    parts = [f'{int(coins.get(c, 0) or 0)} {COIN_LABELS[c]}' for c in CURRENCIES if coins.get(c)]
    return (', '.join(parts) or 'keine Münzen') + f' · {purse_total_text(coins)}'


def _features(character):
    out = []
    seen = set()
    for feature in getattr(character, 'features', None) or []:
        if not isinstance(feature, dict):
            continue
        name = str(feature.get('name', '')).strip()
        desc = re.sub(r'\s+', ' ', str(feature.get('desc', '') or '')).strip()
        if name and (name, desc) not in seen:
            seen.add((name, desc))
            out.append((name, desc))
    return out


def _proficiencies(character):
    """Übung in Waffen, Rüstungen, Werkzeugen und Fertigkeiten; Rettungswürfe stehen bei den Attributen."""
    from core.rules import _SAVE_PREFIXES
    return sorted(p for p in getattr(character, 'proficiencies', None) or []
                  if isinstance(p, str) and not p.casefold().startswith(_SAVE_PREFIXES))


def portrait(character):
    """Ausweisbild (PIL-Bild 256 × 256; ohne Pillow 32 × 32 Pixelzeilen) oder None."""
    try:
        from core.appearance import normalize, render
        return render(normalize(getattr(character, 'appearance', None) or {}, character.race, character.character_id),
                      character.race)
    except Exception:
        return None


def sheet(character):
    from core import class_features as cf
    from core import conditions
    personality = [(label, text) for label, text in (
        ('Persönliche Merkmale', character.personality_traits), ('Ideale', character.ideals),
        ('Bindungen', character.bonds), ('Makel', character.flaws)) if text]
    resources = [f'{label}: {"unbegrenzt" if left >= 99 else f"{left}/{maximum}"}'
                 for label, left, maximum in cf.resource_lines(character)]
    return {
        'name': character.name,
        'subtitle': f'{character.race} · {class_line(character)}',
        'facts': _facts(character),
        'combat': _combat(character),
        'abilities': _abilities(character),
        'skills': _skills(character),
        'attacks': _attacks(character),
        'spellcasting': _spellcasting(character),
        'resources': resources,
        'conditions': conditions.labels(character),
        'features': _features(character),
        'proficiencies': _proficiencies(character),
        'languages': sorted(getattr(character, 'languages', None) or []),
        'equipment': _equipment(character),
        'currency': _currency(character),
        'personality': personality,
        'notes': str(getattr(character, 'notes', '') or ''),
        'portrait': portrait(character),
    }


def file_name(character):
    """'Charakterbogen-Brann.pdf' – nur Buchstaben, Ziffern, Punkt und Bindestrich."""
    clean = re.sub(r'[^0-9A-Za-zÄÖÜäöüß.-]+', '-', str(getattr(character, 'name', '') or '')).strip('-.')
    return f"Charakterbogen-{clean or 'Held'}.pdf"
