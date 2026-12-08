"""Unterklassen, Wahlen beim Aufstieg, Mehrfachklassen, Talent Ringer, Packen und Stoßen."""
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from core import class_features as cf
from core import conditions, items, progression
from core.character import Character
from tests.test_class_features import FixedRng, Seq, goblin, hero, session, turn_of
from utils.formats import ValidationError, validate_character


def level_to(char, level, **extra):
    """Steigt in der Hauptklasse bis ``level`` auf (Attributspunkte nach Bedarf in Stärke/Konstitution)."""
    while char.level < level:
        choices = dict(extra.get(char.level + 1, {}))
        plan = progression.plan(char, choices.get('class'))
        if plan['asi'] and not choices.get('feat') and 'ability_increase' not in choices:
            choices['ability_increase'] = ['Konstitution', 'Konstitution']
        choices.setdefault('hp_roll', 1)
        char.level_up(choices)
    return char


# -- Unterklassen und Wahlen ----------------------------------------------------------------
def test_single_subclass_is_taken_on_level_up_and_changes_the_rules():
    kira = level_to(hero(level=1), 3)
    assert kira.subclasses == {'Kämpfer': 'champion'}
    assert cf.crit_threshold(kira) == 19
    assert any(f['name'].startswith('Unterklasse:') for f in kira.features)
    gob = goblin(hp=200)
    gm = session((kira, (0, 0)), (gob, (0, 1)))
    result = gm.handle_attack(kira.name, gob.name, rng=FixedRng(19))
    assert result['hit'] and any('kritisch ab 19' in n for n in result['notes'])


def test_plan_lists_the_choices_of_the_next_level():
    druid = hero('Dru', 'Druide', level=1, Weisheit=16)
    plan = progression.plan(druid)
    keys = [spec['key'] for spec in plan['choices']]
    assert plan['class_level'] == 2 and keys[:1] == ['subclass']
    assert 'land' in keys and 'land_cantrip' in keys
    gated = next(s for s in plan['choices'] if s['key'] == 'land')
    assert gated['only_if'] in (None, ('subclass', 'land'))


def test_druid_needs_a_valid_land_and_gets_its_spells_later():
    druid = hero('Dru', 'Druide', level=1, Weisheit=16)
    with pytest.raises(ValueError, match='Land des Zirkels'):
        druid.level_up({'land': 'Mond', 'hp_roll': 1})
    cantrip = next(n for n in progression.spell_list('Druide')[0] if n not in progression.known_spells(druid))
    druid.level_up({'land': 'Arktis', 'land_cantrip': cantrip, 'hp_roll': 1})
    assert druid.subclasses == {'Druide': 'land'} and druid.class_choices['land'] == 'Arktis'
    assert cantrip in druid.spells[0]
    druid.level_up({'hp_roll': 1})
    assert 'Person festhalten' in progression.known_spells(druid)


def test_hunter_choices_are_required_text_values():
    ranger = hero('Rin', 'Waldläufer', level=2, style='Archery')
    with pytest.raises(ValueError):
        ranger.level_up({'hunter_prey': 'nope', 'hp_roll': 1})
    ranger.level_up({'hunter_prey': 'colossus', 'hp_roll': 1})
    assert ranger.subclasses['Waldläufer'] == 'hunter' and cf.choice(ranger, 'hunter_prey') == 'colossus'


def test_rogue_expertise_doubles_proficiency():
    rogue = hero('Ria', 'Schurke', level=5, Geschicklichkeit=16)
    skill = 'Heimlichkeit'
    rogue.selected_skills = [skill]
    rogue.recalculate_derived()
    from core import rules
    before = rules.skill_bonus(rogue, skill)
    rogue.level_up({'expertise': [skill, 'Diebeswerkzeug'], 'hp_roll': 1})
    assert cf.expertise(rogue) >= {skill, 'Diebeswerkzeug'}
    assert rules.skill_bonus(rogue, skill) == before + cf.proficiency(rogue)


