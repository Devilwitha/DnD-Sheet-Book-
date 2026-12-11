"""Beispielkarten und Beispielkampagnen (utils/sample_content.py, utils/sample_campaigns.py)."""
import json
import os

import pytest

from core import encounter
from utils import sample_campaigns, sample_content
from utils.formats import decode_map, decode_session, encode_map
from utils.map_document import Atlas
from utils.map_templates import item_blocks

ENEMIES = os.path.join(os.path.dirname(__file__), '..', 'utils', 'data', 'json_data', 'enemies.json')


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv('DND_DATA_DIR', str(tmp_path))
    from utils.campaign_store import CampaignStore
    return CampaignStore()


def stats():
    with open(ENEMIES, encoding='utf-8') as handle:
        return json.load(handle)


def reachable(tiles, starts):
    def passable(pos):
        tile = tiles.get(pos)
        if not tile or tile['type'] == 'Wall':
            return False
        furniture = tile.get('furniture')
        return tile['type'] == 'Door' or not (furniture and item_blocks(furniture['type']))
    seen, stack = set(starts), list(starts)
    while stack:
        r, c = stack.pop()
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                nxt = (r + dr, c + dc)
                if nxt not in seen and passable(nxt):
                    seen.add(nxt)
                    stack.append(nxt)
    return seen, [pos for pos in tiles if passable(pos)]


@pytest.mark.parametrize('spec', sample_content.SAMPLE_MAPS, ids=lambda s: s['key'])
def test_every_sample_map_is_well_formed(spec):
    rows = spec['rows']
    assert len({len(row) for row in rows}) == 1 and len(rows) <= 40 and len(rows[0]) <= 40
    legend = sample_content.legend_for(spec)
    assert {ch for row in rows for ch in row} <= set(legend)
    data = sample_content.build_map(spec['key'])
    tiles = data['tiles']
    for (r, c), tile in tiles.items():
        if tile['type'] == 'Door':  # Türen sitzen in einer Wand
            walls = [tiles.get(p, {'type': 'Wall'})['type'] == 'Wall'
                     for p in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1))]
            assert (walls[0] and walls[1]) or (walls[2] and walls[3]), (spec['key'], r, c)
    starts = [pos for pos, tile in tiles.items() if (tile['furniture'] or {}).get('type') == 'start']
    assert len(starts) >= 4
    seen, open_cells = reachable(tiles, starts)
    assert set(open_cells) <= seen, spec['key']  # jedes begehbare Feld ist vom Start aus erreichbar
    known = stats()
    assert all(name.split('#')[0].strip() in known for name in data['enemies'])
    assert sorted(data['enemies']) == sorted(t['object'] for t in tiles.values() if t['object'])


def test_sample_maps_survive_saving_and_the_library():
    for spec in sample_content.SAMPLE_MAPS:
        data = sample_content.build_map(spec['key'])
        again = decode_map(json.loads(json.dumps(encode_map(data))))
        assert again['tiles'] == data['tiles'], spec['key']
        atlas = Atlas.decode(json.loads(json.dumps(sample_content.sample_atlas(spec['key']).encode())))
        root = atlas.maps[atlas.root_id]
        assert root['name'] == spec['name'] and root['level'] == 'interior'
        assert root['map']['rows'] == len(spec['rows'])
    tiles = sample_content.build_map('gruft')['tiles']
    assert tiles[(7, 4)]['secret'] is True and tiles[(17, 26)]['locked'] is True
    assert tiles[(2, 9)]['furniture'] == {'type': 'trap', 'is_mimic': False, 'trap': 'darts'}
    assert tiles[(6, 2)]['furniture']['contents']['items'][0]['name'] == 'Heiltrank'
    assert tiles[(0, 0)]['style'] == 'stein' and tiles[(1, 1)]['furniture']['type'] == 'stairs'
    camp = sample_content.build_map('banditenlager')['tiles']
    assert camp[(0, 9)]['style'] == 'wasser' and camp[(0, 10)]['style'] == 'tiefwasser'
    assert camp[(2, 16)]['style'] == 'palisade'


def test_campaign_evenings_fit_the_party_level():
    for campaign in sample_campaigns.SAMPLE_CAMPAIGNS:
        low, high = campaign['levels']
        plans = campaign['plans']
        assert 3 <= len(plans) <= 5 and campaign['description']
        known = stats()
        for index, plan in enumerate(plans):
            assert plan['map'] in sample_content.MAP_BY_KEY
            for key in ('notes', 'quests', 'npcs', 'next_steps'):
                assert plan[key].strip(), (plan['title'], key)
            level = low + round(index * (high - low) / max(1, len(plans) - 1))
            xps = [known[name.split('#')[0].strip()]['xp'] for name in sample_content.build_map(plan['map'])['enemies']]
            rating = encounter.difficulty([level] * 4, xps)['rating']
            assert rating in ('medium', 'hard'), (plan['title'], level, rating)


def test_adding_a_sample_campaign_creates_ready_evenings(store):
    cid, name = sample_campaigns.install(store, 'eichenfurt')
    assert name == 'Die Schatten von Eichenfurt'
    assert store.campaign(cid)['description'].startswith('Im Holzfällerdorf')
    plans = store.plans(cid)
    assert [p['title'] for p in plans] == [p['title'] for p in sample_campaigns.CAMPAIGN_BY_KEY['eichenfurt']['plans']]
    first = store.plan(plans[0]['id'])['data']
    assert first['type'] == 'prepared' and first['enemies'] == []
    assert 'Bandit #1' in first['map_data']['enemies'] and first['map_data']['tiles'][(6, 8)]['object'] == 'Bandit #1'
    assert 'Wichtige Personen:' in first['notes'] and first['quests'].startswith('• Die Bande')
    decode_session(first)
    _cid2, second = sample_campaigns.install(store, 'eichenfurt')
    assert second == 'Die Schatten von Eichenfurt (2)'
    opened = store.open_plans()
    assert len(opened) == 8 and all(item['has_map'] for item in opened)
    for key in sample_campaigns.CAMPAIGN_BY_KEY:
        if key != 'eichenfurt':
            sample_campaigns.install(store, key)
    assert len(store.campaign_list()) == 4
