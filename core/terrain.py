"""Gelände nach SRD 5.1, ohne Kivy: schwieriges Gelände, tiefes Wasser, Gruben und Abgründe, Stürze, Atem.

Feldmaterialien (tile['style'], core/tile_sprites.py) mit Regelwirkung:
  wasser, geroell, schlamm, dickicht   schwieriges Gelände: jedes Feld kostet doppelte Bewegung
  tiefwasser                           tiefes Wasser: ohne Schwimmbewegung kostet jedes Feld doppelt; wer darin ist,
                                       ist untergetaucht (Unterwasserkampf, Resistenz gegen Feuer, Luft anhalten)
  grube, abgrund                       3 m bzw. 30 m tief: nur Fliegende ziehen darüber. Wer hineingestoßen wird oder
                                       darüber den Flug verliert, stürzt (1W6 Wucht je 3 m, danach liegend)
  tiefschnee, eis                      schwieriges Gelände; auf glattem Eis droht Ausrutschen (core/environment.py)
  duennes_eis                          bricht unter zu viel Gewicht, darunter eiskaltes Wasser
  eiswasser                            tiefes, eiskaltes Wasser (nach KON-Wert Minuten droht Erschöpfung)
Spinnweben (Möbelstück 'webs', core/hazards.py) sind ebenfalls schwieriges Gelände, außer für Spinnen.
Zauberflächen mit schwierigem Gelände stehen in DIFFICULT_ZONES (Faktor je Feld). Ein Bewegungsprofil (profile_for)
beschreibt, was eine Figur kann; Host und Spielergerät rechnen damit dieselben Wegkosten (utils/map_actions.py).
"""
from utils.map_templates import tile_blocks

DIFFICULT_STYLES = ('wasser', 'geroell', 'schlamm', 'dickicht', 'tiefschnee', 'eis')
WATER_STYLES = ('tiefwasser', 'eiswasser')
WINTER_STYLES = ('tiefschnee', 'eis')  # Stiefel der Winterlande: kein schwieriges Gelände
THIN_ICE = 'duennes_eis'
PITS = {'grube': 3, 'abgrund': 30}  # Tiefe in Metern
CLIMB_OUT = 4  # aus einer 3-m-Grube klettern: 3 m Klettern zählen doppelt (4 Felder)
DIFFICULT_ZONES = {'Netz': 2, 'Graupelsturm': 2, 'Schwarze Tentakel': 2, 'Insektenplage': 2, 'Stachelwuchs': 2,
                   'Erdbeben': 2, 'Klingenschranke': 2, 'Dornenwand': 4}
HINDER_ZONES = ('Geisterwächter',)  # halbe Bewegung, aber nur für Gegner des Zaubernden
METERS_PER_DIE = 3  # 1W6 je 10 Fuß
MAX_FALL_DICE = 20
GROUNDED = ('prone', 'grappled', 'restrained', 'paralyzed', 'stunned', 'unconscious', 'petrified', 'incapacitated')
# Waffen ohne Nachteil unter Wasser (deutsche Namen der Helden, englische aus den Werteblöcken der Gegner)
UNDERWATER_MELEE = ('Dolch', 'Wurfspeer', 'Kurzschwert', 'Speer', 'Dreizack',
                    'Dagger', 'Javelin', 'Shortsword', 'Spear', 'Trident')
UNDERWATER_RANGED = ('Leichte Armbrust', 'Schwere Armbrust', 'Handarmbrust', 'Netz', 'Wurfspeer', 'Speer', 'Dreizack',
                     'Wurfpfeil', 'Light Crossbow', 'Heavy Crossbow', 'Hand Crossbow', 'Net', 'Javelin', 'Spear',
                     'Trident', 'Dart')
NO_BREATH_TYPES = ('undead', 'construct')


# -- Felder -------------------------------------------------------------------------------------------------------
def style(tile):
    if not isinstance(tile, dict) or tile.get('type') == 'Wall':
        return None
    value = tile.get('style')
    return value if isinstance(value, str) else None


def pit_depth(tile):
    return PITS.get(style(tile), 0)


def is_pit(tile):
    return pit_depth(tile) > 0


