"""Lebendiges Charakterbild: Gesichter je Mimik und Verletzung, Bewegungsablauf und Auslöser."""
import random
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PIL import ImageChops

from core import appearance, portrait
from ui import face_motion
from ui.face_motion import FaceMotion


def _look(race='mensch', **changes):
    look = appearance.default_appearance(race, 'kira')
    look.update(changes)
    return appearance.normalize(look, race)


def _geo(look, race='mensch', glance=0):
    return portrait.Geo(appearance.race_profile(race), look, glance)


def _rgb(image, x, y):
    return image.getpixel((int(round(x)), int(round(y))))[:3]


def _changed_box(a, b):
    return ImageChops.difference(a, b).convert('RGB').getbbox()


def _count(image, rgb):
    data, target = image.convert('RGB').tobytes(), bytes(rgb)
    return sum(1 for i in range(0, len(data), 3) if data[i:i + 3] == target)


def _draw(look, race='mensch', mood='idle', stage=0, glance=0, frame=0):
    """Zeichnung vor der Nachbearbeitung des Stils (Rastern im Pixelstil): Mimik, Blick und Wunden lassen sich
    so Bildpunkt für Bildpunkt prüfen."""
    return portrait.portrait(look, appearance.race_profile(race), mood, stage, glance, frame, finish=False)


def _pupil(look, glance=0, side=-1):
    geo = _geo(look, glance=glance)
    ex, ey = geo.F(side * geo.eye_u, geo.eye_v)
    return ex + glance * 3, ey + 1


def test_health_stage_thresholds():
    stage = appearance.health_stage
    assert [stage(r) for r in (1.0, 0.8, 0.79, 0.6, 0.45, 0.25, 0.19, 0.01, 0, -1)] == [0, 0, 1, 1, 2, 3, 4, 4, 5, 5]
    assert stage(None) == 0 and stage('x') == 0


@pytest.mark.parametrize('race', ['mensch', 'elf', 'zwerg', 'halbork', 'tiefling', 'drachenblütiger', 'gnom'])
def test_plain_face_equals_portrait_and_every_variant_renders(race):
    look = _look(race)
    base = appearance.render(look, race)
    assert appearance.render_face(look, race) == base
    for mood in appearance.MOODS:
        for stage in range(6):
            image = appearance.render_face(look, race, mood, stage, 1, 1)
            assert image.size == (appearance.PORTRAIT, appearance.PORTRAIT) and image.mode == 'RGBA'
    for mood in ('pain', 'attack', 'heal'):
        assert appearance.render_face(look, race, mood) != base, (race, mood)
    assert appearance.render_face(look, race, stage=4) != base
    assert appearance.render_face(look, race, stage=5) != base


def test_glance_turns_the_head_like_doom():
    look = _look(accessory='keins', beard='keiner', hair_style='kurz', eye_shape='rund')
    base = _draw(look)
    body = base.crop((0, 214, 256, 256))
    for glance in (-1, 1):
        face = _draw(look, glance=glance)
        assert _changed_box(base, face)
        assert face.crop((0, 214, 256, 256)) == body  # nur Kopf und Hals drehen sich, der Körper bleibt
        x, y = _pupil(look, glance)
        assert _rgb(face, x, y) == portrait.DARK  # Pupille sitzt in Blickrichtung
        assert _rgb(base, x, y) != portrait.DARK
    for stage in range(5):
        for mood in ('idle', 'blink'):
            assert _draw(look, 'mensch', mood, stage, -1) != \
                _draw(look, 'mensch', mood, stage, 1)


def test_blink_only_touches_the_eyes():
    look = _look(accessory='keins', beard='keiner', eye_shape='rund')
    geo = _geo(look)
    base = _draw(look)
    blink = _draw(look, mood='blink')
    x0, y0, x1, y1 = _changed_box(base, blink)
    left, top = geo.F(-geo.eye_u - 0.35, geo.eye_v - 0.3)
    right, bottom = geo.F(geo.eye_u + 0.35, geo.eye_v + 0.2)
    assert left <= x0 and x1 <= right and top <= y0 and y1 <= bottom
    assert _rgb(blink, *_pupil(look)) != portrait.DARK


def test_pain_attack_heal_and_unconscious_faces():
    look = _look(accessory='keins', beard='keiner', eye_shape='rund')
    geo = _geo(look)
    pain = _draw(look, mood='pain')
    assert _rgb(pain, geo.fx, geo.mouth_y + 1) == portrait.DARK  # Mund weit auf
    attack = _draw(look, mood='attack')
    assert _rgb(attack, geo.fx + 3, geo.mouth_y - 2) == portrait.WHITE  # Zähne gefletscht
    heal = _draw(look, mood='heal')
    assert _rgb(heal, 44, 72) == portrait.HEAL_CORE  # grüne Funken
    assert _draw(look, mood='heal', frame=1) != heal
    down = _draw(look, stage=5)
    base = _draw(look)
    assert _rgb(down, *_pupil(look)) != portrait.DARK  # Augen zu
    cheek = geo.F(-0.6, 0.62)
    assert _rgb(down, *cheek) != _rgb(base, *cheek)  # graue Haut


def test_wounds_and_pallor_stay_on_skin():
    look = _look(accessory='keins', beard='keiner', hair_style='kurz')
    geo = _geo(look)
    base = _draw(look)
    hair = geo.H(0, -1.08)
    for stage in range(1, 5):
        image = _draw(look, stage=stage)
        assert image.crop((0, 214, 256, 256)) == base.crop((0, 214, 256, 256)), stage  # Kleidung bleibt
        assert _rgb(image, *hair) == _rgb(base, *hair), stage  # Haare bleiben
    heavy, light = _draw(look, stage=4), _draw(look, stage=1)
    assert _count(heavy, portrait.BLOOD) > _count(light, portrait.BLOOD) > 0


def test_eye_patch_stays_put():
    look = _look(accessory='augenklappe', beard='keiner')
    geo = _geo(look)
    center = geo.F(-geo.eye_u, geo.eye_v)
    base = _draw(look)
    patch = set(portrait.ramp((54, 44, 50)))
    assert _rgb(base, *center) in patch
    for mood in ('blink', 'pain', 'attack'):
        assert _rgb(_draw(look, mood=mood), *center) == _rgb(base, *center)
        turned = _draw(look, mood=mood, glance=-1)
        moved = _geo(look, glance=-1).F(-geo.eye_u, geo.eye_v)
        assert _rgb(turned, *moved) in patch  # dreht sich mit dem Gesicht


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
