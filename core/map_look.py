"""Ansehen und Durchsuchen auf der Spielkarte: welche Felder grün markiert werden und was man beim Antippen erfährt.

Reine Logik ohne Kivy. dm=True: Wissen der Spielleitung (Inhalt, Mimics, verborgene Fallen, Auslöser). dm=False: was
eine Figur weiß, also nur Sichtbares ohne Geheimnisse. So sehen es auch die Spieler; der Host entfernt Inhalt, Mimic und
verborgene Fallen ohnehin, bevor er die Karte sendet.
"""
from core import hazards, loot, objects, siege, traps
from core.game_abilities import AUTO_FILL
from core import terrain
from utils.map_actions import chebyshev
from utils.map_templates import furniture_type, item_hidden, item_key, item_label

# Möbel ohne Beute, die trotzdem etwas bedeuten (Hebel, Treppe, Fallen)
NOTABLE = ('lever', 'stairs', 'trap', 'trap_sprung', traps.FACE) + siege.KINDS + hazards.KINDS
# Möbel, die „Benutzen“ ohne Beute anspricht
USABLE = ('lever', traps.FACE) + siege.KINDS
REACH = 1  # Benutzen: benachbartes Feld (auch schräg)
LOCKED_USE = 'Benutzen (daneben stehen): mit Diebeswerkzeug knacken, aufbrechen (Stärke) oder zerschlagen.'


def _furniture(tile, dm=True):
    """Möbelstück des Felds; ohne Spielleitungswissen fehlen verborgene Fallen."""
    furniture = tile.get('furniture') if isinstance(tile, dict) else None
    if not isinstance(furniture, dict) or (not dm and item_hidden(furniture.get('type'))
                                           and not furniture.get('found')):
        return None
    return furniture


def searchable(tile, dm=True):
    """Kann man hier etwas durchsuchen? Truhen, Regale … (Zufallsbeute beim ersten Öffnen), Beutehaufen und, für die
    Spielleitung, alles mit festgelegtem Inhalt. Figuren kennen den Inhalt nicht; für sie zählen nur die Behälterarten."""
    furniture = _furniture(tile, dm)
    if furniture is None:
        return False
    return ((dm and 'contents' in furniture) or item_key(furniture.get('type')) in AUTO_FILL
            or item_key(furniture.get('type')) == loot.LOOT_PILE)


def is_door(tile, dm=True):
    """Tür auf dem Feld; eine unentdeckte Geheimtür kennt nur die Spielleitung (für alle anderen eine Wand)."""
    return (isinstance(tile, dict) and tile.get('type') == 'Door' and not _furniture(tile)
            and (dm or not objects.hidden_door(tile)))


def lookable(tile, *, dm=True):
    """Lohnt das Ansehen? Türen, Durchsuchbares, Hebel, Treppen, Fallen; für die Spielleitung auch Auslöser."""
    if not isinstance(tile, dict):
        return False
    if is_door(tile, dm) or searchable(tile, dm):
        return True
    if dm and tile.get('type') == 'Trigger':
        return True
    furniture = _furniture(tile, dm)
    return furniture is not None and item_key(furniture.get('type')) in NOTABLE


def usable(tile, dm=True):
    """Spricht „Benutzen“ das Feld an (grüne Kreise)? Türen öffnen und schließen, auch verschlossene, Behälter
    durchsuchen, Hebel umlegen. Hindernisse wie Tische zerschlägt man auch ohne Markierung (core/objects.py)."""
    return plain_usable(tile, dm)


def plain_usable(tile, dm=True):
    """Das gewöhnliche Benutzen: Tür öffnen und schließen, Behälter durchsuchen, Hebel, entdeckte Falle."""
    furniture = _furniture(tile, dm)
    if furniture is not None and item_key(furniture.get('type')) == 'trap' and furniture.get('found'):
        return True  # entdeckte Falle: entschärfen
    return is_door(tile, dm) or searchable(tile, dm) or (furniture is not None
                                                         and item_key(furniture.get('type')) in USABLE)


