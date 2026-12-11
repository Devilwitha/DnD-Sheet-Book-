"""Zustände nach SRD 5.1 (Vergiftet, Liegend, Gelähmt …) und Erschöpfung.

Gespeichert wird je Figur eine Liste ``conditions`` aus Einträgen ``{'key': 'poisoned', 'rounds': 3}``
(rounds 0 = bis die Spielleitung den Zustand entfernt) und ``{'key': 'exhaustion', 'level': 2}``.
Zustände aus Zaubern tragen zusätzlich ``'spell'`` und, wenn das Ziel am Ende jedes eigenen Zugs einen neuen
Rettungswurf hat, ``'save'`` (Attribut) und ``'dc'``. Dazu optional ``'harm'``/``'harm_type'`` (Schaden bei
misslungenem neuem Rettungswurf, Phantastischer Mörder), ``'need'`` (so viele Erfolge beenden den Zauber), ``'wins'``,
``'fails'`` und ``'worse'`` (Zustand nach ``need`` Fehlschlägen, Fleisch zu Stein: Versteinert).
Die Regeln wirken auf Angriffe (Vorteil/Nachteil, kritische Treffer), Bewegung, Rettungswürfe und darauf,
ob eine Figur in ihrem Zug handeln kann.
"""

import re

NORMAL, ADVANTAGE, DISADVANTAGE = 'normal', 'advantage', 'disadvantage'