def deep_water(tile):
    return style(tile) in WATER_STYLES


def difficult_style(tile):
    return style(tile) in DIFFICULT_STYLES


def thin_ice(tile):
    return style(tile) == THIN_ICE


def webs(tile):
    from core import hazards
    return hazards.at(tile) == hazards.WEBS


def special(tile):
    """Hat das Feld eine Geländeregel? (für „Ansehen“)"""
    return difficult_style(tile) or deep_water(tile) or is_pit(tile) or thin_ice(tile)


def describe(tile):
    """Kurzer Regeltext zum Gelände eines Feldes oder ''."""
    from core.tile_sprites import FLOOR_STYLES
    key = style(tile)
    label = FLOOR_STYLES.get(key, '')
    if key == 'eis':
        return (f'{label}: schwieriges Gelände. Wer es in einem Zug zum ersten Mal betritt, würfelt Geschicklichkeit '
                '(Akrobatik) gegen SG 10, sonst liegt er am Boden. Stiefel der Winterlande schützen.')
    if key in DIFFICULT_STYLES:
        return f'{label}: schwieriges Gelände, jedes Feld kostet doppelte Bewegung.'
    if key == THIN_ICE:
        return (f'{label}: trägt 3W10 × 5 kg je 3 × 3 m. Wiegen die Figuren darauf mehr, bricht es, und alle darauf '
                'fallen ins eiskalte Wasser.')
    if key in WATER_STYLES:
        cold = (' Eiskalt: Nach so vielen Minuten, wie der Konstitutionswert beträgt, droht jede weitere Minute eine '
                'Stufe Erschöpfung (Konstitution SG 10; Resistenz gegen Kälte schützt).' if key == 'eiswasser' else '')
        return (f'{label}: Ohne Schwimmbewegung kostet jedes Feld doppelte Bewegung. Wer darin ist, kämpft unter '
                'Wasser (Nahkampf mit Nachteil außer mit Dolch, Wurfspeer, Kurzschwert, Speer oder Dreizack), ist '
                'resistent gegen Feuer und hält die Luft an.' + cold)
    if key in PITS:
        depth = PITS[key]
        dice = fall_dice(depth)
        climb = ('Herausklettern kostet 6 m Bewegung.' if depth <= PITS['grube']
                 else 'Herausklettern geht nicht ohne Hilfe der Spielleitung.')
        return (f'{label}: {depth} m tief. Nur Fliegende ziehen darüber. Wer hineinfällt, nimmt {dice}W6 '
                f'Wuchtschaden und liegt am Boden. {climb}')
    return ''


# -- Bewegungsprofil ----------------------------------------------------------------------------------------------
def flies(figure):
    """Kann die Figur fliegen? (Zauber Fliegen oder Gasförmige Gestalt, Flugbewegung, Tiergestalt mit Flügeln)"""
    from core import class_features as cf
    if cf.flying(figure) or bool(getattr(figure, 'flies', False)):
        return True
    return bool((cf.beast_data(figure) or {}).get('flies'))


def magic_flight(figure):
    """Fliegt die Figur durch Magie (Zauber Fliegen, Gasförmige Gestalt)? Nur das geht bei starkem Wind."""
    from core import class_features as cf
    return cf.flying(figure)


def wind_grounded(figure, weather=()):
    """Hält starker Wind die Figur am Boden? (Flügel statt Magie)"""
    from core import environment
    return environment.WIND in (weather or ()) and flies(figure) and not magic_flight(figure)


def airborne(figure):
    """Ist die Figur gerade in der Luft? Wer liegt, gepackt oder außer Gefecht ist, stürzt ab (außer Gasförmige
    Gestalt, die schwebt)."""
    from core import class_features as cf, conditions
    if not flies(figure):
        return False
    if cf.effect(figure, cf.GASEOUS) is not None:
        return True
    keys = conditions.active_keys(figure)
    return not any(key in keys for key in GROUNDED) and conditions.speed_factor(figure) > 0


def swims(figure):
    """Schwimmbewegung: Gegner mit Schwimmen, Tiergestalt, Ring des Schwimmens, Umhang des Mantarochens."""
    from core import class_features as cf, items
    from core.character import Character
    if getattr(figure, 'swims', False) or (cf.beast_data(figure) or {}).get('swims'):
        return True
    return isinstance(figure, Character) and items.has_flag(figure, 'swim')


