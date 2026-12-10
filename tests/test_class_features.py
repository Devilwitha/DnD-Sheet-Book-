"""Klassenmerkmale im Kampf: Zusatzangriff, Ressourcen, Kampfstile, Klassenaktionen, Reaktionen und Konzentration."""
import random

import pytest

from core import class_features as cf
from core import combat, conditions, items, rules
from core.character import Character
from core.enemy import Enemy
from core.game_manager import GameManager
from utils.formats import ValidationError, validate_character


class FixedRng(random.Random):
    """Würfelt immer den festen Wert (begrenzt auf den Würfel); ohne Wert das Maximum."""

    def __init__(self, value=None):
        super().__init__(1)
        self.value = value

    def randint(self, a, b):
        return b if self.value is None else max(a, min(b, self.value))


class Seq(random.Random):
    """Feste Würfe nacheinander, danach immer der letzte Wert."""

    def __new__(cls, *values):
        # Python 3.10 lehnt mehrere Argumente in Random.__new__ ab.
        return super().__new__(cls)

    def __init__(self, *values):
        super().__init__(1)
        self.values = list(values)

    def randint(self, a, b):
        value = self.values.pop(0) if len(self.values) > 1 else self.values[0]
        return max(a, min(b, value))


def hero(name='Kira', cls='Kämpfer', level=1, weapon=None, shield=False, armor=None, style=None, **abilities):
    char = Character(name, 'Mensch', cls)
    char.base_abilities = {'Stärke': 16, 'Geschicklichkeit': 16, 'Konstitution': 14, 'Intelligenz': 10,
                           'Weisheit': 14, 'Charisma': 14, **abilities}
    char.initialize_character()
    char.abilities = dict(char.base_abilities)
    char.level = level
    char.max_hit_points = char.hit_points = 10 * level
    char.initialize_spell_slots()
    char.fighting_style = style
    for name_ in [n for n in (weapon, 'Schild' if shield else None, armor) if n]:
        items.add_to_inventory(char, items.new_entry(name_))
        items.equip(char, len(char.inventory) - 1)
    char.refresh_item_effects()
    char.abilities = dict(char.base_abilities)
    return char


def goblin(name='Goblin #1', hp=40, ac=12, creature='humanoid', **extra):
    enemy = Enemy(name, hp, ac, [{'name': 'Krummsäbel', 'to_hit': 4, 'damage': '1d6+2', 'type': 'Hieb'}], **extra)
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


def turn_of(gm, name):
    gm.current_turn_index = [n for _r, n in gm.initiative_order].index(name)
    gm.start_next_turn()


# -- Zusatzangriff und Aktionsschub ----------------------------------------------------------
@pytest.mark.parametrize('cls, level, attacks', [
    ('Kämpfer', 4, 1), ('Kämpfer', 5, 2), ('Kämpfer', 11, 3), ('Kämpfer', 20, 4), ('Barbar', 5, 2),
    ('Mönch', 5, 2), ('Paladin', 5, 2), ('Waldläufer', 5, 2), ('Schurke', 5, 1), ('Magier', 20, 1)])
def test_extra_attack_follows_class_and_level(cls, level, attacks):
    assert cf.attacks_per_action(hero(cls=cls, level=level)) == attacks


def test_fighter_attacks_twice_then_the_action_is_spent_until_action_surge():
    kira = hero(level=5, weapon='Langschwert')
    gob = goblin()
    gm = session((kira, (0, 0)), (gob, (0, 1)))
    assert gm.turn_action_state['attacks_left'] == 2
    assert gm.handle_attack(kira.name, gob.name, rng=FixedRng(15))['hit']
    assert gm.turn_action_state['attacks_left'] == 1 and gm.turn_action_state['action_used']
    assert gm.use_feature(kira.name, 'dash')['reason'] == 'Die Aktion ist in diesem Zug schon verbraucht.'
    gm.handle_attack(kira.name, gob.name, rng=FixedRng(15))
    assert gm.handle_attack(kira.name, gob.name)['reason'] == 'No attacks left.'
    surge = gm.use_feature(kira.name, 'action_surge')
    assert surge['success'] and gm.turn_action_state['attacks_left'] == 2
    assert cf.resource_left(kira, 'action_surge') == 0
    assert gm.use_feature(kira.name, 'action_surge')['reason'] == 'Aktionsschub ist bis zur nächsten Rast verbraucht.'
    kira.short_rest(0)
    assert cf.resource_left(kira, 'action_surge') == 1


