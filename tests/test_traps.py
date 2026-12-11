"""Fallen nach SRD 5.1 (core/traps.py, core/game_traps.py): Fallenarten, Auslösen beim Betreten, Entdecken und
Entschärfen, Giftnadel, Geheimtüren, Fallnetz und die Steinfratze mit der Kugel der Vernichtung."""
from core import conditions, map_look, objects, traps
from tests.test_class_features import FixedRng, goblin, hero, session
from tests.test_objects import door_at, furniture_at
from tests.test_spells_in_combat import caster
from tests.test_terrain_rules import give
from utils.formats import decode_map, encode_map
from utils.map_templates import tile_blocks
from utils.visibility import line_of_sight


def trap_at(gm, pos, kind=traps.SIMPLE, **fields):
    return furniture_at(gm, pos, 'trap', trap=kind, **fields)['furniture']


def hp(figure):
    return figure.hit_points if hasattr(figure, 'hit_points') else figure.hp


# -- Daten ---------------------------------------------------------------------------------
def test_every_srd_trap_has_find_and_disarm_rules():
    assert traps.ORDER == (traps.SIMPLE, traps.DARTS, traps.NET, traps.ROOF, traps.FIRE, traps.SPHERE, traps.PIT,
                           traps.SPIKES)
    assert traps.find_dc({'trap': traps.NET}) == 10 and traps.find_dc({'trap': traps.ROOF}) == 10
    assert traps.find_dc({'trap': traps.DARTS}) == 15 and traps.find_dc({'trap': traps.DARTS, 'dc': 22}) == 22
    assert traps.find_dc({}) == 15 and traps.kind_of({'trap': 'unbekannt'}) == traps.SIMPLE
    assert traps.disarm_dc({'trap': traps.NET}) == 15 and traps.strict({'trap': traps.NET})
    assert traps.disarm_dc({'trap': traps.FIRE}) is None  # Eisendorn unter die Platte
    text = traps.describe({'type': 'trap', 'trap': traps.FIRE}, dm=True)
    assert 'Feuerspeiende Statue' in text and 'SG 15' in text and 'nur die Spielleitung' in text


def test_trap_kind_needle_and_secret_door_survive_saving():
    gm = session((hero(), (1, 1)))
    trap_at(gm, (2, 2), traps.SPHERE, found=True)
    furniture_at(gm, (3, 3), 'chest', locked=True, needle=True, needle_found=True)
    door_at(gm, (4, 4), secret=True, secret_dc=18)
    furniture_at(gm, (5, 5), traps.FACE, known=True)
    back = decode_map(encode_map(gm.map_data))['tiles']
    assert back[(2, 2)]['furniture']['trap'] == traps.SPHERE and back[(2, 2)]['furniture']['found']
    assert back[(3, 3)]['furniture']['needle'] and back[(3, 3)]['furniture']['needle_found']
    assert back[(4, 4)]['secret'] and back[(4, 4)]['secret_dc'] == 18 and not back[(4, 4)].get('found')
    assert back[(5, 5)]['furniture']['known']


# -- Auslösen beim Betreten ------------------------------------------------------------------
def test_a_hidden_trap_springs_when_walked_over_not_only_at_the_end():
    kira = hero()
    kira.hit_points = 50
    gm = session((kira, (1, 1)))
    trap_at(gm, (1, 3))
    ok, _why = gm.move_object('Kira', (1, 5), rng=FixedRng(3))
    assert ok and kira.hit_points == 44  # 2W6 = 6
    assert gm.map_data['tiles'][(1, 3)]['furniture']['type'] == 'trap_sprung'
    assert gm.find_object_pos('Kira') == (1, 5)  # Schaden hält nicht auf


def test_paths_go_around_a_found_trap_and_stop_before_it_without_a_detour():
    kira = hero()
    gm = session((kira, (1, 1)))
    trap = trap_at(gm, (1, 3), found=True)
    assert gm.move_object('Kira', (1, 5), rng=FixedRng(3))[0]
    assert gm.find_object_pos('Kira') == (1, 5) and trap['type'] == 'trap'  # außen herum
    corridor = session((hero(), (1, 1)))
    for c in range(12):
        for r in (0, 2):
            corridor.map_data['tiles'][(r, c)]['type'] = 'Wall'
    trap = trap_at(corridor, (1, 3), found=True)
    assert corridor.move_object('Kira', (1, 5), rng=FixedRng(3))[0]
    assert corridor.find_object_pos('Kira') == (1, 2) and trap['type'] == 'trap'  # bleibt davor stehen


def test_poison_darts_hit_random_targets_near_the_plate():
    kira, gob = hero(), goblin(hp=60, ac=10)
    kira.hit_points = 80
    gm = session((kira, (1, 1)), (gob, (3, 4)))
    trap_at(gm, (1, 3), traps.DARTS)
    gm.move_object('Kira', (1, 3), rng=FixedRng(10))
    assert kira.hit_points < 80 or gob.hp < 60
    lines = [e['text'] for e in gm.trap_events]
    assert lines and all('Giftpfeile' in line for line in lines)


