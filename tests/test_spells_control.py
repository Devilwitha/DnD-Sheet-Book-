"""Zauber auf der Karte, Gruppe 7: Kontrolle (Nebelwolke, Stille, Gefühle besänftigen, Magie bannen, Verwirrung,
Verbannung, Verwandlung, Tier/Person/Monster beherrschen, Ebenenwechsel, Labyrinth, Einkerkerung, Böses und Gutes
bannen)."""
import random

from core import class_features as cf
from core import combat, conditions, light, spells, zones
from tests.test_class_features import turn_of
from tests.test_spells_in_combat import FixedRng, goblin, session
from tests.test_spells_package_e import wizard


def target(name='Goblin #1', hp=60, ac=5, creature='humanoid', **saves):
    foe = goblin(name, hp=hp, creature=creature, saves=saves)
    foe.armor_class = ac
    return foe


# -- Nebelwolke -------------------------------------------------------------------------------------------
def test_fog_cloud_blocks_sight_into_and_through_it_even_for_darkvision():
    mage = wizard(3, 'Nebelwolke')
    gob = target()
    gm = session((mage, (0, 0)), (gob, (4, 8)))
    result = gm.cast_spell_action(mage.name, 'Nebelwolke', 1, (4, 8))
    assert result['success'], result
    entry = light.map_lights(gm.map_data)[0]
    assert entry['fog'] and entry['dark'] and entry['spell'] == 'Nebelwolke'
    field = gm.light_field()
    assert field.level((4, 8)) == light.OBSCURED and field.level((4, 11)) == light.OBSCURED
    assert field.level((0, 0)) != light.OBSCURED
    assert light.perceive({'darkvision': 24, 'truesight': 24}, 3, light.OBSCURED) == 0
    assert not gm.figure_sees(mage, gob)
    assert 'Nebel im Umkreis von 6 m' in result['text']


def test_fog_cloud_grows_with_a_higher_slot():
    mage = wizard(5, 'Nebelwolke')
    assert spells.build(mage, 'Nebelwolke', 1)['radius'] == 4
    assert spells.build(mage, 'Nebelwolke', 3)['radius'] == 12
    assert 'Nebel' in spells.summary(mage, 'Nebelwolke', 2)


# -- Stille -----------------------------------------------------------------------------------------------
def test_silence_stops_casting_inside_the_sphere():
    mage = wizard(3, 'Stille', 'Feuerpfeil')
    other = wizard(3, 'Feuerpfeil')
    other.name = 'Mira'
    gob = target()
    gm = session((mage, (0, 0)), (other, (6, 6)), (gob, (6, 8)))
    result = gm.cast_spell_action(mage.name, 'Stille', 2, (6, 6))
    assert result['success'] and mage.concentration['spell'] == 'Stille', result
    assert any(z['spell'] == 'Stille' for z in zones.zones_at(gm.map_data, (6, 6)))
    turn_of(gm, other.name)
    blocked = gm.cast_spell_action(other.name, 'Feuerpfeil', 0, (6, 8))
    assert not blocked['success'] and 'Stille' in blocked['reason']
    gm.end_concentration(mage, 'Test')
    assert gm.cast_spell_action(other.name, 'Feuerpfeil', 0, (6, 8), rng=FixedRng(15))['success']


# -- Gefühle besänftigen ----------------------------------------------------------------------------------
def test_calm_emotions_calms_humanoid_foes_until_they_are_attacked():
    cleric = wizard(3, 'Gefühle besänftigen')
    gob = target(Charisma=-10)
    wolf = target('Wolf', creature='beast', Charisma=-10)
    gm = session((cleric, (0, 0)), (gob, (4, 6)), (wolf, (4, 7)))
    result = gm.cast_spell_action(cleric.name, 'Gefühle besänftigen', 2, (4, 6))
    assert result['success'], result
    assert conditions.has(gob, 'calmed') and not conditions.has(wolf, 'calmed')
    turn_of(gm, gob.name)
    events = gm.auto_turn()
    assert events[0]['type'] == 'wait' and 'besänftigt' in events[0]['reason']
    turn_of(gm, cleric.name)
    gm.handle_attack(cleric.name, gob.name, dm_override=True, rng=FixedRng(1))
    assert not conditions.has(gob, 'calmed')


def test_calm_emotions_frees_allies_from_fear_and_charm():
    cleric = wizard(3, 'Gefühle besänftigen')
    friend = wizard(3)
    friend.name = 'Kai'
    conditions.add(friend, 'frightened')
    gob = target()
    gm = session((cleric, (0, 0)), (friend, (4, 6)), (gob, (7, 11)))
    result = gm.cast_spell_action(cleric.name, 'Gefühle besänftigen', 2, (4, 6))
    assert result['success'], result
    assert not conditions.has(friend, 'frightened') and 'Verängstigt endet' in result['text']


