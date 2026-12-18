"""Wählbare Stile der Charakterbilder: Pixel, Realistisch, Zeichnung, Skizze, Buntglas, Neon, Aquarell."""
import sys
import threading
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from PIL import ImageChops, ImageFilter

from core import appearance, portrait


MOODS = ('idle', 'blink', 'pain', 'attack', 'heal')


def _look(seed='stil-test', race='mensch'):
    return appearance.default_appearance(race, seed)


def _changed(a, b):
    difference = ImageChops.difference(a.convert('RGBA'), b.convert('RGBA'))
    return any(channel.getbbox() for channel in difference.split())  # getbbox() von RGBA sähe nur Alpha


@pytest.fixture
def avatar(monkeypatch):
    """ui.avatar mit nachgebildeten Kivy-Teilen, die conftest nicht bereitstellt."""
    for name in ('kivy.graphics.texture', 'kivy.metrics', 'kivy.uix.widget', 'kivy.uix.colorpicker'):
        if name not in sys.modules:
            monkeypatch.setitem(sys.modules, name, MagicMock())
    from ui import avatar as module
    return module


@pytest.fixture(autouse=True)
def _pixel_afterwards():
    yield
    appearance.set_style('pixel')


@pytest.mark.parametrize('style', portrait.STYLES)
def test_every_style_draws_every_mood(style):
    look, profile = _look(), appearance.race_profile('mensch')
    calm = portrait.portrait(look, profile, style=style)
    assert calm.size == (portrait.S, portrait.S) and calm.mode == 'RGBA'
    for mood in MOODS[1:]:
        image = portrait.portrait(look, profile, mood, style=style)
        assert image.size == (portrait.S, portrait.S) and image.mode == 'RGBA'
        assert _changed(calm, image), (style, mood)
    for stage in range(1, 6):
        assert _changed(calm, portrait.portrait(look, profile, stage=stage, style=style)), (style, stage)


def test_styles_look_different_and_unknown_means_pixel():
    look, profile = _look(), appearance.race_profile('mensch')
    images = {style: portrait.portrait(look, profile, style=style) for style in portrait.STYLES}
    for i, a in enumerate(portrait.STYLES):
        for b in portrait.STYLES[i + 1:]:
            assert _changed(images[a], images[b]), (a, b)
    assert not _changed(images['pixel'], portrait.portrait(look, profile, style='oelbild'))


def test_style_is_set_only_while_drawing_and_only_in_this_thread():
    look, profile = _look(), appearance.race_profile('mensch')
    assert portrait._style() == 'pixel'
    seen = []
    original = portrait._draw

    def draw(*args):
        seen.append(portrait._style())
        other = []
        thread = threading.Thread(target=lambda: other.append(portrait._style()))
        thread.start()
        thread.join()
        seen.append(other[0])
        return original(*args)

    with patch.object(portrait, '_draw', draw):
        portrait.portrait(look, profile, style='skizze')
    assert seen == ['skizze', 'pixel']
    assert portrait._style() == 'pixel'

    with patch.object(portrait, '_draw', side_effect=RuntimeError('kaputt')):
        with pytest.raises(RuntimeError):
            portrait.portrait(look, profile, style='zeichnung')
    assert portrait._style() == 'pixel'


