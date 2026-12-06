"""Gegenstandsauswahl aus dem SRD-Katalog: Suche, Kategorie, Symbole, Seltenheit und Grundgegenstand.

Wird vom Charakterbogen (Gegenstand hinzufügen), der Spielleitung (Beute vergeben) und dem Karteneditor
(Truhen- und Regalinhalte) genutzt. on_pick(eintrag) erhält einen fertigen Inventareintrag
(core.items.new_entry).
"""
from kivy.clock import Clock
from kivy.graphics import Color, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput
from kivy.utils import platform

from core import items
from core.item_data import ITEMS
from ui import theme
from utils.helpers import create_styled_popup

ROW_H = dp(60)
LIMIT = 80
ALL = 'Alle Kategorien'
KINDS_FILTER = {'Ausrüstung': ('waffe', 'ruestung', 'schild', 'magische_waffe', 'magische_ruestung')}


def _escape(text):
    return str(text).replace('&', '&amp;').replace('[', '&bl;').replace(']', '&br;')


def icon_widget(item, size=None, **kwargs):
    """Image mit dem Pixel-Symbol eines Katalogeintrags (oder Inventareintrags)."""
    from core.item_sprites import item_icon
    from ui.tile_textures import icon_texture
    icon, color, magic = item_icon(item)
    size = size or ROW_H - dp(12)
    image = Image(size_hint=(None, None), size=(size, size), allow_stretch=True, **kwargs)
    image.texture = icon_texture(icon, color, magic)
    return image


def item_info(name, item):
    """„Kategorie · Seltenheit · Schaden/RK · Preis · Gewicht“ für die Liste."""
    parts = [item.get('category', '')]
    if item.get('rarity') and item.get('magic'):
        parts.append(item['rarity'])
    try:
        rules = items.describe(items.new_entry(name, base=(items.base_options(item) or [None])[0]))
    except ValueError:
        rules = ''
    if rules:
        parts.append(rules)
    if item.get('cost'):
        parts.append(items.price_text(item['cost']))
    return ' · '.join(p for p in parts if p)


def search(query='', category=ALL, limit=LIMIT):
    """Katalognamen passend zu Suche und Kategorie, gewöhnliche zuerst, dann alphabetisch."""
    words = [w for w in str(query or '').casefold().split() if w]
    out = []
    for name, item in ITEMS.items():
        if category != ALL and item.get('category') != category:
            continue
        hay = ' '.join((name, item.get('en', ''), item.get('category', ''), item.get('rarity', '') or '')).casefold()
        if all(w in hay for w in words):
            out.append(name)
    out.sort(key=lambda n: (bool(ITEMS[n].get('magic')), n.casefold()))
    return out[:limit], len(out)


class ItemRow(ButtonBehavior, BoxLayout):
    def __init__(self, name, **kwargs):
        super().__init__(orientation='horizontal', size_hint_y=None, height=ROW_H, spacing=dp(10),
                         padding=(dp(6), dp(4)), **kwargs)
        self.item_name = name
        item = ITEMS[name]
        self.add_widget(icon_widget(item))
        texts = BoxLayout(orientation='vertical')
        color = items.RARITY_COLORS.get(item.get('rarity') or '', 'e8e8ee') if item.get('magic') else 'e8e8ee'
        title = Label(text=f'[b][color={color}]{_escape(name)}[/color][/b]', markup=True, halign='left',
                      valign='bottom', font_size='15sp', shorten=True, shorten_from='right')
        info = Label(text=_escape(item_info(name, item)), halign='left', valign='top', font_size='12sp',
                     color=theme.color('MUTED'), shorten=True, shorten_from='right', markup=True)
        for label in (title, info):
            label.bind(size=lambda w, s: setattr(w, 'text_size', s))
            texts.add_widget(label)
        self.add_widget(texts)
        self.add_widget(Label(text='+', font_size='24sp', size_hint_x=None, width=dp(32), color=theme.accent()))
        self.bind(pos=self._draw, size=self._draw, state=self._draw)

    def _draw(self, *_):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*theme.accent(0.28) if self.state == 'down' else theme.color('SURFACE_HIGH', 0.75))
            RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(10)])


