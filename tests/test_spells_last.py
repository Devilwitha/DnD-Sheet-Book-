"""Zauber auf der Karte, letzte Gruppe: Zeitstopp, Ätherischsein, Gasförmige Gestalt, Gedankenleere, Heldenmahl,
Fähigkeit verbessern, Kugel der Unverwundbarkeit, Sturm der Vergeltung, Tote erwecken, Wiederauferstehung, Wahre
Wiederauferstehung und Reinkarnation."""
from core import class_features as cf
from core import combat, conditions, spells, zones
from tests.test_class_features import turn_of
from tests.test_spells_in_combat import FixedRng, caster, goblin, session
from tests.test_spells_package_e import wizard
from utils.formats import _active_effects


def peace(gm):
    """Außerhalb des Kampfs: keine Initiative, langsame Zauber gehen."""
    gm.initiative_order = []
    gm.current_turn_index = -1
    return gm


def friend(name='Kira'):
    return caster(name, 'Kämpfer', level=5)


# -- Zeitstopp ----------------------------------------------------------------------------------------------
def test_time_stop_gives_the_caster_turns_in_a_row():
    mage = wizard(17, 'Zeitstopp')
    gob = goblin(hp=40)
    gm = session((mage, (0, 0)), (gob, (7, 11)))
    result = gm.cast_spell_action(mage.name, 'Zeitstopp', 9, None, rng=FixedRng(2))
    assert result['success'] and '3 weitere Züge' in result['text'], result
    assert cf.effect(mage, cf.TIME_STOP)['turns'] == 3 and gm.reaction_used(gob)
    assert 'Zeitstopp (noch 3 Züge)' in cf.status_labels(mage)
    round_before = gm.round_number
    for left in (2, 1, 0):
        gm.end_turn()
        assert gm.get_current_turn_info()['name'] == mage.name and cf.effect(mage, cf.TIME_STOP)['turns'] == left
        assert gm.action_ready() and gm.round_number == round_before
    gm.end_turn()
    assert gm.get_current_turn_info()['name'] == gob.name and cf.effect(mage, cf.TIME_STOP) is None
    assert not gm.reaction_used(gob)


def test_time_stop_ends_when_the_caster_strikes_someone_else():
    mage = wizard(17, 'Zeitstopp', 'Feuerpfeil')
    gob = goblin(hp=80)
    gm = session((mage, (0, 0)), (gob, (0, 3)))
    assert gm.cast_spell_action(mage.name, 'Zeitstopp', 9, None, rng=FixedRng(4))['success']
    gm.end_turn()
    assert gm.get_current_turn_info()['name'] == mage.name
    assert gm.cast_spell_action(mage.name, 'Feuerpfeil', 0, (0, 3), rng=FixedRng(15))['success']
    assert cf.effect(mage, cf.TIME_STOP) is None
    gm.end_turn()
    assert gm.get_current_turn_info()['name'] == gob.name


# -- Ätherischsein und Gasförmige Gestalt -------------------------------------------------------------------
def test_etherealness_takes_the_caster_out_of_reach_until_it_is_dismissed():
    mage = wizard(13, 'Ätherischsein', 'Feuerpfeil')
    gob = goblin(hp=80)
    gm = session((mage, (0, 0)), (gob, (0, 1)))
    assert gm.cast_spell_action(mage.name, 'Ätherischsein', 7, None)['success']
    assert cf.unreachable(mage) and cf.ethereal(mage)
    refused = gm.handle_attack(gob.name, mage.name, dm_override=True)
    assert not refused['success'] and 'Ätherischsein' in refused['reason']
    turn_of(gm, mage.name)
    spell = gm.cast_spell_action(mage.name, 'Feuerpfeil', 0, (0, 1))
    assert not spell['success'] and 'Ätherebene' in spell['reason']
    assert not gm.handle_attack(mage.name, gob.name)['success']
    back = gm.use_feature(mage.name, 'ethereal_end')
    assert back['success'] and not cf.unreachable(mage) and not gm.action_ready()


