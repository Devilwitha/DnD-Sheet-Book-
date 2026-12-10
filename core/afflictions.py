"""Gifte, Krankheiten und Wahnsinn nach SRD 5.1 (Spielleiterkapitel „Gifte“, „Krankheiten“, „Wahnsinn“). Ohne Kivy.

Gifte      Verletzung und Kontakt: als Aktion auf die geführte Waffe auftragen, es wirkt 1 Minute lang beim nächsten
           Treffer (Fernkampfwaffen: bei den nächsten drei Geschossen). Einatmen: als Aktion auf ein Feld daneben
           freisetzen (Würfel von 1,5 m). Verschlucken: die Spielleitung verabreicht es mit Speise oder Trank.
           Rettungswurf ist immer Konstitution; Zwerge, Schutz vor Gift u. Ä. geben Vorteil (gegen „Vergiftet“).
Krankheiten Gackerfieber, Kanalpest und Augenfäule mit Ansteckung (Rettungswurf), Inkubation und Verlauf am Ende jeder
           langen Rast. Kleine Wiederherstellung, Heilung und Handauflegen (5 TP) heilen eine Krankheit.
Wahnsinn   kurzzeitig (1W10 Minuten), langzeitig (1W10 × 10 Stunden) oder unbefristet; die Wirkung kommt aus einer
           W100-Tabelle. Kleine Wiederherstellung heilt kurz- und langzeitigen, Mächtige Wiederherstellung jeden.

Die Wirkungen stehen als Zustände an der Figur (core/conditions.py): Vergiftet mit 'poison' und ggf. 'with' (Bewusstlos,
Gelähmt …, endet mit der Vergiftung), 'venom' für Gifte mit Schaden in jeder Runde, 'diseased' und 'mad'.
"""
import random

from core import combat, conditions

INJURY, CONTACT, INHALED, INGESTED = 'Verletzung', 'Kontakt', 'Einatmen', 'Verschlucken'
COAT_ROUNDS = 10  # aufgetragenes Gift trocknet nach 1 Minute
AMMO_HITS = 3     # Einfaches Gift: eine Waffe oder bis zu drei Geschosse

