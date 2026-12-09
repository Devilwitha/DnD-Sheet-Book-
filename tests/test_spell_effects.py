"""Zauber mit eigener Kartenwirkung: Schlaf, Befehl, Segen und Schild des Glaubens."""
from core import class_features as cf
from core import combat, conditions, spells
from core.character import Character
from core.enemy import ALLY
from tests.test_spells_in_combat import FixedRng, caster, goblin, session


class Dice:
    """Feste Würfe nacheinander (danach immer die Untergrenze)."""

    def __init__(self, *values):
        self.values = list(values)

    def randint(self, a, b):
        return max(a, min(b, self.values.pop(0))) if self.values else a


# -- Schlaf ------------------------------------------------------------------------------
def test_sleep_puts_the_weakest_creatures_to_sleep_first():
    wizard = caster(spells_known={1: ['Schlaf']})
    weak, mid, strong = goblin('Goblin #1', hp=5), goblin('Goblin #2', hp=7), goblin('Ork', hp=15)
    gm = session((wizard, (0, 0)), (weak, (3, 6)), (mid, (3, 7)), (strong, (4, 6)))
    result = gm.cast_spell_action(wizard.name, 'Schlaf', 1, (3, 6), rng=Dice(3, 3, 3, 3, 3))  # 5W8 = 15
    assert result['success'], result
    notes = {r['name']: r['note'] for r in result['results']}
    assert notes == {'Goblin #1': 'schläft ein', 'Goblin #2': 'schläft ein', 'Ork': 'bleibt wach'}
    assert conditions.has(weak, 'unconscious') and conditions.has(mid, 'prone')
    assert not conditions.has(strong, 'unconscious')
    assert 'Schlaf-Würfel: 15 TP' in result['text']
    assert wizard.current_spell_slots['1'] == 1 and gm.turn_action_state['attacks_left'] == 0
    # Schlafende handeln nicht, Treffer gegen sie aus 1,5 m sind kritisch
    assert not conditions.can_act(weak) and conditions.auto_critical(weak, 1)


def test_sleep_skips_elves_undead_and_the_charm_immune_and_upcasts():
    wizard = caster(spells_known={1: ['Schlaf']})
    wizard.current_spell_slots['2'] = 1
    elf = caster('Elva', 'Kämpfer')
    elf.race = 'Elf (Waldelf)'
    elf.hit_points = 3
    zombie = goblin('Zombie', hp=4, creature='undead')
    gm = session((wizard, (0, 0)), (elf, (3, 5)), (zombie, (3, 6)), (goblin('Goblin #1', hp=7), (3, 7)))
    result = gm.cast_spell_action(wizard.name, 'Schlaf', 2, (3, 6), rng=FixedRng(1))  # 7W8 mit lauter Einsen = 7
    notes = {r['name']: r['note'] for r in result['results']}
    assert notes['Elva'] == notes['Zombie'] == 'keine Wirkung'
    assert notes['Goblin #1'] == 'schläft ein'
    assert spells.build(wizard, 'Schlaf', 2)['pool'] == '7d8'
    assert 'schläfert Kreaturen mit zusammen 5W8 TP ein' in spells.summary(wizard, 'Schlaf')


def test_damage_wakes_a_sleeper_who_stays_prone():
    wizard = caster(spells_known={1: ['Schlaf']})
    fighter = caster('Kira', 'Kämpfer', Stärke=16)
    sleeper = goblin('Goblin #1', hp=7)
    gm = session((wizard, (0, 0)), (fighter, (7, 11)), (sleeper, (3, 6)))
    gm.cast_spell_action(wizard.name, 'Schlaf', 1, (3, 6), rng=FixedRng(8))
    assert conditions.has(sleeper, 'unconscious') and not conditions.has(fighter, 'unconscious')
    gm.map_data['tiles'][(7, 11)]['object'] = None  # Kira kommt außerhalb der Kugel heran
    gm.map_data['tiles'][(3, 5)]['object'] = 'Kira'
    sleeper.hp = 30  # überlebt den Treffer
    gm.current_turn_index = 1
    gm.start_next_turn()
    result = gm.handle_attack('Kira', 'Goblin #1', natural_roll=12)
    assert result.get('hit'), result
    assert not conditions.has(sleeper, 'unconscious') and conditions.has(sleeper, 'prone')


# -- Befehl ------------------------------------------------------------------------------
def test_command_grovel_knocks_prone_and_costs_the_next_turn():
    cleric = caster('Brom', 'Kleriker', spells_known={1: ['Befehl']})
    target = goblin('Goblin #1', hp=20)
    gm = session((cleric, (0, 0)), (target, (0, 4)))
    result = gm.cast_spell_action(cleric.name, 'Befehl', 1, (0, 4), rng=FixedRng(2))
    assert result['success'] and result['conditions'] == ['Goblin #1']
    assert conditions.has(target, 'prone') and not conditions.can_act(target)
    gm.end_turn() if hasattr(gm, 'end_turn') else None
    gm.current_turn_index = 1
    gm.start_next_turn()
    assert gm.turn_action_state['attacks_left'] == 0 and gm.turn_action_state['movement_left'] == 0
    conditions.end_of_turn(target)
    assert conditions.can_act(target) and not conditions.has(target, 'prone')
    zombie = goblin('Zombie', hp=20, creature='undead')
    gm = session((cleric, (0, 0)), (zombie, (0, 4)))
    cleric.current_spell_slots['1'] = 2
    result = gm.cast_spell_action(cleric.name, 'Befehl', 1, (0, 4), rng=FixedRng(2))
    assert result['results'][0]['note'] == 'keine Wirkung' and not conditions.has(zombie, 'prone')


