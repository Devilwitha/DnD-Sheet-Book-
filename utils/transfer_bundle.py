"""Kampagnen und Atlanten der Kartenbibliothek als geprüfte Übertragungspakete (ohne Kivy).

Eine Kampagne wird mit Beschreibung, den noch nicht gestarteten Spielabenden und ihrer Weltkarte
(samt Unterkarten) übertragen. Das Protokoll gespielter Abende bleibt auf dem Gerät.
Empfangene Atlanten bekommen neue IDs, damit nichts Vorhandenes überschrieben wird.
"""
import json
import os
import re
from pathlib import Path

FORMAT = 'dnd-campaign'
MAX_PLANS = 50
BUNDLE_KINDS = ('atlases', 'campaigns')
_KEYS = {'format', 'version', 'name', 'description', 'plans', 'world'}
_PLAN_KEYS = {'title', 'scheduled', 'data'}
_ATLAS_FILE = re.compile(r'[a-f0-9]{32}\.json')


def _dumps(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(',', ':')).encode('utf-8')


def _text(value, limit, label, required=False):
    if (not isinstance(value, str) or len(value) > limit or '\x00' in value
            or (required and not value.strip())):
        raise ValueError(f'{label} ist ungültig.')
    return value.strip() if required else value


def library_folder():
    from utils.paths import get_user_saves_dir
    return Path(get_user_saves_dir('map_library'))


# ---- Prüfung (Sender und Empfänger) -------------------------------------
def validate_atlas(obj):
    from utils.map_document import Atlas
    return Atlas.decode(obj).encode()


def validate_campaign(obj):
    from utils.formats import decode_session, encode_session
    if not isinstance(obj, dict) or set(obj) != _KEYS:
        raise ValueError('Kampagne: ungültige oder fehlende Felder')
    if obj['format'] != FORMAT or type(obj['version']) is not int or obj['version'] != 1:
        raise ValueError('Kampagne: unbekanntes Format')
    plans = obj['plans']
    if not isinstance(plans, list) or len(plans) > MAX_PLANS:
        raise ValueError(f'Kampagne: höchstens {MAX_PLANS} vorbereitete Spielabende')
    clean = []
    for plan in plans:
        if not isinstance(plan, dict) or set(plan) != _PLAN_KEYS:
            raise ValueError('Spielabend: ungültige oder fehlende Felder')
        clean.append({'title': _text(plan['title'], 200, 'Titel des Spielabends', True),
                      'scheduled': _text(plan['scheduled'], 80, 'Termin'),
                      'data': encode_session(decode_session(plan['data']))})
    world = obj['world']
    return {'format': FORMAT, 'version': 1,
            'name': _text(obj['name'], 200, 'Kampagnenname', True),
            'description': _text(obj['description'], 65536, 'Beschreibung'),
            'plans': clean, 'world': None if world is None else validate_atlas(world)}


# ---- Senden -------------------------------------------------------------
def library_atlases(folder=None):
    """Lesbare Atlanten der Kartenbibliothek: [{'id', 'title', 'detail', 'path'}], nach Titel."""
    from utils.map_document import LEVEL_LABELS, read_atlas
    from utils.storage import safe_save_path
    folder = Path(folder or library_folder())
    out = []
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return out
    for name in names:
        if not name.endswith('.json'):
            continue
        try:
            path = safe_save_path(folder, name)
            if not path.is_file():
                continue
            atlas = read_atlas(path)
        except (OSError, ValueError):
            continue
        root = atlas.maps[atlas.root_id]
        out.append({'id': atlas.id, 'title': root['name'], 'path': path,
                    'detail': f"{LEVEL_LABELS[root['level']]} · {len(atlas.maps)} Karte(n)"})
    out.sort(key=lambda entry: entry['title'].casefold())
    return out


def export_atlas(path):
    from utils.map_document import read_atlas
    return _dumps(read_atlas(path).encode())