def test_pixel_style_is_made_of_square_blocks_from_one_palette():
    look, profile = _look('block-test'), appearance.race_profile('mensch')
    palette = portrait._stable_palette(look, profile)
    allowed = {tuple(palette.getpalette()[i:i + 3]) for i in range(0, 3 * 256, 3)}
    for mood in MOODS:
        image = portrait.portrait(look, profile, mood, stage=3 if mood == 'pain' else 0)
        small = image.resize((portrait.S // portrait.BLOCK,) * 2, resample=0)
        assert not _changed(small.resize(image.size, resample=0), image), mood
        colours = {rgba[:3] for _count, rgba in image.getcolors(1 << 16) if rgba[3]}
        assert colours <= allowed, mood
    assert portrait._stable_palette(look, profile) is palette  # einmal je Aussehen berechnet


def test_stained_glass_leads_cloth_but_keeps_the_face_in_one_piece():
    img = portrait.Image.new('RGBA', (portrait.S, portrait.S), (0, 0, 0, 0))
    img.paste((40, 90, 200, 255), (16, 16, 240, 240))
    skin = portrait.rect(16, 16, 127, 239)
    glass = portrait._glass(img, skin)
    lead = portrait.Image.new('RGB', glass.size, portrait.LEAD)
    leaded = ImageChops.difference(glass.convert('RGB'), lead).convert('L').point([255] + [0] * 255)

    def count(box):
        return sum(leaded.crop(box).tobytes()) // 255

    assert count((40, 40, 110, 216)) == 0  # das Gesicht: ein Stück
    assert count((146, 40, 216, 216)) > 300  # der Stoff: viele Stücke
    assert glass.getpixel((8, 128))[3] == 0 and glass.getpixel((15, 128))[:3] == portrait.LEAD  # Bleirahmen


def test_neon_glows_beyond_a_figure_that_stays_dark_between_the_tubes():
    look, profile = _look(), appearance.race_profile('mensch')
    drawing = portrait.portrait(look, profile, style='pixel', finish=False).getchannel('A').tobytes()
    neon = portrait.portrait(look, profile, style='neon')
    alpha = neon.getchannel('A').tobytes()
    assert sum(1 for a, d in zip(alpha, drawing) if d == 0 and 0 < a < 255) > 2000  # Schein um die Figur
    red, green, blue, _alpha = neon.split()
    light = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    near = light.point([0] * 200 + [255] * 56).filter(ImageFilter.MaxFilter(9)).tobytes()
    between = sorted(v for v, d, n in zip(light.tobytes(), drawing, near) if d == 255 and not n)
    assert len(between) > 2000 and between[len(between) // 2] < 64


def test_watercolour_runs_out_at_the_bottom_with_soft_edges():
    look, profile = _look(), appearance.race_profile('mensch')
    pixel = portrait.portrait(look, profile).getchannel('A')
    water = portrait.portrait(look, profile, style='aquarell').getchannel('A')
    bottom = (0, portrait.S - 12, portrait.S, portrait.S)
    assert any(pixel.crop(bottom).tobytes()) and not any(water.crop(bottom).tobytes())
    assert not any(water.crop((0, 0, portrait.S, 4)).tobytes())  # nichts vom unteren Rand rutscht nach oben
    assert sum(1 for a in water.tobytes() if 0 < a < 255) > 1500  # ausgefranster, weicher Rand


@pytest.mark.parametrize('style', ('skizze', 'buntglas', 'aquarell'))
def test_healing_sparkles_stay_bright_green_after_the_style(style):
    look, profile = _look(), appearance.race_profile('mensch')
    image = portrait.portrait(look, profile, 'heal', style=style)
    colours = {rgba[:3] for _count, rgba in image.getcolors(1 << 16)}
    assert portrait.HEAL_GLOW in colours and portrait.HEAL_CORE in colours


@pytest.mark.parametrize('style', portrait.STYLES)
def test_every_style_is_quick(style):
    profile = appearance.race_profile('elf')
    start = time.perf_counter()
    for n in range(3):
        portrait.portrait(_look(f'tempo-{style}-{n}', 'elf'), profile, 'pain', stage=2, style=style)
    assert (time.perf_counter() - start) / 3 < 1.0


def test_chosen_style_reaches_every_picture_and_has_its_own_cache():
    look = appearance.normalize(_look(), 'mensch')
    assert appearance.set_style('unbekannt') == 'pixel' and appearance.style() == 'pixel'
    pixel = appearance.render(look, 'mensch')
    assert appearance.set_style('zeichnung') == 'zeichnung'
    drawn = appearance.render(look, 'mensch')
    assert _changed(pixel, drawn)
    assert not _changed(drawn, appearance.render(look, 'mensch', style='zeichnung'))
    assert not _changed(pixel, appearance.render(look, 'mensch', style='pixel'))
    face = appearance.render_face(look, 'mensch', 'pain')
    assert not _changed(face, appearance.render_face(look, 'mensch', 'pain', style='zeichnung'))
    assert _changed(face, appearance.render_face(look, 'mensch', 'pain', style='skizze'))
    bandit = appearance.enemy_image('Banditenchef')
    appearance.set_style('pixel')
    assert _changed(bandit, appearance.enemy_image('Banditenchef'))


def test_style_setting_defaults_to_pixel_and_is_kept(tmp_path):
    from utils import helpers
    with patch.object(helpers, 'SETTINGS_FILE', str(tmp_path / 'fehlt.json')):
        assert helpers.load_settings()['portrait_style'] == 'pixel'
    stored = tmp_path / 'settings.json'
    stored.write_text('{"portrait_style": "skizze"}', encoding='utf-8')
    with patch.object(helpers, 'SETTINGS_FILE', str(stored)):
        assert helpers.load_settings()['portrait_style'] == 'skizze'


def test_design_page_offers_the_styles_and_saves_the_choice(avatar):
    kv = Path('ui/customizationsettingsscreen.kv').read_text(encoding='utf-8')
    assert 'id: portrait_style_grid' in kv and 'Charakterbilder' in kv
    from ui.customization_settings_screen import CustomizationSettingsScreen
    screen = object.__new__(CustomizationSettingsScreen)
    built, saved = [], []
    screen.build_style_buttons = built.append
    with patch('ui.customization_settings_screen.load_settings', lambda: {'portrait_style': 'pixel'}), \
            patch('ui.customization_settings_screen.save_settings', saved.append), \
            patch.object(avatar, 'apply_style', side_effect=appearance.set_style) as apply_style:
        screen.select_portrait_style('realistisch')
        screen.select_portrait_style('quatsch')
    assert [call.args[0] for call in apply_style.call_args_list] == ['realistisch', 'quatsch']
    assert [s['portrait_style'] for s in saved] == ['realistisch', 'pixel']
    assert built == ['realistisch', 'pixel']


def test_avatar_textures_are_kept_apart_per_style(avatar):
    avatar.apply_style('pixel')
    look = _look()
    created = []
    with patch.object(avatar, '_texture', side_effect=lambda key, factory, style=None: created.append(key)):
        avatar.character_texture(look, 'Mensch')
        avatar.character_texture(look, 'Mensch', style='skizze')
        avatar.face_texture(look, 'Mensch', 'pain')
        avatar.enemy_texture('Banditenchef')
        avatar.apply_style('realistisch')
        avatar.face_texture(look, 'Mensch', 'pain')
        avatar.enemy_texture('Banditenchef')
    assert [key[-1] for key in created] == ['pixel', 'skizze', 'pixel', 'pixel', 'realistisch', 'realistisch']
    assert appearance.style() == 'realistisch'
