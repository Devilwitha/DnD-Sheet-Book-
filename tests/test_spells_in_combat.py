"""Kampfzauber auf der Karte: Werte, Hochstufen, Zauberplätze, Aktionen, Zustände und neue Rettungswürfe."""
import random

import pytest

from core import combat, conditions, spells
from core.character import Character
from core.enemy import ALLY, Enemy
from core.game_manager import GameManager
from utils.data_manager import SPELL_DATA


class FixedRng(random.Random):
    """Würfelt immer das Maximum, außer ein fester Wert ist gesetzt."""

    def __init__(self, value=None):
        super().__init__(1)
        self.value = value

    def randint(self, a, b):
        return b if self.value is None else max(a, min(b, self.value))


def caster(name='Lyra', cls='Magier', level=1, spells_known=None, **abilities):
    hero = Character(name, 'Mensch', cls)
    hero.base_abilities = {'Stärke': 8, 'Geschicklichkeit': 14, 'Konstitution': 14, 'Intelligenz': 16,
                           'Weisheit': 16, 'Charisma': 10, **abilities}
    hero.abilities = dict(hero.base_abilities)
    hero.initialize_character()
    hero.abilities = dict(hero.base_abilities)  # ohne Volksbonus, damit die Zahlen fest sind
    hero.level = level
    hero.initialize_spell_slots()
    hero.spells = {lvl: list(names) for lvl, names in (spells_known or {}).items()}
    hero.hit_points = hero.max_hit_points
    return hero


def goblin(name='Goblin #1', hp=7, creature='humanoid', **extra):
    enemy = Enemy(name, hp, 13, [{'name': 'Krummsäbel', 'to_hit': 4, 'damage': '1d6+2'}], **extra)
    enemy.creature_type = creature
    return enemy


def arena(rows=8, cols=12):
    tiles = {(r, c): {'type': 'Floor', 'object': None, 'furniture': None} for r in range(rows) for c in range(cols)}
    return {'rows': rows, 'cols': cols, 'tiles': tiles}


def session(*figures):
    gm = GameManager(lambda m: None)
    gm.map_data = arena()
    gm.offline_players = [f for f, _ in figures if isinstance(f, Character)]
    gm.enemies = [f for f, _ in figures if isinstance(f, Enemy)]
    for figure, pos in figures:
        gm.map_data['tiles'][pos]['object'] = figure.name
    gm.initiative_order = [(20 - i, f.name) for i, (f, _) in enumerate(figures)]
    gm.current_turn_index = 0
    gm.round_number = 1
    gm.start_next_turn()
    return gm


# -- Daten und Werte -------------------------------------------------------------------
def test_every_combat_spell_exists_in_the_spell_list_with_sensible_fields():
    from core.class_features import SPELL_BUFFS
    kinds = {'attack', 'save', 'auto', 'heal', 'stabilize', 'sleep', 'buff', 'temp', 'teleport', 'mark', 'light',
             'darkness', 'word', 'cure', 'revive', 'dispel', 'summon', 'lock'}
    for name, effect in spells.EFFECTS.items():
        assert name in SPELL_DATA, name
        assert effect['kind'] in kinds, name
        if effect['kind'] == 'save':
            assert effect['save'] in conditions.SAVE_ABILITIES, name
        for key in effect.get('conditions', ()):
            assert key in conditions.CONDITIONS, name
        for key in effect.get('cures', ()):
            assert key in conditions.CONDITIONS or key in (conditions.EXHAUSTION, conditions.BRIEF_MADNESS), name
        for key, label in effect.get('options', ()):
            assert key and label, name
        if effect['kind'] == 'dispel':
            assert effect.get('range'), name
            continue
        if effect['kind'] == 'summon':
            from core import summons
            assert effect.get('range') and (effect.get('options') or name in summons.CUSTOM), name
            continue
        if effect['kind'] in ('cure', 'revive'):
            assert effect['kind'] == 'revive' or effect['cures'], name
            continue
        if effect['kind'] in ('buff', 'mark'):
            assert effect['buff'] in SPELL_BUFFS and (effect.get('self') or effect.get('targets', 1) >= 1), name
            continue
        if effect['kind'] in ('temp', 'teleport'):
            assert effect.get('temp') or effect.get('range'), name
            continue
        if effect['kind'] == 'light':
            bright, dim = effect['light']
            assert bright + dim > 0 and effect.get('range'), name
            continue
        if effect['kind'] == 'darkness':
            assert effect['radius'] > 0 and effect.get('range'), name
            continue
        if effect['kind'] == 'lock':
            assert effect['mode'] in ('open', 'seal') and effect.get('range'), name
            continue
        if effect['kind'] == 'sleep':
            assert effect['pool'] and effect['area'], name
            assert effect.get('pool_condition', 'unconscious') in conditions.CONDITIONS, name
            continue
        if effect.get('repeat'):
            assert (effect.get('repeat_save') or effect.get('save')) in conditions.SAVE_ABILITIES, name
        for key in ('worse', 'immune'):
            assert effect.get(key, 'prone') in conditions.CONDITIONS, name
        for limit, keys, rounds in effect.get('tiers', ()):
            assert limit > 0 and (keys == 'kill' or all(k in conditions.CONDITIONS for k in keys)), name
        for ray in effect.get('rays', ()):
            assert ray.get('type') or (ray['condition'] in conditions.CONDITIONS
                                       and ray['save'] in conditions.SAVE_ABILITIES), name
        assert (effect.get('damage') or effect.get('heal') or effect.get('conditions') or effect.get('push')
                or effect.get('tiers') or effect.get('kill') or effect['kind'] == 'stabilize'
                or effect.get('silence') or effect.get('banish') or effect.get('barrier') or effect.get('globe')), name
    assert spells.CONCENTRATION <= set(SPELL_DATA)  # Namen wie in der Zauberliste