# key: (Name, Kurzregel). Reihenfolge = Anzeige im Auswahlfenster.
CONDITIONS = {
    'blinded': ('Blind', 'Sieht nichts. Angriffe gegen die Figur haben Vorteil, ihre eigenen Nachteil.'),
    'charmed': ('Bezaubert', 'Greift den Bezauberer nicht an. Der Bezauberer hat bei sozialen Würfen Vorteil.'),
    'deafened': ('Taub', 'Hört nichts.'),
    'frightened': ('Verängstigt', 'Nachteil bei Angriffen und Attributswürfen, solange die Quelle der Angst zu sehen ist. '
                                  'Bewegt sich nicht freiwillig auf sie zu.'),
    'grappled': ('Gepackt', 'Bewegungsrate 0.'),
    'incapacitated': ('Kampfunfähig', 'Kann weder Aktionen noch Reaktionen ausführen.'),
    'invisible': ('Unsichtbar', 'Eigene Angriffe haben Vorteil, Angriffe gegen die Figur Nachteil.'),
    'hidden': ('Versteckt', 'Unbemerkt: Eigene Angriffe haben Vorteil, Angriffe gegen die Figur Nachteil. Endet beim '
                            'Angreifen, Zaubern oder wenn ein Gegner die Figur ohne Deckung deutlich sieht.'),
    'paralyzed': ('Gelähmt', 'Kampfunfähig und bewegungslos. Angriffe gegen die Figur haben Vorteil, Treffer aus '
                             'bis zu 1,5 m sind kritisch. Rettungswürfe auf Stärke und Geschicklichkeit misslingen.'),
    'petrified': ('Versteinert', 'Kampfunfähig und bewegungslos. Angriffe gegen die Figur haben Vorteil. '
                                 'Rettungswürfe auf Stärke und Geschicklichkeit misslingen.'),
    'poisoned': ('Vergiftet', 'Nachteil bei Angriffen und Attributswürfen.'),
    'prone': ('Liegend', 'Eigene Angriffe haben Nachteil. Angriffe aus 1,5 m haben Vorteil, aus größerer Entfernung '
                         'Nachteil. Aufstehen kostet die halbe Bewegung.'),
    'restrained': ('Festgesetzt', 'Bewegungsrate 0. Eigene Angriffe haben Nachteil, Angriffe gegen die Figur Vorteil. '
                                  'Nachteil bei Rettungswürfen auf Geschicklichkeit.'),
    'slowed': ('Verlangsamt', 'Halbe Bewegung, −2 auf RK und Geschicklichkeits-Rettungswürfe, keine Reaktionen. '
                              'Nur ein Angriff pro Zug und Aktion oder Bonusaktion, nicht beides.'),
    'stunned': ('Betäubt', 'Kampfunfähig und bewegungslos. Angriffe gegen die Figur haben Vorteil. '
                           'Rettungswürfe auf Stärke und Geschicklichkeit misslingen.'),
    'unconscious': ('Bewusstlos', 'Kampfunfähig, liegend und bemerkt nichts. Angriffe gegen die Figur haben Vorteil, '
                                  'Treffer aus bis zu 1,5 m sind kritisch.'),
    'outlined': ('Umrissen', 'Feenfeuer: leuchtet. Angriffe gegen die Figur haben Vorteil, Unsichtbarkeit hilft ihr nicht.'),
    'enfeebled': ('Entkräftet', 'Strahl der Entkräftung: Nahkampf-Waffenangriffe machen nur halben Schaden.'),
    'feebleminded': ('Schwachsinnig', 'Intelligenz und Charisma sind 1: kann keine Zauber wirken.'),
    'baned': ('Verderben', '−1W4 auf Angriffe und Rettungswürfe.'),
    'enlarged': ('Vergrößert', '+1W4 Schaden mit Waffen, Vorteil bei Stärke-Rettungswürfen.'),
    'reduced': ('Verkleinert', '−1W4 Schaden mit Waffen (mindestens 1), Nachteil bei Stärke-Rettungswürfen.'),
    'cursed': ('Verflucht', 'Fluch: wirkt so, wie der Zaubernde es gewählt hat.'),
    'calmed': ('Besänftigt', 'Gleichgültig: greift nicht an, bis es angegriffen wird oder Schaden erleidet.'),
    'confused': ('Verwirrt', 'Keine Reaktionen. Zu Beginn des Zugs ein W10: 1–6 keine Aktion und keine Bewegung, '
                             '7–8 greift eine zufällige Kreatur daneben an, 9–10 handelt normal.'),
    'banished': ('Verbannt', 'Auf einer anderen Ebene: kampfunfähig und nicht angreifbar. Kehrt zurück, wenn der '
                             'Zauber endet.'),
    'polymorphed': ('Verwandelt', 'In ein harmloses Tier mit 1 TP verwandelt: keine Angriffe, RK 10. Der erste '
                                  'Schaden beendet die Verwandlung, der Rest trifft die eigentliche Gestalt.'),
    'dominated': ('Beherrscht', 'Kämpft für den Zaubernden. Neuer Weisheitsrettungswurf bei jedem Schaden.'),
    'levitated': ('Schwebend', 'Schwebt in der Luft: kann sich nicht aus eigener Kraft bewegen.'),
    'enclosed': ('Eingeschlossen', 'In einer Kugel aus Kraft: nichts kommt hinein oder heraus, keine Bewegung.'),
    'venom': ('Vergiftung', 'Ein Gift wirkt weiter: neuer Konstitutionsrettungswurf am Ende jedes Zugs, ein Fehlschlag '
                            'kostet TP.'),
    'diseased': ('Krank', 'Eine Krankheit (was sie bewirkt, steht dabei). Kleine Wiederherstellung, Heilung oder '
                          'Handauflegen (5 TP) heilen sie.'),
    'mad': ('Wahnsinn', 'Wahnsinn (was er bewirkt, steht dabei). Kleine Wiederherstellung heilt kurz- und langzeitigen, '
                        'Mächtige Wiederherstellung jeden Wahnsinn.'),
    'caged': ('Gefangen', 'In einem Kraftkäfig: kann sich nicht hinausbewegen.'),
    'slimed': ('Grünschleim', 'Ätzender Schleim klebt an der Figur: 1W10 Säure zu Beginn jedes Zugs, bis ihn jemand '
                              'abkratzt (Benutzen, Aktion) oder Feuer, Kälte oder gleißendes Licht ihn trifft.'),
    # Optionale Regeln (core/optional_rules.py): Systemschock und Entwaffnen
    'shaken': ('Erschüttert', 'Systemschock: keine Reaktionen, Nachteil bei Angriffen und Attributswürfen.'),
    'reeling': ('Benommen', 'Systemschock: keine Reaktionen.'),
    'disarmed': ('Entwaffnet', 'Die Waffe liegt am Boden: Die Figur kämpft ohne sie, bis die Dauer abläuft.'),
}
# Zustände, deren Rettungswurf-SG ohne Wurf am Zugende gespeichert wird (Beherrschen: neuer Wurf bei Schaden)
HOLD_DC = ('dominated',)
# Gifte, Krankheiten und Wahnsinn (core/afflictions.py), Grünschleim (core/game_hazards.py): diese Zustände setzt
# nur die Regel, nicht der Zustandsdialog
AFFLICTIONS = ('venom', 'diseased', 'mad', 'slimed')
WITH_KEYS = ('paralyzed', 'unconscious', 'blinded', 'deafened', 'incapacitated', 'stunned', 'frightened')
DISEASE_KEYS = ('cackle', 'sewer', 'sight')
MADNESS_KINDS = ('short', 'long', 'indefinite')
BRIEF_MADNESS = 'mad_brief'  # Kleine Wiederherstellung: nur kurz- und langzeitiger Wahnsinn
MAX_HOURS = 240
ROUNDS_PER_HOUR = 600
HIDDEN = 'hidden'  # Verstecken: 'dc' = Wurf auf Heimlichkeit
EXHAUSTION = 'exhaustion'
EXHAUSTION_NAME = 'Erschöpfung'
EXHAUSTION_LEVELS = {
    1: 'Nachteil bei Attributswürfen',
    2: 'Bewegungsrate halbiert',
    3: 'Nachteil bei Angriffen und Rettungswürfen',
    4: 'Maximale TP halbiert',
    5: 'Bewegungsrate 0',
    6: 'Tod',
}
MAX_ROUNDS = 1000
MAX_ENTRIES = 20
SAVE_ABILITIES = ('Stärke', 'Geschicklichkeit', 'Konstitution', 'Intelligenz', 'Weisheit', 'Charisma')
# Fluch: Nachteil bei Rettungswürfen auf ein Attribut, Nachteil bei Angriffen gegen den Zaubernden, Zusatzschaden
# durch den Zaubernden oder Zögern (Weisheitsrettungswurf zu Zugbeginn, sonst verfällt die Aktion)
CURSES = SAVE_ABILITIES + ('Angriffe', 'Schaden', 'Zögern')
_HARM = re.compile(r'^\d{1,2}d\d{1,3}(\+\d{1,3})?$')

