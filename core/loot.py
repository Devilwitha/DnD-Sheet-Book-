"""Beute: Ausrüstung besiegter Gegner, Münzen nach Herausforderungsgrad und Inhalte für Truhen und Regale.

Reine Funktionen ohne Kivy. Ein Beutebündel ist {'items': [Inventareinträge], 'coins': {Münze: Anzahl}};
es liegt als furniture['contents'] auf einem Kartenfeld (Truhe, Regal, Beutehaufen).
"""
import random

from core.item_data import ITEMS
from core.items import add_to_inventory, new_entry, normalize_entry

CURRENCIES = ('KP', 'SP', 'EP', 'GM', 'PP')
COIN_LABELS = {'KP': 'Kupfer', 'SP': 'Silber', 'EP': 'Elektrum', 'GM': 'Gold', 'PP': 'Platin'}
# Wert in Kupfer (Spielerhandbuch): 10 Kupfer = 1 Silber, 5 Silber = 1 Elektrum, 10 Silber = 1 Gold, 1 Platin = 10 Gold.
COPPER_VALUE = {'KP': 1, 'SP': 10, 'EP': 50, 'GM': 100, 'PP': 1000}
MAX_COINS = 10 ** 9
COIN_CARRIERS = ('humanoid', 'giant', 'fiend')
LOOT_PILE = 'loot'
MAX_ITEMS = 50

# Was in welchem Möbelstück typischerweise liegt (Katalognamen)
CONTAINER_THEMES = {
    'chest': ('Heiltrank', 'Seidenseil (15 m)', 'Fackel', 'Dolch', 'Edle Kleidung', 'Siegelring', 'Zunderkästchen'),
    'crate': ('Rationen (1 Tag)', 'Fackel', 'Hanfseil (15 m)', 'Öl (Flasche)', 'Kletterhaken', 'Sack', 'Eisendorn'),
    'barrel': ('Rationen (1 Tag)', 'Öl (Flasche)', 'Wasserschlauch', 'Flasche oder Krug'),
    'sarcophagus': ('Siegelring', 'Amulett (heiliges Symbol)', 'Dolch', 'Langschwert', 'Kettenhemd'),
    'bookcase': ('Buch', 'Pergament (1 Blatt)', 'Tinte (Fläschchen)', 'Schreibfeder', 'Zauberbuch',
                 'Karten- oder Schriftrollenhülle', 'Zauberschriftrolle (1. Grad)'),
    'shelf': ('Heiltrank', 'Säure (Phiole)', 'Alchemistenfeuer (Flasche)', 'Gegengift (Phiole)', 'Kerze', 'Phiole',
              'Glasflasche', 'Kräuterkundeset', 'Seife'),
    'weapon_rack': ('Langschwert', 'Speer', 'Streitaxt', 'Kurzschwert', 'Leichte Armbrust', 'Hellebarde',
                    'Armbrustbolzen (20)', 'Schild'),
    'cauldron': ('Heiltrank', 'Gegengift (Phiole)', 'Säure (Phiole)', 'Kräuterkundeset'),
    'table': ('Kerze', 'Flasche oder Krug', 'Kartenspiel', 'Würfelspiel', 'Rationen (1 Tag)', 'Buch'),
    'wardrobe': ('Gewöhnliche Kleidung', 'Edle Kleidung', 'Reisekleidung', 'Kostüm', 'Roben', 'Decke'),
    'desk': ('Pergament (1 Blatt)', 'Tinte (Fläschchen)', 'Schreibfeder', 'Siegelwachs', 'Buch', 'Lupe'),
    'altar': ('Amulett (heiliges Symbol)', 'Weihwasser (Flasche)', 'Weihrauchblock', 'Kerze'),
}
# Weitere Möbel nutzen das Thema eines ähnlichen Behälters
THEME_ALIASES = {'sack': 'crate', 'cart': 'crate', 'market_stall': 'table', 'counter': 'table',
                 'round_table': 'table', 'loot': 'chest'}
CONTAINERS = tuple(CONTAINER_THEMES) + tuple(THEME_ALIASES)
MAGIC_BY_LEVEL = (  # (bis Stufe, mögliche magische Funde)
    (4, ('Heiltrank', 'Trank des Kletterns', 'Zauberschriftrolle (Zaubertrick)', 'Zauberschriftrolle (1. Grad)')),
    (10, ('Großer Heiltrank', 'Trank der Feuerresistenz', 'Zauberstab der magischen Geschosse', 'Umhang des Schutzes',
          'Stiefel des Schreitens und Springens', 'Ring des Schwimmens', 'Trank der Hügelriesenstärke')),
    (16, ('Überlegener Heiltrank', 'Ring des Schutzes', 'Zauberstab der Feuerbälle', 'Armschienen der Verteidigung',
          'Trank der Schnelligkeit', 'Glücksstein')),
    (20, ('Höchster Heiltrank', 'Trank der Sturmriesenstärke', 'Ioun-Stein des Schutzes', 'Stab der Macht')),
)


def empty():
    return {'items': [], 'coins': {}}


def normalize_contents(raw):
    """Beutebündel aus Karten, Netzwerk oder Spielständen prüfen."""
    if not isinstance(raw, dict):
        return empty()
    items = [e for e in (normalize_entry(x) for x in (raw.get('items') or [])[:MAX_ITEMS]) if e]
    for entry in items:
        entry.pop('equipped', None)
        entry.pop('attuned', None)
    coins = {}
    for key, value in (raw.get('coins') or {}).items() if isinstance(raw.get('coins'), dict) else ():
        if key in CURRENCIES and type(value) is int and 0 < value <= 10 ** 7:
            coins[key] = value
    return {'items': items, 'coins': coins}


