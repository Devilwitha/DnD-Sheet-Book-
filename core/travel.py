"""Reisen nach SRD 5.1 (Abenteuer: Reisen, Nahrung und Wasser). Ohne Kivy.

Tempo         schnell 6 km je Stunde (−5 auf passive Wahrnehmung), normal 4,5 km, langsam 3 km (heimlich reisen
              möglich). Schwieriges Gelände halbiert die Strecke. Beritten: eine Stunde Galopp schafft doppelt so viel
              wie das schnelle Tempo.
Gewaltmarsch  Wer länger als 8 Stunden am Tag reist, würfelt am Ende jeder weiteren Stunde einen
              Konstitutionsrettungswurf gegen SG 10 + 1 je Stunde über 8, sonst eine Stufe Erschöpfung.
Nahrung       Jeder braucht am Tag eine Ration (0,5 kg). Ohne Essen hält man 3 + KON-Modifikator Tage durch (mindestens
              1), danach kostet jeder weitere Tag eine Stufe Erschöpfung. Ein Tag mit Essen setzt die Zählung zurück.
Wasser        Wer nur die halbe Menge trinkt, würfelt Konstitution gegen SG 15, sonst eine Stufe Erschöpfung; mit
              weniger gibt es die Stufe ohne Wurf. Ist man schon erschöpft, sind es zwei Stufen.
Futtersuche   Bei normalem oder langsamem Tempo sucht der beste Überlebenskünstler: Weisheit (Überleben) gegen den SG
              der Gegend (10 reichlich, 15 karg, 20 öde). Gelingt es, findet er 1W6 + WEI-Modifikator Rationen und
              ebenso viele Tagesmengen Wasser.
Nachtruhe     Wer höchstens 16 Stunden reist, macht nachts eine lange Rast. Sie senkt die Erschöpfung nur, wenn man an
              dem Tag gegessen und getrunken hat.
Klima         Klirrende Kälte: am Ende jeder Reisestunde Konstitution gegen SG 10, sonst eine Stufe Erschöpfung (warme
              Kleidung oder Resistenz gegen Kälte schützen). Gluthitze: Wer nicht genug Wasser hat, würfelt jede
              Stunde Konstitution gegen SG 5, +1 je weitere Stunde (Nachteil in mittelschwerer oder schwerer Rüstung,
              Resistenz gegen Feuer schützt). Große Höhe: Jede Reisestunde zählt für den Gewaltmarsch doppelt, außer
              die Gruppe hat sich eingewöhnt (30 Tage). Regeldaten in core/environment.py.
Unterwegs     Abseits von Straßen kann sich die Gruppe verirren; Umwegstunden bringen keine Strecke, zählen aber für den
              Gewaltmarsch. Wer navigiert, sucht nicht nach Futter. Je Tag und Nacht ein Begegnungswurf nach der
              Gefahrenstufe; Begegnungen und Gegnervorschläge sieht nur die Spielleitung (core/wandering.py).
"""
import copy
import random

from core import combat, conditions, environment, wandering
from core.rules import ability_modifier, skill_bonus

PACES = {'schnell': 6.0, 'normal': 4.5, 'langsam': 3.0}  # km je Stunde
PACE_NOTES = {'schnell': '−5 auf passive Wahrnehmung', 'normal': '', 'langsam': 'kann heimlich reisen'}
GALLOP = 12.0  # km in der Galoppstunde
MARCH_HOURS = 8
REST_HOURS = 16  # wer länger reist, kommt nicht zur langen Rast
WATER = ('genug', 'halb', 'keins')
FOOD = ('rationen', 'jagen', 'keins')
FORAGE_DC = {'reichlich': 10, 'karg': 15, 'öde': 20}
RATION = 'Rationen (1 Tag)'
MAX_DAYS, MAX_HOURS = 30, 24


def km_text(km):
    return f'{km:.1f}'.rstrip('0').rstrip('.').replace('.', ',') + ' km'


def day_distance(pace, hours, difficult=False, gallop=False):
    """Kilometer eines Reisetags."""
    speed = PACES[pace]
    km = speed * hours
    if gallop and hours > 0:
        km += GALLOP - speed  # eine der Stunden im Galopp
    return km / 2 if difficult else km


