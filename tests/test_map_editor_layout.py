"""Hidden toolbars in the map editor must not swallow touches on other rows.

A BoxLayout shrunk to height 0 still lays out children with a fixed height;
they stick out over the row above, and disabled buttons eat every touch there.
Rows that collapse therefore have to be an EditorResponsiveBox (ignores touches
while hidden) or a ScrollView (only dispatches touches inside its own area).
"""
import re
from pathlib import Path

KV = Path(__file__).resolve().parent.parent / 'ui' / 'mapeditorscreen.kv'
SAFE = {'EditorResponsiveBox', 'ScrollView'}
WIDGET = re.compile(r'^(\s*)([A-Z]\w*):\s*$')
COLLAPSE = re.compile(r'^\s*height:.*(\b0 if\b|else 0\)*\s*$)')


def collapsing_containers(lines):
    found = []
    for i, line in enumerate(lines):
        match = WIDGET.match(line)
        if not match:
            continue
        indent = len(match.group(1))
        collapses = has_children = False
        for inner in lines[i + 1:]:
            if not inner.strip():
                continue
            depth = len(inner) - len(inner.lstrip())
            if depth <= indent:
                break
            if depth != indent + 4:
                continue
            if COLLAPSE.match(inner):
                collapses = True
            elif WIDGET.match(inner):
                has_children = True
        if collapses and has_children:
            found.append((i + 1, match.group(2)))
    return found


def test_collapsing_rows_do_not_catch_touches():
    lines = KV.read_text(encoding='utf-8').splitlines()
    containers = collapsing_containers(lines)
    assert containers, 'parser found no collapsing rows at all'
    unsafe = [(line, name) for line, name in containers if name not in SAFE]
    assert unsafe == [], f'hidden rows can block touches: {unsafe}'


def test_parser_spots_plain_box():
    sample = ['    BoxLayout:', '        height: 0 if root.simple_active else dp(44)',
              '        AtlasButton:', '            text: "x"']
    assert collapsing_containers(sample) == [(1, 'BoxLayout')]