# Name: kind, dc, damage (bei Fehlschlag; half: halber Schaden bei Erfolg), poisoned (Zustand), rounds / hours / hours_dice,
# with (Zustand während der Vergiftung), wakes (Schaden weckt), worse_by (bei Fehlschlag um so viel: with),
# venom (Schaden in jeder Runde bis need Erfolge), daily (Schaden je Tag bis need Erfolge), cost (GM), en, text
POISONS = {
    'Einfaches Gift (Phiole)': {'kind': INJURY, 'dc': 10, 'damage': '1d4', 'cost': 100, 'en': 'Poison, basic (vial)',
                                'text': '1W4 Giftschaden.'},
    'Assassinenblut': {'kind': INGESTED, 'dc': 10, 'damage': '1d12', 'half': True, 'poisoned': True, 'hours': 24,
                       'cost': 150, 'en': "Assassin's blood",
                       'text': '1W12 Giftschaden und 24 Stunden vergiftet; bei Erfolg halber Schaden.'},
    'Brennender Othurrauch': {'kind': INHALED, 'dc': 13, 'damage': '3d6', 'venom': '1d6', 'need': 3, 'cost': 500,
                              'en': 'Burnt othur fumes',
                              'text': '3W6 Giftschaden; danach am Ende jedes Zugs ein neuer Rettungswurf, jeder '
                                      'Fehlschlag kostet 1W6, nach drei Erfolgen endet das Gift.'},
    'Kriecherschleim': {'kind': CONTACT, 'dc': 13, 'poisoned': True, 'rounds': 10, 'with': 'paralyzed', 'repeat': True,
                        'cost': 200, 'en': 'Crawler mucus',
                        'text': '1 Minute vergiftet und gelähmt; neuer Rettungswurf am Ende jedes Zugs.'},
    'Drowgift': {'kind': INJURY, 'dc': 13, 'poisoned': True, 'rounds': 600, 'worse_by': 5, 'with': 'unconscious',
                 'wakes': True, 'cost': 200, 'en': 'Drow poison',
                 'text': '1 Stunde vergiftet; wer um 5 oder mehr verfehlt, ist so lange bewusstlos (Schaden weckt).'},
    'Ätheressenz': {'kind': INHALED, 'dc': 15, 'poisoned': True, 'hours': 8, 'with': 'unconscious', 'wakes': True,
                    'cost': 300, 'en': 'Essence of ether',
                    'text': '8 Stunden vergiftet und bewusstlos (Schaden weckt).'},
    'Bosheit': {'kind': INHALED, 'dc': 15, 'poisoned': True, 'rounds': 600, 'with': 'blinded', 'cost': 250,
                'en': 'Malice', 'text': '1 Stunde vergiftet und blind.'},
    'Mitternachtstränen': {'kind': INGESTED, 'dc': 17, 'damage': '9d6', 'half': True, 'cost': 1500,
                           'en': 'Midnight tears',
                           'text': 'Wirkt erst um Mitternacht: 9W6 Giftschaden, bei Erfolg die Hälfte.'},
    'Taggitöl': {'kind': CONTACT, 'dc': 13, 'poisoned': True, 'hours': 24, 'with': 'unconscious', 'wakes': True,
                 'cost': 400, 'en': 'Oil of taggit', 'text': '24 Stunden vergiftet und bewusstlos (Schaden weckt).'},
    'Bleiche Tinktur': {'kind': INGESTED, 'dc': 16, 'damage': '1d6', 'poisoned': True, 'daily': '1d6', 'need': 7,
                        'cost': 250, 'en': 'Pale tincture',
                        'text': '1W6 Giftschaden und vergiftet; nach jeder langen Rast ein neuer Rettungswurf, jeder '
                                'Fehlschlag kostet 1W6, nach sieben Erfolgen endet das Gift.'},
    'Purpurwurmgift': {'kind': INJURY, 'dc': 19, 'damage': '12d6', 'half': True, 'cost': 2000,
                       'en': 'Purple worm poison', 'text': '12W6 Giftschaden, bei Erfolg die Hälfte.'},
    'Schlangengift': {'kind': INJURY, 'dc': 11, 'damage': '3d6', 'half': True, 'cost': 200, 'en': 'Serpent venom',
                      'text': '3W6 Giftschaden, bei Erfolg die Hälfte.'},
    'Torpor': {'kind': INGESTED, 'dc': 15, 'poisoned': True, 'hours_dice': '4d6', 'with': 'incapacitated', 'cost': 600,
               'en': 'Torpor', 'text': '4W6 Stunden vergiftet und kampfunfähig.'},
    'Wahrheitsserum': {'kind': INGESTED, 'dc': 11, 'poisoned': True, 'rounds': 600, 'cost': 150, 'en': 'Truth serum',
                       'text': '1 Stunde vergiftet; kann nicht wissentlich lügen.'},
    'Wyverngift': {'kind': INJURY, 'dc': 15, 'damage': '7d6', 'half': True, 'cost': 1200, 'en': 'Wyvern poison',
                   'text': '7W6 Giftschaden, bei Erfolg die Hälfte.'},
}
WEAPON_KINDS = (INJURY, CONTACT)