def test_action_surge_before_attacking_gives_a_second_full_action_later():
    kira = hero(level=5, weapon='Langschwert')
    gob = goblin(hp=200)
    gm = session((kira, (0, 0)), (gob, (0, 1)))
    gm.use_feature(kira.name, 'action_surge')
    for _ in range(4):
        assert gm.handle_attack(kira.name, gob.name, rng=FixedRng(15))['success']
    assert gm.handle_attack(kira.name, gob.name)['reason'] == 'No attacks left.'


def test_second_wind_heals_as_a_bonus_action_once_per_rest():
    kira = hero(level=3)
    kira.hit_points = 5
    gm = session((kira, (0, 0)), (goblin(), (5, 5)))
    result = gm.use_feature(kira.name, 'second_wind', rng=FixedRng(6))
    assert result['success'] and kira.hit_points == 5 + 6 + 3
    assert gm.turn_action_state['bonus_used'] and gm.action_ready()
    turn_of(gm, kira.name)
    assert 'verbraucht' in gm.use_feature(kira.name, 'second_wind')['reason']


# -- Barbar -------------------------------------------------------------------------------------
def test_rage_adds_damage_resists_physical_hits_and_ends_at_zero_hp():
    brak = hero('Brak', 'Barbar', level=2, weapon='Großschwert')
    gob = goblin()
    gm = session((brak, (0, 0)), (gob, (0, 1)))
    plain = rules.weapon_profile(brak)['damage_modifier']
    assert gm.use_feature(brak.name, 'rage')['success']
    assert rules.weapon_profile(brak)['damage_modifier'] == plain + 2
    assert 'Hieb' in items.resistances(brak) and cf.resource_left(brak, 'rage') == 1
    assert combat.adjust_damage(brak, 9, 'Hieb')[0] == 4
    assert cf.save_advantage(brak, 'Stärke') == 'Kampfrausch'
    brak.hit_points = 3
    gm.after_damage(brak, 0)  # kein Schaden: nichts passiert
    assert cf.raging(brak)
    brak.hit_points = 0
    gm.after_damage(brak, 5)
    assert not cf.raging(brak) and 'Hieb' not in items.resistances(brak)


def test_rage_runs_out_after_ten_rounds():
    brak = hero('Brak', 'Barbar', level=1)
    gm = session((brak, (0, 0)), (goblin(), (5, 5)))
    gm.use_feature(brak.name, 'rage')
    for _ in range(10):
        gm.tick_round()
    assert not cf.raging(brak)


def test_reckless_attack_gives_advantage_and_exposes_the_barbarian():
    brak = hero('Brak', 'Barbar', level=2, weapon='Großschwert')
    gob = goblin()
    gm = session((brak, (0, 0)), (gob, (0, 1)))
    result = gm.handle_attack(brak.name, gob.name, options={'reckless': True}, rng=Seq(3, 17, 1))
    assert result['hit'] and 'Rücksichtsloser Angriff' in result['roll_detail']
    adv, _dis = [], []
    gm.feature_modes(gob, brak, {}, {}, adv, _dis)
    assert adv == ['Brak greift rücksichtslos an']
    turn_of(gm, brak.name)
    assert cf.effect(brak, cf.RECKLESS) is None


def test_danger_sense_and_fast_movement():
    brak = hero('Brak', 'Barbar', level=5)
    assert cf.save_advantage(brak, 'Geschicklichkeit') == 'Gefahrensinn'
    conditions.add(brak, 'blinded')
    assert cf.save_advantage(brak, 'Geschicklichkeit') == ''
    slow = hero('Slow', 'Barbar', level=4)
    assert brak.speed == slow.speed + 2


