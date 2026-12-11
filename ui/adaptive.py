"""Listen, die sich der Breite anpassen (Handy, Klapp-Handy auf- und zugeklappt, PC).

``AdaptiveRow``: Inventar im Charakterbogen auf dem Innendisplay eines Klapp-Handys im
Hochformat. Dort steht die Liste in einer halb so breiten Spalte, und vier Knöpfe neben
dem Text ließen dem Gegenstandsnamen nur wenige Buchstaben Platz.

``AdaptiveGrid``: Knopflisten (z. B. Zauberbuch) mit mehr Spalten, sobald Platz ist.
"""
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout

from utils.screen_fit import columns


def stack_buttons(row_width, fixed_width, min_text):
    """True, wenn neben Symbol und Knöpfen weniger als ``min_text`` für den Text bliebe."""
    return row_width - fixed_width < min_text


class AdaptiveRow(BoxLayout):
    """Oben Symbol und Text; die Knöpfe stehen rechts daneben oder, wenn es zu eng wird, rechtsbündig darunter."""

    def __init__(self, label, buttons=None, icon=None, min_text=None, min_height=None, **kwargs):
        super().__init__(orientation='vertical', size_hint_y=None, spacing=dp(4), **kwargs)
        self.label, self.buttons, self.icon = label, buttons, icon
        self.min_text = dp(170) if min_text is None else min_text
        self.min_height = dp(56) if min_height is None else min_height
        self.head = BoxLayout(spacing=dp(8), size_hint_y=None, height=self.min_height)
        if icon is not None:
            self.head.add_widget(icon)
        self.head.add_widget(label)
        self.below = BoxLayout(size_hint_y=None, height=dp(44))
        from kivy.uix.widget import Widget
        self.below.add_widget(Widget())  # schiebt die Knöpfe nach rechts
        self.add_widget(self.head)
        self.stacked = None
        self.bind(width=self._arrange)
        label.bind(texture_size=self._resize)
        self._arrange()

    def _fixed_width(self):
        icon = self.icon.width + self.head.spacing if self.icon is not None else 0
        buttons = self.buttons.width + self.head.spacing if self.buttons is not None else 0
        return icon + buttons

    def _arrange(self, *_args):
        stacked = self.buttons is not None and stack_buttons(self.width, self._fixed_width(), self.min_text)
        if stacked != self.stacked:
            self.stacked = stacked
            if self.buttons is not None and self.buttons.parent is not None:
                self.buttons.parent.remove_widget(self.buttons)
            if self.below.parent is not None:
                self.remove_widget(self.below)
            if self.buttons is not None:
                if stacked:
                    self.below.add_widget(self.buttons)
                    self.add_widget(self.below)
                else:
                    self.head.add_widget(self.buttons)
        self._resize()

    def _resize(self, *_args):
        size = self.label.texture_size
        text = size[1] + dp(12) if size else 0
        self.head.height = max(self.min_height, text)
        self.height = self.head.height + (self.below.height + self.spacing if self.stacked else 0)


class AdaptiveGrid(GridLayout):
    """Raster mit so vielen Spalten, wie bei ``min_col`` Mindestbreite hineinpassen (höchstens ``max_cols``)."""

    def __init__(self, min_col=None, max_cols=3, **kwargs):
        kwargs.setdefault('size_hint_y', None)
        kwargs.setdefault('spacing', dp(5))
        super().__init__(cols=1, **kwargs)
        self.min_col = dp(240) if min_col is None else min_col
        self.max_cols = max_cols
        self.bind(width=self._update_cols, minimum_height=self.setter('height'))

    def _update_cols(self, *_args):
        self.cols = columns(self.width, self.min_col, self.max_cols)