# -- Krankheiten --------------------------------------------------------------------------------------------------
DISEASES = {
    'cackle': {'name': 'Gackerfieber', 'dc': 13,
               'text': 'Fieber und Verwirrung: eine Stufe Erschöpfung, die bis zur Heilung bleibt. Bei Schaden '
                       'Konstitution gegen den SG, sonst 1W10 psychischer Schaden und 1 Minute kampfunfähig vor '
                       'Lachen. Nach jeder langen Rast: Gelingt der Wurf, sinkt der SG um 1W6 (bei 0 geheilt); nach '
                       'drei Fehlschlägen folgt unbefristeter Wahnsinn.'},
    'sewer': {'name': 'Kanalpest', 'dc': 11,
              'text': 'Nach 1W4 Tagen Erschöpfung und Krämpfe: eine Stufe Erschöpfung, Trefferwürfel heilen nur halb, '
                      'eine lange Rast heilt keine TP. Nach jeder langen Rast Konstitution gegen SG 11: Fehlschlag eine '
                      'Stufe Erschöpfung mehr, Erfolg eine weniger; sinkt sie auf 0, ist die Krankheit geheilt.'},
    'sight': {'name': 'Augenfäule', 'dc': 15,
              'text': 'Nach einem Tag verschwommene Sicht: −1 auf Angriffe und Attributswürfe, die Sicht brauchen, '
                      'nach jeder langen Rast 1 mehr. Bei −5 erblindet die Figur, bis Magie wie Kleine '
                      'Wiederherstellung oder Heilung sie heilt.'},
}
LAUGH = 'Gackerfieber'  # das Lachen: kampfunfähig mit neuem Rettungswurf am Zugende
SIGHT_BLIND = 5

# -- Wahnsinn -----------------------------------------------------------------------------------------------------
SHORT, LONG, INDEFINITE = 'short', 'long', 'indefinite'
MADNESS_NAMES = {SHORT: 'kurzzeitig', LONG: 'langzeitig', INDEFINITE: 'unbefristet'}
# (bis W100, Text, Zustand während des Wahnsinns, Merkmal)
MADNESS = {
    SHORT: (
        (20, 'Zieht sich in den eigenen Geist zurück und ist gelähmt; Schaden beendet den Wahnsinn.', 'paralyzed',
         'wakes'),
        (30, 'Schreit, lacht oder weint die ganze Zeit und ist kampfunfähig.', 'incapacitated', ''),
        (40, 'Ist verängstigt und flieht mit Aktion und Bewegung vor der Quelle der Angst.', 'frightened', ''),
        (50, 'Brabbelt nur noch: kann nicht normal sprechen und nicht zaubern.', None, 'mute'),
        (60, 'Greift mit seiner Aktion jede Runde die nächste Kreatur an.', None, ''),
        (70, 'Hat lebhafte Halluzinationen: Nachteil bei Attributswürfen.', None, ''),
        (75, 'Tut, was ihm jemand sagt, solange es nicht offensichtlich selbstzerstörerisch ist.', None, ''),
        (80, 'Hat den überwältigenden Drang, etwas Seltsames zu essen: Erde, Schleim oder Abfall.', None, ''),
        (90, 'Ist betäubt.', 'stunned', ''),
        (100, 'Fällt bewusstlos um.', 'unconscious', ''),
    ),
    LONG: (
        (10, 'Muss eine Tätigkeit immer wieder tun: Hände waschen, Dinge berühren, beten oder Münzen zählen.', None, ''),
        (20, 'Hat lebhafte Halluzinationen: Nachteil bei Attributswürfen.', None, ''),
        (30, 'Leidet unter Verfolgungswahn: Nachteil bei Weisheits- und Charismawürfen.', None, ''),
        (40, 'Empfindet heftigen Abscheu vor etwas (meist der Quelle des Wahnsinns) wie unter Antipathie.', None, ''),
        (45, 'Hat einen starken Wahn: glaubt, unter der Wirkung eines Tranks zu stehen, den die Spielleitung wählt.',
         None, ''),
        (55, 'Hängt an einem Glücksbringer (Person oder Gegenstand): Nachteil bei Angriffen, Attributs- und '
             'Rettungswürfen, wenn er mehr als 9 m entfernt ist.', None, ''),
        (65, 'Ist blind (25 %) oder taub (75 %).', 'senses', ''),
        (75, 'Hat unkontrollierbares Zittern: Nachteil bei Angriffen sowie Stärke- und Geschicklichkeitswürfen und '
             '-rettungswürfen.', None, 'tremor'),
        (85, 'Teilweise Gedächtnisverlust: weiß, wer er ist, erkennt aber niemanden und erinnert sich an nichts von '
             'vor dem Wahnsinn.', None, ''),
        (90, 'Bei Schaden Weisheit gegen SG 15, sonst 1 Minute verwirrt.', None, 'confuse'),
        (95, 'Kann nicht mehr sprechen und daher nicht zaubern.', None, 'mute'),
        (100, 'Fällt bewusstlos um; kein Rütteln und kein Schaden weckt ihn.', 'unconscious', ''),
    ),
    INDEFINITE: (
        (15, '„Betrunken bleibe ich bei Verstand.“', None, ''),
        (25, '„Ich behalte alles, was ich finde.“', None, ''),
        (30, '„Ich versuche, so zu werden wie jemand, den ich kenne: Kleidung, Gesten, Name.“', None, ''),
        (35, '„Ich muss übertreiben oder lügen, um für andere interessant zu sein.“', None, ''),
        (45, '„Nur mein Ziel zählt, alles andere ist mir gleich.“', None, ''),
        (50, '„Was um mich herum geschieht, ist mir egal.“', None, ''),
        (55, '„Ich hasse es, wie alle mich ständig beurteilen.“', None, ''),
        (70, '„Ich bin der Klügste, Weiseste, Stärkste, Schnellste und Schönste, den ich kenne.“', None, ''),
        (80, '„Mächtige Feinde jagen mich, ihre Spione sind überall.“', None, ''),
        (85, '„Ich traue nur einer Person, und nur ich kann diesen besonderen Freund sehen.“', None, ''),
        (95, '„Ich kann nichts ernst nehmen: je ernster die Lage, desto lustiger.“', None, ''),
        (100, '„Ich habe herausgefunden, dass ich gern töte.“', None, ''),
    ),
}
CONFUSE_DC = 15


