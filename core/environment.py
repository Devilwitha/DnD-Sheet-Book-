"""Umwelt nach SRD (Wetter, Eis, eiskaltes Wasser, Kälte, Hitze, große Höhe), ohne Kivy.

Wetter auf der Karte: ``map_data['weather']``, eine Liste aus WEATHER (fehlt sie, ist das Wetter ruhig):
  wind   Starker Wind: Fernkampfangriffe mit Waffen haben Nachteil. Offene Flammen (Fackel, Kerze, Lampe) erlöschen,
         Nebel und Giftwolken (Nebelwolke, Stinkende Wolke, Tödliche Wolke) verwehen. Ohne Magie kann niemand
         fliegen: Wer mit Flügeln fliegt, muss landen oder stürzt (Fliegen-Zauber und Gasförmige Gestalt gehen).
  rain   Starker Regen oder Schneefall: Alles ist leicht verschleiert, Würfe auf Wahrnehmung haben Nachteil (passive
         Wahrnehmung −5). Offene Flammen erlöschen.
Gelände (Feldmaterialien, core/terrain.py und core/tile_sprites.py):
  tiefschnee   Tiefer Schnee: schwieriges Gelände
  eis          Glattes Eis: schwieriges Gelände. Wer es in einem Zug zum ersten Mal betritt, würfelt Geschicklichkeit
               (Akrobatik) gegen SG 10, sonst liegt er am Boden.
  duennes_eis  Dünnes Eis: trägt 3W10 × 5 kg je 3 × 3 m (2 × 2 Felder). Wiegen die Figuren darauf mehr, bricht es, und
               alle darauf fallen ins eiskalte Wasser.
  eiswasser    Eiskaltes Wasser: tiefes Wasser. Nach so vielen Minuten, wie der Konstitutionswert beträgt, würfelt man
               jede weitere Minute Konstitution gegen SG 10, sonst eine Stufe Erschöpfung.
Stiefel der Winterlande: Eis und tiefer Schnee kosten keine Extrabewegung, man rutscht nicht aus.
Resistenz oder Immunität gegen Kälte schützt vor eiskaltem Wasser und klirrender Kälte, gegen Feuer vor Gluthitze.
Reisen (core/travel.py): klirrende Kälte (Konstitution SG 10 je Reisestunde, warme Kleidung schützt), Gluthitze ohne
genug Wasser (SG 5, +1 je weitere Stunde, Nachteil in mittelschwerer oder schwerer Rüstung), große Höhe (jede
Reisestunde zählt für den Gewaltmarsch doppelt, außer man hat sich eingewöhnt).
"""
import random

WIND, RAIN = 'wind', 'rain'
WEATHER = (WIND, RAIN)
WEATHER_LABELS = {WIND: 'Starker Wind', RAIN: 'Starker Regen oder Schneefall'}
WEATHER_SHORT = {WIND: 'Wind', RAIN: 'Starkregen'}
WEATHER_HINTS = {WIND: 'Nachteil auf Fernkampf mit Waffen, Fackeln und Nebel verwehen, ohne Magie fliegt niemand',
                 RAIN: 'Leicht verschleiert, Nachteil auf Wahrnehmung, Fackeln erlöschen'}
OPEN_FLAMES = ('Fackel', 'Kerze', 'Lampe')  # Laternen sind geschützt
WIND_CLOUDS = ('Nebelwolke', 'Stinkende Wolke', 'Tödliche Wolke')
RAIN_PASSIVE = 5  # Nachteil auf passive Wahrnehmung

SNOW, ICE, THIN_ICE, FRIGID = 'tiefschnee', 'eis', 'duennes_eis', 'eiswasser'
WINTER_STYLES = (SNOW, ICE)  # Stiefel der Winterlande: kein schwieriges Gelände
SLIP_DC = 10
CHILL_DC = 10
ROUNDS_PER_MINUTE = 10
ICE_BLOCK = 2  # 3 m = 2 Felder
ICE_DICE, ICE_KG = 3, 5  # Tragkraft 3W10 × 5 kg
BODY_KG = {'Tiny': 2, 'Small': 30, 'Medium': 80, 'Large': 400, 'Huge': 2000, 'Gargantuan': 10000}  # mit Ausrüstung
HERO_KG = {'Small': 20, 'Medium': 70}  # Helden: Körper, dazu ihr Gepäck

