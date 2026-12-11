"""Verfolgungsjagd (eigene Fassung der Verfolgungsregeln). Ohne Kivy.

Eine Jagd läuft außerhalb des Kampfrasters auf einer gedachten Strecke: Die Fliehenden starten mit Vorsprung, alle
handeln in Initiative-Reihenfolge. Wer am Zug ist, läuft sein Tempo oder spurtet (doppeltes Tempo). Jeder hat
3 + Konstitutionsmodifikator freie Spurts (mindestens 0); jeder weitere verlangt am Ende des Zugs einen
Konstitutionswurf SG 10, sonst eine Stufe Erschöpfung. Ab Stufe 5 bleibt man liegen und scheidet aus.

Nach jedem Zug würfelt die App einen W20: Bei 1 bis 10 trifft ein Zwischenfall den nächsten Teilnehmer (Wurf gegen
SG, sonst weniger Bewegung und manchmal Schaden). Steht am Ende einer Runde ein Verfolger höchstens 1,5 m
hinter einem Fliehenden (oder vor ihm), ist dieser gestellt. Sonst versucht jeder Fliehende, der außer Sicht ist
(Vorsprung ab 9 m in der Stadt, ab 18 m in der Wildnis), zu entkommen: Heimlichkeit gegen die beste passive
Wahrnehmung der Verfolger. Wer nie außer Sicht ist, entkommt nicht. Geben alle Verfolger auf oder brechen
zusammen, sind die Fliehenden entkommen.
"""
import random

QUARRY, PURSUER = 'flieht', 'verfolgt'
SIDE_LABELS = {QUARRY: 'Flieht', PURSUER: 'Verfolgt'}
TERRAINS = {'stadt': 'Stadt', 'wildnis': 'Wildnis'}
SIGHT_FT = {'stadt': 30, 'wildnis': 60}  # ab diesem Vorsprung ist ein Fliehender außer Sicht
CATCH_FT = 5
DASH_DC = 10
COMPLICATION_ON = 10  # W20 bis hierher: Zwischenfall

# Zwischenfälle: (Text, Attribut, Fertigkeit, SG, Fuß weniger, Schaden); Attribut None: ohne Wurf
COMPLICATIONS = {
    'stadt': (
        ('Ein Marktstand kippt in den Weg', 'Geschicklichkeit', 'Akrobatik', 10, 10, ''),
        ('Eine dichte Menschenmenge', 'Stärke', 'Athletik', 10, 10, ''),
        ('Ein streunender Hund schnappt nach den Beinen', 'Geschicklichkeit', 'Akrobatik', 12, 5, '1d4'),
        ('Wäscheleinen hängen quer über der Gasse', 'Geschicklichkeit', 'Akrobatik', 10, 5, ''),
        ('Eine Lache aus Öl und Abfall', 'Geschicklichkeit', 'Akrobatik', 10, 10, ''),
        ('Ein Fass poltert eine Treppe herunter', 'Geschicklichkeit', None, 12, 5, '1d6'),
        ('Ein Stadtwächter ruft „Halt!“', 'Charisma', 'Täuschung', 10, 10, ''),
        ('Eine Mauer muss überklettert werden', 'Stärke', 'Athletik', 10, 15, ''),
        ('Kisten verstopfen die Gasse', None, None, 0, 10, ''),
        ('Ein Bettler packt den Ärmel', 'Stärke', 'Athletik', 10, 5, ''),
    ),
    'wildnis': (
        ('Dorniges Gestrüpp', 'Geschicklichkeit', 'Akrobatik', 10, 5, '1d4'),
        ('Ein Bach muss durchquert werden', 'Stärke', 'Athletik', 10, 10, ''),
        ('Ein lockerer Geröllhang', 'Geschicklichkeit', 'Akrobatik', 10, 10, ''),
        ('Tief hängende Äste', 'Geschicklichkeit', None, 10, 5, '1d6'),
        ('Ein Wespennest', 'Konstitution', None, 10, 5, '1d4'),
        ('Schlammiger Boden', None, None, 0, 10, ''),
        ('Ein umgestürzter Baum', 'Stärke', 'Athletik', 10, 10, ''),
        ('Nebelschwaden verschlucken die Spur', 'Weisheit', 'Überleben', 10, 10, ''),
        ('Ein verborgenes Erdloch', 'Weisheit', 'Wahrnehmung', 10, 10, '1d4'),
        ('Ein Vogelschwarm flattert auf', 'Weisheit', 'Wahrnehmung', 10, 5, ''),
    ),
}


def meters(feet):
    return f'{feet * 0.3:g} m'.replace('.', ',')


def _hero(figure):
    from core.character import Character
    return isinstance(figure, Character)


