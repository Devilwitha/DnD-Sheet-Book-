"""Gifte, Krankheiten und Wahnsinn nach SRD 5.1 (core/afflictions.py, core/game_afflictions.py): Rettungswürfe,
Zustände während der Vergiftung, Gift auf der Waffe und als Dampf, Krankheitsverlauf über lange Rasten, die
Wahnsinnstabellen und ihre Heilung."""
from core import afflictions, combat, conditions, items
from core.character import Character
from tests.test_class_features import FixedRng, goblin, hero, session
from utils import formats


def test_damage_poisons_halve_on_a_success_and_drow_poison_puts_to_sleep_until_damage():
    kira, gob = hero(), goblin()
    gm = session((kira, (2, 2)), (gob, (2, 3)))
    assert gm.afflict('Goblin #1', 'poison', 'Wyverngift', FixedRng(1))['success']
    assert gob.hp == 40 - 7  # 7W6, alles Einsen
    gm.afflict('Goblin #1', 'poison', 'Wyverngift', FixedRng(None))
    assert gob.hp == 33 - 21  # Erfolg: die Hälfte von 42
    other = goblin('Goblin #2')
    gm.enemies.append(other)
    gm.map_data['tiles'][(3, 3)]['object'] = 'Goblin #2'
    text = gm.afflict('Goblin #2', 'poison', 'Drowgift', FixedRng(1))['text']
    assert conditions.has(other, 'poisoned') and conditions.has(other, 'unconscious'), text
    assert 'Vergiftet + Bewusstlos (1 Stunde)' in conditions.labels(other)
    gm.after_damage(other, 2)  # Schaden weckt, vergiftet bleibt er
    assert conditions.has(other, 'poisoned') and not conditions.has(other, 'unconscious')


def test_crawler_mucus_paralyzes_while_poisoned_and_a_save_or_restoration_ends_both():
    kira = hero()
    gm = session((kira, (2, 2)))
    gm.afflict('Kira', 'poison', 'Kriecherschleim', FixedRng(1))
    assert conditions.has(kira, 'paralyzed') and conditions.has(kira, 'incapacitated')
    assert not conditions.can_act(kira)
    gm.end_of_turn_effects(kira, FixedRng(20))
    assert not conditions.has(kira, 'poisoned') and not conditions.has(kira, 'paralyzed')
    gm.afflict('Kira', 'poison', 'Kriecherschleim', FixedRng(1))
    assert combat.cure(kira, ('paralyzed', 'blinded', 'poisoned'), one=True) == 'Vergiftet endet'
    assert not conditions.has(kira, 'paralyzed')  # die Lähmung kam vom Gift


def test_burnt_othur_fumes_hurt_every_turn_until_three_saves_succeed():
    gob = goblin()
    gm = session((gob, (2, 3)))
    gm.afflict('Goblin #1', 'poison', 'Brennender Othurrauch', FixedRng(1))
    assert gob.hp == 37 and conditions.has(gob, 'venom')
    gm.end_of_turn_effects(gob, FixedRng(1))
    assert gob.hp == 36  # 1W6 für den Fehlschlag
    for _ in range(3):
        gm.end_of_turn_effects(gob, FixedRng(20))
    assert not conditions.has(gob, 'venom') and gob.hp == 36
    gm.afflict('Goblin #1', 'poison', 'Brennender Othurrauch', FixedRng(1))
    assert combat.cure(gob, ('poisoned',)) == 'Vergiftung endet'  # Gift neutralisiert


def test_long_poisons_run_out_over_rests_and_travel():
    kira = hero()
    gm = session((kira, (2, 2)))
    gm.afflict('Kira', 'poison', 'Ätheressenz', FixedRng(1))
    assert conditions.has(kira, 'unconscious')
    kira.long_rest()  # acht Stunden
    assert not conditions.has(kira, 'poisoned')
    gm.afflict('Kira', 'poison', 'Assassinenblut', FixedRng(1))
    kira.long_rest()
    assert 'Vergiftet (16 Stunden)' in conditions.labels(kira)
    gm.afflict('Kira', 'poison', 'Wahrheitsserum', FixedRng(1))
    kira.short_rest(0)  # eine Stunde
    assert not conditions.has(kira, 'poisoned')
    gm.afflict('Kira', 'poison', 'Torpor', FixedRng(1))
    assert conditions.has(kira, 'incapacitated') and 'Stunde' in conditions.labels(kira)[0]


