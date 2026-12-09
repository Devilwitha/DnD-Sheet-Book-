"""Charakterbogen als PDF (core/sheet_export.py, utils/sheet_pdf.py) und Notizen auf dem Bogen."""
import pytest

from core import character_actions, sheet_export
from core.character import Character
from utils.formats import ValidationError, validate_character


def hero(race='Halbling (Leichtfuß-Halbling)', cls='Schurke', name='Mira', level=1, **abilities):
    figure = Character(name, race, cls)
    figure.base_abilities = {'Stärke': 10, 'Geschicklichkeit': 16, 'Konstitution': 13, 'Intelligenz': 12,
                             'Weisheit': 10, 'Charisma': 14, **abilities}
    figure.level = level
    figure.selected_skills = ['Heimlichkeit', 'Wahrnehmung']
    figure.background = 'Scharlatan'
    figure.alignment = 'Chaotisch gut'
    figure.ideals = 'Freiheit'
    figure.initialize_character()
    figure.class_choices = {'expertise': ['Heimlichkeit']}
    figure.equipped_weapon = 'Rapier'
    figure.currency = {'KP': 3, 'SP': 0, 'EP': 0, 'GM': 15, 'PP': 0}
    return figure


def test_sheet_data_matches_the_rules_of_the_app():
    from core import rules
    mira = hero()
    data = sheet_export.sheet(mira)
    assert data['name'] == 'Mira' and data['subtitle'] == 'Halbling (Leichtfuß-Halbling) · Schurke 1'
    facts = dict(data['facts'])
    assert facts['Hintergrund'] == 'Scharlatan' and facts['Gesinnung'] == 'Chaotisch gut'
    assert facts['Erfahrung'] == '0 / 300 EP'
    combat = dict(data['combat'])
    assert combat['Rüstungsklasse'] == str(mira.armor_class) and combat['Bewegung'] == '7,5 m'
    assert combat['Passive Wahrnehmung'] == str(rules.passive_perception(mira))
    assert combat['Trefferwürfel 1W8'] == '1 / 1'
    assert 'Volk' not in facts and not any(p.startswith('Saving Throw') for p in data['proficiencies'])
    abilities = {row[0]: row for row in data['abilities']}
    assert abilities['Geschicklichkeit'][1] == 18 and abilities['Geschicklichkeit'][4] is True  # Schurken-Rettungswurf
    skills = {row[0]: row for row in data['skills']}
    assert skills['Heimlichkeit'][3] == '••' and skills['Wahrnehmung'][3] == '•' and skills['Athletik'][3] == ''
    assert skills['Heimlichkeit'][2] == rules.signed(rules.skill_bonus(mira, 'Heimlichkeit'))
    assert data['attacks'][0][0] == 'Rapier' and 'ausgerüstet' in data['attacks'][0][3]
    assert data['attacks'][0][1] == rules.signed(rules.weapon_profile(mira)['to_hit'])
    assert any(name == 'Volk: Glückspilz' for name, _desc in data['features'])
    assert data['currency'].startswith('3 ') and 'Gold' in data['currency']
    assert ('Ideale', 'Freiheit') in data['personality']
    assert data['spellcasting'] is None
    assert len(data['portrait']) == 32 and len(data['portrait'][0]) == 32


def test_spellcasters_list_slots_spells_and_race_spells():
    zed = hero('Tiefling', 'Magier', 'Zed', Intelligenz=16)
    zed.spells.setdefault(1, []).append('Magisches Geschoss')
    zed.current_spell_slots['1'] = 1
    info = sheet_export.sheet(zed)['spellcasting']
    assert info['ability'] == 'Intelligenz' and info['dc'] == 13
    assert info['slots'] == [(1, 1, 2)]
    assert 'Thaumaturgie' in info['spells'][0] and 'Thaumaturgie' in info['race']
    assert info['race_line'].startswith('Zauber aus dem Volk: SG')