def check_bonus(figure, ability, skill=None):
    """Bonus auf einen Attributs- oder Fertigkeitswurf: Helden nach Bogen, Gegner nach Rettungswurfbonus."""
    if _hero(figure):
        from core.rules import ability_modifier, skill_bonus
        return skill_bonus(figure, skill) if skill else ability_modifier(figure, ability)
    return int((getattr(figure, 'saves', None) or {}).get(ability, 0) or 0)


def speed_ft(figure):
    """Tempo in Fuß mit Erschöpfung und anderen Zuständen."""
    from core import conditions
    from core.game_manager import GameManager
    return int(GameManager.movement_tiles(figure) * 5 * conditions.speed_factor(figure))


def _hurt(figure, amount):
    if _hero(figure):
        figure.hit_points = max(0, int(figure.hit_points) - amount)
    else:
        figure.hp = max(0, int(figure.hp) - amount)


def _roll(dice, rng):
    from utils.non_ui_helpers import parse_dice
    count, sides, fixed = parse_dice(dice)
    return fixed + sum(rng.randint(1, sides) for _ in range(count if sides else 0))


class Runner:
    def __init__(self, figure, side, pos):
        from core import conditions
        self.figure = figure
        self.name = figure.name
        self.side = side
        self.pos = pos
        self.free = max(0, 3 + check_bonus(figure, 'Konstitution'))
        self.dashes = 0
        self.state = ''  # '', 'entkommen', 'gestellt', 'erschöpft', 'aufgegeben'
        self.start_exhaustion = conditions.exhaustion(figure)

    @property
    def active(self):
        return not self.state

    def free_left(self):
        return max(0, self.free - self.dashes)


