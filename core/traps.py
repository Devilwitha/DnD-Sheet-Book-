"""Fallen nach SRD 5.1 (Regeldaten, ohne Kivy): Fallenarten, SG zum Finden und Entschärfen, Texte.

Eine Falle ist ein Möbelstück 'trap' auf einem Feld: {'type': 'trap', 'trap': Art, 'dc': SG zum Finden (optional),
'found': entdeckt}. Nach dem Auslösen oder Entschärfen wird sie zu 'trap_sprung' ('disarmed' beim Entschärfen).
Die Giftnadel steckt im Schloss eines Behälters ({'needle': True}, entdeckt: 'needle_found').
Die Auswirkungen rechnet core/game_traps.py.
"""

SIMPLE, DARTS, NET, ROOF, FIRE, SPHERE, PIT, SPIKES = ('simple', 'darts', 'net', 'roof', 'fire', 'sphere', 'pit',
                                                     'spikes')
TOOLS_DISARM, WEDGE = 'tools', 'wedge'  # Diebeswerkzeug (Wurf) oder Eisendorn unter die Platte (ohne Wurf)

# find: SG für Wahrnehmung (passiv oder Suchen); disarm: wie man sie entschärft; strict: Jeder Fehlschlag beim
# Entschärfen löst sie aus (Stolperdrähte), sonst erst ein Fehlschlag um 5 oder mehr.
KINDS = {
    SIMPLE: {'label': 'Einfache Falle', 'find': 15, 'disarm': TOOLS_DISARM, 'dc': 15,
             'text': 'Wer das Feld betritt, nimmt 2W6 Schaden.'},
    DARTS: {'label': 'Giftpfeile', 'find': 15, 'disarm': WEDGE,
            'text': 'Druckplatte: Vier Pfeile (+8) treffen zufällige Ziele bis 3 m um die Platte, je 1W4 Stich und '
                    'Konstitution SG 15 gegen 2W10 Gift (halb bei Erfolg).'},
    NET: {'label': 'Fallnetz', 'find': 10, 'disarm': TOOLS_DISARM, 'dc': 15, 'strict': True,
          'text': 'Stolperdraht: Ein Netz fällt auf 3 × 3 m. Alle darunter sind festgesetzt, wer Stärke SG 10 '
                  'verfehlt, liegt am Boden. Befreien: Aktion, Stärke SG 10 (auch für jemanden daneben).'},
    ROOF: {'label': 'Einstürzende Decke', 'find': 10, 'disarm': TOOLS_DISARM, 'dc': 15, 'strict': True,
           'text': 'Stolperdraht: Die Decke stürzt auf 4,5 × 4,5 m ein. Geschicklichkeit SG 15 gegen 4W10 Wucht '
                   '(halb bei Erfolg), danach liegt dort Geröll.'},
    FIRE: {'label': 'Feuerspeiende Statue', 'find': 15, 'disarm': WEDGE, 'magic': True,
           'text': 'Druckplatte: Die nächste Statue speit einen 9-m-Kegel aus Feuer. Geschicklichkeit SG 13 gegen '
                   '4W10 Feuer (halb bei Erfolg). Magie bannen (SG 13) auf Statue oder Platte zerstört die Falle.'},
    SPHERE: {'label': 'Rollende Kugel', 'find': 15, 'disarm': WEDGE,
             'text': 'Druckplatte: Eine Steinkugel rollt bis zu 18 m geradeaus, bis eine Wand sie stoppt. Wen sie '
                     'überrollt: Geschicklichkeit SG 15, sonst 10W10 Wucht und liegend.'},
    PIT: {'label': 'Verborgene Grube', 'find': 15, 'disarm': WEDGE,
          'text': 'Getarnte Abdeckung über einer 3 m tiefen Grube: Wer darauf tritt, stürzt hinein (1W6 Wucht).'},
    SPIKES: {'label': 'Stachelgrube', 'find': 15, 'disarm': WEDGE,
             'text': 'Getarnte Grube, 3 m tief, mit Stacheln: 1W6 Sturzschaden und 2W10 Stich.'},
}
ORDER = (SIMPLE, DARTS, NET, ROOF, FIRE, SPHERE, PIT, SPIKES)

NEEDLE_FIND, NEEDLE_DISARM, NEEDLE_DC = 20, 15, 15  # Nachforschungen; Diebeswerkzeug; Konstitution
NEEDLE_TEXT = ('Giftnadel im Schloss: Wer das Schloss falsch knackt oder aufbricht, nimmt 1 Stich und 2W10 Gift und '
               'ist bei misslungener Konstitution SG 15 eine Stunde vergiftet.')