def test_attack_bonus_and_save_dc_come_from_the_casting_ability():
    wizard = caster(level=1)
    assert spells.casting_numbers(wizard) == (5, 13, 3)  # Übung +2, Intelligenz 16
    cleric = caster('Brom', 'Kleriker', level=5, Weisheit=18)
    assert spells.casting_numbers(cleric) == (7, 15, 4)
    elf = caster('Elva', 'Kämpfer', Intelligenz=14)
    elf.race = 'Elf (Hochelf)'
    assert spells.casting_ability(elf) == 'Intelligenz'


def test_cantrips_grow_with_character_level():
    for level, dice in ((1, '1d10'), (5, '2d10'), (11, '3d10'), (17, '4d10')):
        action = spells.build(caster(level=level), 'Feuerpfeil', 0)
        assert action['damage'] == dice
        assert action['beams'] == 1
    assert spells.build(caster('W', 'Zauberer', level=11), 'Schauriger Strahl', 0)['beams'] == 3


def test_higher_slots_add_dice_or_rays():
    wizard = caster(level=9)
    assert spells.build(wizard, 'Feuerball', 3)['damage'] == '8d6'
    assert spells.build(wizard, 'Feuerball', 5)['damage'] == '10d6'
    assert spells.build(wizard, 'Magisches Geschoss', 2)['damage'] == '4d4+4'
    assert spells.build(wizard, 'Sengender Strahl', 4)['beams'] == 5
    assert spells.build(wizard, 'Wunden heilen', 3)['heal'] == '3d8+MOD'
    cleric = caster('Brom', 'Kleriker', level=9)
    assert spells.build(cleric, 'Geisterwaffe', 3)['damage'] == '1d8+MOD'  # +1W8 erst je zwei Grade
    assert spells.build(cleric, 'Geisterwaffe', 4)['damage'] == '2d8+MOD'
    with pytest.raises(ValueError):
        spells.build(wizard, 'Feuerball', 2)
    with pytest.raises(ValueError):
        spells.build(wizard, 'Thaumaturgie', 0)


def test_castable_lists_only_known_combat_spells_with_free_slots():
    wizard = caster(spells_known={0: ['Feuerpfeil', 'Thaumaturgie'], 1: ['Magisches Geschoss', 'Schild']})
    wizard.current_spell_slots = {'1': 0, '2': 1}
    listed = {e['name']: e['slots'] for e in spells.castable(wizard)}
    assert listed == {'Feuerpfeil': [0], 'Magisches Geschoss': [2], 'Thaumaturgie': [0]}  # Schild: von selbst
    assert spells.effect_of('Thaumaturgie')['kind'] == 'narrative'
    text = spells.summary(wizard, 'Feuerpfeil')
    assert 'Angriff +5' in text and '1W10 Feuer' in text and 'Reichweite 24' in text
    assert 'Gelähmt' in spells.summary(wizard, 'Person festhalten', 2)