def categories():
    present = {item.get('category') for item in ITEMS.values()}
    return [ALL] + [c for c in items.CATEGORIES if c in present]


def open_item_picker(on_pick, title='Gegenstand wählen', with_count=True):
    """Öffnet die Katalogauswahl; on_pick(eintrag) bekommt einen Inventareintrag aus core.items.new_entry."""
    box = BoxLayout(orientation='vertical', spacing=dp(8), padding=dp(4))
    query = TextInput(hint_text='Suchen: Name, englischer Name oder Seltenheit …', multiline=False,
                      write_tab=False, size_hint_y=None, height=dp(48), padding=(dp(12), dp(13)))
    box.add_widget(query)
    filters = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
    category = Spinner(text=ALL, values=categories())
    filters.add_widget(category)
    count = None
    if with_count:
        count = Spinner(text='Anzahl: Standard', values=['Anzahl: Standard'] + [f'Anzahl: {n}' for n in
                                                                                (1, 2, 3, 5, 10, 20, 50)],
                        size_hint_x=0.6)
        filters.add_widget(count)
    box.add_widget(filters)
    results = GridLayout(cols=1, spacing=dp(6), size_hint_y=None)
    results.bind(minimum_height=results.setter('height'))
    scroll = ScrollView(do_scroll_x=False)
    scroll.add_widget(results)
    box.add_widget(scroll)
    footer = Label(text='', size_hint_y=None, height=dp(26), font_size='13sp', color=theme.color('MUTED'))
    box.add_widget(footer)
    popup = create_styled_popup(title=title, content=box, size_hint=(0.94, 0.92))

    def amount():
        text = count.text.split(': ', 1)[-1] if count else 'Standard'
        return None if text == 'Standard' else int(text)

    def finish(name, base=None):
        try:
            entry = items.new_entry(name, base=base, quantity=amount())
        except ValueError as exc:
            footer.text = str(exc)
            return
        popup.dismiss()
        on_pick(entry)

    def pick(row):
        name = row.item_name
        options = items.base_options(ITEMS[name])
        if options:
            choose_base(name, options)
        else:
            finish(name)

    def choose_base(name, options):
        inner = BoxLayout(orientation='vertical', spacing=dp(8), padding=dp(4))
        inner.add_widget(Label(text=f'Grundgegenstand für „{name}“ wählen:', size_hint_y=None, height=dp(32)))
        grid = GridLayout(cols=2, spacing=dp(6), size_hint_y=None)
        grid.bind(minimum_height=grid.setter('height'))
        sub = ScrollView(do_scroll_x=False)
        sub.add_widget(grid)
        inner.add_widget(sub)
        dialog = create_styled_popup(title='Grundgegenstand', content=inner, size_hint=(0.8, 0.8))
        for base in options:
            button = Button(text=base, size_hint_y=None, height=dp(44))
            button.bind(on_release=lambda _b, b=base: (dialog.dismiss(), finish(name, b)))
            grid.add_widget(button)
        dialog.open()

    def refresh(*_):
        names, total = search(query.text, category.text)
        results.clear_widgets()
        for name in names:
            row = ItemRow(name)
            row.bind(on_release=pick)
            results.add_widget(row)
        scroll.scroll_y = 1
        if not total:
            footer.text = 'Keine Treffer – andere Schreibweise oder „Alle Kategorien“ versuchen.'
        elif total > len(names):
            footer.text = f'{len(names)} von {total} Treffern – Suche eingrenzen, um weitere zu sehen.'
        else:
            footer.text = f'{total} Treffer'

    pending = Clock.create_trigger(refresh, 0.18)
    query.bind(text=lambda *_: pending())
    category.bind(text=lambda *_: refresh())
    refresh()
    popup.open()
    if platform not in ('android', 'ios'):
        Clock.schedule_once(lambda _dt: setattr(query, 'focus', True), 0.2)
    popup.item_query = query
    popup.item_results = results
    popup.item_category = category
    return popup
