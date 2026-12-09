"""Deckung auf dem Raster (utils/cover.py) bei Waffenangriffen, Zaubern und Rettungswürfen."""
from core import combat, spells
from tests.test_class_features import FixedRng, goblin, hero, session
from utils.cover import HALF, NONE, THREE_QUARTERS, cover_bonus, crosses, describe
from utils.visibility import line_of_sight


def grid(walls=(), figures=(), furniture=()):
    tiles = {(r, c): {'type': 'Floor', 'object': None, 'furniture': None} for r in range(8) for c in range(10)}
    for pos in walls:
        tiles[pos]['type'] = 'Wall'
    for pos in figures:
        tiles[pos]['object'] = 'X'
    for pos in furniture:
        tiles[pos]['furniture'] = {'type': 'table'}
    return {'tiles': tiles}


def test_lines_along_edges_do_not_count():
    assert crosses((0, 0), (3, 3), (1, 1))  # quer durch das Feld
    assert not crosses((0, 1), (3, 1), (1, 1))  # an der Kante entlang
    assert not crosses((0, 0), (1, 1), (1, 1))  # nur die Ecke


def test_open_field_creatures_walls_and_corners():
    assert cover_bonus(grid(), (2, 0), (2, 5)) == NONE
    assert cover_bonus(grid(figures=[(2, 2)]), (2, 0), (2, 4)) == HALF  # Figur dazwischen
    assert cover_bonus(grid(furniture=[(2, 2)]), (2, 0), (2, 4)) == HALF  # Tisch dazwischen
    assert cover_bonus(grid(walls=[(1, 2)]), (1, 1), (2, 2)) == NONE  # diagonal an der Wandecke vorbei
    walls = grid(walls=[(2, 3), (3, 3)])
    assert line_of_sight(walls, (0, 0), (2, 5)) and cover_bonus(walls, (0, 0), (2, 5)) == HALF
    odd = grid(walls=[(2, 2), (2, 5)])
    assert line_of_sight(odd, (0, 0), (4, 7)) and cover_bonus(odd, (0, 0), (4, 7)) == THREE_QUARTERS
    assert describe(HALF) == 'halbe Deckung +2' and describe(NONE) == ''


def test_shooting_past_an_ally_gives_the_target_half_cover():
    archer = hero('Ari', weapon='Langbogen')
    friend = hero('Kai', weapon='Langschwert')
    gob = goblin(ac=12)
    gm = session((archer, (2, 0)), (friend, (2, 2)), (gob, (2, 4)))
    bonus = archer.abilities['Geschicklichkeit'] // 2 - 5 + 2  # GE +3, Übung +2
    roll = 12 - bonus + 1  # trifft RK 12, nicht aber RK 14
    result = gm.handle_attack(archer.name, gob.name, rng=FixedRng(roll))
    assert 'halbe Deckung +2 RK' in result['roll_detail'] and not result['hit']
    clear = session((archer, (3, 0)), (gob, (3, 4)))
    assert clear.handle_attack(archer.name, gob.name, rng=FixedRng(roll))['hit']


def test_dexterity_saves_count_cover_from_the_point_of_origin():
    mage = hero('Mira', 'Magier', level=5, Intelligenz=16)
    front, back = goblin('Goblin #1', hp=200), goblin('Goblin #2', hp=200)
    gm = session((mage, (0, 0)), (front, (5, 6)), (back, (5, 7)))
    mage.spells = {'3': ['Feuerball']}
    ok = gm.cast_spell_action(mage.name, 'Feuerball', 3, (5, 5), rng=FixedRng(5))
    assert ok['success']
    rows = {r['name']: r for r in ok['results']}
    assert 'halbe Deckung +2' in rows[back.name]['roll'] and 'Deckung' not in rows[front.name]['roll']


def test_sacred_flame_ignores_cover_and_strength_saves_never_use_it():
    assert spells.EFFECTS['Heilige Flamme']['no_cover']
    gob = goblin(hp=50)
    results = combat.resolve(None, {'kind': 'save', 'save': 'Geschicklichkeit', 'dc': 30, 'damage': '1d4',
                                    'no_cover': True}, [(gob, (1, 1))], FixedRng(10), cover=lambda pos: 2)
    assert 'Deckung' not in results[0]['roll']
    results = combat.resolve(None, {'kind': 'save', 'save': 'Stärke', 'dc': 30, 'damage': '1d4'},
                             [(gob, (1, 1))], FixedRng(10), cover=lambda pos: 2)
    assert 'Deckung' not in results[0]['roll']
    results = combat.resolve(None, {'kind': 'save', 'save': 'Geschicklichkeit', 'dc': 30, 'damage': '1d4'},
                             [(gob, (1, 1))], FixedRng(10), cover=lambda pos: 5)
    assert 'Dreivierteldeckung +5' in results[0]['roll']
