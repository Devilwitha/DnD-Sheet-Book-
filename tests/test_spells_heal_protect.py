"""Zauber auf der Karte, Gruppe 5: Heilung und Schutz (Heilung, Massenheilung, Gebet der Heilung, Beistand,
Wiederherstellung, Wiederbeleben, Todesschutz, Leuchtfeuer der Hoffnung, Rindenhaut, Steinhaut, Schutz vor Energie,
Feuerschild, Bewegungsfreiheit, Schutzbund, Heiligtum, Schutz vor Bösem und Gutem, Heilige Aura, Voraussicht,
Resistenz, Regenerieren)."""
from core import class_features as cf
from core import combat, conditions, spells
from core.enemy import ALLY
from core.rules import death_save
from tests.test_spells_in_combat import FixedRng, caster, goblin, session
from tests.test_spells_package_e import wizard


class Seq:
    """Würfelt die angegebenen Werte der Reihe nach."""

    def __init__(self, *values):
        self.values = list(values)

    def randint(self, a, b):
        return max(a, min(b, self.values.pop(0)))


def hurt(hero, hp, top=100):
    hero.max_hit_points = top
    hero.hit_points = hp
    return hero


def brute(name='Ork', hp=30, creature='humanoid', dtype='Hieb', **extra):
    enemy = goblin(name, hp=hp, creature=creature, **extra)
    enemy.attacks = [{'name': 'Axt', 'to_hit': 30, 'damage': '1d10', 'type': dtype}]
    return enemy


# -- Heilung ------------------------------------------------------------------------------------
def test_heal_restores_70_hp_ends_blindness_and_upcasts_by_10():
    mage = wizard(13, 'Heilung')
    friend = hurt(caster('Kira', 'Kämpfer'), 5, 200)
    conditions.add(friend, 'blinded')
    gm = session((mage, (0, 0)), (friend, (0, 6)), (goblin(), (7, 11)))
    result = gm.cast_spell_action(mage.name, 'Heilung', 7, (0, 6), rng=FixedRng())
    assert result['success'], result
    assert friend.hit_points == 85 and not conditions.has(friend, 'blinded')
    assert 'Kira +80 TP (Blind endet)' in result['text']
    assert spells.build(mage, 'Heilung', 6)['heal'] == '70'


def test_mass_heal_shares_700_hp_with_the_worst_wounded_first_including_the_caster():
    mage = hurt(wizard(17, 'Massenheilung'), 10, 100)
    first = hurt(caster('Kira', 'Kämpfer'), 1, 400)
    second = hurt(caster('Ulf', 'Kämpfer'), 50, 400)
    foe = goblin('Goblin #1', hp=3)
    foe.max_hp = 50
    gm = session((mage, (0, 0)), (first, (0, 3)), (second, (0, 5)), (foe, (1, 1)))
    result = gm.cast_spell_action(mage.name, 'Massenheilung', 9, None, rng=FixedRng())
    assert result['success'], result
    assert (first.hit_points, mage.hit_points, second.hit_points, foe.hp) == (400, 100, 261, 3)


def test_prayer_of_healing_only_outside_combat():
    mage = wizard(3, 'Gebet der Heilung')
    friend = hurt(caster('Kira', 'Kämpfer'), 1, 50)
    gm = session((mage, (0, 0)), (friend, (0, 2)), (goblin(), (7, 11)))
    refused = gm.cast_spell_action(mage.name, 'Gebet der Heilung', 2, None)
    assert not refused['success'] and 'außerhalb des Kampfs' in refused['reason']
    gm.initiative_order, gm.current_turn_index = [], -1
    result = gm.cast_spell_action(mage.name, 'Gebet der Heilung', 2, None, rng=FixedRng())
    assert result['success'] and friend.hit_points == 1 + 16 + 3  # 2W8 + Intelligenz
    assert 'Lyra: schon bei vollen TP' in result['text']