# -- Magie bannen -----------------------------------------------------------------------------------------
def test_dispel_magic_ends_a_lower_spell_and_the_casters_concentration():
    mage = wizard(5, 'Person festhalten')
    dispeller = wizard(5, 'Magie bannen')
    dispeller.name = 'Mira'
    gob = target(Weisheit=-10)
    gm = session((mage, (0, 0)), (dispeller, (0, 1)), (gob, (4, 6)))
    assert gm.cast_spell_action(mage.name, 'Person festhalten', 2, (4, 6))['success']
    assert conditions.has(gob, 'paralyzed') and mage.concentration
    turn_of(gm, dispeller.name)
    result = gm.cast_spell_action(dispeller.name, 'Magie bannen', 3, (4, 6), rng=FixedRng(1))
    assert result['success'], result
    assert not conditions.has(gob, 'paralyzed') and not mage.concentration
    assert 'beendet Person festhalten' in result['text']


def test_dispel_magic_needs_a_check_against_higher_spells():
    mage = wizard(9, 'Person beherrschen')
    dispeller = wizard(5, 'Magie bannen')
    dispeller.name = 'Mira'
    gob = target(Weisheit=-10)
    gm = session((mage, (0, 0)), (dispeller, (0, 1)), (gob, (4, 6)))
    assert gm.cast_spell_action(mage.name, 'Person beherrschen', 5, (4, 6), rng=FixedRng(1))['success']
    turn_of(gm, dispeller.name)
    held = gm.cast_spell_action(dispeller.name, 'Magie bannen', 3, (4, 6), rng=FixedRng(1))
    assert held['success'] and conditions.has(gob, 'dominated')
    assert 'Person beherrschen hält (Wurf 4 gegen SG 15)' in held['text']
    dispeller.current_spell_slots[3] = 2
    turn_of(gm, dispeller.name)
    freed = gm.cast_spell_action(dispeller.name, 'Magie bannen', 3, (4, 6), rng=FixedRng(15))
    assert freed['success'] and not conditions.has(gob, 'dominated') and not mage.concentration


def test_dispel_magic_clears_fog_on_a_tile():
    mage = wizard(5, 'Nebelwolke', 'Magie bannen')
    gm = session((mage, (0, 0)), (target(), (7, 11)))
    assert gm.cast_spell_action(mage.name, 'Nebelwolke', 1, (4, 6))['success']
    turn_of(gm, mage.name)
    result = gm.cast_spell_action(mage.name, 'Magie bannen', 3, (4, 6))
    assert result['success'] and not light.map_lights(gm.map_data)
    assert 'beendet Nebelwolke' in result['text']


# -- Verwirrung -------------------------------------------------------------------------------------------
def test_confusion_takes_reactions_and_rolls_a_d10_at_the_start_of_the_turn(monkeypatch):
    mage = wizard(7, 'Verwirrung')
    gob = target(Weisheit=-10)
    gm = session((mage, (0, 0)), (gob, (4, 6)))
    assert gm.cast_spell_action(mage.name, 'Verwirrung', 4, (4, 6))['success']
    assert conditions.has(gob, 'confused') and gm.reaction_used(gob)
    monkeypatch.setattr(random, 'randint', lambda a, b: 3 if b == 10 else b)
    turn_of(gm, gob.name)
    assert gm.turn_action_state['action_used'] and gm.turn_action_state['movement_left'] == 0
    monkeypatch.setattr(random, 'randint', lambda a, b: 10 if b == 10 else b)
    turn_of(gm, gob.name)
    assert not gm.turn_action_state['action_used'] and gm.turn_action_state['movement_left'] > 0


def test_confused_creature_lashes_out_at_a_neighbour_on_7_or_8():
    mage = wizard(7, 'Verwirrung')
    gob = target(Weisheit=-10)
    pal = target('Goblin #2', hp=40)
    gm = session((mage, (0, 0)), (gob, (4, 6)), (pal, (4, 7)))
    assert gm.cast_spell_action(mage.name, 'Verwirrung', 4, (4, 6))['success']
    turn_of(gm, gob.name)
    log = []
    gm.logger = log.append
    gm._confusion(gob, FixedRng(8))
    assert any('greift' in line and pal.name in line for line in log)


def test_confusion_area_grows_with_the_slot():
    mage = wizard(9, 'Verwirrung')
    assert spells.build(mage, 'Verwirrung', 5)['area']['size'] == spells.build(mage, 'Verwirrung', 4)['area']['size'] + 1


