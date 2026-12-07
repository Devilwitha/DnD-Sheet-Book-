"""Datenübertragung: QR-Code verbinden, Kampagnen und Kartenbibliothek auf einmal senden."""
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
    with pytest.raises(ValueError, match='Datenübertragung'):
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
    assert transfer_bundle.summary(results).startswith(
        'Empfangen und gespeichert: 1 Kampagne („Schattenwald“), 1 Atlas in der Kartenbibliothek.')
    assert '„Kampagnen & Spielabende“' in transfer_bundle.summary(results)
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


def test_received_files_get_readable_local_names(tmp_path):
    """Empfangene Karten, Gegnerlisten und Sitzungen erscheinen in den Ladelisten mit lesbarem Namen."""
    from datetime import datetime
    when = datetime(2026, 12, 7, 14, 3)
    def stem(kind, obj):
        return transfer_bundle.readable_stem(ft.Payload(kind, json.dumps(obj).encode('utf-8')), now=when)
    assert stem('sessions', {'online_players': [{'name': 'Kira'}],
                             'offline_players': [{'name': 'Lyra'}, {'name': 'Bo'}, {'name': 'Ed'}]}) == \
        'Empfangene Sitzung 2026-12-07 14-03 (Kira, Lyra, Bo …)'
    assert stem('sessions', {}) == 'Empfangene Sitzung 2026-12-07 14-03'
    assert stem('enemies', [{'name': 'Goblin'}, {'name': 'Ork'}]) == 'Gegnerliste Goblin, Ork'
    assert stem('enemies', []) == 'Empfangene Gegnerliste 2026-12-07 14-03'
    assert stem('maps', {'editor_title': 'Die Mühle'}) == 'Die Mühle (empfangen)'
    assert stem('maps', {}) == 'Empfangene Karte 2026-12-07 14-03'
    assert stem('characters', {'name': 'Kira'}) is None  # Liste zeigt ohnehin den Charakternamen
    # Gefährliche Zeichen aus dem Inhalt werden nie Teil eines Pfads.
    backslash = chr(92)
    evil = stem('maps', {'editor_title': '..' + backslash + '..//con:<x>|?*' + chr(1) + '...'})
    assert '/' not in evil and backslash not in evil and '..' not in evil and ':' not in evil
    storage.safe_save_path(tmp_path, evil + '.json')
    # Gleicher Name zweimal: zweite Datei bekommt „(2)“, nichts wird überschrieben.
    payload = ft.Payload('enemies', b'[{"name":"Goblin"}]')
    first = ft.publish_batch([payload, payload], lambda kind: tmp_path, storage, name_for=transfer_bundle.readable_stem)
    assert [p.name for p in first] == ['Gegnerliste Goblin.enemies', 'Gegnerliste Goblin (2).enemies']
    # Ohne verwertbaren Namen bleibt es beim zufälligen Namen.
    [plain] = ft.publish_batch([payload], lambda kind: tmp_path, storage)
    assert len(plain.stem) == 32


def _caster():
    from utils.data_manager import initialize_data
    initialize_data()
    from core.character import Character
    hero = Character('Lyra', 'Elf', 'Barde')
    hero.initialize_character()
    hero.spells = {0: ['Taschenspielerei'], 1: ['Heilendes Wort', 'Donnerwoge']}
    return hero


def test_spellcasters_transfer_in_characters_sessions_and_campaigns(data_dir):
    """Zauberstufen sind Zahlen-Schlüssel: Früher scheiterte die Prüfung vor dem Senden an jedem Zauberwirker."""
    data_dir('sender')
    from utils.campaign_store import CampaignStore
    from utils.formats import encode_session
    hero = _caster()
    path = storage.CharacterRepository().save(hero)
    raw = Path(path).read_bytes()
    canonical = storage.validate_transfer('characters', raw)
    session = json.dumps(encode_session({'online_players': [], 'offline_players': [hero.to_dict()]})).encode()
    storage.validate_transfer('sessions', session)
    store = CampaignStore()
    cid = store.create_campaign('Bardenweg')
    store.create_plan(cid, 'Abend 1', data={'offline_players': [hero.to_dict()]})
    storage.validate_transfer('campaigns', transfer_bundle.export_campaign(store, cid))

    data_dir('receiver')
    [created] = ft.publish_batch(ft.prepare_payloads([('characters', raw)], storage),
                                 storage.get_user_saves_dir, storage)
    loaded = storage.CharacterRepository().load(created.name)
    assert loaded.name == 'Lyra' and loaded.spells[1] == ['Heilendes Wort', 'Donnerwoge']
    assert loaded.to_dict() == hero.to_dict()
    assert b'"1":' in canonical  # gleiche JSON-Form wie auf dem Datenträger


def test_transfer_screen_names_characters_and_converts_old_format(data_dir):
    import shutil
    data_dir('sender')
    folder = Path(storage.get_user_saves_dir('characters'))
    shutil.copy(Path(__file__).resolve().parents[1] / 'utils' / 'data' / 'saves' / 'test.char', folder / 'test.char')
    storage.CharacterRepository().save(_caster())
    (folder / 'kaputt.char').write_text('{"format": "dnd-character"', encoding='utf-8')
    from ui.transfer_screen import TransferScreen, UnsendableEntry
    screen = TransferScreen(name='transfer_chars')
    screen.list_files_for_transfer('characters')
    labels = screen.files_for_transfer
    assert 'Lyra' in labels
    assert 'test (altes Format, wird beim Senden umgewandelt)' in labels
    assert 'kaputt.char (nicht lesbar)' in labels
    good = [label for label in labels if 'nicht lesbar' not in label]
    payloads = screen._snapshot('characters', good)
    with pytest.raises(UnsendableEntry, match='kaputt'):
        screen._snapshot('characters', labels)
    data_dir('receiver')
    created = ft.publish_batch(payloads, storage.get_user_saves_dir, storage)
    names = sorted(storage.CharacterRepository().load(p.name).name for p in created)
    assert names == ['Lyra', 'test']
    # Die Originaldatei im alten Format auf dem Sender bleibt unverändert.
    data_dir('sender')
    assert storage._legacy((folder / 'test.char').read_bytes())