def test_grappler_feat_replaces_the_ability_increase():
    kira = hero(level=3)
    kira.subclasses = {'Kämpfer': 'champion'}
    with pytest.raises(ValueError, match='Attributsauswahl'):
        kira.level_up({'feat': 'grappler', 'ability_increase': ['Stärke', 'Stärke'], 'hp_roll': 1})
    strength = kira.base_abilities['Stärke']
    kira.level_up({'feat': 'grappler', 'hp_roll': 1})
    assert kira.feats == ['grappler'] and kira.base_abilities['Stärke'] == strength
    weak = hero(level=3, Stärke=10)
    weak.subclasses = {'Kämpfer': 'champion'}
    with pytest.raises(ValueError, match='Stärke 13'):
        weak.level_up({'feat': 'grappler', 'hp_roll': 1})


def test_draconic_sorcerer_has_natural_armor_and_more_hit_points():
    sor = hero('Sora', 'Hexenmeister', level=3, Geschicklichkeit=16)
    assert sor.subclasses == {'Hexenmeister': 'draconic'}  # einzige Blutlinie, schon auf Stufe 1
    dex = (sor.abilities['Geschicklichkeit'] - 10) // 2
    assert items.armor_class(sor)[0] == 13 + dex
    assert cf.hp_bonus(sor) == 3 and cf.dragon_type(sor) == ''
    sor.class_choices = {'dragon': 'Rot'}
    assert cf.dragon_type(sor) == 'Feuer'
    fresh = Character('Neu', 'Mensch', 'Hexenmeister')
    fresh.base_abilities = dict(sor.base_abilities)
    fresh.initialize_character()
    plain = (fresh.abilities['Konstitution'] - 10) // 2 + 6
    assert fresh.max_hit_points == plain + 1  # Drakonische Widerstandskraft schon bei der Erstellung


def test_old_saves_get_their_single_subclass_and_its_hit_points():
    sor = hero('Sora', 'Hexenmeister', level=4)
    data = sor.to_dict()
    data['subclasses'] = {}
    data['max_hit_points'] -= 4
    data['hit_points'] = data['max_hit_points']
    old = Character.from_dict(data)
    old.initialize_character()
    assert old.subclasses == {'Hexenmeister': 'draconic'}
    assert old.max_hit_points == sor.max_hit_points and old.hit_points == old.max_hit_points


# -- Wahlen nachholen --------------------------------------------------------------------------
def test_pending_choices_cover_level_one_and_old_saves():
    rogue = hero('Ria', 'Schurke', level=1)
    rogue.selected_skills = ['Heimlichkeit', 'Akrobatik']
    rogue.recalculate_derived()
    spec = next(s for s in progression.pending_choices(rogue) if s['key'] == 'expertise')
    assert spec['count'] == 2 and 'Diebeswerkzeug' in [o[0] for o in spec['options']]
    with pytest.raises(ValueError, match='genau 2'):
        rogue.apply_pending_choices({'expertise': ['Heimlichkeit']})
    with pytest.raises(ValueError, match='nicht'):
        rogue.apply_pending_choices({'dragon': 'Rot'})
    rogue.apply_pending_choices({'expertise': ['Heimlichkeit', 'Diebeswerkzeug']})
    assert cf.expertise(rogue) == {'Heimlichkeit', 'Diebeswerkzeug'}
    assert not [s for s in progression.pending_choices(rogue) if s['key'] == 'expertise']
    paladin = hero('Pia', 'Paladin', level=5)
    keys = [s['key'] for s in progression.pending_choices(paladin)]
    assert keys == ['style']
    paladin.apply_pending_choices({'style': 'Defense'})
    assert paladin.fighting_style == 'Defense' and progression.pending_choices(paladin) == []
    sor = hero('Sora', 'Hexenmeister', level=3)
    keys = {s['key']: s['count'] for s in progression.pending_choices(sor)}
    assert keys == {'dragon': 1, 'metamagic': 2}