# -- Verbannung -------------------------------------------------------------------------------------------
def test_banishment_removes_the_target_until_concentration_ends():
    mage = wizard(7, 'Verbannung')
    gob = target(Charisma=-10)
    gm = session((mage, (0, 0)), (gob, (4, 6)))
    result = gm.cast_spell_action(mage.name, 'Verbannung', 4, (4, 6))
    assert result['success'] and conditions.has(gob, 'banished'), result
    assert cf.unreachable(gob) and not conditions.can_act(gob)
    attack = gm.handle_attack(mage.name, gob.name, dm_override=True)
    assert not attack['success'] and 'verbannt' in attack['reason']
    assert gob not in [f for f, _p in gm.figures_at([(4, 6)])]
    turn_of(gm, gob.name)
    events = gm.auto_turn()
    assert events[0]['type'] == 'wait' and 'verbannt' in events[0]['reason']
    gm.end_concentration(mage, 'Test')
    assert not conditions.has(gob, 'banished') and not cf.unreachable(gob)


# -- Verwandlung ------------------------------------------------------------------------------------------
def test_polymorph_turns_a_foe_into_a_harmless_beast_until_it_takes_damage():
    mage = wizard(7, 'Verwandlung')
    gob = target(hp=30, ac=15, Weisheit=-10)
    gm = session((mage, (0, 0)), (gob, (0, 1)))
    assert gm.cast_spell_action(mage.name, 'Verwandlung', 4, (0, 1))['success']
    assert conditions.has(gob, 'polymorphed') and combat.armor_class(gob) == 10
    turn_of(gm, gob.name)
    refused = gm.handle_attack(gob.name, mage.name, dm_override=True)
    assert not refused['success'] and 'verwandelt' in refused['reason']
    turn_of(gm, mage.name)
    hit = gm.handle_attack(mage.name, gob.name, natural_roll=15, dm_override=True, rng=FixedRng(3))
    assert hit['hit'] and not conditions.has(gob, 'polymorphed') and not mage.concentration
    assert gob.hp == 30 - hit['damage'] + 1  # 1 TP der Tiergestalt fängt den ersten Punkt ab


def test_polymorph_only_works_on_foes():
    mage = wizard(7, 'Verwandlung')
    friend = wizard(3)
    friend.name = 'Kai'
    gm = session((mage, (0, 0)), (friend, (0, 1)), (target(), (7, 11)))
    result = gm.cast_spell_action(mage.name, 'Verwandlung', 4, (0, 1))
    assert not result['success'] and 'Gegner' in result['reason']


# -- Beherrschen ------------------------------------------------------------------------------------------
def test_dominate_person_puts_a_humanoid_on_the_party_side():
    mage = wizard(9, 'Person beherrschen')
    gob = target(Weisheit=-10)
    gm = session((mage, (0, 0)), (gob, (4, 6)))
    result = gm.cast_spell_action(mage.name, 'Person beherrschen', 5, (4, 6), rng=FixedRng(1))
    assert result['success'] and conditions.has(gob, 'dominated'), result
    assert gm.side_of(gob) == gm.side_of(mage) and not gm.is_opponent(mage, gob)
    entry = next(e for e in conditions.entries(gob) if e['key'] == 'dominated')
    assert entry['dc'] == spells.casting_numbers(mage)[1] and entry['by'] == mage.name


def test_dominate_gets_a_new_save_with_every_damage():
    mage = wizard(9, 'Person beherrschen')
    gob = target(hp=60, Weisheit=-10)
    gm = session((mage, (0, 0)), (gob, (4, 6)))
    assert gm.cast_spell_action(mage.name, 'Person beherrschen', 5, (4, 6), rng=FixedRng(1))['success']
    gm.after_damage(gob, 3, FixedRng(1))
    assert conditions.has(gob, 'dominated')
    gob.saves['Weisheit'] = 20
    gm.after_damage(gob, 3, FixedRng(10))
    assert not conditions.has(gob, 'dominated') and not mage.concentration


def test_dominate_saves_with_advantage_in_combat_and_ignores_the_wrong_creature_type():
    mage = wizard(9, 'Tier beherrschen', 'Person beherrschen')
    gob = target(Weisheit=-10)
    gm = session((mage, (0, 0)), (gob, (4, 6)))
    result = gm.cast_spell_action(mage.name, 'Tier beherrschen', 4, (4, 6), rng=FixedRng(1))
    assert not conditions.has(gob, 'dominated') and 'keine Wirkung' in result['text']
    assert spells.build(mage, 'Person beherrschen', 5)['save_adv'] == 'Vorteil im Kampf'
    save = combat.roll_save(gob, 'Weisheit', 15, FixedRng(10), advantage='Vorteil im Kampf')
    assert 'Vorteil im Kampf' in save['note']


