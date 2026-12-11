"""Klassenmerkmale im Kampf nach SRD 5.1: Ressourcen, Zusatzangriffe, Kampfstile, Unterklassen und Klassenaktionen.

Reine Logik ohne Kivy. Verbrauchte Ressourcen stehen in ``Character.used_resources`` ({Schlüssel: Anzahl}).
Das Maximum ergibt sich immer aus Klasse und Stufe, damit ein Stufenaufstieg nichts durcheinanderbringt.
Zeitlich begrenzte Merkmale (Kampfrausch, Ausweichen, Rücksichtsloser Angriff, Bardeninspiration) liegen
als Wirkung mit dem Feld ``feature`` in ``Character.active_effects`` und laufen dort wie Tränke ab.

Mehrfachklassen: ``char_class`` ist die erste Klasse, ``multiclass`` hält weitere Klassen mit ihren Stufen,
``level`` ist die Gesamtstufe. Merkmale richten sich nach der Stufe in der jeweiligen Klasse (``level_in``).
Unterklassen stehen in ``subclasses`` ({Klasse: Schlüssel}), weitere Wahlen in ``class_choices``.
"""
import math
import random
import re

from core import conditions

BARBARIAN, BARD, CLERIC, DRUID = 'Barbar', 'Barde', 'Kleriker', 'Druide'
FIGHTER, MONK, PALADIN, RANGER = 'Kämpfer', 'Mönch', 'Paladin', 'Waldläufer'
ROGUE, SORCERER, WARLOCK, WIZARD = 'Schurke', 'Zauberer', 'Hexenmeister', 'Magier'
_ENGLISH = {'Barbarian': BARBARIAN, 'Bard': BARD, 'Cleric': CLERIC, 'Druid': DRUID, 'Fighter': FIGHTER,
            'Monk': MONK, 'Paladin': PALADIN, 'Ranger': RANGER, 'Rogue': ROGUE, 'Sorcerer': SORCERER,
            'Warlock': WARLOCK, 'Wizard': WIZARD}

# Kampfstile: gespeichert wird der englische Schlüssel aus fighting_styles.json
ARCHERY, DEFENSE, DUELING, GREAT_WEAPON = 'Archery', 'Defense', 'Dueling', 'Great Weapon Fighting'
TWO_WEAPON, PROTECTION = 'Two-Weapon Fighting', 'Protection'
STYLE_NAMES = {ARCHERY: 'Bogenschießen', DEFENSE: 'Verteidigung', DUELING: 'Duellieren',
               GREAT_WEAPON: 'Kampf mit großen Waffen', PROTECTION: 'Schutz',
               TWO_WEAPON: 'Kampf mit zwei Waffen'}
CLASS_STYLES = {FIGHTER: (ARCHERY, DEFENSE, DUELING, GREAT_WEAPON, PROTECTION, TWO_WEAPON),
                PALADIN: (DEFENSE, DUELING, GREAT_WEAPON, PROTECTION),
                RANGER: (ARCHERY, DEFENSE, DUELING, TWO_WEAPON)}

SHORT, LONG = 'short', 'long'
RESOURCES = {  # Schlüssel: (Anzeige, Erholung)
    'second_wind': ('Zweite Luft', SHORT),
    'action_surge': ('Aktionsschub', SHORT),
    'indomitable': ('Unbezwingbar', LONG),
    'rage': ('Kampfrausch', LONG),
    'ki': ('Ki-Punkte', SHORT),
    'bardic': ('Bardeninspiration', LONG),
    'channel': ('Göttliche Macht kanalisieren', SHORT),
    'lay_on_hands': ('Handauflegen (TP)', LONG),
    'sorcery': ('Zauberpunkte', LONG),
    'arcane_recovery': ('Arkane Erholung', LONG),
    'natural_recovery': ('Natürliche Erholung', LONG),
    'wholeness': ('Ganzheit des Körpers', LONG),
    'dark_luck': ('Glück des Dunklen', SHORT),
    'hurl': ('Durch die Hölle schleudern', LONG),
    'relentless': ('Unermüdlicher Kampfrausch (Versuche)', SHORT),
    'wild_shape': ('Tiergestalt', SHORT),
    # Volksmerkmale (core/race_traits.py)
    'breath': ('Odemwaffe', SHORT),
    'orc_endurance': ('Unerbittliche Ausdauer', LONG),
    'race_spell_3': ('Volkszauber ab Stufe 3', LONG),
    'race_spell_5': ('Volkszauber ab Stufe 5', LONG),
}
RACE_RESOURCES = ('breath', 'orc_endurance', 'race_spell_3', 'race_spell_5')
HIDDEN_RESOURCES = ('relentless',)  # Zähler, keine Einsätze
# Markierungen in active_effects (siehe utils/formats.py)
RAGE, DODGE, RECKLESS, BARDIC, SACRED, AFFINITY = 'rage', 'dodge', 'reckless', 'bardic', 'sacred', 'affinity'
BLESSED, SHIELD_OF_FAITH = 'blessed', 'shield_of_faith'  # Verstärkungen aus Zaubern (SPELL_BUFFS)
MAGE_ARMOR, BLUR, MIRROR, HEROISM, HASTE = 'mage_armor', 'blur', 'mirror_image', 'heroism', 'haste'
MAGIC_WEAPON, DIVINE_FAVOR, HUNTERS_MARK, INVISIBILITY = 'magic_weapon', 'divine_favor', 'hunters_mark', 'invisibility'
SHIELD_SPELL = 'shield_spell'  # Schild: Reaktion, +5 RK bis zum eigenen nächsten Zug
DARKVISION, TRUESIGHT, SEE_INVISIBLE = 'darkvision', 'truesight', 'see_invisible'  # Sicht aus Zaubern
LIGHT_ITEM, LIGHT_SPELL = 'light_item', 'light_spell'  # Fackel, Laterne, Kerze bzw. Zauber Licht (core/light.py)
SUSTAIN = 'sustain'  # Zauber, den der Zaubernde in späteren Zügen weiterführt (Mondstrahl, Geisterwaffe …)
# Heilung und Schutz (Beistand, Todesschutz, Steinhaut, Schutzbund, Heiligtum …)
AID, REGENERATE, DEATH_WARD, BEACON = 'aid', 'regenerate', 'death_ward', 'beacon'
BARKSKIN, STONESKIN, ENERGY_WARD, FIRE_SHIELD = 'barkskin', 'stoneskin', 'energy_ward', 'fire_shield'
FREEDOM, WARDING_BOND, SANCTUARY, PROT_EVIL = 'freedom', 'warding_bond', 'sanctuary', 'prot_evil'
HOLY_AURA, FORESIGHT, RESISTANCE, POISON_WARD = 'holy_aura', 'foresight', 'resistance', 'poison_ward'
# Kampfverstärkungen (Wahrer Schlag, Shillelagh, Langschritt, Blinzeln, Fliegen …)
TRUE_STRIKE, SHILLELAGH, GREATER_INVISIBILITY = 'true_strike', 'shillelagh', 'greater_invisibility'
LONGSTRIDER, RETREAT, BLINK, BRANDING, FLY = 'longstrider', 'retreat', 'blink', 'branding', 'fly'
DISPEL_EVIL = 'dispel_evil'  # Böses und Gutes bannen
# Letzte Kampfzauber (Heldenmahl, Gedankenleere, Fähigkeit verbessern, Gasförmige Gestalt, Ätherischsein, Zeitstopp)
HEROES_FEAST, MIND_BLANK, ENHANCE, GASEOUS = 'heroes_feast', 'mind_blank', 'enhance', 'gaseous'
ETHEREAL, TIME_STOP = 'ethereal', 'time_stop'
WATER_BREATHING, WATER_WALK = 'water_breathing', 'water_walk'  # Gelände (core/terrain.py)
MOUNTED = 'mounted'  # sitzt auf einem Reittier (core/game_mounts.py)
MARKERS = (RAGE, DODGE, RECKLESS, BARDIC, SACRED, AFFINITY, BLESSED, SHIELD_OF_FAITH, MAGE_ARMOR, BLUR, MIRROR,
           HEROISM, HASTE, MAGIC_WEAPON, DIVINE_FAVOR, HUNTERS_MARK, SHIELD_SPELL, DARKVISION, TRUESIGHT,
           SEE_INVISIBLE, LIGHT_ITEM, LIGHT_SPELL, SUSTAIN, AID, REGENERATE, DEATH_WARD, BEACON, BARKSKIN, STONESKIN,
           ENERGY_WARD, FIRE_SHIELD, FREEDOM, WARDING_BOND, SANCTUARY, PROT_EVIL, HOLY_AURA, FORESIGHT, RESISTANCE,
           POISON_WARD, TRUE_STRIKE, SHILLELAGH, GREATER_INVISIBILITY, LONGSTRIDER, RETREAT, BLINK, BRANDING, FLY,
           DISPEL_EVIL, HEROES_FEAST, MIND_BLANK, ENHANCE, GASEOUS, ETHEREAL, TIME_STOP, WATER_BREATHING, WATER_WALK,
           MOUNTED)
DISPEL_EVIL_TYPES = ('celestial', 'elemental', 'fey', 'fiend', 'undead')
SHILLELAGH_WEAPONS = re.compile(r'(^|\s)(Keule|Kampfstab)(\s|$)')
LONGSTRIDER_TILES = 2  # Langschritt: +3 m
FLY_TILES = 12  # Fliegen: 18 m
GASEOUS_TILES = 2  # Gasförmige Gestalt: fliegt mit 3 m
GASEOUS_SAVES = ('Stärke', 'Geschicklichkeit', 'Konstitution')
BLINK_AWAY = 11  # Blinzeln: ab diesem W20-Wurf am Zugende auf der Ätherebene
# Schutz vor Bösem und Gutem: Angriffe dieser Kreaturen haben Nachteil
PROT_EVIL_TYPES = ('aberration', 'celestial', 'elemental', 'fey', 'fiend', 'undead')
FREEDOM_BLOCKS = ('paralyzed', 'restrained', 'grappled')  # Bewegungsfreiheit
FIRE_SHIELD_OPTIONS = {'warm': ('Kälte', 'Feuer'), 'kalt': ('Feuer', 'Kälte')}  # Resistenz, Schaden für Angreifer
FONT_COST = {1: 2, 2: 3, 3: 5, 4: 6, 5: 7}  # Flexibles Wirken: Zauberpunkte je Zauberplatz
PHYSICAL = ('Wucht', 'Stich', 'Hieb')

