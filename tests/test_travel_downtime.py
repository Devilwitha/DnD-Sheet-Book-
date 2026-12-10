"""Reisen und Freizeit nach SRD 5.1 (core/travel.py, core/downtime.py): Tempo, Gewaltmarsch, Nahrung und Wasser,
Futtersuche, Lebensstil, Herstellen, Ausbilden und Genesen."""
from core import conditions, downtime, items, travel
from core.character import Character
from tests.test_class_features import FixedRng, hero


def ration_hero(name='Kira', rations=3, **abilities):
    char = hero(name, **abilities)
    if rations:
        items.add_to_inventory(char, items.new_entry(travel.RATION, quantity=rations))
    return char


def test_pace_and_terrain_set_the_distance():
    assert travel.day_distance('normal', 8) == 36
    assert travel.day_distance('schnell', 8) == 48 and travel.day_distance('langsam', 8) == 24
    assert travel.day_distance('normal', 8, difficult=True) == 18
    assert travel.day_distance('schnell', 1, gallop=True) == 12
    changes, lines, km = travel.plan_travel([ration_hero()], {'pace': 'normal', 'hours': 8, 'days': 2})
    assert km == 72 and 'Strecke insgesamt: 72 km.' in lines
    kira, text = changes[0]
    assert travel.rations(kira) == 1 and kira.fasting_days == 0 and 'isst 2 Rationen' in text


def test_a_forced_march_costs_saves_and_exhaustion():
    kira = ration_hero()
    changes, lines, _km = travel.plan_travel([kira], {'pace': 'normal', 'hours': 10, 'days': 1, 'rest': False},
                                             FixedRng(1))
    assert conditions.exhaustion(changes[0][0]) == 2  # Stunde 9 und 10 verfehlt
    assert any('Gewaltmarsch, Stunde 10' in line and 'SG 12' in line for line in lines)
    changes, _lines, _km = travel.plan_travel([kira], {'pace': 'normal', 'hours': 10, 'days': 1}, FixedRng(1))
    assert conditions.exhaustion(changes[0][0]) == 1  # die Nachtruhe mit Essen senkt die Erschöpfung
    changes, _lines, _km = travel.plan_travel([kira], {'pace': 'normal', 'hours': 10, 'days': 1, 'rest': False},
                                              FixedRng(20))
    assert conditions.exhaustion(changes[0][0]) == 0
    assert conditions.exhaustion(kira) == 0  # das Original bleibt unverändert


def test_hunger_after_three_plus_con_days_and_thirst_cost_exhaustion():
    kira = ration_hero(rations=0, Konstitution=12)  # KON +1: 4 Tage ohne Folgen
    assert travel.endurance(kira) == 4
    changes, lines, _km = travel.plan_travel([kira], {'pace': 'normal', 'hours': 8, 'days': 5, 'food': 'keins'})
    starved = changes[0][0]
    assert starved.fasting_days == 5 and conditions.exhaustion(starved) == 1
    assert any('5. Tag ohne Essen' in line for line in lines)
    changes, _lines, _km = travel.plan_travel([ration_hero()], {'pace': 'normal', 'hours': 8, 'days': 1,
                                                                 'water': 'keins', 'rest': False})
    assert conditions.exhaustion(changes[0][0]) == 1
    tired = ration_hero()
    conditions.set_exhaustion(tired, 1)
    changes, _lines, _km = travel.plan_travel([tired], {'pace': 'normal', 'hours': 8, 'days': 1, 'water': 'halb',
                                                        'rest': False}, FixedRng(1))
    assert conditions.exhaustion(changes[0][0]) == 3  # schon erschöpft: zwei Stufen
    restored = Character.from_dict(starved.to_dict())
    assert restored.fasting_days == 5


def test_foraging_feeds_the_party_but_not_at_a_fast_pace():
    scout = ration_hero('Scout', rations=0, Weisheit=16)
    other = ration_hero('Brann', rations=0)
    changes, lines, _km = travel.plan_travel([scout, other], {'pace': 'langsam', 'hours': 8, 'days': 1,
                                                              'food': 'jagen', 'land': 'reichlich'}, FixedRng(10))
    assert all(h.fasting_days == 0 for h, _t in changes)
    assert any('findet Nahrung und Wasser' in line for line in lines)
    changes, lines, _km = travel.plan_travel([scout], {'pace': 'schnell', 'hours': 8, 'days': 1, 'food': 'jagen'},
                                             FixedRng(20))
    assert changes[0][0].fasting_days == 1 and any('keine Zeit für die Futtersuche' in line for line in lines)
    assert travel.plan_travel([scout], {'pace': 'galopp'})[0] is None


