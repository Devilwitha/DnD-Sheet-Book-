"""Zauber auf der Karte, Gruppe 8: Beschwörungen (Tiere herbeizaubern, Elementare, Waldwesen, Fee, Tote beleben,
Untote erschaffen, Ross und Vertrauten finden, Phantomross, Treuer Hund, Gegenstände beleben, Glaubenswächter,
Arkanes Schwert, Arkane Hand)."""
from core import class_features as cf
from core import spells, summons, zones
from core.enemy import ALLY, Enemy
from tests.test_class_features import turn_of
from tests.test_spells_in_combat import FixedRng, goblin, session
from tests.test_spells_package_e import wizard


def target(name='Goblin #1', hp=60, ac=5, **saves):
    foe = goblin(name, hp=hp, saves=saves)
    foe.armor_class = ac
    return foe


def summoned(gm, spell=None):
    return [e for e in gm.enemies if summons.summon_of(e) and (spell is None or e.summon['spell'] == spell)]


def order(gm):
    return [n for _r, n in gm.initiative_order]


# -- Tiere herbeizaubern ----------------------------------------------------------------------------------
def test_conjure_animals_brings_allies_that_act_right_after_the_caster():
    druid = wizard(5, 'Tiere herbeizaubern')
    gob = target()
    gm = session((druid, (0, 0)), (gob, (7, 11)))
    result = gm.cast_spell_action(druid.name, 'Tiere herbeizaubern', 3, (2, 2), option='Dire Wolf')
    assert result['success'], result
    wolves = summoned(gm)
    assert [w.name for w in wolves] == ['Dire Wolf #1', 'Dire Wolf #2']
    assert all(w.faction == ALLY and not w.loot and w.xp == 0 and w.summon['by'] == druid.name for w in wolves)
    assert gm.side_of(wolves[0]) == gm.side_of(druid) and gm.is_opponent(wolves[0], gob)
    assert order(gm)[:3] == [druid.name, 'Dire Wolf #1', 'Dire Wolf #2']
    assert all(gm.find_object_pos(w.name) is not None for w in wolves)
    assert druid.concentration['spell'] == 'Tiere herbeizaubern'
    assert 'Dire Wolf #1, Dire Wolf #2 erscheinen als Verbündete' in result['text']


def test_conjure_animals_doubles_the_number_on_a_5th_level_slot():
    druid = wizard(9, 'Tiere herbeizaubern')
    gm = session((druid, (0, 0)), (target(), (7, 11)))
    assert gm.cast_spell_action(druid.name, 'Tiere herbeizaubern', 5, (2, 2), option='Dire Wolf')['success']
    assert len(summoned(gm)) == 4
    assert summons.count('Tiere herbeizaubern', 'Wolf', 9, 3) == summons.MAX_SUMMONS  # 32 → höchstens 16


def test_summons_vanish_when_concentration_ends():
    druid = wizard(5, 'Tiere herbeizaubern')
    gm = session((druid, (0, 0)), (target(), (7, 11)))
    assert gm.cast_spell_action(druid.name, 'Tiere herbeizaubern', 3, (2, 2), option='Wolf')['success']
    assert len(summoned(gm)) == 8
    gm.end_concentration(druid, 'Test')
    assert not summoned(gm) and not any(n.startswith('Wolf') for n in order(gm))
    assert not any(t.get('object', '') and t['object'].startswith('Wolf') for t in gm.map_data['tiles'].values())


def test_a_slain_summon_drops_nothing_and_gives_no_xp():
    druid = wizard(5, 'Tiere herbeizaubern')
    gm = session((druid, (0, 0)), (target(), (7, 11)))
    assert gm.cast_spell_action(druid.name, 'Tiere herbeizaubern', 3, (2, 2), option='Giant Boar')['success']
    boar = summoned(gm)[0]
    pos = gm.find_object_pos(boar.name)
    boar.hp = 0
    gm.handle_character_death(boar.name)
    assert boar not in gm.enemies and gm.xp_pool == 0
    assert not gm.map_data['tiles'][pos].get('furniture')