def roll(dice, rng=random):
    return max(0, combat.roll(dice, rng))


def weapon_poison(name):
    return name in POISONS and POISONS[name]['kind'] in WEAPON_KINDS


def poison_text(name):
    info = POISONS[name]
    return f"{info['kind']}, Konstitution SG {info['dc']}: {info['text']}"


def _immune(figure, blocked):
    """Grund, warum „Vergiftet“ nicht wirkt (Immunität, Heldenmahl …), sonst ''."""
    if blocked:
        return blocked
    if 'poisoned' in (getattr(figure, 'condition_immune', None) or ()):
        return 'Immunität'
    if getattr(figure, 'hit_points', None) is not None:
        from core import items
        if 'Gift' in items.immunities(figure):
            return 'Immunität'
    return ''


def poison(figure, name, rng=random, blocked=''):
    """Ein Gift wirkt auf eine Figur: Rettungswurf, Zustände. Liefert (Text, Schaden): den Schaden (schon nach
    Resistenz und Immunität) zieht der Aufrufer ab, damit Tod und Aufwachen richtig laufen.
    blocked: Grund, warum die Figur nicht vergiftet werden kann (GameManager.condition_blocked)."""
    info = POISONS[name]
    dc = info['dc']
    save = combat.roll_save(figure, 'Konstitution', dc, rng, against=('poisoned',))
    roll_text = f"Rettungswurf {save['total']} gegen SG {dc}" + (f", {save['note']}" if save.get('note') else '')
    parts, damage = [], 0
    if info.get('damage') and (not save['success'] or info.get('half')):
        amount = roll(info['damage'], rng)
        if save['success']:
            amount //= 2
        damage, note = combat.adjust_damage(figure, amount, 'Gift')
        parts.append(f'{damage} Giftschaden' + (f' ({note})' if note else ''))
    if not save['success']:
        immune = _immune(figure, blocked)
        if info.get('poisoned') and immune:
            parts.append(f'wird nicht vergiftet ({immune})')
        elif info.get('poisoned'):
            entry = {'key': 'poisoned', 'rounds': info.get('rounds', 0), 'poison': name}
            if info.get('hours'):
                entry['hours'] = info['hours']
            if info.get('hours_dice'):
                entry['hours'] = max(1, roll(info['hours_dice'], rng))
            missed = dc - save['total']
            if info.get('with') and missed >= info.get('worse_by', 0):
                entry['with'] = info['with']
                if info.get('wakes'):
                    entry['wakes'] = True
            if info.get('repeat'):
                entry.update(spell=name, save='Konstitution', dc=dc)
            if info.get('daily'):
                entry.update(spell=name, daily=info['need'], harm=info['daily'], harm_type='Gift', dc=dc)
            conditions.put(figure, entry)
            parts.append(conditions.entry_label(entry))
        if info.get('venom') and not immune:
            conditions.put(figure, {'key': 'venom', 'rounds': 0, 'spell': name, 'poison': name, 'save': 'Konstitution',
                                    'dc': dc, 'harm': info['venom'], 'harm_type': 'Gift', 'need': info['need']})
            parts.append(f"weiterer Schaden, bis {info['need']} Rettungswürfe gelingen")
    effect = ', '.join(parts) if parts else 'keine Wirkung'
    return f"{figure.name}: {name} ({roll_text}) – {effect}.", damage


