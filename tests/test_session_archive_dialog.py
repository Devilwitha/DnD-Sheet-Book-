from ui.session_archive_dialog import CHUNK_LINES, journal_time, nice_time, text_chunks


def test_archive_shows_readable_dates():
    assert nice_time('2026-12-08T11:54:02+01:00') == '08.12.2026, 11:54'
    assert nice_time('2026-12-08T11:54:02+01:00', with_time=False) == '08.12.2026'
    assert nice_time('irgendwann') == 'irgendwann'
    assert nice_time(None) == ''


def test_journal_times_stay_readable_and_keep_the_time_zone():
    assert journal_time('2026-12-08T16:28:55+01:00') == '08.12.2026, 16:28:55 (UTC+01:00)'
    assert journal_time('2026-07-01T08:05:00-05:30') == '01.07.2026, 08:05:00 (UTC-05:30)'
    assert journal_time('2026-07-01T08:05:00') == '01.07.2026, 08:05:00'
    assert journal_time('alt') == 'alt'


def test_long_notes_are_split_into_small_labels():
    text = 'Erster Absatz\nzweite Zeile\n\n\n' + '\n'.join(f'Zeile {i}' for i in range(100))
    chunks = list(text_chunks(text))
    assert chunks[0] == 'Erster Absatz\nzweite Zeile'
    assert all(len(chunk.split('\n')) <= CHUNK_LINES for chunk in chunks)
    assert '\n'.join(chunks[1:]).split('\n') == [f'Zeile {i}' for i in range(100)]
    assert list(text_chunks('')) == [] and list(text_chunks(None)) == []
