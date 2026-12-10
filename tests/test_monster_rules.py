"""Gegner kämpfen nach ihrem Werteblock: Zusatzwirkungen, Präsenz, legendäre Aktionen, Zauber, Gegenzauber
(core/game_monsters.py, Daten aus enemies.json)."""
from core import conditions
from core.enemy import Enemy, enemy_from_data
from core.game_actions import passive_perception, perception_bonus
from tests.test_class_features import FixedRng, Seq, hero, session, turn_of
from tests.test_spells_in_combat import caster
from utils import formats
from utils.data_manager import ENEMY_DATA


def monster(kind, name=None):
    return enemy_from_data(name or f'{kind} #1', ENEMY_DATA[kind])


def test_stat_block_data_survives_saves_and_the_network():
    lich = monster('Lich')
    assert lich.spellcasting['slots']['9'] == 1 and any(s['name'] == 'Gegenzauber' for s in lich.spellcasting['spells'])
    assert [a['name'] for a in lich.legendary['actions']][:2] == ['Zaubertrick', 'Lähmende Berührung']
    assert lich.passive_perception == 19 and perception_bonus(lich) == 9 and 'poisoned' in lich.condition_immune
    again = Enemy.from_dict(lich.to_dict())
    assert again.spellcasting == lich.spellcasting and again.legendary == lich.legendary
    assert again.condition_immune == lich.condition_immune and again.passive_perception == 19
    dragon = monster('Adult Red Dragon')
    assert dragon.presence == {'dc': 19, 'range': 24} and dragon.stealth == 6
    attacks = formats.validate_attacks(monster('Ankheg').attacks)
    assert attacks[0]['extra'] == [{'dice': '1d6', 'type': 'Säure'}]
    assert attacks[0]['on_hit'] == [{'condition': 'grappled', 'escape': 13}]
    assert passive_perception(monster('Wolf')) == 13


def test_ghoul_claws_paralyze_on_a_failed_save_but_not_elves():
    kira = hero(level=3)
    kira.max_hit_points = kira.hit_points = 40
    ghoul = monster('Ghoul')
    gm = session((ghoul, (2, 2)), (kira, (2, 3)))
    result = gm.handle_attack(ghoul.name, kira.name, attack_name='Claws', rng=Seq(15, 2, 2, 1))
    assert result['hit'] and any('gelähmt' in n for n in result['notes'])
    entry = next(e for e in conditions.entries(kira) if e['key'] == 'paralyzed')
    assert entry['save'] == 'Konstitution' and entry['dc'] == 10 and entry['rounds'] == 10
    elf = hero('Ela', level=3)
    elf.race = 'Elf (Hochelf)'
    elf.max_hit_points = elf.hit_points = 40
    ghoul2 = monster('Ghoul', 'Ghoul #2')
    gm = session((ghoul2, (2, 2)), (elf, (2, 3)))
    gm.handle_attack(ghoul2.name, elf.name, attack_name='Claws', rng=Seq(15, 2, 2, 1))
    assert not conditions.has(elf, 'paralyzed')


def test_a_wolf_bite_knocks_prone_and_immune_monsters_shrug_poison_off():
    kira = hero()
    kira.max_hit_points = kira.hit_points = 40
    wolf = monster('Wolf')
    gm = session((wolf, (2, 2)), (kira, (2, 3)))
    gm.handle_attack(wolf.name, kira.name, rng=Seq(15, 2, 2, 1))
    assert conditions.has(kira, 'prone')
    ghoul = monster('Ghoul')
    assert gm.condition_blocked(ghoul, 'poisoned') == 'Immunität' and gm.condition_blocked(ghoul, 'prone') == ''


def test_a_constrictor_grapples_and_restrains_until_the_hero_breaks_free_or_the_snake_dies():
    kira = hero()
    kira.max_hit_points = kira.hit_points = 40
    snake = monster('Constrictor Snake')
    gm = session((snake, (2, 2)), (kira, (2, 3)))
    result = gm.handle_attack(snake.name, kira.name, attack_name='Constrict', rng=FixedRng(15))
    assert result['hit'] and conditions.has(kira, 'grappled') and conditions.has(kira, 'restrained')
    assert gm.grappled_by(kira, snake)
    gm.end_of_turn_effects(kira, FixedRng(20))  # Stärke-Rettungswurf gegen SG 14 befreit von beidem
    assert not conditions.has(kira, 'grappled') and not conditions.has(kira, 'restrained')
    gm.handle_attack(snake.name, kira.name, attack_name='Constrict', rng=FixedRng(15), dm_override=True)
    assert conditions.has(kira, 'grappled')
    conditions.add_from_spell(kira, 'blinded', 10, 'Netz', 'Stärke', 12, by='Lyra')  # anderer Zustand bleibt
    snake.hp = 0
    gm.tidy_grapples(kira)
    assert not conditions.has(kira, 'grappled') and not conditions.has(kira, 'restrained')
    assert conditions.has(kira, 'blinded')