def test_summoned_beast_fights_on_its_own_turn():
    druid = wizard(5, 'Tiere herbeizaubern')
    gob = target(hp=200)
    gm = session((druid, (0, 0)), (gob, (2, 4)))
    assert gm.cast_spell_action(druid.name, 'Tiere herbeizaubern', 3, (2, 2), option='Giant Boar')['success']
    boar = summoned(gm)[0]
    turn_of(gm, boar.name)
    events = gm.auto_turn()
    assert any(e['type'] == 'attack' and e['target'] == gob.name for e in events), events


def test_summons_only_take_free_tiles_and_report_the_rest():
    druid = wizard(5, 'Tiere herbeizaubern')
    gm = session((druid, (2, 0)), (target(), (7, 11)))
    tiles = gm.map_data['tiles']
    for (r, c), tile in tiles.items():
        if max(abs(r - 2), abs(c - 2)) <= 3 and (r, c) not in ((2, 0), (2, 1), (2, 2), (2, 3)):
            tile['type'] = 'Wall'
    result = gm.cast_spell_action(druid.name, 'Tiere herbeizaubern', 3, (2, 2), option='Wolf')
    assert result['success'] and len(summoned(gm)) == 3, result
    assert 'für 5 weitere ist kein Platz' in result['text']


def test_giant_insect_and_conjure_celestial():
    druid = wizard(17, 'Riesisch Insect', 'Conjure Celestisch')
    gm = session((druid, (0, 0)), (target(), (7, 11)))
    assert gm.cast_spell_action(druid.name, 'Riesisch Insect', 4, (2, 2), option='Giant Wasp')['success']
    assert len(summoned(gm, 'Riesisch Insect')) == 5
    turn_of(gm, druid.name)
    low = gm.cast_spell_action(druid.name, 'Conjure Celestisch', 7, (2, 2), option='Unicorn')
    assert not low['success'] and 'Grad 9' in low['reason']  # schon beim Beginn geprüft
    started = gm.cast_spell_action(druid.name, 'Conjure Celestisch', 9, (2, 2), option='Unicorn')
    assert started['success'] and started['casting']  # Wirkzeit 1 Minute: 10 Runden lang
    assert summoned(gm) == []  # neue Konzentration: die Wespen gehen schon jetzt
    gm.castings[druid.name]['left'] = 1  # die übrigen Runden überspringen
    turn_of(gm, druid.name)
    assert [e.name for e in summoned(gm)] == ['Unicorn #1']


# -- Untote ---------------------------------------------------------------------------------------------
def test_animate_dead_takes_a_minute_and_raises_more_skeletons_on_higher_slots():
    necro = wizard(7, 'Tote beleben')
    gm = session((necro, (0, 0)), (target(), (7, 11)))
    started = gm.cast_spell_action(necro.name, 'Tote beleben', 3, (1, 1), option='Skeleton')
    assert started['success'] and started['casting'] and not summoned(gm, 'Tote beleben')  # 10 Runden im Kampf
    gm.end_concentration(necro, 'abgebrochen')
    gm.initiative_order, gm.current_turn_index = [], -1  # außerhalb des Kampfs
    assert gm.cast_spell_action(necro.name, 'Tote beleben', 4, (1, 1), option='Skeleton')['success']
    skeletons = summoned(gm, 'Tote beleben')
    assert len(skeletons) == 3 and all(s.name.startswith('Skeleton') for s in skeletons)
    assert not necro.concentration


def test_create_undead_offers_ghasts_only_from_8th_level():
    necro = wizard(17, 'Untote erschaffen')
    gm = session((necro, (0, 0)), (target(), (7, 11)))
    gm.initiative_order, gm.current_turn_index = [], -1
    low = gm.cast_spell_action(necro.name, 'Untote erschaffen', 6, (1, 1), option='Ghast')
    assert not low['success'] and 'Grad 8' in low['reason']
    assert gm.cast_spell_action(necro.name, 'Untote erschaffen', 8, (1, 1), option='Ghast')['success']
    assert len(summoned(gm)) == 2
    assert summons.count('Untote erschaffen', 'Ghoul', 7, 6) == 4


