"""Zauber auf der Karte, Gruppe 4: mächtige Angriffs- und Kontrollzauber (zweite Schadensart, Kettenblitz,
Machtworte, Göttliches Wort, Farbenstrahl, Auflösen, Verletzen, Schaden bei neuen Rettungswürfen, Fleisch zu Stein,
Prismatischer Strahl, Wegstoßen, Strahl der Entkräftung, Schwachsinn, Augenbiss, Tanz)."""
from core import combat, conditions, spells
from tests.test_spells_in_combat import FixedRng, caster, goblin, session


def learn(char, *names):
    char.spells = {}
    for name in names:
        char.spells.setdefault(spells.spell_level(name), []).append(name)
    return char


def wizard(level, *names, **abilities):
    return learn(caster(level=level, **abilities), *names)


# -- Zweite Schadensart -------------------------------------------------------------------------
def test_ice_storm_deals_bludgeoning_and_cold_and_resistance_halves_only_the_cold():
    mage = wizard(7, 'Eissturm')
    plain = goblin('Goblin #1', hp=60, saves={'Geschicklichkeit': -10})
    frosty = goblin('Goblin #2', hp=60, saves={'Geschicklichkeit': -10}, resist=['Kälte'])
    gm = session((mage, (0, 0)), (plain, (4, 6)), (frosty, (4, 7)))
    result = gm.cast_spell_action(mage.name, 'Eissturm', 4, (4, 6), rng=FixedRng(2))
    assert result['success'], result
    damage = {r['name']: r['damage'] for r in result['results']}
    assert damage == {'Goblin #1': 4 + 8, 'Goblin #2': 4 + 4}  # 2W8 Wucht + 4W6 Kälte (mit Resistenz halbiert)


def test_flame_strike_summary_names_both_damage_types():
    text = spells.summary(caster('Brom', 'Kleriker', level=9), 'Flammenschlag', 5)
    assert '4W6 Feuer + 4W6 Gleißend (halb bei Erfolg)' in text
    assert spells.build(caster('Brom', 'Kleriker', level=11), 'Flammenschlag', 6)['damage'] == '5d6'


# -- Kettenblitz --------------------------------------------------------------------------------
def test_chain_lightning_leaps_to_the_three_nearest_foes_around_the_first_target():
    mage = wizard(11, 'Kettenblitz')
    first = goblin('Goblin #1', hp=60, saves={'Geschicklichkeit': -10})
    near = [goblin(f'Goblin #{i}', hp=60, saves={'Geschicklichkeit': -10}) for i in (2, 3, 4)]
    far = goblin('Goblin #5', hp=60, saves={'Geschicklichkeit': -10})
    friend = caster('Kira', 'Kämpfer')
    gm = session((mage, (0, 0)), (first, (0, 6)), (near[0], (0, 8)), (near[1], (2, 6)), (near[2], (4, 10)),
                 (far, (7, 11)), (friend, (1, 6)))
    result = gm.cast_spell_action(mage.name, 'Kettenblitz', 6, (0, 6), rng=FixedRng(2))
    assert result['success'], result
    hit = {r['name']: r['damage'] for r in result['results']}
    assert hit == {'Goblin #1': 20, 'Goblin #2': 20, 'Goblin #3': 20, 'Goblin #4': 20}  # 10W8, nicht Kira oder #5
    assert spells.build(wizard(13, 'Kettenblitz'), 'Kettenblitz', 7)['chain'] == 4
    assert 'springt auf bis zu 3 weitere Gegner' in spells.summary(mage, 'Kettenblitz', 6)


# -- Machtworte und Göttliches Wort ---------------------------------------------------------------
def test_power_word_kill_slays_at_100_hp_or_less_without_a_save():
    mage = wizard(17, 'Machtwort: Tod')
    weak = goblin('Oger', hp=100)
    strong = goblin('Riese', hp=101)
    gm = session((mage, (0, 0)), (weak, (0, 3)), (strong, (0, 5)))
    result = gm.cast_spell_action(mage.name, 'Machtwort: Tod', 9, (0, 3), rng=FixedRng(1))
    assert result['success'] and result['defeated'] == ['Oger'] and weak not in gm.enemies
    assert 'Oger: stirbt' in result['text']
    mage.current_spell_slots['9'] = 1
    result = gm.cast_spell_action(mage.name, 'Machtwort: Tod', 9, (0, 5), rng=FixedRng(1), dm_override=True)
    assert result['success'] and strong.hp == 101
    assert 'Riese: keine Wirkung (mehr als 100 TP)' in result['text']