def can_forage(pace):
    return pace in ('normal', 'langsam')


def endurance(hero):
    """Tage ohne Essen ohne Folgen: 3 + KON-Modifikator, mindestens 1."""
    return max(1, 3 + ability_modifier(hero, 'Konstitution'))


def rations(hero):
    return sum(int(e.get('quantity', 1) or 0) for e in getattr(hero, 'inventory', None) or []
               if isinstance(e, dict) and RATION in (e.get('item'), e.get('name')))


def eat_ration(hero):
    """Eine Ration aus dem Inventar essen. Liefert False, wenn keine da ist."""
    for index, entry in enumerate(hero.inventory or []):
        if isinstance(entry, dict) and RATION in (entry.get('item'), entry.get('name')) and \
                int(entry.get('quantity', 1) or 0) > 0:
            left = int(entry.get('quantity', 1) or 0) - 1
            if left:
                entry['quantity'] = left
            else:
                hero.inventory.pop(index)
            return True
    return False


def tire(hero, levels, why, lines):
    """Erschöpfung erhöhen (höchstens Stufe 6) und begründen."""
    before = conditions.exhaustion(hero)
    after = min(6, before + levels)
    if after > before:
        conditions.set_exhaustion(hero, after)
        if after >= 6:  # Stufe 6 ist der Tod
            combat.kill(hero)
        lines.append(f'{hero.name}: {why} – Erschöpfung {after}' + (' (stirbt)' if after >= 6 else '') + '.')
    return after - before


def shielded(hero, damage_type):
    """Resistenz oder Immunität gegen die Schadensart (Kälte, Feuer)?"""
    resist, immune, _vulnerable = combat.defenses(hero)
    return damage_type in resist or damage_type in immune


def heavy_clad(hero):
    """Trägt der Held mittelschwere oder schwere Rüstung? (Nachteil gegen Gluthitze)"""
    from core import items
    _index, entry = items.equipped(hero, 'ruestung')
    return bool(entry) and (items.resolve(entry)['armor'] or {}).get('type') in ('mittel', 'schwer')


def weather_hours(hero, opts, water, rng, lines):
    """Kälte oder Hitze eines Reisetags: Rettungswürfe je Reisestunde, Erschöpfung bei Fehlschlägen."""
    climate, hours = opts['climate'], opts['hours']
    if climate == 'kalt':
        if opts['warm'] or shielded(hero, 'Kälte'):
            return
        for hour in range(1, hours + 1):
            if not able(hero):
                return
            save = combat.roll_save(hero, 'Konstitution', environment.COLD_DC, rng)
            if not save['success']:
                tire(hero, 1, f"klirrende Kälte, Stunde {hour} (Rettungswurf {save['total']} gegen SG "
                              f'{environment.COLD_DC})', lines)
    elif climate == 'heiss' and water != 'genug':
        if shielded(hero, 'Feuer'):
            return
        clad = heavy_clad(hero)
        for hour in range(1, hours + 1):
            if not able(hero):
                return
            dc = environment.heat_dc(hour)
            save = combat.roll_save(hero, 'Konstitution', dc, rng, disadvantage=clad)
            if not save['success']:
                tire(hero, 1, f"Gluthitze ohne genug Wasser, Stunde {hour} (Rettungswurf {save['total']} gegen SG {dc}"
                              + (', Nachteil durch Rüstung' if clad else '') + ')', lines)


def able(hero):
    return conditions.exhaustion(hero) < 6 and int(getattr(hero, 'hit_points', 0) or 0) > 0


