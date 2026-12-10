"""Zwischen den Abenteuern nach SRD 5.1: Lebensstil und Freizeitbeschäftigungen. Ohne Kivy.

Lebensstil   kostet jeden Tag: elend nichts, ärmlich 1 SM, arm 2 SM, bescheiden 1 GM, wohlhabend 2 GM, reich 4 GM,
             aristokratisch 10 GM.
Herstellen   Nichtmagische Gegenstände: Die Rohstoffe kosten die Hälfte des Marktpreises (beim Beginn bezahlt), jeder
             Tag bringt 5 GM Fortschritt. Wer herstellt, lebt bescheiden umsonst oder wohlhabend zum halben Preis. Man
             braucht die Übung im passenden Werkzeug (das prüft die Spielleitung).
Beruf        Wer seinen Beruf ausübt, lebt bescheiden umsonst; mit Übung in Auftreten auch wohlhabend.
Genesen      Ab 3 Tagen: Konstitutionsrettungswurf gegen SG 15. Gelingt er, endet eine Vergiftung.
Forschen     Kostet 1 GM je Tag (Bücher, Bestechung); was man herausfindet, entscheidet die Spielleitung.
Ausbilden    Eine neue Sprache oder ein Werkzeug: 250 Tage zu je 1 GM, auch über mehrere Freizeiten verteilt.
Jeder Tag in der Stadt ist zugleich eine lange Rast, man isst wieder (die Tage ohne Essen beginnen von vorn).

Der Fortschritt steht am Helden in ``projects``: {'craft': {'item', 'price', 'done'}, 'train': {'name', 'kind',
'days'}} (Beträge in Kupfer).
"""
import copy
import math
import random

from core import combat, conditions, items
from core.loot import COPPER_VALUE, CURRENCIES
from core.rules import death_status, skill_proficient

LIFESTYLES = {'elend': 0, 'ärmlich': 10, 'arm': 20, 'bescheiden': 100, 'wohlhabend': 200, 'reich': 400,
              'aristokratisch': 1000}  # Kupfer je Tag
ACTIVITIES = {'rest': 'Ausruhen', 'craft': 'Herstellen', 'profession': 'Beruf ausüben', 'recuperate': 'Genesen',
              'research': 'Forschen', 'train': 'Ausbilden'}
CRAFT_PER_DAY = 500  # 5 GM
TRAIN_DAYS, TRAIN_COST = 250, 100
RESEARCH_COST = 100
RECUPERATE_DAYS, RECUPERATE_DC = 3, 15
MAX_DAYS = 365
TRAIN_KINDS = ('Sprache', 'Werkzeug')


def money_text(copper):
    gold = f'{copper / 100:.2f}'.rstrip('0').rstrip('.')
    return gold.replace('.', ',') + ' GM'


def purse(currency):
    return sum(COPPER_VALUE[c] * int((currency or {}).get(c, 0) or 0) for c in CURRENCIES)


def pay(currency, copper):
    """``copper`` aus dem Geldbeutel zahlen: kleine Münzen zuerst, Wechselgeld in Gold, Silber und Kupfer.
    Liefert False (und ändert nichts), wenn das Geld nicht reicht."""
    if copper <= 0:
        return True
    if purse(currency) < copper:
        return False
    left = copper
    for coin in sorted(CURRENCIES, key=lambda c: COPPER_VALUE[c]):
        have = int(currency.get(coin, 0) or 0)
        take = min(have, math.ceil(left / COPPER_VALUE[coin]))
        currency[coin] = have - take
        left -= take * COPPER_VALUE[coin]
        if left <= 0:
            break
    change = -left
    for coin in ('GM', 'SP', 'KP'):
        give, change = divmod(change, COPPER_VALUE[coin])
        currency[coin] = int(currency.get(coin, 0) or 0) + give
    return True


def craftable(name):
    """Nichtmagischer Gegenstand mit Preis aus dem Katalog: Marktpreis in Kupfer, sonst None."""
    item = items.lookup(name)
    if not item or item.get('magic') or not item.get('cost'):
        return None
    return int(round(float(item['cost']) * 100))


def lifestyle_cost(lifestyle, activity, hero):
    """Kosten des Lebensstils für einen Tag bei dieser Beschäftigung (Kupfer)."""
    cost = LIFESTYLES[lifestyle]
    if activity == 'craft':
        return 0 if lifestyle == 'bescheiden' else cost // 2 if lifestyle == 'wohlhabend' else cost
    if activity == 'profession':
        if lifestyle == 'bescheiden' or (lifestyle == 'wohlhabend' and skill_proficient(hero, 'Auftreten')):
            return 0
    return cost


