"""Lebendiges Charakterbild: Gesichter je Mimik und Verletzung, Bewegungsablauf und Auslöser."""
import random
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from core import appearance
from ui import face_motion
from ui.face_motion import FaceMotion


def _look(race='mensch', **changes):
    look = appearance.default_appearance(race, 'kira')
    look.update(changes)
    return appearance.normalize(look, race)


def _diff(a, b):
    return {(x, y) for y in range(appearance.SIZE) for x in range(appearance.SIZE) if a[y][x] != b[y][x]}


def test_health_stage_thresholds():
    stage = appearance.health_stage
    assert [stage(r) for r in (1.0, 0.8, 0.79, 0.6, 0.45, 0.25, 0.19, 0.01, 0, -1)] == [0, 0, 1, 1, 2, 3, 4, 4, 5, 5]
    assert stage(None) == 0 and stage('x') == 0


@pytest.mark.parametrize('race', ['mensch', 'elf', 'zwerg', 'halbork', 'tiefling', 'drachenblütiger', 'gnom'])
def test_plain_face_equals_sprite_and_every_variant_renders(race):
    look = _look(race)
    base = appearance.render(look, race)
    assert appearance.render_face(look, race) == base
    for mood in appearance.MOODS:
        for stage in range(6):
            rows = appearance.render_face(look, race, mood, stage, 1, 1)
            assert len(rows) == appearance.SIZE and all(len(row) == appearance.SIZE for row in rows)
    for mood in ('pain', 'attack', 'heal'):
        assert appearance.render_face(look, race, mood) != base, (race, mood)
    assert appearance.render_face(look, race, stage=4) != base
    assert appearance.render_face(look, race, stage=5) != base


def _solid_columns(rows, y):
    return [x for x in range(appearance.SIZE) if rows[y][x] is not None]


def test_glance_turns_the_head_like_doom():
    look = _look(accessory='keins', beard='keiner')
    base = appearance.render(look)
    eye, white = appearance._c(look['eyes']) + (255,), appearance.WHITE + (255,)
    lip = base[18][14]
    _cx, cy, _rx, ry = appearance._HEADS['normal']
    chin = int(cy + ry)
    for glance in (-1, 1):
        face = appearance.render_face(look, glance=glance)
        changed = _diff(base, face)
        # nur der Kopf dreht sich (samt Umriss direkt unter dem Kinn), der Körper bleibt
        assert changed and all(y <= chin + 1 for _x, y in changed)
        # Umriss des Kopfes einen Pixel, Gesicht zwei Pixel in Blickrichtung
        assert [x + glance for x in _solid_columns(base, 13)] == _solid_columns(face, 13)
        assert [face[18][x + 2 * glance] for x in range(14, 18)] == [lip] * 4
    left, right = appearance.render_face(look, glance=-1), appearance.render_face(look, glance=1)
    assert [left[14][x] for x in (10, 11, 16, 17)] == [eye, white, eye, white]  # Pupillen links
    assert [right[14][x] for x in (14, 15, 20, 21)] == [white, eye, white, eye]  # Pupillen rechts
    for stage in range(5):
        for mood in ('idle', 'blink'):
            assert appearance.render_face(look, 'mensch', mood, stage, -1) != \
                appearance.render_face(look, 'mensch', mood, stage, 1)


def test_blink_only_touches_the_eyes():
    look = _look(accessory='keins', beard='keiner')
    base = appearance.render(look)
    blink = appearance.render_face(look, mood='blink')
    assert _diff(base, blink) == {(12, 14), (13, 14), (18, 14), (19, 14)}
    assert blink[14][12] == blink[14][13] == blink[14][18] != appearance.WHITE + (255,)


def test_pain_attack_heal_and_unconscious_faces():
    look = _look(accessory='keins', beard='keiner')
    dark = appearance.DARK + (255,)
    pain = appearance.render_face(look, mood='pain')
    assert all(pain[18][x] == dark for x in range(14, 18))  # Mund weit auf
    attack = appearance.render_face(look, mood='attack')
    assert all(attack[18][x] == appearance.WHITE + (255,) for x in range(14, 18))  # Zähne gefletscht
    heal = appearance.render_face(look, mood='heal')
    sparkles = [(x, y) for x, y in appearance._SPARKLES[0]]
    assert all(heal[y][x] == appearance.HEAL_CORE + (255,) for x, y in sparkles)
    assert appearance.render_face(look, mood='heal', frame=1) != heal
    down = appearance.render_face(look, stage=5)
    base = appearance.render(look)
    assert down[14][13] != base[14][13] and down[14][13] == down[14][12]  # Augen zu
    assert down[16][12] != base[16][12]  # graue Haut


def test_wounds_and_pallor_stay_on_skin():
    look = _look(accessory='keins', beard='keiner')
    base = appearance.render(look)
    skin = appearance._c(appearance.SKIN_HUMAN[look['skin'] % len(appearance.SKIN_HUMAN)])
    tones = {appearance._shade(skin, f) + (255,) for f in appearance._SKIN_TONES}
    for stage in range(1, 5):
        changed = _diff(base, appearance.render_face(look, stage=stage)) - {(12, 14), (19, 14)}  # Augenweiß
        assert changed and all(base[y][x] in tones for x, y in changed), stage
    blood = appearance.BLOOD + (255,)
    heavy = appearance.render_face(look, stage=4)
    light = appearance.render_face(look, stage=1)
    count = lambda rows: sum(px == blood for row in rows for px in row)
    assert count(heavy) > count(light) > 0


