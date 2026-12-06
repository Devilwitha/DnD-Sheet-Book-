from kivy.uix.screenmanager import Screen
from kivy.properties import StringProperty
from kivy.app import App
from utils.helpers import resource_path

# Zeilen je Label: Ein einziges Label für den ganzen Changelog ergibt eine Textur, die höher ist,
# als Grafikkarten erlauben (oft 4096-16384 px); Kivy zeigt dann nur eine schwarze Fläche.
CHUNK_LINES = 6


def changelog_sections(text, chunk_lines=CHUNK_LINES):
    """Teilt den Changelog in (Überschrift, [Textstücke]) je Abschnitt; Trennlinien entfallen."""
    sections = []
    for block in str(text or '').replace('\r\n', '\n').split('\n\n'):
        lines = [line.rstrip() for line in block.split('\n')]
        lines = [line for line in lines if line.strip() and set(line.strip()) - set('=-')]
        if not lines:
            continue
        title = ''
        if len(lines) > 1 and not lines[0].lstrip().startswith(('-', '*', '•')):
            title, lines = lines[0].strip(), lines[1:]
        chunks = ['\n'.join(lines[i:i + chunk_lines]) for i in range(0, len(lines), chunk_lines)]
        sections.append((title, chunks))
    return sections


class ChangelogScreen(Screen):
    """Screen to display the changelog."""
    changelog_text = StringProperty('')

    def __init__(self, **kwargs):
        super(ChangelogScreen, self).__init__(**kwargs)
        self.app = App.get_running_app()

    def on_enter(self, *args):
        self.load_changelog()

    def load_changelog(self):
        try:
            with open(resource_path('changelog.txt'), 'r', encoding='utf-8') as f:
                self.changelog_text = f.read()
        except FileNotFoundError:
            self.changelog_text = "changelog.txt nicht gefunden."
        except Exception as e:
            self.changelog_text = f"Fehler beim Laden des Changelogs:\n{e}"
        self.show_changelog()

    def show_changelog(self):
        box = getattr(self, 'ids', {}).get('changelog_box')
        if box is None:
            return
        from kivy.metrics import dp
        from kivy.uix.label import Label
        from kivy.uix.widget import Widget
        from ui import theme
        box.clear_widgets()

        def add(text, **style):
            label = Label(text=text, size_hint_y=None, halign='left', valign='top', **style)
            label.bind(width=lambda w, v: setattr(w, 'text_size', (v, None)),
                       texture_size=lambda w, s: setattr(w, 'height', s[1]))
            label.text_size = (box.width - dp(20), None)
            box.add_widget(label)

        for index, (title, chunks) in enumerate(changelog_sections(self.changelog_text)):
            if index:
                box.add_widget(Widget(size_hint_y=None, height=dp(16)))
            if title:
                add(title, bold=True, font_size='18sp', color=theme.accent())
            for chunk in chunks:
                add(chunk, font_size='15sp')

    def go_back(self):
        self.app.go_back_screen()