def test_dominate_monster_works_on_any_creature_and_the_foe_fights_for_the_party():
    mage = wizard(17, 'Monster beherrschen')
    ogre = target('Oger', creature='giant', Weisheit=-10)
    gob = target('Goblin #2')
    gm = session((mage, (0, 0)), (ogre, (4, 6)), (gob, (4, 7)))
    result = gm.cast_spell_action(mage.name, 'Monster beherrschen', 8, (4, 6), rng=FixedRng(1))
    assert result['success'] and conditions.has(ogre, 'dominated'), result
    assert gm.is_opponent(ogre, gob) and not gm.is_opponent(ogre, mage)
    assert gm.foes_left()  # die Beherrschung ist nur auf Zeit: der Kampf geht weiter


# -- Ebenenwechsel, Einkerkerung, Labyrinth ---------------------------------------------------------------
def test_plane_shift_sends_a_foe_away_for_good():
    mage = wizard(13, 'Ebenenwechsel')
    gob = target(Charisma=-10)
    gm = session((mage, (0, 0)), (gob, (0, 1)))
    result = gm.cast_spell_action(mage.name, 'Ebenenwechsel', 7, (0, 1))
    assert result['success'], result
    assert gob not in gm.enemies and result.get('combat_result') == 'VICTORY'
    assert 'verlässt den Kampf' in result['text']


def test_imprisonment_needs_a_failed_save():
    mage = wizard(17, 'Einkerkerung')
    gob = target(Weisheit=20)
    gm = session((mage, (0, 0)), (gob, (0, 1)))
    result = gm.cast_spell_action(mage.name, 'Einkerkerung', 9, (0, 1), rng=FixedRng(10))
    assert result['success'] and gob in gm.enemies


def test_maze_banishes_without_a_save_and_needs_dc_20_to_escape():
    mage = wizard(15, 'Labyrinth')
    gob = target(Intelligenz=-10)
    gm = session((mage, (0, 0)), (gob, (4, 6)))
    result = gm.cast_spell_action(mage.name, 'Labyrinth', 8, (4, 6))
    assert result['success'] and conditions.has(gob, 'banished'), result
    entry = next(e for e in conditions.entries(gob) if e['key'] == 'banished')
    assert entry['save'] == 'Intelligenz' and entry['dc'] == 20


# -- Böses und Gutes bannen -------------------------------------------------------------------------------
def test_dispel_evil_gives_fiends_and_undead_disadvantage():
    cleric = wizard(9, 'Böses und Gutes bannen')
    imp = target('Imp', creature='fiend')
    gob = target()
    gm = session((cleric, (0, 0)), (imp, (0, 1)), (gob, (1, 0)))
    result = gm.cast_spell_action(cleric.name, 'Böses und Gutes bannen', 5, None)
    assert result['success'] and cf.effect(cleric, cf.DISPEL_EVIL), result
    assert 'Böses und Gutes bannen (Lyra)' in conditions.attack_mode(imp, cleric)[1]
    assert not conditions.attack_mode(gob, cleric)[1]


# -- Texte ------------------------------------------------------------------------------------------------
def test_control_spell_summaries():
    mage = wizard(17, 'Magie bannen', 'Ebenenwechsel', 'Stille', 'Verbannung')
    assert 'beendet Zauber bis Grad 3' in spells.summary(mage, 'Magie bannen', 3)
    assert 'Kampf' in spells.summary(mage, 'Ebenenwechsel', 7)
    assert 'zaubern' in spells.summary(mage, 'Stille', 2).lower()
    assert 'Verbannt' in spells.summary(mage, 'Verbannung', 4)


# -- Anzeige ----------------------------------------------------------------------------------------------
def test_map_shows_banished_figures_faded_and_dominated_foes_as_allies():
    from tests.test_live_play import game, screen
    from ui.player_map_screen import PlayerMapScreen
    gm, player = game()
    s, _ = screen(gm, player)
    gob = gm.enemies[0]
    conditions.add_from_spell(gob, 'banished', 10, 'Verbannung', None, None, by='Lyra')
    infos = s.figure_infos()
    assert infos[gob.name]['away'] == 'verbannt'
    assert PlayerMapScreen._clean_figures(s.figure_infos(public=True))[gob.name]['away'] == 'verbannt'
    conditions.remove(gob, 'banished')
    conditions.add_from_spell(gob, 'dominated', 10, 'Person beherrschen', 'Weisheit', None, by='Lyra', hold_dc=15)
    conditions.add_from_spell(gob, 'polymorphed', 10, 'Verwandlung', None, None, by='Lyra')
    info = s.figure_infos()[gob.name]
    assert info['side'] == 'ally' and info['kind'].startswith('Beherrscht') and info['ac'] == 10 and not info['away']