def test_power_word_kill_on_a_hero_means_death():
    mage = wizard(17, 'Machtwort: Tod')
    victim = caster('Kira', 'Kämpfer')
    gm = session((mage, (0, 0)), (victim, (0, 2)))
    result = gm.cast_spell_action(mage.name, 'Machtwort: Tod', 9, (0, 2), rng=FixedRng(1))
    assert result['success'] and victim.hit_points == 0
    assert victim.death_saves['failures'] == 3 and result['results'][0]['death_status'] == 'dead'


def test_power_word_stun_stuns_until_a_constitution_save_succeeds():
    mage = wizard(15, 'Machtwort: Betäubung')
    brute = goblin('Oger', hp=150, saves={'Konstitution': 30})
    gm = session((mage, (0, 0)), (brute, (0, 3)))
    result = gm.cast_spell_action(mage.name, 'Machtwort: Betäubung', 8, (0, 3), rng=FixedRng(1))
    assert result['success'] and result['conditions'] == ['Oger']
    assert conditions.has(brute, 'stunned') and not conditions.can_act(brute)
    gm.end_of_turn_effects(brute)
    assert not conditions.has(brute, 'stunned')
    giant = goblin('Riese', hp=151)
    gm = session((mage, (0, 0)), (giant, (0, 3)))
    mage.current_spell_slots['8'] = 1
    result = gm.cast_spell_action(mage.name, 'Machtwort: Betäubung', 8, (0, 3), rng=FixedRng(1))
    assert not conditions.has(giant, 'stunned') and 'mehr als 150 TP' in result['text']


def test_divine_word_works_by_hit_points_on_a_failed_charisma_save():
    cleric = learn(caster('Brom', 'Kleriker', level=13), 'Göttliches Wort')
    foes = [goblin(f'Goblin #{hp}', hp=hp, saves={'Charisma': -10}) for hp in (15, 25, 35, 45, 60)]
    gm = session((cleric, (3, 3)), *[(f, (3, 4 + i)) for i, f in enumerate(foes)])
    result = gm.cast_spell_action(cleric.name, 'Göttliches Wort', 7, None, rng=FixedRng(1))
    assert result['success'], result
    assert gm.turn_action_state['bonus_used'] and foes[0] not in gm.enemies
    assert 'Goblin #15' in result['defeated']
    assert {k for k in ('blinded', 'deafened', 'stunned') if conditions.has(foes[1], k)} == {'blinded', 'deafened',
                                                                                              'stunned'}
    assert conditions.has(foes[2], 'blinded') and not conditions.has(foes[2], 'stunned')
    assert conditions.has(foes[3], 'deafened') and not conditions.has(foes[3], 'blinded')
    assert not conditions.entries(foes[4]) and 'Goblin #60: keine Wirkung (mehr als 50 TP)' in result['text']


# -- Farbenstrahl ---------------------------------------------------------------------------------
def test_color_spray_blinds_the_weakest_creatures_in_the_cone_first():
    mage = wizard(1, 'Farbenstrahl')
    a, b, c = (goblin(f'Goblin #{hp}', hp=hp) for hp in (10, 15, 20))
    gm = session((mage, (0, 0)), (c, (0, 1)), (a, (0, 2)), (b, (0, 3)))
    result = gm.cast_spell_action(mage.name, 'Farbenstrahl', 1, (0, 3), rng=FixedRng(5))  # 6W10 = 30 TP
    assert result['success'], result
    assert conditions.has(a, 'blinded') and conditions.has(b, 'blinded') and not conditions.has(c, 'blinded')
    assert '(TP-Würfel: 30 TP)' in result['text'] and 'Goblin #20: nicht betroffen' in result['text']
    conditions.end_of_turn(a)
    assert not conditions.has(a, 'blinded')  # bis zum Ende seines nächsten Zugs