# Zustände, die weitere mit sich bringen
_IMPLIES = {'paralyzed': ('incapacitated',), 'petrified': ('incapacitated',), 'stunned': ('incapacitated',),
            'banished': ('incapacitated',),
            'unconscious': ('incapacitated', 'prone')}
_NO_MOVE = ('grappled', 'restrained', 'paralyzed', 'petrified', 'stunned', 'unconscious', 'levitated', 'enclosed',
            'caged')
_ATTACKER_DIS = ('blinded', 'frightened', 'poisoned', 'prone', 'restrained', 'shaken')
_CHECK_DIS = ('poisoned', 'shaken')  # Nachteil bei Attributswürfen
NO_REACTION = ('slowed', 'confused', 'shaken', 'reeling')
_TARGET_ADV = ('blinded', 'paralyzed', 'petrified', 'restrained', 'stunned', 'unconscious', 'outlined')
_AUTO_CRIT = ('paralyzed', 'unconscious')
_FAIL_STR_DEX = ('paralyzed', 'petrified', 'stunned', 'unconscious')


def name(key):
    if key == EXHAUSTION:
        return EXHAUSTION_NAME
    if key == BRIEF_MADNESS:
        return 'kurz- oder langzeitiger Wahnsinn'
    return CONDITIONS.get(key, (key, ''))[0]


def rule_text(key):
    return CONDITIONS.get(key, ('', ''))[1]


def normalize(value):
    """Liste aus Spielständen oder vom Netz prüfen: unbekannte Zustände fallen weg, Zahlen werden begrenzt."""
    out, seen = [], set()
    if not isinstance(value, (list, tuple)):
        return out
    for raw in value[:MAX_ENTRIES * 2]:
        if not isinstance(raw, dict):
            continue
        key = raw.get('key')
        if key in seen or (key not in CONDITIONS and key != EXHAUSTION):
            continue
        if key == EXHAUSTION:
            level = raw.get('level')
            if type(level) is int and 1 <= level <= 6:
                out.append({'key': EXHAUSTION, 'level': level})
                seen.add(key)
            continue
        rounds = raw.get('rounds', 0)
        rounds = rounds if type(rounds) is int and 0 <= rounds <= MAX_ROUNDS else 0
        entry = {'key': key, 'rounds': rounds}
        spell = raw.get('spell')
        if isinstance(spell, str) and 0 < len(spell) <= 60:
            entry['spell'] = spell
            dc = raw.get('dc')
            if raw.get('save') in SAVE_ABILITIES and type(dc) is int and 1 <= dc <= 30:
                entry.update(save=raw['save'], dc=dc)
            elif key in HOLD_DC and type(dc) is int and 1 <= dc <= 30:
                entry['dc'] = dc
            by = raw.get('by')
            if isinstance(by, str) and 0 < len(by) <= 120:
                entry['by'] = by  # Zaubernder: endet seine Konzentration, endet auch der Zustand
            if key == 'cursed' and raw.get('curse') in CURSES:
                entry['curse'] = raw['curse']
            if 'save' in entry:
                entry.update(_repeat_fields(raw))
        if key == HIDDEN:  # Wurf auf Heimlichkeit: so gut versteckt
            dc = raw.get('dc')
            if type(dc) is int and 1 <= dc <= 40:
                entry['dc'] = dc
        weapon = raw.get('weapon')
        if key == 'disarmed' and isinstance(weapon, str) and 0 < len(weapon) <= 60:
            entry['weapon'] = weapon  # Entwaffnen: diese Waffe liegt am Boden
        extra = _affliction_fields(key, raw)
        if extra is None:
            continue
        entry.update(extra)
        out.append(entry)
        seen.add(key)
    return out[:MAX_ENTRIES]


def _repeat_fields(raw):
    """Zusatzfelder eines Zauberzustands mit neuem Rettungswurf (geprüft)."""
    out = {}
    harm = raw.get('harm')
    if isinstance(harm, str) and _HARM.match(harm):
        out['harm'] = harm
        kind = raw.get('harm_type')
        if isinstance(kind, str) and 0 < len(kind) <= 20:
            out['harm_type'] = kind
    for field, low in (('need', 1), ('wins', 0), ('fails', 0)):
        value = raw.get(field)
        if type(value) is int and low <= value <= 7:
            out[field] = value
    if raw.get('worse') in CONDITIONS:
        out['worse'] = raw['worse']
    return out