def check_options(opts):
    activity, lifestyle, days = opts.get('activity', 'rest'), opts.get('lifestyle', 'bescheiden'), opts.get('days', 1)
    if activity not in ACTIVITIES:
        return None, 'Unbekannte Beschäftigung.'
    if lifestyle not in LIFESTYLES:
        return None, 'Unbekannter Lebensstil.'
    if type(days) is not int or not 1 <= days <= MAX_DAYS:
        return None, f'Bitte 1 bis {MAX_DAYS} Tage.'
    out = {'activity': activity, 'lifestyle': lifestyle, 'days': days}
    if activity == 'craft':
        if craftable(opts.get('item')) is None:
            return None, 'Bitte einen nichtmagischen Gegenstand mit Preis wählen.'
        out['item'] = opts['item']
    if activity == 'train':
        name, kind = opts.get('target'), opts.get('kind')
        if kind not in TRAIN_KINDS or not isinstance(name, str) or not 1 <= len(name.strip()) <= 60:
            return None, 'Bitte eine Sprache oder ein Werkzeug angeben.'
        out['target'], out['kind'] = name.strip(), kind
    if activity == 'recuperate' and days < RECUPERATE_DAYS:
        return None, f'Genesen dauert mindestens {RECUPERATE_DAYS} Tage.'
    return out, ''


def plan_downtime(hero, opts, rng=random):
    """Freizeit eines Helden durchrechnen, ohne etwas zu übernehmen. Liefert (geänderte Kopie, Meldung) oder
    (None, Fehlertext)."""
    opts, problem = check_options(opts)
    if problem:
        return None, problem
    if death_status(hero) == 'dead':
        return None, f'{hero.name} ist tot; nur Wiederbeleben hilft.'
    out = copy.deepcopy(hero)
    projects = copy.deepcopy(getattr(out, 'projects', None) or {})
    activity, days = opts['activity'], opts['days']
    parts, cost = [], 0
    if activity == 'craft':
        price = craftable(opts['item'])
        project = projects.get('craft')
        if not project or project.get('item') != opts['item']:
            project = {'item': opts['item'], 'price': price, 'done': 0}
            cost += price // 2
            parts.append(f"Rohstoffe für {opts['item']}: {money_text(price // 2)}")
        need = max(1, math.ceil((project['price'] - project['done']) / CRAFT_PER_DAY))
        days = min(days, need)
        project['done'] = min(project['price'], project['done'] + CRAFT_PER_DAY * days)
        if project['done'] >= project['price']:
            items.add_to_inventory(out, items.new_entry(project['item']))
            projects.pop('craft', None)
            parts.append(f"stellt {project['item']} fertig")
        else:
            projects['craft'] = project
            parts.append(f"arbeitet an {project['item']} ({money_text(project['done'])} von "
                         f"{money_text(project['price'])})")
    elif activity == 'train':
        project = projects.get('train')
        if not project or project.get('name') != opts['target'] or project.get('kind') != opts['kind']:
            project = {'name': opts['target'], 'kind': opts['kind'], 'days': 0}
        days = min(days, TRAIN_DAYS - project['days'])
        project['days'] += days
        cost += TRAIN_COST * days
        if project['days'] >= TRAIN_DAYS:
            projects.pop('train', None)
            if project['kind'] == 'Sprache':
                if project['name'] not in out.selected_languages:
                    out.selected_languages = list(out.selected_languages) + [project['name']]
                if project['name'] not in out.languages:
                    out.languages = list(out.languages) + [project['name']]
            elif project['name'] not in out.proficiencies:
                out.proficiencies = list(out.proficiencies) + [project['name']]
            parts.append(f"lernt {project['name']} ({project['kind']})")
        else:
            projects['train'] = project
            parts.append(f"lernt {project['name']}: {project['days']} von {TRAIN_DAYS} Tagen")
    elif activity == 'research':
        cost += RESEARCH_COST * days
        parts.append('forscht (die Spielleitung verrät, was herauskommt)')
    elif activity == 'recuperate':
        save = combat.roll_save(out, 'Konstitution', RECUPERATE_DC, rng)
        roll = f"Rettungswurf {save['total']} gegen SG {RECUPERATE_DC}"
        if save['success'] and conditions.has(out, 'poisoned'):
            conditions.remove(out, 'poisoned')
            parts.append(f'erholt sich, die Vergiftung endet ({roll})')
        elif save['success']:
            parts.append(f'erholt sich ({roll}): 24 Stunden Vorteil gegen Gift und Krankheit')
        else:
            parts.append(f'erholt sich nicht ganz ({roll})')
    elif activity == 'profession':
        parts.append('übt den Beruf aus')
    living = lifestyle_cost(opts['lifestyle'], activity, out) * days
    cost += living
    if not pay(out.currency, cost):
        return None, (f'{hero.name} hat nicht genug Geld: {money_text(cost)} nötig, vorhanden '
                      f'{money_text(purse(hero.currency))}.')
    sick = any(e['key'] == 'diseased' or e.get('daily') for e in conditions.entries(out))
    rests = days if sick else min(days, 6)  # jeder Tag eine lange Rast (Krankheiten verlaufen je Rast)
    conditions.pass_hours(out, 24 * days - 8 * rests)  # Gifte u. Ä. laufen ab
    notes = []
    for _ in range(rests):
        out.long_rest()
        notes += getattr(out, 'last_rest_notes', None) or []
    parts += notes
    out.fasting_days = 0
    out.projects = projects
    label = ACTIVITIES[activity]
    spent = f'kostet {money_text(cost)}' if cost else 'kostet nichts'
    text = (f"{hero.name}: {days} {'Tag' if days == 1 else 'Tage'} {label}, Lebensstil {opts['lifestyle']} – "
            + ', '.join(parts + [spent]) + '.')
    return out, text