def test_a_poisoned_weapon_delivers_the_poison_on_the_next_hit():
    kira, gob = hero(weapon='Kurzschwert'), goblin()
    items.add_to_inventory(kira, items.new_entry('Schlangengift'))
    gm = session((kira, (2, 2)), (gob, (2, 3)))
    index = next(i for i, e in enumerate(kira.inventory) if e['name'] == 'Schlangengift')
    result = gm.use_item_action('Kira', index, None)
    assert result['success'] and gm.weapon_coat(kira)['hits'] == 1, result
    assert not any(e['name'] == 'Schlangengift' for e in kira.inventory) and not gm.action_ready()
    assert formats.validate_character(kira.to_dict())['active_effects'][0]['poison'] == 'Schlangengift'
    outcome = gm.handle_attack('Kira', 'Goblin #1', attack_roll=25, damage_roll=5, dm_override=True,
                               rng=FixedRng(None))
    assert outcome['hit'] and gob.hp == 40 - 5 - 9  # Erfolg: die Hälfte von 3W6 = 18
    assert gm.weapon_coat(kira) is None
    gm.handle_attack('Kira', 'Goblin #1', attack_roll=25, damage_roll=5, dm_override=True, rng=FixedRng(None))
    assert gob.hp == 21  # ohne Gift
    archer = hero('Pia', weapon='Kurzbogen')
    items.add_to_inventory(archer, items.new_entry('Einfaches Gift (Phiole)'))
    gm2 = session((archer, (2, 2)))
    gm2.use_item_action('Pia', len(archer.inventory) - 1, None)
    assert gm2.weapon_coat(archer)['hits'] == 3  # drei Geschosse
    brute = hero('Bo', weapon='Kriegshammer')
    items.add_to_inventory(brute, items.new_entry('Wyverngift'))
    gm3 = session((brute, (2, 2)))
    assert not gm3.use_item_action('Bo', len(brute.inventory) - 1, None)['success']  # nur Stich und Hieb


def test_inhaled_poison_fills_the_square_next_to_the_user():
    kira, gob = hero(), goblin()
    items.add_to_inventory(kira, items.new_entry('Bosheit'))
    gm = session((kira, (2, 2)), (gob, (2, 3)))
    index = len(kira.inventory) - 1
    assert not gm.use_item_action('Kira', index, (2, 6))['success']  # nur ein Feld daneben
    result = gm.use_item_action('Kira', index, (2, 3), rng=FixedRng(1))
    assert result['success'] and conditions.has(gob, 'poisoned') and conditions.has(gob, 'blinded'), result
    immune = goblin('Skelett', creature='undead', condition_immune=['poisoned'])
    gm.enemies.append(immune)
    gm.map_data['tiles'][(3, 3)]['object'] = 'Skelett'
    assert 'wird nicht vergiftet (Immunität)' in gm.afflict('Skelett', 'poison', 'Bosheit', FixedRng(1))['text']


def test_sewer_plague_incubates_then_drains_and_a_good_save_cures_it():
    kira = hero()
    gm = session((kira, (2, 2)))
    assert gm.afflict('Kira', 'disease', 'sewer', FixedRng(1))['success']
    assert conditions.labels(kira) == ['Krank: Kanalpest (noch ohne Anzeichen)']
    kira.hit_points = 4
    kira.long_rest()
    assert conditions.exhaustion(kira) == 1 and kira.hit_points == 4  # keine TP aus der Rast
    assert 'Kanalpest bricht aus' in kira.last_rest_notes[0]
    healed = kira.short_rest(1)
    assert healed <= (10 + 2) // 2  # Trefferwürfel heilen nur halb
    notes = afflictions.disease_after_rest(kira, FixedRng(1))
    assert conditions.exhaustion(kira) == 2 and 'steigt auf 2' in notes[0]
    afflictions.disease_after_rest(kira, FixedRng(20))
    notes = afflictions.disease_after_rest(kira, FixedRng(20))
    assert afflictions.disease_of(kira) is None and conditions.exhaustion(kira) == 0, notes
    assert 'Kanalpest ist überstanden' in notes[0]


def test_cackle_fever_keeps_exhaustion_laughs_on_damage_and_can_end_in_madness():
    gnome = Character('Fips', 'Gnom', 'Magier')
    gnome.initialize_character()
    kira = hero()
    gm = session((kira, (2, 2)), (gnome, (2, 4)))
    assert not gm.afflict('Fips', 'disease', 'cackle', FixedRng(1))['success']  # Gnome sind immun
    gm.afflict('Kira', 'disease', 'cackle', FixedRng(1))
    assert conditions.exhaustion(kira) == 1
    kira.long_rest()
    assert conditions.exhaustion(kira) == 1  # die Rast senkt sie nicht
    before = kira.hit_points
    gm.affliction_after_damage(kira, FixedRng(1))
    assert conditions.has(kira, 'incapacitated') and kira.hit_points == before - 1
    gm.end_of_turn_effects(kira, FixedRng(20))
    assert not conditions.has(kira, 'incapacitated')
    for _ in range(2):
        afflictions.disease_after_rest(kira, FixedRng(1))
    notes = afflictions.disease_after_rest(kira, FixedRng(1))
    assert afflictions.disease_of(kira) is None and conditions.has(kira, 'mad'), notes
    assert 'unbefristet' in conditions.labels(kira)[-1]


