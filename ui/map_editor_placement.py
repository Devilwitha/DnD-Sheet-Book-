"""Karteneditor: Gegenstände platzieren und Raumvorlagen einsetzen (Mixin für MapEditorTools)."""
from kivy.metrics import dp
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label

from ui.map_editor_drawing import NONE_CHOICE

from utils.map_templates import (CONTAINERS, GROUPS, ITEMS, TEMPLATES, apply_template, item_blocks, item_label,
                                 template, template_size)

ERASE = '__erase__'
ALL_GROUPS = 'Alle Gegenstände'


class PlacementTools:
    """Werkzeuge „Gegenstände“ (Palette, Ziehen malt mehrere) und „Vorlagen“ (Räume stempeln)."""

    item_kind_key = 'chest'
    item_mimic = False
    item_lock = 0  # 0 offen, 1 verschlossen, 2 verschlossen mit Giftnadel (core/objects.py, core/traps.py)
    item_trap = 'simple'  # Fallenart für neue Fallen
    item_group = ALL_GROUPS
    template_key = TEMPLATES[0]['key']
    template_rotation = 0

    # ---- Inspector ----------------------------------------------------------
    def _placement_blocks(self, btn, head, row, spin):
        from kivy.factory import Factory
        from ui.map_editor_widgets import TemplatePreview
        self._prop_buttons = {}
        grid = GridLayout(cols=3, size_hint_y=None, spacing=dp(4))
        grid.bind(minimum_height=grid.setter('height'))
        self._prop_grid = grid
        groups = [ALL_GROUPS, *GROUPS]
        group_spin = spin(self.item_group, groups, self._choose_item_group)
        self._mimic_button = btn('', self.toggle_item_mimic)
        self._lock_button = btn('', self.cycle_item_lock)
        self._trap_button = btn('', self.open_trap_kinds)
        hint = Factory.AtlasLabel(text='Gegenstand wählen, dann Felder antippen oder darüber ziehen. '
                                       'Teppich, Treppe, Gebüsch, Knochen und Fallen sind begehbar; '
                                       'Fallen sehen nur Spielleitende.', size_hint_y=None, height=dp(78),
                                  font_size='12sp')
        hint.bind(width=lambda w, v: setattr(w, 'text_size', (v, None)))
        self._fill_prop_grid()
        self._sync_mimic_button()

        labels = [t['label'] for t in TEMPLATES]
        self._template_spinner = spin(template(self.template_key)['label'], labels, self._choose_template)
        self._template_preview = TemplatePreview(size_hint_y=None, height=dp(150))
        # Normales Label (nicht AtlasLabel, dessen text_size an size hängt): die Höhe folgt dem Text.
        self._template_info = Label(text='', size_hint_y=None, height=dp(58), font_size='12sp',
                                    color=(.72, .8, .81, 1), halign='left', valign='top')
        self._template_info.bind(width=lambda w, v: setattr(w, 'text_size', (v, None)),
                                 texture_size=lambda w, s: setattr(w, 'height', max(dp(40), s[1] + dp(6))))
        template_hint = Factory.AtlasLabel(text='Auf die Karte tippen: Die Vorlage wird mittig eingesetzt. '
                                                'Figuren bleiben stehen. „Rückgängig“ entfernt sie wieder.',
                                           size_hint_y=None, height=dp(62), font_size='12sp')
        template_hint.bind(width=lambda w, v: setattr(w, 'text_size', (v, None)))
        rotate = row(btn('Links drehen', lambda: self.rotate_template(-1)), btn('Rechts drehen', lambda: self.rotate_template(1)))
        self._sync_template_panel()
        return [
            (('items',), [hint, group_spin, self._lock_button, self._trap_button, grid, self._mimic_button]),
            (('template',), [head('Raumvorlage'), self._template_spinner, self._template_preview,
                             self._template_info, rotate, template_hint]),
        ]

    def _fill_prop_grid(self):
        grid = getattr(self, '_prop_grid', None)
        if grid is None:
            return
        grid.clear_widgets()
        self._prop_buttons = {}
        entries = [(key, label.replace(' (verborgen)', '')) for key, label, group, _b, _h in ITEMS
                   if self.item_group in (ALL_GROUPS, group)]
        entries.append((ERASE, 'Entfernen'))
        from ui.map_editor_widgets import PropButton
        for key, title in entries:
            button = PropButton(key, title)
            button.bind(on_release=lambda b: self.choose_item(b.kind))
            button.set_selected(key == self.item_kind_key)
            grid.add_widget(button)
            self._prop_buttons[key] = button

    def _choose_item_group(self, value):
        if value != self.item_group:
            self.item_group = value
            self._fill_prop_grid()

    def choose_item(self, kind):
        self.item_kind_key = kind
        if hasattr(self, 'remember_item'):
            self.remember_item(kind)
        for key, button in getattr(self, '_prop_buttons', {}).items():
            button.set_selected(key == kind)
        self._sync_mimic_button()
        if self.tool != 'items':
            self.set_tool('items')
            if self.tool != 'items':  # nur auf Kampfkarten (Innenräume) erlaubt; Hinweis steht in der Statuszeile
                return
        if kind == ERASE:
            self.status = 'Entfernen: Felder antippen oder überziehen, um Gegenstände und Gegner zu entfernen.'
        else:
            self.status = f'{item_label(kind)}: Felder antippen oder darüber ziehen.'

    def toggle_item_mimic(self):
        self.item_mimic = not self.item_mimic
        self._sync_mimic_button()

    def _sync_mimic_button(self):
        button = getattr(self, '_mimic_button', None)
        if button is None:
            return
        usable = self.item_kind_key in CONTAINERS
        button.disabled = not usable
        button.text = ('Mimic-Tarnung: an (nur DM)' if self.item_mimic else 'Mimic-Tarnung: aus') if usable \
            else 'Mimic nur für Truhe, Kiste, Fass, Sarkophag'
        from core import objects, traps
        lock = getattr(self, '_lock_button', None)
        if lock is not None:
            self._show(lock, self.item_kind_key in objects.LOCKABLE)
            lock.text = ('Schloss: offen', f'Schloss: verschlossen (SG {objects.LOCK_DC})',
                         'Schloss: verschlossen mit Giftnadel')[self.item_lock]
        trap = getattr(self, '_trap_button', None)
        if trap is not None:
            self._show(trap, self.item_kind_key == 'trap')
            trap.text = f"Fallenart: {traps.KINDS[self.item_trap]['label']} …"

    @staticmethod
    def _show(button, visible):
        """Knopf ein- oder ausblenden (passt nur zu manchen Gegenständen)."""
        if not hasattr(button, '_full_height'):
            button._full_height = button.height
        button.height = button._full_height if visible else 0
        button.opacity = 1 if visible else 0
        button.disabled = not visible

    def cycle_item_lock(self):
        """Neue Behälter: offen, verschlossen, verschlossen mit Giftnadel."""
        self.item_lock = (self.item_lock + 1) % 3
        self._sync_mimic_button()

    def open_trap_kinds(self):
        from core import traps
        from ui.object_menu import open_object_menu

        def picked(kind):
            self.item_trap = kind
            self._sync_mimic_button()
            self.status = f"Falle: {traps.KINDS[kind]['label']}. {traps.KINDS[kind]['text']}"
        return open_object_menu([(k, traps.KINDS[k]['label']) for k in traps.ORDER], picked, title='Fallenart')

    def open_enemy_search(self):
        """Monsterliste mit Suche und Sprites; der gewählte Gegner wird beim nächsten Antippen gesetzt."""
        from ui.enemy_picker import open_enemy_picker
        from utils.data_manager import ENEMY_DATA
        custom = getattr(self, 'custom_enemy_list', None)
        data = {name: ENEMY_DATA.get(name, {}) for name in custom} if custom else ENEMY_DATA

        def chosen(name, _data, _count):
            spinner = self.ids.get('enemy_spinner') if hasattr(self.ids, 'get') else None
            if spinner is None:
                return
            spinner.text = NONE_CHOICE
            spinner.text = name
            self.status = f'„{name}“ gewählt – ein Feld antippen, um den Gegner zu platzieren.'
        return open_enemy_picker(chosen, data, title='Gegner platzieren')

    def _choose_template(self, label):
        key = next((t['key'] for t in TEMPLATES if t['label'] == label), None)
        if key and key != self.template_key:
            self.template_key = key
            self.template_rotation = 0
            self._sync_template_panel()
            if self.tool != 'template':
                self.set_tool('template')

    def rotate_template(self, step):
        self.template_rotation = (self.template_rotation + step) % 4
        self._sync_template_panel()

    def _sync_template_panel(self):
        tpl = template(self.template_key)
        rows, cols = template_size(tpl['key'], self.template_rotation)
        if getattr(self, '_template_preview', None) is not None:
            self._template_preview.show(tpl['key'], self.template_rotation)
        spinner = getattr(self, '_template_spinner', None)
        if spinner is not None and spinner.text != tpl['label']:
            spinner.text = tpl['label']
        if getattr(self, '_template_info', None) is not None:
            self._template_info.text = f"{tpl['description']}\n{cols} × {rows} Felder · {self.template_rotation * 90}°"

    # ---- Karte --------------------------------------------------------------
    def _put_item(self, rc):
        tiles = self._m().get('tiles') or {}
        tile = tiles.get(rc)
        if not isinstance(tile, dict):
            return False
        kind = self.item_kind_key
        if kind == ERASE:
            if tile.get('furniture'):
                tile['furniture'] = None
                return True
            figure = tile.get('object')
            party = self.party_names() if hasattr(self, 'party_names') else []
            if figure and figure not in party:  # Gegner entfernen, Helden bleiben stehen
                tile['object'] = None
                return True
            return False
        if tile.get('type') == 'Wall':
            self.status = 'Auf einer Wand kann nichts stehen.'
            return False
        if tile.get('object') and item_blocks(kind):
            self.status = f"Auf dem Feld steht {tile['object']}. Nur begehbare Gegenstände passen darunter."
            return False
        tile['furniture'] = {'type': kind, 'is_mimic': bool(self.item_mimic and kind in CONTAINERS)}
        from core import objects
        if kind in objects.LOCKABLE and self.item_lock:
            tile['furniture']['locked'] = True
            if self.item_lock == 2:
                tile['furniture']['needle'] = True  # Giftnadel im Schloss (core/traps.py)
        if kind == 'trap' and self.item_trap != 'simple':
            tile['furniture']['trap'] = self.item_trap
        return True

    def _items_down(self, x, y):
        rc = self._cell(x, y)
        if rc is None:
            return True
        g = self._start('items', x, y, seen={rc})
        self._mark(g)
        if self._put_item(rc):
            self.update_grid_visuals()
        return True

    def _items_move(self, x, y):
        g = self._gesture
        rc = self._cell(x, y)
        if rc is None or rc in g['seen']:
            return True
        g['seen'].add(rc)
        if self._put_item(rc):
            self.update_grid_visuals()
        return True

    def _template_down(self, x, y):
        rc = self._cell(x, y)
        if rc is None:
            return True
        tpl = template(self.template_key)
        outcome = {}

        def stamp():
            from utils.data_manager import ENEMY_DATA
            outcome.update(apply_template(self._m(), tpl['key'], rc, self.template_rotation,
                                          valid_enemy=lambda name: name in ENEMY_DATA))
        if self._txn(stamp):
            parts = [f"„{tpl['label']}“ eingesetzt ({outcome.get('changed', 0)} Felder"]
            if outcome.get('enemies'):
                parts.append(f", {len(outcome['enemies'])} Gegner")
            parts.append(').')
            if outcome.get('clipped'):
                parts.append(' Ein Teil lag außerhalb der Karte.')
            self.status = ''.join(parts)
        return True