def test_frightful_presence_frightens_once_per_fight():
    kira, lia = hero(), hero('Lia')
    dragon = monster('Adult Red Dragon')
    gm = session((dragon, (2, 2)), (kira, (2, 6)), (lia, (3, 6)))
    gm.alert(dragon)
    events = gm.frightful_presence(dragon, FixedRng(1))
    assert events and 'Furchterregende Präsenz' in events[0]['reason']
    entry = next(e for e in conditions.entries(kira) if e['key'] == 'frightened')
    assert entry['by'] == dragon.name and entry['save'] == 'Weisheit' and entry['dc'] == 19
    conditions.remove(kira, 'frightened')
    assert gm.frightful_presence(dragon, FixedRng(1)) == []  # jeder würfelt nur einmal
    assert not conditions.has(kira, 'frightened')


def test_legendary_actions_come_at_the_end_of_other_turns_and_return_on_the_own_turn():
    kira = hero(level=5)
    kira.max_hit_points = kira.hit_points = 300
    dragon = monster('Adult Red Dragon')
    gm = session((kira, (2, 2)), (dragon, (2, 3)))
    gm.alert(dragon)
    gm.end_turn()  # Kiras Zug endet: der Drache nutzt eine legendäre Aktion
    events = gm.legendary_events
    assert len(events) == 1 and events[0]['legendary'] and events[0]['attacker'] == dragon.name
    assert events[0]['result']['legendary'] == 'Schwanzangriff'
    assert gm.get_current_turn_info()['name'] == dragon.name and gm.legendary_left(dragon) == 3  # zurück
    gm.end_turn()  # eigener Zug: keine legendäre Aktion
    assert gm.legendary_events == []


def test_a_mage_casts_fireball_into_a_group_and_spends_the_slot():
    kira, lia = hero(), hero('Lia')
    mage = monster('Mage')
    gm = session((mage, (2, 0)), (kira, (2, 9)), (lia, (3, 9)))
    gm.alert(mage)
    best = gm.best_monster_spell(mage, (2, 0))
    assert best is not None and best[1]['level'] >= 3
    turn_of(gm, mage.name)
    events = gm.auto_turn()
    spell = [e for e in events if e['type'] == 'special']
    assert spell and spell[0]['name'] == mage.name
    assert sum(gm.monster_slots(mage).values()) == sum(mage.spellcasting['slots'].values()) - 1
    assert gm.turn_action_state['action_used']



def test_a_fireball_spares_allies_unless_they_are_immune_to_fire():
    def score(ally_kind):
        kira, lia = hero(), hero('Lia')
        mage = monster('Mage')
        figures = [(mage, (2, 0)), (kira, (2, 9)), (lia, (3, 9))]
        if ally_kind:
            figures.append((monster(ally_kind), (2, 10)))
        gm = session(*figures)
        gm.alert(mage)
        entry = next(e for e in gm.monster_spells(mage) if e['name'] == 'Feuerball')
        action = gm.monster_spell_action(mage, entry)
        return gm._aim_score(mage, (2, 0), action, 10)[0]
    alone = score(None)
    assert alone == 20  # zwei Helden im Feuerball
    assert score('Goblin') < alone  # ein Verbündeter im Feuer zählt dagegen
    assert score('Adult Red Dragon') == alone  # dem Roten Drachen tut Feuer nichts

def test_a_mage_counters_a_heros_fireball_and_the_slot_is_gone():
    lyra = caster(level=5, spells_known={3: ['Feuerball']})
    mage = monster('Mage')
    gm = session((lyra, (2, 2)), (mage, (2, 8)))
    gm.alert(mage)
    slots = lyra.current_spell_slots['3']
    result = gm.cast_spell_action(lyra.name, 'Feuerball', 3, (2, 8))
    assert result['success'] and result['countered'] and 'Gegenzauber' in result['text']
    assert lyra.current_spell_slots['3'] == slots - 1 and gm.reaction_used(mage)
    assert mage.hp == mage.max_hp


def test_heroes_counter_monster_spells_automatically():
    lyra = caster(level=5, spells_known={3: ['Gegenzauber']})
    kira = hero()
    mage = monster('Mage')
    gm = session((mage, (2, 2)), (lyra, (2, 8)), (kira, (3, 8)))
    gm.alert(mage)
    entry = next(e for e in mage.spellcasting['spells'] if e['name'] == 'Feuerball')
    event = gm.cast_monster_spell(mage, entry, (2, 8))
    assert event['type'] == 'note' and 'Lyra kontert mit Gegenzauber' in event['reason']
    assert lyra.current_spell_slots['3'] == 1 and kira.hit_points == kira.max_hit_points
    weak = gm.counterspell_against(mage, 'Magisches Geschoss', 1)
    assert weak is None  # Zauber unter Grad 3 kontert die App nicht


def test_a_mage_casts_shield_when_an_attack_barely_hits():
    mage = monster('Mage')
    gm = session((hero(), (2, 2)), (mage, (2, 3)))
    assert gm.shield_reaction(mage, mage.armor_class + 2, mage.armor_class) == 5
    assert gm.reaction_used(mage) and gm.monster_slots(mage)[1] == 3
    assert gm.shield_reaction(mage, mage.armor_class + 2, mage.armor_class) == 0  # Reaktion verbraucht
