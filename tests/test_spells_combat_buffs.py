"""Zauber auf der Karte, Gruppe 6: Kampfverstärkungen (Verderben, Wahrer Schlag, Shillelagh, Flammenklinge,
Vergrößern/Verkleinern, Mächtige Unsichtbarkeit, Langschritt, Beschleunigter Rückzug, Blinzeln, Zeichen des Richtens,
Höllischer Tadel, Fluch, Fliegen, Dimensionstor)."""
from core import class_features as cf
from core import combat, conditions, spells
from core.character import Character
from tests.test_class_features import hero, turn_of
from tests.test_spells_in_combat import FixedRng, caster, goblin, session
from tests.test_spells_package_d import learn
from tests.test_spells_package_e import wizard


def target(name='Goblin #1', hp=60, ac=5, **saves):
    foe = goblin(name, hp=hp, saves=saves)
    foe.armor_class = ac
    return foe


# -- Verderben ----------------------------------------------------------------------------------
def test_bane_hits_up_to_three_foes_and_takes_a_d4_from_attacks_and_saves():
    mage = wizard(3, 'Verderben')
    foes = [target(f'Goblin #{i}', Charisma=-10) for i in range(1, 6)]
    spots = [(3, 5), (3, 6), (4, 5), (4, 6), (2, 5)]
    gm = session((mage, (0, 0)), *zip(foes, spots))
    result = gm.cast_spell_action(mage.name, 'Verderben', 1, (3, 5), rng=FixedRng(1))
    assert result['success'], result
    cursed = [f for f in foes if conditions.has(f, 'baned')]
    assert len(cursed) == 3 and mage.concentration['spell'] == 'Verderben'
    attack = gm.handle_attack(cursed[0].name, mage.name, natural_roll=10, dm_override=True, rng=FixedRng(4))
    assert 'Verderben −4' in attack['roll_detail']
    save = combat.roll_save(cursed[0], 'Stärke', 5, FixedRng(10))
    assert 'Verderben −4' in save['note'] and save['total'] == 10 - 4
    gm.end_concentration(mage, 'Test')
    assert not any(conditions.has(f, 'baned') for f in foes)


def test_bane_reaches_one_more_foe_per_higher_slot():
    mage = wizard(3, 'Verderben')
    assert spells.build(mage, 'Verderben', 2)['max_targets'] == 4
    assert 'bis zu 4 Kreaturen' in spells.summary(mage, 'Verderben', 2)
    assert 'nur Gegner' in spells.summary(mage, 'Verderben', 1)


# -- Wahrer Schlag ------------------------------------------------------------------------------
def test_true_strike_gives_advantage_on_the_first_attack_from_the_next_turn_on():
    kai = learn(hero('Kai', weapon='Langschwert'), 'Wahrer Schlag')
    gob = target(hp=100)
    gm = session((kai, (0, 0)), (gob, (0, 1)))
    result = gm.cast_spell_action(kai.name, 'Wahrer Schlag', 0, (0, 1))
    assert result['success'] and 'Vorteil beim ersten Angriff' in result['text']
    assert cf.effect(kai, cf.TRUE_STRIKE)['target'] == gob.name and kai.concentration['spell'] == 'Wahrer Schlag'
    same = gm.handle_attack(kai.name, gob.name, dm_override=True, rng=FixedRng(10))
    assert 'Wahrer Schlag' not in same['roll_detail']  # erst ab dem nächsten Zug
    gm.round_number += 1
    turn_of(gm, kai.name)
    attack = gm.handle_attack(kai.name, gob.name, rng=FixedRng(10))
    assert 'Wahrer Schlag' in attack['roll_detail']
    assert cf.effect(kai, cf.TRUE_STRIKE) is None and not kai.concentration
    again = gm.handle_attack(kai.name, gob.name, dm_override=True, rng=FixedRng(10))
    assert 'Wahrer Schlag' not in again['roll_detail']


