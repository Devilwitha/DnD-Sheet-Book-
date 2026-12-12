# Relay für Fehlerberichte

Die App sendet Fehlerberichte (Opt-in unter **Optionen › Fehlerberichte senden**) an diesen
kleinen Server. Er prüft das Format, fasst gleiche Fehler zusammen und legt ein GitHub-Issue
mit dem Label `crash-report` an. Eine geplante Claude-Aufgabe liest diese Issues, behebt den
Fehler und veröffentlicht eine neue Version.

Der Server läuft kostenlos als Cloudflare Worker. Den Zugangsschlüssel für GitHub kennt nur
der Server, nicht die App: Aus einer APK lässt sich jeder eingebaute Schlüssel auslesen.

## Einrichten (einmalig, etwa 10 Minuten, geht auch am Handy im Browser)

### 1. GitHub-Token anlegen

1. github.com › Profilbild › **Settings › Developer settings › Personal access tokens ›
   Fine-grained tokens › Generate new token**.
2. Name: `dnd-fehlerberichte`, Ablauf: 1 Jahr (Erinnerung im Kalender setzen).
3. **Repository access › Only select repositories** › `DnD-Sheet-Book-`.
4. **Permissions › Repository permissions › Issues: Read and write**. Sonst nichts.
5. **Generate token** und den Token kopieren (er wird nur einmal angezeigt).

### 2. Worker anlegen

1. dash.cloudflare.com, kostenloses Konto anlegen.
2. **Workers & Pages › Create › Create Worker**, Name `dnd-fehlerberichte`, **Deploy**.
3. **Edit code**: den Inhalt von `worker.js` (diese Datei im Repo) komplett einfügen, **Deploy**.
4. **Settings › Variables and Secrets › Add**:
   - Typ **Secret**, Name `GITHUB_TOKEN`, Wert: der Token aus Schritt 1.
   - Typ **Text**, Name `GITHUB_REPO`, Wert: `Devilwitha/DnD-Sheet-Book-`.
   - **Deploy**.
5. Die Adresse des Workers kopieren, z. B. `https://dnd-fehlerberichte.<name>.workers.dev`.

### 3. Adresse der App mitgeben

GitHub › Repo › **Settings › Secrets and variables › Actions › Variables › New repository
variable**: Name `CRASH_REPORT_URL`, Wert: die Worker-Adresse. Ab dem nächsten Build kennt die
App den Server (scripts/write_build_info.py schreibt sie in build_info.txt). Alternativ die
Adresse in `utils/crash_report.py` bei `REPORT_URL` eintragen.

### 4. In der App einschalten

**Optionen › Fehlerberichte senden**. Der Schalter ist ausgegraut, solange die App noch keine
Server-Adresse kennt.

## Testen

```sh
curl -X POST https://dnd-fehlerberichte.<name>.workers.dev \
  -H 'Content-Type: application/json' \
  -d '{"kind":"export","version":"0.0.0-test","build":"","platform":"linux","system":"Test","device":"Test","install":"0123456789abcdef","lines":["2026-12-12 08:00:00,000 ERROR relay_test class=TestError frames=test.py:1:probe"]}'
```

Antwort `{"ok":true,"issue":"https://github.com/…/issues/…"}`. Das Test-Issue danach schließen.

## Was angenommen wird

- Nur die Felder `kind`, `version`, `build`, `platform`, `system`, `device`, `install`, `lines`
  mit festen Mustern (siehe `FIELDS` in `worker.js` und `utils/crash_report.py`).
- Höchstens 60 Logzeilen im Format `Zeit STUFE ereignis schlüssel=wert …`. Werte ohne
  Leerzeichen, ohne `/`, `@` oder Backticks: Fehlertexte, Namen, Pfade oder Links passen nicht hinein.
- Höchstens 6 Berichte pro Absender und Stunde, höchstens 3 verschiedene Fehler pro Bericht.
  Ein schon offener Fehler (gleiche Signatur) bekommt einen Kommentar statt eines neuen Issues.
- Die Install-ID der App dient nur der Prüfung und erscheint nicht im Issue. IP-Adressen werden
  nicht gespeichert (nur als Hash für die Bremse, eine Stunde im Cache).

Die Issues sind im öffentlichen Repo öffentlich sichtbar.