def test_falling_net_restrains_and_a_hero_frees_herself_with_an_action():
    kira, gob = hero(), goblin()
    gm = session((kira, (1, 1)), (gob, (3, 4)))
    trap_at(gm, (1, 3), traps.NET, dc=25)  # zu gut versteckt für die passive Wahrnehmung
    gm.move_object('Kira', (1, 5), rng=FixedRng(1))  # Stärke verfehlt: liegt auch
    assert gm.find_object_pos('Kira') == (1, 3)  # festgesetzt: die Bewegung endet
    assert conditions.has(kira, 'restrained') and conditions.has(kira, 'prone') and gm.netted(kira)
    assert gm.turn_action_state['movement_left'] == 0  # keine Restbewegung mehr anzeigen
    assert not conditions.repeat_saves(kira)  # Helden befreien sich per Aktion
    ok, text = gm.free_from_net('Kira', (1, 3), rng=FixedRng(15))
    assert ok and 'befreit sich' in text and not gm.netted(kira) and not gm.action_ready()


def test_a_netted_monster_rolls_strength_at_the_end_of_its_turn():
    kira, gob = hero(), goblin()
    gm = session((gob, (1, 1)), (kira, (5, 8)))
    trap_at(gm, (1, 2), traps.NET)
    gm.move_object('Goblin #1', (1, 4), rng=FixedRng(15))
    assert gm.netted(gob) and conditions.repeat_saves(gob) == {traps.NET_SPELL: ('Stärke', traps.NET_DC)}


def test_collapsing_roof_hurts_everyone_below_and_leaves_rubble():
    kira, gob = hero(), goblin(hp=80)
    kira.hit_points = 80
    gm = session((kira, (2, 1)), (gob, (3, 4)))
    trap_at(gm, (2, 3), traps.ROOF, dc=25)
    gm.move_object('Kira', (2, 3), rng=FixedRng(1))  # beide verfehlen den Rettungswurf: 4W10 = 4
    assert kira.hit_points == 76 and gob.hp == 76
    assert gm.map_data['tiles'][(3, 4)]['style'] == 'geroell' and gm.map_data['tiles'][(1, 2)]['style'] == 'geroell'


def test_fire_statue_breathes_a_cone_and_dispel_magic_destroys_the_trap():
    kira = hero()
    kira.hit_points = 80
    gm = session((kira, (2, 1)))
    furniture_at(gm, (2, 7), 'statue')
    trap_at(gm, (2, 3), traps.FIRE)
    assert gm.fire_statue((2, 3)) == (2, 7)
    gm.move_object('Kira', (2, 3), rng=FixedRng(1))
    assert kira.hit_points == 76  # 4W10 Feuer = 4
    lyra = caster('Lyra', level=5, spells_known={3: ['Magie bannen']})
    gm2 = session((lyra, (2, 1)))
    furniture_at(gm2, (2, 7), 'statue')
    trap = trap_at(gm2, (2, 3), traps.FIRE)
    result = gm2.cast_spell_action('Lyra', 'Magie bannen', 3, (2, 7), rng=FixedRng(15))
    assert result['success'] and 'entzaubert' in result['text'] and trap['type'] == 'trap_sprung'


def test_rolling_sphere_runs_down_the_corridor_until_the_wall():
    kira, gob = hero(), goblin(hp=200)
    kira.hit_points = 200
    gm = session((kira, (1, 1)), (gob, (1, 6)))
    for c in range(12):
        for r in (0, 2):
            gm.map_data['tiles'][(r, c)]['type'] = 'Wall'
    gm.map_data['tiles'][(1, 9)]['type'] = 'Wall'
    trap_at(gm, (1, 2), traps.SPHERE)
    gm.move_object('Kira', (1, 3), rng=FixedRng(1))
    assert kira.hit_points == 190 and gob.hp == 190  # 10W10 = 10, beide liegen
    assert conditions.has(kira, 'prone') and conditions.has(gob, 'prone')
    assert gm.map_data['tiles'][(1, 8)]['furniture']['type'] == 'rock'  # vor der Wand liegen geblieben


def test_hidden_and_spiked_pits_drop_the_victim_three_meters():
    kira = hero()
    kira.hit_points = 50
    gm = session((kira, (1, 1)))
    trap_at(gm, (1, 2), traps.SPIKES)
    gm.move_object('Kira', (1, 4), rng=FixedRng(2))
    tile = gm.map_data['tiles'][(1, 2)]
    assert gm.find_object_pos('Kira') == (1, 2) and tile['style'] == 'grube' and tile['furniture'] is None
    assert kira.hit_points == 50 - 2 - 4  # Sturz 1W6 = 2, Stacheln 2W10 = 4
    assert 'Kira' in gm.fallen


