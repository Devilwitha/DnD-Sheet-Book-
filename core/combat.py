"""Kampfregeln für Schaden, Rettungswürfe und Flächen (D&D 5e, SRD 5.1).

Reine Funktionen ohne Kivy. Figuren sind core.character.Character (Helden) oder core.enemy.Enemy
(Gegner und NPCs); beide werden nur über Attribute angesprochen, damit Tests einfache Objekte nutzen können.
"""
import math
import random

from core import conditions
from core.items import PHYSICAL, immunities, resistances, roll

SHAPE_LABELS = {'kugel': 'Kugel', 'kegel': 'Kegel', 'linie': 'Linie', 'wuerfel': 'Würfel', 'aura': 'Umkreis', 'wand': 'Wand',
                'ziel': 'Ziel'}
CONE_HALF_ANGLE = math.degrees(math.atan(0.5))  # Kegel: Breite = Abstand zum Ursprung


def is_hero(figure):
    return hasattr(figure, 'hit_points') and hasattr(figure, 'char_class')


def hp_of(figure):
    return figure.hit_points if is_hero(figure) else getattr(figure, 'hp', 0)


def max_hp_of(figure):
    return conditions.max_hp(figure)


def armor_class(figure):
    """Rüstungsklasse im Kampf: bei Gegnern und NPCs mit Schild des Glaubens, Hast, Schutzbund und Rindenhaut
    (Helden haben das schon in der RK), bei allen −2 durch Verlangsamen."""
    from core import class_features, conditions
    if not is_hero(figure) and conditions.has(figure, 'polymorphed'):  # Verwandlung: harmloses Tier
        return 10 - conditions.ac_penalty(figure)
    value = int(getattr(figure, 'armor_class', 10) or 10) + class_features.spell_ac_bonus(figure)
    if not is_hero(figure):
        value = max(value, class_features.ac_floor(figure))
    return value - conditions.ac_penalty(figure)


def creature_type(figure):
    return 'humanoid' if is_hero(figure) else str(getattr(figure, 'creature_type', '') or '')


# -- Schaden ----------------------------------------------------------------------
def defenses(figure, magical=False):
    """(Resistenzen, Immunitäten, Anfälligkeiten) als Mengen deutscher Schadensarten. Zauber zählen bei allen Figuren
    (Schutz vor Energie, Schutzbund, Steinhaut gegen nichtmagische Wucht-, Stich- und Hiebangriffe)."""
    from core import class_features
    if is_hero(figure):
        resist, immune, vulnerable = set(resistances(figure)), immunities(figure), set()
    else:
        resist = set(getattr(figure, 'resist', None) or ())
        immune = set(getattr(figure, 'immune', None) or ())
        vulnerable = set(getattr(figure, 'vulnerable', None) or ())
        if not magical:
            resist |= set(getattr(figure, 'resist_nonmagical', None) or ())
            immune |= set(getattr(figure, 'immune_nonmagical', None) or ())
        for entry in getattr(figure, 'active_effects', None) or []:
            if isinstance(entry, dict) and entry.get('feature') in class_features.SPELL_BUFFS:
                resist.update(t for t in entry.get('resist') or () if isinstance(t, str))
                immune.update(t for t in entry.get('immune') or () if isinstance(t, str))  # Gedankenleere
    if not magical and class_features.effect(figure, class_features.STONESKIN) is not None:
        resist |= set(PHYSICAL)
    if getattr(figure, 'submerged', False):
        resist.add('Feuer')  # ganz im Wasser (core/game_terrain.py)
    if not magical and class_features.effect(figure, class_features.GASEOUS) is not None:
        from core.items import DAMAGE_TYPES
        resist |= set(DAMAGE_TYPES)  # Gasförmige Gestalt: jeder nichtmagische Schaden
    return resist, immune, vulnerable


def adjust_damage(figure, amount, damage_type='', magical=False):
    """Schaden nach Immunität (0), Resistenz (halbiert, abgerundet) und Anfälligkeit (doppelt)."""
    if amount <= 0 or not damage_type:
        return max(0, amount), ''
    resist, immune, vulnerable = defenses(figure, magical)
    if damage_type in immune:
        return 0, f'immun gegen {damage_type}'
    if damage_type in resist:
        amount //= 2
        note = f'resistent gegen {damage_type}'
    else:
        note = ''
    if damage_type in vulnerable:
        amount *= 2
        note = f'anfällig für {damage_type}'
    return amount, note