def test_warlock_tome_cantrips_follow_the_pact():
    lock = hero('Lok', 'Paktmagier', level=3)
    lock.class_choices = {'invocations': ['armor_shadows', 'beast_speech']}
    keys = [s['key'] for s in progression.pending_choices(lock)]
    assert keys == ['pact', 'tome_cantrips']
    cantrips = [o[0] for o in next(s for s in progression.pending_choices(lock) if s['key'] == 'tome_cantrips')['options']][:3]
    with pytest.raises(ValueError, match='Pakt|tome'):
        lock.apply_pending_choices({'pact': 'blade', 'tome_cantrips': cantrips})
    lock.apply_pending_choices({'pact': 'tome', 'tome_cantrips': cantrips})
    assert set(cantrips) <= set(lock.spells[0]) and cf.pact(lock) == 'tome'


def test_players_send_pending_choices_as_a_character_action():
    from core.character_actions import apply_character_action
    paladin = hero('Pia', 'Paladin', level=2)
    changed, message = apply_character_action(paladin, 'class_choices', {'choices': {'style': 'Defense'}})
    assert changed.fighting_style == 'Defense' and paladin.fighting_style is None
    assert message == 'Pia wählt: Kampfstil: Verteidigung.'
    with pytest.raises(ValueError):
        apply_character_action(paladin, 'class_choices', {'choices': 'x'})


def test_berserker_frenzy_grants_a_bonus_attack_and_costs_exhaustion():
    brak = hero('Brak', 'Barbar', level=3, weapon='Großschwert')
    brak.subclasses = {'Barbar': 'berserker'}
    gob = goblin(hp=200)
    gm = session((brak, (0, 0)), (gob, (0, 1)))
    assert gm.use_feature(brak.name, 'rage', 1)['success'] and cf.frenzied(brak)
    assert gm.handle_attack(brak.name, gob.name, rng=FixedRng(15))['success']
    assert cf.find_action(brak, 'frenzy_attack') is not None
    assert 'Bonusaktion' in gm.use_feature(brak.name, 'frenzy_attack')['reason']  # erst ab dem nächsten Zug
    turn_of(gm, brak.name)
    assert gm.handle_attack(brak.name, gob.name, rng=FixedRng(15))['success']
    assert gm.use_feature(brak.name, 'frenzy_attack')['success']
    assert gm.handle_attack(brak.name, gob.name, rng=FixedRng(15))['success']
    cf.end_rage(brak)
    assert conditions.exhaustion(brak) == 1


def test_new_fields_survive_saving_and_reject_bad_values():
    kira = hero(level=5)
    kira.subclasses = {'Kämpfer': 'champion'}
    kira.class_choices = {'styles': ['Archery'], 'expertise': ['Athletik']}
    kira.feats = ['grappler']
    kira.multiclass = {'Schurke': 1}
    copy = Character.from_dict(kira.to_dict())
    assert (copy.subclasses, copy.feats, copy.multiclass) == (kira.subclasses, ['grappler'], {'Schurke': 1})
    assert copy.class_choices['styles'] == ['Archery']
    data = kira.to_dict()
    data.update(subclasses={'Kämpfer': 'nope', 'Magier': 'evocation'}, feats=['nope', 'grappler'])
    clean = validate_character(data)
    assert clean['subclasses'] == {'Magier': 'evocation'} and clean['feats'] == ['grappler']
    for value in ({'Schurke': 5}, {'Schurke': 0}, {'Schurke': 'x'}):
        data = kira.to_dict()
        data['multiclass'] = value
        with pytest.raises(ValidationError):
            validate_character(data)


# -- Mehrfachklassen ------------------------------------------------------------------------
def test_multiclass_needs_thirteen_in_both_classes():
    kira = hero(level=2, Intelligenz=10)
    assert 'Magier braucht' in progression.multiclass_problem(kira, 'Magier')
    with pytest.raises(ValueError, match='Magier braucht'):
        kira.level_up({'class': 'Magier', 'hp_roll': 1})
    assert progression.multiclass_problem(kira, 'Paladin') == ''