def test_pressure_plates_are_wedged_without_a_roll_trip_wires_need_tools():
    kira = hero()
    gm = session((kira, (1, 1)))
    plate = trap_at(gm, (1, 2), traps.DARTS, found=True)
    ok, text = gm.disarm_trap('Kira', (1, 2), rng=FixedRng(1))
    assert ok and 'Eisendorn' in text and plate['disarmed'] and not gm.action_ready()
    gm2 = session((hero(), (1, 1)))
    wire = trap_at(gm2, (1, 2), traps.ROOF, found=True)
    ok, text = gm2.disarm_trap('Kira', (1, 2), rng=FixedRng(10))  # ohne Werkzeug: Klinge mit Nachteil, verfehlt
    assert ok and 'löst die Falle beim Entschärfen aus' in text and 'Klinge (Nachteil)' in text
    assert wire['type'] == 'trap_sprung' and not wire.get('disarmed')


# -- Giftnadel ------------------------------------------------------------------------------
def test_poison_needle_stings_on_a_failed_pick_and_can_be_found_and_removed():
    mira = hero('Mira', cls='Schurke')
    mira.hit_points = 40
    give(mira, objects.TOOLS)
    gm = session((mira, (1, 1)))
    chest = furniture_at(gm, (1, 2), 'chest', locked=True, needle=True)['furniture']
    assert not objects.choices(gm.map_data['tiles'][(1, 2)], who='Mira')[-1][0] == objects.DISARM
    ok, _text = gm.pick_lock('Mira', (1, 2), rng=FixedRng(1))
    assert ok and mira.hit_points < 40 and conditions.has(mira, 'poisoned') and 'needle' not in chest
    gm2 = session((hero('Mira', cls='Schurke', Intelligenz=20), (1, 1)))
    chest = furniture_at(gm2, (1, 2), 'chest', locked=True, needle=True)['furniture']
    found = gm2.search_needles(gm2.get_character_or_enemy_by_name('Mira'), rng=FixedRng(18))
    assert found and chest['needle_found']
    assert (objects.DISARM, f'Giftnadel entschärfen ({objects.TOOLS})') in objects.choices(
        gm2.map_data['tiles'][(1, 2)], who='Mira')
    assert 'Giftnadel' in map_look.describe(gm2.map_data['tiles'][(1, 2)], dm=False)
    ok, text = gm2.disarm_needle('Mira', (1, 2), rng=FixedRng(20), dm_override=True)
    assert ok and 'entfernt die Giftnadel' in text and 'needle' not in chest


# -- Geheimtüren ----------------------------------------------------------------------------
def test_a_secret_door_is_a_wall_until_found():
    kira = hero()
    gm = session((kira, (1, 1)))
    door = door_at(gm, (1, 2), secret=True)
    tile = gm.map_data['tiles'][(1, 2)]
    assert tile_blocks(tile) and not line_of_sight(gm.map_data, (1, 1), (1, 3))
    assert map_look.describe(tile, dm=False) == 'Wand.' and not map_look.usable(tile, dm=False)
    assert objects.choices(tile, who='Kira') == []
    assert 'Geheimtür' in map_look.describe(tile, dm=True)
    assert gm.toggle_door('Kira', (1, 2))[1] == 'Da ist nur Wand.'
    door['found'] = True
    assert not tile_blocks(tile) and map_look.usable(tile, dm=False)
    assert gm.toggle_door('Kira', (1, 2))[0] and door['open']


def test_search_and_passive_perception_find_secret_doors():
    kira = hero()
    gm = session((kira, (1, 1)))
    near = door_at(gm, (2, 3), secret=True, secret_dc=gm.passive_of(kira))
    far = door_at(gm, (1, 7), secret=True, secret_dc=29)
    gm.move_object('Kira', (1, 3), rng=FixedRng(5))
    assert near.get('found') and not far.get('found')
    assert gm.secret_found and gm.secret_found[0]['pos'] == (2, 3)
    result = gm.use_feature('Kira', 'search', None, None, rng=FixedRng(20))
    assert result['success'] and 'findet nichts' in result['text'] and not far.get('found')
    far['secret_dc'] = 20
    turn = gm.current_turn_index
    gm.turn_action_state.update(action_used=False, attacks_left=1)
    result = gm.use_feature('Kira', 'search', None, None, rng=FixedRng(20))
    assert turn == gm.current_turn_index and 'eine Geheimtür 4 Felder entfernt' in result['text'] and far['found']


# -- Steinfratze ----------------------------------------------------------------------------
def test_the_stone_face_hides_a_sphere_of_annihilation():
    lyra = caster('Lyra', level=5, Intelligenz=20)
    lyra.hit_points = lyra.max_hit_points = 60
    gm = session((lyra, (1, 1)))
    face = furniture_at(gm, (1, 2), traps.FACE)['furniture']
    keys = [k for k, _t in objects.choices(gm.map_data['tiles'][(1, 2)])]
    assert keys == [objects.STUDY, objects.REACH] and map_look.usable(gm.map_data['tiles'][(1, 2)], dm=False)
    ok, text = gm.study_face('Lyra', (1, 2), rng=FixedRng(15))
    assert ok and 'Kugel der Vernichtung' in text and face['known']
    assert 'Kugel der Vernichtung' in map_look.describe(gm.map_data['tiles'][(1, 2)], dm=False)
    ok, text = gm.reach_into_face('Lyra', (1, 2), rng=FixedRng(5))
    assert ok and lyra.hit_points == 40  # 4W10 Energie = 20
