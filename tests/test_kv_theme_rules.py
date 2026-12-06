"""Design-Regeln in ui/commoncontrols.kv dürfen nur Eigenschaften benutzen, die das Kivy-Widget hat.

Ein Tippfehler dort (z. B. self.min am ProgressBar) lässt die App beim ersten Erzeugen des Widgets
abstürzen: In 0.11 stürzte so das In-App-Update beim Tippen auf „Installieren“ ab.
"""
import re
from pathlib import Path

KV = Path(__file__).resolve().parents[1] / 'ui' / 'commoncontrols.kv'
WIDGET = {'x', 'y', 'pos', 'size', 'width', 'height', 'center', 'center_x', 'center_y', 'right', 'top',
          'opacity', 'disabled', 'parent', 'children', 'canvas', 'ids', 'size_hint', 'size_hint_x',
          'size_hint_y'}
# Eigenschaften der Kivy-2.3-Widgets, die commoncontrols.kv neu zeichnet (Regeln mit <-Name>)
OWN = {
    'ProgressBar': {'value', 'max', 'value_normalized'},
    'Switch': {'active', 'active_norm_pos', 'touch_control', 'touch_distance'},
    'CheckBox': {'active', 'group', 'allow_no_selection', 'state', 'color'},
}


def _rule(name):
    text = KV.read_text(encoding='utf-8')
    match = re.search(rf'^<-{name}>:\n(.*?)(?=^\S)', text, re.S | re.M)
    assert match, f'Regel <-{name}> fehlt'
    return match.group(1)


def test_progressbar_rule_uses_existing_properties():
    used = set(re.findall(r'self\.(\w+)', _rule('ProgressBar')))
    assert used <= WIDGET | OWN['ProgressBar'], used - WIDGET - OWN['ProgressBar']


def test_switch_and_checkbox_rules_use_existing_properties():
    for name in ('Switch', 'CheckBox'):
        used = set(re.findall(r'self\.(\w+)', _rule(name)))
        assert used <= WIDGET | OWN[name], (name, used - WIDGET - OWN[name])
