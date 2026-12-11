"""Verfolgungsjagd (core/chase.py)."""
import pytest

from core import chase, conditions
from tests.test_class_features import FixedRng, Seq, goblin, hero, session


def test_a_chase_needs_both_sides_and_orders_by_initiative():
    with pytest.raises(ValueError):
        chase.Chase([goblin()], [])
    run = chase.Chase([goblin()], [hero()], 30, rng=FixedRng(15))
    assert [r.name for r in run.runners] == ['Kira', 'Goblin #1']  # Geschicklichkeit +3 vor +0
    assert run.runners[0].free == 3 + 2  # Konstitution 14
    assert 'Vorsprung 9 m' in run.log[0]


def test_extra_dashes_cost_a_constitution_check_or_exhaustion():
    kira, gob = hero(), goblin()
    run = chase.Chase([gob], [kira], 300, rng=FixedRng(15))
    runner = run.runners[0]
    runner.dashes = runner.free  # alle freien Spurts verbraucht
    run.rng = FixedRng(1)
    lines = run.turn(dash=True)
    assert any('Erschöpfung 1' in line for line in lines) and conditions.exhaustion(kira) == 1


def test_exhaustion_five_drops_out_of_the_chase():
    kira, gob = hero(), goblin()
    conditions.set_exhaustion(kira, 4)
    run = chase.Chase([gob], [kira], 300, rng=FixedRng(15))
    run.runners[0].dashes = 99
    run.rng = FixedRng(1)
    lines = run.turn(dash=True)
    assert run.runners[0].state == 'erschöpft' and run.over()
    assert lines[-1].startswith('Die Jagd ist vorbei.')


def test_a_pursuer_close_at_the_end_of_the_round_catches_the_quarry():
    run = chase.Chase([goblin()], [hero()], 30, rng=FixedRng(15))
    lines = run.turn(dash=True)  # Kira spurtet 18 m, der Goblin ist noch nicht losgelaufen
    assert not any('gestellt' in line for line in lines) and not run.over()
    lines = run.turn()  # Goblin läuft 9 m: Rundenende, Kira steht bei ihm
    assert any('Kira holt Goblin #1 ein: Goblin #1 ist gestellt.' in line for line in lines)
    assert run.runners[1].state == 'gestellt' and run.over()


def test_the_quarry_escapes_when_every_pursuer_gives_up():
    run = chase.Chase([goblin()], [hero()], 30, rng=FixedRng(15))
    lines = run.turn(give_up=True)
    assert run.runners[1].state == 'entkommen' and run.over()
    assert lines[-1] == 'Die Jagd ist vorbei. Goblin #1: entkommen.'


def test_quarry_out_of_sight_escapes_with_stealth_but_never_while_seen():
    run = chase.Chase([goblin()], [hero()], 100, rng=FixedRng(15))
    run.turn()  # Kira läuft
    lines = run.turn()  # Goblin läuft, Rundenende: 30 m Vorsprung, außer Sicht
    assert any('entkommt' in line for line in lines) and run.runners[1].state == 'entkommen'
    close = chase.Chase([goblin()], [hero()], 40, 'wildnis', rng=FixedRng(15))  # 12 m < 18 m
    close.turn()
    lines = close.turn()
    assert not any('Heimlichkeit' in line for line in lines) and not close.over()


def test_a_complication_slows_the_next_runner():
    gob = goblin(hp=20)
    run = chase.Chase([gob], [hero()], 60, rng=Seq(15, 15, 3, 1, 4, 20))
    lines = run.turn()  # Kira läuft, Zwischenfall für den Goblin
    assert any('Zwischenfall für Goblin #1: Ein streunender Hund' in line for line in lines)
    lines = run.turn()
    assert any('verliert 1,5 m, 4 Schaden' in line for line in lines) and gob.hp == 16
    assert any('Goblin #1 läuft 7,5 m' in line for line in lines)


def test_the_dm_can_stop_the_chase():
    run = chase.Chase([goblin()], [hero()], 30, rng=FixedRng(15))
    lines = run.stop()
    assert run.over() and 'beendet die Jagd' in lines[0]


def test_combat_counts_as_over_after_victory():
    """Nach dem Sieg bleiben die Helden in der Initiative; Reise, Freizeit und Jagd sind trotzdem frei."""
    gob = goblin(hp=1)
    gm = session((hero(), (1, 1)), (gob, (1, 2)))
    assert gm.in_combat()
    gob.hp = 0
    assert gm.handle_character_death(gob.name) == 'VICTORY'
    assert gm.initiative_order and not gm.in_combat()