# -- Vertraute, Ross, Hund --------------------------------------------------------------------------------
def test_familiar_does_not_attack_and_a_new_one_replaces_the_old():
    mage = wizard(3, 'Vertrauten finden')
    gm = session((mage, (0, 0)), (target(), (0, 2)))
    gm.initiative_order, gm.current_turn_index = [], -1
    assert gm.cast_spell_action(mage.name, 'Vertrauten finden', 1, (0, 1), option='Owl')['success']
    owl = summoned(gm)[0]
    assert owl.attacks == [] and owl.summon['passive']
    assert gm.cast_spell_action(mage.name, 'Vertrauten finden', 1, (1, 1), option='Cat')['success']
    assert [e.name for e in summoned(gm)] == ['Cat #1']


def test_passive_summon_waits_on_its_turn():
    mage = wizard(3, 'Vertrauten finden')
    gm = session((mage, (0, 0)), (target(), (0, 2)))
    gm.initiative_order, gm.current_turn_index = [], -1
    assert gm.cast_spell_action(mage.name, 'Vertrauten finden', 1, (1, 1), option='Owl')['success']
    owl = summoned(gm)[0]
    gm.initiative_order = [(20, mage.name), (19, owl.name), (5, 'Goblin #1')]
    turn_of(gm, owl.name)
    events = gm.auto_turn()
    assert events[0]['type'] == 'wait' and 'greift nicht an' in events[0]['reason']


def test_faithful_hound_cannot_be_harmed_and_bites_with_the_casters_spell_attack():
    mage = wizard(7, 'Treuer Hund')
    gob = target(hp=200)
    gm = session((mage, (0, 0)), (gob, (2, 3)))
    result = gm.cast_spell_action(mage.name, 'Treuer Hund', 4, (2, 2))
    assert result['success'], result
    hound = summoned(gm)[0]
    assert hound.name == 'Treuer Hund #1' and hound.speed == 0 and cf.unreachable(hound)
    assert hound.attacks[0]['to_hit'] == spells.casting_numbers(mage)[0] and hound.attacks[0]['damage'] == '4d8'
    turn_of(gm, gob.name)
    refused = gm.handle_attack(gob.name, hound.name, dm_override=True)
    assert not refused['success'] and 'nicht zu verletzen' in refused['reason']
    turn_of(gm, hound.name)
    events = gm.auto_turn()
    assert any(e['type'] == 'attack' and e['target'] == gob.name for e in events), events


def test_find_steed_is_slow_and_the_steed_can_fight():
    paladin = wizard(5, 'Ross finden')
    gm = session((paladin, (0, 0)), (target(), (7, 11)))
    assert 'Minuten' in gm.cast_spell_action(paladin.name, 'Ross finden', 2, (1, 1), option='Warhorse')['reason']
    gm.initiative_order, gm.current_turn_index = [], -1
    assert gm.cast_spell_action(paladin.name, 'Ross finden', 2, (1, 1), option='Warhorse')['success']
    horse = summoned(gm)[0]
    assert horse.attacks and not horse.summon.get('passive')


# -- Gegenstände beleben ----------------------------------------------------------------------------------
def test_animate_objects_counts_by_size_and_slot():
    mage = wizard(9, 'Gegenstände beleben')
    gm = session((mage, (0, 0)), (target(), (7, 11)))
    result = gm.cast_spell_action(mage.name, 'Gegenstände beleben', 5, (3, 3), option='winzig')
    assert result['success'], result
    objects = summoned(gm)
    assert len(objects) == 10 and objects[0].armor_class == 18 and objects[0].attacks[0]['to_hit'] == 8
    assert summons.count('Gegenstände beleben', 'mittelgross', 5, 5) == 5
    assert summons.count('Gegenstände beleben', 'winzig', 6, 5) == 12
    assert summons.count('Gegenstände beleben', 'riesig', 5, 5) == 1


# -- Glaubenswächter --------------------------------------------------------------------------------------
def test_guardian_of_faith_burns_foes_and_vanishes_after_60_damage():
    cleric = wizard(7, 'Glaubenswächter')
    foes = [target(f'Goblin #{i}', hp=200, Geschicklichkeit=-10) for i in (1, 2, 3, 4)]
    gm = session((cleric, (0, 0)), *zip(foes, [(3, 3), (3, 4), (4, 3), (4, 4)]))
    result = gm.cast_spell_action(cleric.name, 'Glaubenswächter', 4, (3, 3))
    assert result['success'] and not cleric.concentration, result
    zone = zones.find(gm.map_data, 'Glaubenswächter', cleric.name)
    assert zone and zone['damage'] == '20'
    for foe in foes[:3]:
        gm.zone_triggers(foe, 'start', FixedRng(1))
    assert [f.hp for f in foes[:3]] == [180, 180, 180]
    assert zones.find(gm.map_data, 'Glaubenswächter', cleric.name) is None