# -- Shillelagh -------------------------------------------------------------------------------
def test_shillelagh_makes_a_club_a_magic_d8_weapon_with_the_casting_ability():
    druid = learn(hero('Mira', 'Druide', weapon='Keule', Stärke=8, Weisheit=18), 'Shillelagh')
    gob = target(hp=100)
    gm = session((druid, (0, 0)), (gob, (0, 1)))
    before = gm._select_attack(druid, None)
    result = gm.cast_spell_action(druid.name, 'Shillelagh', 0, None)
    assert result['success'] and gm.turn_action_state['bonus_used']
    after = gm.spell_weapon(druid, gm._select_attack(druid, None))
    assert after['damage'] == '1d8' and after['magical'] and after['ability'] == 'Weisheit'
    assert after['to_hit'] == before['to_hit'] + 5 and after['damage_modifier'] == before['damage_modifier'] + 5
    attack = gm.handle_attack(druid.name, gob.name, rng=FixedRng(10))
    assert 'Shillelagh' in attack['notes'] and attack['damage'] == 8 + 4


def test_shillelagh_ignores_other_weapons():
    assert cf.shillelagh_weapon('Keule') and cf.shillelagh_weapon('Kampfstab +1')
    assert not cf.shillelagh_weapon('Großkeule') and not cf.shillelagh_weapon('Langschwert')


# -- Flammenklinge ------------------------------------------------------------------------------
def test_flame_blade_appears_as_a_bonus_action_and_strikes_with_the_action_in_the_same_turn():
    druid = learn(hero('Mira', 'Druide', level=3, Weisheit=16), 'Flammenklinge')
    gob = target(hp=100)
    gm = session((druid, (0, 0)), (gob, (0, 1)))
    assert not spells.needs_target('Flammenklinge')
    result = gm.cast_spell_action(druid.name, 'Flammenklinge', 2, None)
    assert result['success'], result
    assert gm.turn_action_state['bonus_used'] and 'bereit' in result['text'] and gob.hp == 100
    entry = next(e for e in cf.actions(druid) if e['key'] == 'sustain')
    assert entry['name'] == 'Flammenklinge: angreifen' and entry['timing'] == cf.ACTION
    hit = gm.use_feature(druid.name, 'sustain', entry['option'], (0, 1), rng=FixedRng(3))
    assert hit['success'], hit
    assert gob.hp == 100 - 9 and not gm.action_ready()
    assert spells.build(druid, 'Flammenklinge', 4)['damage'] == '4d6'
    assert 'auch schon in diesem Zug' in spells.summary(druid, 'Flammenklinge', 2)


# -- Vergrößern/Verkleinern ---------------------------------------------------------------------
def test_enlarge_on_an_ally_needs_no_save_and_adds_a_d4_to_weapon_damage():
    mage = wizard(3, 'Vergrößern/Verkleinern')
    knight = hero('Kai', weapon='Langschwert')
    ogre = target('Oger', hp=100)
    gm = session((mage, (0, 0)), (knight, (0, 1)), (ogre, (0, 2)))
    result = gm.cast_spell_action(mage.name, 'Vergrößern/Verkleinern', 2, (0, 1), option='vergroessern',
                                  rng=FixedRng(1))
    assert result['success'], result
    assert conditions.has(knight, 'enlarged') and 'Kai: Vergrößert' in result['text']
    assert combat.roll_save(knight, 'Stärke', 10, FixedRng(10))['advantage']
    turn_of(gm, knight.name)
    attack = gm.handle_attack(knight.name, ogre.name, rng=FixedRng(10))
    assert 'Vergrößert +4' in attack['notes']
    gm.end_concentration(mage, 'Test')
    assert not conditions.has(knight, 'enlarged')


def test_reduce_on_a_foe_needs_a_failed_save_and_weakens_its_blows():
    mage = wizard(3, 'Vergrößern/Verkleinern')
    knight = hero('Kai')
    ogre = target('Oger', hp=100, Konstitution=-10)
    gm = session((mage, (0, 0)), (knight, (0, 1)), (ogre, (0, 2)))
    bad = gm.cast_spell_action(mage.name, 'Vergrößern/Verkleinern', 2, (0, 2), option='riesig')
    assert not bad['success'] and 'Auswahl' in bad['reason']
    result = gm.cast_spell_action(mage.name, 'Vergrößern/Verkleinern', 2, (0, 2), option='verkleinern',
                                  rng=FixedRng(1))
    assert result['success'] and conditions.has(ogre, 'reduced')
    assert conditions.save_effect(ogre, 'Stärke') == 'disadvantage'
    blow = gm.handle_attack(ogre.name, knight.name, natural_roll=19, dm_override=True, rng=FixedRng(3))
    assert blow['hit'] and 'Verkleinert −3' in blow['notes'] and blow['damage'] == 2  # 1W6+2 = 5, −3
    summary = spells.summary(mage, 'Vergrößern/Verkleinern', 2)
    assert 'Vergrößert oder Verkleinert' in summary and 'Auswahl beim Wirken: Vergrößern oder Verkleinern' in summary