class Chase:
    """Eine laufende Verfolgungsjagd. quarry, pursuers: Figuren; distance_ft: Vorsprung der Fliehenden."""

    def __init__(self, quarry, pursuers, distance_ft=30, terrain='stadt', rng=random):
        if not quarry or not pursuers:
            raise ValueError('Es braucht mindestens eine fliehende und eine verfolgende Figur.')
        self.rng = rng
        self.terrain = terrain if terrain in TERRAINS else 'stadt'
        runners = [Runner(f, QUARRY, int(distance_ft)) for f in quarry] + [Runner(f, PURSUER, 0) for f in pursuers]
        rolls = {r.name: rng.randint(1, 20) + check_bonus(r.figure, 'Geschicklichkeit') for r in runners}
        self.runners = sorted(runners, key=lambda r: (-rolls[r.name], r.name))
        self.round = 1
        self.index = 0
        self.pending = {}  # Name -> Zwischenfall für dessen nächsten Zug
        self.log = [f"Verfolgungsjagd ({TERRAINS[self.terrain]}): "
                    + ', '.join(f"{r.name} ({rolls[r.name]})" for r in self.runners)
                    + f'. Vorsprung {meters(int(distance_ft))}.']

    # -- Lage -------------------------------------------------------------------------------------
    def current(self):
        return self.runners[self.index] if not self.over() else None

    def side(self, side):
        return [r for r in self.runners if r.side == side and r.active]

    def over(self):
        return not self.side(QUARRY) or not self.side(PURSUER)

    def lead(self, runner):
        """Vorsprung eines Fliehenden vor dem nächsten Verfolger (Fuß)."""
        chasers = self.side(PURSUER)
        return runner.pos - max(r.pos for r in chasers) if chasers else 0

    def out_of_sight(self, runner):
        return self.lead(runner) >= SIGHT_FT[self.terrain]

    def summary(self):
        """Zeilen für die Anzeige: Name, Seite, Lage."""
        rows = []
        for r in self.runners:
            if r.side == QUARRY:
                where = f'Vorsprung {meters(max(0, self.lead(r)))}' if r.active and self.side(PURSUER) else ''
            else:
                quarry = self.side(QUARRY)
                gap = min(q.pos for q in quarry) - r.pos if quarry else 0
                where = f'{meters(max(0, gap))} hinter dem Ziel' if r.active and quarry else ''
            from core import conditions
            level = conditions.exhaustion(r.figure)
            bits = [SIDE_LABELS[r.side], where, f'freie Spurts {r.free_left()}',
                    f'Erschöpfung {level}' if level else '', r.state]
            rows.append((r.name, ' · '.join(b for b in bits if b), r is self.current()))
        return rows

    # -- Züge -------------------------------------------------------------------------------------
    def _complication(self, runner, case):
        text, ability, skill, dc, lose, damage = case
        if ability is None:
            return lose, f'{text}: {runner.name} verliert {meters(lose)}.'
        die = self.rng.randint(1, 20)
        total = die + check_bonus(runner.figure, ability, skill)
        label = skill or ability
        if total >= dc:
            return 0, f'{text}: {runner.name} kommt durch ({label} {total} gegen SG {dc}).'
        hurt = ''
        if damage:
            amount = max(0, _roll(damage, self.rng))
            _hurt(runner.figure, amount)
            hurt = f', {amount} Schaden'
        return lose, f'{text}: {runner.name} verliert {meters(lose)}{hurt} ({label} {total} gegen SG {dc}).'

    def turn(self, dash=False, give_up=False):
        """Zug des aktuellen Teilnehmers. Liefert die neuen Protokollzeilen."""
        from core import conditions
        if self.over():
            return []
        runner = self.current()
        lines = []
        if give_up:
            runner.state = 'aufgegeben'
            lines.append(f'{runner.name} gibt die Jagd auf.')
        else:
            lose = 0
            case = self.pending.pop(runner.name, None)
            if case is not None:
                lose, text = self._complication(runner, case)
                lines.append(text)
            speed = speed_ft(runner.figure)
            moved = max(0, speed * (2 if dash else 1) - lose)
            runner.pos += moved
            verb = 'spurtet' if dash else 'läuft'
            lines.append(f'{runner.name} {verb} {meters(moved)}.')
            if dash:
                runner.dashes += 1
                if runner.dashes > runner.free:
                    die = self.rng.randint(1, 20)
                    total = die + check_bonus(runner.figure, 'Konstitution')
                    if total < DASH_DC:
                        level = min(6, conditions.exhaustion(runner.figure) + 1)
                        conditions.set_exhaustion(runner.figure, level)
                        lines.append(f'{runner.name} ist außer Atem: Erschöpfung {level} (Konstitution {total} gegen '
                                     f'SG {DASH_DC}).')
                        if level >= 5:
                            runner.state = 'erschöpft'
                            lines.append(f'{runner.name} bricht zusammen und scheidet aus.')
                    else:
                        lines.append(f'{runner.name} hält durch (Konstitution {total} gegen SG {DASH_DC}).')
        roll = self.rng.randint(1, 20)
        nxt = self._next_active()
        if roll <= COMPLICATION_ON and nxt is not None and not self.over():
            case = COMPLICATIONS[self.terrain][roll - 1]
            self.pending[nxt.name] = case
            lines.append(f'Zwischenfall für {nxt.name}: {case[0]}.')
        lines += self._advance()
        self.log += lines
        return lines

    def _next_active(self):
        n = len(self.runners)
        for step in range(1, n + 1):
            other = self.runners[(self.index + step) % n]
            if other.active:
                return other
        return None

    def _advance(self):
        lines = []
        n = len(self.runners)
        for _ in range(n):
            self.index += 1
            if self.index >= n:
                self.index = 0
                lines += self._end_of_round()
                self.round += 1
                if self.over():
                    break
            if self.runners[self.index].active:
                break
        if self.over():
            if not self.side(PURSUER):  # alle Verfolger haben aufgegeben oder sind zusammengebrochen
                for prey in self.side(QUARRY):
                    prey.state = 'entkommen'
            lines.append(self.result())
        return lines

    def _end_of_round(self):
        """Erst gilt als gestellt, wen ein Verfolger nach der ganzen Runde eingeholt hat; dann versuchen Fliehende
        außer Sicht zu entkommen. Geprüft wird erst, wenn alle gelaufen sind: Wer vor dem Fliehenden am Zug ist,
        holt ihn nicht ein, bevor der überhaupt losgelaufen ist."""
        from core.game_actions import passive_perception, stealth_bonus
        lines = []
        chasers = self.side(PURSUER)
        if not chasers:
            return lines
        for prey in self.side(QUARRY):
            near = max(chasers, key=lambda r: r.pos)
            if prey.pos - near.pos <= CATCH_FT:
                prey.state = 'gestellt'
                lines.append(f'{near.name} holt {prey.name} ein: {prey.name} ist gestellt.')
        if not self.side(QUARRY):
            return lines
        best = max(passive_perception(r.figure) for r in chasers)
        for prey in self.side(QUARRY):
            if not self.out_of_sight(prey):
                continue
            bonus, worse = stealth_bonus(prey.figure)
            dice = [self.rng.randint(1, 20) for _ in range(2 if worse else 1)]
            total = min(dice) + bonus
            if total > best:
                prey.state = 'entkommen'
                lines.append(f'{prey.name} verschwindet aus dem Blick und entkommt (Heimlichkeit {total} gegen '
                             f'passive Wahrnehmung {best}).')
            else:
                lines.append(f'{prey.name} kann die Verfolger nicht abschütteln (Heimlichkeit {total} gegen {best}).')
        return lines

    def result(self):
        parts = []
        for r in self.runners:
            if r.side == QUARRY:
                parts.append(f"{r.name}: {r.state or 'noch auf der Flucht'}")
        return 'Die Jagd ist vorbei. ' + '; '.join(parts) + '.'

    def stop(self):
        """Die Spielleitung beendet die Jagd."""
        line = 'Die Spielleitung beendet die Jagd. ' + self.result().replace('Die Jagd ist vorbei. ', '')
        for r in self.runners:
            if r.active and r.side == PURSUER:
                r.state = 'aufgegeben'
        self.log.append(line)
        return [line]
