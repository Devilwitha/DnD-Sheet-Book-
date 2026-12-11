from kivy.metrics import dp
import random
from collections import deque
from functools import partial
from utils.storage import CharacterRepository, safe_save_path
from utils.non_ui_helpers import roll_dice
import os

from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.spinner import Spinner
from kivy.uix.scrollview import ScrollView
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import Screen
from kivy.uix.textinput import TextInput
from kivy.uix.checkbox import CheckBox
from kivy.properties import ObjectProperty, BooleanProperty
from kivy.app import App

from core import rules
from utils.data_manager import WEAPON_DATA, SKILL_LIST, SPELL_DATA
from utils.helpers import apply_background, apply_styles_to_widget, create_styled_popup, get_user_saves_dir
from ui.adaptive import AdaptiveGrid, AdaptiveRow

class CharacterSheet(Screen):
    """Finaler Charakterbogen mit allen neuen Features."""
    main_layout = ObjectProperty(None)
    client_mode = BooleanProperty(False)

    def __init__(self, **kwargs):
        super(CharacterSheet, self).__init__(**kwargs)
        self.character = None
        self.currency_labels = {}
        self._rendering_weapon = False
        self.roll_mode = rules.NORMAL
        self.roll_history = deque(maxlen=12)

    def on_pre_enter(self, *args):
        self.client_mode = self.is_client()
        apply_background(self)
        apply_styles_to_widget(self)

        app = App.get_running_app()
        if hasattr(app, 'source_screen') and app.source_screen:
            destination = {'dm_main': 'Spielleitung', 'player_sheet': 'Spiel'}.get(app.source_screen, 'Übersicht')
            self.ids.dm_back_button.text = f"Zurück zu {destination}"
            self.ids.dm_back_button.height = dp(48)
            self.ids.dm_back_button.opacity = 1
            self.ids.dm_back_button.disabled = False
            self.ids.main_menu_button.height = 0
            self.ids.main_menu_button.opacity = 0
            self.ids.main_menu_button.disabled = True
        else:
            self.ids.dm_back_button.height = 0
            self.ids.dm_back_button.opacity = 0
            self.ids.dm_back_button.disabled = True
            self.ids.main_menu_button.height = dp(48)
            self.ids.main_menu_button.opacity = 1
            self.ids.main_menu_button.disabled = False

    def load_character(self, character):
        self.client_mode = self.is_client()
        self.character = character
        if self.character:
            if hasattr(self.character, 'normalize_spells'):
                self.character.normalize_spells()
        self.update_sheet()

    def update_sheet(self):
        if not self.character:
            return

        self.ids.name_label.text = f"{self.character.name}"
        self.ids.class_label.text = f"{self.character.race} {self.character.char_class} {self.character.level}"
        self.ids.alignment_label.text = f"Gesinnung: {self.character.alignment}" if self.character.alignment else ''
        self.refresh_id_card()

        self.ids.stats_box.clear_widgets()
        for ability, score in self.character.abilities.items():
            modifier = (score - 10) // 2
            sign = "+" if modifier >= 0 else ""
            self.ids.stats_box.add_widget(Label(text=f"{ability}:"))
            self.ids.stats_box.add_widget(Label(text=f"{score} ({sign}{modifier})"))
        self.ids.stats_box.add_widget(Label(text="Rüstungsklasse:"))
        self.ids.stats_box.add_widget(Label(text=f"{self.character.armor_class}"))
        self.ids.stats_box.add_widget(Label(text="Initiative:"))
        self.ids.stats_box.add_widget(Label(text=f"{self.character.initiative:+}"))
        self.ids.stats_box.add_widget(Label(text="Bewegungsrate:"))
        self.ids.stats_box.add_widget(Label(text=f"{self.character.speed * 1.5:g}m ({self.character.speed} Felder)"))
        self.ids.stats_box.add_widget(Label(text="Trefferwürfel:"))
        self.ids.stats_box.add_widget(Label(text=f"{self.character.hit_dice}/{self.character.max_hit_dice}"))
        self.ids.stats_box.add_widget(Label(text="Übungsbonus:"))
        self.ids.stats_box.add_widget(Label(text=rules.signed(rules.proficiency_bonus(self.character.level))))
        self.ids.stats_box.add_widget(Label(text="Passive Wahrnehmung:"))
        self.ids.stats_box.add_widget(Label(text=str(rules.passive_perception(self.character))))
        spell_dc = rules.spell_save_dc(self.character)
        if spell_dc is not None:
            self.ids.stats_box.add_widget(Label(text="Zauber-SG:"))
            self.ids.stats_box.add_widget(Label(text=str(spell_dc)))
            self.ids.stats_box.add_widget(Label(text="Zauberangriff:"))
            self.ids.stats_box.add_widget(Label(text=rules.signed(rules.spell_attack_bonus(self.character))))

        self.ids.saves_box.clear_widgets()
        save_proficiencies = rules.saving_throw_proficiencies(self.character)
        for ability in rules.ABILITIES:
            mark = ' •' if ability in save_proficiencies else ''
            btn = Button(text=f"{rules.ABILITY_SHORT[ability]} {rules.signed(rules.saving_throw_bonus(self.character, ability))}{mark}")
            btn.bind(on_press=partial(self.roll_save, ability))
            apply_styles_to_widget(btn)
            self.ids.saves_box.add_widget(btn)
        self.update_mode_buttons()


        self.ids.hp_label.text = self.hp_text()
        self.update_death_box()
        self.update_status_buttons()

        self._rendering_weapon = True
        try:
            self.ids.weapon_spinner.text = self.character.equipped_weapon
            owned = {i['name'] for i in self.character.inventory if i.get('quantity', 1) > 0}
            owned.update(self.character.equipment)
            owned.update(('Unbewaffneter Schlag', self.character.equipped_weapon))
            self.ids.weapon_spinner.values = sorted(owned & WEAPON_DATA.keys()) if self.is_client() else sorted(WEAPON_DATA)
        finally:
            self._rendering_weapon = False
        self.update_weapon_info()

        self.ids.currency_box.clear_widgets()
        from core.loot import COIN_LABELS, CURRENCIES, purse_total_text
        for curr in CURRENCIES:
            self.ids.currency_box.add_widget(Label(text=f"{COIN_LABELS[curr]}:"))
            # Antippen: Betrag eingeben (dazu, ausgeben, setzen) statt vieler +/-.
            self.currency_labels[curr] = Button(text=str(self.character.currency.get(curr, 0)),
                                                on_release=partial(self.edit_currency_amount, curr))
            apply_styles_to_widget(self.currency_labels[curr])
            self.ids.currency_box.add_widget(self.currency_labels[curr])
            btn_box = BoxLayout()

            minus_btn = Button(text="-", disabled=self.is_client(), on_press=partial(self.change_currency, curr, -1))
            plus_btn = Button(text="+", disabled=self.is_client(), on_press=partial(self.change_currency, curr, 1))

            apply_styles_to_widget(minus_btn)
            apply_styles_to_widget(plus_btn)

            btn_box.add_widget(minus_btn)
            btn_box.add_widget(plus_btn)
            self.ids.currency_box.add_widget(btn_box)
        self.ids.currency_box.add_widget(Label(text='Gesamtwert:'))
        self.currency_total = Label(text=purse_total_text(self.character.currency))
        self.ids.currency_box.add_widget(self.currency_total)
        self.ids.currency_box.add_widget(Label(text=''))

        self.ids.features_layout.clear_widgets()
        from core import class_features, progression
        pending = progression.pending_choices(self.character)
        label = (f'Klassenwahlen: {len(pending)} offen – jetzt wählen' if pending
                 else 'Klassenwahlen (Unterklasse, Kampfstil, Talente …)')
        btn = Button(text=label, size_hint_y=None, height=dp(48), bold=bool(pending))
        btn.bind(on_press=lambda *_: self.show_class_choices())
        apply_styles_to_widget(btn)
        if pending:
            btn.background_color = (0.95, 0.65, 0.2, 1)
        self.ids.features_layout.add_widget(btn)
        combat_lines = class_features.summary_lines(self.character)
        if combat_lines:
            btn = Button(text='Im Kampf: ' + ' · '.join(combat_lines), size_hint_y=None, height=dp(48),
                         halign='left', valign='middle', padding=(10, 4))
            btn.bind(width=lambda w, v: setattr(w, 'text_size', (v - dp(20), None)),
                     texture_size=lambda w, s: setattr(w, 'height', max(dp(48), s[1] + dp(12))))
            btn.bind(on_press=lambda *_: self.show_combat_features())
            apply_styles_to_widget(btn)
            self.ids.features_layout.add_widget(btn)
        for feature in self.character.features:
            btn = Button(text=feature['name'], size_hint_y=None, height=dp(48), halign='left', valign='middle', padding=(10, 0))
            btn.bind(on_press=partial(self.show_feature_popup, feature))
            apply_styles_to_widget(btn)
            self.ids.features_layout.add_widget(btn)

        self.update_inventory_display()
        self.update_equipment_display()


    def show_combat_features(self):
        """Klassenressourcen und Klassenaktionen mit Regeltext (Einsatz über „Fähigkeit“ auf der Karte)."""
        from core import class_features
        lines = [f'[b]{line}[/b]' for line in class_features.summary_lines(self.character)]
        for entry in class_features.actions(self.character):
            cost = f" ({entry['cost']})" if entry['cost'] else ''
            lines.append(f"\n[b]{entry['name']}[/b] · {entry['timing']}{cost}\n{entry['text']}")
        lines.append('\nIm Kampf setzt du diese Merkmale über „Fähigkeit“ auf der Karte ein. Göttlicher Schlag, '
                     'Lähmschlag, Rücksichtsloser Angriff und Inspiration wählst du beim Angreifen.')
        self.show_popup('Kampfmerkmale', '\n'.join(lines))

    def show_popup(self, title, message):
        content = ScrollView()
        label = Label(text=message, markup=True, size_hint_y=None, padding=(10, 10))
        label.bind(
            width=lambda *x: label.setter('text_size')(label, (label.width, None)),
            texture_size=lambda *x: label.setter('height')(label, label.texture_size[1])
        )
        content.add_widget(label)
        create_styled_popup(title=title, content=content, size_hint=(0.8, 0.8)).open()

    def update_weapon(self, text):
        if getattr(self, '_rendering_weapon', False) or not self.character or text == self.character.equipped_weapon:
            return
        if self.is_client():
            App.get_running_app().request_character_action('equip_weapon', weapon=text)
            self._rendering_weapon = True
            try:
                self.ids.weapon_spinner.text = self.character.equipped_weapon
            finally:
                self._rendering_weapon = False
            return
        self.character.equipped_weapon = text
        self.update_weapon_info()
        self.sync_character()

    def change_hp(self, amount):
        if not self.allow_dm_edit():
            return
        self.character.hit_points += amount
        from core import conditions
        self.character.hit_points = max(0, min(self.character.hit_points, conditions.max_hp(self.character)))
        self.after_hp_change()

    def hp_text(self):
        ch = self.character
        temp = int(getattr(ch, 'temp_hp', 0) or 0)
        from core import conditions
        return f"TP: {ch.hit_points} / {conditions.max_hp_label(ch)}" + (f" (+{temp} temporär)" if temp else '')

    def after_hp_change(self):
        self.ids.hp_label.text = self.hp_text()
        self.update_death_box()
        self.refresh_id_card()
        self.update_status_buttons()
        self.sync_character()

    def update_status_buttons(self):
        """EP (mit Hinweis auf möglichen Stufenaufstieg) und Zustände unter den Trefferpunkten."""
        from core import experience
        from ui.conditions_dialog import summary
        ids = getattr(self, 'ids', {})
        if not self.character:
            return
        if 'xp_button' in ids:
            text = experience.progress_text(self.character)
            if experience.can_level_up(self.character):
                text += f'\nStufe {self.character.level + 1} möglich'
            ids['xp_button'].text = text
        if 'conditions_button' in ids:
            ids['conditions_button'].text = summary(self.character)

    def edit_experience(self):
        """EP dazugeben, abziehen oder setzen (nur die Spielleitung bzw. ohne Netzwerkspiel)."""
        if not self.character or not self.allow_dm_edit():
            return
        from core import experience
        from ui.amount_dialog import ask_amount

        def chosen(mode, amount):
            current = int(getattr(self.character, 'experience', 0) or 0)
            delta = {'add': amount, 'remove': -min(amount, current), 'set': amount - current}[mode]
            try:
                message = experience.award(self.character, delta)
            except ValueError as exc:
                return str(exc)
            self.roll_history.appendleft(message)
            self.update_status_buttons()
            self.sync_character()
            return None
        ask_amount('Erfahrungspunkte', f'{self.character.name}: {experience.progress_text(self.character)}',
                   [('Dazu', 'add'), ('Abziehen', 'remove'), ('Setzen', 'set')], chosen, quick=(50, 100, 300, 1000))

    def edit_conditions(self):
        """Spielleitung: Zustände setzen. Spieler: nachlesen, was die eigenen Zustände bedeuten."""
        if not self.character:
            return
        from ui.conditions_dialog import open_conditions_editor, show_conditions_info
        if self.is_client():
            return show_conditions_info(self.character)

        def apply(entries):
            self.character.conditions = entries
            self.update_status_buttons()
            self.sync_character()
            return None
        return open_conditions_editor(self.character, apply)

    def edit_hp_amount(self):
        """Schaden, Heilung oder temporäre TP als Betrag eingeben statt vieler Taps."""
        if not self.character or not self.allow_dm_edit():
            return
        from ui.amount_dialog import ask_amount
        from core.character_actions import apply_hp_amount

        def chosen(kind, amount):
            try:
                message = apply_hp_amount(self.character, kind, amount)
            except ValueError as exc:
                return str(exc)
            self.after_hp_change()
            self.roll_history.appendleft(message)
            return None
        ask_amount('Trefferpunkte', f"{self.character.name}: {self.hp_text()}",
                   [('Schaden', 'damage'), ('Heilen', 'heal'), ('Temporäre TP', 'temp')], chosen)

    def refresh_id_card(self):
        card = self.ids.get('id_card')
        if card is not None and self.character is not None:
            card.editable = not self.is_client()
            card.refresh(self.character)

    def edit_appearance(self):
        """Aussehen-Editor; im Netzwerkspiel ändert nur der DM den Spielstand."""
        if not self.character or not self.allow_dm_edit():
            return
        from ui.avatar import look_of
        from ui.avatar_editor import open_avatar_editor

        def done(look):
            self.character.appearance = look
            self.refresh_id_card()
            self.sync_character()
        open_avatar_editor(look_of(self.character), self.character.race, done)

    def sync_character(self):
        """Generic sync function that decides whether to sync to client or host."""
        app = App.get_running_app()
        if app.network_manager.mode == 'dm':
            self.sync_character_to_client()
        elif app.network_manager.mode == 'client':
            self.sync_character_to_host()

    def sync_character_to_host(self):
        self.show_popup('DM-Spielstand', 'Änderungen am Charakterbogen nimmt die Spielleitung vor.')

    def sync_character_to_client(self):
        """DM edits: keep authoritative references consistent, then send a quiet SYNC_CHARACTER."""
        app = App.get_running_app()
        nm = app.network_manager
        if not self.character or nm.mode != 'dm' or not getattr(app, 'source_screen', None):
            return
        self.manager.get_screen('dm_main').commit_character(self.character)

    @staticmethod
    def is_client():
        app = App.get_running_app()
        return getattr(getattr(app, 'network_manager', None), 'mode', None) == 'client'

    def allow_dm_edit(self):
        if self.is_client():
            self.show_popup('DM-Spielstand', 'Während der Sitzung verwaltet der DM Stufe, TP, Geld und Inventar. Spieleraktionen werden vom Host bestätigt.')
            return False
        return True

    def change_currency(self, currency, amount, instance):
        if not self.allow_dm_edit():
            return
        self.character.currency[currency] = max(0, int(self.character.currency.get(currency, 0) or 0) + amount)
        self.after_currency_change(currency)

    def after_currency_change(self, currency):
        from core.loot import purse_total_text
        self.currency_labels[currency].text = str(self.character.currency.get(currency, 0))
        total = getattr(self, 'currency_total', None)
        if total is not None:
            total.text = purse_total_text(self.character.currency)
        self.sync_character()

    def edit_currency_amount(self, currency, *_):
        if not self.character or not self.allow_dm_edit():
            return
        from ui.amount_dialog import ask_amount
        from core.loot import COIN_LABELS, change_coins

        def chosen(mode, amount):
            try:
                change_coins(self.character.currency, currency, amount, mode)
            except ValueError as exc:
                return str(exc)
            self.after_currency_change(currency)
            return None
        label = COIN_LABELS[currency]
        ask_amount(label, f"{self.character.name}: {self.character.currency.get(currency, 0)} {label}",
                   [('Ausgeben', 'remove'), ('Dazu', 'add'), ('Setzen', 'set')], chosen, quick=(1, 10, 50, 100))

    def update_inventory_display(self):
        """Inventar mit Symbolen, Regelzeile und Knöpfen für Anlegen, Einstimmen und Benutzen."""
        from core import items
        from core.item_data import ITEMS
        from ui.item_picker import icon_widget, _escape
        layout = self.ids.inventory_layout
        layout.clear_widgets()
        ch = self.character
        client = self.is_client()
        summary = Label(text=self.inventory_summary(), markup=True, halign='left', valign='top', size_hint_y=None,
                        font_size='13sp')
        summary.bind(width=lambda w, v: setattr(w, 'text_size', (v, None)),
                     texture_size=lambda w, v: setattr(w, 'height', v[1] + dp(8)))
        layout.add_widget(summary)
        for index, item in enumerate(ch.inventory):
            if not isinstance(item, dict):
                continue
            info = items.resolve(item)
            catalog = info['item'] or {}
            icon = icon_widget(catalog or {'icon': info['icon']}, size=dp(40))
            color = items.RARITY_COLORS.get(catalog.get('rarity') or '', 'ffffff') if info['magic'] else 'ffffff'
            badges = []
            if item.get('equipped'):
                badges.append('[color=3cc98a]ausgerüstet[/color]')
            if item.get('attuned'):
                badges.append('[color=b06ae8]eingestimmt[/color]')
            if item.get('offhand'):
                badges.append('[color=3cc98a]zweite Hand[/color]')
            title = f"[b][color={color}]{_escape(item['name'])}[/color][/b]"
            if item.get('quantity', 1) != 1:
                title += f" ×{item['quantity']}"
            if 'healing' in item and not catalog:
                title += f" (Heilung: {item['healing']['count']}W{item['healing']['dice']})"
            rules_line = items.describe(item)
            text = title + (' · ' + ' · '.join(badges) if badges else '')
            if rules_line:
                text += f"\n[size=12sp][color=a8b0b8]{_escape(rules_line)}[/color][/size]"
            item_label = Label(text=text, markup=True, halign='left', valign='middle')
            item_label.bind(width=lambda w, v: setattr(w, 'text_size', (v, None)))
            btn_box = BoxLayout(size_hint_x=None, spacing=dp(4))
            buttons = []
            if info['slot']:
                buttons.append(('Ablegen' if item.get('equipped') else 'Anlegen',
                                partial(self.item_action, 'equip_item', index)))
            if info['attune']:
                buttons.append(('Lösen' if item.get('attuned') else 'Einstimmen',
                                partial(self.item_action, 'attune_item', index)))
            if items.light_melee(info):
                buttons.append(('1 Hand' if item.get('offhand') else '2. Hand',
                                partial(self.item_action, 'offhand_item', index)))
            effects = info['effects']
            if any(k in effects for k in ('heal', 'temp_hp', 'timed', 'learn', 'poison')):
                if catalog:
                    buttons.append(('Benutzen', partial(self.item_action, 'use_item', index)))
                else:
                    buttons.append(('Benutzen', partial(self.use_healing_item, index)))
            if not client:
                buttons.append(('−', partial(self.adjust_item_quantity, index, -1)))
                buttons.append(('+', partial(self.adjust_item_quantity, index, 1)))
                if catalog:
                    buttons.append(('?', partial(self.show_item_details, index)))
            elif catalog:
                buttons.append(('?', partial(self.show_item_details, index)))
            for label, action in buttons:
                width = dp(40) if len(label) <= 1 else dp(98)
                button = Button(text=label, size_hint_x=None, width=width, font_size='13sp')
                button.bind(on_press=action)
                btn_box.add_widget(button)
            btn_box.width = sum(c.width for c in btn_box.children) + dp(4) * max(0, len(buttons) - 1)
            # Schmale Spalte (z. B. Innendisplay hochkant): Knöpfe unter den Namen statt daneben
            layout.add_widget(AdaptiveRow(item_label, btn_box if buttons else None, icon=icon))

    def inventory_summary(self):
        """RK-Aufschlüsselung, Traglast, Einstimmung, temporäre TP und laufende Wirkungen."""
        from core import items
        ch = self.character
        ac, parts = items.armor_class(ch)
        weight, capacity = items.carried_weight(ch), items.carrying_capacity(ch)
        attuned = sum(1 for e in ch.inventory if isinstance(e, dict) and e.get('attuned'))
        heavy = '[color=ef5b6b] – überladen![/color]' if weight > capacity else ''
        fmt = lambda v: f'{v:.1f}'.replace('.', ',')
        lines = [f"[b]RK {ac}[/b]: {', '.join(parts)}",
                 f"Traglast: {fmt(weight)} / {fmt(capacity)} kg{heavy} · Einstimmung: {attuned}/{items.MAX_ATTUNED}"]
        if getattr(ch, 'temp_hp', 0):
            lines.append(f"Temporäre TP: {ch.temp_hp}")
        effects = getattr(ch, 'active_effects', None) or []
        if effects:
            lines.append('Wirkungen: ' + ', '.join(
                f"{e.get('name', 'Wirkung')} ({max(1, int(e.get('rounds', 0)) // 10)} min)" for e in effects))
        if items.stealth_disadvantage(ch):
            lines.append('Rüstung: Nachteil auf Heimlichkeit')
        return '\n'.join(lines)

    def item_action(self, action, index, instance=None):
        """Anlegen, Einstimmen oder Benutzen; im Netzwerkspiel bestätigt der Host."""
        if not self.character or not 0 <= index < len(self.character.inventory):
            return
        name = self.character.inventory[index].get('name')
        if self.is_client():
            App.get_running_app().request_character_action(action, index=index, name=name)
            return
        from core import items
        handler = {'equip_item': items.equip, 'attune_item': items.attune, 'use_item': items.use,
                   'offhand_item': items.toggle_offhand}[action]
        try:
            message = handler(self.character, index)
        except ValueError as exc:
            self.show_popup('Gegenstand', str(exc))
            return
        self.character.refresh_item_effects()
        self.update_sheet()
        self.sync_character()
        if action == 'use_item' or '(' in message:
            self.show_popup('Gegenstand', message)

    def show_item_details(self, index, instance=None):
        from core import items
        if not 0 <= index < len(self.character.inventory):
            return
        entry = self.character.inventory[index]
        info = items.resolve(entry)
        catalog = info['item'] or {}
        lines = [f"[b]{entry['name']}[/b]", catalog.get('category', '')]
        if catalog.get('rarity'):
            lines.append(f"Seltenheit: {catalog['rarity']}" + (' · Einstimmung nötig' if info['attune'] else ''))
        rules_line = items.describe(entry)
        if rules_line:
            lines.append(rules_line)
        if catalog.get('cost'):
            lines.append(f"Wert: {items.price_text(catalog['cost'])}")
        if info['attune']:
            reason = items.attune_requirement(self.character, info)
            if reason:
                lines.append(f'[color=ef5b6b]Einstimmung {reason}[/color]')
        if catalog.get('desc'):
            lines.append('\n' + catalog['desc'])
        self.show_popup(entry['name'], '\n'.join(l for l in lines if l))

    def adjust_item_quantity(self, item_index, amount, instance):
        if not self.allow_dm_edit():
            return
        if 0 <= item_index < len(self.character.inventory):
            self.character.inventory[item_index]['quantity'] += amount
            if self.character.inventory[item_index]['quantity'] <= 0:
                self.character.inventory.pop(item_index)
            self.update_inventory_display()
            self.sync_character()

    def use_healing_item(self, item_index, instance):
        if self.is_client():
            App.get_running_app().request_character_action('healing_item', index=item_index)
            return
        if 0 <= item_index < len(self.character.inventory):
            item = self.character.inventory[item_index]
            healing_info = item.get('healing')
            if healing_info:
                num_dice = healing_info['count']
                dice_type = healing_info['dice']
                total_healed = sum(random.randint(1, dice_type) for _ in range(num_dice))
                from core import conditions
                top = max(self.character.hit_points, conditions.max_hp(self.character))
                self.character.hit_points = min(top, self.character.hit_points + total_healed)
                self.show_popup("Gegenstand benutzt", f"{total_healed} TP wiederhergestellt mit {item['name']}.")
                self.adjust_item_quantity(item_index, -1, None) # This will sync
                self.update_sheet()

    def update_equipment_display(self):
        self.ids.equipment_layout.clear_widgets()
        for item_name, ac_bonus in self.character.equipment.items():
            item_row = BoxLayout(size_hint_y=None, height=dp(48), spacing=10)
            item_row.add_widget(Label(text=f"{item_name} (RK +{ac_bonus})", halign='left', valign='middle'))
            remove_btn = Button(text="-", disabled=self.is_client(), size_hint_x=0.2)
            remove_btn.bind(on_press=partial(self.remove_equipment, item_name))
            item_row.add_widget(remove_btn)
            self.ids.equipment_layout.add_widget(item_row)

    def remove_equipment(self, item_name, instance):
        if not self.allow_dm_edit():
            return
        if item_name in self.character.equipment:
            del self.character.equipment[item_name]
            self.character.calculate_armor_class()
            self.update_sheet()
            self.sync_character()

    def show_add_equipment_popup(self):
        if not self.allow_dm_edit():
            return
        content = BoxLayout(orientation='vertical', padding=10, spacing=10)
        name_input = TextInput(hint_text="Ausrüstungsname", multiline=False)
        ac_input = TextInput(hint_text="Bonus auf die Rüstungsklasse (RK)", multiline=False)
        content.add_widget(name_input)
        content.add_widget(ac_input)
        add_btn = Button(text="Hinzufügen")
        content.add_widget(add_btn)
        popup = create_styled_popup(title="Ausrüstung hinzufügen", content=content, size_hint=(0.8, 0.5))
        def add_action(instance):
            name = name_input.text.strip()
            try:
                ac_bonus = int(ac_input.text.strip())
                if name:
                    self.character.equipment[name] = ac_bonus
                    self.character.calculate_armor_class()
                    self.update_sheet()
                    self.sync_character()
                    popup.dismiss()
                else:
                    self.show_popup("Fehler", "Bitte einen Namen eingeben.")
            except ValueError:
                self.show_popup("Fehler", "Der RK-Bonus muss eine Zahl sein.")
        add_btn.bind(on_press=add_action)
        apply_styles_to_widget(content)
        popup.open()

    def show_add_item_popup(self):
        """Gegenstand aus dem SRD-Katalog wählen (oder einen eigenen anlegen)."""
        if not self.allow_dm_edit():
            return
        from core import items
        from ui.item_picker import open_item_picker

        def picked(entry):
            items.add_to_inventory(self.character, entry)
            self.character.refresh_item_effects()
            self.update_sheet()
            self.sync_character()
        open_item_picker(picked, title='Gegenstand hinzufügen')

    def show_custom_item_popup(self):
        if not self.allow_dm_edit():
            return
        content = BoxLayout(orientation='vertical', padding=10, spacing=10)
        item_input = TextInput(hint_text="Gegenstandname", multiline=False)
        content.add_widget(item_input)
        healing_box = BoxLayout(size_hint_y=None, height=dp(48))
        healing_box.add_widget(Label(text="Heilitem:"))
        is_healing_checkbox = CheckBox()
        healing_box.add_widget(is_healing_checkbox)
        content.add_widget(healing_box)
        dice_count_input = TextInput(hint_text="Anzahl Würfel (z.B. 2)", multiline=False, disabled=True)
        dice_type_input = TextInput(hint_text="Würfelart (z.B. 4 für d4)", multiline=False, disabled=True)
        def on_checkbox_active(checkbox, value):
            dice_count_input.disabled = not value
            dice_type_input.disabled = not value
        is_healing_checkbox.bind(active=on_checkbox_active)
        content.add_widget(dice_count_input)
        content.add_widget(dice_type_input)
        add_btn = Button(text="Hinzufügen")
        content.add_widget(add_btn)
        popup = create_styled_popup(title="Item hinzufügen", content=content, size_hint=(0.8, 0.7))
        def add_action(instance):
            item_name = item_input.text.strip()
            if not item_name:
                self.show_popup("Fehler", "Bitte einen Namen für den Gegenstand eingeben.")
                return
            is_healing = is_healing_checkbox.active
            healing_details = None
            if is_healing:
                try:
                    count = int(dice_count_input.text)
                    dice = int(dice_type_input.text)
                    healing_details = {"count": count, "dice": dice}
                except ValueError:
                    self.show_popup("Fehler", "Ungültige Würfel-Eingabe für Heilitem.")
                    return
            found_item = None
            for item in self.character.inventory:
                if item['name'] == item_name:
                    item_is_healing = 'healing' in item
                    if is_healing and item_is_healing and item.get('healing') and healing_details and \
                       item['healing']['count'] == healing_details['count'] and \
                       item['healing']['dice'] == healing_details['dice']:
                        found_item = item
                        break
                    elif not is_healing and not item_is_healing:
                        found_item = item
                        break
            if found_item:
                found_item['quantity'] += 1
            else:
                new_item = {"name": item_name, "quantity": 1}
                if is_healing:
                    new_item['healing'] = healing_details
                self.character.inventory.append(new_item)
            self.update_inventory_display()
            self.sync_character()
            popup.dismiss()
        add_btn.bind(on_press=add_action)
        apply_styles_to_widget(content)
        popup.open()

    def show_feature_popup(self, feature, instance):
        self.show_popup(feature['name'], feature['desc'])

    def show_info_popup(self):
        prof_text = ", ".join(self.character.proficiencies)
        lang_text = ", ".join(self.character.languages)
        features_text = ""
        if self.character.features:
            features_text = "\n\n[b]Klassenmerkmale:[/b]\n"
            for feature in self.character.features:
                features_text += f"- {feature['name']}\n"
        skills_text = "\n\n[b]Fertigkeiten[/b] (• = geübt):\n"
        for skill in SKILL_LIST:
            mark = ' •' if rules.skill_proficient(self.character, skill) else ''
            skills_text += f"- {skill}: {rules.signed(rules.skill_bonus(self.character, skill))}{mark}\n"
        saves = rules.saving_throw_proficiencies(self.character)
        skills_text += "\n[b]Rettungswürfe:[/b]\n"
        for ability in rules.ABILITIES:
            mark = ' •' if ability in saves else ''
            skills_text += f"- {ability}: {rules.signed(rules.saving_throw_bonus(self.character, ability))}{mark}\n"
        skills_text += "\n"
        text = (
            f"[b]Gesinnung:[/b] {self.character.alignment}\n\n"
            f"[b]Hintergrund:[/b] {self.character.background}\n\n"
            f"[b]Kompetenzen:[/b]\n{prof_text}\n\n"
            f"[b]Sprachen:[/b]\n{lang_text}\n\n"
            f"{skills_text}"
            f"[b]Persönliche Merkmale:[/b]\n{self.character.personality_traits}\n\n"
            f"[b]Ideale:[/b]\n{self.character.ideals}\n\n"
            f"[b]Bindungen:[/b]\n{self.character.bonds}\n\n"
            f"[b]Makel:[/b]\n{self.character.flaws}"
            f"{features_text}"
        )
        self.show_popup("Charakter-Informationen", text)

    def show_spells_popup(self):
        content = ScrollView()
        grid = GridLayout(cols=1, size_hint_y=None, spacing=5, padding=10)
        grid.bind(minimum_height=grid.setter('height'))
        spell_dc = rules.spell_save_dc(self.character)
        if spell_dc is not None:
            ability = rules.spellcasting_ability(self.character)
            grid.add_widget(Label(
                text=f"Zauber-SG {spell_dc} · Zauberangriff {rules.signed(rules.spell_attack_bonus(self.character))} ({ability})",
                size_hint_y=None, height=dp(40)))
        from core import race_traits
        race_names = race_traits.race_spell_names(self.character)
        race_ability = race_traits.spell_ability(self.character)
        if race_names and race_ability:
            mod = rules.ability_modifier(self.character, race_ability)
            prof = rules.proficiency_bonus(self.character.level)
            grid.add_widget(Label(
                text=f"Zauber aus dem Volk: SG {8 + prof + mod} · Zauberangriff {rules.signed(prof + mod)} ({race_ability})",
                size_hint_y=None, height=dp(40)))
        if not self.character.spells:
            grid.add_widget(Label(text="Dieser Charakter kann nicht zaubern.", size_hint_y=None, height=dp(48)))
        else:
            for spell_level in sorted(self.character.spells.keys()):
                spell_list = self.character.spells[spell_level]
                if not spell_list: continue
                level_name = "Zaubertricks" if spell_level == 0 else f"Level {spell_level} Zauber"
                if spell_level > 0:
                    max_slots = self.character.max_spell_slots.get(str(spell_level), 0)
                    current_slots = self.character.current_spell_slots.get(str(spell_level), 0)
                    level_name += f" ({current_slots}/{max_slots})"
                grid.add_widget(Label(text=level_name, font_size='18sp', size_hint_y=None, height=dp(48)))
                # Breite Dialoge (Innendisplay, PC): Zauber in zwei oder drei Spalten statt einer langen Liste
                spells_grid = AdaptiveGrid(min_col=dp(240))
                for spell_name in sorted(spell_list):
                    label = spell_name + (' · Volk' if spell_name in race_names else '')
                    btn = Button(text=label, size_hint_y=None, height=dp(48))
                    btn.bind(on_press=partial(self.show_spell_details_popup, spell_name))
                    spells_grid.add_widget(btn)
                grid.add_widget(spells_grid)
        content.add_widget(grid)
        apply_styles_to_widget(content)
        create_styled_popup(title="Zauberbuch", content=content, size_hint=(0.8, 0.9)).open()

    def show_spell_details_popup(self, spell_name, instance):
        from core import spells
        spell_info = SPELL_DATA.get(spell_name, {})
        text = (
            f"[b]Level:[/b] {spell_info.get('level', 'N/A')}\n"
            f"[b]Schule:[/b] {spell_info.get('school', 'N/A')}\n"
            f"{spells.info_line(spell_name)}\n\n"
            f"{spell_info.get('desc', 'Keine Beschreibung verfügbar.')}"
        )
        content = BoxLayout(orientation='vertical', padding=10, spacing=10)
        scroll_view = ScrollView()
        label = Label(text=text, markup=True, size_hint_y=None, padding=(10, 10))
        label.bind(
            width=lambda *x: label.setter('text_size')(label, (label.width, None)),
            texture_size=lambda *x: label.setter('height')(label, label.texture_size[1])
        )
        scroll_view.add_widget(label)
        content.add_widget(scroll_view)
        popup = create_styled_popup(title=spell_name, content=content, size_hint=(0.8, 0.9))
        if spell_info.get("level", 0) > 0:
            cast_btn = Button(text="Wirken", size_hint_y=None, height=dp(48))
            cast_btn.bind(on_press=lambda x: (self.cast_spell(spell_name, spell_info.get('level'), popup)))
            content.add_widget(cast_btn)
            if self.character and spells.can_ritual(self.character, spell_name):
                ritual_btn = Button(text="Als Ritual wirken (ohne Zauberplatz, 10 Minuten länger)", size_hint_y=None,
                                    height=dp(48))
                ritual_btn.bind(on_press=lambda x: self.cast_spell(spell_name, spell_info.get('level'), popup, True))
                content.add_widget(ritual_btn)
        apply_styles_to_widget(content)
        popup.open()

    def cast_spell(self, spell_name, spell_level, spell_details_popup, ritual=False):
        if self.is_client():
            extra = {'ritual': True} if ritual else {}
            App.get_running_app().request_character_action('cast_spell', spell=spell_name, **extra)
            spell_details_popup.dismiss()
            return
        from core import spells
        if ritual:  # kein Zauberplatz
            self.show_popup("Ritual", f"Du wirkst '{spell_name}' als Ritual: 10 Minuten länger, kein Zauberplatz.")
            spell_details_popup.dismiss()
            return
        try:
            note = spells.pay(self.character, spell_name)  # Zauber aus dem Volk oder Zauberplatz
        except ValueError:
            self.show_popup("Keine Zauberplätze", f"Keine Zauberplätze für Level {spell_level} mehr übrig.")
            return
        self.show_popup("Zauber gewirkt", f"Du hast '{spell_name}' gewirkt" + (f" ({note})." if note else "."))
        self.sync_character()
        spell_details_popup.dismiss()
        self.show_spells_popup()

    def class_choice_lines(self):
        """Übersicht: Klassen mit Unterklasse, Kampfstile, weitere Wahlen und Talente."""
        from core import class_features as cf
        from core.subclasses import SUBCLASSES, choice_label
        char = self.character
        lines = []
        for cls, lvl in cf.class_levels(char).items():
            sub = SUBCLASSES.get(cls, {}).get(cf.subclass(char, cls) or '', {}).get('name', '')
            lines.append(f'{cls} {lvl}' + (f' – {sub}' if sub else ''))
        if cf.styles(char):
            lines.append(choice_label('style', cf.styles(char)))
        for key, value in (getattr(char, 'class_choices', None) or {}).items():
            if key != 'styles' and value not in (None, '', []):
                lines.append(choice_label(key, value))
        for feat in getattr(char, 'feats', None) or []:
            lines.append(choice_label('feat', feat))
        return lines

    def show_class_choices(self):
        """Klassenwahlen ansehen und offene Wahlen nachholen (alte Spielstände, Wahlen der 1. Stufe)."""
        from core import class_features as cf
        from core import progression
        from ui.choice_form import ChoiceForm, wrap
        char = self.character
        if not char:
            return
        specs = progression.pending_choices(char)
        content = BoxLayout(orientation='vertical', padding=10, spacing=10)
        grid = GridLayout(cols=1, size_hint_y=None, spacing=dp(6))
        grid.bind(minimum_height=grid.setter('height'))
        grid.add_widget(wrap(Label(text='\n'.join(self.class_choice_lines()) or 'Noch keine Klassenwahlen.')))
        form = ChoiceForm(warn=self.show_popup, defaults=())
        if specs:
            grid.add_widget(wrap(Label(text='[b]Offene Wahlen[/b] (aus früheren Stufen oder der Erstellung)',
                                       markup=True, font_size='18sp'), 36))
            for spec in specs:
                form.add(grid, spec)
        else:
            grid.add_widget(wrap(Label(text='Alles gewählt. Neue Wahlen kommen mit dem Stufenaufstieg.')))
        scroll = ScrollView()
        scroll.add_widget(grid)
        content.add_widget(scroll)
        row = BoxLayout(size_hint_y=None, height=dp(50), spacing=10)
        save_btn = Button(text='Wahlen übernehmen', disabled=not specs)
        close_btn = Button(text='Schließen')
        row.add_widget(save_btn)
        row.add_widget(close_btn)
        content.add_widget(row)
        popup = create_styled_popup(title='Klassenwahlen', content=content, size_hint=(0.92, 0.92))

        def save(_instance):
            missing = form.missing(specs, lambda key: form.values.get(key) or cf.choice(char, key, ''))
            if missing:
                self.show_popup('Fehler', f'Bitte wählen: {missing}.')
                return
            choices = form.chosen()
            if self.is_client():  # der DM prüft und überträgt den neuen Stand
                if App.get_running_app().request_character_action('class_choices', choices=choices):
                    popup.dismiss()
                return
            try:
                char.apply_pending_choices(choices)
            except ValueError as exc:
                self.show_popup('Fehler', str(exc))
                return
            popup.dismiss()
            self.update_sheet()
            self.sync_character()
            self.show_popup('Gespeichert', 'Die Klassenwahlen sind eingetragen.')

        save_btn.bind(on_press=save)
        close_btn.bind(on_press=popup.dismiss)
        apply_styles_to_widget(content)
        popup.open()
        return popup

    def open_level_up_screen(self):
        if not self.allow_dm_edit():
            return
        self.manager.get_screen('level_up').set_character(self.character)
        self.manager.current = 'level_up'

    def show_notes_popup(self):
        """Freie Notizen zum Helden: Hinweise, Namen, Aufträge … Sie stehen auch im PDF des Bogens."""
        from core.character_actions import NOTES_MAX
        if not self.character:
            return
        content = BoxLayout(orientation='vertical', padding=10, spacing=10)
        field = TextInput(text=str(getattr(self.character, 'notes', '') or ''), multiline=True,
                          hint_text='Notizen zu deinem Helden – Namen, Hinweise, Aufträge …')
        field.bind(text=lambda w, v: setattr(w, 'text', v[:NOTES_MAX]) if len(v) > NOTES_MAX else None)
        content.add_widget(field)
        row = BoxLayout(size_hint_y=None, height=dp(50), spacing=10)
        save_btn = Button(text='Übernehmen')
        close_btn = Button(text='Abbrechen')
        row.add_widget(save_btn)
        row.add_widget(close_btn)
        content.add_widget(row)
        popup = create_styled_popup(title='Notizen', content=content, size_hint=(0.92, 0.85))

        def save(_instance):
            text = field.text[:NOTES_MAX]
            if self.is_client():  # der DM verwaltet den Spielstand und schickt ihn zurück
                if App.get_running_app().request_character_action('set_notes', text=text):
                    popup.dismiss()
                return
            self.character.notes = text
            self.sync_character()
            popup.dismiss()
            if App.get_running_app().network_manager.mode != 'dm':
                self.show_popup('Notizen', 'Notizen übernommen. Mit „Speichern“ sicherst du den Helden.')
        save_btn.bind(on_press=save)
        close_btn.bind(on_press=popup.dismiss)
        popup.open()

    def export_pdf(self):
        """Charakterbogen als PDF speichern und öffnen (ui/sheet_export.py)."""
        from ui.options_screen import read_app_version
        from ui.sheet_export import export_sheet
        export_sheet(self.character, read_app_version())

    def save_character(self):
        saves_dir = get_user_saves_dir("characters")
        filename = f"{self.character.name.lower().replace(' ', '_')}.char"
        filepath = os.path.join(saves_dir, filename)
        try:
            filepath = CharacterRepository().save(self.character)
            self.show_popup("Gespeichert", f"Charakter als '{filepath}' gespeichert.")
        except Exception as e:
            self.show_popup("Fehler", f"Fehler beim Speichern: {e}")

    # ------------------------------------------------------------------
    # Würfe (Regeln in core/rules.py). Reine Würfe ändern den Spielstand
    # nicht und sind deshalb auch im Netzwerkspiel lokal erlaubt.
    # ------------------------------------------------------------------
    def set_roll_mode(self, mode):
        self.roll_mode = mode if mode in rules.MODE_LABELS else rules.NORMAL
        self.update_mode_buttons()

    def update_mode_buttons(self):
        for mode, widget_id in ((rules.NORMAL, 'mode_normal'), (rules.ADVANTAGE, 'mode_advantage'),
                                (rules.DISADVANTAGE, 'mode_disadvantage')):
            label = rules.MODE_LABELS[mode]
            self.ids[widget_id].text = f'[b][u]{label}[/u][/b]' if mode == self.roll_mode else label

    def update_weapon_info(self):
        if not self.character:
            return
        profile = rules.weapon_profile(self.character)
        reach = profile['range']
        reach_text = '1 Feld' if reach == 1 else f'{reach} Felder'
        self.ids.weapon_info_label.text = (
            f"Angriff {rules.signed(profile['to_hit'])} · Schaden {rules.damage_text(profile)} · {reach_text}")

    def update_death_box(self):
        box = self.ids.death_box
        status = rules.death_status(self.character)
        visible = status != 'conscious'
        box.height = dp(96) if visible else 0
        box.opacity = 1 if visible else 0
        box.disabled = not visible
        if not visible:
            return
        state = rules.death_save_state(self.character)
        headline = {'dying': 'Bewusstlos', 'stable': 'Stabil', 'dead': 'Tot'}[status]
        self.ids.death_label.text = (f"{headline} · Erfolge {state['successes']}/3 · "
                                     f"Fehlschläge {state['failures']}/3")
        self.ids.death_button.disabled = status != 'dying'

    def _report_roll(self, title, text, short):
        """Zeigt den Wurf, merkt ihn für den Würfeldialog und meldet ihn im Netzwerkspiel dem DM."""
        self.roll_history.appendleft(f'{title}: {short}')
        if self.is_client():
            try:
                App.get_running_app().network_manager.send_to_dm('LOG', f"{title}: {text.replace(chr(10), ' ')}")
            except Exception:
                pass
        self.show_popup(title, text)

    def roll_save(self, ability, *_args):
        result = rules.check(rules.saving_throw_bonus(self.character, ability), self.roll_mode)
        self._report_roll(f'Rettungswurf {ability}', rules.describe_check(result), str(result['total']))

    def roll_skill(self, skill, *_args):
        ability = rules.ABILITY_SHORT.get(SKILL_LIST.get(skill, ''), '')
        result = rules.check(rules.skill_bonus(self.character, skill), self.roll_mode)
        self._report_roll(f'{skill} ({ability})', rules.describe_check(result), str(result['total']))

    def roll_attack(self):
        result = rules.attack(self.character, self.roll_mode)
        profile = result['profile']
        text = f"{profile['name']} ({rules.ABILITY_SHORT.get(profile['ability'], '')}"
        text += ', Finesse)' if profile['finesse'] else ')'
        text += '\n' + rules.describe_check(result)
        if result['fumble']:
            text += '\nDer Angriff verfehlt automatisch.'
            short = f"{result['total']}, verfehlt"
        else:
            text += '\n\nSchaden bei Treffer: ' + rules.describe_damage(result['damage'])
            short = f"{result['total']}, {result['damage']['total']} Schaden"
        self._report_roll('Angriff', text, short)

    def roll_damage(self):
        profile = rules.weapon_profile(self.character)
        damage = rules.roll_damage(profile)
        self._report_roll('Schadenswurf', f"{profile['name']} ({rules.damage_text(profile)}):\n"
                          + rules.describe_damage(damage), f"{damage['total']} Schaden")

    def roll_death_save(self):
        if not self.character:
            return
        if self.is_client():
            App.get_running_app().request_character_action('death_save')
            return
        try:
            result = rules.death_save(self.character)
        except ValueError as error:
            self.show_popup('Todesrettungswurf', str(error))
            return
        self.update_sheet()
        self.sync_character()
        self._report_roll('Todesrettungswurf',
                          f"W20: {result['roll']}\n{result['message']}\n\n"
                          f"Erfolge {result['successes']}/3 · Fehlschläge {result['failures']}/3",
                          f"{result['roll']}, {result['message']}")

    def show_skills_popup(self):
        if not self.character:
            return
        grid = GridLayout(cols=1, size_hint_y=None, spacing=dp(4), padding=dp(6))
        grid.bind(minimum_height=grid.setter('height'))
        grid.add_widget(Label(text=f'Würfe mit: {rules.MODE_LABELS[self.roll_mode]}  ·  • = geübt',
                              size_hint_y=None, height=dp(32)))
        order = lambda s: s.replace('Ä', 'A').replace('Ö', 'O').replace('Ü', 'U')
        for skill in sorted(SKILL_LIST, key=order):
            ability = rules.ABILITY_SHORT.get(SKILL_LIST[skill], '')
            mark = ' •' if rules.skill_proficient(self.character, skill) else ''
            btn = Button(text=f'{skill} ({ability}) {rules.signed(rules.skill_bonus(self.character, skill))}{mark}',
                         size_hint_y=None, height=dp(44))
            btn.bind(on_press=partial(self.roll_skill, skill))
            grid.add_widget(btn)
        scroll = ScrollView()
        scroll.add_widget(grid)
        apply_styles_to_widget(scroll)
        create_styled_popup(title='Fertigkeiten', content=scroll, size_hint=(0.85, 0.9)).open()

    def show_dice_roller(self):
        """Freier Würfeldialog (ui/dice_dialog.py); im Netzwerkspiel sieht der DM den Wurf."""
        from ui.dice_dialog import open_dice_roller

        def report(result, _shared):
            if self.is_client():
                App.get_running_app().network_manager.send_to_dm('LOG', f"würfelt {result['text'].replace(chr(10), ' ')}")
        open_dice_roller(self.roll_history, lambda: self.roll_mode, self.set_roll_mode, report)

    def roll_d20(self):
        result = rules.check(0, self.roll_mode)
        self._report_roll('W20', rules.describe_check(result), str(result['total']))

    def roll_initiative(self):
        result = rules.check(self.character.initiative, self.roll_mode)
        self._report_roll('Initiative', rules.describe_check(result), str(result['total']))

    def show_rest_popup(self):
        content = BoxLayout(orientation='vertical', padding=10, spacing=10)
        long_rest_btn = Button(text="Lange Rast")
        content.add_widget(long_rest_btn)
        short_rest_btn = Button(text="Kurze Rast")
        content.add_widget(short_rest_btn)
        popup = create_styled_popup(title="Rasten", content=content, size_hint=(0.6, 0.4))
        long_rest_btn.bind(on_press=lambda x: (self.do_long_rest(), popup.dismiss()))
        short_rest_btn.bind(on_press=lambda x: (self.show_short_rest_popup(), popup.dismiss()))
        apply_styles_to_widget(content)
        popup.open()

    def do_long_rest(self):
        if self.is_client():
            App.get_running_app().request_character_action('long_rest')
            return
        self.character.long_rest()
        self.update_sheet()
        self.show_popup("Lange Rast", "Du bist vollständig ausgeruht. TP und Zauberplätze wurden wiederhergestellt.")
        self.sync_character()

    def go_back(self):
        """Navigates back to the source screen and clears the source."""
        app = App.get_running_app()
        if hasattr(app, 'source_screen') and app.source_screen:
            self.manager.current = app.source_screen
            app.source_screen = None # Clear the source after using it
        else:
            self.manager.current = 'main' # Fallback

    def show_short_rest_popup(self):
        content = BoxLayout(orientation='vertical', padding=10, spacing=10)
        if self.character.hit_dice == 0:
            content.add_widget(Label(text="Du hast keine Trefferwürfel mehr übrig."))
        else:
            content.add_widget(Label(text=f"Verfügbare Trefferwürfel: {self.character.hit_dice}/{self.character.max_hit_dice}"))
            dice_input = TextInput(hint_text="Anzahl der zu verwendenden Würfel", input_filter='int', multiline=False)
            content.add_widget(dice_input)
            heal_btn = Button(text="Heilen")
            content.add_widget(heal_btn)
            popup = create_styled_popup(title="Kurze Rast", content=content, size_hint=(0.8, 0.5))
            def heal_action(instance, p):
                try:
                    dice_to_spend = int(dice_input.text)
                    if 0 < dice_to_spend <= self.character.hit_dice:
                        if self.is_client():
                            App.get_running_app().request_character_action('short_rest', dice=dice_to_spend)
                            p.dismiss()
                            return
                        healed_amount = self.character.short_rest(dice_to_spend)
                        self.update_sheet()
                        self.show_popup("Heilung", f"Du hast {healed_amount} TP wiederhergestellt.")
                        self.sync_character()
                        p.dismiss()
                    else:
                        self.show_popup("Fehler", "Ungültige Anzahl an Würfeln.")
                except ValueError:
                    self.show_popup("Fehler", "Bitte eine gültige Zahl eingeben.")
            heal_btn.bind(on_press=lambda x: heal_action(x, popup))
            apply_styles_to_widget(content)
            popup.open()