def free_moving(figure):
    """Bewegungsfreiheit (Zauber) oder Ring der Bewegungsfreiheit: schwieriges Gelände kostet nichts extra."""
    from core import class_features as cf, items
    from core.character import Character
    return cf.effect(figure, cf.FREEDOM) is not None or (isinstance(figure, Character)
                                                         and items.has_flag(figure, 'free_movement'))


def land_stride(figure):
    """Schritt des Landes: Druide (Zirkel des Landes) ab Stufe 6, Waldläufer ab Stufe 8."""
    from core import class_features as cf
    from core.character import Character
    if not isinstance(figure, Character):
        return False
    return cf.has_sub(figure, cf.DRUID, 'land', 6) or cf.level_in(figure, cf.RANGER) >= 8


def water_walking(figure):
    from core import class_features as cf
    return cf.effect(figure, cf.WATER_WALK) is not None


def breathes_water(figure):
    """Muss die Figur unter Wasser nicht die Luft anhalten? Wasseratmung (Zauber, Trank, Umhang des Mantarochens),
    Wassertiere (Schwimmbewegung), Untote und Konstrukte."""
    from core import class_features as cf, items
    from core.character import Character
    if cf.effect(figure, cf.WATER_BREATHING) is not None:
        return True
    if isinstance(figure, Character):
        return items.has_flag(figure, 'water_breathing') or bool((cf.beast_data(figure) or {}).get('swims'))
    return bool(getattr(figure, 'swims', False)) or getattr(figure, 'creature_type', '') in NO_BREATH_TYPES


def winter_walk(figure):
    """Stiefel der Winterlande: Eis und tiefer Schnee behindern nicht."""
    from core import items
    from core.character import Character
    return isinstance(figure, Character) and items.has_flag(figure, 'ice_walk')


def profile_for(figure, hindered=(), weather=()):
    """Bewegungsprofil: air (fliegt), swim (Schwimmbewegung), easy_swim (Schwimmen ohne Mehrkosten), free
    (Bewegungsfreiheit), stride (Schritt des Landes), water_walk, ice (Stiefel der Winterlande), hindered (Zaubernde,
    deren Geisterwächter bremsen). ``weather``: Wetter der Karte (core/environment.py); starker Wind hält Flügel am
    Boden."""
    from core import items
    from core.character import Character
    out = {}
    if airborne(figure) and not wind_grounded(figure, weather):
        out['air'] = True
    swim, free = swims(figure), free_moving(figure)
    if swim:
        out['swim'] = True
    if swim or free_spell(figure) or (isinstance(figure, Character) and items.has_flag(figure, 'swim_easy')):
        out['easy_swim'] = True  # Handschuhe des Schwimmens und Kletterns, Bewegungsfreiheit
    if free:
        out['free'] = True
    if land_stride(figure):
        out['stride'] = True
    if water_walking(figure):
        out['water_walk'] = True
    if winter_walk(figure):
        out['ice'] = True
    from core import hazards
    if hazards.web_walker(figure):
        out['web'] = True  # Spinnen bleiben in Spinnweben nicht hängen
    if hindered:
        out['hindered'] = sorted(hindered)
    return out


def free_spell(figure):
    """Nur der Zauber Bewegungsfreiheit hebt auch die Nachteile unter Wasser auf (nicht der Ring)."""
    from core import class_features as cf
    return cf.effect(figure, cf.FREEDOM) is not None


# -- Wegkosten ----------------------------------------------------------------------------------------------------
def zone_costs(map_data, profile=None):
    """{Feld: Faktor} der Zauberflächen mit schwierigem Gelände für dieses Profil."""
    from core import zones
    profile = profile or {}
    if profile.get('free'):
        return {}
    hindered = set(profile.get('hindered') or ())
    out = {}
    for zone in zones.map_zones(map_data):
        spell = zone.get('spell')
        factor = DIFFICULT_ZONES.get(spell, 1)
        if spell in HINDER_ZONES and zone.get('by') in hindered:
            factor = max(factor, 2)
        if factor <= 1:
            continue
        for pos in zones.zone_tiles(map_data, zone):
            out[tuple(pos)] = max(out.get(tuple(pos), 1), factor)
    return out