# -- Auflösen und Verletzen ---------------------------------------------------------------------
def test_disintegrate_turns_a_creature_at_zero_hp_to_dust_and_misses_on_a_save():
    mage = wizard(11, 'Auflösen')
    gob = goblin('Goblin #1', hp=30, saves={'Geschicklichkeit': -10})
    hero = caster('Kira', 'Kämpfer')
    hero.hit_points = 20
    gm = session((mage, (0, 0)), (gob, (0, 3)), (hero, (2, 2)))
    result = gm.cast_spell_action(mage.name, 'Auflösen', 6, (0, 3), rng=FixedRng(1))  # 10W6+40 = 50
    assert result['defeated'] == ['Goblin #1'] and 'zu Staub zerfallen' in result['text']
    mage.current_spell_slots['6'] = 1
    result = gm.cast_spell_action(mage.name, 'Auflösen', 6, (2, 2), rng=FixedRng(1), dm_override=True)
    assert hero.hit_points == 0 and hero.death_saves['failures'] == 3
    lucky = goblin('Goblin #2', hp=30, saves={'Geschicklichkeit': 30})
    gm = session((mage, (0, 0)), (lucky, (0, 3)))
    mage.current_spell_slots['6'] = 1
    gm.cast_spell_action(mage.name, 'Auflösen', 6, (0, 3), rng=FixedRng(1))
    assert lucky.hp == 30


def test_harm_never_drops_the_target_below_one_hit_point():
    cleric = learn(caster('Brom', 'Kleriker', level=11), 'Verletzen')
    gob = goblin('Goblin #1', hp=30, saves={'Konstitution': -10})
    gm = session((cleric, (0, 0)), (gob, (0, 3)))
    result = gm.cast_spell_action(cleric.name, 'Verletzen', 6, (0, 3), rng=FixedRng())
    assert gob.hp == 1 and result['results'][0]['damage'] == 29 and 'nicht unter 1 TP' in result['text']


# -- Schaden bei neuen Rettungswürfen -------------------------------------------------------------
def test_phantasmal_killer_hurts_on_each_failed_save_and_ends_on_a_success():
    mage = wizard(7, 'Phantastischer Mörder')
    gob = goblin('Goblin #1', hp=40, saves={'Weisheit': -10})
    gm = session((mage, (0, 0)), (gob, (0, 5)))
    result = gm.cast_spell_action(mage.name, 'Phantastischer Mörder', 4, (0, 5), rng=FixedRng(1))
    assert result['success'] and conditions.has(gob, 'frightened') and gob.hp == 40  # kein Schaden beim Wirken
    gm.end_of_turn_effects(gob, rng=FixedRng(3))
    assert gob.hp == 40 - 12 and conditions.has(gob, 'frightened')
    gob.saves = {'Weisheit': 30}
    gm.end_of_turn_effects(gob, rng=FixedRng(3))
    assert gob.hp == 28 and not conditions.has(gob, 'frightened')
    assert spells.build(wizard(9, 'Phantastischer Mörder'), 'Phantastischer Mörder', 5)['harm'] == '5d10'


def test_a_foe_killed_by_its_own_failed_save_leaves_the_turn_order_cleanly():
    mage = wizard(7, 'Phantastischer Mörder')
    doomed = goblin('Goblin #1', hp=4, saves={'Weisheit': -10})
    other = goblin('Goblin #2', hp=40)
    gm = session((mage, (0, 0)), (doomed, (0, 5)), (other, (5, 5)))
    gm.cast_spell_action(mage.name, 'Phantastischer Mörder', 4, (0, 5), rng=FixedRng(1))
    gm.end_turn()
    assert gm.get_current_turn_info()['name'] == 'Goblin #1'
    gm.end_turn()  # 4W10 ≥ 4: der Goblin stirbt an seiner eigenen Angst
    assert doomed not in gm.enemies and gm.end_turn_outcome == 'DEFEATED'
    assert gm.get_current_turn_info()['name'] == 'Goblin #2' and gm.round_number == 1
    gm.end_turn()
    assert gm.get_current_turn_info()['name'] == mage.name and gm.round_number == 2


def test_the_last_foe_dying_at_its_turn_end_wins_the_fight():
    mage = wizard(7, 'Phantastischer Mörder')
    doomed = goblin('Goblin #1', hp=4, saves={'Weisheit': -10})
    gm = session((mage, (0, 0)), (doomed, (0, 5)))
    gm.cast_spell_action(mage.name, 'Phantastischer Mörder', 4, (0, 5), rng=FixedRng(1))
    gm.end_turn()
    assert gm.end_turn() is None and gm.end_turn_outcome == 'VICTORY' and not gm.enemies