def test_multiclass_level_up_adds_the_new_class():
    kira = hero(level=2)
    kira.level_up({'class': 'Paladin', 'hp_roll': 3})
    assert kira.level == 3 and kira.multiclass == {'Paladin': 1}
    assert cf.class_levels(kira) == {'Kämpfer': 2, 'Paladin': 1}
    assert progression.hit_die_pool(kira) == [10, 10, 10]
    assert cf.find_action(kira, 'lay_on_hands') is not None
    assert cf.attacks_per_action(kira) == 1
    assert 'Schilde' in kira.feature_proficiencies()


def test_multiclass_spell_slots_follow_the_combined_table():
    cleric = hero('Cleo', 'Kleriker', level=5, Intelligenz=14, Weisheit=16)
    cleric.subclasses = {'Kleriker': 'life'}
    cleric.multiclass = {'Magier': 2}
    slots = progression.spell_slots(cleric)
    assert (slots['1'], slots['2'], slots['3']) == (4, 3, 2)
    pal = hero('Pia', 'Paladin', level=6, Charisma=16)
    pal.multiclass = {'Paktmagier': 2}
    slots = progression.spell_slots(pal)
    assert slots['1'] == 3 + 2  # Paladin 4 ⇒ Zauberstufe 2 (3 Plätze), dazu 2 Paktplätze Grad 1


def test_multiclass_does_not_stack_extra_attacks():
    kira = hero(level=7)
    kira.multiclass = {'Paladin': 5}
    kira.level = 12
    assert cf.attacks_per_action(kira) == 2


# -- Packen und Stoßen ------------------------------------------------------------------------
def test_grapple_replaces_an_attack_and_holds_the_target():
    kira = hero(level=5, weapon='Langschwert')
    gob = goblin(hp=200)
    gm = session((kira, (0, 0)), (gob, (0, 1)))
    result = gm.use_feature(kira.name, 'grapple', None, (0, 1), rng=Seq(20, 1))
    assert result['success'] and conditions.has(gob, 'grappled')
    assert gm.turn_action_state['attacks_left'] == 1
    assert gm.handle_attack(kira.name, gob.name, rng=FixedRng(15))['success']
    assert 'Kein Angriff' in gm.use_feature(kira.name, 'grapple', None, (0, 1))['reason']


def test_grappler_feat_gives_advantage_against_the_grappled_target():
    kira = hero(level=4, weapon='Langschwert')
    kira.feats = ['grappler']
    gob = goblin(hp=200)
    gm = session((kira, (0, 0)), (gob, (0, 1)))
    gm.use_feature(kira.name, 'grapple', None, (0, 1), rng=Seq(20, 1))
    turn_of(gm, kira.name)
    result = gm.handle_attack(kira.name, gob.name, rng=FixedRng(15))
    assert result['success'] and 'Vorteil (Ringer)' in result['roll_detail']
    other = goblin('Goblin #2', hp=200)
    assert not gm.grappled_by(other, kira)


def test_shove_knocks_prone_or_pushes_away():
    kira = hero(level=5)
    gob = goblin(hp=200)
    gm = session((kira, (0, 0)), (gob, (0, 1)))
    assert gm.use_feature(kira.name, 'shove', 0, (0, 1), rng=Seq(20, 1))['success']
    assert conditions.has(gob, 'prone')
    result = gm.use_feature(kira.name, 'shove', 1, (0, 1), rng=Seq(20, 1))
    assert result['success'] and gm.find_object_pos(gob.name) == (0, 2)


def test_failed_contest_still_uses_the_attack():
    kira = hero(level=1)
    gob = goblin(hp=200)
    gm = session((kira, (0, 0)), (gob, (0, 1)))
    result = gm.use_feature(kira.name, 'grapple', None, (0, 1), rng=Seq(1, 20))
    assert result['success'] and 'misslungen' in result['text'] and not conditions.has(gob, 'grappled')
    assert gm.turn_action_state['attacks_left'] == 0