def apply_damage(figure, amount, critical=False):
    """Zieht Schaden ab (temporäre TP zuerst). Liefert {'hp', 'absorbed', 'death_status'}."""
    out = {'absorbed': 0}
    if is_hero(figure):
        from core.class_features import absorb_wild_shape
        rest, ended = absorb_wild_shape(figure, amount)
        out['absorbed'] += amount - rest
        if ended:
            out['wild_shape_ended'] = ended
        amount = rest
        temp = int(getattr(figure, 'temp_hp', 0) or 0)
        if temp and amount > 0:
            used = min(temp, amount)
            figure.temp_hp = temp - used
            amount -= used
            out['absorbed'] += used
        if figure.hit_points <= 0 and amount > 0:
            from core.rules import damage_at_zero
            out['death_status'] = damage_at_zero(figure, critical)
        figure.hit_points = max(0, figure.hit_points - amount)
        out['hp'] = figure.hit_points
    else:
        figure.hp -= amount
        out['hp'] = figure.hp
    out['damage'] = amount
    return out


def kill(figure):
    """Sofortiger Tod (Machtwort: Tod, Auflösen): Helden mit drei Fehlschlägen, Gegner auf 0 TP."""
    if is_hero(figure):
        figure.hit_points = 0
        figure.temp_hp = 0
        figure.death_saves = {'successes': 0, 'failures': 3}
    else:
        figure.hp = 0


def heal(figure, amount):
    """Heilt bis zu den maximalen TP; Tote (drei Fehlschläge) heilt nur Wiederbeleben. Liefert die geheilten TP."""
    if is_hero(figure):
        from core.rules import death_status
        if death_status(figure) == 'dead':
            return 0
        from core.class_features import heal_wild_shape
        healed = heal_wild_shape(figure, amount)
        if healed is not None:
            return healed
        before = max(0, figure.hit_points)
        figure.hit_points = max(before, min(conditions.max_hp(figure), before + max(0, amount)))
        if before <= 0 < figure.hit_points:
            figure.death_saves = {'successes': 0, 'failures': 0}
        return figure.hit_points - before
    before = figure.hp
    figure.hp = max(before, min(conditions.max_hp(figure), figure.hp + max(0, amount)))
    return figure.hp - before


def cure(figure, keys, one=False):
    """Zustände beenden (Heilung, Wiederherstellung); 'exhaustion' senkt die Erschöpfung um eine Stufe.
    one: nur den ersten vorhandenen in der Reihenfolge von ``keys``. Liefert den Hinweis („Blind endet“) oder ''."""
    stored = {e['key'] for e in conditions.entries(figure)}
    done = []
    for key in keys or ():
        if key == conditions.EXHAUSTION:
            level = conditions.exhaustion(figure)
            if not level:
                continue
            conditions.set_exhaustion(figure, level - 1)
            done.append(f'Erschöpfung sinkt auf {level - 1}' if level > 1 else 'Erschöpfung endet')
        elif key == conditions.BRIEF_MADNESS:  # Kleine Wiederherstellung: nicht der unbefristete Wahnsinn
            mad = next((e for e in conditions.entries(figure) if e['key'] == 'mad'), None)
            if mad is None or mad['madness'] == 'indefinite':
                continue
            conditions.remove(figure, 'mad')
            done.append('Wahnsinn endet')
        elif key in stored:
            conditions.remove(figure, key)
            done.append(f'{conditions.name(key)} endet')
            if key == 'poisoned' and 'venom' in stored:  # das Gift ist neutralisiert
                conditions.remove(figure, 'venom')
        elif key == 'poisoned' and 'venom' in stored:
            conditions.remove(figure, 'venom')
            done.append('Vergiftung endet')
        else:
            continue
        if one:
            break
    return ', '.join(done)


# -- Rettungswürfe ----------------------------------------------------------------
def save_bonus(figure, ability):
    if is_hero(figure):
        from core.rules import saving_throw_bonus
        return saving_throw_bonus(figure, ability)
    from core.class_features import spell_save_bonus
    saves = getattr(figure, 'saves', None) or {}
    try:
        return int(saves.get(ability, 0)) + spell_save_bonus(figure)  # Schutzbund
    except (TypeError, ValueError):
        return 0