# -- Wirken auf der Karte --------------------------------------------------------------
def test_fire_bolt_hits_with_the_spell_attack_and_uses_the_action_but_no_slot():
    wizard = caster(spells_known={0: ['Feuerpfeil']})
    gob = goblin(hp=30)
    gm = session((wizard, (0, 0)), (gob, (0, 6)))
    slots = dict(wizard.current_spell_slots)
    result = gm.cast_spell_action(wizard.name, 'Feuerpfeil', 0, (0, 6), rng=FixedRng(15))
    assert result['success'], result
    assert result['results'][0]['damage'] == 10 and gob.hp == 20
    assert gm.turn_action_state['attacks_left'] == 0
    assert wizard.current_spell_slots == slots
    assert 'Lyra – Feuerpfeil: Goblin #1 10 Schaden' in result['text']
    again = gm.cast_spell_action(wizard.name, 'Feuerpfeil', 0, (0, 6))
    assert again['success'] is False and 'Aktion' in again['reason']


def test_magic_missile_spends_the_chosen_slot_and_always_hits():
    wizard = caster(level=3, spells_known={1: ['Magisches Geschoss']})
    gob = goblin(hp=40)
    gm = session((wizard, (0, 0)), (gob, (4, 8)))
    wizard.current_spell_slots = {'1': 2, '2': 1}
    result = gm.cast_spell_action(wizard.name, 'Magisches Geschoss', 2, (4, 8), rng=FixedRng(1))
    assert result['success'] and result['results'][0]['damage'] == 8  # 4 × (1 + 1)
    assert wizard.current_spell_slots == {'1': 2, '2': 0}
    assert 'Grad 2' in result['text']


def test_casting_is_refused_off_turn_without_slots_or_for_unknown_spells():
    wizard = caster(spells_known={1: ['Magisches Geschoss']})
    gob = goblin()
    gm = session((gob, (0, 6)), (wizard, (0, 0)))  # der Goblin ist am Zug
    assert 'nicht am Zug' in gm.cast_spell_action(wizard.name, 'Magisches Geschoss', 1, (0, 6))['reason']
    gm.current_turn_index = 1
    gm.start_next_turn()
    assert 'nicht bekannt' in gm.cast_spell_action(wizard.name, 'Feuerball', 3, (0, 6))['reason']
    wizard.current_spell_slots = {'1': 0}
    assert 'Zauberplatz' in gm.cast_spell_action(wizard.name, 'Magisches Geschoss', 1, (0, 6))['reason']
    wizard.spells = {1: ['Schild']}
    assert 'von selbst als Reaktion' in gm.cast_spell_action(wizard.name, 'Schild', 1, (0, 6))['reason']


def test_healing_word_is_a_bonus_action_and_heals_an_ally_at_range():
    cleric = caster('Brom', 'Kleriker', spells_known={1: ['Heilendes Wort']})
    friend = caster('Kira', 'Kämpfer')
    friend.hit_points = 1
    gm = session((cleric, (0, 0)), (friend, (5, 5)), (goblin(), (7, 11)))
    result = gm.cast_spell_action(cleric.name, 'Heilendes Wort', 1, (5, 5), rng=FixedRng(4))
    assert result['success'] and friend.hit_points == 1 + 4 + 3 + 3  # Jünger des Lebens (Lebensdomäne): 2 + Grad
    assert gm.turn_action_state['attacks_left'] == 1 and gm.turn_action_state['bonus_used'] is True
    cleric.current_spell_slots['1'] = 1
    assert 'Bonusaktion' in gm.cast_spell_action(cleric.name, 'Heilendes Wort', 1, (5, 5))['reason']