# -- Bildschirm ------------------------------------------------------------------------------
class FakeWidget:
    """Kleiner Ersatz für Kivy-Widgets (Kivy ist in den Tests nur eine Attrappe): Werte und bind-Rückrufe."""
    defaults = {}

    def __init__(self, **kwargs):
        object.__setattr__(self, '_binds', {})
        object.__setattr__(self, 'children', [])
        for key, value in {'disabled': False, **self.defaults}.items():
            object.__setattr__(self, key, value)
        for key, value in kwargs.items():
            if key.startswith('on_'):
                self._binds.setdefault(key, []).append(value)
            else:
                object.__setattr__(self, key, value)

    def bind(self, **kwargs):
        for key, callback in kwargs.items():
            self._binds.setdefault(key, []).append(callback)

    def __setattr__(self, key, value):
        object.__setattr__(self, key, value)
        for callback in self._binds.get(key, []):
            callback(self, value)

    def setter(self, key):
        return lambda widget, value: setattr(widget, key, value)

    def add_widget(self, widget):
        self.children.append(widget)

    def clear_widgets(self):
        self.children.clear()


class FakeToggle(FakeWidget):
    defaults = {'state': 'normal'}


def fake_widgets(monkeypatch, *modules):
    import ui.choice_form as form
    for module in (form,) + modules:
        for name in ('Label', 'Button', 'BoxLayout', 'Spinner', 'GridLayout', 'ScrollView'):
            if hasattr(module, name):
                monkeypatch.setattr(module, name, FakeWidget)
        if hasattr(module, 'ToggleButton'):
            monkeypatch.setattr(module, 'ToggleButton', FakeToggle)


def level_screen(char, monkeypatch):
    import ui.level_up_screen as module
    fake_widgets(monkeypatch, module)
    s = module.LevelUpScreen()
    s.ids.level_up_layout = FakeWidget()
    s.ids.title_label = FakeWidget(text='')
    s.show_popup = MagicMock()
    sheet = MagicMock()
    s.manager = SimpleNamespace(current='level_up', get_screen=lambda name: sheet)
    s.set_character(char)
    return s


def test_level_screen_requires_open_choices_and_sends_them(monkeypatch):
    druid = hero('Dru', 'Druide', level=1, Weisheit=16)
    s = level_screen(druid, monkeypatch)
    assert s.plan['class'] == 'Druide' and 'land' in s.choice_buttons
    s.confirm_level_up()
    assert druid.level == 1 and 'Land des Zirkels' in s.show_popup.call_args.args[1]
    _kind, buttons, _count = s.choice_buttons['land']
    next(b for b in buttons if b.choice_value == 'Küste').state = 'down'
    kind, widgets, _count = s.choice_buttons['land_cantrip']
    if kind == 'toggle':
        widgets[0].state = 'down'
    else:
        widgets[0].text = widgets[0].values[0]
    s.confirm_level_up()
    assert druid.level == 2 and druid.class_choices['land'] == 'Küste'
    assert s.manager.current == 'sheet'


def test_level_screen_switches_to_a_new_class_and_rejects_impossible_ones(monkeypatch):
    kira = hero(level=2, Intelligenz=10)
    s = level_screen(kira, monkeypatch)
    labels = s.class_spinner.values
    wizard = next(label for label in labels if label.startswith('Magier'))
    s.class_spinner.text = wizard
    assert s.plan['class'] == 'Kämpfer' and s.show_popup.called
    paladin = next(label for label in labels if label.startswith('Paladin'))
    s.class_spinner.text = paladin
    assert s.plan['class'] == 'Paladin' and s.plan['new_class']
    s.confirm_level_up()
    assert kira.multiclass == {'Paladin': 1}


