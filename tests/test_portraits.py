"""Charakterbilder in 256 × 256 im 16-Bit-Stil: Auswahl, Bereinigung, Gegner und Rückfall ohne Pillow."""
import time

import pytest
from PIL import ImageChops

from core import appearance, portrait


def _changed(a, b):
    return ImageChops.difference(a, b).convert('RGB').getbbox() is not None


def _base(race='mensch', **changes):
    look = appearance.default_appearance(race, 'portrait-test')
    look.update(accessory='keins', beard='keiner', mark='keine', jewelry='keins', necklace='keine',
                hair_style='kurz', outfit='tunika')
    look.update(changes)
    return appearance.normalize(look, race)


# Wo eine Einstellung sichtbar wird: Hörner nur bei Tieflingen, Gesichtszüge nicht bei Schnauzen.
_RACE_FOR = {'horns': 'tiefling'}


@pytest.mark.parametrize('field', sorted(appearance.OPTIONS))
def test_every_option_renders_and_changes_the_portrait(field):
    race = _RACE_FOR.get(field, 'mensch')
    values = appearance.OPTIONS[field]
    images = {}
    for value in values:
        look = _base(race, **{field: value})
        assert look[field] == value
        image = appearance.render(look, race)
        assert image.size == (appearance.PORTRAIT, appearance.PORTRAIT) and image.mode == 'RGBA'
        images[value] = image
    first = images[values[0]]
    for value in values[1:]:
        assert _changed(first, images[value]), (field, value)


def test_jewelry_shows_under_long_hair_and_on_dragonborn():
    for race, hair in (('Zwerg', 'lang'), ('Elf', 'lang'), ('Halbling', 'locken'), ('Drachenblütiger', 'kurz')):
        look = _base(race, hair_style=hair)
        plain = appearance.render(dict(look, jewelry='keins'), race)
        for value in appearance.OPTIONS['jewelry'][1:]:
            assert _changed(plain, appearance.render(dict(look, jewelry=value), race)), (race, value)


@pytest.mark.parametrize('field', sorted(appearance.PALETTES))
def test_colour_choices_change_the_portrait(field):
    look = _base(necklace='amulett', accessory='stirnreif')
    palette = appearance.PALETTES[field]
    a = appearance.render(dict(look, **{field: palette[0]}))
    b = appearance.render(dict(look, **{field: palette[1]}))
    assert _changed(a, b), field


def test_old_characters_without_appearance_keep_their_look():
    # Werte des früheren Zufallsaussehens (vor den Charakterbildern) bleiben gleich.
    old = {
        ('Elf (Hochelf)', 'abc'): {'skin': 4, 'hair_style': 'kurz', 'hair_color': 'efe0a8', 'beard': 'keiner',
                                   'eyes': '2a2a2a', 'outfit': 'robe', 'outfit_color': '2e6e7a',
                                   'accessory': 'keins', 'mark': 'keine'},
        ('Zwerg', 'char-1'): {'skin': 0, 'hair_style': 'lang', 'hair_color': 'f2f2f2', 'beard': 'lang',
                              'eyes': '8a8a9a', 'outfit': 'leder', 'outfit_color': '5a3e7a', 'accessory': 'kapuze',
                              'mark': 'keine'},
        ('Tiefling', 'zed'): {'skin': 4, 'hair_style': 'kurz', 'hair_color': '1c1714', 'beard': 'stoppeln',
                              'eyes': '7d4bd6', 'outfit': 'tunika', 'outfit_color': '2e4a7a', 'accessory': 'keins',
                              'mark': 'narbe'},
        ('', 'x'): {'skin': 5, 'hair_style': 'lang', 'hair_color': 'a8381f', 'beard': 'kurz', 'eyes': '3f8a4a',
                    'outfit': 'robe', 'outfit_color': 'c9c9d1', 'accessory': 'keins', 'mark': 'keine'},
    }
    for (race, seed), expected in old.items():
        look = appearance.default_appearance(race, seed)
        assert {k: look[k] for k in expected} == expected, race
        assert set(look) == set(appearance.OPTIONS) | set(appearance.PALETTES) | {'skin'}


