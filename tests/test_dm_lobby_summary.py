"""Regression (Meldung #49): Zusammenfassung in der DM-Lobby bei vorbereiteten Spielabenden."""
from types import SimpleNamespace
from unittest.mock import MagicMock


def _lobby(module, loaded=None, prepared=None):
    lobby = object.__new__(module.DMLobbyScreen)
    lobby._enter_gen = 1
    lobby.manager = SimpleNamespace(current='dm_lobby')
    lobby.name = 'dm_lobby'
    lobby.network_manager = SimpleNamespace(start_server=MagicMock(return_value=(True, '')),
                                            lock=__import__('threading').RLock(), clients={})
    lobby.player_widgets = {}
    lobby._show_join_info = MagicMock()
    lobby.ids = SimpleNamespace(session_name_input=SimpleNamespace(text='Abend'),
                                player_list=MagicMock(), lobby_title=SimpleNamespace(text=''),
                                summary_label=SimpleNamespace(text=''), endpoint_label=SimpleNamespace(text=''))
    lobby.app = SimpleNamespace(loaded_session_data=loaded, prepared_session_data=prepared)
    return lobby


def test_prepared_session_shows_recap_from_notes(monkeypatch):
    import ui.dm_lobby_screen as module
    monkeypatch.setattr(module.Clock, 'schedule_interval', MagicMock(), raising=False)
    lobby = _lobby(module, prepared={'notes': 'Rückblick des vorherigen Abends:\nDer Drache floh.',
                                     'type': 'prepared'})
    module.DMLobbyScreen._start_lobby(lobby, 1)
    assert 'Der Drache floh.' in lobby.ids.summary_label.text


def test_prepared_session_prefers_summary_and_loaded_empty_has_hint(monkeypatch):
    import ui.dm_lobby_screen as module
    monkeypatch.setattr(module.Clock, 'schedule_interval', MagicMock(), raising=False)
    lobby = _lobby(module, prepared={'summary': 'Zusammenfassung', 'notes': 'Notiz'})
    module.DMLobbyScreen._start_lobby(lobby, 1)
    assert lobby.ids.summary_label.text == 'Zusammenfassung'
    lobby = _lobby(module, loaded={'summary': '', 'notes': ''})
    module.DMLobbyScreen._start_lobby(lobby, 1)
    assert lobby.ids.summary_label.text == 'Keine Zusammenfassung für diese Sitzung gefunden.'
