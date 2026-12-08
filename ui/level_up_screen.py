from kivy.metrics import dp
import random
from functools import partial

from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.checkbox import CheckBox
from kivy.uix.spinner import Spinner
from kivy.uix.scrollview import ScrollView
from kivy.uix.screenmanager import Screen
from kivy.app import App
from ui.choice_form import ChoiceForm, wrap as _wrap
from utils.data_manager import SPELL_DATA
from utils.helpers import apply_styles_to_widget, create_styled_popup

ABILITIES = ["Stärke", "Geschicklichkeit", "Konstitution", "Intelligenz", "Weisheit", "Charisma"]
NO_SPELL = ("Keiner", "Wähle Zauber...", "Wähle Ersatz...")


class LevelUpScreen(Screen):
    """Bildschirm für den Stufenaufstieg: Klasse (auch Mehrfachklassen), Wahlen, Attribute, Zauber."""
    def __init__(self, **kwargs):
        super(LevelUpScreen, self).__init__(**kwargs)
        self.character = None
        self.reset_choices()

    def on_pre_enter(self, *args):
        if self.character and self.hp_roll is None:
            self.update_view()
        apply_styles_to_widget(self)

    def set_character(self, character):
        self.reset_choices()
        self._confirmed = False
        self._base_level = character.level
        self.character = character
        self.update_view()

    # -- Aufbau --------------------------------------------------------------------------------
    def update_view(self):
        from core import class_features as cf
        from core import progression
        layout = self.ids.level_up_layout
        layout.clear_widgets()
        if not self.character:
            return
        cls = self.chosen_class or cf.class_of(self.character)
        plan = progression.plan(self.character, cls)
        self.plan = plan
        title = f"Stufenaufstieg zu Stufe {plan['level']}"
        if plan['class_level'] != plan['level']:
            title += f" ({cls} {plan['class_level']})"
        self.ids.title_label.text = title

        layout.add_widget(self._class_row(plan))
        if self.hp_roll is None:
            self.hp_roll = random.randint(1, plan['hit_die'])  # einmal je Aufstieg und Klasse
        self.hp_label = Label(text='', size_hint_y=None, height=dp(40))
        layout.add_widget(self.hp_label)

        if plan['features']:
            layout.add_widget(Label(text="Neue Fähigkeiten:", font_size='20sp', size_hint_y=None, height=dp(44)))
            for feature in plan['features']:
                layout.add_widget(_wrap(Label(text=f"[b]{feature['name']}[/b]\n{feature.get('desc', '')}",
                                              markup=True)))

        self.form = ChoiceForm(self.choice_values, on_change=self._choice_changed, warn=self.show_popup)
        self.choice_buttons = self.form.widgets
        for spec in plan['choices']:
            if spec['key'] != 'feat':
                self.form.add(layout, spec)

        self.ability_scores_to_increase = {}
        self.total_points_allocated = 0
        self.ability_increase_labels = {}
        self.ability_buttons = {}
        self.needs_ability_choice = plan['asi']
        if self.needs_ability_choice:
            feat_spec = next((s for s in plan['choices'] if s['key'] == 'feat'), None)
            if feat_spec and len(feat_spec['options']) > 1:
                self.form.add(layout, feat_spec)
            layout.add_widget(Label(text="Attributsverbesserung (verteile 2 Punkte):", font_size='20sp',
                                    size_hint_y=None, height=dp(44)))
            self.points_label = Label(text="Verbleibende Punkte: 2", size_hint_y=None, height=dp(40))
            layout.add_widget(self.points_label)
            for ability in ABILITIES:
                box = BoxLayout(size_hint_y=None, height=dp(48), spacing=10)
                info_btn = Button(text="?", size_hint_x=0.1, on_press=partial(self.show_ability_info, ability))
                ability_label = Label(text=f"{ability}: {self.character.abilities[ability]}", size_hint_x=0.4)
                increase_label = Label(text="", size_hint_x=0.2)
                self.ability_increase_labels[ability] = increase_label
                plus_btn = Button(text="+", size_hint_x=0.15, on_press=partial(self.increase_ability, ability))
                minus_btn = Button(text="-", size_hint_x=0.15, on_press=partial(self.decrease_ability, ability))
                self.ability_buttons[ability] = (plus_btn, minus_btn)
                for widget in (info_btn, ability_label, increase_label, plus_btn, minus_btn):
                    box.add_widget(widget)
                layout.add_widget(box)

        learning = plan['spells']
        if learning['cantrips'] or learning['spells'] or learning['replace']:
            layout.add_widget(Button(text="Zauber auswählen", on_press=self.show_spell_selection_popup,
                                     size_hint_y=None, height=dp(48)))
        self.refresh_hp_preview()

    def _class_row(self, plan):
        from core import class_features as cf
        from core import progression
        row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        row.add_widget(Label(text='Klasse', size_hint_x=0.25))
        owned = cf.class_levels(self.character)
        self._class_values = {}
        for cls, level, problem in progression.class_options(self.character):
            label = f'{cls}: Stufe {level}' + ('' if cls in owned else ' (neue Klasse)')
            if problem:
                label += ' – nicht möglich'
            self._class_values[label] = (cls, problem)
        current = next((label for label, (cls, _p) in self._class_values.items() if cls == plan['class']), '')
        spinner = Spinner(text=current, values=list(self._class_values))
        spinner.bind(text=self._class_picked)
        self.class_spinner = spinner
        row.add_widget(spinner)
        return row

    def _class_picked(self, spinner, text):
        cls, problem = self._class_values.get(text, (None, ''))
        if cls is None or cls == (self.plan or {}).get('class'):
            return
        if problem:
            self.show_popup('Mehrfachklasse nicht möglich', problem)
            spinner.text = next(label for label, (c, _p) in self._class_values.items() if c == self.plan['class'])
            return
        self.chosen_class = cls
        self.choice_values = {}
        self.spell_choices = {}
        self.hp_roll = None
        self.update_view()

    def _choice_changed(self, key):
        if key == 'feat':
            self._feat_changed()

    def _feat_changed(self):
        feat = self.choice_values.get('feat') or ''
        for plus, minus in getattr(self, 'ability_buttons', {}).values():
            plus.disabled = minus.disabled = bool(feat)
        self.ability_scores_to_increase = {}
        self.total_points_allocated = 0
        self.update_ability_increase_display()
        if feat and self.points_label is not None:
            self.points_label.text = 'Talent gewählt – keine Attributspunkte'

    # -- Zauber ------------------------------------------------------------------------------
    def show_spell_selection_popup(self, instance):
        from core import progression
        if not self.character or not self.plan:
            return
        learning = progression.spell_learning(self.character, self.plan['class'])
        cantrips_to_learn = learning['cantrips']
        spells_to_learn = learning['spells']
        max_spell_level = learning['max_level']
        all_available_spells = learning['list']

        known_cantrips = self.character.spells.get(0, [])
        known_spells_flat = [spell for lvl, spells in self.character.spells.items() if lvl > 0 for spell in spells]

        popup_content = BoxLayout(orientation='vertical', padding=10, spacing=10)
        scroll_content = GridLayout(cols=1, size_hint_y=None, spacing=15)
        scroll_content.bind(minimum_height=scroll_content.setter('height'))

        def checkbox_row(grid, store, spell_name):
            box = BoxLayout(size_hint_y=None, height=dp(48))
            cb = CheckBox(size_hint_x=None, width=dp(48))
            store[spell_name] = cb
            box.add_widget(cb)
            box.add_widget(Button(text=spell_name, on_press=partial(self.show_spell_info_popup, spell_name)))
            grid.add_widget(box)

        def section(text):
            scroll_content.add_widget(Label(text=text, size_hint_y=None, height=dp(48), font_size='18sp'))
            grid = GridLayout(cols=1, size_hint_y=None, spacing=5)
            grid.bind(minimum_height=grid.setter('height'))
            scroll_content.add_widget(grid)
            return grid

        new_cantrip_checkboxes = {}
        if cantrips_to_learn > 0:
            grid = section(f"Wähle {cantrips_to_learn} neue/n Zaubertrick/s")
            for spell_name in sorted(all_available_spells.get(0, [])):
                if spell_name not in known_cantrips:
                    checkbox_row(grid, new_cantrip_checkboxes, spell_name)

        new_spell_checkboxes = {}
        if spells_to_learn > 0:
            grid = section(f"Wähle {spells_to_learn} neue/n Zauber (bis Grad {max_spell_level})")
            for spell_level in range(1, max_spell_level + 1):
                names = [n for n in sorted(all_available_spells.get(spell_level, [])) if n not in known_spells_flat]
                if names:
                    grid.add_widget(Label(text=f"Grad {spell_level}", font_size='16sp', size_hint_y=None, height=25))
                    for spell_name in names:
                        checkbox_row(grid, new_spell_checkboxes, spell_name)

        spell_to_replace_spinner = None
        replacement_spell_spinner = None
        if learning['replace'] and known_spells_flat:
            scroll_content.add_widget(Label(text="Ersetze einen bekannten Zauber", size_hint_y=None, height=dp(48),
                                            font_size='18sp'))
            replace_box = BoxLayout(size_hint_y=None, height=dp(48), spacing=10)
            spell_to_replace_spinner = Spinner(text="Wähle Zauber...", values=["Keiner"] + sorted(known_spells_flat))
            replacements = ["Keiner"]
            for spell_level in range(1, max_spell_level + 1):
                replacements.extend(sorted(all_available_spells.get(spell_level, [])))
            replacement_spell_spinner = Spinner(text="Wähle Ersatz...", values=list(dict.fromkeys(replacements)))
            info_btn1 = Button(text="?", size_hint_x=0.2,
                               on_press=lambda x: self.show_spell_info_popup(spell_to_replace_spinner.text, x))
            info_btn2 = Button(text="?", size_hint_x=0.2,
                               on_press=lambda x: self.show_spell_info_popup(replacement_spell_spinner.text, x))
            for widget in (spell_to_replace_spinner, info_btn1, Label(text="durch", size_hint_x=0.3),
                           replacement_spell_spinner, info_btn2):
                replace_box.add_widget(widget)
            scroll_content.add_widget(replace_box)

        scroll_view = ScrollView()
        scroll_view.add_widget(scroll_content)
        popup_content.add_widget(scroll_view)
        btn_box = BoxLayout(size_hint_y=None, height=dp(50), spacing=10)
        confirm_btn = Button(text="Bestätigen")
        cancel_btn = Button(text="Abbrechen")
        btn_box.add_widget(confirm_btn)
        btn_box.add_widget(cancel_btn)
        popup_content.add_widget(btn_box)
        popup = create_styled_popup(title="Zauber für Stufenaufstieg auswählen", content=popup_content,
                                    size_hint=(0.9, 0.9))

        def confirm_choices(instance):
            selected_cantrips = [name for name, cb in new_cantrip_checkboxes.items() if cb.active]
            if cantrips_to_learn > 0 and len(selected_cantrips) != cantrips_to_learn:
                self.show_popup("Fehler", f"Bitte wähle genau {cantrips_to_learn} Zaubertrick/s.")
                return
            selected_spells = [name for name, cb in new_spell_checkboxes.items() if cb.active]
            if spells_to_learn > 0 and len(selected_spells) != spells_to_learn:
                self.show_popup("Fehler", f"Bitte wähle genau {spells_to_learn} neue/n Zauber.")
                return
            old = spell_to_replace_spinner.text if spell_to_replace_spinner else "Keiner"
            new = replacement_spell_spinner.text if replacement_spell_spinner else "Keiner"
            if old in NO_SPELL and new not in NO_SPELL:
                self.show_popup("Fehler", "Bitte wähle einen Zauber zum Ersetzen aus.")
                return
            if old not in NO_SPELL and new in NO_SPELL:
                self.show_popup("Fehler", "Bitte wähle einen Ersatzzauber aus.")
                return
            if new in known_spells_flat and new != old:
                self.show_popup("Fehler", f"Du kennst '{new}' bereits.")
                return
            self.spell_choices = {'new_cantrips': selected_cantrips, 'new_spells': selected_spells}
            if old not in NO_SPELL and new not in NO_SPELL:
                self.spell_choices['replaced_spell'] = old
                self.spell_choices['replacement_spell'] = new
            popup.dismiss()

        confirm_btn.bind(on_press=confirm_choices)
        cancel_btn.bind(on_press=popup.dismiss)
        apply_styles_to_widget(popup_content)
        popup.open()

    def show_spell_info_popup(self, spell_name, instance):
        if spell_name in NO_SPELL:
            return
        spell_info = SPELL_DATA.get(spell_name, {})
        text = (
            f"[b]Level:[/b] {spell_info.get('level', 'N/A')}\n"
            f"[b]Schule:[/b] {spell_info.get('school', 'N/A')}\n\n"
            f"{spell_info.get('desc', 'Keine Beschreibung verfügbar.')}"
        )
        self.show_popup(spell_name, text)

    # -- Attribute ---------------------------------------------------------------------------
    def increase_ability(self, ability, instance):
        if self.choice_values.get('feat'):
            self.show_popup("Talent gewählt", "Mit einem Talent gibt es auf dieser Stufe keine Attributspunkte.")
            return
        if self.total_points_allocated >= 2:
            self.show_popup("Fehler", "Du hast bereits 2 Punkte verteilt.")
            return
        current_increase = self.ability_scores_to_increase.get(ability, 0)
        if current_increase >= 2:
            self.show_popup("Fehler", "Du kannst ein Attribut um maximal 2, oder zwei Attribute um maximal 1 erhöhen.")
            return
        self.ability_scores_to_increase[ability] = current_increase + 1
        self.total_points_allocated += 1
        self.update_ability_increase_display()

    def decrease_ability(self, ability, instance):
        if self.ability_scores_to_increase.get(ability, 0) > 0:
            self.ability_scores_to_increase[ability] -= 1
            if self.ability_scores_to_increase[ability] == 0:
                del self.ability_scores_to_increase[ability]
            self.total_points_allocated -= 1
            self.update_ability_increase_display()

    def update_ability_increase_display(self):
        if self.points_label is not None:
            self.points_label.text = f'Verbleibende Punkte: {2 - self.total_points_allocated}'
        for ability, label in getattr(self, 'ability_increase_labels', {}).items():
            increase = self.ability_scores_to_increase.get(ability, 0)
            label.text = f'+{increase}' if increase > 0 else ''
        self.refresh_hp_preview()

    def show_ability_info(self, ability_name, instance):
        descriptions = {
            "Stärke": "Misst die körperliche Kraft. Wichtig für Barbaren, Kämpfer und Paladine.",
            "Geschicklichkeit": "Misst die Beweglichkeit, Reflexe und Balance. Wichtig für Schurken, Waldläufer und Mönche.",
            "Konstitution": "Misst die Ausdauer und Lebenskraft. Wichtig für alle Klassen, da es die Trefferpunkte beeinflusst.",
            "Intelligenz": "Misst die geistige Schärfe und das Erinnerungsvermögen. Wichtig für Magier.",
            "Weisheit": "Misst die Wahrnehmungsfähigkeit und Intuition. Wichtig für Kleriker und Druiden.",
            "Charisma": "Misst die Überzeugungskraft und die Stärke der Persönlichkeit. Wichtig für Barden, Hexenmeister und Paktmagier."
        }
        self.show_popup(f"Info: {ability_name}", descriptions.get(ability_name, "Keine Beschreibung verfügbar."))

    # -- Bestätigen ----------------------------------------------------------------------------
    def _gate_value(self, key):
        """Wert, auf den sich eine Bedingung bezieht: Wahl im Bildschirm, sonst der Charakter."""
        from core import class_features as cf
        if self.choice_values.get(key) is not None:
            return self.choice_values[key]
        if key == 'subclass':
            return cf.subclass(self.character, self.plan['class'])
        return cf.choice(self.character, key, '')

    def _missing_choice(self):
        """Titel der ersten Wahl, die im Bildschirm noch fehlt, oder ''."""
        if not self.plan:
            return ''
        return ChoiceForm(self.choice_values).missing(self.plan['choices'], self._gate_value)

    def confirm_level_up(self):
        if not self.character or getattr(self, '_confirmed', False):
            return
        app = App.get_running_app()
        if getattr(getattr(app, 'network_manager', None), 'mode', None) == 'client':
            self.show_popup('DM-Spielstand', 'Stufenaufstiege nimmt die Spielleitung vor. Der neue Stand wird automatisch übertragen.')
            return
        if self.character.level != getattr(self, '_base_level', self.character.level):
            self.set_character(self.character)
            self.show_popup('Aktualisiert', 'Die Stufe hat sich geändert. Bitte die neue Auswahl prüfen.')
            return
        missing = self._missing_choice()
        if missing:
            self.show_popup('Fehler', f'Bitte wählen: {missing}.')
            return
        choices = {}
        if self.chosen_class:
            choices['class'] = self.chosen_class
        feat = self.choice_values.get('feat') or ''
        if self.needs_ability_choice and not feat:
            if self.total_points_allocated != 2:
                self.show_popup('Fehler', 'Bitte verteile genau 2 Attributspunkte.')
                return
            ability_increases = []
            for ability, increase in self.ability_scores_to_increase.items():
                ability_increases.extend([ability] * increase)
            choices['ability_increase'] = ability_increases
        choices.update({k: v for k, v in self.choice_values.items() if v not in (None, [])})
        choices.update(self.spell_choices)
        choices['hp_roll'] = self.hp_roll  # same roll as shown in the preview

        try:
            self.character.level_up(choices)
        except ValueError as e:
            self.show_popup('Fehler', str(e))
            return

        self._confirmed = True
        if (getattr(getattr(app, 'network_manager', None), 'mode', None) == 'dm'
                and getattr(app, 'source_screen', None) == 'dm_main'):
            self.manager.get_screen('dm_main').commit_character(
                self.character, f'{self.character.name}: Stufenaufstieg durch den DM auf Stufe {self.character.level}.')
        self.reset_choices()
        self.manager.get_screen('sheet').load_character(self.character)
        self.manager.current = 'sheet'

    def cancel_level_up(self):
        self.reset_choices()
        self.manager.current = 'sheet'

    def show_popup(self, title, message):
        content = ScrollView()
        label = Label(text=message, markup=True, size_hint_y=None, padding=(10, 10))
        label.bind(
            width=lambda *x: label.setter('text_size')(label, (label.width, None)),
            texture_size=lambda *x: label.setter('height')(label, label.texture_size[1])
        )
        content.add_widget(label)
        popup = create_styled_popup(title=title, content=content, size_hint=(0.8, 0.8))
        popup.open()

    def reset_choices(self):
        self.spell_choices = {}
        self.ability_choices = {}
        self.ability_scores_to_increase = {}
        self.total_points_allocated = 0
        self.needs_ability_choice = False
        self.hp_roll = None
        self.hp_label = None
        self.points_label = None
        self.chosen_class = None
        self.choice_values = {}
        self.choice_buttons = {}
        self.plan = None

    def refresh_hp_preview(self):
        """Shows exactly the HP gain Character.level_up will apply for the rolled die."""
        if not self.character or self.hp_roll is None or self.hp_label is None:
            return
        from core import class_features as cf
        old_mod = (self.character.abilities['Konstitution'] - 10) // 2
        new_con = self.character.abilities['Konstitution'] + self.ability_scores_to_increase.get('Konstitution', 0)
        new_mod = (new_con - 10) // 2
        gain = max(1, self.hp_roll + new_mod) + (new_mod - old_mod) * self.character.level
        cls = (self.plan or {}).get('class')
        had = cf.subclass(self.character, cls) if cls else ''
        if cls == cf.SORCERER and (had or self.choice_values.get('subclass')) == 'draconic':
            gain += 1 if had else cf.level_in(self.character, cls) + 1  # Drakonische Widerstandskraft
        die = (self.plan or {}).get('hit_die')
        self.hp_label.text = f'TP-Zuwachs: +{gain} (Wurf {self.hp_roll}' + (f' auf W{die})' if die else ')')
