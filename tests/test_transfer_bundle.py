"""SaveData-Übertragung: QR-Code verbinden, Kampagnen und Kartenbibliothek auf einmal senden."""
import json
import socket
import threading
from pathlib import Path

import pytest

from core import file_transfer as ft
from utils import storage, transfer_bundle
from utils.join_qr import (make_join_payload, make_transfer_payload, parse_join_candidates,
                           parse_transfer_payload)
from utils.map_document import Atlas, new_map

CODE = '0123456789ABCDEF'


# ---- QR-Code ------------------------------------------------------------
def test_transfer_qr_roundtrip_keeps_only_local_addresses():
    text = make_transfer_payload(['192.168.1.20', '8.8.8.8', '10.0.0.5', '192.168.1.20'], 65432, '0123-4567-89ab-cdef')
    assert parse_transfer_payload(text) == (['192.168.1.20', '10.0.0.5'], 65432, CODE)
    assert json.loads(text)['app'] == 'dnd-transfer'


def test_transfer_qr_rejects_bad_input_and_mixups():
    with pytest.raises(ValueError):
        make_transfer_payload(['8.8.8.8'], 65432, CODE)  # keine lokale Adresse
    for bad in ('', 'x' * 2000, '[]', '{"app":"dnd-transfer"}', 'https://example.org',
                '{"app":"dnd-transfer","v":1,"hosts":["8.8.8.8"],"port":1,"code":"0123456789ABCDEF"}',
                '{"app":"dnd-transfer","v":1,"hosts":["10.0.0.1"],"port":70000,"code":"0123456789ABCDEF"}',
                '{"app":"dnd-transfer","v":1,"hosts":["10.0.0.1"],"port":1,"code":"123"}',
                '{"app":"dnd-transfer","app":"dnd-transfer","v":1,"hosts":["10.0.0.1"],"port":1,"code":"0123456789ABCDEF"}'):
        with pytest.raises(ValueError):
            parse_transfer_payload(bad)
    # Beitritts-QR in der Übertragung und umgekehrt: verständliche Hinweise statt Verbindungsversuch.
    join = make_join_payload('192.168.1.20', 5000, CODE, addresses=['192.168.1.20'])
    with pytest.raises(ValueError, match='Spielsitzung'):
        parse_transfer_payload(join)
    with pytest.raises(ValueError, match='SaveData'):
        parse_join_candidates(make_transfer_payload(['192.168.1.20'], 65432, CODE))


# ---- Pakete -------------------------------------------------------------
@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    def use(name):
        path = tmp_path / name
        monkeypatch.setenv('DND_DATA_DIR', str(path))
        return path
    return use


def _atlas(name):
    atlas = Atlas(new_map(6, 8, 'world'), name=name, level='world')
    atlas.add_child('Keller', 2, 2)
    return atlas


def _sender_library():
    from utils.campaign_store import CampaignStore
    store = CampaignStore()
    cid = store.create_campaign('Schattenwald', 'Düstere Kampagne')
    store.create_plan(cid, 'Abend 1', 'Freitag', data={'notes': 'Geheimtür', 'quests': 'Amulett'})
    started = store.create_plan(cid, 'Schon gespielt')
    store.start_plan(started)
    folder = transfer_bundle.library_folder()
    world = _atlas('Schattenwald – Welt')
    storage.atomic_write_json(folder / (world.id + '.json'), world.encode())
    store.set_world_atlas(cid, world.id)
    extra = _atlas('Zwergenmine')
    storage.atomic_write_json(folder / (extra.id + '.json'), extra.encode())
    return store, cid, world, extra


def _send(payloads):
    """Echte Übertragung über ein Socket-Paar; der Empfänger speichert über import_payloads."""
    a, b = socket.socketpair()
    errors = []
    def sender():
        try:
            ft.send_payloads(a, payloads, CODE)
        except Exception as exc:  # pragma: no cover - nur zur Diagnose
            errors.append(exc)
        finally:
            a.close()
    thread = threading.Thread(target=sender)
    thread.start()
    folder_for = lambda kind: storage.get_user_saves_dir(kind)
    try:
        return ft.receive_and_store(b, CODE, folder_for, publish=lambda p: transfer_bundle.import_payloads(
            p, folder_for, storage))
    finally:
        b.close()
        thread.join(5)
        assert not errors


def test_campaign_and_library_transfer_end_to_end(data_dir):
    data_dir('sender')
    store, cid, world, extra = _sender_library()
    entries = transfer_bundle.library_atlases()
    assert [e['title'] for e in entries] == ['Schattenwald – Welt', 'Zwergenmine']
    campaign = json.loads(transfer_bundle.export_campaign(store, cid))
    assert [p['title'] for p in campaign['plans']] == ['Abend 1']  # gestartete Abende bleiben
    payloads = ft.prepare_payloads([('campaigns', transfer_bundle.export_campaign(store, cid)),
                                    ('atlases', transfer_bundle.export_atlas(entries[1]['path']))], storage)

    data_dir('receiver')
    from utils.campaign_store import CampaignStore
    results = _send(payloads)
    assert transfer_bundle.summary(results) == (
        'Empfangen und gespeichert: 1 Kampagne („Schattenwald“), 1 Atlas in der Kartenbibliothek.')
    received = CampaignStore()
    [row] = received.campaign_list()
    assert row['name'] == 'Schattenwald' and row['description'] == 'Düstere Kampagne'
    [plan] = received.plans(row['id'])
    data = received.plan(plan['id'])['data']
    assert plan['title'] == 'Abend 1' and plan['scheduled'] == 'Freitag'
    assert data['notes'] == 'Geheimtür' and data['quests'] == 'Amulett'
    # Weltkarte mit Unterkarte, neue IDs, sofort in der Kartenbibliothek
    aid = received.world_atlas(row['id'])
    assert aid and aid not in (world.id, extra.id)
    library = {e['title']: e for e in transfer_bundle.library_atlases()}
    assert set(library) == {'Schattenwald – Welt', 'Zwergenmine'}
    assert library['Schattenwald – Welt']['id'] == aid
    assert library['Zwergenmine']['id'] != extra.id
    assert '2 Karte(n)' in library['Zwergenmine']['detail']

    # Nochmals empfangen: nichts wird überschrieben, die Kampagne bekommt einen freien Namen.
    _send(payloads)
    names = sorted(r['name'] for r in received.campaign_list())
    assert names == ['Schattenwald', 'Schattenwald (2)']
    assert len(transfer_bundle.library_atlases()) == 4