def daily_poison(figure, rng=random):
    """Nach einer langen Rast: Gifte mit täglichem Rettungswurf (Bleiche Tinktur). Liefert (Hinweise, Schaden)."""
    notes, damage = [], 0
    for entry in conditions.entries(figure):
        if not entry.get('daily'):
            continue
        save = combat.roll_save(figure, 'Konstitution', entry['dc'], rng, against=('poisoned',))
        roll_text = f"Rettungswurf {save['total']} gegen SG {entry['dc']}"
        if save['success']:
            wins = entry.get('wins', 0) + 1
            if wins >= entry['daily']:
                conditions.remove(figure, entry['key'])
                notes.append(f"{entry['poison']} endet ({roll_text})")
            else:
                conditions.put(figure, dict(entry, wins=wins))
                notes.append(f"{entry['poison']}: {wins} von {entry['daily']} Rettungswürfen ({roll_text})")
        else:
            amount, _note = combat.adjust_damage(figure, roll(entry['harm'], rng), 'Gift')
            damage += amount
            notes.append(f"{entry['poison']}: {amount} Giftschaden ({roll_text})")
    return notes, damage


# -- Krankheiten --------------------------------------------------------------------------------------------------
def disease_of(figure):
    return next((e for e in conditions.entries(figure) if e['key'] == 'diseased'), None)


def disease_problem(figure, key):
    """Grund, warum die Figur sich nicht anstecken kann, sonst ''."""
    if key not in DISEASES:
        return 'Unbekannte Krankheit.'
    if disease_of(figure):
        return f'{figure.name} ist schon krank.'
    kind = combat.creature_type(figure)
    if kind in ('undead', 'construct'):
        return f'{figure.name} kann nicht krank werden.'
    if key == 'cackle':
        if getattr(figure, 'race', '') == 'Gnom':
            return 'Gnome sind gegen Gackerfieber seltsamerweise immun.'
        if kind not in ('humanoid', ''):
            return 'Gackerfieber befällt nur Humanoide.'
    from core import items
    if getattr(figure, 'hit_points', None) is not None and items.has_flag(figure, 'disease_immune'):
        return f'{figure.name} ist immun gegen Krankheiten.'
    return ''