def test_paying_makes_change_and_refuses_when_short():
    purse = {'KP': 3, 'SP': 0, 'EP': 0, 'GM': 2, 'PP': 1}
    assert downtime.pay(purse, 250) and downtime.purse(purse) == 1203 - 250
    assert purse == {'KP': 3, 'SP': 5, 'EP': 0, 'GM': 9, 'PP': 0}  # Platin gewechselt, Rest in Gold und Silber
    purse = {'KP': 0, 'SP': 0, 'EP': 0, 'GM': 20, 'PP': 3}
    assert downtime.pay(purse, 500) and purse == {'KP': 0, 'SP': 0, 'EP': 0, 'GM': 15, 'PP': 3}
    assert not downtime.pay(purse, 10 ** 6) and downtime.purse(purse) == 4500  # zu wenig: nichts ändert sich


def test_crafting_takes_five_gold_a_day_and_half_the_price_in_materials():
    kira = hero()
    kira.currency['GM'] = 100
    changed, text = downtime.plan_downtime(kira, {'activity': 'craft', 'item': 'Langschwert', 'days': 1,
                                                  'lifestyle': 'bescheiden'})
    assert changed.projects['craft'] == {'item': 'Langschwert', 'price': 1500, 'done': 500}
    assert downtime.purse(changed.currency) == 10000 - 750  # Rohstoffe 7,5 GM, bescheiden umsonst
    assert 'arbeitet an Langschwert' in text
    done, text = downtime.plan_downtime(changed, {'activity': 'craft', 'item': 'Langschwert', 'days': 10,
                                                  'lifestyle': 'wohlhabend'})
    assert 'craft' not in done.projects and any(e.get('item') == 'Langschwert' for e in done.inventory)
    assert '2 Tage' in text and downtime.purse(done.currency) == 10000 - 750 - 200  # wohlhabend: halber Preis
    assert downtime.plan_downtime(kira, {'activity': 'craft', 'item': 'Flammenzunge', 'days': 1})[0] is None


def test_training_needs_250_days_and_lifestyle_costs_money():
    kira = hero()
    kira.currency['GM'] = 1000
    step, text = downtime.plan_downtime(kira, {'activity': 'train', 'target': 'Zwergisch', 'kind': 'Sprache',
                                               'days': 200, 'lifestyle': 'arm'})
    assert step.projects['train']['days'] == 200 and downtime.purse(step.currency) == 100000 - 200 * 100 - 200 * 20
    done, text = downtime.plan_downtime(step, {'activity': 'train', 'target': 'Zwergisch', 'kind': 'Sprache',
                                               'days': 100, 'lifestyle': 'arm'})
    assert 'Zwergisch' in done.languages and 'train' not in done.projects and '50 Tage' in text
    restored = Character.from_dict(step.to_dict())
    assert restored.projects == step.projects
    poor = hero('Arm')
    assert 'nicht genug Geld' in downtime.plan_downtime(poor, {'activity': 'rest', 'days': 3,
                                                               'lifestyle': 'aristokratisch'})[1]


def test_recuperating_ends_poison_and_downtime_is_rest():
    kira = hero()
    kira.currency['GM'] = 10
    conditions.add(kira, 'poisoned', 600)
    conditions.set_exhaustion(kira, 2)
    kira.hit_points = 1
    kira.fasting_days = 3
    assert 'mindestens 3 Tage' in downtime.plan_downtime(kira, {'activity': 'recuperate', 'days': 2})[1]
    changed, text = downtime.plan_downtime(kira, {'activity': 'recuperate', 'days': 3, 'lifestyle': 'bescheiden'},
                                           FixedRng(20))
    assert not conditions.has(changed, 'poisoned') and 'Vergiftung endet' in text
    assert conditions.exhaustion(changed) == 0 and changed.hit_points == changed.max_hit_points
    assert changed.fasting_days == 0


def test_exhaustion_six_kills_and_the_dead_do_not_rest():
    from core.rules import death_status
    from ui.group_rest_dialog import plan_rest
    doomed = ration_hero('Doomed', rations=0)
    conditions.set_exhaustion(doomed, 5)
    changes, lines, _km = travel.plan_travel([doomed], {'pace': 'normal', 'hours': 8, 'days': 2, 'water': 'keins'})
    dead = changes[0][0]
    assert conditions.exhaustion(dead) == 6 and death_status(dead) == 'dead'
    assert any('(stirbt)' in line for line in lines)
    dead.long_rest()
    assert dead.hit_points == 0 and death_status(dead) == 'dead'  # eine Rast weckt keine Toten
    assert downtime.plan_downtime(dead, {'activity': 'rest', 'days': 3})[0] is None
    rested, notes = plan_rest([dead, ration_hero('Kira')], 'long')
    assert [c.name for c, _m in rested] == ['Kira'] and notes == ['Doomed ist tot und rastet nicht.']