def sight_penalty(figure):
    """Augenfäule: −1 bis −4 auf Angriffe."""
    from core import afflictions
    return afflictions.sight_penalty(figure) if figure is not None else 0


def bane_die(figure, rng=random):
    """Verderben: 1W4 weniger auf Angriffs- und Rettungswürfe (0 ohne)."""
    from core import conditions
    return rng.randint(1, 4) if figure is not None and conditions.has(figure, 'baned') else 0


def roll_save(figure, ability, dc, rng=random, magical=False, bonus=0, against=(), disadvantage=False, advantage=''):
    """Rettungswurf; Magieresistenz gibt Vorteil, legendäre Resistenz verwandelt Fehlschläge. ``advantage``: Grund
    für Vorteil von außen (Beherrschen im Kampf).

    Helden: Gefahrensinn, Kampfrausch und Ausweichen geben Vorteil, Unbezwingbar wiederholt einen
    Fehlschlag, Bardeninspiration rettet knappe Fehlschläge. ``bonus`` kommt von außen (Aura des Schutzes)."""
    from core import class_features, conditions
    effect = conditions.save_effect(figure, ability)
    reasons = []
    if magical and (getattr(figure, 'traits', None) or {}).get('magic_resistance'):
        reasons.append('Magieresistenz')
    feature = (class_features.save_advantage(figure, ability, against, magical)
               or class_features.buff_save_advantage(figure, ability, against))  # Heilige Aura, Voraussicht …
    if feature:
        reasons.append(feature)
    if ability == 'Stärke' and conditions.has(figure, 'enlarged'):
        reasons.append('Vergrößert')
    if advantage:
        reasons.append(advantage)
    advantage = bool(reasons)
    worse = effect == 'disadvantage' or disadvantage  # Zustand oder Erhöhter Zauber
    lucky = []

    def throw():
        from core import race_traits
        mode = 'advantage' if advantage and not worse else 'disadvantage' if worse and not advantage else 'normal'
        die, again = race_traits.d20(figure, rng, mode)  # Glückspilz: eine 1 neu würfeln
        if again:
            lucky.append(race_traits.LUCK_NOTE)
        return die

    die = throw()
    blessed = class_features.bless_die(figure, rng)
    slowed = conditions.save_penalty(figure, ability)  # Verlangsamen
    baned = bane_die(figure, rng)
    bonus = int(bonus or 0) + blessed - slowed - baned
    total = die + save_bonus(figure, ability) + bonus
    success = total >= dc and effect != 'fail'
    note = 'misslingt automatisch (Zustand)' if effect == 'fail' else ', '.join(
        [r for r in reasons if r != 'Magieresistenz'] + lucky)
    if blessed and effect != 'fail':
        note = ', '.join(n for n in (note, f'Segen +{blessed}') if n)
    if slowed and effect != 'fail':
        note = ', '.join(n for n in (note, f'Verlangsamt −{slowed}') if n)
    if baned and effect != 'fail':
        note = ', '.join(n for n in (note, f'Verderben −{baned}') if n)
    if effect == 'fail':
        return {'success': False, 'total': total, 'die': die, 'advantage': advantage, 'note': note}
    if not success and is_hero(figure) and class_features.use_indomitable(figure):
        die = throw()
        total = die + save_bonus(figure, ability) + bonus
        success = total >= dc
        note = ', '.join(n for n in (note, 'Unbezwingbar: neu gewürfelt') if n)
    if not success and is_hero(figure):
        extra = class_features.use_bardic(figure, dc - total, rng)
        if extra:
            total += extra
            success = total >= dc
            note = ', '.join(n for n in (note, f'Bardeninspiration +{extra}') if n)
    if not success and is_hero(figure):
        extra = class_features.use_dark_luck(figure, dc - total, rng)
        if extra:
            total += extra
            success = total >= dc
            note = ', '.join(n for n in (note, f'Glück des Dunklen +{extra}') if n)
    if not success:
        extra = class_features.use_resistance(figure, dc - total, rng)  # Zaubertrick Resistenz
        if extra:
            total += extra
            success = total >= dc
            note = ', '.join(n for n in (note, f'Resistenz +{extra}') if n)
    if not success and not is_hero(figure):
        left = getattr(figure, 'legendary_left', None)
        if left is None:
            left = int((getattr(figure, 'traits', None) or {}).get('legendary_resistance', 0) or 0)
        if left > 0:
            figure.legendary_left = left - 1
            success, note = True, 'legendäre Resistenz'
    return {'success': success, 'total': total, 'die': die, 'advantage': advantage, 'note': note}


