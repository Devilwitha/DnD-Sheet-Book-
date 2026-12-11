"""Karteneditor (Mixin): Zurück ohne Speichern, das Menü „Mehr …“ und „Neue Karte“.

* Zurück: Ohne Änderungen geht es sofort zurück. Sonst fragt der Editor: Speichern, Nicht speichern oder Weiter
  bearbeiten. „Nicht speichern“ verwirft alles seit dem letzten Speichern; eine Sitzung oder Vorbereitung behält
  dann ihre bisherige Karte.
* „Mehr …“ sammelt alles, was man selten braucht (neue Karte, öffnen, umbenennen, speichern unter, prüfen,
  Darstellung, Licht, Bedienung und die Profi-Ansicht mit Zeichenwerkzeugen und Weltkarten)."""
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label

from utils.helpers import create_styled_popup

NEW_NAMES = ('Neue Welt', 'Unbenannte Welt', 'Neue Karte')  # beim ersten Speichern einen Namen erfragen
SIMPLE_HELP = (
    '[b]So baust du eine Karte[/b]\n\n'
    '1. Ein Werkzeug wählen:\n'
    '   • Räume setzt fertige Räume ein.\n'
    '   • Wände & Türen zeichnet Mauern, Türen und Geheimtüren; „Boden“ nimmt Wände wieder weg.\n'
    '   • Gegenstände stellt Möbel, Truhen, Fallen und Deko auf.\n'
    '   • Gegner setzt Monster, jedes Antippen eines mehr.\n'
    '   • Startfelder markiert, wo die Helden beginnen.\n'
    '   • Entfernen räumt Felder wieder frei.\n'
    '2. Auf die Karte tippen oder mit dem Finger bzw. der Maus darüber ziehen.\n'
    '3. Rückgängig nimmt den letzten Schritt zurück. Mausrad oder − und + zoomen, „Einpassen“ zeigt die ganze '
    'Karte, „Ansicht schieben“ bewegt sie.\n'
    '4. Speichern sichert die Karte. Zurück fragt nach, wenn noch etwas nicht gespeichert ist; du kannst die '
    'Änderungen dann auch verwerfen.\n\n'
    'Den Kartennamen oben antippen zum Umbenennen. Alles Weitere steht unter „Mehr …“.')