def test_eye_patch_stays_put():
    look = _look(accessory='augenklappe', beard='keiner')
    base = appearance.render(look)
    for mood in ('blink', 'pain', 'attack'):
        assert appearance.render_face(look, mood=mood)[14][12] == base[14][12] == appearance.DARK + (255,)
        turned = appearance.render_face(look, mood=mood, glance=-1)
        assert turned[14][10] == turned[14][11] == appearance.DARK + (255,)  # dreht sich mit dem Gesicht


def test_motion_reacts_only_for_the_same_figure():
    motion = FaceMotion(random.Random(1))
    assert motion.health(1.0, 'Kira') is None  # erste Anzeige
    assert motion.health(0.5, 'Kira') == 'pain' and motion.mood == 'pain'
    assert motion.stage == 2
    motion.step(2.0)
    assert motion.mood is None
    assert motion.health(0.7, 'Kira') == 'heal'
    assert motion.health(0.2, 'Lia') is None  # andere Figur: keine Reaktion
    assert motion.health(None, 'Lia') is None and motion.stage == 0
    assert motion.health(None, 'Ork', hits=0) is None
    assert motion.health(None, 'Ork', hits=1) == 'pain'
    assert motion.health(None, 'Ork', hits=1) is None
    assert motion.health('kaputt', 'Ork') is None
    assert motion.health(1.0, 'Kira', hits=0) is None
    assert motion.health(1.0, 'Kira', hits=1) is None  # Trefferzähler vor den Lebenspunkten: noch nichts
    assert motion.health(0.6, 'Kira', hits=1) == 'pain'


def test_motion_frames_shake_tint_zoom_and_blink():
    motion = FaceMotion(random.Random(2))
    motion.react('pain')
    frame = motion.frame()
    assert frame['mood'] == 'pain' and frame['tint'] == face_motion.PAIN_TINT and frame['shake'] in (1, -1)
    motion.step(0.5)
    assert motion.frame()['shake'] == 0 and motion.frame()['tint'] is None
    motion.step(1.0)
    assert motion.frame()['mood'] in ('idle', 'blink')
    motion.react('attack')
    assert motion.frame()['zoom'] > 1
    motion.react('heal')
    assert motion.frame()['tint'] == face_motion.HEAL_TINT
    motion.react('unbekannt')
    assert motion.mood == 'heal'
    motion.step(2.0)
    seen = {motion.step(0.05)['mood'] for _ in range(300)}
    assert 'blink' in seen
    glances = [motion.step(0.1)['glance'] for _ in range(300)]
    assert set(glances) >= {-1, 0, 1}
    turns = sum(a != b for a, b in zip(glances, glances[1:]))
    assert 20 <= turns <= 45  # wie Doom etwa jede halbe bis knappe Sekunde ein neuer Blick (30 s)


def test_unconscious_face_lies_still():
    motion = FaceMotion(random.Random(3))
    motion.health(0, 'Kira')
    frames = [motion.step(0.1) for _ in range(80)]
    assert all(f['stage'] == 5 and f['glance'] == 0 and f['bob'] == 0 for f in frames)
    hurt = FaceMotion(random.Random(3))
    hurt.health(0.1, 'Kira')
    assert {hurt.step(0.1)['bob'] for _ in range(30)} == {0, 1}


def test_player_attack_and_spell_requests_trigger_the_attack_face():
    from ui.player_map_screen import PlayerMapScreen
    screen = object.__new__(PlayerMapScreen)
    card = MagicMock()
    screen.ids = {'my_figure_card': card}
    screen.app = SimpleNamespace(character=SimpleNamespace(name='Kira'),
                                 network_manager=SimpleNamespace(send_to_dm=lambda *a: True))
    screen._pending = False
    screen.update_ui = lambda: None
    screen._send('PLAYER_ATTACK', {'type': 'auto', 'enemy_name': 'Ork'})
    card.react.assert_called_once_with('Kira', 'attack')
    screen._pending = False
    screen._send('MOVE_OBJECT', {'name': 'Kira', 'to_pos': [1, 1]})
    assert card.react.call_count == 1
    screen._pending = False
    screen._send('CAST_SPELL', {'spell': 'Feuerpfeil'})
    assert card.react.call_count == 2


def test_dm_face_react_reaches_the_figure_card():
    from ui.dm_main_screen import DMMainScreen
    screen = object.__new__(DMMainScreen)
    card = MagicMock()
    screen.ids = {'figure_card': card}
    screen._face_react('Kira', 'attack')
    card.react.assert_called_once_with('Kira', 'attack')
    screen.ids = SimpleNamespace()
    screen._face_react('Kira', 'attack')  # ohne Karte kein Fehler
