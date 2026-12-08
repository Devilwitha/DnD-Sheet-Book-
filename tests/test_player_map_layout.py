import re
from pathlib import Path


def test_portrait_action_panel_counts_every_row_so_it_cannot_cover_the_map():
    kv = Path(__file__).resolve().parent.parent.joinpath('ui', 'playermapscreen.kv').read_text(encoding='utf-8')
    formula = re.search(r'height: (my_figure_card\.height[^\n]*)', kv).group(1)
    for row in ('my_figure_card', 'action_hint', 'action_grid', 'bottom_row'):
        assert f'{row}.height' in formula
    assert 'self.spacing * 4' in formula
    # "Zug beenden" und "Charakterbogen" teilen sich eine Zeile.
    bottom = kv[kv.index('id: bottom_row'):]
    assert 'id: end_turn_button' in bottom and 'id: back_button' in bottom