def test_aid_raises_maximum_and_current_hp_until_it_ends():
    mage = wizard(5, 'Beistand')
    friend = hurt(caster('Kira', 'Kämpfer'), 20, 20)
    gm = session((mage, (0, 0)), (friend, (0, 2)), (goblin(), (7, 11)))
    result = gm.cast_spell_action(mage.name, 'Beistand', 3, (0, 2))
    assert result['success'] and friend.hit_points == 30 and conditions.max_hp(friend) == 30  # Grad 3: +10
    assert '+10 maximale und aktuelle TP' in result['text']
    cf.effect(friend, cf.AID)['rounds'] = 1
    gm.tick_round()
    assert conditions.max_hp(friend) == 20 and friend.hit_points == 20


def test_regenerate_takes_ten_rounds_in_combat_then_heals_and_restores_1_hp_each_turn():
    mage = wizard(13, 'Regenerieren')
    friend = hurt(caster('Kira', 'Kämpfer'), 1, 100)
    gm = session((mage, (0, 0)), (friend, (0, 1)), (goblin(), (7, 11)))
    slots = dict(mage.current_spell_slots)
    result = gm.cast_spell_action(mage.name, 'Regenerieren', 7, (0, 1), rng=FixedRng())
    assert result['success'] and result['casting'] and '10 Runden' in result['text']
    assert friend.hit_points == 1 and mage.current_spell_slots == slots  # Wirkzeit 1 Minute: erst nach 10 Runden
    assert mage.concentration['spell'] == 'Regenerieren' and gm.turn_action_state['action_used']
    for _round in range(9):  # Magier, Kira, Goblin
        for _turn in range(3):
            gm.end_turn()
        if _round < 8:
            assert friend.hit_points == 1 and gm.turn_action_state['action_used']  # jede Runde die Aktion
    assert gm.get_current_turn_info()['name'] == mage.name
    healed = friend.hit_points - 1  # 4W8+15, zu Zugbeginn gewürfelt
    assert 4 + 15 <= healed <= 32 + 15 and mage.current_spell_slots['7'] == slots['7'] - 1
    assert not mage.concentration and not gm.casting_of(mage.name)
    gm.end_turn()
    assert gm.get_current_turn_info()['name'] == 'Kira' and friend.hit_points == 1 + healed + 1


def test_long_casting_fails_without_using_the_slot_when_concentration_breaks():
    mage = wizard(13, 'Regenerieren')
    friend = hurt(caster('Kira', 'Kämpfer'), 1, 100)
    gm = session((mage, (0, 0)), (friend, (0, 1)), (goblin(), (7, 11)))
    slots = dict(mage.current_spell_slots)
    assert gm.cast_spell_action(mage.name, 'Regenerieren', 7, (0, 1))['casting']
    gm.end_concentration(mage, 'Rettungswurf misslungen')
    assert not gm.casting_of(mage.name) and mage.current_spell_slots == slots
    for _turn in range(3):
        gm.end_turn()
    assert gm.get_current_turn_info()['name'] == mage.name and not gm.turn_action_state['action_used']
    assert friend.hit_points == 1
    assert 'außer Reichweite' in gm.cast_spell_action(mage.name, 'Regenerieren', 7, (7, 11))['reason'] \
        or 'Ziel' in gm.cast_spell_action(mage.name, 'Regenerieren', 7, (7, 11))['reason']


def test_lesser_restoration_ends_paralysis_first_and_greater_restoration_lowers_exhaustion():
    mage = wizard(9, 'Kleine Wiederherstellung', 'Mächtige Wiederherstellung')
    friend = caster('Kira', 'Kämpfer')
    conditions.add(friend, 'poisoned')
    conditions.add(friend, 'paralyzed')
    conditions.set_exhaustion(friend, 2)
    gm = session((mage, (0, 0)), (friend, (0, 1)), (goblin(), (7, 11)))
    result = gm.cast_spell_action(mage.name, 'Kleine Wiederherstellung', 2, (0, 1))
    assert result['success'] and not conditions.has(friend, 'paralyzed') and conditions.has(friend, 'poisoned')
    assert 'Kira: Gelähmt endet' in result['text']
    result = gm.cast_spell_action(mage.name, 'Mächtige Wiederherstellung', 5, (0, 1), dm_override=True)
    assert conditions.exhaustion(friend) == 1 and 'Erschöpfung sinkt auf 1' in result['text']
    assert 'beendet einen davon: Gelähmt, Blind, Vergiftet, Taub' in spells.summary(mage, 'Kleine Wiederherstellung')