def _affliction_fields(key, raw):
    """Zusatzfelder für Gifte, Krankheiten und Wahnsinn (geprüft); None = Eintrag ungültig."""
    out = {}
    if raw.get('with') in WITH_KEYS and raw.get('with') != key:
        out['with'] = raw['with']  # wirkt, solange dieser Zustand besteht (z. B. bewusstlos durch Drowgift)
        if raw.get('wakes') is True:
            out['wakes'] = True  # Schaden beendet es
    hours = raw.get('hours')
    if type(hours) is int and 1 <= hours <= MAX_HOURS:
        out['hours'] = hours
    poison = raw.get('poison')
    if isinstance(poison, str) and 0 < len(poison) <= 60:
        out['poison'] = poison
    daily = raw.get('daily')
    if type(daily) is int and 1 <= daily <= 7 and isinstance(raw.get('harm'), str) and _HARM.match(raw['harm']):
        out.update(daily=daily, harm=raw['harm'], harm_type='Gift')  # Rettungswurf nach jeder langen Rast
        dc = raw.get('dc')
        out['dc'] = dc if type(dc) is int and 1 <= dc <= 30 else 10
        wins = raw.get('wins')
        if type(wins) is int and 0 <= wins <= 7:
            out['wins'] = wins
    if key == 'diseased':
        if raw.get('disease') not in DISEASE_KEYS:
            return None
        out['disease'] = raw['disease']
        dc = raw.get('dc')
        out['dc'] = dc if type(dc) is int and 0 <= dc <= 30 else 10
        for field, top in (('stage', 5), ('count', 3)):
            value = raw.get(field)
            if type(value) is int and 0 <= value <= top:
                out[field] = value
    if key == 'mad':
        if raw.get('madness') not in MADNESS_KINDS:
            return None
        out['madness'] = raw['madness']
        effect = raw.get('effect')
        out['effect'] = effect if type(effect) is int and 0 <= effect <= 11 else 0
    return out


def put(figure, entry):
    """Einen Eintrag setzen (ersetzt einen gleichen Zustand)."""
    figure.conditions = normalize([e for e in entries(figure) if e['key'] != entry['key']] + [entry])


def entries(figure):
    return normalize(getattr(figure, 'conditions', None) or [])


def _is_hero(figure):
    return hasattr(figure, 'hit_points') and hasattr(figure, 'death_saves')


def active_keys(figure):
    """Alle wirksamen Zustände inklusive mitgebrachter (Gelähmt → Kampfunfähig) und Bewusstlos bei 0 TP."""
    stored = entries(figure)
    keys = {e['key'] for e in stored if e['key'] != EXHAUSTION}
    keys.update(e['with'] for e in stored if e.get('with'))  # bewusstlos durch Gift, gelähmt im Wahnsinn …
    if _is_hero(figure) and int(getattr(figure, 'hit_points', 1) or 0) <= 0:
        keys.add('unconscious')
    for key in list(keys):
        keys.update(_IMPLIES.get(key, ()))
    return keys


def has(figure, key):
    return key in active_keys(figure)


def exhaustion(figure):
    return next((e['level'] for e in entries(figure) if e['key'] == EXHAUSTION), 0)


def add(figure, key, rounds=0):
    """Zustand setzen oder seine Dauer erneuern."""
    if key not in CONDITIONS:
        raise ValueError('Unbekannter Zustand.')
    if type(rounds) is not int or not 0 <= rounds <= MAX_ROUNDS:
        raise ValueError(f'Dauer bitte von 0 bis {MAX_ROUNDS} Runden.')
    current = [e for e in entries(figure) if e['key'] != key]
    current.append({'key': key, 'rounds': rounds})
    figure.conditions = normalize(current)


def hide(figure, total):
    """Versteckt mit dem Wurf auf Heimlichkeit ``total``."""
    current = [e for e in entries(figure) if e['key'] != HIDDEN]
    figure.conditions = normalize(current + [{'key': HIDDEN, 'rounds': 0, 'dc': int(total)}])


def stealth_of(figure):
    """Wurf auf Heimlichkeit einer versteckten Figur, sonst None."""
    entry = next((e for e in entries(figure) if e['key'] == HIDDEN), None)
    return None if entry is None else int(entry.get('dc', 10))


