"""Begegnungsschwierigkeit für die Spielleitung."""
from types import SimpleNamespace

import pytest

from core import encounter
from core.enemy import ALLY, NEUTRAL, Enemy


def test_thresholds_cover_every_level_and_grow():
    assert sorted(encounter.THRESHOLDS) == list(range(1, 21))
    for level, values in encounter.THRESHOLDS.items():
        assert list(values) == sorted(values) and len(set(values)) == 4, level
    columns = list(zip(*(encounter.THRESHOLDS[lvl] for lvl in range(1, 21))))
    assert all(list(col) == sorted(col) for col in columns)
    assert encounter.party_thresholds([1, 1, 1, 1]) == (100, 200, 300, 400)
    assert encounter.party_thresholds([3, 'x', None, 25, 5]) == (325, 650, 975, 1500)


@pytest.mark.parametrize('monsters, heroes, factor', [
    (1, 4, 1), (2, 4, 1.5), (3, 4, 2), (6, 4, 2), (7, 4, 2.5), (10, 4, 2.5), (11, 4, 3), (14, 4, 3), (15, 4, 4),
    (1, 2, 1.5), (15, 1, 5), (1, 6, 0.5), (4, 7, 1.5), (0, 4, 1),
])
def test_multiplier_by_monster_count_and_party_size(monsters, heroes, factor):
    assert encounter.multiplier(monsters, heroes) == factor


def test_four_level_1_heroes_against_goblins():
    party = [1, 1, 1, 1]  # leicht 100 · mittel 200 · schwer 300 · tödlich 400
    assert encounter.difficulty(party, [50])['rating'] == 'trivial'
    two = encounter.difficulty(party, [50, 50])  # 100 × 1,5 = 150
    assert (two['rating'], two['xp'], two['adjusted']) == ('easy', 100, 150)
    assert two['next'] == ('Mittel', 50)
    four = encounter.difficulty(party, [50] * 4)  # 200 × 2 = 400
    assert four['rating'] == 'deadly' and four['label'] == 'Tödlich' and four['next'] is None
    assert encounter.difficulty(party, [100, 50])['rating'] == 'medium'  # 150 × 1,5 = 225: ab mittel (200)
    assert encounter.difficulty(party, [100, 100])['rating'] == 'hard'  # 200 × 1,5 = 300: ab schwer
    assert encounter.difficulty(party, [200])['rating'] == 'medium'


def test_without_heroes_or_with_bad_values():
    empty = encounter.difficulty([], [450])
    assert empty['rating'] is None and 'keine Helden' in encounter.summary(empty)
    odd = encounter.difficulty([2, 0, 99, True], [-5, 'x', 100])
    assert odd['heroes'] == 1 and odd['xp'] == 100 and odd['monsters'] == 3


def test_summary_text():
    text = encounter.summary(encounter.difficulty([3, 3, 3], [450, 100, 100]))  # 650 × 2 = 1.300
    assert text.startswith('Schwer:') or text.startswith('Tödlich:')
    assert 'Gegner: 3 mit zusammen 650 EP' in text and '× 2' in text and '1.300 EP' in text
    assert 'leicht 225 · mittel 450 · schwer 675 · tödlich 1.200' in text
    assert '× 1,5' in encounter.summary(encounter.difficulty([5, 5, 5, 5], [1800, 1800]))


def test_dm_screen_rates_only_fighting_foes(monkeypatch):
    from ui.dm_main_screen import DMMainScreen
    screen = object.__new__(DMMainScreen)
    hero = SimpleNamespace(level=1)
    foes = [Enemy('Goblin', 7, 15, []), Enemy('Goblin 2', 7, 15, []), Enemy('Ork', 15, 13, []),
            Enemy('Wolf', 11, 13, [], faction=ALLY), Enemy('Händler', 4, 10, [], faction=NEUTRAL)]
    for enemy, xp in zip(foes, (50, 50, 100, 50, 10)):
        enemy.xp = xp
    foes[2].hp = 0  # besiegt
    screen.game_manager = SimpleNamespace(enemies=foes, all_characters=lambda: [hero] * 4)
    result, unknown = screen.encounter_rating()
    assert (result['monsters'], result['xp'], result['adjusted'], result['rating']) == (2, 100, 150, 'easy')
    assert unknown == 0
    foes[1].xp = 0
    result, unknown = screen.encounter_rating()
    assert unknown == 1 and result['xp'] == 50