def test_brutal_critical_adds_a_weapon_die():
    profile = rules.weapon_profile(hero('Brak', 'Barbar', level=9, weapon='Großschwert'))
    assert profile['brutal'] == 1
    assert GameManager._weapon_dice(profile, True, FixedRng(6)) == 6 * 5


# -- Schurke ---------------------------------------------------------------------------------------
def test_sneak_attack_needs_an_ally_next_to_the_target_and_hits_once_per_turn():
    vex = hero('Vex', 'Schurke', level=3, weapon='Rapier')
    kira = hero()
    gob = goblin(hp=200)
    gm = session((vex, (0, 0)), (gob, (0, 1)), (kira, (5, 5)))
    alone = gm.handle_attack(vex.name, gob.name, rng=FixedRng(15))
    assert alone['hit'] and not any('Hinterhältiger' in n for n in alone.get('notes', []))
    gm.place_object(kira.name, (1, 1))
    turn_of(gm, vex.name)
    first = gm.handle_attack(vex.name, gob.name, rng=Seq(15, 4))
    assert any(n.startswith('Hinterhältiger Angriff 2W6 +8') for n in first['notes'])
    gm.turn_action_state.update(attacks_left=1, action_used=False)
    second = gm.handle_attack(vex.name, gob.name, rng=FixedRng(15))
    assert not any('Hinterhältiger' in n for n in second.get('notes', []))


def test_sneak_attack_with_advantage_and_a_ranged_weapon():
    vex = hero('Vex', 'Schurke', level=1, weapon='Kurzbogen')
    gob = goblin(hp=200)
    conditions.add(gob, 'restrained')
    gm = session((vex, (0, 0)), (gob, (0, 6)))
    result = gm.handle_attack(vex.name, gob.name, rng=FixedRng(15))
    assert any(n.startswith('Hinterhältiger Angriff 1W6') for n in result['notes'])


def test_cunning_action_dash_is_a_bonus_action():
    vex = hero('Vex', 'Schurke', level=2)
    gm = session((vex, (0, 0)), (goblin(), (5, 5)))
    before = gm.turn_action_state['movement_left']
    assert gm.use_feature(vex.name, 'cunning_dash')['success']
    assert gm.turn_action_state['movement_left'] == before * 2 and gm.action_ready()


def test_uncanny_dodge_halves_the_first_hit_each_round():
    vex = hero('Vex', 'Schurke', level=5)
    gob = goblin()
    gm = session((gob, (0, 1)), (vex, (0, 0)))
    hp = vex.hit_points
    first = gm.handle_attack(gob.name, vex.name, rng=Seq(15, 6))
    assert first['damage'] == 4 and 'Unheimliches Ausweichen: −4' in first['notes']
    gm.turn_action_state['attacks_left'] = 1
    second = gm.handle_attack(gob.name, vex.name, rng=Seq(15, 6))
    assert second['damage'] == 8 and vex.hit_points == hp - 12
    turn_of(gm, vex.name)
    assert not gm.reaction_used(vex)


def test_evasion_takes_no_damage_on_a_successful_dex_save():
    vex = hero('Vex', 'Schurke', level=7, Geschicklichkeit=20)
    fire = {'kind': 'save', 'save': 'Geschicklichkeit', 'dc': 10, 'damage': '8d6', 'type': 'Feuer', 'half': True}
    hp = vex.hit_points
    [row] = combat.resolve(None, fire, [(vex, (0, 0))], FixedRng(10))
    assert row['saved'] and row['damage'] == 0 and 'Entrinnen' in row['roll'] and vex.hit_points == hp
    [row] = combat.resolve(None, dict(fire, dc=30), [(vex, (0, 0))], FixedRng(1))
    assert row['damage'] == 4  # 8 Würfel mit 1, halbiert