def test_file_names_are_safe():
    assert sheet_export.file_name(hero(name='Brann der Kühne')) == 'Charakterbogen-Brann-der-Kühne.pdf'
    assert sheet_export.file_name(hero(name='../..')) == 'Charakterbogen-Held.pdf'


def test_pdf_shows_name_values_features_and_notes(tmp_path):
    pypdf = pytest.importorskip('pypdf')
    from utils.sheet_pdf import build_sheet
    mira = hero()
    mira.notes = 'Schuldet Brann 5 Gold.\nSucht den Dieb vom Markt.'
    target = build_sheet(mira, tmp_path / 'mira.pdf', '9.9.9')
    reader = pypdf.PdfReader(str(target))
    text = ' '.join(' '.join(page.extract_text().split()) for page in reader.pages)
    for expected in ('Mira', 'Schurke 1', 'Rüstungsklasse', 'Heimlichkeit', 'Rapier', 'Glückspilz',
                     'Schuldet Brann 5 Gold.', 'Sucht den Dieb vom Markt.', 'Version 9.9.9'):
        assert expected in text, expected
    assert 1 <= len(reader.pages) <= 4
    assert reader.metadata.title == 'Charakterbogen Mira'


def test_pdf_builds_for_every_race_and_class(tmp_path):
    from utils.data_manager import CLASS_DATA, RACE_DATA
    from utils.sheet_pdf import build_sheet
    for index, (race, cls) in enumerate(zip(sorted(RACE_DATA), sorted(CLASS_DATA) * 2)):
        figure = hero(race, cls, f'Held{index}', level=3)
        target = build_sheet(figure, tmp_path / f'{index}.pdf')
        assert target.read_bytes().startswith(b'%PDF')


def test_sheet_export_builds_into_the_app_folder(tmp_path):
    from ui import sheet_export as ui_export
    target = ui_export.build(hero(), '1.0', folder=tmp_path / 'sheets')
    assert target == tmp_path / 'sheets' / 'Charakterbogen-Mira.pdf' and target.stat().st_size > 2000


def test_deliver_names_the_character_sheet(tmp_path, monkeypatch):
    from ui import manual_export
    pdf = tmp_path / 'Charakterbogen-Mira.pdf'
    pdf.write_bytes(b'%PDF-1.4 Bogen')
    messages = []
    monkeypatch.setattr(manual_export, 'documents_dir', lambda: tmp_path / 'Dokumente')
    monkeypatch.setattr(manual_export, 'open_file', lambda path: None)
    target = manual_export.deliver(pdf, platform='win', notify=messages.append, label='Charakterbogen')
    assert target == tmp_path / 'Dokumente' / 'DnD Lokal' / pdf.name
    assert messages[0].startswith('Charakterbogen gespeichert und geöffnet')


# -- Notizen ----------------------------------------------------------------------------------
def test_notes_are_saved_with_the_character():
    mira = hero()
    mira.notes = 'Der Wirt weiß mehr, als er sagt.'
    restored = Character.from_dict(mira.to_dict())
    assert restored.notes == 'Der Wirt weiß mehr, als er sagt.'
    old = mira.to_dict()
    del old['notes']
    assert Character.from_dict(old).notes == ''
    with pytest.raises(ValidationError):
        validate_character(dict(mira.to_dict(), notes=['keine', 'Liste']))


def test_players_change_notes_through_the_dm():
    mira = hero()
    changed, message = character_actions.apply_character_action(mira, 'set_notes', {'text': 'Karte im Stiefel'})
    assert changed.notes == 'Karte im Stiefel' and mira.notes == '' and 'Notizen' in message
    with pytest.raises(ValueError):
        character_actions.apply_character_action(mira, 'set_notes', {'text': 'x' * (character_actions.NOTES_MAX + 1)})
    with pytest.raises(ValueError):
        character_actions.apply_character_action(mira, 'set_notes', {'text': 42})
