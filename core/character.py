import random
import uuid
import copy
from utils.data_manager import RACE_DATA, CLASS_DATA, SPELL_DATA, FIGHTING_STYLE_DATA

class Character:
    """Finale Version der Charakter-Klasse mit allen neuen Attributen."""
    def __init__(self, name, race, char_class):
        self.character_id = str(uuid.uuid4())
        self.name = name
        self.race = race
        self.char_class = char_class
        self.level = 1
        self.base_abilities = {
            'Stärke': 10, 'Geschicklichkeit': 10, 'Konstitution': 10,
            'Intelligenz': 10, 'Weisheit': 10, 'Charisma': 10
        }
        self.abilities = self.base_abilities.copy()
        self.hit_points = 0
        self.max_hit_points = 0
        self.speed = 6
        self.actions_per_turn = 1
        self.initiative = 0
        self.armor_class = 10
        self.inventory = []
        self.equipment = {}
        self.currency = {'KP': 0, 'SP': 0, 'EP': 0, 'GM': 0, 'PP': 0}
        self.equipped_weapon = 'Unbewaffneter Schlag'
        self.appearance = {}  # Pixel-Sprite (core/appearance.py); leer = Standard aus der Charakter-ID
        self.background = ''
        self.alignment = ''
        self.personality_traits = ''
        self.ideals = ''
        self.bonds = ''
        self.flaws = ''
        self.notes = ''  # freie Notizen des Spielers (Charakterbogen › Notizen)
        self.features = []
        self.proficiencies = []
        self.languages = []
        self.spells = {}
        self.max_spell_slots = {}
        self.current_spell_slots = {}
        self.max_hit_dice = 0
        self.hit_dice = 0
        self.fighting_style = None
        self.selected_skills = []
        self.selected_languages = []
        self.half_elf_bonuses = {}
        self.death_saves = {'successes': 0, 'failures': 0}
        self.temp_hp = 0
        self.fasting_days = 0  # Tage ohne Essen (core/travel.py)
        self.projects = {}  # Herstellen und Ausbilden in der Freizeit (core/downtime.py)
        self.active_effects = []  # Tränke u. Ä. auf Zeit (core/items.py)
        self.conditions = []  # Zustände wie Vergiftet oder Liegend (core/conditions.py)
        self.experience = 0  # Erfahrungspunkte (core/experience.py)
        self.race_hp = 0  # TP aus dem Volk (Zwergische Zähigkeit), schon in max_hit_points enthalten
        self.used_resources = {}  # verbrauchte Klassenressourcen wie Ki oder Kampfrausch (core/class_features.py)
        self.concentration = {}  # {'spell', 'rounds'} während ein Konzentrationszauber wirkt
        self.inspiration = False  # Inspiration vom DM: Vorteil auf einen Angriff
        self.subclasses = {}  # {Klasse: Unterklasse}, z. B. {'Kämpfer': 'champion'} (core/subclasses.py)
        self.class_choices = {}  # weitere Wahlen: Drachenart, Expertise, Metamagie, Invokationen … (core/progression.py)
        self.feats = []  # Talente, z. B. ['grappler']
        self.multiclass = {}  # weitere Klassen mit ihren Stufen; level bleibt die Gesamtstufe
        self.wild_shape = None  # Tiergestalt des Druiden: {'beast', 'hp', 'max_hp'} (core/class_features.py)
        self.initialization_complete = False

    def initialize_character(self):
        """Full initialization exactly once; afterwards only derived values are recalculated."""
        if self.initialization_complete:
            self.recalculate_derived()
            return
        from core import progression
        progression.auto_subclasses(self)  # Domäne, Blutlinie, Schutzpatron der 1. Stufe (vor den TP)
        self.update_race_bonuses_and_speed()
        self.collect_proficiencies_and_languages()
        self.calculate_initial_hp()
        self.initialize_hit_dice()
        self.update_features()
        self.prepare_spellbook()
        self.initialize_spell_slots()
        self.calculate_initiative()
        self.calculate_armor_class()
        self.initialization_complete = True

    def update_race_bonuses_and_speed(self):
        self.abilities = self.base_abilities.copy()
        race_info = RACE_DATA.get(self.race, {})
        bonuses = race_info.get('ability_score_increase', {})
        for ability, bonus in bonuses.items():
            if ability in self.abilities:
                self.abilities[ability] += bonus
        # Half-elf bonuses are stored separately and applied here only (never in base_abilities)
        for ability in (self.half_elf_bonuses or {}).get('abilities', []):
            if ability in self.abilities:
                self.abilities[ability] += 1
        speed_in_meters = race_info.get('speed', 9)
        self.speed = int(speed_in_meters / 1.5)
        # Gegenstände: Attributswerte (z. B. Gürtel der Riesenstärke) und Bewegung (Rüstung, Traglast, Stiefel)
        from core import items
        self.abilities = items.adjust_abilities(self, self.abilities)
        self.speed = items.adjust_speed(self, self.speed)[0]

    def collect_proficiencies_and_languages(self):
        """Collects proficiencies and languages from race, class and stored choices."""
        race_info = RACE_DATA.get(self.race, {})
        class_info = CLASS_DATA.get(self.char_class, {})
        proficiencies = set(race_info.get('proficiencies', []))
        proficiencies.update(class_info.get('proficiencies', []))
        proficiencies.update(self.selected_skills or [])
        proficiencies.update((self.half_elf_bonuses or {}).get('skills', []))
        proficiencies.update(self.feature_proficiencies())
        self.proficiencies = sorted(proficiencies)

        languages = set(race_info.get('languages', []))
        languages.update(class_info.get('languages', []))
        languages.update(self.selected_languages or [])
        self.languages = sorted(languages)

    def calculate_initial_hp(self):
        from core import class_features
        hit_die = CLASS_DATA.get(self.char_class, {}).get("hit_die", 8)
        con_modifier = (self.abilities["Konstitution"] - 10) // 2
        self.max_hit_points = hit_die + con_modifier + class_features.hp_bonus(self)
        self.hit_points = self.max_hit_points
        self.race_hp = 0  # sync_race (über update_features) rechnet die TP aus dem Volk dazu

    def feature_proficiencies(self):
        """Übungen aus Unterklassen, Mehrfachklassen und Wahlen beim Aufstieg."""
        from core import class_features as cf
        from core import progression
        found = set(progression.multiclass_proficiencies(self))
        found.update(cf.choice(self, 'mc_skills', []) or [])
        found.update(cf.choice(self, 'lore_skills', []) or [])
        if cf.has_sub(self, cf.CLERIC, 'life'):
            found.add('Schwere Rüstung')
        if cf.invocation(self, 'beguiling'):
            found.update(('Täuschung', 'Überzeugen'))
        return found

    def initialize_hit_dice(self):
        """Initialisiert die Trefferwürfel des Charakters."""
        self.max_hit_dice = self.level
        self.hit_dice = self.level

    def initialize_spell_slots(self):
        """Initializes spell slots (string keys) based on class and level (auch Mehrfachklassen)."""
        from core import progression
        self.max_spell_slots = progression.spell_slots(self)
        self.current_spell_slots = self.max_spell_slots.copy()

    def long_rest(self):
        """Führt eine lange Rast aus. Tote (drei Fehlschläge) haben nichts davon, nur Wiederbeleben hilft."""
        from core.rules import death_status
        if death_status(self) == 'dead':
            return
        from core import class_features as cf
        cf.end_wild_shape(self)  # höchstens Druidenstufe/2 Stunden
        self.current_spell_slots = self.max_spell_slots.copy()
        # Man erhält die Hälfte der maximalen Trefferwürfel zurück (mindestens 1)
        recovered_dice = max(1, self.max_hit_dice // 2)
        self.hit_dice = min(self.max_hit_dice, self.hit_dice + recovered_dice)
        # Ladungen magischer Gegenstände auffüllen; Tränke auf Zeit und temporäre TP enden
        from core import items, conditions
        items.long_rest(self)
        conditions.long_rest(self)
        from core import class_features
        class_features.recover(self, class_features.LONG)
        self.concentration = {}
        self.refresh_item_effects()
        from core import afflictions
        notes = afflictions.disease_after_rest(self)  # Krankheiten verlaufen am Ende der Rast
        poison_notes, poison_damage = afflictions.daily_poison(self)
        self.last_rest_notes = notes + poison_notes
        if death_status(self) == 'dead':  # Erschöpfung 6 durch die Kanalpest
            return
        if afflictions.blocks_rest_healing(self):
            self.last_rest_notes.append('Kanalpest: die Rast heilt keine TP')
        else:
            self.hit_points = conditions.max_hp(self)  # nach der Rast gilt die um eine Stufe gesenkte Erschöpfung
        if poison_damage:
            self.hit_points = max(0, self.hit_points - poison_damage)

    def short_rest(self, dice_to_spend):
        """Führt eine kurze Rast aus und gibt die Menge der geheilten HP zurück.

        Klassenressourcen wie Ki, Zweite Luft oder Aktionsschub kommen zurück, Hexenmeister erhalten ihre
        Zauberplätze und Magier nutzen Arkane Erholung (einmal pro Tag, automatisch)."""
        self.last_rest_notes = self.rest_features()
        from core import conditions
        conditions.pass_hours(self, 1)  # eine Stunde vergeht: Gifte u. Ä. laufen ab
        if self.hit_dice <= 0:
            return 0

        dice_to_spend = min(dice_to_spend, self.hit_dice)
        healed_amount = 0
        from core import progression
        available = progression.available_hit_dice(self)  # Mehrfachklassen: größte Würfel zuerst
        con_modifier = (self.abilities["Konstitution"] - 10) // 2

        for index in range(dice_to_spend):
            hit_die_type = available[index] if index < len(available) else available[-1] if available else 8
            roll = random.randint(1, hit_die_type)
            healed_amount += max(0, roll + con_modifier) # Heilung kann nicht negativ sein
        from core import afflictions
        if afflictions.halves_hit_dice(self):  # Kanalpest: Trefferwürfel heilen nur halb
            healed_amount //= 2

        before = self.hit_points
        from core import conditions
        self.hit_points = min(conditions.max_hp(self), self.hit_points + healed_amount)
        self.hit_dice -= dice_to_spend
        return max(0, self.hit_points - before)  # tatsächlich geheilt, nicht über das Maximum

    def rest_features(self):
        """Merkmale einer kurzen Rast; liefert kurze Hinweise für die Anzeige."""
        from core import class_features
        from core import progression
        notes = []
        class_features.recover(self, class_features.SHORT)
        pact_level, pact_count = progression.pact_slots(self)
        if pact_count:
            key = str(pact_level)
            top = int((self.max_spell_slots or {}).get(key, 0) or 0)
            have = int((self.current_spell_slots or {}).get(key, 0) or 0)
            back = max(0, min(top, have + pact_count) - have)
            if back:
                self.current_spell_slots[key] = have + back
                notes.append('Paktmagie: Zauberplätze zurück')
        for key, label, slots in (('arcane_recovery', 'Arkane Erholung', class_features.arcane_recovery_slots),
                                  ('natural_recovery', 'Natürliche Erholung', class_features.natural_recovery_slots)):
            if class_features.resource_left(self, key):
                regained = slots(self)
                if regained:
                    class_features.spend(self, key)
                    for slot, amount in regained.items():
                        self.current_spell_slots[slot] = self.current_spell_slots.get(slot, 0) + amount
                    notes.append(f'{label}: ' + ', '.join(f'{n}× Grad {k}' for k, n in sorted(regained.items())))
        return notes

    def update_features(self):
        """Merkmale aller Klassen (bei Mehrfachklassen je nach Klassenstufe), der Unterklassen, Kampfstile und
        Talente. Eigene Einträge (Volk, Hintergrund, Notizen) bleiben erhalten."""
        from core import class_features as cf
        from core import progression, subclasses
        progression.auto_subclasses(self)
        managed = set()
        for data in CLASS_DATA.values():
            for features in (data.get('features') or {}).values():
                managed.update(f.get('name') for f in features)
        for options in subclasses.SUBCLASSES.values():
            for sub in options.values():
                for features in sub['features'].values():
                    managed.update(f['name'] for f in features)
        prefixes = ('Kampfstil:', 'Talent:', 'Unterklasse:', 'Metamagie:', 'Invokation:', 'Paktgeschenk:',
                    'Expertise:', 'Beute des Jägers:', 'Verteidigungstaktik:', 'Mehrfachangriff:',
                    'Überlegene Verteidigung:', 'Drachenvorfahr:', 'Land des Zirkels:', 'Teuflische Zähigkeit:')
        self.features = [dict(f) for f in self.features if f.get('name') not in managed
                         and not f.get('name', '').startswith(prefixes)]
        seen = set()

        def add(entry):
            key = (entry.get('name'), entry.get('desc'))
            if key not in seen:
                seen.add(key)
                self.features.append(dict(entry))

        for cls, lvl in cf.class_levels(self).items():
            sub = cf.subclass(self, cls)
            if sub:
                add({'name': f'Unterklasse: {progression.subclass_name(cls, sub)}',
                     'desc': subclasses.SUBCLASSES.get(cls, {}).get(sub, {}).get('desc', '')})
            for level in range(1, lvl + 1):
                for entry in progression.base_features(cls, level):
                    add(entry)
                if sub:
                    for entry in progression.subclass_features(cls, sub, level):
                        add(entry)
        for style in cf.styles(self):
            add({'name': f'Kampfstil: {cf.STYLE_NAMES.get(style, style)}', 'desc': FIGHTING_STYLE_DATA.get(style, '')})
        for key in getattr(self, 'feats', None) or []:
            if key in subclasses.FEATS:
                name, _need, text = subclasses.FEATS[key]
                add({'name': f'Talent: {name}', 'desc': text})
        for label, key, table in (('Metamagie', 'metamagic', subclasses.METAMAGIC),
                                  ('Invokation', 'invocations', subclasses.INVOCATIONS)):
            for value in cf.choice(self, key, []) or []:
                if value in table:
                    entry = table[value]
                    add({'name': f'{label}: {entry[0]}', 'desc': entry[-1]})
        singles = (('Paktgeschenk', 'pact', subclasses.PACT_BOONS), ('Beute des Jägers', 'hunter_prey',
                   subclasses.HUNTER_PREY), ('Verteidigungstaktik', 'hunter_defense', subclasses.HUNTER_DEFENSE),
                   ('Mehrfachangriff', 'hunter_multi', subclasses.HUNTER_MULTI),
                   ('Überlegene Verteidigung', 'hunter_superior', subclasses.HUNTER_SUPERIOR))
        for label, key, table in singles:
            value = cf.choice(self, key, '')
            if value in table:
                add({'name': f'{label}: {table[value][0]}', 'desc': table[value][1]})
        if cf.choice(self, 'dragon', '') in subclasses.DRAGONS:
            dragon = cf.choice(self, 'dragon')
            add({'name': f'Drachenvorfahr: {dragon}', 'desc': f'Schadensart {subclasses.DRAGONS[dragon]}.'})
        if cf.choice(self, 'land', '') in subclasses.LANDS:
            add({'name': f"Land des Zirkels: {cf.choice(self, 'land')}", 'desc': 'Bestimmt deine Zirkelzauber.'})
        if cf.choice(self, 'fiend_resist', ''):
            add({'name': f"Teuflische Zähigkeit: {cf.choice(self, 'fiend_resist')}", 'desc': 'Resistenz.'})
        skills = sorted(cf.expertise(self))
        if skills:
            add({'name': 'Expertise: ' + ', '.join(skills), 'desc': 'Doppelte Übung auf diese Fertigkeiten.'})
        if isinstance(getattr(self, 'spells', None), dict):
            progression.grant_subclass_spells(self)
        self.sync_race()

    def sync_race(self):
        """Volksmerkmale nachziehen (core/race_traits.py): TP der Zwergischen Zähigkeit, Zauber aus dem Volk und
        die Einträge „Volk: …“ auf dem Bogen. Mehrfach aufrufbar; ältere Spielstände bekommen fehlende TP dazu."""
        from core import conditions, race_traits
        if self.max_hit_points > 0:
            want = race_traits.hp_bonus(self)
            try:
                have = int(getattr(self, 'race_hp', 0) or 0)
            except (TypeError, ValueError):
                have = 0
            if want != have:
                self.max_hit_points = max(1, self.max_hit_points + want - have)
                self.hit_points = max(0, min(self.max_hit_points, self.hit_points + max(0, want - have)))
                conditions.cap_hit_points(self)
            self.race_hp = want
        race_traits.grant_spells(self)
        self.features = [dict(f) for f in (self.features or []) if not str(f.get('name', '')).startswith('Volk:')]
        self.features += race_traits.features(self)

    def prepare_spellbook(self):
        """Ensures the spells dictionary exists."""
        if not hasattr(self, 'spells'):
            self.spells = {}

    def level_up(self, choices):
        """Validates first, then levels up. Raises ValueError without changing anything.

        choices: 'class' (Klasse des Aufstiegs, Standard die erste Klasse), 'ability_increase', 'hp_roll',
        Zauberwahlen sowie die Wahlen aus core.progression (Unterklasse, Kampfstil, Talent …)."""
        from core import class_features as cf
        from core import progression
        data = self._validate_level_up(choices)
        old_level = self.level
        old_mod = (self.abilities['Konstitution'] - 10) // 2
        old_bonus = cf.hp_bonus(self)

        for ability in data['increases']:
            self.base_abilities[ability] += 1
        self.update_race_bonuses_and_speed()
        new_mod = (self.abilities['Konstitution'] - 10) // 2
        retro = (new_mod - old_mod) * old_level

        if data['class'] != cf.class_of(self):
            extra = dict(getattr(self, 'multiclass', None) or {})
            extra[data['class']] = extra.get(data['class'], 0) + 1
            self.multiclass = extra
        self.level = old_level + 1
        spells = data['known']
        for cantrip in data['cantrips']:
            spells.setdefault(0, []).append(cantrip)
        for name in data['spells']:
            spells.setdefault(SPELL_DATA[name]['level'], []).append(name)
        if data['rep_old']:
            for lvl, lst in spells.items():
                if lvl > 0 and data['rep_old'] in lst:
                    lst.remove(data['rep_old'])
            spells.setdefault(SPELL_DATA[data['rep_new']]['level'], []).append(data['rep_new'])
        self.spells = spells
        progression.apply_choices(self, data['class'], data['picked'])  # nach den Zaubern: Geheimnisse u. Ä.
        gain = max(1, data['hp_roll'] + new_mod) + retro + (cf.hp_bonus(self) - old_bonus)
        self.max_hit_points = max(1, self.max_hit_points + gain)
        self.hit_points = min(self.max_hit_points, max(0, self.hit_points + gain))
        from core import conditions
        conditions.cap_hit_points(self)  # Erschöpfung ab Stufe 4: halbiertes Maximum
        self.max_hit_dice = self.level
        self.hit_dice = min(self.max_hit_dice, self.hit_dice + 1)

        self.collect_proficiencies_and_languages()
        self.update_race_bonuses_and_speed()
        self.update_features()
        self._sync_spell_slots(grant_new=True)
        self.calculate_initiative()
        self.calculate_armor_class()
        return {'hp_gain': gain, 'class': data['class']}

    def apply_pending_choices(self, choices):
        """Holt offene Wahlen früherer Stufen nach (core.progression.pending_choices). ValueError ohne Änderung."""
        from core import progression
        picked = progression.check_pending(self, choices)
        progression.apply_choices(self, None, picked)
        self.collect_proficiencies_and_languages()
        self.update_features()
        self.calculate_initiative()
        self.calculate_armor_class()
        return picked

    def normalize_spells(self):
        """Converts spell dictionary keys to integers for compatibility."""
        normalized_spells = {}
        if hasattr(self, 'spells') and self.spells:
            for level_key, spell_list in self.spells.items():
                new_key = -1
                if isinstance(level_key, str):
                    if level_key == 'cantrips':
                        new_key = 0
                    elif 'level' in level_key:
                        try:
                            new_key = int(level_key.replace('level', ''))
                        except ValueError:
                            continue
                    else:
                        # Handle numeric-string keys like '2'
                        try:
                            new_key = int(level_key)
                        except ValueError:
                            continue
                elif isinstance(level_key, int):
                    new_key = level_key

                if new_key != -1:
                    if new_key not in normalized_spells:
                        normalized_spells[new_key] = []
                    for spell in spell_list:
                        if spell not in normalized_spells[new_key]:
                            normalized_spells[new_key].append(spell)
        self.spells = normalized_spells

    def calculate_initiative(self):
        """Geschicklichkeit; Alleskönner oder Bemerkenswerter Athlet geben die halbe Übung dazu."""
        from core import class_features as cf
        half = max(cf.athlete_bonus(self), self.get_proficiency_bonus() // 2 if cf.jack_of_all_trades(self) else 0)
        self.initiative = (self.abilities["Geschicklichkeit"] - 10) // 2 + half

    def get_proficiency_bonus(self):
        return (self.level - 1) // 4 + 2

    def calculate_armor_class(self):
        """RK aus Rüstung, Schild, magischen Gegenständen, Ungerüsteter Verteidigung und älteren RK-Boni."""
        from core import items
        self.armor_class = items.armor_class(self)[0]

    def to_dict(self):
        """Serializes the character object to a dictionary."""
        spells_str_keys = {str(k): list(v) for k, v in self.spells.items()}
        return {
            'character_id': self.character_id,
            'name': self.name,
            'race': self.race,
            'class_names': 2,  # Zauberer/Hexenmeister wie im Spielerhandbuch (utils/formats.CLASS_NAMES)
            'char_class': self.char_class,
            'level': self.level,
            'base_abilities': self.base_abilities,
            'abilities': self.abilities,
            'hit_points': self.hit_points,
            'max_hit_points': self.max_hit_points,
            'speed': self.speed,
            'actions_per_turn': getattr(self, 'actions_per_turn', 1),
            'initiative': self.initiative,
            'armor_class': self.armor_class,
            'inventory': self.inventory,
            'equipment': self.equipment,
            'currency': self.currency,
            'equipped_weapon': self.equipped_weapon,
            'background': self.background,
            'alignment': self.alignment,
            'personality_traits': self.personality_traits,
            'notes': str(getattr(self, 'notes', '') or ''),
            'ideals': self.ideals,
            'bonds': self.bonds,
            'flaws': self.flaws,
            'features': self.features,
            'proficiencies': self.proficiencies,
            'languages': self.languages,
            'spells': spells_str_keys,
            'max_spell_slots': self.max_spell_slots,
            'current_spell_slots': self.current_spell_slots,
            'max_hit_dice': self.max_hit_dice,
            'hit_dice': self.hit_dice,
            'fighting_style': self.fighting_style,
            'selected_skills': self.selected_skills,
            'selected_languages': self.selected_languages,
            'half_elf_bonuses': self.half_elf_bonuses,
            'death_saves': self._death_save_state(),
            'initialization_complete': self.initialization_complete,
            'attacks': getattr(self, 'attacks', []),
            'attack_bonus': getattr(self, 'attack_bonus', 0),
            'proficiency': getattr(self, 'proficiency', 0),
            'appearance': dict(getattr(self, 'appearance', None) or {}),
            'temp_hp': int(getattr(self, 'temp_hp', 0) or 0),
            'active_effects': copy.deepcopy(getattr(self, 'active_effects', None) or []),
            'conditions': copy.deepcopy(getattr(self, 'conditions', None) or []),
            'experience': int(getattr(self, 'experience', 0) or 0),
            'race_hp': int(getattr(self, 'race_hp', 0) or 0),
            'used_resources': dict(getattr(self, 'used_resources', None) or {}),
            'concentration': dict(getattr(self, 'concentration', None) or {}),
            'inspiration': bool(getattr(self, 'inspiration', False)),
            'subclasses': dict(getattr(self, 'subclasses', None) or {}),
            'class_choices': copy.deepcopy(getattr(self, 'class_choices', None) or {}),
            'feats': list(getattr(self, 'feats', None) or []),
            'multiclass': dict(getattr(self, 'multiclass', None) or {}),
            'wild_shape': dict(self.wild_shape) if isinstance(getattr(self, 'wild_shape', None), dict) else None,
            'fasting_days': int(getattr(self, 'fasting_days', 0) or 0),
            'projects': copy.deepcopy(getattr(self, 'projects', None) or {}),
        }

    @classmethod
    def from_dict(cls, data):
        """Creates a character from validated data (whitelisted fields only)."""
        from utils.formats import validate_character  # lazy import avoids import cycle
        data = validate_character(data)
        char = cls(data['name'], data['race'], data['char_class'])
        if data.get('character_id'):
            char.character_id = str(data['character_id'])
        fields = [
            'attacks', 'attack_bonus', 'proficiency',
            'level', 'base_abilities', 'abilities', 'hit_points', 'max_hit_points', 'speed',
            'actions_per_turn', 'initiative', 'armor_class', 'inventory', 'equipment',
            'currency', 'equipped_weapon', 'background', 'alignment', 'personality_traits', 'notes',
            'ideals', 'bonds', 'flaws', 'features', 'proficiencies', 'languages', 'spells',
            'max_spell_slots', 'current_spell_slots', 'max_hit_dice', 'hit_dice',
            'fighting_style', 'selected_skills', 'selected_languages', 'half_elf_bonuses',
            'death_saves', 'appearance', 'temp_hp', 'active_effects', 'conditions', 'experience', 'race_hp',
            'used_resources', 'concentration', 'inspiration', 'subclasses', 'class_choices', 'feats', 'multiclass',
            'wild_shape', 'fasting_days', 'projects',
        ]
        for key in fields:
            if key in data:
                setattr(char, key, copy.deepcopy(data[key]))
        char.normalize_spells()
        char.max_spell_slots = {str(k): v for k, v in (char.max_spell_slots or {}).items()}
        char.current_spell_slots = {str(k): v for k, v in (char.current_spell_slots or {}).items()}
        char.initialization_complete = bool(data.get('initialization_complete')) or data.get('max_hit_points', 0) > 0
        if 'abilities' not in data:
            char.update_race_bonuses_and_speed()
        if char.initialization_complete:
            char.sync_race()  # ältere Spielstände: Volksmerkmale nachtragen
        return char
    def _death_save_state(self):
        from core.rules import death_save_state  # lazy import avoids import cycle
        return death_save_state(self)

    def refresh_item_effects(self):
        """Nach Ausrüsten, Einstimmen oder Tränken: Attribute, Bewegung, Initiative und RK neu berechnen.

        Ändert sich die Konstitution (z. B. Amulett der Gesundheit), ändern sich die maximalen TP mit.
        """
        old_mod = (self.abilities.get('Konstitution', 10) - 10) // 2
        self.update_race_bonuses_and_speed()
        delta = ((self.abilities.get('Konstitution', 10) - 10) // 2 - old_mod) * self.level
        if delta and self.max_hit_points > 0:
            self.max_hit_points = max(1, self.max_hit_points + delta)
            self.hit_points = max(0, min(self.max_hit_points, self.hit_points + delta))
        self.calculate_initiative()
        self.calculate_armor_class()

    def recalculate_derived(self):
        """Recalculates derived values while preserving HP, resources, choices and inventory."""
        old_mod = (self.abilities.get('Konstitution', 10) - 10) // 2
        self.update_race_bonuses_and_speed()
        new_mod = (self.abilities.get('Konstitution', 10) - 10) // 2
        delta = (new_mod - old_mod) * self.level
        if delta:
            self.max_hit_points = max(1, self.max_hit_points + delta)
            self.hit_points = max(0, self.hit_points + delta)
        self.hit_points = min(self.hit_points, self.max_hit_points)
        self.collect_proficiencies_and_languages()
        from core import class_features as cf
        bonus = cf.hp_bonus(self)
        self.update_features()  # setzt fehlende Unterklassen (alte Spielstände)
        bonus = cf.hp_bonus(self) - bonus  # Drakonische Widerstandskraft kommt dazu
        if bonus:
            self.max_hit_points += bonus
            self.hit_points = min(self.max_hit_points, self.hit_points + bonus)
        from core import conditions
        conditions.cap_hit_points(self)
        self.prepare_spellbook()
        self.max_hit_dice = self.level
        self.hit_dice = max(0, min(self.hit_dice, self.max_hit_dice))
        self._sync_spell_slots()
        self.calculate_initiative()
        self.calculate_armor_class()
    def _sync_spell_slots(self, grant_new=False):
        """Updates max slots to the current level without refilling used slots."""
        from core import progression
        new_max = progression.spell_slots(self)
        old_max = {str(k): v for k, v in (self.max_spell_slots or {}).items()}
        cur = {str(k): v for k, v in (self.current_spell_slots or {}).items()}
        result = {}
        for k, v in new_max.items():
            if grant_new:
                c = cur.get(k, 0) + max(0, v - old_max.get(k, 0))
            else:
                c = cur.get(k, v)
            result[k] = max(0, min(v, c))
        self.max_spell_slots = new_max
        self.current_spell_slots = result
    def _spell_dict_copy(self):
        """Non-mutating copy of self.spells with integer keys."""
        result = {}
        for key, spell_list in (self.spells or {}).items():
            try:
                k = 0 if key == 'cantrips' else int(str(key).replace('level', ''))
            except ValueError:
                continue
            bucket = result.setdefault(k, [])
            for spell in spell_list:
                if spell not in bucket:
                    bucket.append(spell)
        return result
    def _validate_level_up(self, choices):
        """Validates all level-up choices without mutating the character."""
        from core import class_features as cf
        from core import progression
        if not isinstance(choices, dict):
            raise ValueError('Ungültige Auswahl für den Stufenaufstieg.')
        if self.level >= 20:
            raise ValueError('Maximalstufe 20 ist bereits erreicht.')
        cls = choices.get('class') or cf.class_of(self)
        if not isinstance(cls, str):
            raise ValueError('Ungültige Klasse.')
        problem = progression.multiclass_problem(self, cls)
        if problem:
            raise ValueError(problem)
        class_level = cf.level_in(self, cls) + 1
        hit_die = progression.hit_die_of(cls)
        picked = progression.check_choices(self, cls, class_level, choices)

        increases = list(choices.get('ability_increase') or [])
        if len(increases) not in (0, 2):
            raise ValueError('Es müssen genau 2 Attributspunkte verteilt werden.')
        eligible = progression.is_asi(cls, class_level) and not picked.get('feat')
        if bool(increases) != eligible:
            raise ValueError('Attributsauswahl passt nicht zu dieser Stufe.')
        for ability in set(increases):
            if ability not in self.base_abilities:
                raise ValueError(f'Unbekanntes Attribut: {ability}')
            if self.abilities[ability] + increases.count(ability) > 20:
                raise ValueError(f'{ability} kann nicht über 20 steigen.')

        roll = choices.get('hp_roll')
        if roll is None:
            roll = random.randint(1, hit_die)
        elif isinstance(roll, bool) or not isinstance(roll, int) or not 1 <= roll <= hit_die:
            raise ValueError('Ungültiger HP-Wurf.')

        spells = self._spell_dict_copy()
        known = {s for lvl, lst in spells.items() if lvl > 0 for s in lst}
        known_cantrips = set(spells.get(0, []))
        new_cantrips = list(choices.get('new_cantrips') or [])
        new_spells = list(choices.get('new_spells') or [])
        rep_old = choices.get('replaced_spell')
        rep_new = choices.get('replacement_spell')
        none_vals = (None, '', 'Keiner')
        if rep_old in none_vals and rep_new in none_vals:
            rep_old = rep_new = None
        elif rep_old in none_vals or rep_new in none_vals:
            raise ValueError('Zauberwechsel benötigt alten und neuen Zauber.')

        learning = progression.spell_learning(self, cls)
        if new_cantrips or new_spells or rep_old:
            if not learning['max_level'] and not learning['cantrips']:
                raise ValueError('Diese Klasse lernt auf dieser Stufe keine Zauber.')
            max_level = learning['max_level']
            spell_list = learning['list']

            def names_at(level):
                return spell_list.get(level) or []

            if len(new_cantrips) != len(set(new_cantrips)) or len(new_cantrips) > learning['cantrips']:
                raise ValueError('Zu viele Zaubertricks gewählt.')
            for c in new_cantrips:
                if c not in names_at(0) or c in known_cantrips:
                    raise ValueError(f'Zaubertrick nicht erlaubt: {c}')
            if len(new_spells) != len(set(new_spells)) or len(new_spells) > learning['spells']:
                raise ValueError('Zu viele Zauber gewählt.')

            def check_new(name):
                lvl = SPELL_DATA.get(name, {}).get('level', -1)
                if not 1 <= lvl <= max_level or name not in names_at(lvl):
                    raise ValueError(f'Zauber nicht erlaubt: {name}')

            for s in new_spells:
                check_new(s)
                if s in known:
                    raise ValueError(f'Zauber bereits bekannt: {s}')
            if rep_old:
                if not learning['replace']:
                    raise ValueError('Diese Klasse darf keine Zauber tauschen.')
                if rep_old not in known:
                    raise ValueError(f'Zauber nicht bekannt: {rep_old}')
                check_new(rep_new)
                if rep_new == rep_old or rep_new in known or rep_new in new_spells:
                    raise ValueError(f'Ungültiger Ersatzzauber: {rep_new}')

        return {'increases': increases, 'hp_roll': roll, 'cantrips': new_cantrips, 'class': cls,
                'picked': picked, 'spells': new_spells, 'rep_old': rep_old, 'rep_new': rep_new, 'known': spells}