def test_gaseous_form_flies_slowly_resists_mundane_blows_and_cannot_fight():
    mage = wizard(5, 'Gasförmige Gestalt')
    kira = friend()
    gm = session((mage, (0, 0)), (kira, (0, 1)), (goblin(), (7, 11)))
    assert gm.cast_spell_action(mage.name, 'Gasförmige Gestalt', 3, (0, 1))['success']
    assert gm.movement_tiles(kira) == cf.GASEOUS_TILES and cf.flying(kira)
    assert combat.adjust_damage(kira, 10, 'Hieb', magical=False)[0] == 5
    assert combat.adjust_damage(kira, 10, 'Feuer', magical=True)[0] == 10
    assert cf.buff_save_advantage(kira, 'Konstitution') == 'Gasförmige Gestalt'
    assert not gm.handle_attack(kira.name, 'Goblin #1', dm_override=True)['success']
    assert mage.concentration['spell'] == 'Gasförmige Gestalt'


# -- Schutz ---------------------------------------------------------------------------------------------------
def test_mind_blank_shields_from_psychic_damage_and_charm():
    mage = wizard(15, 'Gedankenleere')
    kira = friend()
    gm = session((mage, (0, 0)), (kira, (0, 1)), (goblin(), (7, 11)))
    assert gm.cast_spell_action(mage.name, 'Gedankenleere', 8, (0, 1))['success']
    assert combat.adjust_damage(kira, 12, 'Psychisch') == (0, 'immun gegen Psychisch')
    assert gm.condition_blocked(kira, 'charmed') == 'Gedankenleere'
    assert not mage.concentration


def test_heroes_feast_needs_ten_quiet_minutes_and_feeds_everyone_nearby():
    cleric = wizard(11, 'Heldenmahl')
    kira = friend()
    gm = session((cleric, (0, 0)), (kira, (0, 1)), (goblin(), (7, 11)))
    refused = gm.cast_spell_action(cleric.name, 'Heldenmahl', 6, None)
    assert not refused['success'] and '10 Minuten' in refused['reason']
    peace(gm)
    top, hp = conditions.max_hp(kira), kira.hit_points
    feast = gm.cast_spell_action(cleric.name, 'Heldenmahl', 6, None, rng=FixedRng(4))
    assert feast['success'] and '+8 maximale TP' in feast['text']
    assert conditions.max_hp(kira) == top + 8 and kira.hit_points == hp + 8
    assert cf.effect(cleric, cf.HEROES_FEAST) is not None
    assert gm.condition_blocked(kira, 'frightened') == 'Heldenmahl'
    assert combat.adjust_damage(kira, 9, 'Gift')[0] == 0
    assert cf.buff_save_advantage(kira, 'Weisheit') == 'Heldenmahl'


def test_enhance_ability_bear_gives_temporary_hit_points_and_more_targets_when_upcast():
    mage = wizard(5, 'Fähigkeit verbessern')
    kira, bo = friend(), friend('Bo')
    gm = session((mage, (0, 0)), (kira, (0, 1)), (bo, (1, 0)), (goblin(), (7, 11)))
    result = gm.cast_spell_action(mage.name, 'Fähigkeit verbessern', 3, (0, 1), option='Bär', rng=FixedRng(3))
    assert result['success'], result
    assert kira.temp_hp == 6 and bo.temp_hp == 6 and mage.temp_hp == 0
    assert cf.effect(kira, cf.ENHANCE)['name'] == 'Fähigkeit verbessern (Bär)'
    assert '2W6 temporäre TP' in result['text']


def test_globe_of_invulnerability_keeps_out_weaker_spells_from_outside():
    lyra = wizard(11, 'Kugel der Unverwundbarkeit', 'Feuerpfeil')
    mira = wizard(11, 'Feuerpfeil', 'Feuerball')
    mira.name = 'Mira'
    inside = goblin('Goblin #1', hp=200)
    outside = goblin('Goblin #2', hp=200)
    gm = session((lyra, (3, 3)), (inside, (3, 4)), (mira, (3, 9)), (outside, (7, 4)))
    assert gm.cast_spell_action(lyra.name, 'Kugel der Unverwundbarkeit', 6, None)['success']
    blocked = gm.cast_spell_action(mira.name, 'Feuerpfeil', 0, (3, 4), dm_override=True)
    assert not blocked['success'] and 'Kugel der Unverwundbarkeit' in blocked['reason']
    ball = gm.cast_spell_action(mira.name, 'Feuerball', 3, (5, 4), dm_override=True, rng=FixedRng(1))
    assert {r['name'] for r in ball['results']} == {'Goblin #2'}
    own = gm.cast_spell_action(lyra.name, 'Feuerpfeil', 0, (3, 4), dm_override=True, rng=FixedRng(15))
    assert own['success'] and own['results'][0]['name'] == 'Goblin #1'  # von innen wirkt alles
    assert zones.find(gm.map_data, 'Kugel der Unverwundbarkeit', lyra.name)
    strong = gm.cast_spell_action(mira.name, 'Feuerball', 6, (5, 4), dm_override=True, rng=FixedRng(1))
    assert {r['name'] for r in strong['results']} == {'Goblin #1', 'Goblin #2', 'Lyra'}
    assert 'Zauber bis Grad 6 von außerhalb' in spells.summary(lyra, 'Kugel der Unverwundbarkeit', 7)