def add_from_spell(figure, key, rounds, spell, save=None, dc=None, by=None, **extra):
    """Zustand aus einem Zauber; mit save und dc würfelt das Ziel am Ende jedes eigenen Zugs neu.
    extra: harm, harm_type, need, worse (siehe Modulbeschreibung)."""
    add(figure, key, rounds)
    entry = {'key': key, 'rounds': rounds, 'spell': spell}
    if save is not None:
        entry.update(save=save, dc=dc)
        entry.update({k: v for k, v in extra.items() if k in ('harm', 'harm_type', 'need', 'worse') and v})
    if extra.get('curse'):  # Fluch: gewählte Wirkung
        entry['curse'] = extra['curse']
    if save is None and key in HOLD_DC and extra.get('hold_dc'):  # Beherrschen: SG für den Wurf bei Schaden
        entry['dc'] = extra['hold_dc']
    if by:
        entry['by'] = by
    figure.conditions = normalize([e for e in entries(figure) if e['key'] != key] + [entry])


def repeat_saves(figure):
    """{Zauber: (Attribut, SG)} für Zustände, die am Zugende einen neuen Rettungswurf erlauben."""
    out = {}
    for e in entries(figure):
        if e.get('save'):
            out.setdefault(e['spell'], (e['save'], e['dc']))
    return out


def record_save(figure, spell, success):
    """Neuer Rettungswurf gegen einen Zauberzustand am Zugende. Liefert (Ergebnis, Namen, Schaden):
    'ended' (Zauber endet, Namen der Zustände), 'worse' (nach zu vielen Fehlschlägen: neuer Zustand ohne
    Rettungswurf), 'held' (wirkt weiter). Schaden: (Würfel, Art) bei Fehlschlag, wenn der Zauber das vorsieht."""
    found = [e for e in entries(figure) if e.get('spell') == spell and e.get('save')]
    if not found:
        return 'ended', [], None
    head = found[0]
    harm = (head['harm'], head.get('harm_type', '')) if head.get('harm') and not success else None
    need = head.get('need', 1)
    field = 'wins' if success else 'fails'
    count = head.get(field, 0) + 1
    if success and count >= need:
        return 'ended', end_spell(figure, spell), None
    if not success and head.get('worse') and count >= need:
        ended = end_spell(figure, spell)
        add_from_spell(figure, head['worse'], 0, spell, by=head.get('by'))  # endet mit der Konzentration
        return 'worse', ended + [name(head['worse'])], harm
    figure.conditions = [dict(e, **{field: count}) if e in found else e for e in entries(figure)]
    return 'held', [], harm


def end_spell(figure, spell):
    """Alle Zustände eines Zaubers mit Rettungswurf beenden; liefert ihre Namen."""
    ended = [name(e['key']) for e in entries(figure) if e.get('spell') == spell and e.get('save')]
    figure.conditions = [e for e in entries(figure) if not (e.get('spell') == spell and e.get('save'))]
    return ended


SLEEP_SPELL = 'Schlaf'
SLEEP_SPELLS = (SLEEP_SPELL, 'Augenbiss')  # magischer Schlaf, den Schaden beendet


def wake(figure):
    """Magischer Schlaf endet (z. B. durch Schaden), ebenso Bewusstlosigkeit durch Gift und die Lähmung im Wahnsinn;
    die Figur bleibt liegen. True, wenn sie geschlafen hat."""
    kept, woke = [], False
    for e in entries(figure):
        if e['key'] == 'unconscious' and e.get('spell') in SLEEP_SPELLS:
            woke = True
            continue
        if e.get('wakes') and e.get('with'):
            woke = True
            if e['key'] == 'mad':
                continue  # Schaden beendet diesen Wahnsinn
            e = {k: v for k, v in e.items() if k not in ('with', 'wakes')}  # vergiftet bleibt sie
        kept.append(e)
    if woke:
        figure.conditions = kept
    return woke


def end_concentration(figure, spell, caster):
    """Zustände, die ``caster`` mit ``spell`` verursacht hat, enden (Konzentration verloren). Liefert die Namen."""
    hit = [e for e in entries(figure) if e.get('spell') == spell and e.get('by') == caster]
    if hit:
        figure.conditions = [e for e in entries(figure) if e not in hit]
    return [name(e['key']) for e in hit]


def remove(figure, key):
    before = entries(figure)
    figure.conditions = [e for e in before if e['key'] != key]
    return len(figure.conditions) != len(before)


def set_exhaustion(figure, level):
    """Erschöpfung setzen; ab Stufe 4 sinken zu hohe TP auf die halbierten maximalen TP."""
    if type(level) is not int or not 0 <= level <= 6:
        raise ValueError('Erschöpfung hat die Stufen 0 bis 6.')
    current = [e for e in entries(figure) if e['key'] != EXHAUSTION]
    if level:
        current.append({'key': EXHAUSTION, 'level': level})
    figure.conditions = normalize(current)
    cap_hit_points(figure)


def full_max_hp(figure):
    """Maximale TP ohne Erschöpfung (Held: max_hit_points, Gegner: max_hp), mit Beistand (+5 je Wirkung 'max_hp')."""
    if hasattr(figure, 'max_hit_points'):
        top = figure.max_hit_points
    else:
        top = getattr(figure, 'max_hp', getattr(figure, 'hp', 0))
    try:
        top = max(0, int(top or 0))
    except (TypeError, ValueError):
        return 0
    extra = [e.get('max_hp') for e in getattr(figure, 'active_effects', None) or [] if isinstance(e, dict)]
    return top + sum(x for x in extra if type(x) is int and x > 0) if top else 0