# -- Mönch -------------------------------------------------------------------------------------------
def test_martial_arts_uses_dex_and_the_monk_die_without_armor():
    monk = hero('Mo', 'Mönch', level=5, Stärke=10, Geschicklichkeit=18)
    profile = rules.weapon_profile(monk, 'Unbewaffneter Schlag')
    assert profile['ability'] == 'Geschicklichkeit' and profile['damage'] == '1d6' and profile['damage_modifier'] == 4
    staff = rules.weapon_profile(hero('Mo', 'Mönch', level=1, weapon='Kampfstab', Stärke=10, Geschicklichkeit=18))
    assert staff['ability'] == 'Geschicklichkeit'
    armored = hero('Mo', 'Mönch', level=5, armor='Lederrüstung', Stärke=10, Geschicklichkeit=18)
    assert rules.weapon_profile(armored, 'Unbewaffneter Schlag')['ability'] == 'Stärke'
    assert hero('Mo', 'Mönch', level=6).speed == hero('Mo', 'Mönch', level=1).speed + 3


def test_flurry_of_blows_follows_the_attack_action_and_costs_ki():
    monk = hero('Mo', 'Mönch', level=2, Geschicklichkeit=18)
    gob = goblin(hp=200)
    gm = session((monk, (0, 0)), (gob, (0, 1)))
    assert 'Erst mit der Angriffsaktion' in gm.use_feature(monk.name, 'flurry')['reason']
    gm.handle_attack(monk.name, gob.name, rng=FixedRng(15))
    assert gm.use_feature(monk.name, 'flurry')['success']
    assert cf.resource_left(monk, 'ki') == 1 and gm.turn_action_state['bonus_attacks'] == 2
    assert gm.can_attack_now() and gm.attack_range(monk) == 1
    for _ in range(2):
        hit = gm.handle_attack(monk.name, gob.name, rng=FixedRng(15))
        assert hit['attack_name'] == 'Unbewaffneter Schlag'
    assert not gm.can_attack_now()


def test_patient_defense_imposes_disadvantage_until_the_next_turn():
    monk = hero('Mo', 'Mönch', level=2)
    gob = goblin()
    gm = session((monk, (0, 0)), (gob, (0, 1)))
    assert gm.use_feature(monk.name, 'patient_defense')['success']
    turn_of(gm, gob.name)
    result = gm.handle_attack(gob.name, monk.name, rng=FixedRng(15))
    assert 'Mo weicht aus' in result['roll_detail']
    assert cf.save_advantage(monk, 'Geschicklichkeit') == 'Ausweichen'
    turn_of(gm, monk.name)
    assert not cf.dodging(monk)


def test_stunning_strike_spends_ki_and_stuns_on_a_failed_save():
    monk = hero('Mo', 'Mönch', level=5, Weisheit=16)
    gob = goblin(hp=200, saves={'Konstitution': -10})
    gm = session((monk, (0, 0)), (gob, (0, 1)))
    result = gm.handle_attack(monk.name, gob.name, options={'stun': True}, rng=FixedRng(15))
    assert result['hit'] and any('betäubt' in n for n in result['notes'])
    assert conditions.has(gob, 'stunned') and cf.resource_left(monk, 'ki') == 4


def test_deflect_missiles_reduces_ranged_hits():
    monk = hero('Mo', 'Mönch', level=3, Geschicklichkeit=16)
    archer = Enemy('Bogenschütze', 10, 12, [{'name': 'Kurzbogen', 'to_hit': 4, 'damage': '1d6+2', 'range': 16}])
    gm = session((archer, (0, 6)), (monk, (0, 0)))
    result = gm.handle_attack(archer.name, monk.name, rng=FixedRng(15))
    assert result['damage'] == 0 and any(n.startswith('Geschosse ablenken') for n in result['notes'])


