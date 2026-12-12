"""Bildschirmklassen für Handy, Klapp-Handy (Galaxy Z Fold), Tablet und PC.

Alle Grenzen sind in dp angegeben; ``unit`` ist der Wert von ``dp(1)`` (in Tests 1).
Die Funktionen sind rein, damit kv-Regeln sie mit ``root.width``/``root.height``
aufrufen können und bei jeder Größenänderung (Auf- und Zuklappen, geteilter
Bildschirm, Fenster am PC) neu rechnen.

Maße zum Vergleich (dp, ohne Status- und Navigationsleiste, je nach Anzeigegröße):
Fold8 außen etwa 420 × 620, innen etwa 900 × 640 (quer) bzw. 700 × 860 (hoch);
Fold8 Ultra außen etwa 400 × 860, innen etwa 940 × 800.
"""

WIDE_MAP = 760      # ab dieser Breite stehen Karte und Leiste nebeneinander, auch bei fast quadratischem Bildschirm
SHORT_STACK = 820   # Karte über der Leiste und weniger Höhe: kompakte Leiste, damit die Karte Platz behält
SHORT_SIDE = 520    # Karte neben der Leiste und weniger Höhe: kompakte Leiste, damit sie ohne Scrollen passt
NARROW = 600        # schmaler: Dialoge nutzen fast die ganze Breite
POPUP_MIN_HEIGHT = 300


def side_by_side(width, height, unit=1.0):
    """Karte und Seitenleiste nebeneinander (Querformat oder breites, fast quadratisches Innendisplay)."""
    if width > height * 1.15:
        return True
    return width >= WIDE_MAP * unit and width > height * 0.85


def compact(width, height, unit=1.0):
    """Knappe Höhe: Die Spielleiste nutzt kleinere Knöpfe und mehr Spalten."""
    limit = SHORT_SIDE if side_by_side(width, height, unit) else SHORT_STACK
    return height < limit * unit


def side_pad(width, limit, unit=1.0, margin=0):
    """Seitenrand, der den Inhalt mittig auf höchstens ``limit`` dp Breite hält."""
    return max(margin * unit, (width - limit * unit) / 2.0)


def popup_size(window, hint, fixed=(None, None), unit=1.0):
    """Größe eines Dialogs für das aktuelle Fenster.

    ``hint`` ist der gewünschte Anteil am Fenster (None: feste Größe aus ``fixed``).
    Auf schmalen Bildschirmen (Außendisplay) nutzen Dialoge fast die ganze Breite,
    auf niedrigen behalten sie eine brauchbare Mindesthöhe, und feste Größen
    ragen nie über den Bildschirm hinaus.
    """
    win_w, win_h = window
    hint_x, hint_y = hint
    fixed_w, fixed_h = fixed
    if hint_x is None:
        width = fixed_w if fixed_w is not None else win_w * 0.85
    else:
        width = win_w * hint_x
        if win_w < NARROW * unit:
            width = max(width, win_w * 0.94)
    if hint_x is None or hint_x < 0.98:
        width = min(width, win_w * 0.98)
    if hint_y is None:
        height = fixed_h if fixed_h is not None else win_h * 0.75
    else:
        height = win_h * hint_y
        if hint_y < 0.9:
            height = max(height, min(win_h * 0.94, POPUP_MIN_HEIGHT * unit))
    if hint_y is None or hint_y < 0.97:
        height = min(height, win_h * 0.97)
    return width, height


def columns(width, min_col, max_cols=3):
    """Spaltenzahl für eine Knopfliste: so viele, wie mit ``min_col`` Mindestbreite passen (1 bis ``max_cols``)."""
    if min_col <= 0:
        return 1
    return max(1, min(max_cols, int(width // min_col)))


def balance(weights, cols):
    """Spalte (0 bis ``cols`` - 1) für jeden Abschnitt, damit die Spalten etwa gleich hoch werden.

    Die Reihenfolge bleibt erhalten; jeder Abschnitt kommt in die bisher niedrigste
    Spalte (bei Gleichstand die linke). ``weights`` schätzt die Höhe, z. B. die Zeilenzahl.
    """
    cols = max(1, int(cols))
    heights = [0.0] * cols
    result = []
    for weight in weights:
        column = heights.index(min(heights))
        result.append(column)
        heights[column] += weight
    return result