def test_revivify_brings_a_dead_hero_back_but_healing_does_not():
    mage = wizard(5, 'Wiederbeleben', 'Wunden heilen')
    dead = caster('Kira', 'Kämpfer')
    dead.hit_points, dead.death_saves = 0, {'successes': 0, 'failures': 3}
    gm = session((mage, (0, 0)), (dead, (0, 1)), (goblin(), (7, 11)))
    healed = gm.cast_spell_action(mage.name, 'Wunden heilen', 1, (0, 1))
    assert healed['success'] and dead.hit_points == 0 and 'Kira: keine Wirkung (tot)' in healed['text']
    result = gm.cast_spell_action(mage.name, 'Wiederbeleben', 3, (0, 1), dm_override=True)
    assert result['success'] and dead.hit_points == 1 and dead.death_saves == {'successes': 0, 'failures': 0}
    assert 'Kira: kehrt mit 1 TP ins Leben zurück' in result['text']
    again = gm.cast_spell_action(mage.name, 'Wiederbeleben', 3, (0, 1), dm_override=True)
    assert 'Kira: keine Wirkung (nicht tot)' in again['text']


def test_death_ward_leaves_1_hp_once():
    mage = wizard(7, 'Todesschutz')
    friend = hurt(caster('Kira', 'Kämpfer'), 5, 30)
    orc = brute()
    gm = session((mage, (0, 0)), (friend, (0, 1)), (orc, (0, 2)))
    assert gm.cast_spell_action(mage.name, 'Todesschutz', 4, (0, 1))['success']
    out = gm.handle_attack('Ork', 'Kira', dm_override=True, rng=FixedRng(10))
    assert out['hit'] and friend.hit_points == 1 and out['target_hp'] == 1
    assert cf.effect(friend, cf.DEATH_WARD) is None
    gm.handle_attack('Ork', 'Kira', dm_override=True, rng=FixedRng(10))
    assert friend.hit_points == 0


def test_death_ward_stops_power_word_kill():
    mage = wizard(17, 'Machtwort: Tod', 'Todesschutz')
    victim = caster('Kira', 'Kämpfer')
    gm = session((mage, (0, 0)), (victim, (0, 1)), (goblin(), (7, 11)))
    assert gm.cast_spell_action(mage.name, 'Todesschutz', 4, (0, 1))['success']
    result = gm.cast_spell_action(mage.name, 'Machtwort: Tod', 9, (0, 1), dm_override=True)
    assert victim.hit_points > 0 and 'Kira: keine Wirkung (Todesschutz)' in result['text']


def test_beacon_of_hope_maximizes_healing_and_gives_advantage_on_wisdom_and_death_saves():
    mage = wizard(5, 'Leuchtfeuer der Hoffnung', 'Wunden heilen')
    friend = hurt(caster('Kira', 'Kämpfer'), 1, 60)
    far = caster('Ulf', 'Kämpfer')
    gm = session((mage, (0, 0)), (friend, (0, 1)), (far, (7, 11)), (goblin(), (7, 0)))
    result = gm.cast_spell_action(mage.name, 'Leuchtfeuer der Hoffnung', 3, None)
    assert result['success'], result
    assert cf.effect(friend, cf.BEACON) and cf.effect(mage, cf.BEACON) and cf.effect(far, cf.BEACON) is None
    heal = gm.cast_spell_action(mage.name, 'Wunden heilen', 1, (0, 1), rng=FixedRng(1), dm_override=True)
    assert friend.hit_points == 1 + 8 + 3 and 'Höchstwert' in heal['text']
    save = combat.roll_save(friend, 'Weisheit', 30, FixedRng(5))
    assert save['advantage'] and 'Leuchtfeuer der Hoffnung' in save['note']
    friend.hit_points = 0
    out = death_save(friend, rng=Seq(3, 15))
    assert out['roll'] == 15 and out['successes'] == 1 and 'Leuchtfeuer' in out['message']