def _tiles(map_data, seen=None):
    for pos, tile in ((map_data or {}).get('tiles') or {}).items():
        if seen is None or pos in seen:
            yield tuple(pos), tile


def look_tiles(map_data, *, dm=True, seen=None):
    """Felder, die „Ansehen“ grün markiert. seen: nur diese Felder (was die Figur gerade sieht)."""
    return sorted(pos for pos, tile in _tiles(map_data, seen) if lookable(tile, dm=dm))


def use_tiles(map_data, origin=None, *, seen=None, dm=True):
    """Felder, die „Benutzen“ grün markiert: mit origin nur die benachbarten (Regeln), sonst alle (Spielleitung)."""
    out = []
    for pos, tile in _tiles(map_data, seen):
        if usable(tile, dm) and (origin is None or chebyshev(tuple(origin), pos) <= REACH):
            out.append(pos)
    return sorted(out)


def describe(tile, *, dm=True):
    """Was man beim Ansehen erfährt, mit dem Hinweis, wie man es benutzt, dazu Schloss, RK und TP des Gegenstands
    (core/objects.py). Leere Felder: „Freies Feld.“"""
    text = _describe(tile, dm=dm)
    if not isinstance(tile, dict) or (_furniture(tile, dm) is None and not is_door(tile, dm)):
        return text
    if dm and (tile.get('furniture') or {}).get('is_mimic'):
        return text
    extra = ' '.join(n for n in (traps.needle_text(tile.get('furniture'), dm=dm), objects.describe(tile, dm=dm)) if n)
    return f'{text} {extra}' if extra else text