# -- Paladin und Kleriker -------------------------------------------------------------------------------
def test_divine_smite_spends_a_slot_only_on_a_hit_and_hurts_undead_more():
    pal = hero('Arn', 'Paladin', level=2, weapon='Langschwert')
    zombie = goblin('Zombie #1', hp=200, creature='undead')
    gm = session((pal, (0, 0)), (zombie, (0, 1)))
    assert cf.attack_options(pal)['smite'] == [1]
    miss = gm.handle_attack(pal.name, zombie.name, options={'smite': 1}, rng=FixedRng(1))
    assert not miss['hit'] and pal.current_spell_slots['1'] == 2
    gm.turn_action_state.update(attacks_left=1, action_used=False)
    hit = gm.handle_attack(pal.name, zombie.name, options={'smite': 1}, rng=FixedRng(15))
    assert pal.current_spell_slots['1'] == 1
    assert any(n.startswith('Göttlicher Schlag (Grad 1) 3W8 +24') for n in hit['notes'])
    turn_of(gm, pal.name)
    bad = gm.handle_attack(pal.name, zombie.name, options={'smite': 3})
    assert 'Kein freier Zauberplatz' in bad['reason']


def test_lay_on_hands_heals_a_neighbour_from_the_pool():
    pal = hero('Arn', 'Paladin', level=3)
    kira = hero()
    kira.hit_points = 2
    gm = session((pal, (0, 0)), (kira, (0, 1)), (goblin(), (5, 5)))
    result = gm.use_feature(pal.name, 'lay_on_hands', target_pos=(0, 1))
    assert result['success'] and kira.hit_points == 10 and cf.resource_left(pal, 'lay_on_hands') == 7
    gm.place_object(kira.name, (3, 3))
    turn_of(gm, pal.name)
    assert gm.use_feature(pal.name, 'lay_on_hands', target_pos=(3, 3))['reason'] == 'Ziel außer Reichweite.'


def test_aura_of_protection_adds_charisma_to_nearby_allies_saves():
    pal = hero('Arn', 'Paladin', level=6, Charisma=16)
    kira = hero()
    gm = session((pal, (0, 0)), (kira, (0, 2)), (goblin(), (5, 5)))
    assert gm.save_modifiers(kira, 'Weisheit') == 3 and gm.save_modifiers(pal, 'Weisheit') == 3
    gm.place_object(kira.name, (0, 5))
    assert gm.save_modifiers(kira, 'Weisheit') == 0


def test_turn_undead_destroys_weak_undead_and_turns_the_rest():
    cleric = hero('Brom', 'Kleriker', level=5, Weisheit=16)
    skeleton = goblin('Skelett #1', hp=13, creature='undead', saves={'Weisheit': -10}, cr_value=0.25)
    wight = goblin('Wicht #1', hp=45, creature='undead', saves={'Weisheit': -10}, cr_value=3)
    gob = goblin(saves={'Weisheit': -10})
    gm = session((cleric, (0, 0)), (skeleton, (0, 3)), (wight, (2, 3)), (gob, (1, 2)))
    result = gm.use_feature(cleric.name, 'turn_undead', rng=FixedRng(1))
    assert result['success'] and result['defeated'] == ['Skelett #1']
    assert conditions.has(wight, 'frightened') and not conditions.can_act(wight)
    assert not gob.conditions and cf.resource_left(cleric, 'channel') == 0


# -- Barde, Zauberer, Magier, Hexenmeister -------------------------------------------------------------------
def test_bardic_inspiration_rescues_a_failed_save():
    bard = hero('Lio', 'Barde', level=1, Charisma=16)
    kira = hero()
    gm = session((bard, (0, 0)), (kira, (0, 4)), (goblin(), (5, 5)))
    assert gm.use_feature(bard.name, 'bardic', target_pos=(0, 4))['success']
    assert cf.effect(kira, cf.BARDIC)['die'] == 6 and cf.resource_left(bard, 'bardic') == 2
    save = combat.roll_save(kira, 'Weisheit', 14, Seq(10, 5))
    assert save['success'] and 'Bardeninspiration +5' in save['note'] and cf.effect(kira, cf.BARDIC) is None
    turn_of(gm, bard.name)
    assert gm.use_feature(bard.name, 'bardic', target_pos=(0, 0))['reason'].startswith('Das geht nur bei Verbündeten')