def test_import_failure_leaves_nothing_behind(data_dir):
    data_dir('sender')
    store, cid, _world, _extra = _sender_library()
    payloads = ft.prepare_payloads([('campaigns', transfer_bundle.export_campaign(store, cid))], storage)
    data_dir('receiver')
    from utils.campaign_store import CampaignStore

    class Broken(CampaignStore):
        def import_campaigns(self, items):
            raise OSError('Datenträger voll')

    with pytest.raises(OSError):
        transfer_bundle.import_payloads(payloads, storage.get_user_saves_dir, storage, store=Broken())
    assert transfer_bundle.library_atlases() == []
    assert CampaignStore().campaign_list() == []


def test_bundle_validation_rejects_bad_campaigns(data_dir):
    data_dir('sender')
    store, cid, _world, _extra = _sender_library()
    good = json.loads(transfer_bundle.export_campaign(store, cid))
    variants = [dict(good, format='x'), dict(good, version=2), dict(good, name='  '),
                dict(good, extra=1), dict(good, plans=[{'title': 'A'}]),
                dict(good, plans=[{'title': 'A', 'scheduled': '', 'data': {}}] * 51),
                dict(good, world={'format': 'dnd-atlas'})]
    for bad in variants:
        with pytest.raises(Exception):
            storage.validate_transfer('campaigns', json.dumps(bad).encode('utf-8'))
    with pytest.raises(ValueError):
        storage.validate_transfer('atlases', b'{"format":"dnd-atlas"}')
    assert json.loads(storage.validate_transfer('campaigns', json.dumps(good).encode()))['name'] == 'Schattenwald'


def test_transfer_screen_bundle_sends_world_only_once(data_dir):
    data_dir('sender')
    store, cid, world, extra = _sender_library()
    from ui.transfer_screen import TransferScreen
    screen = TransferScreen(name='transfer_test')
    screen.list_files_for_transfer('bundle')
    labels = screen.files_for_transfer
    assert labels[0] == 'Kampagne: Schattenwald'
    assert any(label.startswith('Karte: Zwergenmine') for label in labels)
    payloads = screen._snapshot('bundle', list(labels))  # „Alle auswählen“
    kinds = sorted(p.kind for p in payloads)
    assert kinds == ['atlases', 'campaigns']  # Weltkarte steckt in der Kampagne, nicht doppelt
    atlas = json.loads([p for p in payloads if p.kind == 'atlases'][0].data)
    assert atlas['id'] == extra.id


def test_limits_cover_full_library():
    assert ft.MAX_FILES >= 64 and ft.MAX_FILE >= 16 * 1024 * 1024
    assert set(transfer_bundle.BUNDLE_KINDS) <= set(ft.KINDS)
    assert 'SaveData' not in ft.friendly_message(ft.ConnectFailed('x'))
    assert 'erreichbar' in ft.friendly_message(ft.ConnectFailed('x'))


def test_connect_any_tries_next_address(tmp_path):
    """Die erste QR-Adresse ist nicht erreichbar, die zweite antwortet: Übertragung über die zweite."""
    import unittest.mock as mock
    srv = socket.socket()
    srv.bind(('127.0.0.1', 0))
    srv.listen(1)
    port = srv.getsockname()[1]
    payloads = [ft.Payload('enemies', b'[]')]

    def serve():
        conn, _ = srv.accept()
        with conn:
            ft.send_payloads(conn, payloads, CODE)
    thread = threading.Thread(target=serve)
    thread.start()
    real = socket.create_connection
    def fake(address, timeout=None):
        if address[0] == '10.255.255.1':
            raise OSError('unreachable')
        return real(address, timeout=timeout)
    tried, seen = [], []
    try:
        with mock.patch('core.file_transfer.socket.create_connection', fake):
            result = ft.connect_any(['10.255.255.1', '127.0.0.1'], port, CODE, lambda k: tmp_path,
                                    publish=lambda p: seen.extend(p) or ['ok'], on_try=tried.append)
    finally:
        thread.join(5)
        srv.close()
    assert tried == ['10.255.255.1', '127.0.0.1'] and result == ['ok']
    assert [p.data for p in seen] == [b'[]']
    with mock.patch('core.file_transfer.socket.create_connection', side_effect=OSError('x')):
        with pytest.raises(ft.ConnectFailed):
            ft.connect_any(['10.255.255.1'], 1, CODE, lambda k: tmp_path)


def test_android_scanner_accepts_transfer_qr():
    """Der Kamerascanner reicht Beitritts- und Übertragungs-QR-Codes an Python weiter."""
    java = (Path(__file__).resolve().parents[1] / 'android_src' / 'ch' / 'bollisoft' / 'dndlocal'
            / 'scan' / 'QrScanActivity.java').read_text(encoding='utf-8')
    assert '\\"dnd-local\\"' in java and '\\"dnd-transfer\\"' in java
    assert '"→"' not in java