def campaign_world_id(store, cid, folder=None):
    """ID der Weltkarte, wenn ihr Atlas in der Kartenbibliothek liegt, sonst None."""
    aid = store.world_atlas(cid)
    if not aid or not _ATLAS_FILE.fullmatch(aid + '.json'):
        return None
    return aid if (Path(folder or library_folder()) / (aid + '.json')).is_file() else None


def export_campaign(store, cid, folder=None):
    from utils.map_document import read_atlas
    from utils.storage import safe_save_path
    campaign = store.campaign(cid)
    plans = [{'title': plan['title'], 'scheduled': plan['scheduled'], 'data': json.loads(plan['data'])}
             for plan in store.plans(cid) if not plan['session_id']]
    if len(plans) > MAX_PLANS:
        raise ValueError(f'„{campaign["name"]}“ hat mehr als {MAX_PLANS} vorbereitete Spielabende.')
    world = None
    aid = campaign_world_id(store, cid, folder)
    if aid:
        world = read_atlas(safe_save_path(Path(folder or library_folder()), aid + '.json')).encode()
    return _dumps({'format': FORMAT, 'version': 1, 'name': campaign['name'],
                   'description': campaign['description'] or '', 'plans': plans, 'world': world})


# ---- Empfangen ----------------------------------------------------------
def _write_atlas(obj, folder, st):
    """Unabhängige Kopie mit neuen IDs exklusiv anlegen; gibt den Pfad zurück."""
    from utils.map_document import Atlas
    atlas = Atlas.decode(obj).duplicate(strip_party=False)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (atlas.id + '.json')
    with open(path, 'xb'):
        pass
    try:
        st.atomic_write_bytes(path, _dumps(atlas.encode()))
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return path


def import_payloads(payloads, folder_for, storage=None, store=None, library=None):
    """Speichert fertig geprüfte Pakete. Liefert [(art, name_oder_pfad)].

    Bei einem Fehler werden alle hier angelegten Dateien wieder entfernt; Kampagnen entstehen
    zuletzt in einer einzigen Datenbank-Transaktion.
    """
    from core import file_transfer as ft
    if storage is None:
        from utils import storage
    library = Path(library or library_folder())
    files = [p for p in payloads if p.kind not in BUNDLE_KINDS]
    created = ft.publish_batch(files, folder_for, storage) if files else []
    results = [(p.kind, path) for p, path in zip(files, created)]
    try:
        campaigns = []
        for p in payloads:
            if p.kind == 'atlases':
                path = _write_atlas(json.loads(p.data), library, storage)
                created.append(path)
                results.append(('atlases', path))
            elif p.kind == 'campaigns':
                data = json.loads(p.data)
                atlas_id = None
                if data['world'] is not None:
                    path = _write_atlas(data['world'], library, storage)
                    created.append(path)
                    atlas_id = path.stem
                campaigns.append((data, atlas_id))
        if campaigns:
            if store is None:
                from utils.campaign_store import CampaignStore
                store = CampaignStore()
            results.extend(('campaigns', name) for _cid, name in store.import_campaigns(campaigns))
    except BaseException:
        for path in reversed(created):
            try:
                Path(path).unlink()
            except OSError:
                pass
        raise
    return results


_LABELS = {'campaigns': ('Kampagne', 'Kampagnen'), 'atlases': ('Atlas', 'Atlanten'),
           'characters': ('Charakter', 'Charaktere'), 'maps': ('Karte', 'Karten'),
           'enemies': ('Gegnerliste', 'Gegnerlisten'), 'sessions': ('Sitzung', 'Sitzungen')}


def summary(results):
    """Kurzer deutscher Text, was empfangen wurde."""
    parts = []
    for kind, (one, many) in _LABELS.items():
        items = [ref for k, ref in results if k == kind]
        if not items:
            continue
        text = f'{len(items)} {one if len(items) == 1 else many}'
        if kind == 'campaigns':
            text += ' (' + ', '.join(f'„{name}“' for name in items[:3]) + (' …' if len(items) > 3 else '') + ')'
        if kind == 'atlases':
            text += ' in der Kartenbibliothek'
        parts.append(text)
    return ('Empfangen und gespeichert: ' + ', '.join(parts) + '.') if parts else 'Nichts empfangen.'