def test_jack_of_all_trades_adds_half_proficiency_to_untrained_skills():
    bard = hero('Lio', 'Barde', level=2)
    untrained = next(s for s in rules.SKILL_LIST if s not in bard.proficiencies)
    ability = rules.SKILL_LIST[untrained]
    assert rules.skill_bonus(bard, untrained) == rules.ability_modifier(bard, ability) + 1


def test_sorcery_points_convert_slots_both_ways():
    sorc = hero('Sia', 'Zauberer', level=3)
    gm = session((sorc, (0, 0)), (goblin(), (5, 5)))
    sorc.used_resources = {'sorcery': 2}
    assert gm.use_feature(sorc.name, 'slot_to_points', option=2)['success']
    assert sorc.current_spell_slots['2'] == 1 and cf.resource_left(sorc, 'sorcery') == 3
    turn_of(gm, sorc.name)
    assert gm.use_feature(sorc.name, 'points_to_slot', option=2)['success']
    assert sorc.current_spell_slots['2'] == 2 and cf.resource_left(sorc, 'sorcery') == 0


def test_short_rest_restores_pact_slots_and_arcane_recovery_once_a_day():
    lock = hero('Mor', 'Hexenmeister', level=3)
    lock.current_spell_slots = {k: 0 for k in lock.max_spell_slots}
    lock.short_rest(0)
    assert lock.current_spell_slots == lock.max_spell_slots
    wiz = hero('Lyra', 'Magier', level=4)
    wiz.current_spell_slots = {'1': 0, '2': 0}
    wiz.short_rest(0)
    assert wiz.current_spell_slots == {'1': 0, '2': 1} and 'Arkane Erholung' in wiz.last_rest_notes[0]
    wiz.short_rest(0)
    assert wiz.current_spell_slots == {'1': 0, '2': 1}
    wiz.long_rest()
    assert cf.resource_left(wiz, 'arcane_recovery') == 1


def test_song_of_rest_heals_heroes_who_spend_hit_dice():
    from ui.group_rest_dialog import plan_rest
    bard, kira = hero('Lio', 'Barde', level=2), hero()
    kira.max_hit_points, kira.hit_points = 100, 1
    changes, _notes = plan_rest([bard, kira], 'short', {kira.character_id: 1})
    message = dict((c.name, m) for c, m in changes)['Kira']
    assert 'Lied der Rast' in message


# -- Kampfstile ---------------------------------------------------------------------------------------------
def test_fighting_styles_change_attack_damage_and_armor_class():
    plain = rules.weapon_profile(hero(weapon='Kurzbogen'))
    assert rules.weapon_profile(hero(weapon='Kurzbogen', style='Archery'))['to_hit'] == plain['to_hit'] + 2
    duel = rules.weapon_profile(hero(weapon='Langschwert', shield=True, style='Dueling'))
    assert duel['damage_modifier'] == rules.weapon_profile(hero(weapon='Langschwert', shield=True))['damage_modifier'] + 2
    two_hands = rules.weapon_profile(hero(weapon='Langschwert', style='Dueling'))
    assert 'style' not in two_hands  # vielseitig mit zwei Händen: kein Duellieren
    assert rules.weapon_profile(hero(weapon='Großschwert', style='Great Weapon Fighting'))['reroll_low']
    armored = hero(armor='Kettenhemd', style='Defense')
    assert armored.armor_class == hero(armor='Kettenhemd').armor_class + 1
    assert hero(style='Defense').armor_class == hero().armor_class  # ohne Rüstung kein Bonus


def test_great_weapon_fighting_rerolls_ones_and_twos_once():
    profile = {'damage': '2d6', 'reroll_low': True}
    assert GameManager._weapon_dice(profile, False, Seq(1, 6, 2, 3)) == 9


