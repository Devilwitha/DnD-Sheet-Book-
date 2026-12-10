"""Character actions operate on a copy of the DM state, never on client snapshots."""
import copy
import hashlib
import json
import random

from core import conditions
from utils.data_manager import SPELL_DATA, WEAPON_DATA

NOTES_MAX = 8000  # Zeichen in den Notizen des Charakterbogens


def state_token(character):
    data = json.dumps(character.to_dict(), ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(data.encode('utf-8')).hexdigest()


def apply_hp_amount(character, kind, amount):
    """Schaden (temporäre TP zuerst), Heilung oder temporäre TP als Betrag; ändert character, liefert die Meldung."""
    from core import combat
    if type(amount) is not int or amount < 1:
        raise ValueError('Bitte eine positive ganze Zahl eingeben.')
    name = character.name
    if kind == 'damage':
        out = combat.apply_damage(character, amount)
        message = f'{name}: {amount} Schaden'
        if out['absorbed']:
            message += f" ({out['absorbed']} davon fangen temporäre TP ab)"
        message += f', jetzt {character.hit_points} TP.'
        if out.get('death_status') == 'dead':
            message += ' Drei Fehlschläge: tot.'
        elif out.get('death_status'):
            message += ' Schaden bei 0 TP zählt als Fehlschlag beim Todesrettungswurf.'
        return message
    if kind == 'heal':
        healed = combat.heal(character, amount)
        if not healed:
            raise ValueError('Die Trefferpunkte sind bereits voll.')
        return f'{name}: +{healed} TP, jetzt {character.hit_points} TP.'
    if kind == 'temp':
        current = int(getattr(character, 'temp_hp', 0) or 0)
        if amount <= current:
            raise ValueError(f'Temporäre TP addieren sich nicht: {name} hat schon {current}.')
        character.temp_hp = amount
        return f'{name}: {amount} temporäre TP.'
    raise ValueError('Unbekannte Aktion.')


def apply_character_action(character, action, args):
    """Validate intent against the host's data; caller commits only on success."""
    if not isinstance(args, dict):
        raise ValueError('Ungültige Aktion.')
    changed = copy.deepcopy(character)
    if action in ('equip_item', 'attune_item', 'use_item', 'offhand_item'):
        from core import items
        index = args.get('index')
        if type(index) is not int:
            raise ValueError('Gegenstand nicht mehr vorhanden.')
        expected = args.get('name')
        inv = changed.inventory
        if isinstance(expected, str) and (not 0 <= index < len(inv) or inv[index].get('name') != expected):
            raise ValueError('Das Inventar hat sich geändert. Bitte erneut versuchen.')
        handler = {'equip_item': items.equip, 'attune_item': items.attune, 'use_item': items.use,
                   'offhand_item': items.toggle_offhand}[action]
        message = handler(changed, index)
        changed.refresh_item_effects()
        return changed, message
    if action == 'equip_weapon':
        weapon = args.get('weapon')
        owned = {i['name'] for i in changed.inventory if i.get('quantity', 1) > 0}
        owned.update(changed.equipment)
        owned.update(('Unbewaffneter Schlag', changed.equipped_weapon))
        from core import items
        catalog_weapon = isinstance(weapon, str) and any(
            e.get('name') == weapon and items.resolve(e)['weapon'] for e in changed.inventory)
        if not isinstance(weapon, str) or (weapon not in WEAPON_DATA and not catalog_weapon) or weapon not in owned:
            raise ValueError('Diese Waffe ist nicht im Inventar des DM-Spielstands.')
        if catalog_weapon:
            index = next(i for i, e in enumerate(changed.inventory) if e.get('name') == weapon)
            if not changed.inventory[index].get('equipped'):
                items.equip(changed, index)
        else:
            for entry in changed.inventory:
                if entry.get('equipped') and items.resolve(entry)['slot'] == 'waffe':
                    entry.pop('equipped', None)
            changed.equipped_weapon = weapon
        changed.refresh_item_effects()
        message = f'{changed.name} rüstet {weapon} aus.'
    elif action == 'healing_item':
        index = args.get('index')
        if type(index) is not int or not 0 <= index < len(changed.inventory):
            raise ValueError('Gegenstand nicht mehr vorhanden.')
        item = changed.inventory[index]
        healing = item.get('healing') or {}
        count, dice = healing.get('count'), healing.get('dice')
        if (item.get('quantity', 1) <= 0 or type(count) is not int or type(dice) is not int
                or not 1 <= count <= 100 or not 1 <= dice <= 1000):
            raise ValueError('Kein gültiger Heilgegenstand.')
        before = changed.hit_points
        top = max(before, conditions.max_hp(changed))
        changed.hit_points = min(top, before + sum(random.randint(1, dice) for _ in range(count)))
        item['quantity'] = item.get('quantity', 1) - 1
        if not item['quantity']:
            changed.inventory.pop(index)
        message = f"{changed.name} benutzt {item['name']}: +{changed.hit_points - before} TP."
    elif action == 'cast_spell':
        name = args.get('spell')
        if not isinstance(name, str) or name not in {s for spells in changed.spells.values() for s in spells}:
            raise ValueError('Dieser Zauber ist dem Charakter nicht bekannt.')
        level = SPELL_DATA.get(name, {}).get('level')
        if type(level) is not int:
            raise ValueError('Unbekannter Zaubergrad.')
        from core import spells
        if args.get('ritual') is True:  # Ritual: kein Zauberplatz, 10 Minuten länger
            if not spells.can_ritual(changed, name):
                raise ValueError(f'{name} kann {changed.name} nicht als Ritual wirken.')
            message = f'{changed.name} wirkt {name} als Ritual (10 Minuten länger, kein Zauberplatz).'
        else:
            note = spells.pay(changed, name)  # Zauber aus dem Volk oder Zauberplatz
            message = f'{changed.name} wirkt {name}' + (f' ({note}).' if note else '.')
    elif action == 'short_rest':
        count = args.get('dice', 1)
        if type(count) is not int or not 0 <= count <= changed.hit_dice:
            raise ValueError('Nicht genug Trefferwürfel für diese Rast.')
        healed = changed.short_rest(count)
        message = (f'{changed.name} macht eine kurze Rast: +{healed} TP, {count} Trefferwürfel verbraucht.'
                   if count else f'{changed.name} macht eine kurze Rast ohne Trefferwürfel.')
        notes = getattr(changed, 'last_rest_notes', None) or []
        if notes:
            message += ' ' + '; '.join(notes) + '.'
    elif action == 'long_rest':
        changed.long_rest()
        message = f'{changed.name} macht eine lange Rast.'
        notes = getattr(changed, 'last_rest_notes', None) or []
        if notes:
            message += ' ' + '; '.join(notes) + '.'
    elif action == 'class_choices':
        from core.subclasses import choice_label
        picked = changed.apply_pending_choices(args.get('choices'))
        message = f'{changed.name} wählt: ' + '; '.join(choice_label(k, v) for k, v in picked.items()) + '.'
    elif action == 'set_notes':
        text = args.get('text')
        if not isinstance(text, str) or len(text) > NOTES_MAX:
            raise ValueError(f'Notizen: höchstens {NOTES_MAX} Zeichen.')
        changed.notes = text
        message = f'{changed.name} aktualisiert die Notizen.'
    elif action == 'death_save':
        from core.rules import death_save  # the host rolls; clients only send the intent
        result = death_save(changed)
        message = f"{changed.name}: Todesrettungswurf {result['roll']}. {result['message']}"
    else:
        raise ValueError('Diese Charakteränderung kann nur die Spielleitung vornehmen.')
    return changed, message