ACTION, BONUS, FREE, ATTACK = 'Aktion', 'Bonusaktion', 'frei', 'Angriff'


def class_of(figure):
    cls = str(getattr(figure, 'char_class', '') or '')
    return _ENGLISH.get(cls, cls)


def level_of(figure):
    try:
        return max(1, min(20, int(getattr(figure, 'level', 1) or 1)))
    except (TypeError, ValueError):
        return 1


def is_hero(figure):
    return hasattr(figure, 'char_class') and hasattr(figure, 'hit_points')


def class_levels(figure):
    """{Klasse: Stufe}: erste Klasse zuerst, danach weitere Klassen (Mehrfachklassen)."""
    if not is_hero(figure):
        return {}
    primary = class_of(figure)
    extra = {}
    raw = getattr(figure, 'multiclass', None)
    if isinstance(raw, dict):
        for cls, lvl in raw.items():
            name = _ENGLISH.get(str(cls), str(cls))
            if name and name != primary and type(lvl) is int and 1 <= lvl <= 19:
                extra[name] = lvl
    main = level_of(figure) - sum(extra.values())
    out = {primary: max(1, main)}
    out.update(extra)
    return out


def level_in(figure, cls):
    return class_levels(figure).get(cls, 0)


def subclass(figure, cls):
    subs = getattr(figure, 'subclasses', None)
    return str(subs.get(cls, '') or '') if isinstance(subs, dict) else ''


def has_sub(figure, cls, key, level=1):
    return subclass(figure, cls) == key and level_in(figure, cls) >= level


def choice(figure, key, default=None):
    data = getattr(figure, 'class_choices', None)
    if not isinstance(data, dict):
        return default
    value = data.get(key, default)
    return default if value is None else value


def styles(figure):
    """Alle Kampfstile: der erste (``fighting_style``) und weitere (Champion, Mehrfachklassen)."""
    out = []
    first = getattr(figure, 'fighting_style', None)
    if first:
        out.append(first)
    for style in choice(figure, 'styles', []) or []:
        if style not in out:
            out.append(style)
    return out


def has_feat(figure, key):
    return key in (getattr(figure, 'feats', None) or [])


def invocation(figure, key):
    return level_in(figure, WARLOCK) >= 2 and key in (choice(figure, 'invocations', []) or [])


def pact(figure):
    return choice(figure, 'pact', '') if level_in(figure, WARLOCK) >= 3 else ''


def dragon_type(figure):
    """Schadensart des Drachenvorfahren (Drachenblutlinie) oder ''."""
    if not has_sub(figure, SORCERER, 'draconic'):
        return ''
    from core.subclasses import DRAGONS
    return DRAGONS.get(choice(figure, 'dragon', ''), '')


def _mod(figure, ability):
    return ((getattr(figure, 'abilities', None) or {}).get(ability, 10) - 10) // 2


def proficiency(figure):
    return (level_of(figure) - 1) // 4 + 2


# -- Zusatzangriffe und Würfel ----------------------------------------------------------
def attacks_per_action(figure):
    """Angriffe je Angriffsaktion: Zusätzlicher Angriff ab Stufe 5 (Kämpfer 11: 3, Kämpfer 20: 4).

    Mehrere Klassen mit Zusätzlichem Angriff zählen nicht zusammen; Durstige Klinge gilt wie ein Zusätzlicher Angriff."""
    if not is_hero(figure):
        return 1
    if wild_shape(figure):  # Mehrfachangriff des Tiers
        return max(1, int((beast_data(figure) or {}).get('actions_per_turn', 1) or 1))
    fighter = level_in(figure, FIGHTER)
    count = 4 if fighter >= 20 else 3 if fighter >= 11 else 2 if fighter >= 5 else 1
    if any(level_in(figure, cls) >= 5 for cls in (BARBARIAN, MONK, PALADIN, RANGER)):
        count = max(count, 2)
    if invocation(figure, 'thirsting_blade') and pact(figure) == 'blade' and level_in(figure, WARLOCK) >= 5:
        count = max(count, 2)
    return count


def martial_die(level):
    return 4 if level < 5 else 6 if level < 11 else 8 if level < 17 else 10


def rage_bonus(level):
    return 2 if level < 9 else 3 if level < 16 else 4


def rage_uses(level):
    return 2 if level < 3 else 3 if level < 6 else 4 if level < 12 else 5 if level < 17 else 6 if level < 20 else 99


def bardic_die(level):
    return 6 if level < 5 else 8 if level < 10 else 10 if level < 15 else 12


def song_die(level):
    return 0 if level < 2 else 6 if level < 9 else 8 if level < 13 else 10 if level < 17 else 12


def sneak_dice(figure):
    rogue = level_in(figure, ROGUE)
    return (rogue + 1) // 2 if rogue else 0


def brutal_dice(figure):
    lvl = level_in(figure, BARBARIAN)
    return 3 if lvl >= 17 else 2 if lvl >= 13 else 1 if lvl >= 9 else 0


def smite_dice(slot_level, undead_or_fiend=False):
    """Göttlicher Schlag: 2W8 auf Grad 1, +1W8 je Grad darüber (höchstens 5W8), +1W8 gegen Untote und Unholde."""
    return min(5, 1 + int(slot_level)) + (1 if undead_or_fiend else 0)


def crit_threshold(figure):
    """Ab welchem W20 ein Waffenangriff kritisch ist (Champion 19, ab Stufe 15 18)."""
    if has_sub(figure, FIGHTER, 'champion', 15):
        return 18
    if has_sub(figure, FIGHTER, 'champion', 3):
        return 19
    return 20


def ki_dc(figure):
    return 8 + proficiency(figure) + _mod(figure, 'Weisheit')


def channel_dc(figure, cls=CLERIC):
    """SG von Göttliche Macht kanalisieren: Zauber-SG der Klasse (Kleriker Weisheit, Paladin Charisma)."""
    return 8 + proficiency(figure) + _mod(figure, 'Charisma' if cls == PALADIN else 'Weisheit')


def presence_dc(figure):
    """Einschüchternde Präsenz: SG 8 + Übung + Charisma."""
    return 8 + proficiency(figure) + _mod(figure, 'Charisma')


def destroy_undead_cr(figure):
    """Untote zerstören: höchster HG, der sofort vergeht (Kleriker 5/8/11/14/17)."""
    lvl = level_in(figure, CLERIC)
    for need, cr in ((17, 4), (14, 3), (11, 2), (8, 1), (5, 0.5)):
        if lvl >= need:
            return cr
    return None


def evasion(figure):
    if not is_hero(figure):
        return False
    return (level_in(figure, ROGUE) >= 7 or level_in(figure, MONK) >= 7
            or (level_in(figure, RANGER) >= 15 and has_sub(figure, RANGER, 'hunter')
                and choice(figure, 'hunter_superior') == 'evasion'))


def uncanny_dodge(figure):
    if not is_hero(figure):
        return False
    return level_in(figure, ROGUE) >= 5 or (has_sub(figure, RANGER, 'hunter', 15)
                                            and choice(figure, 'hunter_superior') == 'uncanny')


def deflect_missiles(figure):
    return is_hero(figure) and level_in(figure, MONK) >= 3


def aura_of_protection(figure):
    """(Reichweite in Feldern, Bonus) der Aura des Schutzes; (0, 0) ohne Aura."""
    lvl = level_in(figure, PALADIN)
    if not is_hero(figure) or lvl < 6:
        return 0, 0
    return (6 if lvl >= 18 else 2), max(1, _mod(figure, 'Charisma'))


def aura_of_devotion(figure):
    """Reichweite der Aura der Hingabe in Feldern (0 ohne Aura)."""
    if not has_sub(figure, PALADIN, 'devotion', 7):
        return 0
    return 6 if level_in(figure, PALADIN) >= 18 else 2


def jack_of_all_trades(figure):
    return is_hero(figure) and level_in(figure, BARD) >= 2


def athlete_bonus(figure):
    """Bemerkenswerter Athlet (Champion 7): halbe Übung aufgerundet."""
    return math.ceil(proficiency(figure) / 2) if has_sub(figure, FIGHTER, 'champion', 7) else 0


def expertise(figure):
    return set(choice(figure, 'expertise', []) or [])


def speed_bonus(figure, heavy_armor=False, armor=False, shield=False):
    """Zusätzliche Felder: Schnelle Bewegung (Barbar 5) und Ungepanzerte Bewegung (Mönch 2)."""
    bonus = 0
    if level_in(figure, BARBARIAN) >= 5 and not heavy_armor:
        bonus += 2
    monk = level_in(figure, MONK)
    if monk >= 2 and not armor and not shield:
        bonus += 2 + (monk >= 6) + (monk >= 10) + (monk >= 14) + (monk >= 18)
    return bonus


def unarmored_defense(figure):
    """Attribut der Ungerüsteten Verteidigung (Barbar: Konstitution, Mönch: Weisheit) oder None.

    Bei Mehrfachklassen gilt nur die zuerst erhaltene."""
    for cls in class_levels(figure):
        if cls == BARBARIAN:
            return 'Konstitution'
        if cls == MONK:
            return 'Weisheit'
    return None


def natural_armor(figure):
    """Grund-RK ohne Rüstung: 13 (Drakonische Widerstandskraft, Rüstung der Schatten) oder 0."""
    if has_sub(figure, SORCERER, 'draconic') or invocation(figure, 'armor_shadows'):
        return 13
    return 0


def hp_bonus(figure):
    """Zusätzliche maximale TP aus Merkmalen: Drakonische Widerstandskraft (+1 je Zaubererstufe).
    Zwergische Zähigkeit (Volk) zählt Character.sync_race getrennt mit."""
    return level_in(figure, SORCERER) if has_sub(figure, SORCERER, 'draconic') else 0


def damage_resistances(figure):
    """Resistenzen aus Klassenmerkmalen: Teuflische Zähigkeit (Unhold 10)."""
    found = set()
    if has_sub(figure, WARLOCK, 'fiend', 10) and choice(figure, 'fiend_resist'):
        found.add(choice(figure, 'fiend_resist'))
    return found


def damage_immunities(figure):
    """Immunitäten aus Klassenmerkmalen: Schutz der Natur (Zirkel des Landes 10) gegen Gift."""
    return {'Gift'} if has_sub(figure, DRUID, 'land', 10) else set()