def test_level_screen_feat_disables_ability_points(monkeypatch):
    kira = hero(level=3)
    kira.subclasses = {'Kämpfer': 'champion'}
    s = level_screen(kira, monkeypatch)
    _kind, buttons, _count = s.choice_buttons['feat']
    assert s.choice_values['feat'] == ''
    for button in buttons:  # Kivy-Gruppe: nur ein Knopf gedrückt
        button.state = 'down' if button.choice_value == 'grappler' else 'normal'
    assert all(plus.disabled for plus, _minus in s.ability_buttons.values())
    s.confirm_level_up()
    assert kira.level == 4 and kira.feats == ['grappler']


def class_choice_popup(monkeypatch, char, client=False):
    import ui.character_sheet as module
    fake_widgets(monkeypatch, module)
    monkeypatch.setattr(module, 'apply_styles_to_widget', lambda widget: None)
    monkeypatch.setattr(module, 'create_styled_popup',
                        lambda **kw: FakeWidget(**kw, open=MagicMock(), dismiss=MagicMock()))
    app = SimpleNamespace(request_character_action=MagicMock(return_value=True),
                          network_manager=SimpleNamespace(mode='client' if client else None))
    monkeypatch.setattr(module.App, 'get_running_app', lambda: app)
    sheet = module.CharacterSheet()
    sheet.character = char
    for name in ('show_popup', 'update_sheet', 'sync_character'):
        setattr(sheet, name, MagicMock())
    popup = sheet.show_class_choices()
    scroll, row = popup.content.children
    toggles = [w for w in scroll.children[0].children if isinstance(w, FakeToggle)]
    return sheet, app, toggles, row.children[0]


def press(button):
    for callback in button._binds['on_press']:
        callback(button)


def test_sheet_class_choices_apply_locally(monkeypatch):
    paladin = hero('Pia', 'Paladin', level=2)
    sheet, _app, toggles, save = class_choice_popup(monkeypatch, paladin)
    press(save)
    assert 'Kampfstil' in sheet.show_popup.call_args.args[1] and paladin.fighting_style is None
    next(t for t in toggles if t.choice_value == 'Defense').state = 'down'
    press(save)
    assert paladin.fighting_style == 'Defense' and sheet.sync_character.called
    assert 'Kampfstil: Verteidigung' in sheet.class_choice_lines()


def test_sheet_class_choices_go_to_the_dm_from_a_client(monkeypatch):
    paladin = hero('Pia', 'Paladin', level=2)
    _sheet, app, toggles, save = class_choice_popup(monkeypatch, paladin, client=True)
    next(t for t in toggles if t.choice_value == 'Dueling').state = 'down'
    press(save)
    app.request_character_action.assert_called_once_with('class_choices', choices={'style': 'Dueling'})
    assert paladin.fighting_style is None


# -- Metamagie ---------------------------------------------------------------------------------
def sorcerer(level=3, metamagic=('quickened', 'twinned'), spells_known=None):
    from tests.test_spells_in_combat import caster
    sor = caster('Sora', 'Hexenmeister', level=level, Charisma=16,
                 spells_known=spells_known or {0: ['Feuerpfeil', 'Giftstrahl'], 1: ['Brennende Hände']})
    sor.class_choices = {'metamagic': list(metamagic), 'dragon': 'Rot'}
    return sor


def test_quickened_spell_uses_the_bonus_action_and_sorcery_points():
    sor = sorcerer()
    gob = goblin(hp=200)
    gm = session((sor, (0, 0)), (gob, (0, 3)))
    result = gm.cast_spell_action(sor.name, 'Feuerpfeil', 0, (0, 3), metamagic='quickened', rng=FixedRng(15))
    assert result['success'] and 'Beschleunigter Zauber' in result['text']
    assert gm.turn_action_state['bonus_used'] and gm.action_ready()
    assert cf.resource_left(sor, 'sorcery') == 1
    assert 'anderes Ziel' in gm.cast_spell_action(sor.name, 'Feuerpfeil', 0, (0, 3), metamagic='twinned',
                                                  twin_pos=(0, 3))['reason']
    assert 'Nicht genug Zauberpunkte (2' in gm.cast_spell_action(sor.name, 'Feuerpfeil', 0, (0, 3),
                                                                 metamagic='quickened')['reason']


