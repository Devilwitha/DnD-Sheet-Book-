# DnD Sheet & Book / DnD Lokal

Digitaler Spieltisch für Android und Windows mit Charakterverwaltung, lokalem
DM-/Spieler-Netzwerk, Sitzungsarchiv und Kartenwerkstatt. Grundlage ist der
[Beta-Zweig von DnD Sheet & Book](https://github.com/Devilwitha/DnD-Sheet-Book-/tree/beta)
von BolliSoft. Die ursprünglichen Mitwirkenden stehen in [CREDITS.txt](CREDITS.txt).

## Aus dem Quellcode starten

Python 3.12 und eine virtuelle Umgebung verwenden:

```sh
python -m venv .venv
```

Unter Windows `.venv\Scripts\activate`, unter Linux `source .venv/bin/activate`
ausführen. Danach:

```sh
python -m pip install -r requirements.txt
python main.py
```

Beim ersten Start wird die Datenbank aus `utils/data/json_data` im lokalen
Benutzerprofil erzeugt. Spielstände, Einstellungen und Logs gehören nicht zum
Quellcode. `DND_DATA_DIR` kann für ein separates Testprofil gesetzt werden.

## Bedienung

- Unter **DM Spiel** eine Kampagne vorbereiten oder eine Sitzung hosten.
- Spieler verbinden sich im selben lokalen Netz per Sitzungscode oder QR-Code;
  der DM bestätigt den Beitritt. Ein Gastnetz mit Geräteisolation kann Verbindungen
  verhindern. Windows kann eine Netzwerkfreigabe für die App verlangen.
- Die **Kartenwerkstatt** ist auch ohne geöffnete Kampagne verfügbar. Der Atlas
  verbindet Welt, Regionen, Orte und Innenräume; gespeicherte Karten lassen sich
  in Kampagnen wiederverwenden. Das Werkzeug **Gegenstände** setzt Möbel, Truhen,
  Deko, Natur, Treppen und verborgene Fallen; **Vorlagen** stempelt fertige Räume
  wie Taverne, Tempel, Gruft oder Goblin-Versteck samt Einrichtung und Gegnern.
- Neue Kampagnen legen auf Wunsch gleich ihre Weltkarte an; Spielabende laden
  daraus eine eigene Kopie.
- Die **DM-Sitzung** ist eine 2D-Spielrunde: Karte mit Figuren-Sprites,
  Initiative und Runden, automatische Gegnerzüge, Kampfprotokoll und Siegmeldung.
  Spieler sehen Karte und Figuren, aber keine Gegnerwerte oder Fallen.
- Die **Gegnerliste** enthält alle Monster des SRD 5.1 mit eigenem Pixel-Sprite.
  Die Auswahl sucht nach Namen, deutschen Begriffen („Skelett“, „Drache rot“),
  Typ oder Herausforderungsgrad („HG 1/4“). Kreaturen außerhalb des SRD
  (z. B. Beholder) sind nicht enthalten.
- Farbschema, Akzentfarbe und Eckenradius lassen sich in den Einstellungen
  anpassen; der Charaktereditor erzeugt je Rasse ein Pixel-Bild für den Bogen.
- Das **Sitzungsarchiv** hält Ereignisse und DM-Notizen fest und erlaubt Exporte
  zur Vorbereitung des nächsten Spielabends.
- Der **Charakterbogen** rechnet nach D&D 5e: Rettungswürfe und Fertigkeiten mit
  Übungsbonus, Passive Wahrnehmung, Zauber-SG und Zauberangriff, Finesse-Waffen
  und Waffenreichweiten. Alle W20-Würfe lassen sich mit Vorteil oder Nachteil
  würfeln; der Würfeldialog würfelt frei von W4 bis W100. Bei 0 TP erscheinen die
  Todesrettungswürfe. Im Netzwerkspiel wertet der Host sie aus, und die Würfe der
  Spieler erscheinen im DM-Protokoll. Die Regeln liegen gesammelt in
  `core/rules.py`.

## Tests

```sh
python -m pip install -r requirements_test.txt
python -m pytest
```

Die Unit-Tests verwenden isolierte Daten und Kivy-Stubs. Zusätzlich prüfen diese
Skripte echte Kivy-Fenster und benötigen eine grafische Desktop-Sitzung:

```sh
python scripts/verify_map_editor.py
python scripts/verify_map_editor_interactions.py
python scripts/verify_region_context.py
python scripts/verify_live_play.py
```

Der letzte Test startet eine lokale TCP-Testsitzung. Alle Skripte verwenden eigene
Testprofile. Screenshots und Ergebnisse landen unter `.test-output`; mit
`DND_TEST_OUTPUT` lässt sich ein anderer Ausgabeordner wählen. Der Regionentest
erzeugt seine Karten selbst und benötigt keine privaten Spielstände.

## Windows-Paket erstellen

```sh
python -m pip install -r requirements_windows.txt
python scripts/prepare_build.py
python -m PyInstaller --noconfirm --clean DnDLocal.spec
```

Das vollständige Verzeichnis `dist/DnDLocal` weitergeben. Die EXE benötigt die
beiliegenden Ressourcen. Die generierte Datenbank und Pakete werden nicht eingecheckt.

## Android-Paket erstellen

Der native Build benötigt Linux bzw. WSL2, JDK 17, Buildozer 1.5.0 und die
[Buildozer-Systemabhängigkeiten](https://buildozer.readthedocs.io/en/latest/installation.html).
Die vollständigen Befehle stehen auch in `.github/workflows/build-android.yml`.

```sh
python scripts/prepare_build.py
buildozer -v android debug
```

`buildozer.spec` bindet den Java-QR-Scanner, ZXing, Kartenbilder und PDF-Schrift ein.
Eigene Baurezepte unter `recipes/` ersetzen die von python-for-android v2024.01.21:

- `reportlab`: ReportLab 4 ohne optionale native Beschleuniger.
- `Pillow`: Version 9.5.0 (ReportLab 4 braucht Pillow ≥ 9). Der mitgelieferte
  Patch von python-for-android passt nur zu Pillow 8.4.0.
- `zeroconf`: 0.147.0 als reines Python, ohne Cython-Erweiterungen.
- `ifaddr`: 0.2.0 mit `libifaddrs` für ältere Android-Versionen.

psutil ist bewusst nicht im Android-Paket, weil python-for-android kein Rezept
dafür hat. Lokale Adressen ermittelt die App dort über `ifaddr`.

Dieser native Android-Buildpfad ist noch nicht durch einen vollständigen Neubau
und Gerätetest verifiziert. Die vorhandenen lokal installierten APKs wurden über
einen separaten Paketierungsweg erstellt; dessen lokale Werkzeuge und Schlüssel
sind kein Bestandteil des Projekts. Schlägt der Build im Workflow fehl, stehen
die letzten Fehlerzeilen als Annotationen auf der Übersichtsseite des Laufs.

Ein Update einer vorhandenen Installation benötigt dieselbe Paketkennung
(`ch.bollisoft.dndlocal`), denselben Signaturschlüssel und eine höhere Version.

## Selbstupdate über GitHub (Android, Windows, Linux)

**Optionen → System → Nach Updates suchen** lädt das neueste GitHub-Release,
zeigt Version und Änderungen an, installiert es und startet die App neu:

- **Android:** Das APK wird über den Android-Installationsdialog eingespielt.
  Beim ersten Mal fragt Android, ob die App Updates installieren darf
  ("Dieser Quelle vertrauen").
- **Windows (PyInstaller-Paket):** Die App lädt `DnD-Lokal-<Version>-windows.zip`,
  beendet sich, ein Hilfsskript kopiert die neuen Dateien in den Programmordner
  und startet `DnDApp.exe` neu. Der Programmordner muss beschreibbar sein.
- **Linux / Raspberry Pi (Quellinstallation):** Ein sauberer git-Checkout wechselt
  auf den Release-Tag (`git checkout --detach v<Version>`), sonst wird das
  Quellarchiv des Tags über den Programmordner entpackt. Danach aktualisiert
  `pip` die Pakete der `.venv` aus `requirements_linux.txt`, und die App startet
  neu. Bei eigenen Änderungen im Checkout bricht das Update ab.

Benutzerdaten liegen getrennt vom Programmordner und bleiben erhalten.

Ein Release entsteht automatisch, wenn `version.txt` erhöht und auf `main` oder
`beta` gepusht wird: `Build Android APK` hängt das signierte APK und
`Build Windows Executable` das Windows-ZIP an das Release `v<Version>`; wer
zuerst fertig ist, legt es mit dem ersten Abschnitt aus `changelog.txt` an.
Enthält das Release die Datei schon, passiert nichts.

### Einmalige Einrichtung: Signierschlüssel

Android installiert ein Update nur, wenn es mit demselben Schlüssel signiert ist
wie die installierte App. Der Schlüssel wird deshalb als Secret in GitHub
hinterlegt: unter **Settings → Secrets and variables → Actions → New repository
secret**.

| Secret                      | Inhalt                                   |
|-----------------------------|------------------------------------------|
| `ANDROID_KEYSTORE_BASE64`   | Keystore-Datei als Base64-Text           |
| `ANDROID_KEYSTORE_PASSWORD` | Passwort des Keystores                   |
| `ANDROID_KEY_ALIAS`         | Alias des Schlüssels                     |
| `ANDROID_KEY_PASSWORD`      | Passwort des Schlüssels                  |

Am besten den Schlüssel verwenden, mit dem die bereits installierten APKs
signiert wurden. Dann lassen sich vorhandene Installationen direkt
aktualisieren. Sonst einen neuen Schlüssel erzeugen (`keytool` gehört zum JDK
bzw. Android Studio):

```sh
keytool -genkeypair -v -keystore dndlocal.keystore -alias dndlocal \
  -keyalg RSA -keysize 4096 -validity 10000
```

Base64-Text für das erste Secret:

```sh
base64 -w0 dndlocal.keystore              # Linux / WSL
```

```powershell
[Convert]::ToBase64String([IO.File]::ReadAllBytes("dndlocal.keystore"))   # Windows
```

Keystore und Passwörter sicher aufbewahren. Geht der Schlüssel verloren, kann
keine vorhandene Installation mehr aktualisiert werden. Mit einem neuen
Schlüssel muss die App einmalig deinstalliert und neu installiert werden;
vorher Charaktere und Kampagnen sichern, denn dabei werden die App-Daten
gelöscht.

Ohne die Secrets baut der Workflow wie bisher nur ein Debug-APK als Artefakt
und legt kein Release an.

## Ressourcen und Lizenzen

`assets/map_assets/catalog.json` beschreibt die enthaltenen Kartenbilder samt
Prüfsummen und Qualitätsstatus. Manche Bilder benötigen noch grafische Nacharbeit.
Die Asset-Erstellungswerkstatt gehört nicht zum Laufzeitprojekt.

Vorhandene Lizenztexte für gebündelte Komponenten und Schriften liegen unter
`licenses`. Die Monsterwerte stammen aus dem System Reference Document 5.1 von
Wizards of the Coast LLC (CC-BY-4.0); Hinweis und Änderungen stehen in
`licenses/SRD-5.1-CC-BY-4.0.txt`. Die Gegner-Sprites erzeugt
`core/monster_sprites.py` zur Laufzeit selbst. Diese Texte sind keine pauschale Lizenz für den gesamten Projektcode,
die übernommenen Regeldaten oder alle Bilder. Für eine öffentliche Weitergabe
bleibt deren jeweilige Herkunft und Nutzungsfreigabe zu klären.