def _describe(tile, *, dm=True):
    if not isinstance(tile, dict):
        return 'Außerhalb der Karte.'
    if tile.get('type') == 'Wall':
        return 'Wand.'
    if objects.hidden_door(tile):
        if not dm:
            return 'Wand.'
        return (f'Geheimtür (nur die Spielleitung sieht sie): Für die Helden eine Wand, bis Suchen oder passive '
                f'Wahrnehmung sie finden (SG {objects.secret_dc(tile)}).')
    if is_door(tile):
        if tile.get('broken'):
            return 'Tür: zerbrochen, sie steht offen.'
        if tile.get('locked') and not tile.get('open'):
            return f'Tür: verschlossen. {LOCKED_USE}'
        if tile.get('open'):
            return 'Tür: offen. Benutzen (daneben stehen): schließen.'
        return 'Tür: geschlossen, man sieht nicht hindurch. Benutzen (daneben stehen): öffnen.'
    furniture = _furniture(tile, dm)
    if furniture is None:
        if dm and tile.get('type') == 'Trigger':
            message = str(tile.get('trigger_message') or '').strip()
            return ('Auslöser (nur für die Spielleitung sichtbar): ' + (f'„{message}“' if message else 'ohne Text')
                    + ' Wer das Feld betritt, löst ihn aus.')
        return terrain.describe(tile) or 'Freies Feld.'
    kind = item_key(furniture_type(furniture))
    label = item_label(furniture_type(furniture))
    if dm and furniture.get('is_mimic'):
        return f'{label}: in Wahrheit ein Mimic! Wer sie benutzt, wird angegriffen (nur die Spielleitung weiß das).'
    if kind == 'trap':
        return traps.describe(furniture, dm=dm)  # Fallenart, Wirkung, Entschärfen (core/traps.py)
    if kind in hazards.KINDS:
        return hazards.describe(furniture, dm=dm)  # Schimmel, Schleim, Spinnweben (core/hazards.py)
    if kind == traps.FACE:
        if furniture.get('known'):
            return (f'{label}: Im schwarzen Mund liegt eine Kugel der Vernichtung. Was hineingerät, wird ausgelöscht; '
                    f"wer hineingreift, nimmt {traps.FACE_DAMAGE.replace('d', 'W')} Energieschaden.")
        secret = (f' (Nur die Spielleitung weiß: eine Kugel der Vernichtung; Arkane Kunde SG {traps.FACE_DC} erkennt '
                  'sie.)' if dm else '')
        return (f'{label} mit einem runden, tiefschwarzen Mund, in den kein Licht dringt. Benutzen (daneben stehen): '
                f'untersuchen (Arkane Kunde) oder hineingreifen.{secret}')
    if kind in siege.STATS:  # Belagerungsgerät; Werte und Ladezustand hängt objects.describe an
        use = {siege.RAM: 'rammen (mit mindestens vier Figuren)', siege.CAULDRON: 'füllen und erhitzen, auskippen'}
        return f"{label}: Belagerungsgerät. Benutzen (daneben stehen): {use.get(kind, 'laden, zielen, feuern')}."
    if kind == 'trap_sprung' and furniture.get('disarmed'):
        return 'Entschärfte Falle: harmlos.'
    if kind == 'trap_sprung':
        return 'Ausgelöste Falle: Sie hat schon zugeschnappt und ist jetzt harmlos.'
    if kind == 'lever':
        return f'{label}: Benutzen (daneben stehen) legt ihn um. Was dann passiert, entscheidet die Spielleitung.'
    if kind == 'stairs':
        return f'{label}: führt in einen anderen Bereich. Wohin, entscheidet die Spielleitung.'
    if objects.locked(tile):
        inside = ''
        if dm and 'contents' in furniture:
            contents = loot.normalize_contents(furniture.get('contents'))
            inside = ', leer' if loot.is_empty(contents) else f', enthält {loot.describe(contents)}'
        return f'{label}: verschlossen{inside}. {LOCKED_USE}'
    if searchable(tile, dm):
        search = 'Benutzen (daneben stehen): durchsuchen und alles mitnehmen.'
        if kind == loot.LOOT_PILE and not dm:
            return f'{label}: Beute eines besiegten Gegners. Benutzen (daneben stehen): aufnehmen.'
        if not dm:
            return f'{label}: kann durchsucht werden. {search}'
        if 'contents' not in furniture:
            return f'{label}: noch nicht durchsucht. Beim ersten Öffnen liegt passende Beute darin. {search}'
        contents = loot.normalize_contents(furniture.get('contents'))
        if loot.is_empty(contents):
            return f'{label}: leer.'
        return f'{label}: enthält {loot.describe(contents)}. {search}'
    return f'{label}.'


SIDES = {'player': 'Held', 'ally': 'Verbündeter', 'neutral': 'Neutral', 'enemy': 'Gegner'}


def describe_figure(name, info):
    """Kurzbeschreibung einer Figur beim Ansehen: eigene Gruppe mit Trefferpunkten, andere nur, wie verletzt sie
    aussehen (die genauen Werte kennt die Figur nicht)."""
    info = info if isinstance(info, dict) else {}
    side = info.get('side') or ('enemy' if '#' in str(name) else 'neutral')
    parts = []
    hp, top = info.get('hp'), info.get('max_hp')
    if isinstance(hp, int) and isinstance(top, int) and top > 0:
        if side in ('player', 'ally'):
            parts.append(f'{max(0, hp)}/{top} TP')
        else:
            parts.append('unverletzt' if hp >= top else 'leicht verletzt' if hp * 2 > top
                         else 'schwer verletzt' if hp > 0 else 'kampfunfähig')
    if info.get('down'):
        parts.append('K.O.')
    parts += [str(c) for c in (info.get('conditions') or [])[:3]]
    if info.get('away'):
        parts.append(str(info['away']))
    return f"{name} ({SIDES.get(side, 'Figur')})" + (': ' + ', '.join(parts) if parts else '') + '.'