# Reisen
CLIMATES = ('mild', 'kalt', 'heiss')
CLIMATE_LABELS = {'mild': 'Gemäßigt', 'kalt': 'Klirrende Kälte', 'heiss': 'Gluthitze'}
CLIMATE_NOTES = {'mild': '', 'kalt': 'klirrende Kälte', 'heiss': 'Gluthitze'}
ALTITUDES = ('normal', 'hoch', 'gewohnt')
ALTITUDE_LABELS = {'normal': 'Flachland', 'hoch': 'Große Höhe', 'gewohnt': 'Große Höhe, eingewöhnt'}
COLD_DC = 10
HEAT_DC, HEAT_STEP = 5, 1


# -- Wetter -------------------------------------------------------------------------------------------------------
def normalize_weather(value):
    """Wetter aus Kartendaten prüfen: bekannte Schlüssel in fester Reihenfolge."""
    if not isinstance(value, (list, tuple)):
        return []
    return [key for key in WEATHER if key in value]


def weather(map_data):
    return normalize_weather((map_data or {}).get('weather') if isinstance(map_data, dict) else None)


def windy(map_data):
    return WIND in weather(map_data)


def rainy(map_data):
    return RAIN in weather(map_data)


def douses(map_data):
    """Löscht das Wetter offene Flammen?"""
    return bool(weather(map_data))


def weather_text(map_data):
    keys = weather(map_data)
    return ', '.join(WEATHER_LABELS[k] for k in keys) if keys else 'Ruhig'


def weather_short(map_data):
    keys = weather(map_data)
    return ', '.join(WEATHER_SHORT[k] for k in keys) if keys else 'ruhig'


def weather_rules(map_data):
    """Regeltexte des aktuellen Wetters (für Ansehen und Hilfe)."""
    return [f'{WEATHER_LABELS[k]}: {WEATHER_HINTS[k]}.' for k in weather(map_data)]


def open_flame(name):
    return str(name or '') in OPEN_FLAMES


# -- Eis ----------------------------------------------------------------------------------------------------------
def ice_block(pos):
    """3 × 3 m großer Abschnitt dünnen Eises, zu dem das Feld gehört."""
    return int(pos[0]) // ICE_BLOCK, int(pos[1]) // ICE_BLOCK


def ice_tolerance(rng=random):
    """Tragkraft eines Abschnitts dünnen Eises in kg: 3W10 × 5."""
    return sum(rng.randint(1, 10) for _ in range(ICE_DICE)) * ICE_KG


def body_kg(size, hero=False, carried=0.0):
    """Gewicht einer Figur in kg: Helden nach Körper und Gepäck, sonst nach Größe."""
    if hero and size in HERO_KG:
        return HERO_KG[size] + max(0.0, float(carried or 0))
    return BODY_KG.get(size, BODY_KG['Medium'])


def chill_rounds(con_score):
    """Runden im eiskalten Wasser ohne Folgen: Konstitutionswert in Minuten."""
    try:
        score = int(con_score)
    except (TypeError, ValueError):
        score = 10
    return max(1, score) * ROUNDS_PER_MINUTE


def chill_due(rounds, con_score):
    """Ist nach ``rounds`` Runden im eiskalten Wasser ein Rettungswurf fällig? (jede volle Minute danach)"""
    over = int(rounds) - chill_rounds(con_score)
    return over > 0 and over % ROUNDS_PER_MINUTE == 0


# -- Reisen -------------------------------------------------------------------------------------------------------
def heat_dc(hour):
    """SG gegen Gluthitze in der ``hour``-ten Stunde (1 = erste): 5, dann +1 je Stunde."""
    return HEAT_DC + HEAT_STEP * (max(1, int(hour)) - 1)


def march_hours(hours, altitude):
    """Stunden, die für den Gewaltmarsch zählen: in großer Höhe doppelt."""
    return hours * 2 if altitude == 'hoch' else hours