def test_hold_person_paralyzes_humanoids_until_a_repeated_save_succeeds():
    cleric = caster('Brom', 'Kleriker', level=3, spells_known={2: ['Person festhalten']})
    gob = goblin(saves={'Weisheit': -10})
    wolf = goblin('Wolf #1', creature='beast')
    gm = session((cleric, (0, 0)), (gob, (0, 5)), (wolf, (2, 5)))
    result = gm.cast_spell_action(cleric.name, 'Person festhalten', 2, (0, 5), rng=FixedRng(1))
    assert result['success'] and result['conditions'] == ['Goblin #1']
    entry = [e for e in gob.conditions if e['key'] == 'paralyzed'][0]
    assert entry == {'key': 'paralyzed', 'rounds': 10, 'spell': 'Person festhalten', 'save': 'Weisheit', 'dc': 13,
                     'by': 'Brom'}
    assert gm.get_character_or_enemy_by_name('Brom').concentration == {'spell': 'Person festhalten', 'rounds': 10}
    assert 'Goblin #1: Gelähmt' in result['text']
    assert not conditions.can_act(gob)
    gm.end_of_turn_effects(gob)  # Rettungswurf misslingt immer
    assert conditions.has(gob, 'paralyzed')
    gob.saves = {'Weisheit': 30}
    ended = gm.end_of_turn_effects(gob)
    assert ended == ['Gelähmt'] and not conditions.has(gob, 'paralyzed')
    # Kein Humanoide: keine Wirkung
    cleric.current_spell_slots['2'] = 1
    gm.turn_action_state.update(attacks_left=1, action_used=False)
    beast = gm.cast_spell_action(cleric.name, 'Person festhalten', 2, (2, 5), rng=FixedRng(1))
    assert beast['success'] and beast['conditions'] == [] and not wolf.conditions
    assert 'Wolf #1: keine Wirkung' in beast['text']


def test_hideous_laughter_leaves_the_target_prone_when_it_ends():
    wizard = caster(spells_known={1: ['Abscheuliches Lachen']})
    gob = goblin(saves={'Weisheit': -10})
    gm = session((wizard, (0, 0)), (gob, (0, 4)))
    gm.cast_spell_action(wizard.name, 'Abscheuliches Lachen', 1, (0, 4), rng=FixedRng(1))
    assert {e['key'] for e in gob.conditions} == {'prone', 'incapacitated'}
    gob.saves = {'Weisheit': 30}
    gm.end_of_turn_effects(gob)
    assert [e['key'] for e in gob.conditions] == ['prone']


def test_fireball_hits_everyone_in_the_area_and_halves_on_a_save():
    wizard = caster(level=5, spells_known={3: ['Feuerball']})
    tough = goblin('Ork #1', hp=60, saves={'Geschicklichkeit': 30})
    weak = goblin('Goblin #2', hp=60, saves={'Geschicklichkeit': -10})
    gm = session((wizard, (0, 0)), (tough, (5, 8)), (weak, (5, 9)))
    result = gm.cast_spell_action(wizard.name, 'Feuerball', 3, (5, 8), rng=FixedRng(3))
    damage = {r['name']: r['damage'] for r in result['results']}
    assert damage == {'Ork #1': 12, 'Goblin #2': 24}  # 8W6 mit lauter Dreien, halbiert beim Erfolg


def test_spirit_guardians_spare_allies_around_the_caster():
    cleric = caster('Brom', 'Kleriker', level=5, spells_known={3: ['Geisterwächter']})
    friend = caster('Kira', 'Kämpfer')
    helper = goblin('Söldner #1', hp=30)
    helper.faction = ALLY
    gob = goblin(hp=30, saves={'Weisheit': -10})
    gm = session((cleric, (3, 3)), (friend, (3, 4)), (helper, (2, 3)), (gob, (4, 4)))
    hp_before = friend.hit_points
    result = gm.cast_spell_action(cleric.name, 'Geisterwächter', 3, None, rng=FixedRng(2))
    assert result['success'] and result['results'] == [] and gob.hp == 30  # wirkt erst zu Zugbeginn oder beim Betreten
    for figure in (friend, helper, gob):
        gm.start_of_turn_effects(figure, rng=FixedRng(2))
    assert friend.hit_points == hp_before and helper.hp == 30 and gob.hp == 30 - 6


def test_scorching_ray_rolls_each_ray_and_stops_when_the_target_falls():
    wizard = caster(level=3, spells_known={2: ['Sengender Strahl']})
    gob = goblin(hp=10)
    gm = session((wizard, (0, 0)), (gob, (0, 6)), (goblin('Goblin #2'), (7, 11)))
    result = gm.cast_spell_action(wizard.name, 'Sengender Strahl', 2, (0, 6), rng=FixedRng(12))
    assert result['success'] and result['defeated'] == ['Goblin #1']
    assert len(result['results']) == 1  # der erste Strahl (12 Schaden) reicht, die übrigen verfallen