# -- Sturm der Vergeltung -------------------------------------------------------------------------------------
def test_storm_of_vengeance_deafens_and_then_rains_acid():
    mage = wizard(17, 'Sturm der Vergeltung')
    weak = goblin('Goblin #1', hp=80, saves={'Konstitution': -10})
    tough = goblin('Goblin #2', hp=80, saves={'Konstitution': 30})
    gm = session((mage, (0, 0)), (weak, (5, 6)), (tough, (5, 8)))
    assert gm.cast_spell_action(mage.name, 'Sturm der Vergeltung', 9, (5, 7), rng=FixedRng(2))['success']
    assert weak.hp == 80 - 4 and conditions.has(weak, 'deafened')
    assert tough.hp == 80 and not conditions.has(tough, 'deafened')  # kein halber Schaden
    gm.zone_hits = set()
    gm.zone_triggers(weak, 'start', FixedRng(3))
    gm.zone_triggers(tough, 'start', FixedRng(3))
    assert weak.hp == 80 - 4 - 3 and tough.hp == 80 - 3
    assert not conditions.has(tough, 'deafened')
    assert zones.find(gm.map_data, 'Sturm der Vergeltung', mage.name)['damage'] == '1d6'


# -- Wiederauferstehung ---------------------------------------------------------------------------------------
def dead_hero():
    hero = friend()
    hero.hit_points, hero.death_saves = 0, {'successes': 0, 'failures': 3}
    return hero


def test_raise_dead_takes_an_hour_and_returns_with_one_hit_point():
    cleric = wizard(17, 'Tote erwecken')
    kira = dead_hero()
    gm = session((cleric, (0, 0)), (kira, (0, 1)), (goblin(), (7, 11)))
    refused = gm.cast_spell_action(cleric.name, 'Tote erwecken', 5, (0, 1))
    assert not refused['success'] and '1 Stunde' in refused['reason']
    result = gm.cast_spell_action(cleric.name, 'Tote erwecken', 5, (0, 1), dm_override=True)
    assert result['success'] and kira.hit_points == 1 and 'mit 1 TP' in result['text']


def test_resurrection_spells_return_with_all_hit_points():
    cleric = wizard(17, 'Wiederauferstehung', 'Wahre Wiederauferstehung', 'Reinkarnation')
    for spell, slot in (('Wiederauferstehung', 7), ('Reinkarnation', 5), ('Wahre Wiederauferstehung', 9)):
        kira = dead_hero()
        conditions.add(kira, 'poisoned', 10)
        gm = peace(session((cleric, (0, 0)), (kira, (0, 1)), (goblin(), (7, 11))))
        result = gm.cast_spell_action(cleric.name, spell, slot, (0, 1))
        assert result['success'] and kira.hit_points == kira.max_hit_points, spell
        assert 'mit allen TP' in result['text']
        assert conditions.has(kira, 'poisoned') == (spell != 'Wahre Wiederauferstehung'), spell
    assert 'mit allen TP ins Leben zurück' in spells.summary(cleric, 'Wiederauferstehung')
    assert 'Wirkzeit 1 Stunde' in spells.summary(cleric, 'Reinkarnation')


def test_new_effect_fields_survive_saving():
    kept = _active_effects([{'name': 'Gedankenleere', 'rounds': 100, 'feature': cf.MIND_BLANK,
                             'immune': ['Psychisch', 'Unsinn']},
                            {'name': 'Zeitstopp', 'rounds': 10, 'feature': cf.TIME_STOP, 'turns': 3}])
    assert kept[0]['immune'] == ['Psychisch'] and kept[0]['feature'] == cf.MIND_BLANK
    assert kept[1]['turns'] == 3 and kept[1]['feature'] == cf.TIME_STOP