def is_empty(contents):
    return not contents or (not contents.get('items') and not any(contents.get('coins', {}).values()))


def describe(contents):
    parts = [e['name'] + (f" ×{e['quantity']}" if e.get('quantity', 1) > 1 else '') for e in contents.get('items', [])]
    coins = [f'{v} {COIN_LABELS.get(k, k)}' for k, v in (contents.get('coins') or {}).items() if v]
    return ', '.join(parts + coins) or 'nichts'


def purse_total_text(currency):
    """Gesamtwert eines Geldbeutels in Gold, z. B. '12,34 Gold'."""
    copper = sum(COPPER_VALUE[c] * int((currency or {}).get(c, 0) or 0) for c in CURRENCIES)
    gold = f'{copper / 100:.2f}'.rstrip('0').rstrip('.')
    return gold.replace('.', ',') + ' Gold'


def change_coins(currency, coin, amount, mode):
    """Münzen dazutun ('add'), ausgeben ('remove') oder setzen ('set'); ändert currency und liefert den neuen Stand."""
    if coin not in CURRENCIES:
        raise ValueError('Unbekannte Münze.')
    if type(amount) is not int or amount < 0:
        raise ValueError('Bitte eine positive ganze Zahl eingeben.')
    have = int(currency.get(coin, 0) or 0)
    if mode == 'add':
        new = have + amount
    elif mode == 'remove':
        if amount > have:
            raise ValueError(f'Nicht genug {COIN_LABELS[coin]}: vorhanden sind {have}.')
        new = have - amount
    elif mode == 'set':
        new = amount
    else:
        raise ValueError('Unbekannte Aktion.')
    if new > MAX_COINS:
        raise ValueError('So viele Münzen passen nicht in den Geldbeutel.')
    currency[coin] = new
    return new


def _dice(rng, count, sides):
    return sum(rng.randint(1, sides) for _ in range(count))


def coins_for(cr, rng=random):
    """Einzelschatz nach Herausforderungsgrad (vereinfacht nach dem Spielleiterhandbuch)."""
    if cr < 5:
        return {'SP': _dice(rng, 3, 6), 'KP': _dice(rng, 2, 6)}
    if cr < 11:
        return {'GM': _dice(rng, 4, 6), 'SP': _dice(rng, 5, 6)}
    if cr < 17:
        return {'GM': _dice(rng, 4, 6) * 10, 'PP': _dice(rng, 1, 6)}
    return {'PP': _dice(rng, 2, 6) * 10, 'GM': _dice(rng, 4, 6) * 10}


def enemy_loot(enemy, rng=random):
    """Beute eines besiegten Gegners: seine Waffen und Rüstung, Münzen bei Humanoiden, selten ein Trank."""
    contents = empty()
    for name in getattr(enemy, 'loot', None) or []:
        if name in ITEMS:
            contents['items'].append(new_entry(name, quantity=1))
    ctype = str(getattr(enemy, 'creature_type', '') or '')
    if any(ctype.startswith(t) for t in COIN_CARRIERS):
        contents['coins'] = coins_for(float(getattr(enemy, 'cr_value', 0) or 0), rng)
        if rng.random() < 0.15:
            contents['items'].append(new_entry('Heiltrank'))
    return contents


def container_loot(kind, level=1, rng=random, magic_chance=0.15):
    """Zufälliger, passender Inhalt für ein Möbelstück (Truhe, Regal, Waffenständer …)."""
    kind = THEME_ALIASES.get(kind, kind)
    theme = CONTAINER_THEMES.get(kind) or CONTAINER_THEMES['chest']
    contents = empty()
    for name in rng.sample(theme, k=min(len(theme), rng.randint(1, 3))):
        if name in ITEMS:
            item = ITEMS[name]
            count = 1 if item.get('stack') else rng.randint(1, 2 if item['kind'] != 'waffe' else 1)
            contents['items'].append(new_entry(name, quantity=item.get('stack', count)))
    if rng.random() < magic_chance:
        pool = next(p for lvl, p in MAGIC_BY_LEVEL if level <= lvl)
        name = rng.choice(pool)
        if name in ITEMS:
            contents['items'].append(new_entry(name))
    if kind in ('chest', 'sarcophagus', 'desk') or rng.random() < 0.3:
        contents['coins'] = coins_for(max(0, level - 1) / 2, rng)
    return contents


def merge(target, extra):
    """Legt zwei Beutebündel zusammen (z. B. mehrere Gegner fallen auf dasselbe Feld)."""
    out = normalize_contents(target)
    for entry in normalize_contents(extra)['items']:
        same = next((e for e in out['items'] if e['name'] == entry['name'] and e.get('item') == entry.get('item')
                     and e.get('base') == entry.get('base') and 'charges' not in e and 'charges' not in entry
                     and not e.get('healing') and not entry.get('healing')), None)
        if same is not None:
            same['quantity'] = min(9999, same.get('quantity', 1) + entry.get('quantity', 1))
        else:
            out['items'].append(entry)
    for key, value in normalize_contents(extra)['coins'].items():
        out['coins'][key] = out['coins'].get(key, 0) + value
    out['items'] = out['items'][:MAX_ITEMS]
    return out


def take_all(character, contents):
    """Überträgt alles in Inventar und Geldbeutel des Charakters; liefert die Beschreibung."""
    contents = normalize_contents(contents)
    for entry in contents['items']:
        add_to_inventory(character, entry)
    purse = getattr(character, 'currency', None)
    if not isinstance(purse, dict):
        purse = character.currency = {c: 0 for c in CURRENCIES}
    for key, value in contents['coins'].items():
        purse[key] = purse.get(key, 0) + value
    return describe(contents)