class LeaveAndMenu:
    # ---- Zurück ----------------------------------------------------------------------------------
    def go_back(self):
        """Zurück: ohne Änderungen sofort, sonst nachfragen (speichern, verwerfen, weiter bearbeiten)."""
        if self.atlas and self.dirty:
            self.ask_unsaved(self.save_and_leave, self.leave_without_saving)
            return False
        return self.leave_without_saving()

    def leave_without_saving(self):
        """Verlässt den Editor und verwirft, was seit dem letzten Speichern geändert wurde."""
        self._editing = False
        self.dirty = False
        self.atlas = None  # beim nächsten Öffnen gilt der gespeicherte Stand
        self._undo.clear()
        self._redo.clear()
        self.app.edited_map_data = None  # Sitzung und Vorbereitung behalten ihre Karte
        self.app.go_back_screen()
        return True

    def ask_unsaved(self, on_save, on_discard):
        """Fragt nach ungespeicherten Änderungen. Liefert das Fenster (ids: save, discard, cancel)."""
        name = self.atlas.current()['name'] if self.atlas else 'die Karte'
        save_text, discard_text = self.unsaved_labels()
        box = BoxLayout(orientation='vertical', spacing=dp(10), padding=dp(12))
        text = Label(text=f'„{name}“ ist noch nicht gespeichert.', halign='center', valign='middle',
                     font_size='15sp')
        text.bind(size=lambda w, s: setattr(w, 'text_size', (s[0] - dp(8), None)))
        box.add_widget(text)
        save = Button(text=save_text, size_hint_y=None, height=dp(50), background_normal='',
                      background_color=(.13, .42, .36, 1))
        discard = Button(text=discard_text, size_hint_y=None, height=dp(50))
        cancel = Button(text='Weiter bearbeiten', size_hint_y=None, height=dp(50))
        for button in (save, discard, cancel):
            box.add_widget(button)
        popup = create_styled_popup(title='Nicht gespeichert', content=box, size_hint=(.9, None), height=dp(320))
        popup.ids.update({'save': save, 'discard': discard, 'cancel': cancel})
        self._unsaved_popup = popup
        save.bind(on_release=lambda *_: (popup.dismiss(), on_save()))
        discard.bind(on_release=lambda *_: (popup.dismiss(), on_discard()))
        cancel.bind(on_release=lambda *_: popup.dismiss())
        popup.open()
        return popup

    def unsaved_labels(self):
        """(Speichern, Verwerfen) passend zum Einstieg: Bibliothek, Sitzung oder Vorbereitung."""
        if self.purpose == 'session':
            return 'Speichern und ins Spiel übernehmen', 'Verwerfen (bisherige Karte bleibt)'
        if self.purpose == 'preparation':
            return 'Speichern und in die Vorbereitung übernehmen', 'Verwerfen (bisherige Karte bleibt)'
        return 'Speichern', 'Nicht speichern'

    def unsaved_then(self, action):
        """Erst nach ungespeicherten Änderungen fragen, dann ``action`` (neue Karte, andere Karte öffnen)."""
        if self.atlas and self.dirty:
            return self.ask_unsaved(lambda: self.save_then(action), action)
        return action()

    def save_then(self, action):
        """Speichern (beim ersten Mal mit Namen), danach ``action``."""
        if self._needs_name():
            self._name_before(lambda: self.save_then(action))
            return False
        if not self._persist(current_map=True):
            return False
        action()
        return True

    # ---- Neue Karte --------------------------------------------------------------------------------
    def new_simple_map(self):
        """Neue leere Kampfkarte (ein Feld = 1,5 m); fragt vorher nach ungespeicherten Änderungen."""
        def create():
            from utils.map_document import Atlas
            from utils.map_playability import new_battle_map
            title = 'Neue Karte' if self.purpose == 'library' else 'Neue Kampfkarte'
            self.atlas = Atlas(new_battle_map(title=title), name=title, level='interior')
            self._undo.clear()
            self._redo.clear()
            self._activate()
            self.populate_spinners()
            self.dirty = False
            self.status = 'Neue Karte. Werkzeug wählen, dann auf die Karte tippen.'
        return self.unsaved_then(create)

    def open_from_library(self):
        """„Karte öffnen …“: fragt vorher nach ungespeicherten Änderungen, dann die Kartenbibliothek."""
        def show():
            from ui.map_library import MapLibrary
            self.library_popup = MapLibrary(self)
            self.library_popup.open()
        return self.unsaved_then(show)

    # ---- Menü „Mehr …“ ---------------------------------------------------------------------------
    def more_choices(self):
        """(Titel, Aktion) für das Menü „Mehr …“."""
        choices = [('Neue Karte', self.new_simple_map),
                   ('Karte öffnen …', self.open_from_library),
                   ('Umbenennen …', self.rename_map),
                   ('Speichern unter … (als Kopie)', self.save_as),
                   ('Karte für das Spiel prüfen', self.check_for_game)]
        if self.map_level() == 'interior':
            choices += [(self.look_title(), self.toggle_look), (self.light_title(), self.cycle_light)]
        choices.append(('Bedienung', self.show_info_popup))
        if self.simple_on():
            choices.append(('Profi-Ansicht: Zeichnen und Weltkarten', lambda: self.set_simple_mode(False)))
        elif self.map_level() == 'interior':
            choices.append(('Einfache Ansicht', lambda: self.set_simple_mode(True)))
        choices.append(('Schließen', lambda: None))
        return choices

    def show_more_menu(self):
        return self._choice_popup('Mehr', self.more_choices())

    def simple_help(self):
        return SIMPLE_HELP