def condition_immunities(figure):
    """Zustände, die gerade nicht wirken: Gift (Schutz der Natur), im Kampfrausch des Berserkers bezaubert und
    verängstigt."""
    found = set()
    if has_sub(figure, DRUID, 'land', 10):
        found.add('poisoned')
    if has_sub(figure, BARBARIAN, 'berserker', 6) and raging(figure):
        found.update(('charmed', 'frightened'))
    return found


# -- Ressourcen ---------------------------------------------------------------------------
def resource_max(figure, key):
    if not is_hero(figure):
        return 0
    if key in RACE_RESOURCES:
        from core import race_traits
        return race_traits.resource_max(figure, key)
    lv = class_levels(figure)
    fighter, barbarian, monk = lv.get(FIGHTER, 0), lv.get(BARBARIAN, 0), lv.get(MONK, 0)
    if key == 'second_wind':
        return 1 if fighter else 0
    if key == 'action_surge':
        return (2 if fighter >= 17 else 1) if fighter >= 2 else 0
    if key == 'indomitable':
        return (3 if fighter >= 17 else 2 if fighter >= 13 else 1) if fighter >= 9 else 0
    if key == 'rage':
        return rage_uses(barbarian) if barbarian else 0
    if key == 'ki':
        return monk if monk >= 2 else 0
    if key == 'bardic':
        return max(1, _mod(figure, 'Charisma')) if lv.get(BARD) else 0
    if key == 'channel':  # mehrere Klassen: keine zusätzlichen Einsätze
        cleric, paladin = lv.get(CLERIC, 0), lv.get(PALADIN, 0)
        uses = (3 if cleric >= 18 else 2 if cleric >= 6 else 1) if cleric >= 2 else 0
        return max(uses, 1 if paladin >= 3 else 0)
    if key == 'lay_on_hands':
        return 5 * lv.get(PALADIN, 0)
    if key == 'sorcery':
        return lv.get(SORCERER, 0) if lv.get(SORCERER, 0) >= 2 else 0
    if key == 'arcane_recovery':
        return 1 if lv.get(WIZARD) else 0
    if key == 'natural_recovery':
        return 1 if has_sub(figure, DRUID, 'land', 2) else 0
    if key == 'wholeness':
        return 1 if has_sub(figure, MONK, 'open_hand', 6) else 0
    if key == 'dark_luck':
        return 1 if has_sub(figure, WARLOCK, 'fiend', 6) else 0
    if key == 'hurl':
        return 1 if has_sub(figure, WARLOCK, 'fiend', 14) else 0
    if key == 'relentless':
        return 30 if barbarian >= 11 else 0
    if key == 'wild_shape':
        druid = lv.get(DRUID, 0)
        return 99 if druid >= 20 else 2 if druid >= 2 else 0
    return 0


# -- Tiergestalt (Druide) ------------------------------------------------------------------
WILD_SHAPE_LIMITS = ((8, 1.0, True, True), (4, 0.5, False, True), (2, 0.25, False, False))  # Stufe, HG, Flug, Schwimmen


def beasts():
    """Alle Tiere aus den Gegnerdaten, nach Namen sortiert. Der Index ist die Option der Aktion."""
    from utils.data_manager import ENEMY_DATA
    return sorted(n for n, d in ENEMY_DATA.items() if str((d or {}).get('type', '')).lower() == 'beast')


def wild_shape_beasts(figure):
    """[(Option, Name, Daten)] der Tiere, die diese Druidenstufe annehmen darf."""
    from utils.data_manager import ENEMY_DATA
    level = level_in(figure, DRUID)
    limit = next((rule for rule in WILD_SHAPE_LIMITS if level >= rule[0]), None)
    if limit is None:
        return []
    _need, top, fly, swim = limit
    out = []
    for index, name in enumerate(beasts()):
        data = ENEMY_DATA[name]
        try:
            cr = float(data.get('cr_value', 99))
        except (TypeError, ValueError):
            continue
        if cr <= top and (fly or not data.get('flies')) and (swim or not data.get('swims')) and data.get('attacks'):
            out.append((index, name, data))
    return out


def wild_shape(figure):
    """Aktive Tiergestalt {'beast', 'hp', 'max_hp'} oder None."""
    data = getattr(figure, 'wild_shape', None)
    return data if isinstance(data, dict) and data.get('beast') else None


def beast_data(figure):
    from utils.data_manager import ENEMY_DATA
    shape = wild_shape(figure)
    return (ENEMY_DATA.get(shape['beast']) or {}) if shape else None


def beast_profile(figure, index=0, name=None):
    """Angriff der Tiergestalt für handle_attack (Werte des Tiers, ohne Waffen und Klassenboni)."""
    data = beast_data(figure) or {}
    attacks = [a for a in data.get('attacks', []) if isinstance(a, dict)]
    if not attacks:
        return None
    routine = [n for n in (data.get('routine') or []) if any(a.get('name') == n for a in attacks)]
    if name:
        chosen = next((a for a in attacks if a.get('name') == name), None)
    else:
        chosen = None
    if chosen is None:
        wanted = routine[index % len(routine)] if routine else attacks[0].get('name')
        chosen = next(a for a in attacks if a.get('name') == wanted)
    try:
        reach = max(1, int(chosen.get('range', 1) or 1))
    except (TypeError, ValueError):
        reach = 1
    return {'name': f"{wild_shape(figure)['beast']}: {chosen.get('name', 'Angriff')}",
            'damage': str(chosen.get('damage', '1d4')), 'damage_modifier': 0,
            'to_hit': int(chosen.get('to_hit', 0) or 0), 'range': reach, 'type': chosen.get('type', ''),
            'ability': 'Stärke', 'magical': False, 'finesse': False, 'ranged': reach > 2, 'melee': reach <= 2,
            'beast': True}


def _refresh_ac(figure):
    if hasattr(figure, 'calculate_armor_class'):
        figure.calculate_armor_class()


def start_wild_shape(figure, name):
    from utils.data_manager import ENEMY_DATA
    hp = max(1, int((ENEMY_DATA.get(name) or {}).get('hp', 1) or 1))
    figure.wild_shape = {'beast': name, 'hp': hp, 'max_hp': hp}
    _refresh_ac(figure)
    return hp


def end_wild_shape(figure):
    """Zurück in die eigene Gestalt. Liefert True, wenn die Figur verwandelt war."""
    if not wild_shape(figure):
        return False
    figure.wild_shape = None
    _refresh_ac(figure)
    return True


def absorb_wild_shape(figure, amount):
    """Schaden trifft zuerst die Tiergestalt; was übrig bleibt, trifft die eigene Gestalt. Liefert (Rest, Text)."""
    shape = wild_shape(figure)
    if not shape or amount <= 0:
        return amount, ''
    hp = int(shape.get('hp', 0) or 0)
    if amount < hp:
        shape['hp'] = hp - amount
        return 0, ''
    figure.wild_shape = None
    _refresh_ac(figure)
    return amount - hp, f"Tiergestalt {shape['beast']} endet"


def heal_wild_shape(figure, amount):
    """Heilung in Tiergestalt füllt deren TP auf. Liefert die geheilten TP oder None ohne Tiergestalt."""
    shape = wild_shape(figure)
    if not shape:
        return None
    before = int(shape.get('hp', 0) or 0)
    shape['hp'] = min(int(shape.get('max_hp', before) or before), before + max(0, amount))
    return shape['hp'] - before


def _used(figure):
    used = getattr(figure, 'used_resources', None)
    if not isinstance(used, dict):
        used = {}
        figure.used_resources = used
    return used


def resource_left(figure, key):
    try:
        spent = int(_used(figure).get(key, 0) or 0)
    except (TypeError, ValueError):
        spent = 0
    return max(0, resource_max(figure, key) - spent)


def resource_spent(figure, key):
    try:
        return max(0, int(_used(figure).get(key, 0) or 0))
    except (TypeError, ValueError):
        return 0


def spend(figure, key, amount=1):
    """Verbraucht ``amount``; False (ohne Änderung), wenn nicht genug übrig ist."""
    if amount <= 0 or resource_left(figure, key) < amount:
        return False
    used = _used(figure)
    used[key] = min(resource_max(figure, key), int(used.get(key, 0) or 0) + amount)
    return True


def regain(figure, key, amount):
    used = _used(figure)
    left = max(0, int(used.get(key, 0) or 0) - max(0, amount))
    if left:
        used[key] = left
    else:
        used.pop(key, None)


def recover(figure, rest):
    """Kurze oder lange Rast: passende Ressourcen zurück. Bardeninspiration ab Stufe 5 schon nach kurzer Rast."""
    used = _used(figure)
    for key in list(used):
        timing = RESOURCES.get(key, ('', LONG))[1]
        if key == 'bardic' and level_in(figure, BARD) >= 5:
            timing = SHORT
        if rest == LONG or timing == SHORT:
            used.pop(key, None)
    for key in list(used):
        if key not in RESOURCES:
            used.pop(key, None)


def resource_lines(figure):
    """[(Name, übrig, Maximum)] für den Charakterbogen."""
    out = []
    for key, (label, _rest) in RESOURCES.items():
        if key in HIDDEN_RESOURCES:
            continue
        maximum = resource_max(figure, key)
        if key in RACE_RESOURCES and maximum:
            from core import race_traits
            label = race_traits.resource_label(figure, key) or label
        if maximum and maximum < 99:
            out.append((label, resource_left(figure, key), maximum))
        elif maximum:
            out.append((label, 99, 99))
    return out


def recovery_slots(figure, budget, top=5):
    """Zauberplätze für Arkane bzw. Natürliche Erholung: zusammen höchstens ``budget`` Grade, keiner über ``top``."""
    current = {str(k): int(v) for k, v in (getattr(figure, 'current_spell_slots', None) or {}).items()}
    maximum = {str(k): int(v) for k, v in (getattr(figure, 'max_spell_slots', None) or {}).items()}
    regained = {}
    for level in range(min(top, budget), 0, -1):
        key = str(level)
        while budget >= level and current.get(key, 0) + regained.get(key, 0) < maximum.get(key, 0):
            regained[key] = regained.get(key, 0) + 1
            budget -= level
    return regained