def max_hp(figure):
    """Maximale TP, die gerade gelten: ab Erschöpfung 4 halbiert (abgerundet, mindestens 1)."""
    top = full_max_hp(figure)
    if top and exhaustion(figure) >= 4:
        return max(1, top // 2)
    return top


def max_hp_label(figure):
    """Maximale TP zur Anzeige: '24', bei Erschöpfung ab Stufe 4 '12 (halbiert)'."""
    top = max_hp(figure)
    return f'{top} (halbiert)' if top != full_max_hp(figure) else str(top)


def cap_hit_points(figure):
    """Aktuelle TP auf max_hp() begrenzen (nach Erschöpfung 4)."""
    attr = 'hit_points' if hasattr(figure, 'hit_points') else 'hp'
    current = getattr(figure, attr, None)
    top = max_hp(figure)
    if type(current) is int and top and current > top:
        setattr(figure, attr, top)


def can_act(figure):
    return 'incapacitated' not in active_keys(figure) and exhaustion(figure) < 6


def speed_factor(figure):
    """1, 0.5, 0.25 oder 0: Faktor auf die Bewegung dieses Zuges (ohne Aufstehen aus dem Liegen).
    Erschöpfung ab Stufe 2 und Verlangsamt halbieren jeweils."""
    keys = active_keys(figure)
    level = exhaustion(figure)
    if keys & set(_NO_MOVE) or level >= 5:
        return 0
    factor = 0.5 if level >= 2 else 1
    return factor * 0.5 if 'slowed' in keys else factor


SLOWED_PENALTY = 2  # Verlangsamen: −2 auf RK und Geschicklichkeits-Rettungswürfe


def ac_penalty(figure):
    return SLOWED_PENALTY if 'slowed' in active_keys(figure) else 0


def save_penalty(figure, ability):
    return SLOWED_PENALTY if ability == 'Geschicklichkeit' and 'slowed' in active_keys(figure) else 0


def _marker(figure, key):
    """Wirkung auf Zeit (active_effects, siehe core/class_features.py) mit dieser Markierung?"""
    return any(isinstance(e, dict) and e.get('feature') == key for e in getattr(figure, 'active_effects', None) or [])


def curse_of(figure):
    """Fluch: (gewählte Wirkung, Zaubernder) oder None."""
    entry = next((e for e in entries(figure) if e['key'] == 'cursed'), None)
    return (entry.get('curse', ''), entry.get('by', '')) if entry else None


def fear_source(figure):
    """Name der Quelle der Angst (wer „Verängstigt“ verursacht hat) oder None, wenn unbekannt."""
    entry = next((e for e in entries(figure) if e['key'] == 'frightened'), None)
    return entry.get('by') if entry else None


def fear_in_sight(figure, sees=None):
    """Wirkt „Verängstigt“ gerade? Nur solange die Quelle zu sehen ist.

    sees(Name) -> bool prüft die Sichtlinie auf der Karte. Ohne Karte (sees None) oder ohne bekannte Quelle
    (z. B. von der Spielleitung gesetzt) gilt der Zustand immer."""
    if 'frightened' not in active_keys(figure):
        return False
    source = fear_source(figure)
    return not source or sees is None or bool(sees(source))


def attack_mode(attacker, target, distance=None, sees=None):
    """Vorteil/Nachteil eines Angriffs durch Zustände. Liefert (Vorteilsgründe, Nachteilsgründe).

    distance in Feldern; None = unbekannt (ohne Karte), dann zählt „Liegend“ beim Ziel nicht.
    sees(Name) -> bool: Sichtlinie des Angreifers zu einer Figur (für „Verängstigt“)."""
    adv, dis = [], []
    own, theirs = active_keys(attacker), active_keys(target)
    for key in _ATTACKER_DIS:
        if key in own:
            if key == 'frightened' and not fear_in_sight(attacker, sees):
                continue  # Quelle der Angst außer Sicht
            dis.append(f'{name(key)} ({attacker.name})')
    if exhaustion(attacker) >= 3:
        dis.append(f'{EXHAUSTION_NAME} {exhaustion(attacker)} ({attacker.name})')
    from core.light import sees_invisible
    if 'invisible' in own and not sees_invisible(target, distance):
        adv.append(f'Unsichtbar ({attacker.name})')
    for key in _TARGET_ADV:
        if key in theirs:
            adv.append(f'{name(key)} ({target.name})')
    if 'invisible' in theirs and 'outlined' not in theirs and not sees_invisible(attacker, distance):
        dis.append(f'Unsichtbar ({target.name})')  # Feenfeuer, Blindsicht und wahre Sicht verraten Unsichtbare
    if HIDDEN in own:
        adv.append(f'Versteckt ({attacker.name})')
    if HIDDEN in theirs:
        dis.append(f'Versteckt ({target.name})')
    if _marker(target, 'blur'):
        dis.append(f'Verschwimmen ({target.name})')
    if _marker(attacker, 'foresight'):
        adv.append(f'Voraussicht ({attacker.name})')
    if _marker(target, 'foresight'):
        dis.append(f'Voraussicht ({target.name})')
    if _marker(target, 'holy_aura'):
        dis.append(f'Heilige Aura ({target.name})')
    curse = curse_of(attacker)
    if curse and curse[0] == 'Angriffe' and curse[1] == target.name:
        dis.append(f'Fluch ({attacker.name})')
    if _marker(target, 'prot_evil'):
        from core.class_features import PROT_EVIL_TYPES
        from core.combat import creature_type
        if creature_type(attacker) in PROT_EVIL_TYPES:
            dis.append(f'Schutz vor Bösem und Gutem ({target.name})')
    if _marker(target, 'dispel_evil'):
        from core.class_features import DISPEL_EVIL_TYPES
        from core.combat import creature_type
        if creature_type(attacker) in DISPEL_EVIL_TYPES:
            dis.append(f'Böses und Gutes bannen ({target.name})')
    from core import afflictions
    if afflictions.madness_flag(attacker) == 'tremor':
        dis.append(f'Zittern im Wahnsinn ({attacker.name})')
    if 'prone' in theirs and 'unconscious' not in theirs and distance is not None:  # Bewusstlos: Vorteil (oben)
        (adv if distance <= 1 else dis).append(f'Liegend ({target.name})')
    return adv, dis


def check_disadvantage(figure):
    """Gründe für Nachteil bei Attributswürfen (Vergiftet, Erschüttert, Erschöpfung ab Stufe 1)."""
    keys = active_keys(figure)
    out = [name(key) for key in _CHECK_DIS if key in keys]
    if exhaustion(figure) >= 1:
        out.append(f'{EXHAUSTION_NAME} {exhaustion(figure)}')
    return out


def disarmed_weapons(figure):
    """Namen der Waffen, die der Figur gerade aus der Hand geschlagen sind."""
    return {e['weapon'] for e in entries(figure) if e['key'] == 'disarmed' and e.get('weapon')}


def combine(adv, dis):
    """Vorteil und Nachteil heben sich auf (egal wie viele Gründe)."""
    if adv and not dis:
        return ADVANTAGE
    if dis and not adv:
        return DISADVANTAGE
    return NORMAL


def auto_critical(target, distance):
    """Treffer aus bis zu 1,5 m gegen Gelähmte oder Bewusstlose sind kritisch (nur mit bekannter Entfernung)."""
    return distance is not None and distance <= 1 and bool(active_keys(target) & set(_AUTO_CRIT))


def save_effect(figure, ability):
    """'fail' (misslingt automatisch), 'disadvantage' oder None für einen Rettungswurf."""
    keys = active_keys(figure)
    if ability in ('Stärke', 'Geschicklichkeit') and keys & set(_FAIL_STR_DEX):
        return 'fail'
    if (ability == 'Geschicklichkeit' and 'restrained' in keys) or exhaustion(figure) >= 3:
        return 'disadvantage'
    if ability == 'Stärke' and 'reduced' in keys:  # Verkleinert
        return 'disadvantage'
    if ability in ('Stärke', 'Geschicklichkeit'):
        from core import afflictions
        if afflictions.madness_flag(figure) == 'tremor':  # Zittern im Wahnsinn
            return 'disadvantage'
    curse = curse_of(figure)
    if curse and curse[0] == ability:  # Fluch auf dieses Attribut
        return 'disadvantage'
    return None


def end_of_turn(figure):
    """Zustände mit Dauer zählen am Ende des eigenen Zugs eine Runde herunter. Liefert die beendeten Namen."""
    kept, ended = [], []
    for e in entries(figure):
        if e['key'] != EXHAUSTION and e['rounds']:
            e = dict(e, rounds=e['rounds'] - 1)
            if e['rounds'] <= 0:
                ended.append(name(e['key']))
                continue
        kept.append(e)
    if kept != entries(figure):
        figure.conditions = kept
    return ended


def stand_up(figure):
    """Zu Beginn des Zugs steht eine liegende Figur auf, wenn sie sich bewegen kann (kostet die halbe Bewegung)."""
    keys = {e['key'] for e in entries(figure)}
    if 'prone' in keys and can_act(figure) and speed_factor(figure) > 0 and 'unconscious' not in active_keys(figure):
        remove(figure, 'prone')
        return True
    return False


def long_rest(figure):
    """Eine lange Rast senkt die Erschöpfung um eine Stufe (danach die TP mit max_hp() auffüllen), außer Gackerfieber
    oder Kanalpest halten sie. Wer lag (z. B. bewusstlos vom Reittier gefallen), steht in den acht Stunden auf.
    Acht Stunden vergehen: Gifte und andere Zustände mit Dauer laufen ab."""
    from core import afflictions
    level = exhaustion(figure)
    if level and not afflictions.holds_exhaustion(figure):
        set_exhaustion(figure, level - 1)
    remove(figure, 'prone')
    pass_hours(figure, 8)
    return level


def pass_hours(figure, hours):
    """Zeit vergeht außerhalb des Kampfs (Rast, Reise, Freizeit): Zustände mit Dauer in Runden oder Stunden laufen
    ab. Liefert die Namen der beendeten Zustände."""
    if hours <= 0:
        return []
    kept, ended = [], []
    for e in entries(figure):
        if e.get('hours'):
            left = e['hours'] - hours
            if left <= 0:
                ended.append(name(e['key']))
                continue
            e = dict(e, hours=left)
        elif e['key'] != EXHAUSTION and e.get('rounds'):
            if e['rounds'] <= hours * ROUNDS_PER_HOUR:
                ended.append(name(e['key']))
                continue
            e = dict(e, rounds=e['rounds'] - hours * ROUNDS_PER_HOUR)
        kept.append(e)
    if kept != entries(figure):
        figure.conditions = kept
    return ended


def rounds_text(rounds):
    """Dauer für die Anzeige: bis 10 Runden in Runden, darüber in Minuten oder Stunden (aufgerundet)."""
    rounds = int(rounds or 0)
    if rounds <= 10:
        return f"{rounds} {'Runde' if rounds == 1 else 'Runden'}"
    minutes = -(-rounds // 10)
    if minutes < 60:
        return f'{minutes} Minuten'
    hours = -(-minutes // 60)
    return f"{hours} {'Stunde' if hours == 1 else 'Stunden'}"


def _base_label(entry):
    """Name mit Einzelheiten: „Vergiftet + Bewusstlos“, „Krank: Kanalpest“, „Wahnsinn (kurzzeitig)“."""
    key = entry['key']
    if key == 'diseased':
        from core import afflictions
        text = f"Krank: {afflictions.DISEASES[entry['disease']]['name']}"
        stage = entry.get('stage', 0)
        if not stage:
            return text + ' (noch ohne Anzeichen)'
        if entry['disease'] == 'sight':
            return text + (' (blind)' if stage >= afflictions.SIGHT_BLIND else f' (−{stage})')
        return text
    if key == 'mad':
        from core import afflictions
        return f"Wahnsinn ({afflictions.MADNESS_NAMES[entry['madness']]})" + \
            (f" + {name(entry['with'])}" if entry.get('with') else '')
    if key == 'venom':
        return f"Vergiftung: {entry.get('poison') or entry.get('spell') or 'Gift'}"
    text = name(key)
    if entry.get('with'):
        text += f" + {name(entry['with'])}"
    return text


def entry_label(entry, with_rounds=True):
    if entry['key'] == EXHAUSTION:
        return f"{EXHAUSTION_NAME} {entry['level']}"
    rounds, hours = entry.get('rounds', 0), entry.get('hours', 0)
    text = _base_label(entry)
    if with_rounds and hours:
        return f"{text} ({hours} {'Stunde' if hours == 1 else 'Stunden'})"
    if with_rounds and rounds:
        return f"{text} ({rounds_text(rounds)})"
    return text


def entry_rule(entry):
    """Regeltext eines Eintrags; bei Gift, Krankheit und Wahnsinn die genaue Wirkung."""
    key = entry['key']
    from core import afflictions
    if key == 'diseased':
        return afflictions.DISEASES[entry['disease']]['text']
    if key == 'mad':
        return afflictions.madness_text(entry)
    poison = entry.get('poison')
    if poison in afflictions.POISONS:
        return f"{poison}: {afflictions.POISONS[poison]['text']}"
    return rule_text(key)


def labels(figure, with_rounds=True):
    """Kurze Anzeige, z. B. ['Vergiftet (3 Runden)', 'Erschöpfung 2', 'Bewusstlos']."""
    stored = entries(figure)
    out = [entry_label(e, with_rounds) for e in stored]
    if _is_hero(figure) and int(getattr(figure, 'hit_points', 1) or 0) <= 0 and \
            not any(e['key'] == 'unconscious' for e in stored):
        out.append(name('unconscious'))
    return out


def apply_selection(old, selected, rounds=0, exhaustion_level=0):
    """Neue Liste aus der Auswahl im Dialog: bestehende Zustände behalten ihre Dauer, neue bekommen ``rounds``.
    Gift, Krankheit und Wahnsinn lassen sich hier nur beenden, nicht neu setzen."""
    keep = {e['key']: e for e in normalize(old)}
    out = [keep.get(key) or {'key': key, 'rounds': rounds} for key in CONDITIONS
           if key in selected and (key in keep or key not in AFFLICTIONS)]
    if exhaustion_level:
        out.append({'key': EXHAUSTION, 'level': exhaustion_level})
    return normalize(out)
