# Relay für Fehlerberichte

Die App sendet Fehlerberichte (Opt-in unter **Optionen › Fehlerberichte senden**) an diesen
kleinen Server. Er prüft das Format, fasst gleiche Fehler zusammen und legt ein GitHub-Issue
mit dem Label `crash-report` an. Eine geplante Claude-Aufgabe liest diese Issues, behebt den
Fehler und veröffentlicht eine neue Version.

Den Zugangsschlüssel für GitHub kennt nur der Server, nicht die App: Aus einer APK lässt sich
jeder eingebaute Schlüssel auslesen. Es gibt zwei gleichwertige Varianten mit denselben Regeln:

- **Eigener Windows-Server mit IIS** (`relay.py`, `install.ps1`), so läuft es auf bollisoft.ch.
- **Cloudflare Worker** (`worker.js`), kostenlos und ohne eigenen Server.

## Variante A: eigener Windows-Server mit IIS

Voraussetzungen: Python 3.10 oder neuer, IIS mit URL Rewrite und Application Request Routing
(Proxy eingeschaltet) und eine Website mit HTTPS-Zertifikat.

1. GitHub-Token anlegen wie unten in Schritt 1 beschrieben.
2. Als Administrator im Repo-Ordner ausführen (Pfad zur web.config der Website anpassen):

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File server\crash-relay\install.ps1 `
       -WebConfig C:\Users\Administrator\Documents\web\web.config
   ```

   Das Skript kopiert `relay.py` nach `C:\ProgramData\DnDFehlerberichte` (nur SYSTEM und
   Administratoren haben Zugriff), legt die geplante Aufgabe „DnD Fehlerberichte“ an (SYSTEM,
   startet beim Hochfahren und prüft alle 5 Minuten, ob das Relay läuft) und fügt in die web.config
   die Regel `DndFehlerberichteProxy` ein: `/dnd-fehlerberichte` → `http://127.0.0.1:8796`. Vorher
   legt es eine Sicherung `web.config.vor-dnd-fehlerberichte-<Zeit>.bak` an.
3. Den Token in `C:\ProgramData\DnDFehlerberichte\github_token.txt` speichern (nur der Token,
   eine Zeile) und die Aufgabe neu starten:
   `Stop-ScheduledTask 'DnD Fehlerberichte'; Start-ScheduledTask 'DnD Fehlerberichte'`.
4. Prüfen: `https://www.bollisoft.ch/dnd-fehlerberichte` im Browser zeigt
   `{"ok": true, "service": "dnd-fehlerberichte", "ready": true}`.

Wichtig ist die genaue Adresse mit `www` und `https`: Eine Weiterleitung (etwa von `bollisoft.ch`
auf `www.bollisoft.ch`) macht aus dem POST der App ein GET, und der Bericht ginge verloren.

Nach Änderungen an `relay.py` das Skript erneut ausführen. Das Log liegt in
`C:\ProgramData\DnDFehlerberichte\relay.log` (ohne IP-Adressen und ohne Token).

## Variante B: Cloudflare Worker (einmalig, etwa 10 Minuten, geht auch am Handy im Browser)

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
  mit festen Mustern (siehe `FIELDS` in `worker.js` und `utils/crash_report.py`); bei Meldungen
  zusätzlich `text`, siehe unten.
- Höchstens 60 Logzeilen im Format `Zeit STUFE ereignis schlüssel=wert …`. Werte ohne
  Leerzeichen, ohne `/`, `@` oder Backticks: Fehlertexte, Namen, Pfade oder Links passen nicht hinein.
- Höchstens 6 Berichte pro Absender und Stunde, höchstens 3 verschiedene Fehler pro Bericht;
  beim eigenen Server zusätzlich höchstens 60 Berichte pro Stunde insgesamt.
  Ein schon offener Fehler (gleiche Signatur) bekommt einen Kommentar statt eines neuen Issues.
- Die Install-ID der App dient nur der Prüfung und erscheint nicht im Issue. IP-Adressen werden
  nicht gespeichert (nur als Hash für die Bremse, eine Stunde im Cache bzw. beim eigenen Server
  gesalzen im Arbeitsspeicher).

Die Issues sind im öffentlichen Repo öffentlich sichtbar.

## Meldungen mit Beschreibung („Problem melden“)