def arcane_recovery_slots(figure):
    """Arkane Erholung: Zauberplätze mit zusammen höchstens Magierstufe/2 (aufgerundet), keiner über Grad 5."""
    return recovery_slots(figure, (level_in(figure, WIZARD) + 1) // 2)


def natural_recovery_slots(figure):
    """Natürliche Erholung: zusammen höchstens Druidenstufe/2 (aufgerundet), keiner über Grad 5."""
    return recovery_slots(figure, (level_in(figure, DRUID) + 1) // 2)


# -- Wirkungen auf Zeit ------------------------------------------------------------------
def effect(figure, marker):
    for entry in getattr(figure, 'active_effects', None) or []:
        if isinstance(entry, dict) and entry.get('feature') == marker:
            return entry
    return None


def add_effect(figure, name, marker, rounds, **extra):
    remove_effect(figure, marker)
    entry = {'name': name, 'rounds': int(rounds), 'feature': marker}
    entry.update(extra)
    figure.active_effects = list(getattr(figure, 'active_effects', None) or []) + [entry]
    return entry


def add_sustain(figure, spell, rounds, level, **extra):
    """Zauber zum Weiterführen merken (neben anderen; ein neues Wirken desselben Zaubers ersetzt den Eintrag).
    Mit 'by' endet er zusammen mit der Konzentration (end_spell_buffs)."""
    kept = [e for e in getattr(figure, 'active_effects', None) or []
            if not (isinstance(e, dict) and e.get('feature') == SUSTAIN and e.get('spell') == spell)]
    entry = {'name': spell, 'rounds': int(rounds), 'feature': SUSTAIN, 'spell': spell, 'level': int(level)}
    entry.update({k: v for k, v in extra.items() if v})
    figure.active_effects = kept + [entry]
    return entry


def sustains(figure):
    return [e for e in getattr(figure, 'active_effects', None) or []
            if isinstance(e, dict) and e.get('feature') == SUSTAIN and e.get('spell')]


def remove_effect(figure, marker):
    before = list(getattr(figure, 'active_effects', None) or [])
    kept = [e for e in before if not (isinstance(e, dict) and e.get('feature') == marker)]
    if len(kept) != len(before):
        figure.active_effects = kept
        return True
    return False


# Verstärkungen aus Zaubern (core/spells.py, kind 'buff'): Marker -> (Name, Kurzregel). Sie enden mit der
# Konzentration des Zaubernden (Einträge tragen 'spell' und 'by').
SPELL_BUFFS = {BLESSED: ('Segen', '+1W4 auf Angriffe und Rettungswürfe'),
               SHIELD_OF_FAITH: ('Schild des Glaubens', '+2 RK'),
               MAGE_ARMOR: ('Magierrüstung', 'RK 13 + GE ohne Rüstung'),
               BLUR: ('Verschwimmen', 'Angriffe gegen dich haben Nachteil'),
               MIRROR: ('Spiegelbild', 'drei Trugbilder lenken Angriffe ab'),
               HEROISM: ('Heldenmut', 'immun gegen Verängstigt, temporäre TP zu Beginn jedes Zugs'),
               HASTE: ('Hast', 'doppelte Bewegung, +2 RK, Vorteil bei GE-Rettungswürfen, eine zusätzliche Aktion'),
               MAGIC_WEAPON: ('Magische Waffe', 'Waffenangriffe +1 auf Angriff und Schaden, magisch'),
               DIVINE_FAVOR: ('Göttliche Gunst', '+1W4 gleißender Schaden mit Waffen'),
               HUNTERS_MARK: ('Zeichen des Jägers', '+1W6 Schaden mit Waffen gegen das markierte Ziel'),
               INVISIBILITY: ('Unsichtbarkeit', 'unsichtbar, bis das Ziel angreift oder zaubert'),
               DARKVISION: ('Dunkelsicht', 'Dunkelsicht 18 m'),
               TRUESIGHT: ('Wahre Sicht', 'sieht 36 m weit durch Dunkelheit, auch magische, und Unsichtbares'),
               SEE_INVISIBLE: ('Unsichtbarkeit sehen', 'sieht unsichtbare Kreaturen'),
               AID: ('Beistand', '+5 maximale und aktuelle TP'),
               REGENERATE: ('Regenerieren', '1 TP zu Beginn jedes Zugs'),
               DEATH_WARD: ('Todesschutz', 'fällt einmal auf 1 statt auf 0 TP, schützt vor sofortigem Tod'),
               BEACON: ('Leuchtfeuer der Hoffnung', 'Vorteil bei Weisheits- und Todesrettungswürfen, '
                                                    'Heilung mit Höchstwert'),
               BARKSKIN: ('Rindenhaut', 'RK mindestens 16'),
               STONESKIN: ('Steinhaut', 'resistent gegen nichtmagischen Wucht-, Stich- und Hiebschaden'),
               ENERGY_WARD: ('Schutz vor Energie', 'resistent gegen die gewählte Schadensart'),
               FIRE_SHIELD: ('Feuerschild', 'Resistenz, 2W8 Schaden für jeden, der dich aus 1,5 m im Nahkampf trifft'),
               FREEDOM: ('Bewegungsfreiheit', 'kann nicht gelähmt, festgesetzt oder gepackt werden'),
               WARDING_BOND: ('Schutzbund', '+1 RK und Rettungswürfe, Resistenz gegen jeden Schaden; der Zaubernde '
                                            'erleidet denselben Schaden'),
               SANCTUARY: ('Heiligtum', 'wer angreift, braucht erst einen Weisheitsrettungswurf'),
               PROT_EVIL: ('Schutz vor Bösem und Gutem', 'Aberrationen, Himmlische, Elementare, Feenwesen, Unholde '
                                                         'und Untote greifen mit Nachteil an'),
               HOLY_AURA: ('Heilige Aura', 'Vorteil bei Rettungswürfen, Angriffe gegen dich haben Nachteil'),
               FORESIGHT: ('Voraussicht', 'Vorteil bei Angriffen und Rettungswürfen, Angriffe gegen dich haben '
                                          'Nachteil'),
               RESISTANCE: ('Resistenz', '+1W4 auf einen knapp verfehlten Rettungswurf'),
               POISON_WARD: ('Schutz vor Gift', 'beendet Vergiftet, Resistenz gegen Gift, Vorteil gegen Vergiftung'),
               TRUE_STRIKE: ('Wahrer Schlag', 'Vorteil beim ersten Angriff gegen das Ziel ab deinem nächsten Zug'),
               SHILLELAGH: ('Shillelagh', 'Keule oder Kampfstab: W8 Schaden, Zauberattribut für Angriff und '
                                          'Schaden, magisch'),
               GREATER_INVISIBILITY: ('Mächtige Unsichtbarkeit', 'unsichtbar, auch beim Angreifen und Zaubern'),
               LONGSTRIDER: ('Langschritt', '+3 m Bewegung'),
               RETREAT: ('Beschleunigter Rückzug', 'Spurt sofort und danach als Bonusaktion in jedem Zug'),
               BLINK: ('Blinzeln', 'am Ende jedes eigenen Zugs ab 11 auf einem W20 bis zum nächsten Zug auf der '
                                   'Ätherebene, unangreifbar'),
               BRANDING: ('Zeichen des Richtens', '+2W6 gleißender Schaden beim nächsten Waffentreffer, das Ziel '
                                                  'wird sichtbar'),
               FLY: ('Fliegen', 'Bewegung mindestens 18 m, fliegt über Fallen, Gruben und Wasser hinweg'),
               WATER_BREATHING: ('Wasseratmung', 'atmet unter Wasser, muss die Luft nicht anhalten'),
               WATER_WALK: ('Wasserwandeln', 'geht über tiefes Wasser wie über festen Boden'),
               MOUNTED: ('Beritten', 'sitzt auf einem Reittier'),
               DISPEL_EVIL: ('Böses und Gutes bannen', 'Himmlische, Elementare, Feenwesen, Unholde und Untote '
                                                       'greifen mit Nachteil an'),
               HEROES_FEAST: ('Heldenmahl', 'mehr maximale TP, immun gegen Gift, Vergiftet und Verängstigt, Vorteil '
                                            'bei Weisheitsrettungswürfen'),
               MIND_BLANK: ('Gedankenleere', 'immun gegen psychischen Schaden und Bezaubert'),
               ENHANCE: ('Fähigkeit verbessern', 'Vorteil bei Würfen auf das gewählte Attribut (regelt die '
                                                 'Spielleitung); Bärenausdauer: 2W6 temporäre TP'),
               GASEOUS: ('Gasförmige Gestalt', 'fliegt mit 3 m, resistent gegen nichtmagischen Schaden, Vorteil bei '
                                               'ST-, GE- und KO-Rettungswürfen; kann nicht angreifen oder zaubern'),
               ETHEREAL: ('Ätherischsein', 'auf der Ätherebene: unangreifbar, greift niemanden an und zaubert nur '
                                           'auf sich selbst'),
               TIME_STOP: ('Zeitstopp', 'weitere Züge direkt nacheinander, bis du auf eine andere Kreatur wirkst')}
MIRROR_IMAGES = 3
MIRROR_NEEDS = {3: 6, 2: 8, 1: 11}  # Spiegelbild: W20-Wurf, ab dem ein Angriff ein Trugbild trifft


def buff_problem(figure, marker):
    """Grund, warum die Verstärkung bei dieser Figur nicht wirkt, oder ''."""
    from core import items
    if marker == MAGE_ARMOR:
        if not is_hero(figure):
            return 'keine Wirkung'
        if items.equipped(figure, 'ruestung')[1] is not None:
            return 'keine Wirkung (trägt Rüstung)'
    if marker == MAGIC_WEAPON and not is_hero(figure):
        return 'keine Wirkung'
    return ''


def add_spell_buff(figure, marker, spell, caster, rounds, name=None, **extra):
    """Verstärkung setzen. RK-Boni (Schild des Glaubens, Hast, Schutzbund), Rindenhaut und Magierrüstung zählen bei
    Helden über die RK-Berechnung (Felder 'ac', 'ac_min' und 'unarmored_base'), Resistenzen über 'resist'.
    Unsichtbarkeit ist ein Zustand, der mit der Konzentration endet."""
    if marker in (INVISIBILITY, GREATER_INVISIBILITY):  # Mächtige Unsichtbarkeit endet nicht beim Angreifen
        conditions.add_from_spell(figure, 'invisible', int(rounds), spell, by=caster)
        return None
    if marker in (SHIELD_OF_FAITH, HASTE):
        extra['ac'] = 2
    elif marker == MAGE_ARMOR:
        extra['unarmored_base'] = 13
    elif marker == MIRROR:
        extra['images'] = MIRROR_IMAGES
    elif marker == BARKSKIN:
        extra['ac_min'] = 16
    elif marker == WARDING_BOND:
        from core.items import DAMAGE_TYPES
        extra.update(ac=1, save=1, resist=list(DAMAGE_TYPES))
    elif marker == POISON_WARD:
        extra['resist'] = ['Gift']
        conditions.remove(figure, 'poisoned')
        conditions.remove(figure, 'venom')
    elif marker == FREEDOM:
        for key in FREEDOM_BLOCKS:
            conditions.remove(figure, key)
    elif marker == HEROES_FEAST:
        extra['immune'] = ['Gift']
        for key in ('poisoned', 'frightened'):
            conditions.remove(figure, key)
    elif marker == MIND_BLANK:
        extra['immune'] = ['Psychisch']
        conditions.remove(figure, 'charmed')
    entry = add_effect(figure, name or SPELL_BUFFS[marker][0], marker, rounds, spell=spell, by=caster, **extra)
    if marker == HEROISM:
        conditions.remove(figure, 'frightened')
    if is_hero(figure) and hasattr(figure, 'refresh_item_effects'):
        figure.refresh_item_effects()
    return entry


def bless_die(figure, rng=random):
    """Segen: 1W4 auf einen Angriffs- oder Rettungswurf (0 ohne Segen)."""
    return rng.randint(1, 4) if effect(figure, BLESSED) is not None else 0


def _spell_numbers(figure, key):
    """Summe eines Zahlenfelds ('ac', 'save') über die Zauberwirkungen einer Figur."""
    total = 0
    for entry in getattr(figure, 'active_effects', None) or []:
        if not isinstance(entry, dict) or entry.get('feature') not in SPELL_BUFFS:
            continue
        default = 2 if key == 'ac' and entry.get('feature') in (SHIELD_OF_FAITH, HASTE) else 0
        try:
            total += int(entry.get(key, default) or 0)
        except (TypeError, ValueError):
            continue
    return total


def spell_ac_bonus(figure):
    """RK-Bonus aus Zaubern für Gegner und NPCs (Schild des Glaubens, Hast je +2, Schutzbund +1); Helden haben ihn
    schon in der RK."""
    return 0 if is_hero(figure) else _spell_numbers(figure, 'ac')


def spell_save_bonus(figure):
    """Bonus auf Rettungswürfe aus Zaubern für Gegner und NPCs (Schutzbund +1); Helden über die Gegenstandswerte."""
    return 0 if is_hero(figure) else _spell_numbers(figure, 'save')


def ac_floor(figure):
    """Rindenhaut: Mindest-RK (0 ohne)."""
    floors = [e.get('ac_min', 0) for e in getattr(figure, 'active_effects', None) or [] if isinstance(e, dict)]
    return max([f for f in floors if type(f) is int] or [0])


def buff_save_advantage(figure, ability, against=()):
    """Grund für Vorteil auf einen Rettungswurf durch Zauber (alle Figuren) oder ''."""
    if effect(figure, HOLY_AURA) is not None:
        return 'Heilige Aura'
    if effect(figure, FORESIGHT) is not None:
        return 'Voraussicht'
    if ability == 'Weisheit' and effect(figure, BEACON) is not None:
        return 'Leuchtfeuer der Hoffnung'
    if 'poisoned' in (against or ()) and effect(figure, POISON_WARD) is not None:
        return 'Schutz vor Gift'
    if ability == 'Weisheit' and effect(figure, HEROES_FEAST) is not None:
        return 'Heldenmahl'
    if ability in GASEOUS_SAVES and effect(figure, GASEOUS) is not None:
        return 'Gasförmige Gestalt'
    return ''


def use_resistance(figure, gap, rng=random):
    """Resistenz (Zaubertrick): 1W4 auf einen Rettungswurf, der um höchstens 4 verfehlt wird; danach endet die
    Wirkung. Liefert den Wurf oder 0."""
    if not 1 <= gap <= 4 or effect(figure, RESISTANCE) is None:
        return 0
    remove_effect(figure, RESISTANCE)
    return rng.randint(1, 4)


def option_extra(marker, option):
    """Zusatzfelder einer gewählten Variante: Schutz vor Energie (Schadensart), Feuerschild (warm oder kalt)."""
    if marker == ENERGY_WARD and option:
        return {'resist': [option]}
    if marker == FIRE_SHIELD and option in FIRE_SHIELD_OPTIONS:
        resist, dtype = FIRE_SHIELD_OPTIONS[option]
        return {'resist': [resist], 'type': dtype}
    return {}


def buff_name(marker, option=None):
    name = SPELL_BUFFS[marker][0]
    return f'{name} ({option})' if option else name


def hasted(figure):
    return effect(figure, HASTE) is not None


def spell_speed(figure, speed):
    """Bewegung in Feldern mit Langschritt (+2) und Fliegen (mindestens 12)."""
    if effect(figure, LONGSTRIDER) is not None:
        speed += LONGSTRIDER_TILES
    if effect(figure, FLY) is not None:
        speed = max(speed, FLY_TILES)
    if effect(figure, GASEOUS) is not None:
        speed = GASEOUS_TILES
    return speed


def flying(figure):
    return effect(figure, FLY) is not None or effect(figure, GASEOUS) is not None


def ethereal(figure):
    """Auf der Ätherebene: Blinzeln (bis zum eigenen Zug) oder Ätherischsein."""
    return blinked_away(figure) or effect(figure, ETHEREAL) is not None


def blinked_away(figure):
    """Blinzeln: gerade auf der Ätherebene (bis zum Beginn des eigenen Zugs)?"""
    entry = effect(figure, BLINK)
    return bool(entry and entry.get('away'))


def unreachable(figure):
    """Blinzeln (Ätherebene), verbannt oder unangreifbar beschworen (Treuer Hund): nicht angreifbar, in keiner
    Fläche, keine Gelegenheitsangriffe."""
    if (getattr(figure, 'summon', None) or {}).get('untouchable'):
        return True
    keys = conditions.active_keys(figure)
    return ethereal(figure) or 'banished' in keys or 'enclosed' in keys  # Elastische Kugel


def shillelagh_weapon(name):
    return bool(SHILLELAGH_WEAPONS.search(str(name or '')))


def marked_target(figure):
    """Zeichen des Jägers: Name des markierten Ziels oder ''."""
    entry = effect(figure, HUNTERS_MARK)
    return str(entry.get('target', '') or '') if entry else ''


def end_spell_buffs(figure, spell, caster):
    """Verstärkungen eines Zaubers enden (Konzentration verloren). Liefert ihre Namen."""
    before = list(getattr(figure, 'active_effects', None) or [])
    ended = [e for e in before if isinstance(e, dict) and e.get('spell') == spell and e.get('by') == caster]
    if ended:
        figure.active_effects = [e for e in before if e not in ended]
        if is_hero(figure) and hasattr(figure, 'refresh_item_effects'):
            figure.refresh_item_effects()
    return [e['name'] for e in ended]


def raging(figure):
    return is_hero(figure) and figure.hit_points > 0 and effect(figure, RAGE) is not None


def frenzied(figure):
    entry = effect(figure, RAGE)
    return bool(entry and entry.get('frenzy')) and raging(figure)


def dodging(figure):
    return effect(figure, DODGE) is not None and conditions.can_act(figure) and \
        conditions.speed_factor(figure) > 0


def start_of_turn(figure):
    """Ausweichen, Rücksichtsloser Angriff und Schild gelten bis zum Beginn des nächsten eigenen Zugs."""
    ended = []
    for marker in (DODGE, RECKLESS, SHIELD_SPELL):
        entry = effect(figure, marker)
        if entry and remove_effect(figure, marker):
            ended.append(entry.get('name', ''))
            if marker == SHIELD_SPELL and hasattr(figure, 'refresh_item_effects'):
                figure.refresh_item_effects()
    return ended


def end_rage(figure):
    """Kampfrausch beenden. Nach einer Raserei folgt eine Stufe Erschöpfung. Liefert den Hinweis oder ''."""
    entry = effect(figure, RAGE)
    if entry is None:
        return ''
    remove_effect(figure, RAGE)
    if entry.get('frenzy'):
        conditions.set_exhaustion(figure, min(6, conditions.exhaustion(figure) + 1))
        return 'Raserei vorbei: eine Stufe Erschöpfung'
    return 'Kampfrausch endet'


def drop_to_zero(figure):
    """Bewusstlos: Kampfrausch endet."""
    return bool(end_rage(figure))


def relentless_ready(figure):
    """Unermüdlicher Kampfrausch (Barbar 11): bei 0 TP im Kampfrausch Konstitutionsrettungswurf."""
    return level_in(figure, BARBARIAN) >= 11 and effect(figure, RAGE) is not None


def relentless_dc(figure):
    return 10 + 5 * resource_spent(figure, 'relentless')


# -- Rettungswürfe --------------------------------------------------------------------------
def save_advantage(figure, ability, against=(), magical=False):
    """Grund für Vorteil auf diesen Rettungswurf oder ''. ``against``: Zustände, die der Wurf abwehrt;
    ``magical``: Zauber oder andere Magie (Gnomische Gerissenheit)."""
    if not is_hero(figure):
        return ''
    from core import race_traits
    kin = race_traits.save_advantage(figure, ability, against, magical)
    if kin:
        return kin
    keys = conditions.active_keys(figure)
    if ability == 'Geschicklichkeit':
        if level_in(figure, BARBARIAN) >= 2 and not keys & {'blinded', 'deafened', 'incapacitated'}:
            return 'Gefahrensinn'
        if dodging(figure):
            return 'Ausweichen'
        if hasted(figure):
            return 'Hast'
    if ability == 'Stärke' and raging(figure):
        return 'Kampfrausch'
    if 'frightened' in (against or ()) and has_sub(figure, RANGER, 'hunter', 7) \
            and choice(figure, 'hunter_defense') == 'steel_will':
        return 'Eiserner Wille'
    return ''


def use_indomitable(figure):
    """Unbezwingbar (Kämpfer 9): einen misslungenen Rettungswurf wiederholen."""
    return is_hero(figure) and spend(figure, 'indomitable')


def use_bardic(figure, missing, rng=random):
    """Bardeninspiration einsetzen, wenn der Würfel einen Fehlschlag noch retten kann. Liefert den Wurf oder 0."""
    entry = effect(figure, BARDIC)
    if entry is None or missing <= 0:
        return 0
    die = int(entry.get('die', 6) or 6)
    if missing > die:
        return 0
    remove_effect(figure, BARDIC)
    return rng.randint(1, die)


def use_dark_luck(figure, missing, rng=random):
    """Glück des Dunklen (Unhold 6): W10 auf einen misslungenen Rettungswurf, wenn er reichen kann."""
    if missing <= 0 or missing > 10 or not spend(figure, 'dark_luck'):
        return 0
    return rng.randint(1, 10)


# -- Waffenwerte -------------------------------------------------------------------------------
def _equipped(figure, slot):
    from core import items
    return items.equipped(figure, slot)[1]


def monk_ready(figure):
    """Kampfkünste gelten ohne Rüstung und ohne Schild."""
    return level_in(figure, MONK) > 0 and not _equipped(figure, 'ruestung') and not _equipped(figure, 'schild')


def _avg(dice):
    from utils.non_ui_helpers import parse_dice
    try:
        count, sides, fixed = parse_dice(str(dice))
    except ValueError:
        return 0
    return count * (sides + 1) / 2 + fixed


def _offhand_held(figure):
    """Führt der Held eine Zweitwaffe (Kampf mit zwei Waffen)? Dann gilt Duellieren nicht."""
    from core import items
    return items.offhand_entry(figure)[1] is not None


def adjust_profile(figure, profile):
    """Klassenmerkmale auf die Waffenwerte: Kampfkünste, Kampfstil, Kampfrausch, Ki-Schläge, Göttlicher Schlag,
    Heilige Waffe, Paktwaffe und kritische Treffer des Champions."""
    if not is_hero(figure) or not isinstance(profile, dict):
        return profile
    profile = dict(profile)
    props = list(profile.get('properties') or [])
    unarmed = profile.get('name') == 'Unbewaffneter Schlag'
    ranged = bool(profile.get('ranged')) or 'Geschosse' in props
    profile['ranged'] = ranged
    profile['melee'] = not ranged
    if unarmed:
        profile['type'] = profile.get('type') or 'Wucht'
    monk = level_in(figure, MONK)
    if monk and monk_ready(figure) and (unarmed or 'Mönch' in props):
        old = profile.get('ability', 'Stärke')
        best = max(('Stärke', 'Geschicklichkeit'), key=lambda a: _mod(figure, a))
        if best != old:
            delta = _mod(figure, best) - _mod(figure, old)
            profile['to_hit'] = int(profile.get('to_hit', 0)) + delta
            profile['damage_modifier'] = int(profile.get('damage_modifier', 0)) + delta
            profile['ability'] = best
        die = f'1d{martial_die(monk)}'
        if unarmed or _avg(die) > _avg(profile.get('damage', '1')):
            profile['damage'] = die
        profile['martial_arts'] = True
        if monk >= 6 and unarmed:
            profile['magical'] = True
    owned = styles(figure)
    two_handed = 'Zweihändig' in props or bool(profile.get('two_handed'))
    used_styles = []
    if ARCHERY in owned and ranged:
        profile['to_hit'] = int(profile.get('to_hit', 0)) + 2
        used_styles.append(STYLE_NAMES[ARCHERY])
    if DUELING in owned and not ranged and not two_handed and not unarmed and not _offhand_held(figure):
        profile['damage_modifier'] = int(profile.get('damage_modifier', 0)) + 2
        used_styles.append(STYLE_NAMES[DUELING])
    if GREAT_WEAPON in owned and not ranged and two_handed:
        profile['reroll_low'] = True
        used_styles.append(STYLE_NAMES[GREAT_WEAPON])
    if used_styles:
        profile['style'] = ', '.join(used_styles)
    if raging(figure) and not ranged and profile.get('ability') == 'Stärke':
        bonus = rage_bonus(level_in(figure, BARBARIAN))
        profile['damage_modifier'] = int(profile.get('damage_modifier', 0)) + bonus
        profile['rage'] = bonus
    if level_in(figure, PALADIN) >= 11 and not ranged:
        profile['extra'] = list(profile.get('extra') or []) + [{'dice': '1d8', 'type': 'Gleißend'}]
    brutal = brutal_dice(figure)
    from core import race_traits
    if race_traits.savage(figure) and not ranged and not unarmed:
        brutal += 1  # Wilde Angriffe (Halbork)
        profile['savage'] = True
    if brutal and not ranged:
        profile['brutal'] = brutal
    sacred = effect(figure, SACRED)
    if sacred and not unarmed:
        bonus = int(sacred.get('bonus', 1) or 1)
        profile['to_hit'] = int(profile.get('to_hit', 0)) + bonus
        profile['magical'] = True
        profile['sacred'] = bonus
    if pact(figure) == 'blade' and not ranged and not unarmed:
        profile['magical'] = True
        profile['pact'] = True
        if invocation(figure, 'lifedrinker') and level_in(figure, WARLOCK) >= 12:
            profile['extra'] = list(profile.get('extra') or []) + [
                {'dice': str(max(1, _mod(figure, 'Charisma'))), 'type': 'Nekrotisch'}]
    crit = crit_threshold(figure)
    if crit < 20:
        profile['crit'] = crit
    return profile


# -- Angriffsoptionen ------------------------------------------------------------------------
def attack_options(figure):
    """Mögliche Zusatzoptionen für den nächsten Angriff (für den Angriffsdialog)."""
    if not is_hero(figure):
        return {}
    out = {}
    if level_in(figure, PALADIN) >= 2:
        slots = sorted(int(k) for k, v in (getattr(figure, 'current_spell_slots', None) or {}).items()
                       if str(k).isdigit() and int(v) > 0 and int(k) >= 1)
        if slots:
            out['smite'] = slots
    if level_in(figure, MONK) >= 5 and resource_left(figure, 'ki') > 0:
        out['stun'] = True
    if has_sub(figure, MONK, 'open_hand', 3):
        out['open_hand'] = True
    if level_in(figure, BARBARIAN) >= 2:
        out['reckless'] = True
    if resource_left(figure, 'hurl') > 0:
        out['hurl'] = True
    if getattr(figure, 'inspiration', False):
        out['inspiration'] = True
    return out


def check_options(figure, profile, options):
    """Prüft die gewählten Optionen. Liefert (bereinigte Optionen, Fehlertext oder '')."""
    if not options:
        return {}, ''
    if not isinstance(options, dict):
        return {}, 'Ungültige Angriffsoptionen.'
    allowed = attack_options(figure)
    out = {}
    smite = options.get('smite')
    if smite not in (None, 0, False):
        if type(smite) is not int or smite not in allowed.get('smite', ()):
            return {}, 'Göttlicher Schlag: Kein freier Zauberplatz auf diesem Grad.'
        if not profile.get('melee', True):
            return {}, 'Göttlicher Schlag geht nur mit Nahkampfwaffen.'
        out['smite'] = smite
    if options.get('stun'):
        if not allowed.get('stun'):
            return {}, 'Lähmschlag: keine Ki-Punkte übrig.'
        if not profile.get('melee', True):
            return {}, 'Lähmschlag geht nur mit Nahkampfangriffen.'
        out['stun'] = True
    hand = options.get('open_hand')
    if hand not in (None, '', False):
        from core.subclasses import OPEN_HAND
        if not allowed.get('open_hand') or hand not in OPEN_HAND:
            return {}, 'Technik der offenen Hand: nur für den Weg der offenen Hand.'
        out['open_hand'] = hand
    if options.get('reckless'):
        if not allowed.get('reckless'):
            return {}, 'Rücksichtsloser Angriff ist nur für Barbaren ab Stufe 2.'
        if not profile.get('melee', True) or profile.get('ability') != 'Stärke':
            return {}, 'Rücksichtsloser Angriff gilt nur für Nahkampfangriffe mit Stärke.'
        out['reckless'] = True
    if options.get('hurl'):
        if not allowed.get('hurl'):
            return {}, 'Durch die Hölle schleudern ist bis zur langen Rast verbraucht.'
        out['hurl'] = True
    if options.get('inspiration'):
        if not allowed.get('inspiration'):
            return {}, 'Keine Inspiration vorhanden.'
        out['inspiration'] = True
    return out, ''


# -- Klassenaktionen -------------------------------------------------------------------------
HIDE_TEXT = ('Wurf auf Heimlichkeit gegen die passive Wahrnehmung der Gegner. Geht nur, wo dich kein Gegner deutlich '
             'sieht (Deckung, Dunkelheit, außer Sicht). Versteckt hast du Vorteil beim Angriff, Angriffe gegen dich '
             'Nachteil.')


def _entry(key, name, timing, text, option=None, target=None, cost=''):
    return {'key': key, 'option': option, 'name': name, 'timing': timing, 'text': text, 'target': target,
            'cost': cost}


def _channel_cost(figure):
    return f"{resource_left(figure, 'channel')}/{resource_max(figure, 'channel')} bis zur Rast"


def actions(figure, rules=()):
    """Alle Klassenaktionen dieser Figur mit Beschreibung (ohne Prüfung des Zugs). ``rules``: eingeschaltete
    optionale Regeln (Entwaffnen, Überrennen, Durchschlüpfen)."""
    if not is_hero(figure):
        return []
    lv = class_levels(figure)
    out = []
    fighter = lv.get(FIGHTER, 0)
    if fighter:
        out.append(_entry('second_wind', 'Zweite Luft', BONUS, f'Heilt 1W10+{fighter} TP.',
                          cost=f"{resource_left(figure, 'second_wind')}/1 bis zur Rast"))
        if fighter >= 2:
            out.append(_entry('action_surge', 'Aktionsschub', FREE, 'Eine zusätzliche Aktion in diesem Zug.',
                              cost=f"{resource_left(figure, 'action_surge')}/{resource_max(figure, 'action_surge')}"
                                   ' bis zur Rast'))
    barbarian = lv.get(BARBARIAN, 0)
    if barbarian:
        if raging(figure):
            if frenzied(figure):
                out.append(_entry('frenzy_attack', 'Raserei: Angriff', BONUS,
                                  'Ein Angriff mit deiner Nahkampfwaffe als Bonusaktion.'))
            out.append(_entry('end_rage', 'Kampfrausch beenden', BONUS, 'Beendet den Kampfrausch.'))
        else:
            uses = resource_max(figure, 'rage')
            cost = 'unbegrenzt' if uses >= 99 else f"{resource_left(figure, 'rage')}/{uses} bis zur langen Rast"
            out.append(_entry('rage', 'Kampfrausch', BONUS,
                              f'1 Minute: +{rage_bonus(barbarian)} Schaden mit Stärke-Nahkampf, Resistenz gegen Wucht, '
                              'Stich und Hieb, Vorteil auf Stärke-Rettungswürfe.', cost=cost))
            if has_sub(figure, BARBARIAN, 'berserker', 3):
                out.append(_entry('rage', 'Kampfrausch mit Raserei', BONUS,
                                  'Wie Kampfrausch, dazu in jedem Zug ein Bonusangriff. Danach eine Stufe Erschöpfung.',
                                  option=1, cost=cost))
        if has_sub(figure, BARBARIAN, 'berserker', 10):
            out.append(_entry('intimidate', 'Einschüchternde Präsenz', ACTION,
                              f'Ein Gegner in 9 m: Weisheitsrettungswurf gegen SG {presence_dc(figure)} oder '
                              'verängstigt bis zum Ende deines nächsten Zugs.', target='foe'))
    monk = lv.get(MONK, 0)
    if monk:
        die = martial_die(monk)
        out.append(_entry('martial_arts', 'Kampfkunst-Schlag', BONUS,
                          f'Nach einem Angriff: ein waffenloser Schlag (1W{die}).'))
        if monk >= 2:
            ki = f"{resource_left(figure, 'ki')}/{monk} Ki"
            flurry = 'Nach einem Angriff: zwei waffenlose Schläge.'
            if has_sub(figure, MONK, 'open_hand', 3):
                flurry += ' Treffer können das Ziel umwerfen, wegstoßen oder seine Reaktion nehmen.'
            out.append(_entry('flurry', 'Schlaghagel', BONUS, flurry, cost='1 Ki · ' + ki))
            out.append(_entry('patient_defense', 'Geduldige Verteidigung', BONUS,
                              'Ausweichen als Bonusaktion.', cost='1 Ki · ' + ki))
            out.append(_entry('step_of_wind', 'Schritt des Windes', BONUS, 'Spurt als Bonusaktion.',
                              cost='1 Ki · ' + ki))
            out.append(_entry('step_of_wind', 'Schritt des Windes: Rückzug', BONUS,
                              'Rückzug als Bonusaktion: keine Gelegenheitsangriffe in diesem Zug.', option=1,
                              cost='1 Ki · ' + ki))
        if has_sub(figure, MONK, 'open_hand', 6):
            out.append(_entry('wholeness', 'Ganzheit des Körpers', ACTION, f'Du heilst {3 * monk} TP.',
                              cost=f"{resource_left(figure, 'wholeness')}/1 bis zur langen Rast"))
    if lv.get(ROGUE, 0) >= 2:
        out.append(_entry('cunning_dash', 'Gewandtes Handeln: Spurt', BONUS, 'Zusätzliche Bewegung als Bonusaktion.'))
        out.append(_entry('cunning_disengage', 'Gewandtes Handeln: Rückzug', BONUS,
                          'Rückzug als Bonusaktion: keine Gelegenheitsangriffe in diesem Zug.'))
        out.append(_entry('cunning_hide', 'Gewandtes Handeln: Verstecken', BONUS, 'Als Bonusaktion. ' + HIDE_TEXT))
    paladin = lv.get(PALADIN, 0)
    if paladin:
        pool = resource_left(figure, 'lay_on_hands')
        out.append(_entry('lay_on_hands', 'Handauflegen', ACTION,
                          'Heilt eine berührte Figur (oder dich) so weit wie nötig aus dem Vorrat.',
                          target='ally', cost=f'{pool}/{5 * paladin} TP im Vorrat'))
        out.append(_entry('lay_on_hands', 'Handauflegen: Gift oder Krankheit', ACTION,
                          'Für 5 TP aus dem Vorrat: neutralisiert ein Gift oder heilt eine Krankheit einer berührten '
                          'Figur (oder von dir).', option=1, target='ally', cost=f'5 von {pool} TP im Vorrat'))
        if has_sub(figure, PALADIN, 'devotion', 3):
            bonus = max(1, _mod(figure, 'Charisma'))
            out.append(_entry('sacred_weapon', 'Heilige Waffe', ACTION,
                              f'1 Minute: +{bonus} auf Waffenangriffe, die Waffe gilt als magisch.',
                              cost=_channel_cost(figure)))
            out.append(_entry('turn_unholy', 'Unheilige vertreiben', ACTION,
                              f'Unholde und Untote in 9 m: Weisheitsrettungswurf gegen SG {channel_dc(figure, PALADIN)} '
                              'oder sie fliehen 1 Minute.', cost=_channel_cost(figure)))
    cleric = lv.get(CLERIC, 0)
    if cleric >= 2:
        cr = destroy_undead_cr(figure)
        text = f'Untote in 9 m: Weisheitsrettungswurf gegen SG {channel_dc(figure)} oder sie fliehen 1 Minute.'
        if cr is not None:
            text += f" Untote bis HG {'1/2' if cr == 0.5 else int(cr)} vergehen sofort."
        out.append(_entry('turn_undead', 'Untote vertreiben', ACTION, text, cost=_channel_cost(figure)))
        if has_sub(figure, CLERIC, 'life', 2):
            out.append(_entry('preserve_life', 'Leben bewahren', ACTION,
                              f'Verteilt {5 * cleric} TP auf Verbündete in 9 m, höchstens bis zur Hälfte ihrer '
                              'maximalen TP.', cost=_channel_cost(figure)))
    bard = lv.get(BARD, 0)
    if bard:
        die = bardic_die(bard)
        out.append(_entry('bardic', 'Bardeninspiration', BONUS,
                          f'Ein Verbündeter in 18 m erhält einen W{die} für einen Angriff oder Rettungswurf.',
                          target='ally', cost=f"{resource_left(figure, 'bardic')}/{resource_max(figure, 'bardic')}"))
    sorcerer = lv.get(SORCERER, 0)
    if sorcerer >= 2:
        points = resource_left(figure, 'sorcery')
        slots = {str(k): int(v) for k, v in (getattr(figure, 'current_spell_slots', None) or {}).items()}
        maximum = {str(k): int(v) for k, v in (getattr(figure, 'max_spell_slots', None) or {}).items()}
        for level in range(1, 6):
            if slots.get(str(level), 0) > 0:
                out.append(_entry('slot_to_points', f"Zauberplatz Grad {level} in {level} Zauberpunkt{'e' if level > 1 else ''}", BONUS,
                                  'Flexibles Wirken.', option=level, cost=f'{points}/{sorcerer} Zauberpunkte'))
        for level, price in FONT_COST.items():
            if slots.get(str(level), 0) < maximum.get(str(level), 0):
                out.append(_entry('points_to_slot', f'{price} Zauberpunkte in Zauberplatz Grad {level}', BONUS,
                                  'Flexibles Wirken.', option=level, cost=f'{points}/{sorcerer} Zauberpunkte'))
        kind = dragon_type(figure)
        if kind and sorcerer >= 6 and not effect(figure, AFFINITY):
            out.append(_entry('affinity_resist', f'Elementare Affinität: Resistenz gegen {kind}', FREE,
                              '1 Stunde Resistenz gegen die Schadensart deines Drachen.',
                              cost=f'1 Zauberpunkt · {points}/{sorcerer}'))
    if has_sub(figure, RANGER, 'hunter', 11):
        multi = choice(figure, 'hunter_multi')
        if multi == 'whirlwind':
            out.append(_entry('whirlwind', 'Wirbelangriff', ACTION,
                              'Ein Nahkampfangriff gegen jeden Gegner neben dir.'))
        elif multi == 'volley':
            out.append(_entry('volley', 'Salve', ACTION,
                              'Fernkampfangriff gegen jeden Gegner in 3 m um das gewählte Feld.', target='tile'))
    druid = lv.get(DRUID, 0)
    if druid >= 2:
        if wild_shape(figure):
            shape = wild_shape(figure)
            out.append(_entry('wild_shape_end', f"Tiergestalt beenden ({shape['beast']})", BONUS,
                              'Zurück in die eigene Gestalt.'))
        else:
            uses = resource_max(figure, 'wild_shape')
            cost = 'unbegrenzt' if uses >= 99 else f"{resource_left(figure, 'wild_shape')}/{uses} bis zur Rast"
            out.append(_entry('wild_shape', 'Tiergestalt', ACTION,
                              f'Verwandlung in ein Tier (bis HG {wild_shape_limit_text(druid)}): eigene TP, RK, '
                              'Bewegung und Angriffe des Tiers. Kein Zaubern in Tiergestalt.', cost=cost))
    from core import race_traits
    breath = race_traits.breath(figure)
    if breath:
        out.append(_entry('breath', breath['name'], ACTION,
                          f"{breath['area_text']}: {breath['damage'].replace('d', 'W')} {breath['type']}, Rettungswurf auf "
                          f"{breath['save']} gegen SG {breath['dc']}, bei Erfolg halber Schaden.", target='tile',
                          cost=f"{resource_left(figure, 'breath')}/1 bis zur Rast"))
    from core import items
    _oi, offhand = items.offhand_entry(figure)
    if offhand is not None:
        bonus_text = ('mit Attributsbonus auf den Schaden (Kampfstil)' if TWO_WEAPON in styles(figure)
                      else 'ohne Attributsbonus auf den Schaden')
        out.append(_entry('offhand_attack', f"Zweitwaffe: {offhand['name']}", BONUS,
                          f'Nach einem Angriff mit der Hauptwaffe: ein Angriff mit der Zweitwaffe, {bonus_text}.'))
    out.append(_entry('grapple', 'Packen', ATTACK,
                      'Statt eines Angriffs: Athletik gegen Athletik oder Akrobatik des Ziels. Gelingt es, ist das '
                      'Ziel gepackt (Bewegung 0).', target='foe'))
    out.append(_entry('shove', 'Stoßen: umwerfen', ATTACK, 'Statt eines Angriffs: Ziel liegt am Boden.',
                      option=0, target='foe'))
    out.append(_entry('shove', 'Stoßen: wegstoßen', ATTACK, 'Statt eines Angriffs: Ziel 1,5 m wegstoßen.',
                      option=1, target='foe'))
    out.append(_entry('dash', 'Spurt', ACTION, 'Doppelte Bewegung in diesem Zug.'))
    out.append(_entry('disengage', 'Rückzug', ACTION,
                      'Deine Bewegung löst in diesem Zug keine Gelegenheitsangriffe aus.'))
    out.append(_entry('dodge', 'Ausweichen', ACTION,
                      'Bis zum nächsten Zug: Angriffe gegen dich mit Nachteil, Vorteil auf Geschicklichkeits-'
                      'Rettungswürfe.'))
    out.append(_entry('help', 'Helfen', ACTION,
                      'Einen Gegner neben dir ablenken: Der nächste Angriff eines Verbündeten gegen ihn bis zu deinem '
                      'nächsten Zug hat Vorteil.', target='foe'))
    out.append(_entry('hide', 'Verstecken', ACTION, HIDE_TEXT))
    out.append(_entry('search', 'Suchen', ACTION,
                      'Wurf auf Wahrnehmung: findet verborgene Fallen in 9 m und versteckte Gegner in Sicht.'))
    out.append(_entry('ready', 'Bereithalten', ACTION,
                      'Bis zu deinem nächsten Zug: Kommt ein Gegner in die Reichweite deiner Waffe, greifst du ihn '
                      'mit deiner Reaktion an.'))
    if hasted(figure):
        for option, (label, text) in enumerate((
                ('Angriff', 'Ein Waffenangriff zusätzlich (nach den Angriffen deiner Aktion).'),
                ('Spurt', 'Noch einmal deine (verdoppelte) Bewegung.'),
                ('Rückzug', 'Deine Bewegung löst in diesem Zug keine Gelegenheitsangriffe aus.'))):
            out.append(_entry('haste_action', f'Hast: {label}', FREE, f'Zusätzliche Aktion durch Hast. {text}',
                              option=option))
    if effect(figure, RETREAT) is not None:
        out.append(_entry('retreat_dash', 'Beschleunigter Rückzug: Spurt', BONUS,
                          'Spurt als Bonusaktion (doppelte Bewegung in diesem Zug).'))
    mark = effect(figure, HUNTERS_MARK)
    if mark is not None:
        out.append(_entry('move_mark', 'Zeichen des Jägers versetzen', BONUS,
                          'Ist das markierte Ziel gefallen, markierst du eine andere Kreatur (ohne Zauberplatz).',
                          target='foe'))
    from core import spells
    for option, entry in enumerate(sustains(figure)):
        info = (spells.EFFECTS.get(entry['spell']) or {}).get('sustain') or {}
        if not info:
            continue
        verb = info.get('verb') or {'move': 'lenken', 'recast': 'erneut wirken'}.get(info.get('mode'), 'weiterführen')
        out.append(_entry('sustain', f"{entry['spell']}: {verb}", BONUS if info.get('timing') == 'bonus' else ACTION,
                          spells.sustain_text(entry['spell']), option=option,
                          target='foe' if entry.get('target') else 'tile'))
    from core import light
    lit = effect(figure, LIGHT_ITEM)
    if lit is not None:
        out.append(_entry('light_off', f"{lit['name']} löschen", FREE,
                          'Die Lichtquelle geht aus. Eine Fackel oder Kerze ist danach verbraucht.'))
    else:
        for option, (name, bright, dim, rounds, fuel, pack) in enumerate(light.carried_lights(figure)):
            used = f'verbraucht 1× {fuel}' if fuel else f'aus der {pack}'
            out.append(_entry('light_on', f'{name} anzünden', ACTION,
                              f'{light.light_text(bright, dim)[0].upper()}{light.light_text(bright, dim)[1:]}, '
                              f'{light.duration_text(rounds)}; {used}.', option=option))
    if effect(figure, ETHEREAL) is not None:
        out.append(_entry('ethereal_end', 'Ätherischsein beenden', ACTION, 'Zurück auf die materielle Ebene.'))
    out += _ride_entries(figure)
    out += _optional_entries(rules)
    if wild_shape(figure):
        out = [e for e in out if e['key'] in ('wild_shape_end', 'grapple', 'shove', 'overrun', 'tumble', 'dash',
                                              'disengage', 'dodge',
                                              'haste_action', 'light_off', 'retreat_dash', 'help', 'hide',
                                              'search', 'ready')]
    return out


def _optional_entries(rules):
    """Aktionen der optionalen Regeln, die die Spielleitung eingeschaltet hat (core/optional_rules.py)."""
    from core import optional_rules
    on = set(optional_rules.parse(rules))
    out = []
    if 'disarm' in on:
        out.append(_entry('disarm', 'Entwaffnen', ATTACK, optional_rules.RULES['disarm'][1], target='foe'))
    for key in ('overrun', 'tumble'):
        if key in on:
            name, text = optional_rules.RULES[key]
            out.append(_entry(key, name, ACTION, text, option=0, target='foe'))
            out.append(_entry(key, f'{name} (Bonusaktion)', BONUS, text, option=1, target='foe'))
    return out


def _ride_entries(figure):
    """Berittener Kampf (core/game_mounts.py): Aufsitzen oder Absitzen und die Aktionen des gelenkten Reittiers."""
    ride = effect(figure, MOUNTED)
    if ride is None:
        return [_entry('mount', 'Aufsitzen (gelenkt)', FREE,
                       'Auf ein williges Reittier neben dir steigen, das mindestens eine Größe größer ist (kostet die '
                       'halbe Bewegung). Es handelt in deinem Zug mit seiner Bewegung; als Aktion hat es nur Spurt, '
                       'Rückzug oder Ausweichen.', option=0, target='ally'),
                _entry('mount', 'Aufsitzen (eigenständig)', FREE,
                       'Wie oben, aber das Reittier behält seinen Platz in der Initiative und handelt selbst (kluge '
                       'Reittiere). Du reitest in seinem Zug mit.', option=1, target='ally')]
    steed = ride.get('target') or 'Reittier'
    out = [_entry('dismount', 'Absitzen', FREE,
                  f'Von {steed} auf ein freies Feld daneben steigen (kostet die halbe eigene Bewegung).',
                  target='tile')]
    if not ride.get('independent'):
        out += [_entry('mount_dash', f'{steed}: Spurt', FREE,
                       'Das Reittier rennt: seine Bewegung noch einmal. Einmal pro Zug eine Aktion des Reittiers.'),
                _entry('mount_disengage', f'{steed}: Rückzug', FREE,
                       'Das Gespann löst in diesem Zug keine Gelegenheitsangriffe aus.'),
                _entry('mount_dodge', f'{steed}: Ausweichen', FREE,
                       'Bis zu deinem nächsten Zug haben Angriffe gegen das Reittier Nachteil.')]
    return out


def wild_shape_limit_text(druid_level):
    rule = next((r for r in WILD_SHAPE_LIMITS if druid_level >= r[0]), WILD_SHAPE_LIMITS[-1])
    cr = {0.25: '1/4', 0.5: '1/2'}.get(rule[1], f'{rule[1]:g}')
    return cr + ('' if rule[2] else ', ohne Flug' + ('' if rule[3] else ' und Schwimmen'))


def find_action(figure, key, option=None, rules=()):
    if key == 'wild_shape' and type(option) is int:  # jede Tierart ist eine Option derselben Aktion
        entry = next((e for e in actions(figure) if e['key'] == 'wild_shape'), None)
        if entry and any(index == option for index, _n, _d in wild_shape_beasts(figure)):
            return dict(entry, option=option)
        return None
    for entry in actions(figure, rules):
        if entry['key'] == key and (entry['option'] == option or entry['option'] is None and option is None):
            return entry
    return None


def status_labels(figure):
    """Kurze Anzeige auf der Figurenkarte: Kampfrausch, Ausweichen, Konzentration, Inspiration."""
    out = []
    for entry in getattr(figure, 'active_effects', None) or []:
        if isinstance(entry, dict) and entry.get('feature') in MARKERS:
            die = f" W{entry['die']}" if entry.get('feature') == BARDIC and entry.get('die') else ''
            away = ' (Ätherebene)' if entry.get('feature') == BLINK and entry.get('away') else ''
            if entry.get('feature') == TIME_STOP and entry.get('turns'):
                away = f" (noch {entry['turns']} {'Zug' if entry['turns'] == 1 else 'Züge'})"
            out.append(f"{entry.get('name', '')}{die}{away}")
    conc = getattr(figure, 'concentration', None) or {}
    if conc.get('spell'):
        out.append(f"Konzentration: {conc['spell']}")
    if getattr(figure, 'inspiration', False):
        out.append('Inspiration')
    shape = wild_shape(figure)
    if shape:
        out.append(f"Tiergestalt: {shape['beast']} ({shape.get('hp', 0)}/{shape.get('max_hp', 0)} TP)")
    return out


def summary_lines(figure):
    """Kurzer Text für den Charakterbogen: Ressourcen, Konzentration, Inspiration, aktive Merkmale."""
    lines = [f'{label}: {"unbegrenzt" if left >= 99 else f"{left}/{maximum}"}'
             for label, left, maximum in resource_lines(figure)]
    attacks = attacks_per_action(figure)
    if attacks > 1:
        lines.append(f'Zusätzlicher Angriff: {attacks} Angriffe je Aktion')
    if sneak_dice(figure):
        lines.append(f'Hinterhältiger Angriff: {sneak_dice(figure)}W6')
    if level_in(figure, MONK):
        lines.append(f'Kampfkünste: 1W{martial_die(level_in(figure, MONK))}')
    owned = styles(figure)
    if owned:
        lines.append('Kampfstil: ' + ', '.join(STYLE_NAMES.get(s, s) for s in owned))
    if crit_threshold(figure) < 20:
        lines.append(f'Kritisch ab {crit_threshold(figure)}')
    if dragon_type(figure):
        lines.append(f'Drachenvorfahr: {choice(figure, "dragon")} ({dragon_type(figure)})')
    conc = getattr(figure, 'concentration', None) or {}
    if conc.get('spell'):
        lines.append(f"Konzentration: {conc['spell']}")
    if getattr(figure, 'inspiration', False):
        lines.append('Inspiration: ja')
    for entry in getattr(figure, 'active_effects', None) or []:
        if isinstance(entry, dict) and entry.get('feature') in MARKERS:
            lines.append(f"Aktiv: {entry.get('name')}")
    return lines