def test_sight_rot_worsens_to_blindness_and_magic_heals_it():
    kira, gob = hero(weapon='Langschwert'), goblin()
    gm = session((kira, (2, 2)), (gob, (2, 3)))
    gm.afflict('Kira', 'disease', 'sight', FixedRng(1))
    assert afflictions.sight_penalty(kira) == 0
    kira.long_rest()
    assert afflictions.sight_penalty(kira) == 1
    outcome = gm.handle_attack('Kira', 'Goblin #1', dm_override=True, rng=FixedRng(10))
    assert 'Augenfäule −1' in outcome['roll_detail'], outcome
    for _ in range(4):
        afflictions.disease_after_rest(kira)
    assert conditions.has(kira, 'blinded') and afflictions.sight_penalty(kira) == 0
    assert combat.cure(kira, ('blinded', 'deafened', 'feebleminded', 'diseased')) == 'Krank endet'
    assert not conditions.has(kira, 'blinded')


def test_madness_tables_set_conditions_and_restoration_cures_what_it_may():
    kira, gob = hero(), goblin()
    gm = session((kira, (2, 2)), (gob, (2, 3)))
    text = afflictions.madden(kira, afflictions.SHORT, FixedRng(3), die=85)
    assert conditions.has(kira, 'stunned') and 'Ist betäubt.' in text and '3 Minuten' in text
    assert conditions.labels(kira) == ['Wahnsinn (kurzzeitig) + Betäubt (3 Minuten)']
    afflictions.madden(kira, afflictions.SHORT, FixedRng(3), die=10)
    assert conditions.has(kira, 'paralyzed')
    gm.after_damage(kira, 1)
    assert not conditions.has(kira, 'mad')  # Schaden beendet den Rückzug in den Geist
    afflictions.madden(kira, afflictions.LONG, FixedRng(3), die=70)  # Zittern
    adv, dis = conditions.attack_mode(kira, gob)
    assert any('Zittern' in d for d in dis) and conditions.save_effect(kira, 'Geschicklichkeit') == 'disadvantage'
    assert conditions.labels(kira)[0].endswith('(30 Stunden)')
    afflictions.madden(kira, afflictions.LONG, FixedRng(3), die=93)  # stumm
    kira.spells = {'0': ['Feuerpfeil']} if isinstance(getattr(kira, 'spells', None), dict) else kira.spells
    assert afflictions.madness_flag(kira) == 'mute'
    assert combat.cure(kira, ('paralyzed', conditions.BRIEF_MADNESS), one=True) == 'Wahnsinn endet'
    afflictions.madden(kira, afflictions.INDEFINITE, FixedRng(3), die=60)
    assert combat.cure(kira, (conditions.BRIEF_MADNESS,)) == ''  # Kleine Wiederherstellung reicht nicht
    assert combat.cure(kira, ('mad', 'exhaustion'), one=True) == 'Wahnsinn endet'  # Mächtige Wiederherstellung


def test_lay_on_hands_neutralizes_a_poison_for_five_points():
    paladin, kira = hero('Ser Ada', cls='Paladin', level=2), hero()
    gm = session((paladin, (2, 2)), (kira, (2, 3)))
    gm.afflict('Kira', 'poison', 'Bosheit', FixedRng(1))
    pool = __import__('core.class_features', fromlist=['x']).resource_left(paladin, 'lay_on_hands')
    result = gm.use_feature('Ser Ada', 'lay_on_hands', 1, (2, 3))
    assert result['success'] and not conditions.has(kira, 'poisoned') and not conditions.has(kira, 'blinded'), result
    from core import class_features as cf
    assert cf.resource_left(paladin, 'lay_on_hands') == pool - 5


def test_affliction_entries_survive_saving_and_cannot_be_set_bare():
    kira = hero()
    afflictions.infect(kira, 'sight', save=False)
    afflictions.madden(kira, afflictions.LONG, FixedRng(2), die=64)
    restored = Character.from_dict(formats.validate_character(kira.to_dict()))
    assert conditions.labels(restored) == conditions.labels(kira)
    assert conditions.normalize([{'key': 'diseased', 'rounds': 0}]) == []  # ohne Krankheit ungültig
    assert conditions.apply_selection([], {'diseased', 'mad', 'prone'}) == [{'key': 'prone', 'rounds': 0}]
    kept = conditions.apply_selection(conditions.entries(kira), {'diseased'})
    assert kept[0]['disease'] == 'sight' and len(kept) == 1  # Wahnsinn im Dialog beendet