# -- Mächtige Unsichtbarkeit --------------------------------------------------------------------
def test_greater_invisibility_survives_attacks_and_ends_with_concentration():
    mage = wizard(7, 'Mächtige Unsichtbarkeit')
    knight = hero('Kai', weapon='Langschwert')
    gob = target(hp=100)
    gm = session((mage, (0, 0)), (knight, (0, 1)), (gob, (0, 2)))
    assert gm.cast_spell_action(mage.name, 'Mächtige Unsichtbarkeit', 4, (0, 1))['success']
    turn_of(gm, knight.name)
    attack = gm.handle_attack(knight.name, gob.name, rng=FixedRng(10))
    assert 'Unsichtbar (Kai)' in attack['roll_detail'] and conditions.has(knight, 'invisible')
    gm.end_concentration(mage, 'Test')
    assert not conditions.has(knight, 'invisible')


# -- Langschritt, Beschleunigter Rückzug, Fliegen ----------------------------------------------
def test_longstrider_adds_three_metres_at_once_and_reaches_a_second_ally_when_upcast():
    mage = wizard(3, 'Langschritt')
    friend = caster('Kira', 'Kämpfer')
    gm = session((mage, (0, 0)), (friend, (0, 1)), (goblin(), (7, 11)))
    before = gm.turn_action_state['movement_left']
    result = gm.cast_spell_action(mage.name, 'Langschritt', 2, (0, 0))
    assert result['success'] and {r['name'] for r in result['results']} == {'Lyra', 'Kira'}
    assert gm.turn_action_state['movement_left'] == before + 2
    assert gm.movement_tiles(friend) == int(friend.speed) + 2


def test_expeditious_retreat_dashes_at_once_and_then_as_a_bonus_action():
    mage = wizard(1, 'Beschleunigter Rückzug')
    gob = goblin()
    gm = session((mage, (0, 0)), (gob, (7, 11)))
    before = gm.turn_action_state['movement_left']
    result = gm.cast_spell_action(mage.name, 'Beschleunigter Rückzug', 1, None)
    assert result['success'] and 'Spurt' in result['text']
    assert gm.turn_action_state['movement_left'] == before + gm.movement_tiles(mage)
    gm.round_number += 1
    turn_of(gm, mage.name)
    entry = cf.find_action(mage, 'retreat_dash')
    assert entry is not None and entry['timing'] == cf.BONUS
    before = gm.turn_action_state['movement_left']
    dash = gm.use_feature(mage.name, 'retreat_dash')
    assert dash['success'] and gm.turn_action_state['movement_left'] == before + gm.movement_tiles(mage)
    assert gm.turn_action_state['bonus_used']


def test_fly_gives_eighteen_metres_and_floats_over_hidden_traps():
    mage = wizard(5, 'Fliegen')
    friend = caster('Kira', 'Kämpfer')
    gm = session((mage, (0, 0)), (friend, (0, 1)), (goblin(), (7, 11)))
    assert gm.cast_spell_action(mage.name, 'Fliegen', 3, (0, 1))['success']
    assert gm.movement_tiles(friend) == 12 and cf.flying(friend)
    gm.map_data['tiles'][(0, 4)]['furniture'] = {'type': 'trap'}
    turn_of(gm, friend.name)
    hp = friend.hit_points
    ok, _text = gm.move_object(friend.name, (0, 4))
    assert ok and friend.hit_points == hp and gm.map_data['tiles'][(0, 4)]['furniture']['type'] == 'trap'


# -- Blinzeln ---------------------------------------------------------------------------------
def test_blink_sends_the_caster_to_the_ethereal_plane_on_eleven_or_more():
    mage = wizard(5, 'Blinzeln')
    gob = goblin(hp=30)
    gm = session((mage, (0, 0)), (gob, (0, 1)))
    assert gm.cast_spell_action(mage.name, 'Blinzeln', 3, None)['success']
    assert not (mage.concentration or {}).get('spell')
    gm.end_of_turn_effects(mage, rng=FixedRng(10))
    assert not cf.blinked_away(mage)
    gm.end_of_turn_effects(mage, rng=FixedRng(11))
    assert cf.blinked_away(mage) and 'Blinzeln (Ätherebene)' in cf.status_labels(mage)
    refused = gm.handle_attack(gob.name, mage.name, dm_override=True)
    assert not refused['success'] and 'Ätherebene' in refused['reason']
    assert gm.figures_at([(0, 0)]) == [] and mage not in [f for f, _p in gm._opponents_on_map(gob)]
    assert gm.opportunity_attackers(gob, (0, 1), (1, 3)) == []
    gm.start_of_turn_effects(mage)
    assert not cf.blinked_away(mage) and gm.figures_at([(0, 0)])[0][0] is mage


