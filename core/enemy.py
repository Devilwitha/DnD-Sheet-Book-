MAX_TILE_SPEED = 14  # Bewegung in Feldern; größere Werte gelten als Fuß (ältere Spielstände)


def speed_tiles(feet):
    """Fuß aus den Regeldaten in Felder (5 Fuß je Feld), höchstens 14 Felder."""
    try:
        feet = int(feet or 0)
    except (TypeError, ValueError):
        return 6
    return 0 if feet <= 0 else max(1, min(MAX_TILE_SPEED, feet // 5))


def enemy_from_data(name, data):
    """Gegner aus einem Eintrag von enemies.json (Tempo in Fuß) mit allen Werten."""
    payload = dict(data or {}, name=name)
    payload['speed'] = speed_tiles(payload.get('speed', 30))
    if isinstance(payload.get('routine'), str):
        import json
        try:
            payload['routine'] = json.loads(payload['routine'])
        except ValueError:
            payload['routine'] = []
    return Enemy.from_dict(payload)


class Enemy:
    """A simple class to represent an enemy."""
    def __init__(self, name, hp, armor_class, attacks, speed=6, actions_per_turn=1, initiative=0, notes="", max_hp=None,
                 routine=None):
        self.name = name
        self.hp = hp
        self.max_hp = max(hp, max_hp) if isinstance(max_hp, int) and not isinstance(max_hp, bool) else hp
        self.armor_class = armor_class
        from copy import deepcopy
        self.attacks = deepcopy(attacks)
        self.speed = speed
        self.actions_per_turn = actions_per_turn
        self.initiative = initiative
        self.notes = notes
        # Reihenfolge des Mehrfachangriffs (Angriffsnamen), z. B. Biss, Klaue, Klaue
        self.routine = [str(r)[:80] for r in routine][:8] if isinstance(routine, (list, tuple)) else []

    def to_dict(self):
        """Serializes the enemy object to a dictionary."""
        return {
            "name": self.name,
            "hp": self.hp,
            "max_hp": getattr(self, 'max_hp', self.hp),
            "ac": self.armor_class, # Keep 'ac' for backward compatibility in saves
            "armor_class": self.armor_class,
            "attacks": self.attacks,
            "speed": self.speed,
            "actions_per_turn": self.actions_per_turn,
            "initiative": self.initiative,
            "notes": self.notes,
            "routine": list(getattr(self, 'routine', [])),
        }

    @classmethod
    def from_dict(cls, data):
        """Creates an Enemy from a dict using a whitelist of fields and bounded numbers."""
        if not isinstance(data, dict):
            raise ValueError('Enemy data must be a dict')
        attacks = []
        raw = data.get('attacks', [])
        if isinstance(raw, (list, tuple)):
            for a in raw:
                if isinstance(a, dict):
                    attacks.append(dict(a))
                elif isinstance(a, str) and a.strip():
                    if ':' in a:
                        n, _, d = a.partition(':')
                        attacks.append({'name': n.strip() or 'Angriff', 'damage': d.strip()})
                    else:
                        attacks.append({'name': 'Angriff', 'damage': a.strip()})
        ac = data.get('armor_class', data.get('ac', 10))
        return cls(
            name=str(data.get('name', 'Unknown'))[:100],
            hp=cls._num(data.get('hp', 10), 10, -10000, 10000),
            armor_class=cls._num(ac, 10, 0, 100),
            attacks=attacks,
            speed=cls._num(data.get('speed', 6), 6, 0, 1000),
            actions_per_turn=cls._num(data.get('actions_per_turn', 1), 1, 0, 20),
            initiative=cls._num(data.get('initiative', 0), 0, -50, 50),
            notes=str(data.get('notes', '')),
            max_hp=cls._num(data.get('max_hp'), None, 1, 10000) if data.get('max_hp') is not None else None,
            routine=[r for r in data.get('routine') or [] if isinstance(r, str)] if isinstance(data.get('routine'), list) else None,
        )
    @staticmethod
    def _num(value, default, lo, hi):
        if isinstance(value, bool):
            return default
        try:
            n = int(float(value))
        except (TypeError, ValueError, OverflowError):
            return default
        return max(lo, min(hi, n))