SECRET_DC = 15  # Geheimtür: Wahrnehmung

# Wirkung im Einzelnen (core/game_traps.py)
DART_COUNT, DART_BONUS, DART_REACH = 4, 8, 2
NET_SIZE, NET_DC, NET_SPELL = 2, 10, 'Fallnetz'
ROOF_RADIUS, ROOF_DC = 1, 15
FIRE_DC, FIRE_REACH, FIRE_DISPEL = 13, 6, 13
SPHERE_DC, SPHERE_STEPS = 15, 12
SPIKE_DAMAGE = '2d10'
STATUE = 'statue'
FACE = 'stone_face'  # Steinfratze mit einer Kugel der Vernichtung im Mund
FACE_DC, FACE_DAMAGE = 20, '4d10'


def kind_of(furniture):
    """Fallenart; ältere Karten ohne Angabe haben die einfache Falle."""
    kind = (furniture or {}).get('trap') if isinstance(furniture, dict) else None
    return kind if kind in KINDS else SIMPLE


def label(furniture):
    return KINDS[kind_of(furniture)]['label']


def find_dc(furniture):
    """SG zum Finden: eigener Wert aus dem Editor (5 bis 30) oder der Wert der Fallenart."""
    dc = (furniture or {}).get('dc') if isinstance(furniture, dict) else None
    return dc if type(dc) is int and 5 <= dc <= 30 else KINDS[kind_of(furniture)]['find']


def disarm_dc(furniture):
    """SG zum Entschärfen mit Diebeswerkzeug; None bei Druckplatten und Gruben (Eisendorn, ohne Wurf)."""
    info = KINDS[kind_of(furniture)]
    if info['disarm'] != TOOLS_DISARM:
        return None
    if kind_of(furniture) == SIMPLE:
        return find_dc(furniture)  # wie bisher: derselbe SG
    return info['dc']


def strict(furniture):
    return bool(KINDS[kind_of(furniture)].get('strict'))


def disarm_text(furniture):
    """Wie man die entdeckte Falle entschärft (für „Ansehen“)."""
    dc = disarm_dc(furniture)
    if dc is None:
        return 'Benutzen (daneben stehen): einen Eisendorn unter die Platte oder die Abdeckung klemmen (Aktion).'
    return 'Benutzen (daneben stehen): mit Diebeswerkzeug entschärfen (Geschicklichkeit, Aktion).'


def describe(furniture, *, dm=False):
    """Text für eine Falle beim Ansehen: entdeckt für alle, verborgen nur für die Spielleitung."""
    name = label(furniture)
    rule = KINDS[kind_of(furniture)]['text']
    if furniture.get('found'):
        known = ' (die Helden kennen sie)' if dm else ''
        return f'Entdeckte Falle: {name}{known}. {rule} {disarm_text(furniture)}'
    flying = ' Fliegende lösen sie nicht aus.'
    return (f'Verborgene Falle (nur die Spielleitung sieht sie): {name}. {rule}{flying} Suchen oder passive '
            f'Wahrnehmung finden sie (SG {find_dc(furniture)}).')


def has_needle(furniture):
    return isinstance(furniture, dict) and furniture.get('needle') is True


def needle_text(furniture, *, dm=False):
    """Zusatz für „Ansehen“: entdeckte Giftnadel (alle) oder verborgene (nur die Spielleitung)."""
    if not has_needle(furniture):
        return ''
    if furniture.get('needle_found'):
        return ('Im Schloss steckt eine Giftnadel. Benutzen: mit Diebeswerkzeug entschärfen (Geschicklichkeit SG '
                f'{NEEDLE_DISARM}).')
    if dm:
        return f'Verborgene Giftnadel im Schloss (nur die Spielleitung; Nachforschungen SG {NEEDLE_FIND} findet sie).'
    return ''


def normalize_fields(raw, out):
    """Fallenart, Giftnadel und Fundstatus aus Spielständen prüfen und nach ``out`` übernehmen."""
    if not isinstance(raw, dict):
        return out
    if raw.get('trap') in KINDS:
        out['trap'] = raw['trap']
    for flag in ('needle', 'needle_found', 'known'):
        if raw.get(flag) is True:
            out[flag] = True
    return out