def test_twinned_spell_hits_two_targets_and_needs_a_single_target_spell():
    sor = sorcerer()
    a, b = goblin('Goblin #1', hp=200), goblin('Goblin #2', hp=200)
    gm = session((sor, (0, 0)), (a, (0, 3)), (b, (2, 3)))
    assert 'zweites' in gm.cast_spell_action(sor.name, 'Feuerpfeil', 0, (0, 3), metamagic='twinned')['reason']
    assert 'genau eine Kreatur' in gm.cast_spell_action(sor.name, 'Brennende Hände', 1, (0, 1),
                                                        metamagic='twinned', twin_pos=(2, 3))['reason']
    result = gm.cast_spell_action(sor.name, 'Feuerpfeil', 0, (0, 3), metamagic='twinned', twin_pos=(2, 3),
                                  rng=FixedRng(15))
    assert result['success'] and a.hp < 200 and b.hp < 200
    assert cf.resource_left(sor, 'sorcery') == 2  # Zaubertrick kostet 1


def test_unknown_metamagic_and_careful_heightened_rules():
    sor = sorcerer(level=5, metamagic=('careful', 'heightened', 'empowered'))
    assert 'kennst du nicht' in session((sor, (0, 0)), (goblin(), (0, 3))).cast_spell_action(
        sor.name, 'Feuerpfeil', 0, (0, 3), metamagic='quickened')['reason']
    friend = hero('Kira', level=3)
    gob = goblin(hp=200, saves={'Geschicklichkeit': 10})
    gm = session((sor, (0, 0)), (friend, (0, 1)), (gob, (1, 1)))
    friend.hit_points = friend.max_hit_points
    result = gm.cast_spell_action(sor.name, 'Brennende Hände', 1, (0, 1), metamagic='careful', rng=FixedRng(1))
    row = next(r for r in result['results'] if r['name'] == 'Kira')
    assert row['saved'] and 'Vorsichtiger Zauber' in row['roll'] and row['damage'] == (3 * 1) // 2
    turn_of(gm, sor.name)
    gob.hp = 200
    result = gm.cast_spell_action(sor.name, 'Giftstrahl', 0, (1, 1), metamagic='heightened', rng=Seq(20, 1))
    row = next(r for r in result['results'] if r['name'] == gob.name)
    assert 'Erhöhter Zauber' in row['roll'] and row['saved'] is False


def test_empowered_rerolls_low_damage_dice():
    from core.items import roll
    assert roll('4d6', Seq(1, 2, 6, 6, 5, 4), reroll_low=2) == 6 + 6 + 5 + 4  # 1 und 2 neu gewürfelt
    assert roll('2d6', Seq(1, 6, 5), reroll_low=1) == 5 + 6
    assert roll('2d6', Seq(1, 6, 5), reroll_low=0) == 7


def test_metamagic_travels_over_the_network():
    from ui.player_map_screen import spell_payload
    choice = {'name': 'Feuerpfeil', 'level': 0, 'metamagic': 'twinned', 'first': [0, 3]}
    assert spell_payload(choice, [2, 3]) == {'spell': 'Feuerpfeil', 'level': 0, 'pos': [0, 3],
                                             'metamagic': 'twinned', 'twin': [2, 3]}
    assert spell_payload({'name': 'Feuerpfeil', 'level': 0}, [1, 1]) == {'spell': 'Feuerpfeil', 'level': 0,
                                                                         'pos': [1, 1]}


# -- Tiergestalt ------------------------------------------------------------------------------
def druid(level=2):
    from tests.test_spells_in_combat import caster
    return caster('Dru', 'Druide', level=level, spells_known={0: ['Giftstrahl']})


def beast_option(char, name):
    return next(index for index, beast, _data in cf.wild_shape_beasts(char) if beast == name)


