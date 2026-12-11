"""Dungeon-Gefahren (eigene Fassung): Braunschimmel, Gelbschimmel, Grünschleim und Spinnweben. Ohne Kivy.

Eine Gefahr ist ein Möbelstück auf einem Feld ({'type': 'brown_mold'} …), das niemanden aufhält. Was sie bewirkt,
rechnet core/game_hazards.py:
  brown_mold   Braunschimmel entzieht Wärme: Wer sich ihm auf 1,5 m nähert (zum ersten Mal in einem Zug) oder seinen
               Zug dort beginnt, würfelt Konstitution SG 12 gegen 4W10 Kälte (halb bei Erfolg), einmal je Zug, auch neben
               mehreren Feldern davon. Feuer in der Nähe lässt ihn um bis zu drei Felder in Richtung des Feuers
               wuchern, Kälteschaden vernichtet ihn.
  yellow_mold  Gelbschimmel stößt bei Berührung (wer das Feld betritt) Sporen aus: Alle bis 1,5 m um ihn würfeln
               Konstitution SG 15, sonst 2W10 Gift und eine Minute vergiftet; solange nehmen sie zu Beginn jedes Zugs
               1W10 Gift, am Zugende gibt es einen neuen Rettungswurf. Feuer vernichtet ihn.
  green_slime  Grünschleim hängt verborgen an der Decke und fällt auf den Nächsten, der das Feld darunter betritt.
               Wer ihn entdeckt hat, weicht mit Geschicklichkeit SG 10 aus. Er ätzt sofort 1W10 Säure und zu Beginn
               jedes weiteren Zugs wieder, bis ihn jemand abkratzt (Aktion) oder Feuer, Kälte oder gleißendes Licht
               ihn treffen. Finden: Wahrnehmung SG 15 (passiv daneben oder Suchen).
  webs         Spinnweben sind schwieriges Gelände. Wer hineingerät (zum ersten Mal in einem Zug) oder seinen Zug darin
               beginnt, würfelt Geschicklichkeit SG 12, sonst festgesetzt. Befreien: Aktion, Stärke SG 12 (auch für
               jemanden daneben). Feuer verbrennt sie; zerschlagen: RK 10, 15 TP. Spinnen bleiben nicht hängen.
"""
BROWN, YELLOW, SLIME, WEBS = 'brown_mold', 'yellow_mold', 'green_slime', 'webs'
KINDS = (BROWN, YELLOW, SLIME, WEBS)

BROWN_DC, BROWN_DAMAGE, BROWN_TYPE = 12, '4d10', 'Kälte'
BROWN_GROWTH = 3  # Feuer daneben: so viele Felder kommen dazu (mit dem Fleck etwa 3 × 3 m)
YELLOW_DC, YELLOW_DAMAGE, YELLOW_TICK, YELLOW_ROUNDS, YELLOW_SPELL = 15, '2d10', '1d10', 10, 'Gelbschimmel'
SLIME_DC, SLIME_DAMAGE, SLIME_FIND, SLIMED = 10, '1d10', 15, 'slimed'  # SLIMED: Zustand auf der Figur
WEB_DC, WEB_SPELL, WEB_AC, WEB_HP = 12, 'Spinnweben', 10, 15
REACH = 1  # 1,5 m: Nachbarfelder (auch schräg)
WEB_WALKERS = ('Spider', 'Spinne', 'Ettercap', 'Drider')

# Welche Schadensart was vernichtet (Feuer lässt Braunschimmel wuchern)
DESTROYED_BY = {BROWN: ('Kälte',), YELLOW: ('Feuer',), SLIME: ('Feuer', 'Kälte', 'Gleißend'), WEBS: ('Feuer',)}
SPREADS_ON = {BROWN: ('Feuer',)}

INFO = {
    BROWN: {'label': 'Braunschimmel',
            'text': 'Entzieht Wärme: Wer sich auf 1,5 m nähert oder seinen Zug dort beginnt, würfelt Konstitution SG '
                    '12 gegen 4W10 Kälte (halb bei Erfolg). Feuer lässt ihn wuchern, Kälte vernichtet ihn.'},
    YELLOW: {'label': 'Gelbschimmel',
             'text': 'Wer ihn berührt (das Feld betritt), löst eine Sporenwolke aus: alle bis 1,5 m Konstitution SG '
                     '15, sonst 2W10 Gift und eine Minute vergiftet (1W10 Gift zu Beginn jedes Zugs, neuer '
                     'Rettungswurf am Zugende). Feuer vernichtet ihn.'},
    SLIME: {'label': 'Grünschleim',
            'text': 'Fällt von der Decke auf den Nächsten darunter (Geschicklichkeit SG 10 weicht aus, wenn man von '
                    'ihm weiß): 1W10 Säure sofort und zu Beginn jedes Zugs, bis man ihn abkratzt (Benutzen, Aktion). '
                    'Feuer, Kälte und gleißendes Licht vernichten ihn.'},
    WEBS: {'label': 'Spinnweben',
           'text': 'Schwieriges Gelände. Wer hineingerät oder seinen Zug darin beginnt: Geschicklichkeit SG 12, sonst '
                   'festgesetzt. Befreien: Benutzen, Aktion, Stärke SG 12. Feuer verbrennt sie, zerschlagen: RK 10, '
                   '15 TP.'},
}


def kind_of(furniture):
    """Art der Gefahr oder None."""
    from utils.map_templates import item_key
    kind = item_key(furniture.get('type')) if isinstance(furniture, dict) else None
    return kind if kind in KINDS else None


def at(tile):
    """Art der Gefahr auf dem Feld oder None."""
    return kind_of(tile.get('furniture')) if isinstance(tile, dict) else None


def label(kind):
    return INFO[kind]['label']


def web_walker(figure):
    name = str(getattr(figure, 'name', '') or '')
    return any(word in name for word in WEB_WALKERS)


def describe(furniture, *, dm=False):
    """Text für „Ansehen“; den verborgenen Grünschleim beschreibt nur die Spielleitung genauer."""
    kind = kind_of(furniture)
    if kind is None:
        return ''
    text = f"{label(kind)}. {INFO[kind]['text']}"
    if kind == SLIME and not furniture.get('found'):
        return (f'Verborgen (nur die Spielleitung sieht ihn): {text} Suchen oder passive Wahrnehmung finden ihn '
                f'(SG {SLIME_FIND}).') if dm else ''
    return text


def destroyed_by(kind, damage_type):
    return damage_type in DESTROYED_BY.get(kind, ())


def spreads_on(kind, damage_type):
    return damage_type in SPREADS_ON.get(kind, ())