def test_black_tentacles_grab_at_turn_start_and_crush_whoever_is_still_held():
    mage = wizard(7, 'Schwarze Tentakel')
    gob = goblin('Goblin #1', hp=40, saves={'Geschicklichkeit': -10, 'Stärke': -10})
    gm = session((mage, (0, 0)), (gob, (4, 6)))
    result = gm.cast_spell_action(mage.name, 'Schwarze Tentakel', 4, (4, 6), rng=FixedRng(2))
    assert result['success'] and gob.hp == 40 and 'die Fläche liegt auf 25 Feldern' in result['text']
    gm.start_of_turn_effects(gob, rng=FixedRng(2))
    assert gob.hp == 34 and conditions.has(gob, 'restrained')  # 3W6 und festgehalten
    gm.end_of_turn_effects(gob, rng=FixedRng(2))  # Befreien misslingt (Stärke)
    gm.zone_hits = set()
    gm.start_of_turn_effects(gob, rng=FixedRng(2))
    assert gob.hp == 28 and conditions.has(gob, 'restrained')  # festgehalten: Schaden ohne Rettungswurf


def test_flesh_to_stone_petrifies_after_three_failures_and_frees_after_three_successes():
    mage = wizard(11, 'Fleisch zu Stein')
    gob = goblin('Goblin #1', hp=40, saves={'Konstitution': -10})
    gm = session((mage, (0, 0)), (gob, (0, 3)))
    gm.cast_spell_action(mage.name, 'Fleisch zu Stein', 6, (0, 3), rng=FixedRng(1))
    assert conditions.has(gob, 'restrained')
    for _ in range(2):
        gm.end_of_turn_effects(gob)
        assert conditions.has(gob, 'restrained') and not conditions.has(gob, 'petrified')
    gm.end_of_turn_effects(gob)
    assert conditions.has(gob, 'petrified') and not conditions.has(gob, 'restrained')
    gm.end_concentration(mage, 'Test')
    assert not conditions.has(gob, 'petrified')
    stout = goblin('Goblin #2', hp=40, saves={'Konstitution': -10})
    gm = session((mage, (0, 0)), (stout, (0, 3)))
    mage.current_spell_slots['6'] = 1
    gm.cast_spell_action(mage.name, 'Fleisch zu Stein', 6, (0, 3), rng=FixedRng(1))
    stout.saves = {'Konstitution': 30}
    for _ in range(2):
        gm.end_of_turn_effects(stout)
        assert conditions.has(stout, 'restrained')
    gm.end_of_turn_effects(stout)
    assert not conditions.entries(stout)


# -- Prismatischer Strahl ------------------------------------------------------------------------
def test_prismatic_spray_rolls_a_colour_for_each_creature():
    mage = wizard(13, 'Prismatischer Strahl')
    for value, check in ((1, 'Rot'), (6, 'Indigo'), (8, 'Violett und Violett')):
        gob = goblin('Goblin #1', hp=100, saves={'Geschicklichkeit': -10})
        gm = session((mage, (0, 0)), (gob, (0, 3)))
        mage.current_spell_slots['7'] = 1
        result = gm.cast_spell_action(mage.name, 'Prismatischer Strahl', 7, (0, 5), rng=FixedRng(value))
        assert result['success'] and result['results'][0]['ray'] == check, result
        if value == 1:
            assert gob.hp == 90 and 'Goblin #1: Rot 10 Schaden' in result['text']  # 10W6 Feuer
        elif value == 6:
            assert conditions.has(gob, 'restrained') and gob.hp == 100
            assert conditions.repeat_saves(gob) == {'Prismatischer Strahl': ('Konstitution', 16)}
        else:
            assert conditions.has(gob, 'blinded')


# -- Wegstoßen -------------------------------------------------------------------------------------
def test_gust_of_wind_and_thunderwave_push_creatures_that_fail_the_save():
    mage = wizard(3, 'Windstoß', 'Donnerwelle')
    gob = goblin('Goblin #1', hp=40, saves={'Stärke': -10})
    gm = session((mage, (0, 0)), (gob, (0, 2)))
    result = gm.cast_spell_action(mage.name, 'Windstoß', 2, (0, 5), rng=FixedRng(1))
    assert result['success'] and gm.find_object_pos(gob.name) == (0, 5)
    assert 'Goblin #1: 4,5 m weggestoßen' in result['text']
    brute = goblin('Goblin #2', hp=40, saves={'Konstitution': -10})
    gm = session((mage, (0, 0)), (brute, (0, 1)))
    result = gm.cast_spell_action(mage.name, 'Donnerwelle', 1, (0, 2), rng=FixedRng(1))
    assert result['success'] and gm.find_object_pos(brute.name) == (0, 3) and brute.hp == 38