# -- Segen -------------------------------------------------------------------------------
def test_bless_reaches_the_three_allies_nearest_the_chosen_tile():
    cleric = caster('Brom', 'Kleriker', spells_known={1: ['Segen']})
    a, b, c = caster('Kira', 'Kämpfer'), caster('Lia', 'Schurke'), caster('Tam', 'Barbar')
    foe = goblin()
    gm = session((cleric, (0, 0)), (a, (0, 2)), (b, (1, 2)), (c, (5, 5)), (foe, (0, 3)))
    result = gm.cast_spell_action(cleric.name, 'Segen', 1, (0, 2), rng=FixedRng(1))
    assert result['success'], result
    blessed = sorted(r['name'] for r in result['results'])
    assert blessed == ['Brom', 'Kira', 'Lia']  # Tam steht am weitesten weg, der Goblin ist kein Verbündeter
    assert cf.effect(a, cf.BLESSED)['by'] == 'Brom' and cf.effect(c, cf.BLESSED) is None
    assert cleric.concentration['spell'] == 'Segen'
    assert 'Segen' in cf.status_labels(a)
    cleric.current_spell_slots['2'] = 1
    assert spells.build(cleric, 'Segen', 2)['targets'] == 4


def test_bless_adds_a_d4_to_attacks_and_saves_and_ends_with_concentration():
    cleric = caster('Brom', 'Kleriker', spells_known={1: ['Segen']})
    fighter = caster('Kira', 'Kämpfer', Stärke=16)
    foe = goblin('Goblin #1', hp=40)
    gm = session((cleric, (0, 0)), (fighter, (0, 1)), (foe, (0, 2)))
    gm.cast_spell_action(cleric.name, 'Segen', 1, (0, 1), rng=FixedRng(1))
    gm.current_turn_index = 1
    gm.start_next_turn()
    result = gm.handle_attack('Kira', 'Goblin #1', rng=Dice(10, 3, 1, 1))
    assert '| Segen +3 = ' in result['roll_detail']
    save = combat.roll_save(fighter, 'Weisheit', 30, Dice(10, 4))
    assert 'Segen +4' in save['note'] and save['total'] == 10 + combat.save_bonus(fighter, 'Weisheit') + 4
    gm.end_concentration(cleric, 'Test')
    assert cf.effect(fighter, cf.BLESSED) is None
    assert 'Segen' not in combat.roll_save(fighter, 'Weisheit', 5, Dice(10, 4))['note']


def test_bless_turns_a_near_miss_death_save_into_a_success():
    from core import rules
    hero = caster('Kira', 'Kämpfer')
    hero.hit_points = 0
    cf.add_spell_buff(hero, cf.BLESSED, 'Segen', 'Brom', 10)
    result = rules.death_save(hero, roll=8, rng=Dice(2))
    assert result['successes'] == 1 and 'Segen' in result['message']
    assert rules.death_save(hero, roll=1, rng=Dice(4))['failures'] == 2  # natürliche 1 bleibt


# -- Schild des Glaubens --------------------------------------------------------------------
def test_shield_of_faith_raises_armor_class_for_heroes_and_allies():
    cleric = caster('Brom', 'Kleriker', spells_known={1: ['Schild des Glaubens']})
    fighter = caster('Kira', 'Kämpfer')
    wolf = goblin('Wolf', hp=11, creature='beast')
    wolf.faction = ALLY
    gm = session((cleric, (0, 0)), (fighter, (0, 2)), (wolf, (1, 1)))
    before = fighter.armor_class
    result = gm.cast_spell_action(cleric.name, 'Schild des Glaubens', 1, (0, 2), rng=FixedRng(1))
    assert result['success'] and [r['name'] for r in result['results']] == ['Kira']
    assert fighter.armor_class == before + 2 and combat.armor_class(fighter) == before + 2
    assert gm.turn_action_state.get('bonus_used') and gm.action_ready()  # Bonusaktion
    gm.end_concentration(cleric, 'Test')
    assert fighter.armor_class == before
    cleric.current_spell_slots['1'] = 2
    gm.turn_action_state['bonus_used'] = False
    gm.cast_spell_action(cleric.name, 'Schild des Glaubens', 1, (1, 1), rng=FixedRng(1))
    assert combat.armor_class(wolf) == wolf.armor_class + 2


def test_buffs_survive_saving_and_loading_the_character():
    hero = caster('Kira', 'Kämpfer')
    cf.add_spell_buff(hero, cf.SHIELD_OF_FAITH, 'Schild des Glaubens', 'Brom', 100)
    data = hero.to_dict()
    from utils.formats import validate_character
    clean = validate_character(data) if callable(validate_character) else data
    again = Character.from_dict(clean)
    entry = cf.effect(again, cf.SHIELD_OF_FAITH)
    assert entry and entry['spell'] == 'Schild des Glaubens' and entry['by'] == 'Brom'
    assert cf.end_spell_buffs(again, 'Schild des Glaubens', 'Brom') == ['Schild des Glaubens']