class Costs:
    """Wegkosten eines Bewegungsprofils auf einer Karte (einmal je Wegsuche aufbauen)."""

    def __init__(self, map_data, profile=None):
        self.tiles = (map_data or {}).get('tiles') or {}
        self.profile = profile or {}
        self.zones = zone_costs(map_data, self.profile)
        self.avoid = set(self.profile.get('avoid') or ())  # entdeckte Fallen meiden (core/game_traps.py)
        self.through = {tuple(p) for p in self.profile.get('through') or ()}  # Überrennen, Durchschlüpfen

    def step(self, src, dst):
        """Bewegung (Felder) für den Schritt src → dst zwischen Nachbarfeldern, None wenn er nicht geht."""
        tile = self.tiles.get(dst)
        if not isinstance(tile, dict) or dst in self.avoid:
            return None
        crowded = tile_blocks(tile)
        if crowded and not (dst in self.through and not tile_blocks(dict(tile, object=None))):
            return None  # nur die Figur selbst darf man durchqueren, nicht Wand oder Möbel
        p = self.profile
        air = p.get('air')
        if not air:
            here, there = pit_depth(self.tiles.get(src)), pit_depth(tile)
            if there and not here:
                return None  # niemand springt freiwillig in eine Grube
            if here and not there:
                if here > PITS['grube']:
                    return None  # aus dem Abgrund kommt man nicht allein heraus
                return CLIMB_OUT
        factor = 1
        ground = not air and not (p.get('water_walk') and style(tile) in ('wasser',) + WATER_STYLES)
        if ground and difficult_style(tile) and not (p.get('free') or p.get('stride')
                                                     or (p.get('ice') and style(tile) in WINTER_STYLES)):
            factor = 2
        if ground and not (p.get('web') or p.get('free')) and webs(tile):
            factor = 2  # Spinnweben (core/hazards.py)
        factor = max(factor, self.zones.get(tuple(dst), 1))
        if ground and deep_water(tile) and not p.get('easy_swim'):
            factor += 1  # Schwimmen ohne Schwimmbewegung
        if crowded:
            factor = max(factor, 2)  # das Feld einer anderen Kreatur zählt als schwieriges Gelände
        return factor

    def walk(self, path):
        """Gesamtkosten eines Wegs (Liste von Feldern), None wenn ein Schritt nicht geht."""
        total = 0
        for src, dst in zip(path, path[1:]):
            cost = self.step(src, dst)
            if cost is None:
                return None
            total += cost
        return total


def uniform(map_data, profile=None):
    """Kostet jedes Feld gleich viel? Dann reicht die einfache Breitensuche."""
    tiles = (map_data or {}).get('tiles') or {}
    if any(special(tile) for tile in tiles.values()):
        return False
    return not zone_costs(map_data, profile)


# -- Sturz und Atem -----------------------------------------------------------------------------------------------
def fall_dice(meters):
    """W6 für einen Sturz: 1W6 je 3 m, höchstens 20W6."""
    try:
        meters = int(meters)
    except (TypeError, ValueError):
        return 0
    return max(0, min(MAX_FALL_DICE, meters // METERS_PER_DIE))


def breath_rounds(con_mod):
    """Luft anhalten: 1 + Konstitutionsmodifikator Minuten, mindestens 30 Sekunden (Runden à 6 Sekunden)."""
    return max(5, (1 + int(con_mod)) * 10)


def choke_rounds(con_mod):
    """Danach überlebt man noch so viele Runden wie der Konstitutionsmodifikator, mindestens eine."""
    return max(1, int(con_mod))


def underwater_weapon(info, ranged):
    """Geht die Waffe unter Wasser ohne Nachteil? (Grundname oder Anfang des Angriffsnamens)"""
    names = UNDERWATER_RANGED if ranged else UNDERWATER_MELEE
    base = str((info or {}).get('base') or (info or {}).get('name') or '').casefold()
    return any(base == name.casefold() or base.startswith(name.casefold() + ' ') for name in names)