def infect(figure, key, rng=random, save=True):
    """Ansteckung: Konstitutionsrettungswurf (save=False: ohne Wurf). Liefert den Text."""
    problem = disease_problem(figure, key)
    if problem:
        return problem
    info = DISEASES[key]
    roll_text = ''
    if save:
        result = combat.roll_save(figure, 'Konstitution', info['dc'], rng)
        roll_text = f" (Rettungswurf {result['total']} gegen SG {info['dc']})"
        if result['success']:
            return f"{figure.name} steckt sich nicht mit {info['name']} an{roll_text}."
    entry = {'key': 'diseased', 'rounds': 0, 'disease': key, 'dc': info['dc'], 'stage': 0, 'count': 0}
    text = f"{figure.name} steckt sich mit {info['name']} an{roll_text}"
    if key == 'cackle':  # die Anzeichen kommen nach 1W4 Stunden: sofort
        entry['stage'] = 1
        conditions.put(figure, entry)
        conditions.set_exhaustion(figure, max(1, conditions.exhaustion(figure)))
        return text + ': Fieber, Erschöpfung 1.'
    conditions.put(figure, entry)
    return text + ': noch ohne Anzeichen (sie kommen nach der nächsten langen Rast).'


def holds_exhaustion(figure):
    """Gackerfieber und Kanalpest steuern die Erschöpfung selbst: die lange Rast senkt sie dann nicht."""
    entry = disease_of(figure)
    return bool(entry and entry.get('stage') and entry['disease'] in ('cackle', 'sewer'))


def blocks_rest_healing(figure):
    """Kanalpest: eine lange Rast heilt keine TP."""
    entry = disease_of(figure)
    return bool(entry and entry['disease'] == 'sewer' and entry.get('stage'))


def halves_hit_dice(figure):
    return blocks_rest_healing(figure)


def sight_penalty(figure):
    """Augenfäule: −1 bis −4 auf Angriffe (bei −5 blind)."""
    entry = disease_of(figure)
    if entry and entry['disease'] == 'sight' and 0 < entry.get('stage', 0) < SIGHT_BLIND:
        return entry['stage']
    return 0


def _cure_disease(figure):
    conditions.remove(figure, 'diseased')


def disease_after_rest(figure, rng=random):
    """Verlauf am Ende einer langen Rast. Liefert Hinweise für die Rastmeldung."""
    entry = disease_of(figure)
    if entry is None:
        return []
    key, info = entry['disease'], DISEASES[entry['disease']]
    name = info['name']
    if not entry.get('stage'):  # die Inkubation ist vorbei
        if key == 'sewer':
            conditions.set_exhaustion(figure, min(6, conditions.exhaustion(figure) + 1))
            conditions.put(figure, dict(entry, stage=1))
            return [f'{name} bricht aus: Erschöpfung {conditions.exhaustion(figure)}']
        conditions.put(figure, dict(entry, stage=1))
        return [f'{name} bricht aus: −1 auf Angriffe']
    result = combat.roll_save(figure, 'Konstitution', max(1, entry['dc']), rng)
    roll_text = f"Rettungswurf {result['total']} gegen SG {entry['dc']}"
    if key == 'sewer':
        level = conditions.exhaustion(figure)
        if result['success']:
            if level <= 1:
                conditions.set_exhaustion(figure, 0)
                _cure_disease(figure)
                return [f'{name} ist überstanden ({roll_text})']
            conditions.set_exhaustion(figure, level - 1)
            return [f'{name}: Erschöpfung sinkt auf {level - 1} ({roll_text})']
        conditions.set_exhaustion(figure, min(6, level + 1))
        if level + 1 >= 6:
            combat.kill(figure)
        return [f'{name}: Erschöpfung steigt auf {min(6, level + 1)} ({roll_text})']
    if key == 'cackle':
        if result['success']:
            dc = entry['dc'] - rng.randint(1, 6)
            if dc <= 0:
                _cure_disease(figure)
                return [f'{name} ist überstanden ({roll_text})']
            conditions.put(figure, dict(entry, dc=dc))
            return [f'{name}: der SG sinkt auf {dc} ({roll_text})']
        count = entry.get('count', 0) + 1
        conditions.put(figure, dict(entry, count=count))
        if count >= 3:
            _cure_disease(figure)
            text = madden(figure, INDEFINITE, rng)
            return [f'{name}: dritter Fehlschlag ({roll_text}), das Fieber endet im Wahnsinn – {text}']
        return [f'{name}: Fehlschlag {count} von 3 ({roll_text})']
    stage = min(SIGHT_BLIND, entry['stage'] + 1)  # Augenfäule wird schlimmer
    conditions.put(figure, dict(entry, stage=stage, **({'with': 'blinded'} if stage >= SIGHT_BLIND else {})))
    if stage >= SIGHT_BLIND:
        return [f'{name}: die Figur erblindet']
    return [f'{name}: jetzt −{stage} auf Angriffe']