# -- Inspiration, Konzentration, Unbezwingbar -----------------------------------------------------------------
def test_inspiration_grants_advantage_once():
    kira = hero(weapon='Langschwert')
    kira.inspiration = True
    gob = goblin()
    gm = session((kira, (0, 0)), (gob, (0, 1)))
    result = gm.handle_attack(kira.name, gob.name, options={'inspiration': True}, rng=Seq(2, 18, 1))
    assert result['hit'] and 'Inspiration' in result['roll_detail'] and not kira.inspiration
    gm.turn_action_state.update(attacks_left=1, action_used=False)
    assert gm.handle_attack(kira.name, gob.name, options={'inspiration': True})['reason'] == 'Keine Inspiration vorhanden.'


def test_concentration_breaks_on_a_failed_save_and_frees_the_target():
    cleric = hero('Brom', 'Kleriker', level=3, Weisheit=16, Konstitution=1)
    cleric.spells = {2: ['Person festhalten']}
    gob = goblin(saves={'Weisheit': -10})
    gm = session((cleric, (0, 0)), (gob, (0, 3)))
    gm.cast_spell_action(cleric.name, 'Person festhalten', 2, (0, 3), rng=FixedRng(1))
    assert conditions.has(gob, 'paralyzed') and cleric.concentration['spell'] == 'Person festhalten'
    assert gm.concentration_check(cleric, 4, FixedRng(20)) is True
    cleric.hit_points -= 30
    assert gm.concentration_check(cleric, 30, FixedRng(2)) is False
    assert not cleric.concentration and not conditions.has(gob, 'paralyzed')


def test_a_new_concentration_spell_ends_the_old_one():
    cleric = hero('Brom', 'Kleriker', level=3, Weisheit=16)
    cleric.spells = {2: ['Person festhalten']}
    gob, orc = goblin(saves={'Weisheit': -10}), goblin('Ork #1', saves={'Weisheit': -10})
    gm = session((cleric, (0, 0)), (gob, (0, 3)), (orc, (2, 3)))
    gm.cast_spell_action(cleric.name, 'Person festhalten', 2, (0, 3), rng=FixedRng(1))
    turn_of(gm, cleric.name)
    gm.cast_spell_action(cleric.name, 'Person festhalten', 2, (2, 3), rng=FixedRng(1))
    assert not conditions.has(gob, 'paralyzed') and conditions.has(orc, 'paralyzed')
    for _ in range(10):
        gm.tick_concentration()
    assert not cleric.concentration and not conditions.has(orc, 'paralyzed')


def test_indomitable_rerolls_a_failed_save():
    kira = hero(level=9)
    save = combat.roll_save(kira, 'Weisheit', 15, Seq(2, 19))
    assert save['success'] and 'Unbezwingbar' in save['note'] and cf.resource_left(kira, 'indomitable') == 0


# -- Speichern und Anzeige -----------------------------------------------------------------------------------
def test_new_fields_survive_saving_and_reject_bad_values():
    kira = hero(level=5)
    kira.used_resources = {'second_wind': 1, 'unknown': 3}
    kira.concentration = {'spell': 'Segen', 'rounds': 7}
    kira.inspiration = True
    cf.add_effect(kira, 'Kampfrausch', cf.RAGE, 10, resist=['Hieb'])
    copy = Character.from_dict(kira.to_dict())
    assert copy.used_resources == {'second_wind': 1}
    assert copy.concentration == {'spell': 'Segen', 'rounds': 7} and copy.inspiration
    assert cf.effect(copy, cf.RAGE)['resist'] == ['Hieb']
    data = kira.to_dict()
    data['inspiration'] = 'ja'
    with pytest.raises(ValidationError):
        validate_character(data)
    data = kira.to_dict()
    data['active_effects'] = [{'name': 'X', 'rounds': 2, 'feature': 'unknown_marker'}]
    assert 'feature' not in validate_character(data)['active_effects'][0]


