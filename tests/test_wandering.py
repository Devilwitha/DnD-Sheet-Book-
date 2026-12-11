"""Unterwegs (core/wandering.py, core/travel.py): Orientierung, Umwege und Zufallsbegegnungen nur für die
Spielleitung."""
from core import encounter, items, travel, wandering
from tests.test_class_features import FixedRng, Seq, hero

PACK = {'Wolf': {'xp': 50}, 'Brown Bear': {'xp': 200}, 'Owlbear': {'xp': 700}, 'Young Green Dragon': {'xp': 3900}}


def traveller(name='Kira', **abilities):
    char = hero(name, **abilities)
    items.add_to_inventory(char, items.new_entry(travel.RATION, quantity=5))
    return char


def test_finding_the_way_depends_on_the_land_pace_and_a_map():
    assert wandering.navigate('Kira', 2, 'strasse', 'normal', False, FixedRng(1)) == (0, '')
    assert wandering.nav_dc('grasland') == 5 and wandering.nav_dc('huegel') == 10 and wandering.nav_dc('wald') == 15
    lost, text = wandering.navigate('Kira', 2, 'wald', 'normal', False, Seq(10, 4))
    assert lost == 4 and 'Kira verliert die Richtung: 4 Stunden Umweg (Überleben 12 gegen SG 15)' in text
    assert wandering.navigate('Kira', 2, 'wald', 'langsam', False, Seq(10, 4))[0] == 0  # langsam: +5
    assert wandering.navigate('Kira', 2, 'grasland', 'schnell', False, Seq(7, 4))[0] == 4  # schnell: −5
    lost, text = wandering.navigate('Kira', 2, 'wald', 'normal', True, Seq(3, 14, 4))
    assert lost == 0 and 'findet den Weg (Überleben 16 gegen SG 15, mit Vorteil)' in text


def test_lost_hours_bring_no_progress_but_still_tire():
    changes, lines, km = travel.plan_travel([traveller()], {'pace': 'normal', 'hours': 8, 'days': 1,
                                                             'region': 'wald'}, Seq(1, 2, 20))
    assert km == 27 and 'Tag 1: 27 km vorwärts (36 km gelaufen).' in lines
    assert any('verliert die Richtung: 2 Stunden Umweg' in line for line in lines)
    assert any('Wald' in line for line in lines[:1]) and 'reist 27 km' in changes[0][1]
    _changes, lines, km = travel.plan_travel([traveller()], {'pace': 'normal', 'hours': 8, 'days': 1}, FixedRng(1))
    assert km == 36 and not any('Richtung' in line or 'Weg' in line for line in lines)  # auf der Straße
    _changes, _lines, km = travel.plan_travel([traveller()], {'pace': 'normal', 'hours': 2, 'days': 1,
                                                               'region': 'sumpf'}, Seq(1, 6, 20))
    assert km == 0  # länger im Kreis gelaufen als gereist
    _changes, _lines, problem = travel.plan_travel([traveller()], {'region': 'mond'})
    assert _changes is None and _lines == ['Unbekannte Landschaft oder Gefahrenstufe.']


def test_whoever_navigates_does_not_forage():
    scout = traveller('Scout', Weisheit=18)
    helper = traveller('Hilfe', Weisheit=12)
    _changes, lines, _km = travel.plan_travel([scout, helper], {'pace': 'normal', 'hours': 8, 'days': 1,
                                                                'region': 'grasland', 'food': 'jagen'},
                                              FixedRng(20))
    assert any('Scout findet den Weg' in line for line in lines)
    assert any('Hilfe findet Nahrung und Wasser' in line for line in lines)
    _changes, lines, _km = travel.plan_travel([scout], {'pace': 'normal', 'hours': 8, 'days': 1,
                                                        'region': 'grasland', 'food': 'jagen'}, FixedRng(20))
    assert any('Scout hält die Richtung und kann nicht nach Futter suchen.' in line for line in lines)
    _changes, lines, _km = travel.plan_travel([scout], {'pace': 'normal', 'hours': 8, 'days': 1, 'food': 'jagen'},
                                              FixedRng(20))
    assert any('Scout findet Nahrung' in line for line in lines)  # auf der Straße braucht es keinen Navigator


def test_encounters_are_rolled_by_day_and_night_and_only_the_dm_sees_them():
    assert wandering.encounter_due('keine', FixedRng(20)) == (False, 0)
    assert wandering.encounter_due('gering', FixedRng(19)) == (False, 19)
    assert wandering.encounter_due('mittel', FixedRng(18)) == (True, 18)
    assert wandering.encounter_due('hoch', FixedRng(14))[0] is False
    secret = []
    _changes, lines, _km = travel.plan_travel([traveller()], {'pace': 'normal', 'hours': 8, 'days': 2,
                                                              'danger': 'hoch', 'region': 'wald'},
                                              FixedRng(20), secret=secret)
    assert [line.split(':')[0] for line in secret] == ['Tag 1, tagsüber', 'Tag 1, nachts', 'Tag 2, tagsüber',
                                                       'Tag 2, nachts']
    assert all('Begegnung (W20: 20) – ' in line for line in secret)
    assert not any('Begegnung' in line or 'hoch' in line for line in lines)
    secret = []
    travel.plan_travel([traveller()], {'pace': 'normal', 'hours': 8, 'days': 3, 'danger': 'keine',
                                       'region': 'wald'}, FixedRng(20), secret=secret)
    assert secret == []


def test_suggestions_fit_the_party_and_the_land():
    levels = [1, 1, 1, 1]
    for die, wanted in ((1, 'easy'), (4, 'medium'), (6, 'hard')):
        rng = Seq(die)
        found = wandering.suggest('wald', levels, rng, monsters=PACK)
        assert found['rating'] == wanted
        assert found['name'] in PACK and 1 <= found['count'] <= wandering.MAX_GROUP
        check = encounter.difficulty(levels, [PACK[found['name']]['xp']] * found['count'])
        assert check['rating'] == wanted and found['text'].startswith(f"{found['count']} × {found['name']} (")
    assert wandering.suggest('wald', [], FixedRng(3), monsters=PACK) is None
    giants = {'Young Green Dragon': {'xp': 3900}}
    found = wandering.suggest('wald', [1], Seq(1), monsters=giants)
    assert found['name'] == 'Young Green Dragon' and found['count'] == 1  # nichts passt: der Schwächste
    assert wandering.suggest('arktis', [5], Seq(4), monsters=PACK) is None  # keine Werte für die Gegend


def test_every_region_monster_has_stats():
    import json
    import os
    path = os.path.join(os.path.dirname(__file__), '..', 'utils', 'data', 'json_data', 'enemies.json')
    with open(path, encoding='utf-8') as handle:
        stats = json.load(handle)
    for key, (label, _dc, names) in wandering.REGIONS.items():
        assert label and names, key
        missing = [name for name in names if int((stats.get(name) or {}).get('xp', 0) or 0) <= 0]
        assert not missing, (key, missing)


def test_a_rest_in_the_wild_can_be_interrupted():
    assert wandering.rest_encounter('wald', 'gering', [3], FixedRng(19), monsters=PACK) == \
        'W20: 19 – die Rast bleibt ungestört.'
    text = wandering.rest_encounter('wald', 'gering', [3], FixedRng(20), monsters=PACK)
    assert text.startswith('W20: 20 – Begegnung während der Rast: ') and ' × ' in text
    assert 'ungestört' in wandering.rest_encounter('wald', 'keine', [3], FixedRng(20), monsters=PACK)
