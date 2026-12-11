"""Dungeon-Gefahren (core/hazards.py, core/game_hazards.py): Braunschimmel, Gelbschimmel, Grünschleim, Spinnweben."""
from core import conditions, hazards, map_look, objects, terrain
from tests.test_class_features import FixedRng, goblin, hero, session
from tests.test_objects import furniture_at
from utils.formats import decode_map, encode_map
from utils.map_actions import path_cost
from utils.map_templates import item_blocks, item_hidden


def test_hazards_are_editor_items_and_survive_saving():
    assert not any(item_blocks(kind) for kind in hazards.KINDS)
    assert item_hidden(hazards.SLIME) and not item_hidden(hazards.WEBS)
    gm = session((hero(), (1, 1)))
    furniture_at(gm, (2, 2), hazards.SLIME, found=True)
    furniture_at(gm, (3, 3), hazards.BROWN)
    back = decode_map(encode_map(gm.map_data))['tiles']
    assert back[(2, 2)]['furniture'] == {'type': hazards.SLIME, 'is_mimic': False, 'found': True}
    assert hazards.at(back[(3, 3)]) == hazards.BROWN


def test_brown_mold_chills_who_comes_near_once_per_turn_and_at_turn_start():
    kira = hero()
    kira.hit_points = 50
    gm = session((kira, (1, 1)))
    furniture_at(gm, (1, 4), hazards.BROWN)
    ok, _why = gm.move_object('Kira', (1, 3), rng=FixedRng(1))
    assert ok and kira.hit_points == 46  # Konstitution misslungen, 4W10 = 4 Kälte
    assert gm.trap_events[-1]['prefix'] == 'Gefahr!' and 'Braunschimmel' in gm.trap_events[-1]['text']
    furniture_at(gm, (3, 4), hazards.BROWN)
    gm.move_object('Kira', (2, 3), rng=FixedRng(1))
    assert kira.hit_points == 46  # in diesem Zug schon einmal, auch neben einem zweiten Fleck
    gm.turn_action_state['hazards'] = []  # neuer Zug
    assert gm.hazard_turn(kira, FixedRng(1)) and kira.hit_points == 42


def test_fire_makes_brown_mold_spread_and_cold_destroys_it():
    gm = session((hero(), (6, 10)))
    furniture_at(gm, (1, 4), hazards.BROWN)
    lines = gm.hazards_hit_by([(1, 5)], 'Feuer')
    assert 'wuchert' in lines[0] and len(gm.hazard_cells(hazards.BROWN)) == 4  # drei Felder zum Feuer hin
    assert hazards.at(gm.map_data['tiles'][(1, 5)]) == hazards.BROWN
    gm.hazards_hit_by([(1, 4)], 'Kälte')
    assert hazards.at(gm.map_data['tiles'][(1, 4)]) is None and len(gm.hazard_cells(hazards.BROWN)) == 3


def test_yellow_mold_spores_poison_everyone_near_and_keep_hurting():
    kira, gob = hero(), goblin(hp=30)
    kira.hit_points = 50
    gm = session((kira, (1, 1)), (gob, (2, 4)))
    furniture_at(gm, (1, 3), hazards.YELLOW)
    gm.move_object('Kira', (1, 3), rng=FixedRng(1))
    assert kira.hit_points == 48 and gob.hp == 28  # 2W10 = 2 Gift für beide
    assert conditions.has(kira, 'poisoned') and gm.spored(gob)
    gm.hazard_turn(kira, FixedRng(1))
    assert kira.hit_points == 47  # 1W10 Gift zu Beginn des Zugs
    gm.hazards_hit_by([(1, 3)], 'Feuer')
    assert hazards.at(gm.map_data['tiles'][(1, 3)]) is None


def test_green_slime_drops_on_the_unwary_until_scraped_off():
    kira = hero()
    kira.hit_points = 50
    gm = session((kira, (1, 1)))
    furniture_at(gm, (1, 3), hazards.SLIME)
    assert map_look.describe(gm.map_data['tiles'][(1, 3)], dm=False) == 'Freies Feld.'
    ok, _why = gm.move_object('Kira', (1, 4), rng=FixedRng(1))
    assert ok and gm.find_object_pos('Kira') == (1, 4) and kira.hit_points == 49
    assert gm.slimed(kira) and hazards.at(gm.map_data['tiles'][(1, 3)]) is None
    gm.hazard_turn(kira, FixedRng(1))
    assert kira.hit_points == 48
    ok, text = gm.scrape_slime('Kira', (1, 4))
    assert ok and 'kratzt sich den Grünschleim ab' in text and not gm.slimed(kira)
    assert gm.turn_action_state.get('action_used')


def test_known_slime_can_be_dodged_and_is_found_by_a_watchful_eye():
    kira = hero(Weisheit=20)  # passive Wahrnehmung 15
    gm = session((kira, (1, 1)))
    furniture_at(gm, (1, 3), hazards.SLIME)
    gm.move_object('Kira', (1, 2), rng=FixedRng(15))
    assert gm.map_data['tiles'][(1, 3)]['furniture'].get('found')
    gm.move_object('Kira', (1, 3), rng=FixedRng(15))
    assert not gm.slimed(kira) and hazards.at(gm.map_data['tiles'][(1, 3)]) is None
    assert gm.trap_events[-1]['label'] == 'Ausgewichen'


def test_webs_are_difficult_terrain_catch_walkers_and_burn():
    kira, spider = hero(), goblin('Giant Spider #1')
    gm = session((kira, (1, 1)), (spider, (5, 1)))
    furniture_at(gm, (1, 3), hazards.WEBS)
    furniture_at(gm, (5, 3), hazards.WEBS)
    md = gm.map_data
    assert path_cost(md, [(1, 2), (1, 3), (1, 4)], terrain.profile_for(kira)) == 3
    assert path_cost(md, [(5, 2), (5, 3), (5, 4)], terrain.profile_for(spider)) == 2
    ok, _why = gm.move_object('Kira', (1, 3), rng=FixedRng(1))
    assert ok and gm.webbed(kira) and conditions.has(kira, 'restrained')
    assert gm.turn_action_state['movement_left'] == 0
    ok, text = gm.free_from_net('Kira', (1, 3), rng=FixedRng(15))
    assert ok and 'aus den Spinnweben' in text and not gm.webbed(kira)
    gm._web_catch(spider, (5, 3), FixedRng(1))
    assert not gm.webbed(spider)  # Spinnen bleiben nicht hängen
    conditions.add_from_spell(kira, 'restrained', 0, hazards.WEB_SPELL)
    gm.hazards_hit_by([(1, 3)], 'Feuer')
    assert hazards.at(md['tiles'][(1, 3)]) is None and not gm.webbed(kira)


def test_webs_can_be_hacked_apart():
    gm = session((hero(), (1, 2)))
    tile = furniture_at(gm, (1, 3), hazards.WEBS)
    options = dict(objects.choices(tile, can_use=map_look.plain_usable(tile)))
    assert options.get(objects.SMASH) == 'Zerschlagen (RK 10, 15 TP)'
    assert objects.stats(tile)['ac'] == 10 and 'Spinnweben' in map_look.describe(tile)