# -- Schutz -------------------------------------------------------------------------------------
def test_barkskin_sets_a_minimum_armor_class_of_16_for_heroes_and_allies():
    druid = wizard(3, 'Rindenhaut')
    friend = caster('Kira', 'Magier')
    guard = goblin('Wache', hp=20)
    guard.faction = ALLY
    gm = session((druid, (0, 0)), (friend, (0, 1)), (guard, (1, 0)), (goblin(), (7, 11)))
    before = friend.armor_class
    assert before < 16
    assert gm.cast_spell_action(druid.name, 'Rindenhaut', 2, (0, 1))['success']
    assert friend.armor_class == 16 and combat.armor_class(friend) == 16
    assert gm.cast_spell_action(druid.name, 'Rindenhaut', 2, (1, 0), dm_override=True)['success']
    assert combat.armor_class(guard) == 16 and friend.armor_class == before  # neue Konzentration


def test_stoneskin_halves_only_nonmagical_weapon_damage():
    mage = wizard(7, 'Steinhaut')
    friend = caster('Kira', 'Magier')
    gm = session((mage, (0, 0)), (friend, (0, 1)), (goblin(), (7, 11)))
    assert gm.cast_spell_action(mage.name, 'Steinhaut', 4, (0, 1))['success']
    assert combat.adjust_damage(friend, 10, 'Hieb') == (5, 'resistent gegen Hieb')
    assert combat.adjust_damage(friend, 10, 'Hieb', magical=True)[0] == 10
    assert combat.adjust_damage(friend, 10, 'Feuer')[0] == 10


def test_protection_from_energy_resists_the_chosen_type_and_checks_the_option():
    mage = wizard(5, 'Schutz vor Energie')
    friend = caster('Kira', 'Magier')
    gm = session((mage, (0, 0)), (friend, (0, 1)), (goblin(), (7, 11)))
    assert not gm.cast_spell_action(mage.name, 'Schutz vor Energie', 3, (0, 1), option='Gift')['success']
    result = gm.cast_spell_action(mage.name, 'Schutz vor Energie', 3, (0, 1), option='Feuer')
    assert result['success'] and 'resistent gegen Feuer' in result['text']
    assert combat.adjust_damage(friend, 10, 'Feuer')[0] == 5 and combat.adjust_damage(friend, 10, 'Kälte')[0] == 10
    assert cf.effect(friend, cf.ENERGY_WARD)['name'] == 'Schutz vor Energie (Feuer)'
    assert spells.option_keys('Schutz vor Energie') == ['Säure', 'Kälte', 'Feuer', 'Blitz', 'Donner']
    assert 'Auswahl beim Wirken: Säure, Kälte, Feuer, Blitz oder Donner' in spells.summary(mage, 'Schutz vor Energie')


def test_fire_shield_burns_a_melee_attacker_and_can_finish_it_off():
    mage = hurt(wizard(7, 'Feuerschild'), 60, 60)
    orc = brute(hp=5)
    gm = session((mage, (0, 0)), (orc, (0, 1)))
    result = gm.cast_spell_action(mage.name, 'Feuerschild', 4, None, option='warm')
    assert result['success'] and 'resistent gegen Kälte' in result['text']
    assert combat.adjust_damage(mage, 10, 'Kälte')[0] == 5
    out = gm.handle_attack('Ork', mage.name, dm_override=True, rng=FixedRng(10))
    assert out['hit'] and out.get('attacker_down') and orc not in gm.enemies
    assert out['combat_result'] == 'VICTORY' and any('Feuerschild' in n for n in out['notes'])