def _against(ability):
    """Zustände, die ein Rettungswurf abwehrt; Giftschaden zählt als Gift (Zwergische Unverwüstlichkeit)."""
    out = tuple(ability.get('against') or ())
    if ability.get('type') == 'Gift' and 'poisoned' not in out:
        out += ('poisoned',)
    return out


# -- Flächen ------------------------------------------------------------------------
def _cheb(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def area_tiles(origin, target, area, rows, cols):
    """Felder einer Fläche. origin = Feld des Wirkenden, target = gewähltes Feld (Richtung bzw. Mitte)."""
    area = area or {'shape': 'ziel', 'size': 1}
    shape, size = area.get('shape', 'ziel'), max(1, int(area.get('size', 1)))
    out = set()
    if shape == 'ziel':
        return {tuple(target)}
    if shape in ('kugel', 'aura', 'wuerfel'):
        center = tuple(origin) if shape == 'aura' else tuple(target)
        radius = size if shape != 'wuerfel' else max(0, size // 2)
        for r in range(center[0] - radius, center[0] + radius + 1):
            for c in range(center[1] - radius, center[1] + radius + 1):
                if 0 <= r < rows and 0 <= c < cols:
                    out.add((r, c))
        if shape == 'aura':
            out.discard(tuple(origin))
        return out
    if shape == 'wand':  # Wand: gerade Reihe quer zur Richtung vom Wirkenden, Mitte im Zielfeld
        horizontal = abs(target[0] - origin[0]) >= abs(target[1] - origin[1])
        half = (size - 1) // 2
        for k in range(-half, size - half):
            r, c = (target[0], target[1] + k) if horizontal else (target[0] + k, target[1])
            if 0 <= r < rows and 0 <= c < cols:
                out.add((r, c))
        return out
    dr, dc = target[0] - origin[0], target[1] - origin[1]
    length = math.hypot(dr, dc)
    if length == 0:
        return set()
    ur, uc = dr / length, dc / length
    for r in range(max(0, origin[0] - size), min(rows, origin[0] + size + 1)):
        for c in range(max(0, origin[1] - size), min(cols, origin[1] + size + 1)):
            vr, vc = r - origin[0], c - origin[1]
            if (r, c) == tuple(origin):
                continue
            along = vr * ur + vc * uc
            if along <= 0 or along > size + 0.5:
                continue
            if shape == 'linie':
                across = abs(vr * uc - vc * ur)
                if across <= 0.5:
                    out.add((r, c))
            elif shape == 'kegel':
                angle = math.degrees(math.atan2(abs(vr * uc - vc * ur), along))
                if angle <= CONE_HALF_ANGLE + 1e-6:
                    out.add((r, c))
    return out


def in_range(origin, target, ability):
    """Reicht die Fähigkeit bis zum gewählten Feld? Flächen am eigenen Körper (Kegel, Linie) nur Richtung."""
    shape = (ability.get('area') or {}).get('shape', 'ziel')
    if shape in ('kegel', 'linie', 'aura'):
        return tuple(origin) != tuple(target) or shape == 'aura'
    return _cheb(origin, target) <= max(1, int(ability.get('range', 1)))


# -- Auflösung --------------------------------------------------------------------
def resolve(actor, ability, targets, rng=random, attack_bonus=0, spell=False, origin=None, save_mods=None,
            sees=None, cover=None, modes=None):
    """Wendet eine Fähigkeit auf die Ziele an. targets: [(Figur, Feld)]. Liefert Ergebnisse je Ziel.

    ability: {'kind': attack|save|auto|heal|stabilize|word|cure|revive, 'damage', 'type', 'save', 'dc', 'half',
              'to_hit', 'heal', 'only_vs', 'magical'}
    Heilung: cures (Zustände, die mit enden), heal_pool (Massenheilung: ein Vorrat, die Verletztesten zuerst);
    Leuchtfeuer der Hoffnung beim Ziel heilt mit dem Höchstwert. cure: Zustände beenden (cure_one: nur einen);
    revive: Wiederbeleben (ein toter Held kehrt mit 1 TP zurück).
    Dazu: damage2/type2 (zweite Schadensart, Flammenschlag), always (voller Schaden trotz Rettungswurf),
    rays (Prismatischer Strahl: W8 je Ziel), min_hp (Verletzen: nicht unter 1 TP), kind word (kein Wurf;
    threshold: nur bis zu so vielen TP; kill: das Ziel stirbt). Treffer bei Angriffen tragen 'hit'.
    save_mods(figure, attribut) liefert einen Bonus auf Rettungswürfe (Aura des Schutzes).
    sees(Name) -> bool: Sichtlinie des Handelnden zu einer Figur (für „Verängstigt“).
    cover(Feld) -> 0, 2 oder 5: Deckung des Ziels (RK bei Angriffen, Geschicklichkeitsrettungswürfe; utils/cover.py).
    modes(Figur) -> (Vorteilsgründe, Nachteilsgründe) zusätzlich zu den Zuständen (Licht, core/game_vision.py).
    """
    from utils.cover import describe as cover_text
    from core import class_features
    from core.class_features import evasion
    kind = ability.get('kind', 'auto')
    results = []
    magical = bool(ability.get('magical', True))
    only_vs = ability.get('only_vs')
    not_vs = ability.get('not_vs') or ()
    mod = int(ability.get('mod', 0) or 0)
    pool = None
    top = max_hp_of  # „conditions“ ist in dieser Funktion weiter unten ein lokaler Import
    if kind == 'heal' and ability.get('heal_pool'):  # Massenheilung: ein Vorrat, die Verletztesten zuerst
        pool = max(0, roll(ability.get('heal', '0'), rng, mod))
        targets = sorted(targets, key=lambda t: (hp_of(t[0]) / max(1, top(t[0])), t[0].name))
    for figure, pos in targets:
        entry = {'name': figure.name, 'pos': pos, 'damage': 0, 'healed': 0, 'note': ''}
        if (only_vs and creature_type(figure) not in only_vs) or creature_type(figure) in not_vs:
            entry['note'] = 'keine Wirkung'
            results.append(entry)
            continue
        if kind == 'heal':
            from core.rules import death_status
            if creature_type(figure) in ('undead', 'construct'):
                entry['note'] = 'keine Wirkung'
            elif is_hero(figure) and death_status(figure) == 'dead':
                entry.update(note='keine Wirkung (tot)', plain=True)
            else:
                if pool is not None:
                    amount = min(pool, max(0, top(figure) - max(0, hp_of(figure))))
                else:
                    dice = ability.get('heal', '1d4')
                    if class_features.effect(figure, class_features.BEACON) is not None:
                        from core.spells import maximize
                        dice = maximize(dice)
                        entry['note'] = 'Höchstwert durch Leuchtfeuer'
                    amount = max(0, roll(dice, rng, mod))
                entry['healed'] = heal(figure, amount)
                if pool is not None:
                    pool -= entry['healed']
                cured = cure(figure, ability.get('cures') or ())
                entry['note'] = ', '.join(n for n in (entry['note'], cured) if n)
                if not entry['healed']:
                    entry.update(plain=True, note=entry['note'] or 'schon bei vollen TP')
            entry['hp'] = hp_of(figure)
            results.append(entry)
            continue
        if kind == 'cure':  # Kleine und Mächtige Wiederherstellung
            entry.update(plain=True, note=cure(figure, ability.get('cures') or (), bool(ability.get('cure_one')))
                         or 'nichts zu heilen')
            results.append(entry)
            continue
        if kind == 'revive':  # Wiederbeleben: ein toter Held kehrt mit 1 TP zurück (Wiederauferstehung: alle TP)
            from core.rules import death_status
            entry['plain'] = True
            if is_hero(figure) and death_status(figure) == 'dead':
                if ability.get('revive_clean'):  # Wahre Wiederauferstehung: alle Leiden enden
                    figure.conditions = []
                full = ability.get('revive_hp') == 'full'
                figure.hit_points = max_hp_of(figure) if full else 1
                figure.death_saves = {'successes': 0, 'failures': 0}
                entry.update(note='kehrt mit allen TP ins Leben zurück' if full else 'kehrt mit 1 TP ins Leben zurück',
                             revived=True, hp=figure.hit_points)
            else:
                entry['note'] = 'keine Wirkung (nicht tot)'
            results.append(entry)
            continue
        if kind == 'stabilize':
            if is_hero(figure) and figure.hit_points <= 0:
                figure.death_saves = {'successes': 3, 'failures': 0}
                entry['note'] = 'stabilisiert'
            else:
                entry['note'] = 'nicht nötig'
            results.append(entry)
            continue
        if kind == 'word':  # Machtwort, Unwiderstehlicher Tanz: kein Wurf, nur die TP-Grenze
            limit = ability.get('threshold')
            if limit and hp_of(figure) > int(limit):
                entry['note'] = f'keine Wirkung (mehr als {limit} TP)'
            elif ability.get('kill') and class_features.effect(figure, class_features.DEATH_WARD) is not None:
                class_features.remove_effect(figure, class_features.DEATH_WARD)  # Todesschutz fängt den Tod ab
                entry['note'] = 'keine Wirkung (Todesschutz)'
            else:
                entry['saved'] = False
                if limit:
                    entry['roll'] = f'{hp_of(figure)} TP'
                if ability.get('kill'):
                    kill(figure)
                    entry.update(killed=True, hp=0, note='stirbt')
                    if is_hero(figure):
                        entry['death_status'] = 'dead'
            results.append(entry)
            continue
        critical = False
        hit, factor = True, 1.0
        if kind == 'attack':
            from core import conditions
            distance = _cheb(origin, pos) if origin is not None and pos is not None else None
            adv, dis = conditions.attack_mode(actor, figure, distance, sees) if actor is not None else ([], [])
            if modes is not None and actor is not None:
                more_adv, more_dis = modes(figure)
                adv, dis = adv + more_adv, dis + more_dis
            mode = conditions.combine(adv, dis)
            from core import race_traits
            die, again = race_traits.d20(actor, rng, mode)  # Glückspilz: eine 1 neu würfeln
            bonus = int(ability.get('to_hit', attack_bonus) or 0)
            blessed = class_features.bless_die(actor, rng) if actor is not None else 0
            baned = bane_die(actor, rng)
            blurred = sight_penalty(actor)
            total = die + bonus + blessed - baned - blurred
            shelter = cover(pos) if cover is not None and pos is not None else 0
            ac = armor_class(figure) + shelter
            hit = die == 20 or (die != 1 and total >= ac)
            critical = die == 20 or (hit and conditions.auto_critical(figure, distance))
            entry['roll'] = f'W20 {die} {bonus:+d}' + (f' +{blessed} Segen' if blessed else '') + \
                (f' −{baned} Verderben' if baned else '') + (f' −{blurred} Augenfäule' if blurred else '') + \
                f' = {total} gegen RK {ac}'
            if mode != conditions.NORMAL:
                entry['roll'] += f" ({'Vorteil' if mode == conditions.ADVANTAGE else 'Nachteil'}: {', '.join(adv + dis)})"
            if again:
                entry['roll'] += f' ({race_traits.LUCK_NOTE})'
            if shelter:
                entry['roll'] += f' ({cover_text(shelter)})'
        elif kind == 'save' and figure.name in (ability.get('protected') or ()):
            entry['saved'] = True
            if ability.get('protect_mode') == 'careful':  # Vorsichtiger Zauber: geschafft, sonst wie gewohnt
                entry['roll'] = 'Rettungswurf geschafft (Vorsichtiger Zauber)'
                factor = 0.5 if ability.get('half') else 0.0
            else:
                entry['roll'] = 'verschont (Zauber formen)'
                factor = 0.0
        elif kind == 'save':
            save_ability = ability.get('save', 'Geschicklichkeit')
            extra = save_mods(figure, save_ability) if save_mods else 0
            shelter = (cover(pos) if cover is not None and pos is not None and save_ability == 'Geschicklichkeit'
                       and not ability.get('no_cover') else 0)
            extra += shelter
            heightened = figure.name == ability.get('heightened')
            save = roll_save(figure, save_ability, int(ability.get('dc', 10)), rng, magical=spell or magical,
                             bonus=extra, against=_against(ability), disadvantage=heightened,
                             advantage=ability.get('save_adv', ''))  # Beherrschen: Vorteil im Kampf
            if heightened:
                save['note'] = ', '.join(n for n in (save['note'], 'Nachteil: Erhöhter Zauber') if n)
            entry['saved'] = save['success']
            entry['roll'] = f"Rettungswurf {save['total']} gegen SG {ability.get('dc', 10)}"
            aura = extra - shelter
            notes = [n for n in (save['note'], f'Aura +{aura}' if aura else '', cover_text(shelter)) if n]
            if notes:
                entry['roll'] += f" ({', '.join(notes)})"
            if save['success']:
                factor = 0.5 if ability.get('half') else (1.0 if ability.get('always') else 0.0)
            if ability.get('half') and save_ability == 'Geschicklichkeit' and evasion(figure):
                factor = 0.0 if save['success'] else 0.5
                entry['roll'] += ' (Entrinnen)'
        if not hit:
            entry['note'] = 'verfehlt'
            results.append(entry)
            continue
        if kind == 'attack':
            entry['hit'] = True
        if ability.get('rays'):
            amount, note = _rays(figure, ability, entry, factor, magical, rng)
        else:
            dice = str(ability.get('damage', '0'))
            amount = max(0, roll(dice, rng, mod, reroll_low=int(ability.get('empowered', 0) or 0)))
            if critical:
                amount += max(0, roll(dice.split('+')[0].split('-')[0], rng))
            amount = int(amount * factor)
            amount, note = adjust_damage(figure, amount, ability.get('type', ''), magical)
        if ability.get('damage2'):  # zweite Schadensart (Eissturm, Flammenschlag, Meteorschwarm)
            dice2 = str(ability['damage2'])
            extra = max(0, roll(dice2, rng))
            if critical:
                extra += max(0, roll(dice2.split('+')[0], rng))
            extra, note2 = adjust_damage(figure, int(extra * factor), ability.get('type2', ''), magical)
            amount += extra
            note = ', '.join(n for n in (note, note2) if n)
        if ability.get('min_hp'):  # Verletzen: nicht unter 1 TP
            cap = max(0, hp_of(figure) + int(getattr(figure, 'temp_hp', 0) or 0) - 1)
            if amount > cap:
                amount = cap
                note = ', '.join(n for n in (note, 'nicht unter 1 TP') if n)
        dealt = apply_damage(figure, amount, critical)
        entry.update(damage=dealt['damage'] + dealt['absorbed'], hp=dealt['hp'], critical=critical)
        notes = [n for n in (note, f"{dealt['absorbed']} von temporären TP" if dealt['absorbed'] else '') if n]
        entry['note'] = ', '.join(notes)
        if 'death_status' in dealt:
            entry['death_status'] = dealt['death_status']
        results.append(entry)
    return results


def _rays(figure, ability, entry, factor, magical, rng):
    """Prismatischer Strahl: W8 je Ziel; 1–5 Schaden der Farbe, 6–7 Zustand bei misslungenem Rettungswurf,
    8 zwei Würfe auf 1–7. Liefert (Schaden, Notiz) und trägt Farben und Zustände ins Ergebnis ein."""
    rays = ability['rays']
    first = rng.randint(1, len(rays) + 1)
    picks = [first] if first <= len(rays) else [rng.randint(1, len(rays)), rng.randint(1, len(rays))]
    total, notes, names = 0, [], []
    for pick in picks:
        ray = rays[pick - 1]
        names.append(ray['name'])
        if ray.get('type'):
            amount = int(max(0, roll(str(ability.get('damage', '0')), rng)) * factor)
            amount, note = adjust_damage(figure, amount, ray['type'], magical)
            total += amount
            if note:
                notes.append(note)
        elif entry.get('saved') is False:
            entry.setdefault('ray_conditions', []).append(ray['condition'])
    entry['ray'] = ' und '.join(names)
    return total, ', '.join([entry['ray']] + notes)


def describe_results(name, results):
    """Kurze Protokollzeile für alle Ziele."""
    parts = []
    for r in results:
        if r.get('healed'):
            parts.append(f"{r['name']} +{r['healed']} TP" + (f" ({r['note']})" if r.get('note') else ''))
        elif r.get('plain') or r.get('killed') or str(r.get('note', '')).startswith('keine Wirkung'):
            parts.append(f"{r['name']}: {r['note']}")
        elif r.get('note') in ('verfehlt', 'keine Wirkung', 'stabilisiert', 'nicht nötig'):
            parts.append(f"{r['name']}: {r['note']}")
        else:
            text = f"{r['name']} {r.get('damage', 0)} Schaden"
            if r.get('saved'):
                text += ' (gerettet)'
            if r.get('note'):
                text += f" ({r['note']})"
            parts.append(text)
    return f"{name}: " + ('; '.join(parts) if parts else 'niemand getroffen') + '.'