def test_wild_shape_limits_follow_the_druid_level():
    names = {beast for _i, beast, _d in cf.wild_shape_beasts(druid(2))}
    assert 'Wolf' in names and 'Brown Bear' not in names and 'Giant Bat' not in names
    assert 'Brown Bear' in {beast for _i, beast, _d in cf.wild_shape_beasts(druid(8))}
    assert cf.wild_shape_beasts(druid(1)) == []


def test_wild_shape_changes_stats_and_absorbs_damage_first():
    from utils.data_manager import ENEMY_DATA
    dru = druid(2)
    gob = goblin(hp=200)
    gm = session((dru, (0, 0)), (gob, (0, 1)))
    hp_before = dru.hit_points
    assert not gm.use_feature(dru.name, 'wild_shape', 9999)['success']  # Tier nicht erlaubt
    result = gm.use_feature(dru.name, 'wild_shape', beast_option(dru, 'Wolf'))
    wolf = ENEMY_DATA['Wolf']
    assert result['success'] and dru.wild_shape == {'beast': 'Wolf', 'hp': wolf['hp'], 'max_hp': wolf['hp']}
    assert dru.armor_class == wolf['ac'] and gm.movement_tiles(dru) == wolf['speed'] // 5
    assert cf.resource_left(dru, 'wild_shape') == 1
    assert 'Tiergestalt: Wolf' in ' '.join(cf.status_labels(dru))
    assert [e['key'] for e in cf.actions(dru)][0] == 'wild_shape_end'
    turn_of(gm, dru.name)
    assert 'nicht zaubern' in gm.cast_spell_action(dru.name, 'Giftstrahl', 0, (0, 1))['reason']
    attack = gm.handle_attack(dru.name, gob.name, rng=FixedRng(15))
    assert attack['attack_name'].startswith('Wolf:') and attack['hit']
    from core import combat
    out = combat.apply_damage(dru, wolf['hp'] + 3)
    assert dru.wild_shape is None and dru.hit_points == hp_before - 3
    assert out.get('wild_shape_ended') == 'Tiergestalt Wolf endet'
    assert dru.armor_class == items.armor_class(dru)[0] and 'Tiergestalt' not in ' '.join(items.armor_class(dru)[1])


def test_wild_shape_heals_the_beast_and_ends_on_a_long_rest_or_by_choice():
    from core import combat
    dru = druid(2)
    gm = session((dru, (0, 0)), (goblin(), (5, 5)))
    gm.use_feature(dru.name, 'wild_shape', beast_option(dru, 'Wolf'))
    dru.wild_shape['hp'] = 2
    assert combat.heal(dru, 5) == 5 and dru.wild_shape['hp'] == 7
    copy = Character.from_dict(dru.to_dict())
    assert copy.wild_shape == dru.wild_shape
    turn_of(gm, dru.name)
    assert gm.use_feature(dru.name, 'wild_shape_end')['success'] and dru.wild_shape is None
    gm.use_feature(dru.name, 'wild_shape', beast_option(dru, 'Wolf'), dm_override=True)
    dru.long_rest()
    assert dru.wild_shape is None and cf.resource_left(dru, 'wild_shape') == 2


def test_beast_picker_lists_allowed_beasts(monkeypatch):
    import ui.feature_picker as module
    for name in ('Label', 'Button', 'BoxLayout', 'GridLayout', 'ScrollView'):
        monkeypatch.setattr(module, name, FakeWidget)
    monkeypatch.setattr(module, 'create_styled_popup',
                        lambda **kw: FakeWidget(**kw, open=MagicMock(), dismiss=MagicMock()))
    picked = []
    popup = module.open_beast_picker(druid(2), picked.append)
    names = [b.beast[1] for b in popup.beast_buttons]
    assert 'Wolf' in names and 'Brown Bear' not in names
    wolf = next(b for b in popup.beast_buttons if b.beast[1] == 'Wolf')
    press_release = wolf._binds['on_release'][0]
    press_release(wolf)
    assert picked == [wolf.beast[0]]