def test_freedom_of_movement_blocks_restraint_and_frees_a_grappled_hero():
    druid = wizard(7, 'Bewegungsfreiheit', 'Verstricken')
    friend = caster('Kira', 'Magier')
    conditions.add(friend, 'grappled')
    gm = session((druid, (0, 0)), (friend, (0, 1)), (goblin(), (7, 11)))
    assert gm.cast_spell_action(druid.name, 'Bewegungsfreiheit', 4, (0, 1))['success']
    assert not conditions.has(friend, 'grappled') and gm.condition_blocked(friend, 'restrained') == 'Bewegungsfreiheit'
    result = gm.cast_spell_action(druid.name, 'Verstricken', 1, (0, 2), rng=FixedRng(1), dm_override=True)
    assert not conditions.has(friend, 'restrained') and 'Kira: keine Wirkung (Bewegungsfreiheit)' in result['text']


def test_warding_bond_gives_resistance_and_ac_and_the_caster_shares_the_damage():
    cleric = hurt(wizard(3, 'Schutzbund'), 30, 30)
    friend = hurt(caster('Kira', 'Magier'), 30, 30)
    gm = session((cleric, (0, 0)), (friend, (0, 1)), (brute(), (0, 2)))
    ac = friend.armor_class
    assert gm.cast_spell_action(cleric.name, 'Schutzbund', 2, (0, 1))['success']
    assert friend.armor_class == ac + 1 and cf.effect(cleric, cf.WARDING_BOND) is None
    out = gm.handle_attack('Ork', 'Kira', dm_override=True, rng=FixedRng(10))
    assert out['damage'] == 5 and friend.hit_points == 25 and cleric.hit_points == 25
    lonely = session((wizard(3, 'Schutzbund'), (0, 0)), (goblin(), (7, 11)))
    assert 'nicht auf dich selbst' in lonely.cast_spell_action('Lyra', 'Schutzbund', 2, (0, 0))['reason']


def test_sanctuary_turns_attackers_away_and_ends_when_the_warded_hero_attacks():
    cleric = hurt(wizard(1, 'Heiligtum'), 50, 50)
    friend = caster('Kira', 'Kämpfer')
    orc = brute(saves={'Weisheit': -10})
    gm = session((cleric, (1, 3)), (friend, (0, 1)), (orc, (0, 2)))
    result = gm.cast_spell_action(cleric.name, 'Heiligtum', 1, (0, 1))
    assert result['success'] and cf.effect(friend, cf.SANCTUARY)['dc'] == 13
    gm.end_turn()
    gm.end_turn()
    assert gm.get_current_turn_info()['name'] == 'Ork'
    events = gm.auto_turn()
    assert [e['type'] for e in events] == ['wait', 'attack'] and events[1]['target'] == 'Lyra'
    assert 'Heiligtum' in events[0]['reason'] and friend.hit_points == friend.max_hit_points
    gm.handle_attack('Kira', 'Ork', dm_override=True, rng=FixedRng(10))
    assert cf.effect(friend, cf.SANCTUARY) is None


def test_protection_from_evil_gives_undead_attackers_disadvantage():
    mage = wizard(1, 'Schutz vor Bösem und Gutem')
    friend = caster('Kira', 'Kämpfer')
    ghoul, orc = goblin('Ghul', creature='undead'), goblin('Ork')
    gm = session((mage, (0, 0)), (friend, (0, 1)), (ghoul, (0, 2)), (orc, (1, 2)))
    assert gm.cast_spell_action(mage.name, 'Schutz vor Bösem und Gutem', 1, (0, 1))['success']
    assert 'Schutz vor Bösem und Gutem (Kira)' in conditions.attack_mode(ghoul, friend, 1)[1]
    assert not conditions.attack_mode(orc, friend, 1)[1]


