"""Gespann auf einem Feld (core/game_mounts.py): Reiter oder Reittier als Ziel wählen."""
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label

from utils.helpers import create_styled_popup


def stack_names(tile, actor=None):
    """(Reiter, Reittier), wenn auf dem Feld ein Gespann steht, zu dem ``actor`` nicht gehört, sonst None."""
    if not isinstance(tile, dict) or not tile.get('object') or not tile.get('mount'):
        return None
    pair = (tile['object'], tile['mount'])
    return None if actor in pair else pair


def single_target_spell(name):
    """Trifft der Zauber genau eine Figur auf dem angetippten Feld? (dann bei einem Gespann nachfragen)"""
    from core import spells
    effect = spells.EFFECTS.get(name) or {}
    return bool(effect) and spells.needs_target(name) and not effect.get('area')


def pick_stack_target(tile, actor, on_pick, verb='angreifen'):
    """Steht ein Gespann auf dem Feld, fragt ein Fenster nach dem Ziel; sonst gleich ``on_pick(Figur)``."""
    pair = stack_names(tile, actor)
    if pair is None:
        on_pick(tile.get('object') if isinstance(tile, dict) else None)
        return None
    rider, mount = pair
    box = BoxLayout(orientation='vertical', spacing=dp(8), padding=dp(6))
    text = Label(text=f'[b]{rider}[/b] reitet auf [b]{mount}[/b]. Wen {verb}?', markup=True, size_hint_y=None,
                 height=dp(56), halign='center', valign='middle')
    text.bind(size=lambda w, s: setattr(w, 'text_size', s))
    box.add_widget(text)
    popup = create_styled_popup(title='Reiter oder Reittier?', content=box, size_hint=(0.8, None), height=dp(300))
    popup.choice_buttons = []

    def choose(name, *_):
        popup.dismiss()
        on_pick(name)

    for name, role in ((rider, 'Reiter'), (mount, 'Reittier')):
        button = Button(text=f'{name} ({role})', size_hint_y=None, height=dp(52))
        button.bind(on_release=lambda _b, n=name: choose(n))
        popup.choice_buttons.append(button)
        box.add_widget(button)
    close = Button(text='Abbrechen', size_hint_y=None, height=dp(48))
    close.bind(on_release=popup.dismiss)
    box.add_widget(close)
    popup.open()
    return popup
