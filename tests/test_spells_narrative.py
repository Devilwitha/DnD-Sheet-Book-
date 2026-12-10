"""Alle 319 SRD-Zauber sind wirkbar: Wirkzeit, Ritual, Konzentration und Dauer aus core/spell_meta.py; Zauber ohne
Kartenwirkung (Erzählzauber) kosten Zauberplatz und Aktion und beginnen die Konzentration."""
import pytest

from core import spells
from core.character_actions import apply_character_action
from core.spell_meta import META
from tests.test_spells_in_combat import FixedRng, caster, goblin, session
from utils.data_manager import SPELL_DATA


def test_every_spell_has_srd_data_and_concentration_follows_the_srd():
    assert set(META) == set(SPELL_DATA) and len(META) == 319
    assert all(m[1] in ('action', 'bonus', 'reaction') or m[1][0].isdigit() for m in META.values())
    srd = {n for n, m in META.items() if m[3]}
    assert srd - spells.CONCENTRATION == {'Verzögerter Feuerball'}  # explodiert in der App sofort
    assert {'Eiswand', 'Vampirische Berührung', 'Magie entdecken'} <= spells.CONCENTRATION
    assert META['Federfall'][1] == 'reaction' and META['Identifizieren'][2] and META['Gegenzauber'][1] == 'reaction'
    assert spells.info_line('Feuerball') == 'Wirkzeit 1 Aktion · Reichweite 45 m · V, G, M · Dauer sofort'
    assert spells.info_line('Magie entdecken').endswith('Dauer 10 Minuten · Konzentration · Ritual')
    assert spells.duration_rounds('Magie entdecken') == 100 and spells.duration_rounds('Feuerball') == 0
    assert spells.long_cast('Elementar herbeizaubern') == '1 Minute' and spells.long_cast('Feuerball') is None


def test_all_known_spells_are_castable_and_utility_spells_say_who_decides():
    mage = caster(level=5, spells_known={0: ['Magierhand'], 1: ['Federfall', 'Identifizieren', 'Schild'],
                                         3: ['Gegenzauber', 'Feuerball']})
    listed = {e['name']: e for e in spells.castable(mage)}
    assert set(listed) == {'Magierhand', 'Federfall', 'Identifizieren', 'Gegenzauber', 'Feuerball'}
    assert listed['Federfall']['effect']['reaction'] and listed['Identifizieren']['ritual']
    assert not listed['Feuerball']['ritual'] and listed['Feuerball']['effect'].get('kind') == 'save'
    text = spells.summary(mage, 'Identifizieren')
    assert text.startswith('Wirkzeit 1 Minute · Reichweite Berührung') and spells.NARRATIVE_NOTE in text
    assert [e['name'] for e in spells.castable(mage, reactions_only=True)] == ['Federfall', 'Gegenzauber']
    assert not spells.needs_target('Identifizieren') and spells.needs_target('Feuerball')


def test_feather_fall_is_a_reaction_on_another_turn_and_uses_slot_and_reaction():
    mage = caster(level=5, spells_known={1: ['Federfall'], 3: ['Gegenzauber']})
    gob = goblin()
    gm = session((gob, (0, 6)), (mage, (0, 0)))  # der Goblin ist am Zug
    slots = mage.current_spell_slots['1']
    result = gm.cast_spell_action(mage.name, 'Federfall', 1, None)
    assert result['success'] and result['narrative'] and mage.current_spell_slots['1'] == slots - 1
    assert 'Fallgeschwindigkeit' in result['text'] and spells.NARRATIVE_NOTE in result['text']
    assert gm.reaction_used(mage) and gm.turn_action_state.get('action_used') is False  # der Goblin handelt weiter
    again = gm.cast_spell_action(mage.name, 'Gegenzauber', 3, None)
    assert not again['success'] and 'Reaktion' in again['reason']


def test_utility_spell_costs_the_action_and_starts_concentration():
    mage = caster(level=3, spells_known={1: ['Magie entdecken'], 2: ['Unsichtbarkeit']})
    gm = session((mage, (0, 0)), (goblin(), (7, 11)))
    result = gm.cast_spell_action(mage.name, 'Magie entdecken', 1, None)
    assert result['success'] and mage.concentration == {'spell': 'Magie entdecken', 'rounds': 100}
    assert gm.turn_action_state['action_used']
    assert 'Keine Aktion' in gm.cast_spell_action(mage.name, 'Unsichtbarkeit', 2, (0, 0))['reason']


def test_rituals_need_no_slot_but_only_outside_combat_and_only_for_ritual_casters():
    mage = caster(level=3, spells_known={1: ['Identifizieren', 'Magie entdecken']})
    gm = session((mage, (0, 0)), (goblin(), (7, 11)))
    refused = gm.cast_spell_action(mage.name, 'Magie entdecken', 1, None, ritual=True)
    assert not refused['success'] and 'außerhalb des Kampfs' in refused['reason']
    assert '10 Runden' in gm.cast_spell_action(mage.name, 'Identifizieren', 1, None)['text']  # Wirkzeit 1 Minute
    gm.end_concentration(mage, 'Kampf vorbei')
    gm.initiative_order, gm.current_turn_index = [], -1
    slots = dict(mage.current_spell_slots)
    done = gm.cast_spell_action(mage.name, 'Identifizieren', 1, None, ritual=True)
    assert done['success'] and '(Ritual)' in done['text'] and mage.current_spell_slots == slots
    fighter = caster('Kira', 'Kämpfer', level=3, spells_known={1: ['Identifizieren']})
    assert not spells.can_ritual(fighter, 'Identifizieren')
    assert not gm.cast_spell_action(fighter.name, 'Identifizieren', 1, None, ritual=True)['success']
    assert not spells.can_ritual(mage, 'Feuerball')


def test_sheet_ritual_keeps_the_slot_and_is_refused_for_non_ritual_spells():
    mage = caster(level=3, spells_known={1: ['Identifizieren', 'Magisches Geschoss']})
    slots = dict(mage.current_spell_slots)
    changed, message = apply_character_action(mage, 'cast_spell', {'spell': 'Identifizieren', 'ritual': True})
    assert changed.current_spell_slots == slots and 'als Ritual' in message
    with pytest.raises(ValueError):
        apply_character_action(mage, 'cast_spell', {'spell': 'Magisches Geschoss', 'ritual': True})


def test_vampiric_touch_needs_concentration_and_drains_again_on_later_turns():
    mage = caster(level=5, spells_known={3: ['Vampirische Berührung']})
    mage.max_hit_points, mage.hit_points = 40, 1
    gob = goblin(hp=60)
    gm = session((mage, (0, 0)), (gob, (0, 1)))
    first = gm.cast_spell_action(mage.name, 'Vampirische Berührung', 3, (0, 1), rng=FixedRng(15))
    assert first['success'] and mage.concentration['spell'] == 'Vampirische Berührung'
    assert gob.hp == 60 - 18 and mage.hit_points == 1 + 9
    gm.end_turn()
    gm.end_turn()
    again = gm.use_feature(mage.name, 'sustain', 0, (0, 1), rng=FixedRng(15))
    assert again['success'] and gob.hp == 60 - 36 and mage.hit_points == 1 + 18, again