def check_options(opts):
    """Eingaben prüfen; liefert (bereinigte Optionen, Fehlertext)."""
    pace = opts.get('pace', 'normal')
    hours, days = opts.get('hours', 8), opts.get('days', 1)
    if pace not in PACES:
        return None, 'Unbekanntes Tempo.'
    if type(hours) is not int or not 1 <= hours <= MAX_HOURS:
        return None, f'Bitte 1 bis {MAX_HOURS} Stunden am Tag.'
    if type(days) is not int or not 1 <= days <= MAX_DAYS:
        return None, f'Bitte 1 bis {MAX_DAYS} Tage.'
    water, food = opts.get('water', 'genug'), opts.get('food', 'rationen')
    if water not in WATER or food not in FOOD:
        return None, 'Unbekannte Angabe zu Nahrung oder Wasser.'
    land = opts.get('land', 'karg')
    if land not in FORAGE_DC:
        return None, 'Unbekannte Gegend.'
    climate, altitude = opts.get('climate', 'mild'), opts.get('altitude', 'normal')
    if climate not in environment.CLIMATES or altitude not in environment.ALTITUDES:
        return None, 'Unbekanntes Klima oder unbekannte Höhe.'
    region, danger = opts.get('region', 'strasse'), opts.get('danger', 'keine')
    if region not in wandering.REGIONS or danger not in wandering.DANGER:
        return None, 'Unbekannte Landschaft oder Gefahrenstufe.'
    return {'pace': pace, 'hours': hours, 'days': days, 'water': water, 'food': food, 'land': land,
            'difficult': bool(opts.get('difficult')), 'gallop': bool(opts.get('gallop')),
            'rest': opts.get('rest', True) is not False, 'climate': climate, 'altitude': altitude,
            'warm': bool(opts.get('warm')), 'region': region, 'guided': bool(opts.get('guided')),
            'danger': danger}, ''


def navigator(party):
    """Wer die Richtung hält: der beste Überlebenskünstler, der noch reisen kann."""
    able_ones = [h for h in party if able(h)]
    return max(able_ones, key=lambda h: (skill_bonus(h, 'Überleben'), h.name)) if able_ones else None