def test_guardian_damage_survives_save_and_load():
    raw = {'spell': 'Glaubenswächter', 'center': [3, 3], 'tiles': [[3, 3]], 'damage': '20', 'dealt': 40}
    zone = zones.normalize_zone(raw, 8, 12)
    assert zone['damage'] == '20' and zone['dealt'] == 40


# -- Arkanes Schwert, Arkane Hand -------------------------------------------------------------------------
def test_arcane_sword_strikes_now_and_again_as_a_bonus_action():
    mage = wizard(13, 'Arkanes Schwert')
    gob = target(hp=200)
    gm = session((mage, (0, 0)), (gob, (4, 6)))
    result = gm.cast_spell_action(mage.name, 'Arkanes Schwert', 7, (4, 6), rng=FixedRng(15))
    assert result['success'] and gob.hp == 200 - 30, result
    assert mage.concentration['spell'] == 'Arkanes Schwert'
    assert any(e.get('spell') == 'Arkanes Schwert' for e in mage.active_effects)
    assert 'Bonusaktion in späteren Zügen' in spells.summary(mage, 'Arkanes Schwert', 7)


def test_arcane_hand_fist_grows_with_the_slot():
    mage = wizard(13, 'Arkane Hand')
    assert spells.build(mage, 'Arkane Hand', 5)['damage'] == '4d8'
    assert spells.build(mage, 'Arkane Hand', 7)['damage'] == '8d8'


# -- Speichern und Anzeige --------------------------------------------------------------------------------
def test_summon_marker_survives_save_and_load():
    druid = wizard(5, 'Tiere herbeizaubern')
    gm = session((druid, (0, 0)), (target(), (7, 11)))
    assert gm.cast_spell_action(druid.name, 'Tiere herbeizaubern', 3, (2, 2), option='Giant Boar')['success']
    boar = summoned(gm)[0]
    copy = Enemy.from_dict(boar.to_dict())
    assert copy.summon == {'spell': 'Tiere herbeizaubern', 'by': druid.name} and copy.faction == ALLY
    assert summons.normalize({'spell': 'x' * 61}) == {}
    assert summons.normalize({'spell': 'Treuer Hund', 'untouchable': True, 'by': 3}) == {
        'spell': 'Treuer Hund', 'untouchable': True}


def test_custom_summons_borrow_fitting_pictures_and_long_durations_read_well():
    from core import appearance, conditions
    assert appearance.enemy_sprite('Treuer Hund #1') == appearance.enemy_sprite('Mastiff')
    assert appearance.enemy_sprite('Gegenstand #3') == appearance.enemy_sprite('Flying Sword')
    assert conditions.rounds_text(3) == '3 Runden' and conditions.rounds_text(100) == '10 Minuten'
    assert conditions.rounds_text(4800) == '8 Stunden' and conditions.rounds_text(600) == '1 Stunde'
    assert zones.label({'spell': 'Glaubenswächter', 'rounds': 4800}) == 'Glaubenswächter (8 Stunden)'


def test_summon_texts():
    druid = wizard(9, 'Tiere herbeizaubern', 'Tote beleben', 'Treuer Hund', 'Glaubenswächter')
    text = spells.summary(druid, 'Tiere herbeizaubern', 5)
    assert 'Verbündete' in text and '2-fache Anzahl' in text and 'Konzentration' in text
    assert 'Schreckenswolf (Dire Wolf)' in text
    assert 'Wirkzeit 1 Minute' in spells.summary(druid, 'Tote beleben', 3)
    assert 'unangreifbar' in spells.summary(druid, 'Treuer Hund', 4)
    assert 'höchstens 60 Schaden' in spells.summary(druid, 'Glaubenswächter', 4)