def laughter(figure, rng=random):
    """Gackerfieber bei Schaden: Rettungswurf, sonst psychischer Schaden und Lachanfall. Liefert (Text, Schaden)
    oder ('', 0), wenn nichts geschieht."""
    entry = disease_of(figure)
    if not entry or entry['disease'] != 'cackle' or not entry.get('stage') or \
            any(e.get('spell') == LAUGH for e in conditions.entries(figure)):
        return '', 0
    dc = max(1, entry['dc'])
    result = combat.roll_save(figure, 'Konstitution', dc, rng)
    roll_text = f"Rettungswurf {result['total']} gegen SG {dc}"
    if result['success']:
        return f'{figure.name} unterdrückt das Gackerfieber ({roll_text}).', 0
    damage, _note = combat.adjust_damage(figure, rng.randint(1, 10), 'Psychisch')
    conditions.put(figure, {'key': 'incapacitated', 'rounds': 10, 'spell': LAUGH, 'save': 'Konstitution', 'dc': dc})
    return (f'{figure.name} bekommt einen Lachanfall ({roll_text}): {damage} psychischer Schaden, 1 Minute '
            'kampfunfähig.'), damage


# -- Wahnsinn -----------------------------------------------------------------------------------------------------
def madness_row(entry):
    """(Text, Zustand, Merkmal) eines Wahnsinns-Eintrags."""
    table = MADNESS[entry['madness']]
    index = min(max(0, entry.get('effect', 0)), len(table) - 1)
    _top, text, with_key, flag = table[index]
    return text, with_key, flag


def madness_flag(figure):
    entry = next((e for e in conditions.entries(figure) if e['key'] == 'mad'), None)
    return madness_row(entry)[2] if entry else ''


def madden(figure, kind, rng=random, die=None):
    """Wahnsinn auslösen: W100 auf der Tabelle. Liefert den Text."""
    if kind not in MADNESS:
        return 'Unbekannte Art von Wahnsinn.'
    die = rng.randint(1, 100) if die is None else die
    table = MADNESS[kind]
    index = next(i for i, row in enumerate(table) if die <= row[0])
    _top, text, with_key, flag = table[index]
    entry = {'key': 'mad', 'rounds': 0, 'madness': kind, 'effect': index}
    if kind == SHORT:
        entry['rounds'] = 10 * rng.randint(1, 10)
    elif kind == LONG:
        entry['hours'] = 10 * rng.randint(1, 10)
    if with_key == 'senses':
        with_key = 'blinded' if rng.randint(1, 4) == 1 else 'deafened'
        text = 'Ist blind.' if with_key == 'blinded' else 'Ist taub.'
    if with_key:
        entry['with'] = with_key
        if flag == 'wakes':
            entry['wakes'] = True
    conditions.put(figure, entry)  # langzeitig bewusstlos: kein Schaden weckt (ohne 'wakes')
    if entry.get('rounds'):
        duration = conditions.rounds_text(entry['rounds'])
    elif entry.get('hours'):
        duration = f"{entry['hours']} Stunden"
    else:
        duration = 'bis zur Heilung'
    return f'{figure.name} verfällt dem Wahnsinn ({MADNESS_NAMES[kind]}, W100: {die}, {duration}): {text}'


def madness_text(entry):
    text, with_key, _flag = madness_row(entry)
    if entry.get('with') in ('blinded', 'deafened') and with_key == 'senses':
        text = 'Ist blind.' if entry['with'] == 'blinded' else 'Ist taub.'
    return text