# -- Strahl der Entkräftung, Schwachsinn, Augenbiss, Tanz -------------------------------------------
def test_ray_of_enfeeblement_halves_the_targets_melee_damage():
    mage = wizard(3, 'Strahl der Entkräftung')
    gob = goblin('Goblin #1', hp=40)
    gm = session((mage, (0, 0)), (gob, (0, 1)))
    result = gm.cast_spell_action(mage.name, 'Strahl der Entkräftung', 2, (0, 1), rng=FixedRng(15))
    assert result['success'] and conditions.has(gob, 'enfeebled'), result
    hp = mage.hit_points
    outcome = gm.handle_attack(gob.name, mage.name, natural_roll=19, dm_override=True, rng=FixedRng(4))
    assert outcome['hit'] and hp - mage.hit_points == 3  # 1W6+2 = 6, halbiert


def test_feeblemind_always_hurts_and_a_feebleminded_hero_cannot_cast():
    mage = wizard(15, 'Schwachsinn', 'Feuerpfeil')
    sage = goblin('Goblin #1', hp=40, saves={'Intelligenz': 30})
    gm = session((mage, (0, 0)), (sage, (0, 3)))
    gm.cast_spell_action(mage.name, 'Schwachsinn', 8, (0, 3), rng=FixedRng(2))
    assert sage.hp == 32 and not conditions.has(sage, 'feebleminded')  # 4W6 auch beim Erfolg
    conditions.add(mage, 'feebleminded')
    gm = session((mage, (0, 0)), (sage, (0, 3)))
    result = gm.cast_spell_action(mage.name, 'Feuerpfeil', 0, (0, 3), rng=FixedRng(2))
    assert not result['success'] and 'keine Zauber' in result['reason']


def test_eyebite_puts_the_target_to_sleep_until_it_takes_damage():
    mage = wizard(11, 'Augenbiss')
    gob = goblin('Goblin #1', hp=40, saves={'Weisheit': -10})
    gm = session((mage, (0, 0)), (gob, (0, 3)))
    gm.cast_spell_action(mage.name, 'Augenbiss', 6, (0, 3), rng=FixedRng(1))
    assert conditions.has(gob, 'unconscious') and mage.concentration['spell'] == 'Augenbiss'
    gm.after_damage(gob, 3)
    assert not conditions.has(gob, 'unconscious') and conditions.has(gob, 'prone')


def test_irresistible_dance_needs_no_save_and_ends_on_a_wisdom_save():
    bard = learn(caster('Liri', 'Barde', level=11, Charisma=16), 'Unwiderstehlicher Tanz')
    gob = goblin('Goblin #1', hp=40, saves={'Weisheit': 30})
    gm = session((bard, (0, 0)), (gob, (0, 3)))
    result = gm.cast_spell_action(bard.name, 'Unwiderstehlicher Tanz', 6, (0, 3), rng=FixedRng(1))
    assert result['success'] and conditions.has(gob, 'restrained')
    gm.end_of_turn_effects(gob)
    assert not conditions.has(gob, 'restrained')


def test_stinking_cloud_keeps_concentration_for_a_minute_while_retching_lasts_a_round():
    mage = wizard(5, 'Stinkende Wolke')
    gob = goblin('Goblin #1', hp=40, saves={'Konstitution': -10})
    gm = session((mage, (0, 0)), (gob, (4, 6)))
    gm.cast_spell_action(mage.name, 'Stinkende Wolke', 3, (4, 6), rng=FixedRng(1))
    assert conditions.can_act(gob) and mage.concentration['rounds'] == spells.MINUTE  # wirkt erst zu Zugbeginn
    gm.start_of_turn_effects(gob, rng=FixedRng(1))
    assert not conditions.can_act(gob) and [e['rounds'] for e in conditions.entries(gob)] == [1]


def test_new_spell_summaries_read_well():
    mage = wizard(17, 'Machtwort: Tod', 'Phantastischer Mörder', 'Farbenstrahl', 'Windstoß')
    assert 'tötet ohne Rettungswurf bei höchstens 100 TP' in spells.summary(mage, 'Machtwort: Tod', 9)
    assert '4W10 Psychisch Schaden bei jedem misslungenen' in spells.summary(mage, 'Phantastischer Mörder', 4)
    assert 'Blind: Kreaturen mit zusammen 6W10 TP' in spells.summary(mage, 'Farbenstrahl', 1)
    assert 'stößt 4,5 m weg' in spells.summary(mage, 'Windstoß', 2)
    assert combat.describe_results('X', [{'name': 'A', 'killed': True, 'note': 'stirbt'}]) == 'X: A: stirbt.'
