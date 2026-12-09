"""Bewegung des lebendigen Charakterbilds (Ausweis und Figurenkarte), ohne Kivy.

Das Bild dreht wie das Doom-Gesicht den Kopf nach links und rechts, blinzelt und
atmet; je nach Lebenspunkten wird das
Gesicht blutiger und blasser (core/appearance.health_stage). Sinken die
Lebenspunkte, verzieht es das Gesicht vor Schmerz und wackelt rot auf; steigen
sie, lächelt es mit grünen Funken; beim Angreifen schaut es zornig und rückt
kurz nach vorn. ``FaceMotion.frame()`` sagt, was gerade zu zeigen ist;
ui/avatar.py zeichnet es.
"""
import random

from core import appearance

DURATION = {'pain': 0.9, 'heal': 1.4, 'attack': 0.8}
BLINK = 0.15
GLANCES = (-1, 0, 1)
PAIN_TINT = (1.0, 0.55, 0.55)
HEAL_TINT = (0.78, 1.0, 0.8)


class FaceMotion:
    def __init__(self, rng=None):
        self.rng = rng or random.Random()
        self.t = 0.0
        self.mood = None
        self.mood_end = 0.0
        self.glance = 0
        self.next_glance = self.rng.uniform(0.5, 0.9)
        self.blink_end = 0.0
        self.next_blink = self.rng.uniform(2.5, 5.0)
        self.ratio = None
        self.hits = None
        self.identity = None

    @property
    def stage(self):
        return 0 if self.ratio is None else appearance.health_stage(self.ratio)

    def health(self, ratio, identity='', hits=None):
        """Neuer Stand der Lebenspunkte (Anteil 0–1 oder None, wenn unbekannt) bzw. der gezählten Treffer.

        Reagiert nur, wenn dieselbe Figur wie zuvor gezeigt wird; gibt 'pain', 'heal' oder None zurück."""
        try:
            ratio = None if ratio is None else max(0.0, min(1.0, float(ratio)))
        except (TypeError, ValueError):
            ratio = None
        hits = hits if isinstance(hits, int) and not isinstance(hits, bool) else None
        same = identity == self.identity
        old_ratio, old_hits = self.ratio, self.hits
        self.ratio, self.hits, self.identity = ratio, hits, identity
        if not same:
            return None
        kind = None
        if ratio is not None and old_ratio is not None:
            # Bekannte Lebenspunkte gehen vor; der Trefferzähler kommt oft vor dem neuen Stand an.
            if abs(ratio - old_ratio) > 1e-6:
                kind = 'pain' if ratio < old_ratio else 'heal'
        elif hits is not None and old_hits is not None and hits > old_hits:
            kind = 'pain'
        if kind:
            self.react(kind)
        return kind

    def react(self, kind):
        if kind in DURATION:
            self.mood, self.mood_end = kind, self.t + DURATION[kind]

    def step(self, dt):
        """Zeit weiterzählen (Sekunden); gibt frame() zurück."""
        self.t += max(0.0, float(dt))
        if self.mood and self.t >= self.mood_end:
            self.mood = None
        if self.t >= self.next_glance:
            # Wie das Doom-Gesicht: alle halbe Sekunde zufällig links, geradeaus oder rechts; schwer verletzt hektischer.
            self.glance = self.rng.choice(GLANCES)
            nervous = self.stage >= 3
            self.next_glance = self.t + (self.rng.uniform(0.35, 0.55) if nervous else self.rng.uniform(0.5, 0.9))
        if self.t >= self.next_blink:
            self.blink_end = self.t + BLINK
            self.next_blink = self.t + self.rng.uniform(2.5, 5.5)
        return self.frame()

    def frame(self):
        """Was gerade zu zeigen ist: Mimik, Verletzungsstufe, Blick, Bildnummer und kleine Verschiebungen.

        bob: Atmen (0/1 Pixel nach oben), shake: Wackeln (-1/0/1 Pixel), zoom: Größe, tint: Farbstich oder None."""
        stage = self.stage
        mood = self.mood or ('blink' if self.t < self.blink_end else 'idle')
        elapsed = DURATION[self.mood] - (self.mood_end - self.t) if self.mood else 0.0
        if stage == 5:
            bob = 0
        else:
            period = 1.2 if stage >= 3 else 2.4
            bob = 1 if (self.t % period) < period / 2 else 0
        shake, zoom, tint = 0, 1.0, None
        if self.mood == 'pain':
            shake = (1, -1)[int(elapsed / 0.08) % 2] if elapsed < 0.45 else 0
            tint = PAIN_TINT if elapsed < 0.3 else None
        elif self.mood == 'heal':
            tint = HEAL_TINT if elapsed < 0.5 else None
        elif self.mood == 'attack':
            zoom = 1.08 if elapsed < 0.35 else 1.0
        return {'mood': mood, 'stage': stage, 'glance': 0 if self.mood or stage == 5 else self.glance,
                'frame': int(self.t / 0.25) % 2 if self.mood == 'heal' else 0,
                'bob': bob, 'shake': shake, 'zoom': zoom, 'tint': tint}