def test_holy_aura_covers_all_allies_in_range_and_blinds_a_fiend_that_hits():
    cleric = wizard(15, 'Heilige Aura')
    friend = hurt(caster('Kira', 'Kämpfer'), 40, 40)
    far = caster('Ulf', 'Kämpfer')
    imp = brute('Teufel', hp=40, creature='fiend', dtype='Stich', saves={'Konstitution': -10})
    gm = session((cleric, (0, 0)), (friend, (0, 1)), (imp, (0, 2)), (far, (7, 11)))
    assert gm.cast_spell_action(cleric.name, 'Heilige Aura', 8, None)['success']
    assert cf.effect(friend, cf.HOLY_AURA) and cf.effect(cleric, cf.HOLY_AURA) and cf.effect(far, cf.HOLY_AURA) is None
    assert 'Heilige Aura (Kira)' in conditions.attack_mode(imp, friend, 1)[1]
    assert combat.roll_save(friend, 'Stärke', 5, FixedRng(5))['advantage']
    out = gm.handle_attack('Teufel', 'Kira', dm_override=True, rng=FixedRng(10))
    assert out['hit'] and conditions.has(imp, 'blinded')


def test_foresight_grants_advantage_and_imposes_disadvantage():
    mage = wizard(17, 'Voraussicht')
    friend, orc = caster('Kira', 'Kämpfer'), goblin('Ork')
    gm = session((mage, (0, 0)), (friend, (0, 1)), (orc, (0, 2)))
    gm.initiative_order, gm.current_turn_index = [], -1  # Wirkzeit 1 Minute: vor dem Kampf
    assert gm.cast_spell_action(mage.name, 'Voraussicht', 9, (0, 1))['success']
    assert 'Voraussicht (Kira)' in conditions.attack_mode(friend, orc, 1)[0]
    assert 'Voraussicht (Kira)' in conditions.attack_mode(orc, friend, 1)[1]
    assert combat.roll_save(friend, 'Charisma', 5, FixedRng(5))['advantage']


def test_resistance_adds_a_d4_to_a_narrowly_failed_save_once():
    mage = wizard(1, 'Resistenz')
    friend = caster('Kira', 'Kämpfer')
    gm = session((mage, (0, 0)), (friend, (0, 1)), (goblin(), (7, 11)))
    assert gm.cast_spell_action(mage.name, 'Resistenz', 0, (0, 1))['success']
    far_off = combat.roll_save(friend, 'Weisheit', 25, FixedRng(10))  # 13 gegen 25: hilft nicht
    assert not far_off['success'] and cf.effect(friend, cf.RESISTANCE) is not None
    save = combat.roll_save(friend, 'Weisheit', 15, FixedRng(10))  # 13 + 1W4 (4)
    assert save['success'] and 'Resistenz +4' in save['note'] and cf.effect(friend, cf.RESISTANCE) is None


def test_protective_effects_survive_validation():
    from utils.formats import _active_effects
    out = _active_effects([
        {'name': 'Rindenhaut', 'rounds': 5, 'feature': 'barkskin', 'ac_min': 16, 'spell': 'Rindenhaut', 'by': 'Lyra'},
        {'name': 'Beistand', 'rounds': 5, 'feature': 'aid', 'max_hp': 10},
        {'name': 'Heiligtum', 'rounds': 5, 'feature': 'sanctuary', 'dc': 14},
        {'name': 'Feuerschild (warm)', 'rounds': 5, 'feature': 'fire_shield', 'resist': ['Kälte'], 'type': 'Feuer'},
        {'name': 'Feuerschild', 'rounds': 5, 'feature': 'fire_shield', 'type': 'Magma'},
    ])
    assert out[0]['ac_min'] == 16 and out[0]['by'] == 'Lyra' and out[1]['max_hp'] == 10 and out[2]['dc'] == 14
    assert out[3]['type'] == 'Feuer' and out[3]['resist'] == ['Kälte'] and 'type' not in out[4]


def test_the_chosen_option_travels_over_the_network():
    from ui.player_map_screen import spell_payload
    choice = {'name': 'Schutz vor Energie', 'level': 3, 'option': 'Kälte'}
    assert spell_payload(choice, [2, 3]) == {'spell': 'Schutz vor Energie', 'level': 3, 'pos': [2, 3],
                                             'option': 'Kälte'}