def test_vampiric_touch_heals_the_caster_by_half_the_damage():
    wizard = caster(level=5, spells_known={3: ['Vampirische Berührung']})
    wizard.max_hit_points, wizard.hit_points = 40, 5
    gob = goblin(hp=40)
    gm = session((wizard, (0, 0)), (gob, (1, 1)))
    result = gm.cast_spell_action(wizard.name, 'Vampirische Berührung', 3, (1, 1), rng=FixedRng(15))
    assert result['results'][0]['damage'] == 18
    assert wizard.hit_points == 5 + 9 and 'heilt 9 TP' in result['text']


def test_dm_override_casts_outside_the_turn_but_still_spends_the_slot():
    wizard = caster(spells_known={1: ['Brennende Hände']})
    gob = goblin(hp=30, saves={'Geschicklichkeit': -10})
    gm = session((gob, (0, 2)), (wizard, (0, 0)))
    result = gm.cast_spell_action(wizard.name, 'Brennende Hände', 1, (0, 1), dm_override=True, rng=FixedRng(2))
    assert result['success'] and gob.hp == 30 - 6
    assert wizard.current_spell_slots['1'] == 1


def test_spell_conditions_survive_validation_and_drop_bad_fields():
    raw = [{'key': 'paralyzed', 'rounds': 10, 'spell': 'Person festhalten', 'save': 'Weisheit', 'dc': 13},
           {'key': 'blinded', 'rounds': 3, 'spell': 'Blindheit/Taubheit', 'save': 'Glück', 'dc': 13},
           {'key': 'restrained', 'rounds': 2, 'spell': 'x' * 80, 'save': 'Stärke', 'dc': 12}]
    assert conditions.normalize(raw) == [raw[0], {'key': 'blinded', 'rounds': 3, 'spell': 'Blindheit/Taubheit'},
                                         {'key': 'restrained', 'rounds': 2}]
    figure = goblin()
    figure.conditions = conditions.normalize(raw)
    assert conditions.repeat_saves(figure) == {'Person festhalten': ('Weisheit', 13)}
    # Der Dialog der Spielleitung behält die Angaben für Zustände, die gewählt bleiben
    kept = conditions.apply_selection(figure.conditions, {'paralyzed', 'poisoned'}, rounds=2)
    assert {'key': 'paralyzed', 'rounds': 10, 'spell': 'Person festhalten', 'save': 'Weisheit', 'dc': 13} in kept
    assert {'key': 'poisoned', 'rounds': 2} in kept


def test_paralyzed_target_fails_strength_and_dexterity_saves_against_spells():
    wizard = caster(spells_known={1: ['Brennende Hände']})
    gob = goblin(hp=40, saves={'Geschicklichkeit': 30})
    conditions.add(gob, 'paralyzed')
    gm = session((wizard, (0, 0)), (gob, (0, 1)))
    result = gm.cast_spell_action(wizard.name, 'Brennende Hände', 1, (0, 1), rng=FixedRng(2))
    assert result['results'][0]['saved'] is False and gob.hp == 40 - 6
    assert combat.roll_save(gob, 'Weisheit', 10, FixedRng(15))['success']  # Weisheit ist nicht betroffen


def test_mod_in_dice_expressions_is_the_casting_modifier():
    from core import items
    assert items.roll('1d8+MOD', FixedRng(8), 3) == 11  # „MOD“ wurde früher als ungültig abgelehnt
    assert items.roll('2W6-MOD', FixedRng(1), 1) == 1
    cleric = caster('Brom', 'Kleriker')
    friend = caster('Kira', 'Kämpfer')
    friend.hit_points = 1
    gm = session((cleric, (0, 0)), (friend, (0, 1)))
    staff = items.add_to_inventory(cleric, items.new_entry('Stab der Heilung'))
    index = cleric.inventory.index(staff)
    items.attune(cleric, index)
    result = gm.use_item_action(cleric.name, index, (0, 1), rng=FixedRng(5))
    assert result['success'] and friend.hit_points == 1 + 5 + 3


def test_a_downed_caster_is_told_why_no_spell_works():
    wizard = caster(spells_known={0: ['Feuerpfeil']})
    gm = session((wizard, (0, 0)), (goblin(), (0, 5)))
    wizard.hit_points = 0
    gm.start_next_turn()
    assert gm.cast_spell_action(wizard.name, 'Feuerpfeil', 0, (0, 5))['reason'] == 'Bei 0 TP kann die Figur nicht handeln.'