def test_old_earrings_move_to_jewelry_and_unknown_values_are_replaced():
    look = appearance.normalize({'accessory': 'ohrring', 'hair_style': 'kurz'}, 'Mensch', 'x')
    assert look['accessory'] == 'keins' and look['jewelry'] == 'ohrringe'
    kept = appearance.normalize({'accessory': 'ohrring', 'jewelry': 'kreolen'}, 'Mensch', 'x')
    assert kept['jewelry'] == 'kreolen'
    broken = appearance.normalize({'nose': 'rüssel', 'metal': 'ffffff', 'horns': 7, 'face': None}, 'Elf', 'x')
    assert broken['nose'] in appearance.OPTIONS['nose'] and broken['metal'] in appearance.METAL_COLORS
    assert broken['horns'] in appearance.OPTIONS['horns'] and broken['face'] in appearance.OPTIONS['face']
    assert appearance.value_label({'necklace': 'torques'}, 'necklace') == 'Halsreif'
    assert appearance.swatch({'metal': 'c9ced8'}, 'metal') == (0xc9, 0xce, 0xd8)
    assert appearance.cycle({'beard': 'koteletten'}, 'beard', 1)['beard'] == 'keiner'


def test_random_looks_use_the_new_choices():
    seen = {field: set() for field in ('hair_style', 'beard', 'accessory', 'outfit')}
    for _ in range(80):
        look = appearance.random_appearance('Mensch')
        assert appearance.normalize(look, 'Mensch') == look
        for field in seen:
            seen[field].add(look[field])
    assert len(seen['hair_style']) > 8 and len(seen['outfit']) > 6
    assert seen['hair_style'] - {'kurz', 'lang', 'zopf', 'locken', 'irokese', 'dutt', 'glatze'}
    dwarf = appearance.random_appearance('Zwerg')
    assert dwarf['beard'] in ('lang', 'vollbart', 'geflochten', 'gabel')


def test_editor_shows_only_fields_that_matter():
    FIELDS, visible_fields = appearance.EDITOR_FIELDS, appearance.visible_fields
    assert set(FIELDS) == set(appearance.OPTIONS) | set(appearance.PALETTES) | {'skin'}
    assert all(field in appearance.LABELS for field in FIELDS)
    assert all(value in appearance.LABELS for values in appearance.OPTIONS.values() for value in values)
    assert 'horns' in visible_fields('Tiefling') and 'horns' not in visible_fields('Mensch')
    dragon = visible_fields('Drachenblütiger')
    assert not {'hair_style', 'beard', 'nose', 'mouth', 'brows', 'face'} & set(dragon)
    assert {'eye_shape', 'eyes', 'outfit', 'jewelry', 'necklace', 'metal'} <= set(dragon)


def test_humanoid_enemies_get_portraits_and_beasts_keep_sprites():
    for name in ('Goblin #1', 'Ork', 'Grottenschrat', 'Zombie', 'Kobold', 'Gnoll', 'Oger', 'Troll', 'Banditenchef'):
        assert appearance.enemy_image(name).size == (appearance.PORTRAIT, appearance.PORTRAIT), name
    for name in ('Wolf', 'Skeleton', 'Giant Spider', 'Mimic', 'Kraken', 'Treuer Hund #1'):
        assert appearance.enemy_image(name).size == (appearance.SIZE, appearance.SIZE), name
    assert appearance.enemy_image('Goblin #3') == appearance.enemy_image('Goblin')
    assert _changed(appearance.enemy_image('Goblin'), appearance.enemy_image('Ork'))
    assert appearance.enemy_image('Treuer Hund #1') == appearance.enemy_image('Mastiff')


def test_portraits_are_cached_and_quick():
    look = _base(hair_style='rastas', beard='vollbart', accessory='hoernerhelm', outfit='platte')
    start = time.perf_counter()
    first = appearance.render_face(look, 'Zwerg', 'pain', 2)
    assert time.perf_counter() - start < 1.0
    assert appearance.render_face(look, 'Zwerg', 'pain', 2) is first
    assert appearance.render_face(look, 'Zwerg', 'idle', 0, 0, 1) is appearance.render(look, 'Zwerg')


def test_backdrop_is_a_dithered_gradient():
    image = portrait.backdrop((40, 48, 80), (90, 120, 220))
    assert image.size == (96, 96) and image.mode == 'RGBA'
    centre, corner = image.getpixel((48, 40)), image.getpixel((1, 1))
    assert sum(centre[:3]) > sum(corner[:3])
    assert len(set(image.convert('RGB').tobytes()[i:i + 3] for i in range(0, 96 * 96 * 3, 3))) <= 5


def test_without_pillow_the_small_sprites_are_used(monkeypatch):
    monkeypatch.setattr(appearance, '_portrait', None)
    look = _base()
    rows = appearance.render(look)
    assert len(rows) == appearance.SIZE and appearance.image_size(rows) == appearance.SIZE
    assert appearance.render_face(look, mood='pain', stage=3) == rows
    assert appearance.enemy_image('Goblin') == appearance.enemy_sprite('Goblin')