def test_feature_list_and_sheet_summary():
    monk = hero('Mo', 'Mönch', level=5)
    keys = [e['key'] for e in cf.actions(monk)]
    assert keys[:4] == ['martial_arts', 'flurry', 'patient_defense', 'step_of_wind'] and keys[-9:] == ['dash', 'disengage', 'dodge', 'help', 'hide', 'search', 'ready', 'mount', 'mount']
    lines = cf.summary_lines(monk)
    assert 'Ki-Punkte: 5/5' in lines and 'Zusätzlicher Angriff: 2 Angriffe je Aktion' in lines
    assert 'Kampfkünste: 1W6' in lines


def test_feature_refusals_are_clear():
    kira = hero()
    gob = goblin()
    gm = session((gob, (0, 1)), (kira, (0, 0)))
    assert gm.use_feature(kira.name, 'second_wind')['reason'] == 'Diese Figur ist nicht am Zug.'
    assert gm.use_feature(kira.name, 'rage')['reason'] == 'Dieses Merkmal hat die Figur nicht.'
    assert gm.use_feature(gob.name, 'dash')['reason'] == 'Nur Helden haben Klassenmerkmale.'
    turn_of(gm, kira.name)
    kira.hit_points = 0
    assert gm.use_feature(kira.name, 'dash')['reason'] == 'Bei 0 TP kann die Figur nicht handeln.'


# -- Über das Netzwerk und am DM-Tisch -------------------------------------------------------------------------
def dm_table():
    from unittest.mock import MagicMock
    from tests.test_live_play import game, screen
    gm, player = game()
    s, addr = screen(gm, player)
    s.broadcast_map_data = MagicMock()
    s.broadcast_game_state = MagicMock()
    s._map_widget = lambda: None
    s.checkpoint_archive = MagicMock()
    s.map_feedback = MagicMock()
    return gm, player, s, addr


def test_player_uses_second_wind_over_the_network():
    gm, player, s, addr = dm_table()
    player.hit_points = 1
    s._handle_network_item((addr, {'type': 'USE_FEATURE', 'payload': {'feature': 'second_wind'}}))
    kind, reply = s.network_manager.send_message.call_args.args[1:]
    assert kind == 'ACTION_RESULT' and 'Zweite Luft' in reply['message'] and player.hit_points > 1
    assert gm.turn_action_state['bonus_used'] and cf.resource_left(player, 'second_wind') == 0
    s._handle_network_item((addr, {'type': 'USE_FEATURE', 'payload': {'feature': 'second_wind'}}))
    assert s.network_manager.send_message.call_args.args[1:] == (
        'ERROR', 'Die Bonusaktion ist in diesem Zug schon verbraucht.')
    s._handle_network_item((addr, {'type': 'USE_FEATURE', 'payload': {'feature': ['x'], 'option': 'a'}}))
    assert s.network_manager.send_message.call_args.args[1:] == ('ERROR', 'Ungültige Fähigkeit.')


def test_player_attack_options_travel_with_the_attack():
    gm, player, s, addr = dm_table()
    gm.move_object(player.name, (0, 1))
    player.inspiration = True
    s._handle_network_item((addr, {'type': 'PLAYER_ATTACK', 'payload': {
        'type': 'auto', 'enemy_name': 'Goblin #1', 'options': {'inspiration': True}}}))
    assert s.network_manager.send_message.call_args.args[1] == 'ACTION_RESULT'
    assert not player.inspiration


def test_dm_toggles_inspiration_and_uses_features_for_heroes():
    gm, player, s, addr = dm_table()
    s.dm_selected_attacker = player.name
    s.commit_character = lambda changed, message=None: gm.online_players.update({changed.name: changed})
    assert s.toggle_inspiration() is True and gm.online_players[player.name].inspiration
    assert s.toggle_inspiration() is False
    s._rules_actor = lambda name: True
    s._feature_choice = cf.find_action(gm.online_players[player.name], 'dodge')
    result = s.dm_use_feature(player.name, None)
    assert result['success'] and cf.dodging(gm.online_players[player.name]) and not gm.action_ready()