# -- Zeichen des Richtens -----------------------------------------------------------------------
def test_branding_smite_adds_radiant_dice_on_the_next_hit_and_reveals_the_target():
    paladin = learn(hero('Ada', 'Paladin', level=9, weapon='Langschwert'), 'Zeichen des Richtens')
    gob = target(hp=200)
    conditions.add(gob, 'invisible')
    gm = session((paladin, (0, 0)), (gob, (0, 1)))
    result = gm.cast_spell_action(paladin.name, 'Zeichen des Richtens', 3, None)
    assert result['success'] and '+3W6' in result['text'] and gm.turn_action_state['bonus_used']
    attack = gm.handle_attack(paladin.name, gob.name, rng=FixedRng(10))
    assert any(n.startswith('Zeichen des Richtens 3W6 +18') for n in attack['notes'])
    assert not conditions.has(gob, 'invisible') and cf.effect(paladin, cf.BRANDING) is None
    second = gm.handle_attack(paladin.name, gob.name, rng=FixedRng(10))
    assert not any('Zeichen des Richtens' in n for n in second.get('notes', []))


# -- Höllischer Tadel ---------------------------------------------------------------------------
def test_hellish_rebuke_burns_the_attacker_once_per_round():
    warlock = learn(caster('Zara', 'Hexenmeister', level=3, Charisma=16), 'Höllischer Tadel')
    gob = target(hp=60, Geschicklichkeit=-10)
    gm = session((gob, (0, 1)), (warlock, (0, 0)))
    level = spells.shield_slot(warlock, spells.REBUKE_SPELL)
    slots = sum(warlock.current_spell_slots.values())
    result = gm.handle_attack(gob.name, warlock.name, natural_roll=19, rng=FixedRng())
    assert result['hit'] and gob.hp == 60 - 10 * (1 + level)
    assert gm.reaction_used(warlock) and sum(warlock.current_spell_slots.values()) == slots - 1
    assert any(n.startswith('Zara wirkt Höllischer Tadel') for n in result['notes'])
    again = gm.handle_attack(gob.name, warlock.name, natural_roll=19, dm_override=True, rng=FixedRng())
    assert again['hit'] and gob.hp == 60 - 10 * (1 + level)  # Reaktion schon verbraucht


def test_hellish_rebuke_halves_on_a_save_and_needs_damage():
    warlock = learn(caster('Zara', 'Hexenmeister', level=3, Charisma=16), 'Höllischer Tadel')
    gob = target(hp=60, Geschicklichkeit=30)
    gm = session((gob, (0, 1)), (warlock, (0, 0)))
    level = spells.shield_slot(warlock, spells.REBUKE_SPELL)
    miss = gm.handle_attack(gob.name, warlock.name, natural_roll=1, rng=FixedRng())
    assert not miss['hit'] and gob.hp == 60 and not gm.reaction_used(warlock)
    result = gm.handle_attack(gob.name, warlock.name, natural_roll=19, dm_override=True, rng=FixedRng())
    assert gob.hp == 60 - 10 * (1 + level) // 2 and 'halbiert' in ' '.join(result['notes'])
    assert spells.REBUKE_SPELL in spells.REACTION_SPELLS and spells.REBUKE_SPELL not in spells.EFFECTS