def plan_travel(heroes, opts, rng=random, secret=None):
    """Reise durchrechnen, ohne etwas zu übernehmen. Liefert (änderungen, zeilen, kilometer) mit
    änderungen = [(geänderte Kopie, Meldung)] oder (None, [Fehlertext], 0). Begegnungen landen nur in der
    Liste secret (für die Spielleitung), nicht in den Zeilen für alle."""
    opts, problem = check_options(opts)
    if problem:
        return None, [problem], 0
    party = [copy.deepcopy(h) for h in heroes]
    lines, total = [], 0.0
    pace, hours = opts['pace'], opts['hours']
    notes = [n for n in (PACE_NOTES[pace], 'schwieriges Gelände' if opts['difficult'] else '',
                         'mit Galopp' if opts['gallop'] else '', environment.CLIMATE_NOTES[opts['climate']],
                         'warm gekleidet' if opts['climate'] == 'kalt' and opts['warm'] else '',
                         {'hoch': 'große Höhe', 'gewohnt': 'große Höhe, eingewöhnt'}.get(opts['altitude'], ''),
                         '' if opts['region'] == 'strasse' else wandering.region_label(opts['region']),
                         'mit Karte oder Sternen' if opts['guided'] and wandering.nav_dc(opts['region']) else '')
             if n]
    secret = [] if secret is None else secret
    party_levels = [int(getattr(h, 'level', 1) or 1) for h in party]
    lines.append(f"Reise: {opts['days']} {'Tag' if opts['days'] == 1 else 'Tage'} zu {hours} Stunden, Tempo {pace}"
                 + (f" ({', '.join(notes)})" if notes else '') + '.')
    before = {h.name: conditions.exhaustion(h) for h in party}
    used = {h.name: 0 for h in party}
    for day in range(1, opts['days'] + 1):
        today = []
        guide = navigator(party) if wandering.nav_dc(opts['region']) else None
        lost, text = wandering.navigate(guide and guide.name, guide and skill_bonus(guide, 'Überleben'),
                                        opts['region'], pace, opts['guided'], rng)
        if text:
            today.append(text)
        walked = day_distance(pace, hours, opts['difficult'], opts['gallop'])
        km = day_distance(pace, hours - lost, opts['difficult'], opts['gallop']) if lost < hours else 0.0
        total += km
        for when in ('tagsüber', 'nachts'):
            due, die = wandering.encounter_due(opts['danger'], rng)
            if due:
                found = wandering.suggest(opts['region'], party_levels, rng)
                secret.append(f'Tag {day}, {when}: Begegnung (W20: {die})'
                              + (f" – {found['text']}" if found else '') + '.')
        thin = opts['altitude'] == 'hoch'  # große Höhe: jede Stunde zählt doppelt
        for hour in range(MARCH_HOURS + 1, environment.march_hours(hours, opts['altitude']) + 1):  # Gewaltmarsch
            dc = 10 + hour - MARCH_HOURS
            for hero in party:
                if not able(hero):
                    continue
                save = combat.roll_save(hero, 'Konstitution', dc, rng)
                if not save['success']:
                    tire(hero, 1, f"Gewaltmarsch{' in großer Höhe' if thin else ''}, Stunde {hour} "
                                  f"(Rettungswurf {save['total']} gegen SG {dc})", today)
        food_found = water_found = 0
        if opts['food'] == 'jagen':
            if can_forage(pace):
                foragers = [h for h in party if able(h) and h is not guide]
                if not foragers and guide is not None:
                    today.append(f'{guide.name} hält die Richtung und kann nicht nach Futter suchen.')
                if foragers:
                    best = max(foragers, key=lambda h: (skill_bonus(h, 'Überleben'), h.name))
                    dc = FORAGE_DC[opts['land']]
                    roll = rng.randint(1, 20) + skill_bonus(best, 'Überleben')
                    if roll >= dc:
                        food_found = water_found = max(0, rng.randint(1, 6) + ability_modifier(best, 'Weisheit'))
                        today.append(f'{best.name} findet Nahrung und Wasser für {food_found} '
                                     f"(Überleben {roll} gegen SG {dc}).")
                    else:
                        today.append(f'{best.name} findet nichts (Überleben {roll} gegen SG {dc}).')
            elif day == 1:
                today.append('Beim schnellen Tempo bleibt keine Zeit für die Futtersuche.')
        for hero in party:
            if not able(hero):
                continue
            ate = False
            if food_found > 0:
                food_found, ate = food_found - 1, True
            elif opts['food'] in ('rationen', 'jagen') and eat_ration(hero):
                used[hero.name] += 1
                ate = True
            fasting = 0 if ate else int(getattr(hero, 'fasting_days', 0) or 0) + 1
            hero.fasting_days = fasting
            if fasting > endurance(hero):
                tire(hero, 1, f'{fasting}. Tag ohne Essen', today)
            water = opts['water']
            if water_found > 0:
                water_found, water = water_found - 1, 'genug'
            levels = 2 if conditions.exhaustion(hero) else 1
            if water == 'halb':
                save = combat.roll_save(hero, 'Konstitution', 15, rng)
                if not save['success']:
                    tire(hero, levels, f"zu wenig Wasser (Rettungswurf {save['total']} gegen SG 15)", today)
            elif water == 'keins':
                tire(hero, levels, 'kein Wasser', today)
            weather_hours(hero, opts, water, rng, today)  # klirrende Kälte, Gluthitze
            resting = opts['rest'] and hours <= REST_HOURS and able(hero)
            conditions.pass_hours(hero, 16 if resting else 24)  # Gifte u. Ä. laufen ab (die Rast zählt 8 Stunden)
            if resting:
                level = conditions.exhaustion(hero)
                hero.long_rest()
                today += [f'{hero.name}: {note}.' for note in getattr(hero, 'last_rest_notes', None) or []]
                if not ate or water == 'keins':  # die Rast senkt die Erschöpfung nur mit Essen und Trinken
                    conditions.set_exhaustion(hero, max(level, conditions.exhaustion(hero)))
        lines.append(f'Tag {day}: {km_text(km)} vorwärts ({km_text(walked)} gelaufen).' if lost else
                     f'Tag {day}: {km_text(km)}.')
        lines.extend(f'  • {event}' for event in today)
    lines.append(f'Strecke insgesamt: {km_text(total)}.')
    changes = []
    for hero in party:
        parts = [f'reist {km_text(total)}']
        if used[hero.name]:
            parts.append(f"isst {used[hero.name]} {'Ration' if used[hero.name] == 1 else 'Rationen'} "
                         f'(übrig: {rations(hero)})')
        if hero.fasting_days:
            parts.append(f'{hero.fasting_days} {"Tag" if hero.fasting_days == 1 else "Tage"} ohne Essen')
        level = conditions.exhaustion(hero)
        if level != before[hero.name]:
            parts.append(f'Erschöpfung {before[hero.name]} → {level}')
        changes.append((hero, f"{hero.name} {', '.join(parts)}."))
    return changes, lines, total