Unter **Optionen › Problem melden** schreibt jemand selbst, was nicht stimmt, auch ohne Fehler in
den Logs. Die App sendet dann `kind: "report"` mit dem zusätzlichen Feld `text`:

- 5 bis 1000 Zeichen, Zeilenumbrüche erlaubt; keine Steuerzeichen, Tabulatoren, unsichtbaren
  Format- oder Richtungszeichen (`TEXT_FORBIDDEN`, gleich in App, `relay.py` und `worker.js`).
- Logzeilen wie oben, aber auch keine (frische Installation).
- Daraus wird ein Issue mit dem Label `user-report` und dem Titel `Meldung: <Plattform> <Version>
  [sig:…]`. Der Text steht nie im Titel, sondern als eingerückter Codeblock im Issue: GitHub zeigt
  ihn wörtlich, ohne Markdown, Links oder @-Erwähnungen. Dieselbe Meldung vom selben Gerät noch
  einmal ergibt kein zweites Issue.
- Eigene Bremse: höchstens 3 Meldungen pro Absender und Stunde, beim eigenen Server höchstens 20
  insgesamt.

Meldungen sind freier Text von irgendwem und dürfen der automatischen Claude-Aufgabe keine
Anweisungen geben. Sie bearbeitet eine Meldung deshalb erst, wenn der Entwickler sie gelesen und von
Hand das Label `freigegeben` gesetzt hat (das Relay legt das Label nur an, setzt es aber nie). Die
Aufgabe prüft dabei, dass das Issue vom Relay stammt und das Label vom Besitzer des Repos gesetzt
wurde, liest nur den Issue-Text (keine Kommentare) und behebt nur das beschriebene Verhalten. Mit dem
Label `needs-human` lässt sie ein Issue in Ruhe.

## Liegengebliebene Issues (nur Variante A)

Die Cloud-Umgebung der Aufgabe darf auf GitHub weder kommentieren noch Labels ändern und erreicht
diesen Server nicht. Damit sie trotzdem nicht bei jedem Lauf dieselben Issues prüft, räumt das Relay
selbst auf: Alle 10 Minuten (erstmals eine Minute nach dem Start) holt es die offenen Issues mit
`crash-report` und die mit `user-report` plus `freigegeben`.

- Fällig ist ein Issue seit dem spätesten dieser Zeitpunkte: angelegt, `freigegeben` gesetzt,
  `needs-human` entfernt.
- Ist das mehr als 3¼ Stunden her und erwähnt keine Commit-Nachricht auf `beta` seither `#Nummer`,
  hat die Aufgabe das Issue bewusst liegen lassen (sie schreibt `#Nummer` in jeden Fix-Commit).
- Dann setzt das Relay `needs-human`, nimmt `freigegeben` weg und schreibt einen kurzen Kommentar.
  Das Log zeigt `sweep marked=…`.
- Issues mit `needs-human` und ungeprüfte Meldungen ohne `freigegeben` fasst es nicht an.

Für einen neuen Versuch `needs-human` entfernen (und bei Meldungen `freigegeben` setzen): Die Frist
beginnt dann von vorn. Warum die Aufgabe ein Issue liegen ließ, steht in der Zusammenfassung ihres Laufs.

### Sofort melden (optional)

Eine Aufgabe, die diesen Server erreicht, kann ein Issue auch sofort samt Grund melden:

```sh
curl -X POST https://www.bollisoft.ch/dnd-fehlerberichte/skip \
  -H 'Authorization: Bearer <Schlüssel>' -H 'Content-Type: application/json' \
  -d '{"issue": 47, "reason": "Testmeldung ohne beschriebenes Problem."}'
```

Das Relay schreibt den Grund (5 bis 300 Zeichen, als Codeblock) dann gleich als Kommentar. Es tut das
nur bei offenen Issues mit `crash-report` oder `user-report` und nur einmal pro Issue; höchstens 30
Anfragen pro Absender und Stunde, auch Fehlversuche.

Der Schlüssel liegt in `C:\ProgramData\DnDFehlerberichte\fixer_secret.txt`. `install.ps1` erzeugt ihn
einmal (32 Zufallsbytes als Hex) und lässt ihn danach unverändert. Ohne die Datei antwortet `/skip`
mit 503.
