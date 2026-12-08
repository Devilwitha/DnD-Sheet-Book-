from datetime import datetime

import pytest

from utils.campaign_store import CampaignStore
from ui.dm_start_dialog import (NEW_CAMPAIGN, NO_CAMPAIGN, campaign_choices, default_title,
                                plan_caption, session_caption)


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv('DND_DATA_DIR', str(tmp_path))
    return CampaignStore()


def test_open_plans_list_unstarted_evenings_of_all_campaigns(store):
    mine = store.create_campaign('Die Mine')
    other = store.ensure_campaign(NO_CAMPAIGN)
    with_map = store.create_plan(mine, 'Abend 1', 'Samstag', data={
        'enemies': [{'name': 'Goblin'}], 'map_data': {
            'rows': 2, 'cols': 2, 'tiles': {(0, 0): {'type': 'Floor', 'object': None, 'furniture': None}}}})
    plain = store.create_plan(other, 'Spontan')
    started = store.create_plan(mine, 'Schon gespielt')
    store.start_plan(started)
    plans = {p['id']: p for p in store.open_plans()}
    assert set(plans) == {with_map, plain}
    assert plans[with_map]['campaign'] == 'Die Mine' and plans[with_map]['has_map']
    assert plans[with_map]['enemies'] == 1 and plans[with_map]['scheduled'] == 'Samstag'
    assert not plans[plain]['has_map'] and plans[plain]['enemies'] == 0


def test_ensure_campaign_reuses_existing_names(store):
    cid = store.create_campaign('Eigene Welt')
    assert store.ensure_campaign('  Eigene Welt ') == cid
    assert store.ensure_campaign('Neu') != cid
    with pytest.raises(ValueError):
        store.ensure_campaign('   ')


def test_resumable_sessions_need_a_game_state_and_stay_open(store):
    open_sid = store.start_plan(store.create_plan(store.create_campaign('A'), 'Läuft noch'))
    ended_sid = store.start_plan(store.create_plan(store.ensure_campaign('A'), 'Vorbei'))
    store.finish(ended_sid)
    store.create('A', 'Ohne Spielstand')
    assert [s['id'] for s in store.resumable()] == [open_sid]


def test_campaign_choice_prefers_the_last_played_campaign():
    values, default = campaign_choices(['Die Mine', NO_CAMPAIGN, 'Eigene Welt'], 'Eigene Welt')
    assert values == [NO_CAMPAIGN, 'Die Mine', 'Eigene Welt', NEW_CAMPAIGN]
    assert default == 'Eigene Welt'
    assert campaign_choices([], None) == ([NO_CAMPAIGN, NEW_CAMPAIGN], NO_CAMPAIGN)
    assert campaign_choices(['Die Mine'], 'Gelöscht')[1] == NO_CAMPAIGN


def test_start_list_captions():
    assert default_title(datetime(2026, 12, 8)) == 'Spielabend 08.12.2026'
    assert plan_caption({'title': 'Abend 1', 'campaign': 'Die Mine', 'scheduled': 'Samstag',
                         'has_map': True, 'enemies': 3}) == 'Abend 1\nDie Mine · Samstag · mit Karte · 3 Gegner'
    assert plan_caption({'title': 'Spontan', 'campaign': NO_CAMPAIGN}) == 'Spontan\nOhne Kampagne'
    assert session_caption({'title': 'DM Spiel', 'campaign': NO_CAMPAIGN,
                            'updated': '2026-12-08T11:54:02+01:00'}) == 'DM Spiel\nOhne Kampagne · zuletzt 08.12.2026, 11:54'