# -- Fluch ------------------------------------------------------------------------------------
def test_bestow_curse_on_an_ability_gives_disadvantage_on_those_saves():
    mage = wizard(5, 'Fluch')
    ogre = target('Oger', Weisheit=-10)
    gm = session((mage, (0, 0)), (ogre, (0, 1)))
    assert spells.option_keys('Fluch')[-3:] == ['Angriffe', 'Schaden', 'Zögern'] and len(spells.options('Fluch')) == 9
    result = gm.cast_spell_action(mage.name, 'Fluch', 3, (0, 1), option='Weisheit', rng=FixedRng(1))
    assert result['success'] and 'Oger: Verflucht' in result['text']
    assert conditions.curse_of(ogre) == ('Weisheit', 'Lyra')
    assert conditions.save_effect(ogre, 'Weisheit') == 'disadvantage' and conditions.save_effect(ogre, 'Stärke') is None
    assert conditions.normalize(ogre.conditions)[0]['curse'] == 'Weisheit'
    gm.end_concentration(mage, 'Test')
    assert conditions.curse_of(ogre) is None


def test_bestow_curse_attacks_damage_and_hesitation():
    mage = wizard(5, 'Fluch')
    kai = hero('Kai', weapon='Langschwert')
    ogre = target('Oger', hp=100, Weisheit=-10)
    gm = session((kai, (0, 0)), (mage, (1, 0)), (ogre, (0, 1)))
    conditions.add_from_spell(ogre, 'cursed', 10, 'Fluch', by='Lyra', curse='Angriffe')
    assert 'Fluch (Oger)' in conditions.attack_mode(ogre, mage)[1]
    assert 'Fluch (Oger)' not in conditions.attack_mode(ogre, kai)[1]
    conditions.add_from_spell(ogre, 'cursed', 10, 'Fluch', by='Kai', curse='Schaden')
    attack = gm.handle_attack(kai.name, ogre.name, rng=FixedRng(10))
    assert any(n.startswith('Fluch 1W8 +8') for n in attack['notes'])
    conditions.add_from_spell(ogre, 'cursed', 10, 'Fluch', by='Lyra', curse='Zögern')
    turn_of(gm, ogre.name)  # Weisheit −10: der Rettungswurf misslingt immer
    assert gm.turn_action_state['action_used'] and gm.turn_action_state['attacks_left'] == 0
    assert not any(e['type'] == 'attack' for e in gm.auto_turn())


# -- Dimensionstor ----------------------------------------------------------------------------
def test_dimension_door_teleports_behind_walls():
    mage = wizard(7, 'Dimensionstor', 'Nebelschritt')
    gm = session((mage, (0, 0)), (goblin(), (7, 11)))
    for row in range(8):
        gm.map_data['tiles'][(row, 5)]['type'] = 'Wall'
    assert not gm.cast_spell_action(mage.name, 'Nebelschritt', 2, (3, 6))['success']
    result = gm.cast_spell_action(mage.name, 'Dimensionstor', 4, (3, 9))
    assert result['success'] and gm.find_object_pos(mage.name) == (3, 9)
    assert 'auch außer Sicht' in spells.summary(mage, 'Dimensionstor', 4)


# -- Speichern und Anzeige ----------------------------------------------------------------------
def test_new_effects_survive_saving_and_loading():
    from utils.formats import validate_character
    kai = hero('Kai')
    cf.add_spell_buff(kai, cf.BLINK, 'Blinzeln', 'Kai', 10)['away'] = True
    cf.add_spell_buff(kai, cf.BRANDING, 'Zeichen des Richtens', 'Kai', 10, dice=4)
    cf.add_spell_buff(kai, cf.TRUE_STRIKE, 'Wahrer Schlag', 'Kai', 3, target='Goblin #1', round=4)
    conditions.add_from_spell(kai, 'cursed', 10, 'Fluch', by='Lyra', curse='Schaden')
    conditions.add_from_spell(kai, 'baned', 10, 'Verderben', by='Lyra')
    again = Character.from_dict(validate_character(kai.to_dict()))
    assert cf.blinked_away(again) and cf.effect(again, cf.BRANDING)['dice'] == 4
    assert cf.effect(again, cf.TRUE_STRIKE)['round'] == 4
    assert conditions.curse_of(again) == ('Schaden', 'Lyra') and conditions.has(again, 'baned')
    bad = [{'key': 'cursed', 'rounds': 2, 'spell': 'Fluch', 'curse': 'Alles'}]
    assert 'curse' not in conditions.normalize(bad)[0]


def test_branding_smite_rule_scales_with_the_slot():
    paladin = learn(hero('Ada', 'Paladin', level=9), 'Zeichen des Richtens')
    assert '+3W6' in spells.summary(paladin, 'Zeichen des Richtens', 3)
    assert '+2W6' in spells.summary(paladin, 'Zeichen des Richtens', 2)
