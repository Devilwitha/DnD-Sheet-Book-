"""Inhalt des Handbuchs (Optionen › Handbuch): Kapitel mit Text, Bildern und Hinweisen für PC und Android.

Reine Daten ohne Kivy und ohne PDF-Bibliothek; utils/manual_pdf.py setzt daraus das PDF. Ein Block ist ein
Tupel, das erste Feld sagt, was er ist:

  ('p', text)                       Absatz
  ('h', text)                       Zwischenüberschrift
  ('list', [text, ...])             Aufzählung
  ('steps', [text, ...])            nummerierte Schritte
  ('img', bild, unterschrift)       ein Bild (assets/manual/<bild>.jpg); ein Handy-Bild (hochkant) steht
                                    rechts, die Textblöcke danach fließen links daneben
  ('pair', bild, bild, unterschrift)   zwei Bilder nebeneinander (PC und Handy oder zwei Handys)
  ('pc', text) / ('android', text)  Hinweis nur für Windows-PC bzw. Android
  ('tip', text)                     Tipp
  ('table', [kopf, ...], [[zelle, ...], ...])   Tabelle mit Kopfzeile

In Texten markiert **so** fette Stellen (Namen von Knöpfen und Bildschirmen).
"""

from core.conditions import CONDITIONS, EXHAUSTION_LEVELS

IMAGE_DIR = 'assets/manual'
LOGO = 'title_logo'   # Logo der Titelseite, ebenfalls in IMAGE_DIR
TITLE = 'DnD Lokal – Handbuch'
SUBTITLE = 'Charaktere, Spielabende und Karten an einem Tisch · für Windows-PC und Android'

# Zustände der Grundregeln (und Versteckt) für die Tabelle im Kapitel „Zustände im Überblick“; die übrigen
# Einträge in core/conditions.py kommen aus Zaubern. Texte stammen aus core/conditions.py, damit Handbuch und
# App dieselben Regeln nennen.
BASIC_CONDITIONS = ('blinded', 'charmed', 'deafened', 'frightened', 'grappled', 'incapacitated', 'invisible',
                    'hidden', 'paralyzed', 'petrified', 'poisoned', 'prone', 'restrained', 'stunned', 'unconscious')
SPELL_CONDITIONS = tuple(key for key in CONDITIONS if key not in BASIC_CONDITIONS)


def condition_rows(keys):
    """Tabellenzeilen [Name, Regel], nach Namen sortiert."""
    return sorted([list(CONDITIONS[key]) for key in keys])


def exhaustion_rows():
    return [[str(level), text] for level, text in sorted(EXHAUSTION_LEVELS.items())]


CHAPTERS = [
    {'title': 'Willkommen', 'blocks': [
        ('p', 'DnD Lokal ist dein digitaler Spieltisch für Dungeons & Dragons (5. Edition, freie Grundregeln). '
              'Du erstellst damit Charaktere, führst den Charakterbogen und spielst gemeinsam auf einer 2D-Karte: '
              'Die Spielleitung (DM) leitet die Runde auf einem Gerät, die Spieler nehmen mit ihren Handys teil. '
              'Die App rechnet die Regeln für euch: Angriffe, Schaden, Zauber, Rettungswürfe, Zustände und Rasten.'),
        ('p', 'Alles läuft lokal. Es gibt kein Konto und keinen Server im Internet: Die Geräte verbinden sich '
              'direkt im selben WLAN. Charaktere, Karten und Spielstände bleiben auf deinen Geräten.'),
        ('pair', 'pc_main', 'phone_main', 'Das Hauptmenü am PC (links) und auf dem Handy (rechts).'),
        ('h', 'Das Hauptmenü'),
        ('list', ['**Charakter**: Helden erstellen, laden und den Charakterbogen öffnen.',
                  '**DM Spiel**: gemeinsam spielen – eine Sitzung leiten oder einer beitreten.',
                  '**Optionen**: Design, Hintergründe, Datenübertragung, Updates, Info und dieses Handbuch.']),
        ('h', 'PC oder Handy?'),
        ('p', 'Die App gibt es für Windows-PCs und Android-Geräte; beide können alles. Für die Spielleitung '
              'eignet sich ein PC, Laptop oder Tablet mit großem Bildschirm am besten, weil Karte, Initiativeleiste '
              'und Figurenkarte nebeneinander Platz haben. Spieler brauchen nur ihr Handy.'),
        ('pc', 'Am PC bedienst du alles mit der Maus. Mit dem Mausrad zoomst du die Karte, mit der mittleren '
               'Maustaste verschiebst du sie.'),
        ('android', 'Auf dem Handy tippst du. Die Karte zoomst du mit zwei Fingern oder den Knöpfen **+**, **−** und '
                    '**1:1**; mit einem Finger verschiebst du sie. Die Zurück-Taste des Handys führt eine Seite zurück.'),
        ('android', 'Klapp-Handys wie das Galaxy Z Fold: Auf- und Zuklappen ändert nur die Ansicht, die App läuft '
                    'weiter. Auf dem Außendisplay wird die Spielleiste kompakt, damit die Karte Platz behält; auf dem '
                    'Innendisplay stehen Karte und Leiste nebeneinander wie am Tablet.'),
    ]},
    {'title': 'Installation und Updates', 'blocks': [
        ('h', 'Installieren'),
        ('pc', 'Lade das Windows-Paket (ZIP) herunter, entpacke es in einen Ordner deiner Wahl und starte '
               '**DnDLocal.exe**. Beim ersten Hosten fragt Windows, ob die App im Netzwerk kommunizieren darf: '
               'Erlaube den Zugriff für **private Netzwerke**, sonst finden die Handys der Spieler den PC nicht.'),
        ('android', 'Lade die APK-Datei herunter und öffne sie. Android fragt einmal, ob die Installation aus '
                    'dieser Quelle erlaubt ist; bestätige das. Die App braucht keine Speicherberechtigung: Wenn du '
                    'etwas exportierst, wählst du den Speicherort selbst.'),
        ('h', 'Updates'),
        ('p', 'Unter **Optionen › Nach Updates suchen** prüft die App, ob es eine neue Version gibt, lädt sie und '
              'installiert sie. Deine Charaktere, Karten und Spielstände bleiben dabei erhalten. Was neu ist, steht '
              'unter **Optionen › Änderungen**.'),
        ('pc', 'Unter Windows lädt die App das neue Paket, ersetzt die Programmdateien und startet neu.'),
        ('android', 'Auf Android öffnet sich nach dem Download die Installationsabfrage des Systems; bestätige sie.'),
        ('tip', 'Alle Geräte einer Runde brauchen dieselbe Version. Passt sie nicht, meldet die App beim Beitreten '
                '„Unterschiedliche App-Versionen“ – dann alle Geräte aktualisieren.'),
    ]},
    {'title': 'Schnellstart: der erste Spielabend', 'blocks': [
        ('p', 'Du willst gleich loslegen? Mit diesen Schritten spielt ihr in einer Viertelstunde den ersten Kampf. '
              'Alles Weitere erklären die folgenden Kapitel ausführlich.'),
        ('h', 'Allein ausprobieren (5 Minuten)'),
        ('steps', ['**DM Spiel › Probe-Abenteuer spielen** öffnen. Die App lädt eine fertige Karte mit Helden und '
                   'Goblins.',
                   '**Initiative würfeln** tippen. Die Leiste oben zeigt die Reihenfolge; wer am Zug ist, ist gold '
                   'umrandet.',
                   'Ist ein Held am Zug: **Bewegen** und ein markiertes Feld antippen, dann **Angreifen** und einen '
                   'rot markierten Goblin antippen. Die App würfelt Angriff und Schaden und zieht die Trefferpunkte '
                   'ab.',
                   '**Zug beenden**. Die Goblins ziehen mit **Gegnerzug ausführen** oder von selbst, wenn '
                   '**Gegner-KI automatisch** an ist.',
                   'So geht es Runde um Runde weiter, bis eine Seite gewonnen hat.']),
        ('h', 'Mit Freunden spielen (15 Minuten)'),
        ('steps', ['Alle installieren die App in **derselben Version** und verbinden sich mit **demselben WLAN** '
                   '(kein Gäste-WLAN).',
                   'Jeder Spieler erstellt unter **Charakter › Neuen Charakter erstellen** seinen Helden. Wer es '
                   'eilig hat, nimmt die Standardwerte und das Ausrüstungspaket der Klasse; das dauert keine fünf '
                   'Minuten.',
                   'Die Spielleitung öffnet **DM Spiel › Kampagnen & Spielabende**, tippt **Beispielkampagne '
                   'hinzufügen** und wählt „Die Schatten von Eichenfurt“ (Stufe 1–3). Den ersten Spielabend startet '
                   'sie **Mit Spielergeräten**.',
                   'Im Reiter **Leitung** zeigt **Spieler einladen** den QR-Code. Die Spieler öffnen **DM Spiel › '
                   'Spieler beitreten**, wählen ihren Helden und scannen den Code.',
                   'Die Spielleitung nimmt jeden Helden mit **Charakter übernehmen** auf, stellt die Figuren auf '
                   'ihre Startfelder und tippt **Karte freigeben**.',
                   'Die Spielleitung liest den Vorlesetext des Abends vor. Erkundet wird frei; wird es gefährlich, '
                   'startet **Initiative würfeln** den Kampf.',
                   'Zum Schluss verteilt **EP verteilen** die Erfahrungspunkte, **Sitzung speichern** sichert den '
                   'Stand für den nächsten Abend.']),
        ('tip', 'Keine Handys zur Hand? Die Spielleitung fügt die Helden als **Offline-Spieler** hinzu und führt '
                'ihre Züge selbst aus. Dann schauen alle auf einen Bildschirm, ideal am PC oder Tablet.'),
    ]},
    {'title': 'Bedienung: PC, Handy und Klapp-Handy', 'blocks': [
        ('p', 'Die App passt sich dem Gerät an: Auf breiten Bildschirmen stehen Karte und Seitenleiste '
              'nebeneinander, auf dem Handy im Hochformat untereinander. Alle Funktionen gibt es auf jedem Gerät.'),
        ('table', ['Was', 'Windows-PC', 'Handy und Tablet'], [
                  ['Auswählen, Feld antippen',
                   'Linksklick',
                   'Antippen'],
                  ['Karte zoomen',
                   'Mausrad',
                   'Mit zwei Fingern oder mit **+**, **−** und **1:1**'],
                  ['Karte verschieben',
                   'Mittlere Maustaste gedrückt halten und ziehen',
                   'Mit einem Finger ziehen; im Karteneditor das Werkzeug **Ansicht schieben**'],
                  ['Ganze Karte zeigen',
                   '**Einpassen**',
                   '**Einpassen**'],
                  ['Feldmenü im Karteneditor',
                   'Rechtsklick',
                   'Feldtyp **Optionen** unter **Wände & Türen**'],
                  ['Eine Seite zurück',
                   '**Zurück** oder die Esc-Taste',
                   '**Zurück** oder die Zurück-Geste des Handys'],
                  ['Text eingeben',
                   'Tastatur; am Touchscreen-PC auch die Bildschirmtastatur (Optionen)',
                   'Bildschirmtastatur des Handys']]),
        ('h', 'Klapp-Handys wie das Galaxy Z Fold'),
        ('p', 'Auf- und Zuklappen ändert nur die Ansicht: Die App läuft weiter und eine laufende Sitzung bleibt '
              'verbunden. Jede Seite ordnet sich für das neue Display neu an.'),
        ('pair', 'fold_cover', 'fold_inner',
         'Die Spielerkarte auf dem Außendisplay (links) und aufgeklappt auf dem Innendisplay (rechts).'),
        ('list', ['**Außendisplay** (schmal und hoch): Die Spielleiste wird kompakt, mit kleineren Knöpfen in drei '
                  'Spalten und einer schmaleren Figurenkarte, damit die Karte möglichst viel Platz behält. Dialoge '
                  'nutzen fast die ganze Breite.',
                  '**Innendisplay** (fast quadratisch): Karte und Leiste stehen nebeneinander wie am Tablet. '
                  'Formulare wie die Charaktererstellung bleiben mittig und gut lesbar, das Zauberbuch zeigt zwei '
                  'Spalten.',
                  '**Querformat**: Auch auf dem Außendisplay steht die Leiste dann neben der Karte.',
                  'Ein offener Dialog passt seine Größe beim Auf- und Zuklappen an.']),
        ('h', 'Bildschirmgrößen'),
        ('p', 'Maßgeblich ist die Breite des App-Fensters in dp (geräteunabhängige Bildpunkte). Ein Handy ist '
              'hochkant meist 360 bis 450 dp breit.'),
        ('table', ['Fensterbreite', 'Zum Beispiel', 'Aufbau'], [
                  ['unter 600 dp (schmal)',
                   'Handy und Fold-Außendisplay hochkant',
                   'Karte über der Leiste, kompakte Knöpfe, Dialoge fast bildschirmbreit'],
                  ['600 bis 839 dp (mittel)',
                   'Fold-Innendisplay hochkant, kleines Tablet',
                   'Hochkant untereinander, quer nebeneinander'],
                  ['ab 840 dp (breit)',
                   'Fold-Innendisplay quer, Tablet, PC',
                   'Karte neben der Leiste, die DM-Übersicht in zwei Spalten']]),
        ('tip', 'Unter **Optionen › Gerät und System** siehst du, wie die App den Bildschirm gerade einordnet '
                '(Format und „Spielansicht“). Die Seite aktualisiert sich beim Auf- und Zuklappen.'),
    ]},
    {'title': 'D&D-Grundbegriffe', 'blocks': [
        ('p', 'Neu bei Dungeons & Dragons? Diese Begriffe begegnen dir überall in der App. Rechnen musst du '
              'nichts, das übernimmt die App. Es hilft aber zu wissen, was hinter den Zahlen steckt.'),
        ('table', ['Begriff', 'Bedeutung'], [
                  ['W4, W6, W8, W10, W12, W20',
                   'Würfel mit 4 bis 20 Seiten. „2W6+3“ heißt: zwei sechsseitige Würfel werfen und 3 dazuzählen.'],
                  ['Attribut und Modifikator',
                   'Sechs Grundwerte, meist zwischen 8 und 18. Der Modifikator ist (Wert − 10) ÷ 2, abgerundet: 8 '
                   'ergibt −1, 10 ergibt 0, 14 ergibt +2, 18 ergibt +4. Er kommt auf fast jeden Wurf.'],
                  ['Übungsbonus',
                   '+2 auf Stufe 1, bis +6 auf Stufe 17. Gilt für alles, worin dein Held geübt ist: Waffen, '
                   'Fertigkeiten, Rettungswürfe und Zauber.'],
                  ['Probe und SG',
                   'Ein W20 plus Modifikator gegen einen Schwierigkeitsgrad (SG): 10 ist leicht, 15 mittel, 20 '
                   'schwer. Wer den SG erreicht, hat Erfolg.'],
                  ['Vorteil und Nachteil',
                   'Zwei W20 werfen und den höheren (Vorteil) oder den niedrigeren (Nachteil) nehmen. Hat man '
                   'beides, hebt es sich auf.'],
                  ['Rüstungsklasse (RK)',
                   'Wie schwer eine Figur zu treffen ist. Ein Angriff trifft, wenn W20 plus Angriffsbonus '
                   'mindestens die RK erreicht.'],
                  ['Kritischer Treffer',
                   'Eine gewürfelte 20 trifft immer und würfelt die Schadenswürfel doppelt. Eine gewürfelte 1 '
                   'verfehlt immer.'],
                  ['Trefferpunkte (TP)',
                   'Lebenskraft. Bei 0 TP fällt ein Held bewusstlos um und würfelt Todesrettungswürfe. Temporäre '
                   'TP gehen zuerst verloren und lassen sich nicht heilen.'],
                  ['Trefferwürfel',
                   'Ein Würfel je Stufe (W6 bis W12, je nach Klasse). Bei einer kurzen Rast gibst du sie aus, um '
                   'TP zurückzubekommen.'],
                  ['Rettungswurf',
                   'Ein Wurf, um einer Gefahr zu entgehen, z. B. Geschicklichkeit gegen einen Feuerball. Jede '
                   'Klasse ist in zwei Rettungswürfen geübt.'],
                  ['Initiative',
                   'Zu Beginn eines Kampfs würfelt jede Figur W20 plus Geschicklichkeitsmodifikator. Das ergibt '
                   'die Reihenfolge der Züge.'],
                  ['Aktion, Bonusaktion, Bewegung',
                   'In ihrem Zug hat jede Figur eine Aktion (z. B. Angriff, Zauber, Spurt), höchstens eine '
                   'Bonusaktion (nur wenn ein Merkmal oder Zauber sie erlaubt) und ihre Bewegung, die sie '
                   'aufteilen kann.'],
                  ['Reaktion',
                   'Eine schnelle Handlung, auch im Zug eines anderen, einmal pro Runde: z. B. ein '
                   'Gelegenheitsangriff oder der Zauber Schild.'],
                  ['Runde',
                   'Jede Figur ist einmal am Zug; das sind etwa 6 Sekunden in der Spielwelt.'],
                  ['Feld und Bewegung',
                   'Ein Feld der Karte ist 1,5 m breit. Mit 9 m Bewegung kommt ein Held 6 Felder weit; schwieriges '
                   'Gelände kostet das Doppelte.'],
                  ['Zauberplätze',
                   'Wie oft ein Held zaubern kann, getrennt nach Grad 1 bis 9. Eine lange Rast füllt sie wieder '
                   'auf, beim Hexenmeister schon eine kurze.'],
                  ['Zaubertrick',
                   'Ein Zauber vom Grad 0: kostet keinen Zauberplatz und geht beliebig oft.'],
                  ['Konzentration',
                   'Manche Zauber halten nur, solange sich der Zaubernde konzentriert, und nur einer zugleich. '
                   'Nimmt er Schaden, würfelt er Konstitution gegen SG 10 oder die halbe Schadenshöhe, je nachdem, '
                   'was höher ist; misslingt das, endet der Zauber.'],
                  ['Ritual',
                   'Manche Zauber lassen sich ohne Zauberplatz wirken, wenn man 10 Minuten länger braucht; das '
                   'geht nur außerhalb des Kampfs.'],
                  ['Kurze und lange Rast',
                   'Kurze Rast (eine Stunde): Trefferwürfel ausgeben, manche Merkmale kommen zurück. Lange Rast '
                   '(acht Stunden): alle TP und Zauberplätze, die Hälfte der Trefferwürfel.'],
                  ['Passive Wahrnehmung',
                   '10 plus Wahrnehmungsbonus: So aufmerksam ist ein Held, ohne aktiv zu suchen. Die App nutzt den '
                   'Wert für versteckte Fallen, Türen und Gegner.'],
                  ['Deckung',
                   'Hindernisse zwischen Angreifer und Ziel: halbe Deckung +2 RK, Dreivierteldeckung +5, volle '
                   'Deckung verhindert den Angriff.'],
                  ['Gelegenheitsangriff',
                   'Wer die Nahkampfreichweite eines Gegners verlässt, wird einmal angegriffen, außer mit der '
                   'Aktion Rückzug.'],
                  ['Inspiration',
                   'Belohnung der Spielleitung, etwa für gutes Rollenspiel: einmal Vorteil auf einen Wurf.'],
                  ['Erfahrungspunkte (EP)',
                   'Gibt es für besiegte Gegner und gemeisterte Aufgaben. Genug EP bringen die nächste Stufe, bis '
                   'Stufe 20.']]),
        ('tip', 'Zustände wie vergiftet, liegend oder gelähmt erklärt das Kapitel „Zustände im Überblick“.'),
    ]},
    {'title': 'Einen Charakter erstellen', 'blocks': [
        ('p', 'Öffne **Charakter › Neuen Charakter erstellen**. Die Erstellung hat drei Schritte; mit **Weiter** und '
              '**Vorheriger Schritt** wechselst du zwischen ihnen. Nichts ist endgültig, bis du am Ende erstellst.'),
        ('h', 'Schritt 1 – Grundidee'),
        ('img', 'phone_creator_1', 'Schritt 1: Name, Volk, Klasse, Hintergrund und Aussehen.'),
        ('p', 'Gib Name, Volk (mit Unterart, z. B. Hochelf oder Hügelzwerg), Klasse und Hintergrund an. Unter der '
              'Auswahl zeigt die App, was das Volk mitbringt: Attributsboni, Bewegung, Sinne und besondere '
              'Merkmale. Hier gestaltest du auch das **Aussehen** deines Helden.'),
        ('h', 'Das Aussehen'),
        ('img', 'phone_appearance', 'Der Aussehen-Editor mit Vorschau als Ausweisbild und als Spielfigur.'),
        ('p', 'Jeder Held hat ein eigenes Charakterbild im 16-Bit-Stil. Du wählst Hautton, Gesichtsform, Augenform '
              'und -farbe, Augenbrauen, Nase, Mund, Frisur, Haarfarbe, Bart, Kleidung und Kleidungsfarbe, Kopfschmuck '
              '(z. B. Kapuze, Helm, Krone, Federhut), Gesichts- und Halsschmuck mit Metallfarbe und ein Merkmal wie '
              'Narbe, Tätowierung oder Kriegsbemalung. Tieflinge wählen auch die Form ihrer Hörner.'),
        ('p', 'Typisches für das Volk – spitze Ohren, Hörner, Hauer oder Schuppen – kommt automatisch dazu. Der Editor '
              'zeigt nur, was beim Volk etwas ändert. **Aussehen gestalten** öffnet den Editor, **Zufälliges Aussehen** '
              'würfelt ein neues aus. Das Bild erscheint auf dem Ausweis, auf der Karte, in der Initiativeleiste und im '
              'Charakterbogen als PDF.'),
        ('h', 'Welche Klasse passt zu mir?'),
        ('table', ['Klasse', 'TW', 'Wichtigste Attribute', 'Spielweise', 'Einstieg'], [
                  ['Barbar',
                   'W12',
                   'Stärke, Konstitution',
                   'Robuster Nahkämpfer; Kampfrausch bringt mehr Schaden und halbiert Waffenschaden.',
                   'leicht'],
                  ['Barde',
                   'W8',
                   'Charisma',
                   'Vielseitiger Unterstützer mit Zaubern; Bardische Inspiration stärkt Verbündete.',
                   'mittel'],
                  ['Druide',
                   'W8',
                   'Weisheit',
                   'Naturzauber und Heilung; nimmt mit Tiergestalt die Form von Tieren an.',
                   'anspruchsvoll'],
                  ['Hexenmeister',
                   'W8',
                   'Charisma',
                   'Wenige, starke Zauberplätze (Paktmagie, nach kurzer Rast zurück) und Schreckensinvokationen.',
                   'mittel'],
                  ['Kämpfer',
                   'W10',
                   'Stärke oder Geschicklichkeit',
                   'Meister aller Waffen und Rüstungen; Zweite Luft und Tatendrang.',
                   'leicht'],
                  ['Kleriker',
                   'W8',
                   'Weisheit',
                   'Heiler und Beschützer in Rüstung; die Domäne bestimmt die Ausrichtung.',
                   'mittel'],
                  ['Magier',
                   'W6',
                   'Intelligenz',
                   'Größte Zauberauswahl aus dem Zauberbuch und Rituale; im Nahkampf verletzlich.',
                   'anspruchsvoll'],
                  ['Mönch',
                   'W8',
                   'Geschicklichkeit, Weisheit',
                   'Schneller Kämpfer ohne Rüstung; Ki für Schlaghagel und Ausweichen.',
                   'mittel'],
                  ['Paladin',
                   'W10',
                   'Stärke, Charisma',
                   'Heiliger Krieger in schwerer Rüstung; Göttlicher Schlag und Handauflegen.',
                   'mittel'],
                  ['Schurke',
                   'W8',
                   'Geschicklichkeit',
                   'Geschickt und heimlich; Hinterhältiger Angriff und viele Fertigkeiten.',
                   'leicht'],
                  ['Waldläufer',
                   'W10',
                   'Geschicklichkeit, Weisheit',
                   'Fernkämpfer und Spurenleser mit etwas Naturmagie.',
                   'mittel'],
                  ['Zauberer',
                   'W6',
                   'Charisma',
                   'Angeborene Magie; Metamagie formt Zauber um, z. B. doppelt oder weiter.',
                   'mittel']]),
        ('p', 'TW ist der Trefferwürfel: Je größer er ist, desto mehr TP bekommt der Held je Stufe. Das wichtigste '
              'Attribut sollte den höchsten Wert bekommen; die Standardverteilung der App macht das schon richtig.'),
        ('h', 'Die Völker'),
        ('table', ['Volk', 'Attributsboni', 'Bewegung', 'Besonderheiten'], [
                  ['Drachenblütiger',
                   'Stärke +2, Charisma +1',
                   '9 m',
                   'Odemwaffe und Resistenz je nach Drachenabstammung'],
                  ['Elf (Hochelf)',
                   'Geschicklichkeit +2, Intelligenz +1',
                   '9 m',
                   'Dunkelsicht, Feenblut, ein Zaubertrick'],
                  ['Elf (Waldelf)',
                   'Geschicklichkeit +2, Weisheit +1',
                   '10,5 m',
                   'Dunkelsicht, Feenblut, besonders schnell'],
                  ['Elf (Dunkelelf)',
                   'Geschicklichkeit +2, Charisma +1',
                   '9 m',
                   'Überlegene Dunkelsicht, Zauber aus dem Volk'],
                  ['Gnom (Felsengnom)',
                   'Intelligenz +2, Konstitution +1',
                   '7,5 m',
                   'Dunkelsicht, Vorteil gegen Magie auf Intelligenz, Weisheit und Charisma'],
                  ['Gnom (Waldgnom)',
                   'Intelligenz +2, Geschicklichkeit +1',
                   '7,5 m',
                   'Wie der Felsengnom, dazu der Zaubertrick Kleine Illusion'],
                  ['Halbelf',
                   'Charisma +2, zwei Attribute nach Wahl +1',
                   '9 m',
                   'Dunkelsicht, Feenblut, zwei Fertigkeiten nach Wahl'],
                  ['Halbling (Leichtfuß)',
                   'Geschicklichkeit +2, Charisma +1',
                   '7,5 m',
                   'Glückspilz, Tapfer, gewandt'],
                  ['Halbling (Robust)',
                   'Geschicklichkeit +2, Konstitution +1',
                   '7,5 m',
                   'Glückspilz, Tapfer, Resistenz gegen Gift'],
                  ['Halbork',
                   'Stärke +2, Konstitution +1',
                   '9 m',
                   'Dunkelsicht, Unerbittliche Ausdauer, stärkere kritische Treffer'],
                  ['Mensch',
                   'alle Attribute +1',
                   '9 m',
                   'Vielseitig, passt zu jeder Klasse'],
                  ['Tiefling',
                   'Charisma +2, Intelligenz +1',
                   '9 m',
                   'Dunkelsicht, Resistenz gegen Feuer, Zauber aus dem Volk'],
                  ['Zwerg (Hügelzwerg)',
                   'Konstitution +2, Weisheit +1',
                   '7,5 m',
                   'Dunkelsicht, Resistenz gegen Gift, +1 TP je Stufe'],
                  ['Zwerg (Bergzwerg)',
                   'Konstitution +2, Stärke +2',
                   '7,5 m',
                   'Dunkelsicht, Resistenz gegen Gift, leichte und mittlere Rüstung']]),
        ('p', 'Der **Hintergrund** erzählt, was dein Held vor dem Abenteuer war, und bringt Fertigkeiten und '
              'Ausrüstung mit: Adliger, Akolyth, Einsiedler, Fremder, Gildenkünstler, Krimineller, Scharlatan, Seemann, '
              'Soldat, Straßenkind, Unterhaltungskünstler, Volksheld oder Weiser.'),
        ('h', 'Schritt 2 – Attribute'),
        ('img', 'phone_creator_2', 'Schritt 2: Punktekauf mit Anzeige der freien Punkte.'),
        ('p', 'Die sechs Attribute (Stärke, Geschicklichkeit, Konstitution, Intelligenz, Weisheit, Charisma) '
              'verteilst du auf eine von drei Arten:'),
        ('list', ['**Standardwerte**: 15, 14, 13, 12, 10 und 8. Die App schlägt eine Verteilung für deine Klasse vor; '
                  '**+** und **−** tauschen einen Wert mit einem anderen.',
                  '**Punktekauf**: Alle beginnen bei 8, du hast 27 Punkte. Werte über 13 kosten mehr. Die App zeigt, '
                  'wie viele Punkte noch frei sind.',
                  '**Würfeln oder frei**: Trag gewürfelte oder abgesprochene Werte direkt ein.']),
        ('p', 'Neben jedem Wert stehen der Volksbonus, das Ergebnis und der Modifikator, z. B. „15 +2 Volk = 17, Mod +3“.'),
        ('h', 'Schritt 3 – Persönlichkeit'),
        ('img', 'phone_creator_3', 'Schritt 3: Persönlichkeit (optional).'),
        ('p', 'Gesinnung, Persönlichkeitsmerkmale, Ideale, Bindungen und Makel – alles optional. Danach erstellt '
              'die App den Helden und fragt nacheinander, was die Klasse noch braucht: Fertigkeiten, bei '
              'Zauberwirkern die Startzauber und zuletzt die **Startausrüstung**. Nimm das Paket der Klasse '
              '(Rüstung und Waffe werden gleich angelegt) oder stattdessen Gold zum Selbstkaufen.'),
        ('tip', 'Manche Klassen haben schon auf Stufe 1 Wahlen, z. B. den Kampfstil des Kämpfers oder die Expertise des '
                'Schurken. Auch manche Völker wählen etwas: Drachenblütige ihre Abstammung, Hochelfen einen Zaubertrick. '
                'Was noch offen ist, zeigt der Charakterbogen unter **Klassenwahlen**.'),
    ]},
    {'title': 'Der Charakterbogen', 'blocks': [
        ('p', 'Der Charakterbogen öffnet sich nach der Erstellung und über **Charakter › Charakter laden**. Oben steht '
              'der **Abenteurerausweis** mit Bild, Volk, Klasse, Stufe, Lebenspunkten (TP) und Rüstungsklasse (RK).'),
        ('pair', 'pc_sheet', 'phone_sheet', 'Der Charakterbogen am PC und auf dem Handy.'),
        ('h', 'Die wichtigsten Werte'),
        ('table', ['Wert', 'So kommt er zustande'], [
                  ['Rüstungsklasse (RK)',
                   'Rüstung und Schild; ohne Rüstung 10 plus Geschicklichkeitsmodifikator. Barbaren und Mönche '
                   'rechnen ohne Rüstung zusätzlich Konstitution bzw. Weisheit dazu.'],
                  ['Trefferpunkte (TP)',
                   'Auf Stufe 1 der höchste Wert des Trefferwürfels plus Konstitutionsmodifikator, danach je Stufe '
                   'der Wurf plus Konstitutionsmodifikator.'],
                  ['Initiative',
                   'Geschicklichkeitsmodifikator; die App würfelt sie beim Kampfbeginn.'],
                  ['Angriffsbonus',
                   'Übungsbonus plus Stärke (Nahkampf) oder Geschicklichkeit (Fernkampf und Finesse-Waffen), dazu '
                   'magische Boni.'],
                  ['Zauber-SG',
                   '8 plus Übungsbonus plus Zauberattribut: So schwer ist es, deinen Zaubern zu widerstehen.'],
                  ['Zauberangriff',
                   'Übungsbonus plus Zauberattribut.'],
                  ['Passive Wahrnehmung',
                   '10 plus Wahrnehmungsbonus.'],
                  ['Bewegung',
                   'Vom Volk, 7,5 bis 10,5 m; manche Merkmale und Zauber ändern sie.']]),
        ('h', 'Lebenspunkte, Erfahrung und Zustände'),
        ('list', ['**−** und **+** ändern die TP um 1. Tippst du auf die TP-Anzeige, gibst du einen Betrag ein: '
                  'Schaden, Heilung oder temporäre TP.',
                  '**EP** trägt Erfahrungspunkte ein. Reichen sie für die nächste Stufe, zeigt die App das an.',
                  '**Keine Zustände** öffnet die Zustände (z. B. vergiftet, liegend, verängstigt) mit ihren Regeln.',
                  'Bei 0 TP erscheint **Todesrettungswurf**: drei Erfolge stabilisieren, drei Fehlschläge sind tödlich.']),
        ('h', 'Würfeln'),
        ('p', 'Unter **W20-Würfe mit** stellst du Normal, Vorteil oder Nachteil ein. Antippen eines Rettungswurfs, '
              'einer Fertigkeit oder der Initiative würfelt sofort mit deinen Boni. **Angriff würfeln** und '
              '**Schaden würfeln** nutzen die ausgerüstete Waffe; **Würfeln** öffnet einen freien Würfelbecher.'),
        ('h', 'Fähigkeiten und Klassenwahlen'),
        ('img', 'phone_class_choices', 'Klassenwahlen: Offenes antippen und übernehmen.'),
        ('p', 'Unter **Fähigkeiten** stehen alle Merkmale von Volk, Klasse und Unterklasse. Ganz oben ist der Knopf '
              '**Klassenwahlen**: Er zeigt Unterklasse, Kampfstil, Expertise, Metamagie, Invokationen und andere '
              'Wahlen. Steht dort „offen – jetzt wählen“, fehlt noch etwas – etwa bei älteren Spielständen.'),
        ('h', 'Volksmerkmale'),
        ('p', 'Die Merkmale deines Volks stehen mit „Volk:“ unter den Fähigkeiten. Was die App ausrechnet, steht dabei:'),
        ('list', ['**Hügelzwerge**: +1 maximale TP je Stufe. **Zwerge** und **robuste Halblinge**: Vorteil bei '
                  'Rettungswürfen gegen Gift und Resistenz gegen Giftschaden.',
                  '**Halblinge**: Glückspilz würfelt eine gewürfelte 1 einmal neu (Angriff, Rettungswurf, '
                  'Todesrettungswurf, Initiative). Tapfer gibt Vorteil gegen Verängstigung.',
                  '**Elfen** und **Halbelfen**: Vorteil gegen Bezauberung, der Zauber Schlaf wirkt nicht. **Gnome**: '
                  'Vorteil bei Rettungswürfen auf Intelligenz, Weisheit und Charisma gegen Magie.',
                  '**Halborks**: einmal pro langer Rast bei 0 TP mit 1 TP stehen bleiben; kritische Nahkampftreffer '
                  'würfeln einen Waffenwürfel mehr.',
                  '**Drachenblütige**: Die Abstammung bestimmt Resistenz und Odemwaffe. Die Odemwaffe steht als Aktion '
                  'unter **Fähigkeit** auf der Karte und kommt nach jeder Rast zurück.',
                  '**Tieflinge**, **Dunkelelfen**, **Waldgnome** und **Hochelfen** bekommen ihre Zauber aus dem Volk '
                  'automatisch (mit „Volk“ markiert). Zauber mit Grad wirken sie einmal pro langer Rast ohne Zauberplatz.']),
        ('h', 'Inventar, Ausrüstung und Währung'),
        ('list', ['**Gegenstand aus Katalog** fügt Waffen, Rüstungen, Tränke und magische Gegenstände mit ihren Regeln hinzu.',
                  '**Eigener Gegenstand** legt etwas Freies an.',
                  'Angelegte Rüstung und Schilde rechnet die App in die RK ein, die Waffe in Angriff und Schaden.',
                  '**Währung** verwaltet Kupfer-, Silber-, Elektrum-, Gold- und Platinmünzen.']),
        ('h', 'Zauber und Rasten'),
        ('img', 'phone_spells', 'Das Zauberfenster mit Zauberplätzen.'),
        ('p', '**Zauber** zeigt bekannte und vorbereitete Zauber, Zaubertricks und die freien Zauberplätze je Grad. '
              '**Rast** bietet die kurze Rast (Trefferwürfel ausgeben, Merkmale wie Zweite Luft oder Ki kommen zurück) '
              'und die lange Rast (alle TP, Zauberplätze und die Hälfte der Trefferwürfel).'),
        ('p', '**Speichern** sichert den Helden. **Info** zeigt Hintergrund und Persönlichkeit, **Fertigkeiten** alle '
              'Fertigkeiten mit Übung und Expertise.'),
        ('p', '**Notizen** nimmt freie Notizen zu deinem Helden auf: Namen, Hinweise, offene Aufträge. **Als PDF** '
              'erstellt den ganzen Charakterbogen zum Ausdrucken oder Weitergeben – mit Bild, Kampfwerten, Attributen, '
              'Fertigkeiten, Angriffen, Zaubern, Merkmalen, Ausrüstung, Persönlichkeit und Notizen. Am PC landet er unter '
              '**Dokumente › DnD Lokal** und öffnet sich gleich; auf dem Handy wählst du den Speicherort.'),
        ('tip', 'Spielst du in einer Sitzung, verwaltet die Spielleitung deinen Spielstand: Stufe und Grundwerte änderst '
                'du dann nicht selbst; dein Bogen bekommt jede Änderung vom DM automatisch.'),
    ]},
    {'title': 'Stufenaufstieg und Mehrfachklassen', 'blocks': [
        ('p', 'Reichen die Erfahrungspunkte, öffnet **Stufenaufstieg** im Charakterbogen den Aufstieg. In einer '
              'Sitzung macht das die Spielleitung für dich.'),
        ('img', 'pc_level_up', 'Der Stufenaufstieg: Klasse wählen, neue Merkmale ansehen, Wahlen treffen.'),
        ('steps', ['Oben wählst du die Klasse. Normalerweise steigt deine Klasse; du kannst aber auch eine **neue Klasse** '
                   'beginnen (Mehrfachklassen).',
                   'Darunter siehst du den TP-Zuwachs (der Trefferwürfel ist schon gewürfelt) und die neuen Merkmale.',
                   'Alle Wahlen der Stufe stehen zum Antippen da: Unterklasse, Kampfstil, Expertise, Metamagie, '
                   'Schreckensinvokationen und mehr. Fehlt eine Wahl, sagt die App welche.',
                   'Auf bestimmten Stufen (meist 4, 8, 12, 16 und 19) verteilst du zwei Attributspunkte oder nimmst '
                   'stattdessen ein Talent.',
                   '**Zauber auswählen** lernt neue Zauber, falls die Klasse welche bekommt.',
                   'Bestätigen – fertig.']),
        ('h', 'Mehrfachklassen'),
        ('p', 'Für eine zweite Klasse brauchst du in den Hauptattributen beider Klassen mindestens 13. Ist das nicht '
              'erfüllt, steht die Klasse mit „nicht möglich“ in der Liste. Die neue Klasse bringt Trefferwürfel und '
              'einen Teil ihrer Übungen mit. Zauberplätze rechnet die App nach der Tabelle für Mehrfachklassen.'),
    ]},
    {'title': 'Gemeinsam spielen – der Überblick', 'blocks': [
        ('p', 'Eine Runde braucht ein Gerät für die Spielleitung und für jeden Spieler ein Handy (oder ein anderes '
              'Gerät). Alle müssen im **selben WLAN** sein. Die Spielleitung startet eine Sitzung, die Spieler treten mit '
              'einem Code oder QR-Code bei und bringen ihren Charakter mit.'),
        ('pair', 'pc_dm_spiel', 'phone_dm_spiel', 'DM Spiel: der Startpunkt für alle gemeinsamen Runden.'),
        ('list', ['**Probe-Abenteuer spielen**: eine fertige Karte mit Helden und Goblins – ideal zum Ausprobieren.',
                  '**Spiel als DM leiten**: Vorbereitetes laden oder neu anlegen, dann Spieler einladen.',
                  '**Spieler beitreten**: als Spieler einer Sitzung beitreten.',
                  '**Kampagnen & Spielabende**: Abenteuer vorbereiten und Abende planen. **Beispielkampagne '
                  'hinzufügen** legt eine von drei fertigen Kampagnen an (Die Schatten von Eichenfurt, Stufe 1–3; '
                  'Die Tiefen von Grauklamm, Stufe 3–5; Die Salzstraße, Stufe 2–4). Jeder Spielabend hat Karte, '
                  'Gegner, Vorlesetext, Aufgaben, wichtige Personen und einen Ausblick; alles lässt sich ändern. '
                  'Die Helden bringen die Spieler mit.',
                  '**Kartenwerkstatt**: Karten vorbereiten und wiederverwenden. In der Kartenbibliothek stehen zwölf '
                  '**Beispielkarten** (Gasthaus, Banditenlager, Gruft, Ritualhalle, Mine, Spinnenhöhle, '
                  'Zwergenschmiede, Wegstation, Oase, Grabanlage, Dorfplatz, Abwasserkanal); sie öffnen sich immer '
                  'als eigene Kopie.',
                  '**Sitzung laden** setzt einen gespeicherten Spielstand fort, **Sitzungsarchiv** enthält Notizen und '
                  'das Journal vergangener Abende.']),
        ('h', 'So funktioniert die Verbindung'),
        ('p', 'Die Spielleitung öffnet auf ihrem Gerät eine Sitzung im WLAN. Der QR-Code enthält die Adresse des '
              'Geräts und den Beitrittscode; nur wer den Code kennt, kommt hinein. Die Daten gehen direkt von Gerät zu '
              'Gerät und verlassen das WLAN nicht. Die Spielleitung verwaltet die Spielstände: Jede Änderung, etwa '
              'Schaden oder ein neuer Gegenstand, kommt sofort auf den Geräten der Spieler an.'),
        ('tip', 'Ohne Spielergeräte geht es auch: Die Spielleitung kann Helden als **Offline-Spieler** hinzufügen und '
                'deren Züge selbst ausführen – praktisch, wenn alle am selben Tisch auf einen Bildschirm schauen.'),
    ]},
    {'title': 'Spielleitung: Sitzung starten und einladen', 'blocks': [
        ('steps', ['**DM Spiel › Spiel als DM leiten** wählen.',
                   'Einen vorbereiteten Spielabend laden oder neu anlegen – mit oder ohne Karte.',
                   'Die Spielansicht öffnet sich. Im Reiter **Leitung** zeigt **Spieler einladen: QR-Code und '
                   'Beitrittscode** den QR-Code, den 16-stelligen Beitrittscode und die Adresse des Geräts.',
                   'Die Spieler scannen den Code oder tippen ihn ein. Die App zeigt dir jeden neuen Helden; mit '
                   '**Charakter übernehmen** nimmst du ihn in die Sitzung auf.']),
        ('img', 'pc_dm_invite', 'Spieler einladen: QR-Code, Beitrittscode und Adresse.'),
        ('p', 'Beitreten geht auch während der laufenden Sitzung. Verliert ein Spieler die Verbindung, bleibt sein Held '
              'erhalten und er kann einfach wieder beitreten.'),
        ('h', 'Kampagnen und Spielabende'),
        ('p', 'Unter **Kampagnen & Spielabende** legst du eine Kampagne an und planst Abende: Name und Termin, offene '
              'Aufgaben und geplanter Ablauf, Gegner und Karte. Am Abend startest du direkt **Mit Spielergeräten** oder '
              '**Ohne Netzwerk**.'),
        ('img', 'pc_prep', 'Einen Spielabend vorbereiten.'),
        ('pc', 'Findet kein Handy den PC, öffne im Einladungsfenster die **Verbindungshilfe**. Sie zeigt die Adressen '
               'des PCs und richtet mit **Windows-Freigabe einrichten** die Freigabe für das lokale Netzwerk ein '
               '(Windows fragt dabei einmal nach Administratorrechten).'),
    ]},
    {'title': 'Spielleitung: die Spielansicht', 'blocks': [
        ('p', 'Die Spielansicht hat drei Reiter: **Spiel** (Karte und Kampf), **Übersicht** (alle Helden und Gegner '
              'mit ihren Werten) und **Leitung** (Sitzung, Spieler, Gegner, Speichern, Archiv).'),
        ('img', 'pc_dm_game', 'Reiter Spiel: Initiativeleiste oben, Karte links, Figurenkarte und Aktionen rechts.'),
        ('h', 'Initiative und Züge'),
        ('p', 'Nach dem Laden einer Karte beginnt die **Aufstellung**: Du setzt die Helden auf ihre Felder. Die '
              'Spieler sehen die Karte erst, wenn du **Karte freigeben** tippst.'),
        ('p', 'Danach heißt der Knopf **Initiative würfeln** und startet den Kampf. Die Leiste oben zeigt die '
              'Reihenfolge; wer am Zug ist, ist gold umrandet. **Zug beenden** gibt an die nächste Figur weiter. '
              'Spieler führen ihre Züge selbst auf dem Handy aus; Gegner ziehen mit **Gegnerzug ausführen** oder '
              'automatisch, wenn **Gegner-KI automatisch** an ist.'),
        ('p', '**Überraschung:** Gegner, die die Helden beim Kampfbeginn noch nicht bemerkt haben, setzen ihren ersten '
              'Zug aus und haben bis dahin keine Reaktion. Wählst du beim Würfeln **Hinterhalt**, sind stattdessen die '
              'Helden überrascht.'),
        ('h', 'Licht und Dunkelheit'),
        ('p', 'Unter **Karte … › Licht** wählst du das Grundlicht: **Sonnenlicht**, **Hell** (wie bisher), '
              '**Dämmrig** oder **Dunkel**. Im Karteneditor steht derselbe Schalter unter den Einstellungen. Im Dunkeln '
              'sehen die Helden nur, was Fackeln, Laternen, Lagerfeuer, Wandfackeln, Feuerschalen und Lichtzauber '
              'erhellen, oder was in ihrer Dunkelsicht liegt. Schwach Sichtbares ist auf der Karte etwas dunkler.'),
        ('p', 'Spieler zünden ihre Fackel unter **Fähigkeit** an (Aktion), auch aus der Entdeckerausrüstung. Für '
              'Gegner tippst du die Figur an und wählst im Lichtmenü **Fackel anzünden**. Wer sein Ziel im Dunkeln '
              'nicht sieht, greift mit Nachteil an; wer selbst nicht zu sehen ist, mit Vorteil. Gegner mit Dunkelsicht '
              'bemerken Helden mit Fackel schon von Weitem. Magische Dunkelheit zeigt die Karte dir violett.'),
        ('h', 'Wetter'),
        ('p', 'Unter **Karte … › Wetter** schaltest du **Starken Wind** und **Starken Regen oder Schneefall** an und '
              'aus. Bei Wind haben Fernkampfangriffe mit Waffen Nachteil, Nebelwolke, Stinkende Wolke und Tödliche '
              'Wolke verwehen, und wer nur mit Flügeln fliegt, muss landen (über einem Abgrund stürzt er). Fliegen per '
              'Zauber geht weiter. Bei Regen ist alles leicht verschleiert: Wahrnehmung hat Nachteil, die passive '
              'Wahrnehmung sinkt um 5. Beide löschen Fackeln, Kerzen und Lampen. Laternen brennen weiter. Das Wetter '
              'steht in der Statuszeile und gilt auch auf den Geräten der Spieler.'),
        ('h', 'Hort'),
        ('p', 'Kämpfen die Helden im Hort eines Drachen (ausgewachsen oder uralt), eines Lichs, Vampirs, Mumienfürsten, '
              'Aboleths, Kraken oder einer Sphinx, tippst du **Karte … › Als Hort markieren**. Dann wirkt der Hort '
              'einmal pro Runde bei **Initiative 20** (nach allen mit 20) eine **Hortaktion**, nie zweimal '
              'hintereinander dieselbe. Ein Drachenhort bebt (Geschicklichkeit SG 15 oder liegend), speit sein '
              'Element (3W6, halb bei Erfolg) oder verwandelt den Boden in schwieriges Gelände. Ein Lich entzieht '
              'Leben, lässt Knochenhände festhalten oder verbreitet Grauen; die anderen Horte haben eigene Aktionen. '
              'Hortaktionen treffen nur Feinde des Hortherrn und gelten nur, solange er wach und kampfbereit auf der '
              'Karte steht. In der Statuszeile steht dann „Hort“.'),
        ('h', 'Die Figurenkarte'),
        ('p', 'Rechts oben steht die gewählte Figur mit Bild, TP-Balken, RK, Bewegung und Angriffen. Eine Figur wählst du '
              'durch Antippen auf der Karte, in der Initiativeleiste oder über **Figur wählen**. Darunter:'),
        ('list', ['**−5 TP**, **−1 TP**, **+1 TP**, **+5 TP** und **Betrag** (Schaden, Heilung, temporäre TP eintippen).',
                  '**Zustände** setzt und entfernt Zustände, **Inspiration** vergibt Inspiration.']),
        ('img', 'pc_dm_hp', 'TP ändern mit Betrag: Schaden, Heilen oder temporäre TP.'),
        ('h', 'Aktionen'),
        ('list', ['**Bewegen**: markiertes Feld antippen. Die App zeigt, wie weit die Figur noch kommt.',
                  '**Angreifen**: rot markierten Gegner antippen. Die App würfelt Angriff und Schaden mit allen Boni.',
                  '**Zauber**: Zauber und Grad wählen, dann Ziel oder Feld antippen. Ziele in Sicht und '
                  'Reichweite sind rot markiert; Wände und geschlossene Türen verdecken die Sicht.',
                  '**Fähigkeit**: Klassenmerkmale wie Kampfrausch, Zweite Luft, Göttlicher Schlag oder Tiergestalt, '
                  'dazu die Standardaktionen Spurt, Rückzug, Ausweichen, Helfen, Verstecken, Suchen und '
                  'Bereithalten.',
                  '**Gegenstand**: Tränke und Gegenstände einsetzen. **Benutzen**: Türen, Truhen und Hebel; grün '
                  'markiert ist, was die Figur gerade erreicht. Gibt es mehr als Öffnen, fragt ein Menü nach: '
                  'Schloss knacken, aufbrechen, zerschlagen und, nur für dich, ab- oder aufschließen.',
                  '**Platzieren** stellt Figuren auf. **Ansehen** markiert grün, was die gewählte Figur gerade sieht '
                  '(Truhe, Tür, Hebel …); Antippen sagt, was es ist. Mit „Regeln prüfen“ bleibt Geheimes verborgen, '
                  'ohne siehst du als Spielleitung alles, auch Fallen, Auslöser, Mimics und Truheninhalte.',
                  '**Regeln prüfen**: Ist es an, achtet die App auf Reichweite, Bewegung und Aktionen. Ausgeschaltet darf '
                  'die Spielleitung alles frei bewegen und auslösen.']),
        ('h', 'Weitere Werkzeuge im Reiter Leitung'),
        ('list', ['**Spieler einladen** und **Offline Spieler hinzufügen**.',
                  '**Gegner hinzufügen**: Monster aus der Liste wählen und auf die Karte stellen; Verbündete und '
                  'Neutrale sind möglich.',
                  '**Würfeln**: freie Würfe der Spielleitung.',
                  '**EP verteilen**: Erfahrungspunkte an die Gruppe; die App sagt, wer aufsteigen kann.',
                  '**Begegnung einschätzen**: wie gefährlich der laufende Kampf für die Gruppe ist, von sehr leicht '
                  'bis tödlich.',
                  '**Gruppenrast**: kurze oder lange Rast für alle Helden. Unter „Wache halten“ würfelt die '
                  'Spielleitung, ob die Rast in der Wildnis gestört wird; das Ergebnis sieht nur sie.',
                  '**Reise**: die Gruppe reist Tage über Land. Tempo, Stunden am Tag, Gelände, Landschaft, Nahrung '
                  'und Wasser einstellen; die App rechnet Strecke, Umwege, Gewaltmarsch, Rationen, Futtersuche und '
                  'Erschöpfung aus und schickt allen den Reisebericht. Zufallsbegegnungen mit Gegnervorschlägen stehen '
                  'nur im Bericht der Spielleitung.',
                  '**Freizeit**: Tage zwischen den Abenteuern für einen Helden nach dem anderen: ausruhen, herstellen, '
                  'Beruf ausüben, genesen, forschen oder eine Sprache oder ein Werkzeug lernen. Lebensstil und Kosten '
                  'zieht die App vom Geld ab.',
                  '**Verfolgungsjagd**: Helden und Gegner der Sitzung als Fliehende oder Verfolger einteilen, '
                  'Vorsprung und Gelände (Stadt oder Wildnis) wählen; dann läuft, spurtet oder gibt jeder in '
                  'Initiative-Reihenfolge auf.',
                  '**Optionale Regeln**: Varianten für den Kampf einzeln einschalten: Flankieren, Entwaffnen, '
                  'Überrennen, Durchschlüpfen und Massiver Schaden. Die Wahl bleibt auf deinem Gerät gespeichert und '
                  'gilt sofort für alle am Tisch.',
                  '**Sitzung speichern** sichert den Stand, **Ganze Sitzung beenden** schließt den Abend.',
                  '**Sitzungsarchiv und DM-Notizen**: Notizen und das vollständige Journal.']),
        ('p', 'Im Reiter Spiel zeigt **Ereignisse** die letzten Würfe und Aktionen.'),
        ('img', 'pc_dm_overview', 'Reiter Übersicht: alle Helden und Gegner mit ihren Werten.'),
        ('img', 'pc_dm_lead', 'Reiter Leitung: Spieler, Gegner, Würfel, Rast, Speichern und Archiv.'),
    ]},
    {'title': 'Karten bauen', 'blocks': [
        ('p', 'In der **Kartenwerkstatt** (DM Spiel) oder über **Karte … › Neue Karte im Editor erstellen** in der '
              'Spielansicht baust du eigene Level. Oben stehen nur **Zurück**, der Kartenname (antippen zum '
              'Umbenennen), **Mehr …** und **Speichern**. Links stehen die **Werkzeuge**: **Räume** (Raumvorlagen zum '
              'Stempeln), **Wände & Türen**, **Boden & Gelände** (Steinboden, Holz, Gras, Wasser, Geröll, Gruben …), '
              '**Gegenstände** (Möbel, Truhen, Fallen, Deko), **Gegner**, **Helden** (nur wenn es Helden zum '
              'Platzieren gibt), **Startfelder**, **Entfernen** und **Ansicht schieben**. Werkzeug wählen, dann auf die '
              'Karte tippen oder darüber ziehen.'),
        ('list', ['**Zurück** geht ohne Änderungen sofort zurück. Hast du etwas geändert, fragt der Editor: '
                  '**Speichern**, **Nicht speichern** (alles seit dem letzten Speichern wird verworfen) oder **Weiter '
                  'bearbeiten**. In der Sitzung heißt es **Speichern und ins Spiel übernehmen** oder **Verwerfen** – '
                  'dann bleibt die bisherige Karte.',
                  '**Mehr …** sammelt den Rest: **Kartengröße** (Zeilen × Spalten, fertige Größen von Klein 12 × 16 bis '
                  'Riesig 40 × 60 oder eigene Werte von 4 bis 100; die Karte wächst oder schrumpft unten und rechts, '
                  'vor dem Wegschneiden belegter Felder fragt der Editor), **Neue Karte** (fragt gleich nach der '
                  'Größe), **Neue Weltkarte**, **Karte öffnen** (Bibliothek mit den Beispielkarten), **Umbenennen**, '
                  '**Speichern unter** (als Kopie), **Karte für das Spiel prüfen**, Darstellung, Licht, **Bedienung** '
                  'und die **Profi-Ansicht** mit allen Zeichenwerkzeugen. Der Editor öffnet immer in der einfachen '
                  'Ansicht.',
                  '**Weltkarten**: Ein Atlas hat vier Stufen – **Welt**, **Regionen**, **Orte** und **Innenräume**. In '
                  'der Profi-Ansicht wechselt die Leiste **1 Welt … 4 Innenräume** zwischen ihnen. Ist die Karte eine '
                  'einzelne Kampfkarte, bietet **1 Welt** an, eine neue Weltkarte anzulegen (die Kampfkarte bleibt '
                  'eine eigene Karte).']),
        ('img', 'pc_map_editor', 'Der Karteneditor mit Werkzeugen, Vorlagen und Kartenbibliothek.'),
        ('list', ['**Rückgängig** und **Wiederholen** machen Schritte rückgängig.',
                  '**Prüfen** sucht Probleme, z. B. Figuren auf Wänden, fehlende Startfelder, Gegner ohne Spielwerte '
                  'oder Gegner, die die Helden nicht erreichen können.',
                  '**Gelände** malst du mit **Boden & Gelände** und einem Material: **Geröll**, **Schlamm**, **Dickicht** '
                  'und **Seichtes Wasser** sind schwieriges Gelände (doppelte Bewegung). **Tiefes Wasser** heißt '
                  'schwimmen und tauchen, **Grube** (3 m) und **Abgrund** (30 m) lassen stürzen. **Tiefer Schnee** und '
                  '**Glattes Eis** sind schwieriges Gelände, auf Eis droht Ausrutschen. **Dünnes Eis** bricht unter zu '
                  'viel Gewicht, darunter liegt **Eiskaltes Wasser**. Die Regeln rechnet die App im Spiel, „Ansehen“ '
                  'erklärt sie.',
                  '**Schlösser**: Unter **Wände & Türen** gibt es **Verschlossene Tür** und **Geheimtür**. Truhen und '
                  'andere Behälter schließt du schon beim Platzieren ab: Unter **Gegenstände** stellt der Knopf '
                  '**Schloss** auf offen, abgeschlossen oder abgeschlossen mit Giftnadel. Verschlossenes zeigt ein '
                  'kleines Schloss.',
                  '**Feldmenü**: Am PC mit Rechtsklick, sonst mit dem Feldtyp **Optionen** unter **Wände & Türen**. '
                  'Dort setzt du ein Feld zurück, machst eine Truhe zum '
                  'Mimic, bearbeitest den Inhalt, schließt ab und auf, legst eine Giftnadel ins Schloss, machst eine '
                  'Tür zur Geheimtür oder wählst bei einer Falle die **Fallenart**.',
                  '**Fallen** aus dem Grundregelwerk: **Einfache Falle** (2W6), **Giftpfeile**, **Fallnetz**, **Einstürzende '
                  'Decke**, **Feuerspeiende Statue** (stell eine Statue in die Nähe), **Rollende Kugel**, **Verborgene Grube** und '
                  '**Stachelgrube**. Unter **Gegenstände** wählt der Knopf **Fallenart**, welche Art du setzt. Die '
                  '**Steinfratze** (Wege & Gefahren) ist die Kugel der Vernichtung: ein schwarzes Maul, das alles '
                  'vernichtet, was hineingreift. Geheimtüren sehen für die Spieler wie Wand aus, du siehst sie mit '
                  'violettem Rand.',
                  '**Gefahren** (Wege & Gefahren): **Braunschimmel**, **Gelbschimmel**, **Grünschleim** (verborgen, '
                  'bis ihn jemand entdeckt) und **Spinnweben**. Sie blockieren kein Feld; Wege führen um sichtbare '
                  'Gefahren herum, wenn die Bewegung reicht.',
                  'Die Gruppe **Belagerung** enthält **Balliste**, **Kanone**, **Mangonel**, **Tribok**, den '
                  '**Hängenden Kessel** (begehbar; das Öl trifft die 2 × 2 Felder, deren linke obere Ecke er ist) und '
                  'den **Rammbock**.',
                  '**Speichern** legt die Karte ab; beim ersten Mal fragt der Editor nach einem Namen.',
                  'In der Sitzung öffnest du eine Karte mit **Karte … › Karte laden**, stellst die Helden auf und tippst '
                  '**Karte freigeben**. Was die Helden nicht sehen, bleibt für die Spieler im Nebel.']),
        ('pc', 'Mausrad vor: näher heran; mittlere Maustaste: Karte verschieben; **Einpassen** zeigt die ganze Karte.'),
        ('android', 'Mit zwei Fingern zoomen und verschieben; **Einpassen** zeigt die ganze Karte.'),
    ]},
    {'title': 'Tipps für Spielleitungen', 'blocks': [
        ('p', 'Ein paar Erfahrungen, die gerade die ersten Abende leichter machen.'),
        ('h', 'Vorbereiten'),
        ('list', ['Für den Anfang eignet sich eine **Beispielkampagne**: Karte, Gegner, Vorlesetext und Aufgaben '
                  'sind fertig, du änderst nur, was dir nicht gefällt.',
                  'Plane pro Abend ein bis drei Begegnungen. **Begegnung einschätzen** zeigt, wie gefährlich ein '
                  'Kampf für die Gruppe ist: „mittel“ fordert, „tödlich“ kann Helden kosten.',
                  'Prüfe neue Karten im Editor mit **Prüfen**: Er findet Figuren auf Wänden, fehlende Startfelder '
                  'und Gegner, die die Helden nicht erreichen können.',
                  'Halte Namen und Hinweise in den **DM-Notizen** fest; sie landen mit dem Journal im '
                  'Sitzungsarchiv.']),
        ('h', 'Am Spieltisch'),
        ('list', ['Erst aufstellen, dann **Karte freigeben**: So sehen die Spieler die Karte erst, wenn alle '
                  'Figuren stehen.',
                  'Lass die Gruppe frei erkunden und würfle die Initiative erst, wenn es ernst wird. Gegner, die '
                  'die Helden nicht bemerkt haben, sind beim Kampfbeginn überrascht.',
                  'Mit **Gegner-KI automatisch** ziehen die Gegner selbst. Wichtige Gegner steuerst du besser von '
                  'Hand, damit sie sich wie Persönlichkeiten verhalten.',
                  'Braucht eine Szene etwas Ungewöhnliches, schalte **Regeln prüfen** aus: Dann bewegst du Figuren '
                  'frei und änderst TP mit den Knöpfen und **Betrag** von Hand.',
                  'Passt ein Ergebnis nicht zur Geschichte, entscheidet ihr am Tisch. Die App rechnet, die '
                  'Spielleitung hat das letzte Wort.']),
        ('h', 'Nach dem Abend'),
        ('list', ['**EP verteilen** gibt allen Helden Erfahrungspunkte; die App sagt, wer aufsteigen kann. Den '
                  'Stufenaufstieg machst du in der Sitzung für die Spieler.',
                  '**Sitzung speichern** sichert den Stand; im **Sitzungsarchiv** setzt du den Abend später fort.',
                  'Zwischen zwei Abenden: **Freizeit** für Herstellen, Genesen oder Lernen, **Reise** für lange '
                  'Wege.']),
    ]},
    {'title': 'Als Spieler beitreten', 'blocks': [
        ('img', 'phone_player_lobby', 'Spieler beitreten: Charakter wählen, Code scannen oder eintippen.'),
        ('steps', ['**DM Spiel › Spieler beitreten** öffnen.',
                   '**Charakter auswählen**: den Helden wählen, mit dem du spielst.',
                   '**QR-Code mit Kamera scannen** – das füllt alles aus. Ohne QR-Code: die Sitzung unter **Verfügbare '
                   'DMs** antippen (oder die Adresse eintragen) und den 16-stelligen **Beitrittscode** eintippen.',
                   '**Verbinden**. Sobald die Spielleitung dich zulässt, öffnet sich dein Charakterbogen.']),
        ('android', 'Für den QR-Code fragt Android einmal nach der Kamera.'),
        ('pc', 'Am PC gibt es keinen Kamerascan: Sitzung unter **Verfügbare DMs** wählen oder Adresse eintragen und '
               'den Beitrittscode eintippen.'),
        ('img', 'phone_player_sheet', 'Der Spieler-Charakterbogen während einer Sitzung.'),
        ('p', 'Im Spieler-Charakterbogen siehst du deine Werte, würfelst Rettungswürfe und Fertigkeiten und öffnest '
              'Zauber und Inventar. **Karte anzeigen** wechselt zur Spielkarte, **Verbindung trennen** verlässt die Sitzung.'),
        ('tip', 'Klappt die Verbindung nicht, prüfe, ob beide Geräte im selben WLAN sind (nicht im Gäste-WLAN). Als '
                'letzte Möglichkeit kannst du die Adresse des DM-Geräts (IP:Port) von Hand eintragen.'),
    ]},
    {'title': 'Kämpfen auf der Karte (Spieler)', 'blocks': [
        ('img', 'phone_player_map', 'Die Spielerkarte auf dem Handy mit eigener Figurenkarte und Aktionen.'),
        ('p', 'Auf der Karte siehst du die Umgebung, soweit dein Held sie sieht. Unten steht deine **Figurenkarte** mit '
              'Bild, TP, RK, Bewegung und Angriffen, darunter die Aktionen. Bist du am Zug, zeigt die Statuszeile das an '
              'und **Bewegen** ist gleich aktiv.'),
        ('p', '**Erkunden**: Solange kein Kampf läuft (keine Initiative), bewegst du deine Figur frei: Feld antippen, '
              'und sie geht auf dem kürzesten Weg dorthin, ohne Grenze für die Bewegung. Türen öffnen sich unterwegs, '
              'Fallen und Gefahren wie Spinnweben oder Gelbschimmel wirken trotzdem, und Gegner sehen dich, wenn du in '
              'ihre Sicht kommst. Gelegenheitsangriffe gibt es erst im Kampf. Sobald die Spielleitung Initiative '
              'würfelt, gilt wieder die normale Zugreihenfolge.'),
        ('list', ['**Bewegen**: ein markiertes Feld antippen; die Figur läuft hin. Bewegung kannst du über den Zug verteilen.',
                  '**Angreifen**: einen rot markierten Gegner antippen. Dann **Angriff automatisch würfeln** oder deine '
                  'eigenen Würfelergebnisse eintragen. Optionen wie Göttlicher Schlag, Rücksichtsloser Angriff oder '
                  'Inspiration erscheinen im selben Fenster, sobald dein Held sie hat.',
                  '**Zauber**: Zauber und Grad wählen, dann das Ziel antippen. Ziele in Sicht und Reichweite sind rot '
                  'markiert. Bei Segen und Schild des Glaubens tippst '
                  'du einen Verbündeten an; Segen nimmt bis zu drei, die diesem Feld am nächsten stehen. Zauber nur auf '
                  'dich selbst (Verschwimmen, Spiegelbild, Göttliche Gunst, Falsches Leben) brauchen kein Ziel, bei '
                  '**Nebelschritt** tippst du das freie Feld an, auf das du dich teleportierst. Alle bekannten Zauber '
                  'stehen in der Liste: Zauber ohne Kartenwirkung (z. B. Federfall, Identifizieren) kosten Zauberplatz '
                  'und Aktion, was sie bewirken, beschreibt die Spielleitung. **Ritual** wirkt ohne Zauberplatz, aber '
                  'nur außerhalb des Kampfs. Reaktionszauber wie Gegenzauber und Federfall gehen auch im Zug eines '
                  'anderen.',
                  '**Fähigkeit**: Klassenmerkmale. Die Liste zeigt, ob etwas eine Aktion oder Bonusaktion kostet, wie oft es '
                  'noch geht und warum ein Eintrag gesperrt ist. Dort stehen auch Helfen, Verstecken, Suchen und '
                  'Bereithalten.',
                  '**Gegenstand**: z. B. einen Heiltrank trinken. **Benutzen**: Türen öffnen, Truhen durchsuchen, '
                  'entdeckte Fallen mit Diebeswerkzeug entschärfen; grün markiert ist, was neben dir liegt.',
                  '**Zug beenden**, wenn du fertig bist.']),
        ('pair', 'phone_player_attack', 'phone_player_features',
         'Angreifen: automatisch würfeln oder eigene Würfel eintragen (links). Fähigkeiten mit Aktionsart, Kosten '
         'und verbleibenden Nutzungen (rechts).'),
        ('h', 'Zaubern mit Metamagie'),
        ('img', 'phone_player_spells', 'Das Zauberfenster mit Metamagie.'),
        ('p', 'Zauberer sehen im Zauberfenster ihre Metamagie mit den Kosten in Zauberpunkten. '
              'Beim **Doppelten Zauber** tippst du nach dem ersten ein zweites Ziel an.'),
        ('h', 'Bei 0 Lebenspunkten'),
        ('p', 'Fällt dein Held auf 0 TP, ist er bewusstlos. In deinem Zug würfelst du Todesrettungswürfe; Heilung bringt '
              'ihn sofort zurück.'),
    ]},
    {'title': 'Das lebendige Charakterbild', 'blocks': [
        ('p', 'Das Bild auf dem Abenteurerausweis und auf der Figurenkarte lebt: Wie das Gesicht in Doom dreht die '
              'Figur den Kopf nach links und rechts, blinzelt und atmet. Je weniger Lebenspunkte sie hat, desto mitgenommener sieht sie aus. '
              'Auch menschenähnliche Gegner wie Goblins, Orks oder Banditen haben so ein Bild.'),
        ('img', 'portrait_strip', 'Zwei Beispielfiguren in allen Zuständen – so ändert sich das Bild im Spiel.'),
        ('list', ['Über 80 % TP: unverletzt. Danach Kratzer, Platzwunde und Veilchen, später mehr Blut, blasse Haut und '
                  'gerötete Augen. Schwer verletzt atmet die Figur schneller und blickt sich nervös um.',
                  '**Schaden**: Das Gesicht verzieht sich, das Bild wackelt und blitzt rot auf.',
                  '**Heilung**: Die Figur lächelt, grüne Funken leuchten.',
                  '**Angriff und Zauber**: zornige Augenbrauen, gefletschte Zähne, das Bild rückt kurz vor.',
                  '**0 TP**: Augen geschlossen, graue Haut, die Figur liegt still.']),
    ]},
    {'title': 'Regeln, die die App für dich rechnet', 'blocks': [
        ('p', 'Die App kennt die freien Grundregeln (SRD 5.1) und rechnet sie im Spiel aus. Dieses Kapitel ist zum '
              'Nachschlagen: Es sagt, was die App wie rechnet. Neu bei D&D? Dann lies zuerst das Kapitel '
              '„D&D-Grundbegriffe“.'),
        ('h', 'Angriff, Schaden und Rettungswürfe'),
        ('list', ['Angriffe mit Übungsbonus, Attribut, Waffe, magischen Boni, Kampfstil und Vorteil/Nachteil; '
                  'kritische Treffer verdoppeln die Schadenswürfel.',
                  'Rettungswürfe, Konzentration (Rettungswurf bei Schaden), Resistenzen und Immunitäten.',
                  'Packen und Stoßen statt eines Angriffs.',
                  'Gelegenheitsangriffe: Wer die Nahkampfreichweite eines Gegners verlässt, wird einmal '
                  'angegriffen (Reaktion, die App würfelt). **Rückzug** (Aktion; Schurken und Mönche auch als '
                  'Bonusaktion) verhindert das für den ganzen Zug.',
                  'Kampf mit zwei Waffen: Eine leichte Nahkampfwaffe kommt im Inventar mit **2. Hand** in die '
                  'zweite Hand. Nach dem Angriff gibt es unter **Fähigkeit** den Bonusangriff **Zweitwaffe**, ohne '
                  'Attributsbonus auf den Schaden (mit dem Kampfstil mit).',
                  'Deckung: Wände, Figuren und Möbel zwischen Angreifer und Ziel geben +2 (halbe) oder +5 '
                  '(Dreiviertel) auf RK und Geschicklichkeitsrettungswürfe.',
                  'Kampfstil Schutz: Ein Held mit Schild legt per Reaktion Nachteil auf Angriffe gegen Verbündete '
                  'neben sich.',
                  'Standardaktionen unter **Fähigkeit**: **Helfen** lenkt einen Gegner neben dir ab, der nächste '
                  'Angriff eines Verbündeten gegen ihn hat Vorteil. **Verstecken** würfelt Heimlichkeit gegen die '
                  'passive Wahrnehmung der Gegner und geht nur, wo dich kein Gegner deutlich sieht (Deckung, '
                  'Dunkelheit, außer Sicht); Schurken ab Stufe 2 verstecken sich auch als Bonusaktion. Versteckt '
                  'greifst du mit Vorteil an, Angriffe gegen dich haben Nachteil. Das endet, wenn du angreifst, '
                  'zauberst oder ein Gegner dich ohne Deckung sieht. **Suchen** würfelt Wahrnehmung und findet '
                  'verborgene Fallen bis 9 m, Geheimtüren und Versteckte in Sicht; Giftnadeln in Schlössern '
                  'daneben findet ein Wurf auf Nachforschungen gegen SG 20. Mit **Bereithalten** greifst du einen '
                  'Gegner mit deiner Reaktion an, sobald er bis zu deinem nächsten Zug in die Reichweite deiner '
                  'Waffe kommt.',
                  'Schleichen: Sind alle Helden versteckt und leise genug, bemerken Gegner sie nicht, auch wenn '
                  'sie in Sicht sind. So beginnt der Kampf mit Überraschung. Gegner, die keinen Helden sehen, '
                  'gehen auf Versteckte zu und suchen sie.']),
        ('h', 'Völker, Klassen und Zustände'),
        ('list', ['Volksmerkmale wie Glückspilz, Feenblut, Zwergische Zähigkeit, Unerbittliche Ausdauer und die '
                  'Odemwaffe der Drachenblütigen.',
                  'Klassenmerkmale und Unterklassen aller zwölf Klassen, z. B. Kampfrausch, Hinterhältiger '
                  'Angriff, Göttlicher Schlag, Ki, Metamagie, Tiergestalt und Schreckensinvokationen.',
                  'Zustände mit ihren Folgen, z. B. liegend (Nahkampf mit Vorteil), vergiftet, gelähmt, '
                  'verängstigt (nur solange die Quelle zu sehen ist) und Erschöpfung (ab Stufe 4 halbe maximale '
                  'TP).']),
        ('h', 'Zauber'),
        ('list', ['Zauberplätze, auch für Mehrfachklassen, und Paktmagie, die nach kurzer Rast zurückkommt.',
                  'Wirkzeit, Reichweite, Komponenten, Dauer, Konzentration und Ritual aller 319 Zauber der '
                  'Grundregeln. Rituale (Barde, Kleriker, Druide, Magier) kosten keinen Zauberplatz und dauern 10 '
                  'Minuten länger. Zauber mit Wirkzeit 1 Minute, z. B. Elementar herbeizaubern oder Regenerieren, '
                  'wirkst du im Kampf über 10 Runden: Jede Runde kostet die Aktion, und bricht die Konzentration, '
                  'schlägt der Zauber fehl, ohne den Zauberplatz zu verbrauchen. Längere Wirkzeiten gehen nur '
                  'außerhalb des Kampfs.',
                  'Zauber mit Kartenwirkung, z. B. Magierrüstung, Hast (doppelte Bewegung, +2 RK, unter '
                  '**Fähigkeit** eine zusätzliche Aktion; endet Hast, setzt das Ziel einen Zug aus), Verlangsamen, '
                  'Unsichtbarkeit (endet beim Angreifen oder Zaubern), Spiegelbild, Heldenmut, Magische Waffe und '
                  'Zeichen des Jägers. **Schild** wirkt die App von selbst als Reaktion, wenn ein Angriff nur '
                  'knapp trifft und noch ein Zauberplatz frei ist.',
                  'Mächtige Angriffs- und Kontrollzauber bis Grad 9: Kettenblitz springt auf weitere Gegner, '
                  'Eissturm und Flammenschlag machen zwei Schadensarten, Machtwort: Tod und Machtwort: Betäubung '
                  'wirken ohne Rettungswurf bis zu einer TP-Grenze, Göttliches Wort nach den TP des Ziels. '
                  'Phantastischer Mörder, Seltsam und Schwarze Tentakel schaden bei jedem misslungenen '
                  'Rettungswurf am Zugende, Fleisch zu Stein versteinert nach drei Fehlschlägen, Auflösen lässt '
                  'Besiegte zu Staub zerfallen, Windstoß und Donnerwelle stoßen weg.',
                  'Zauberflächen bleiben farbig auf der Karte liegen: Tödliche Wolke, Insektenplage, Brandwolke, '
                  'Stinkende Wolke, Graupelsturm, Netz, Schwarze Tentakel, Mondstrahl, Flammende Kugel und die '
                  'Geisterwächter, die den Kleriker begleiten. Sie wirken zu Zugbeginn, beim ersten Betreten im '
                  'Zug oder am Zugende, wie im Zauber beschrieben, und enden mit der Konzentration.',
                  'Zauber weiterführen: Mondstrahl und Flammende Kugel verschiebst du, Blitz herbeirufen, '
                  'Sonnenstrahl, Augenbiss, Windstoß und Geisterwaffe wirkst du erneut, Metall erhitzen trifft '
                  'dasselbe Ziel noch einmal. Das steht in späteren Zügen unter **Fähigkeit** und kostet keinen '
                  'Zauberplatz.',
                  'Heilung und Schutz: Heilung, Massenheilung, Regenerieren, Beistand (mehr maximale TP), Kleine '
                  'und Mächtige Wiederherstellung, Wiederbeleben (ein toter Held kehrt mit 1 TP zurück), '
                  'Todesschutz, Leuchtfeuer der Hoffnung, Rindenhaut, Steinhaut, Bewegungsfreiheit, Schutzbund, '
                  'Heiligtum (wer angreifen will, braucht erst einen Weisheitsrettungswurf), Schutz vor Bösem und '
                  'Gutem, Heilige Aura, Voraussicht und Resistenz. Bei Schutz vor Energie und Feuerschild wählst '
                  'du beim Wirken die Schadensart bzw. warm oder kalt. Gebet der Heilung dauert 10 Minuten und '
                  'geht nur außerhalb des Kampfs.',
                  'Schlösser: **Klopfen** öffnet ein verschlossenes Schloss in bis zu 18 m (und ist laut). '
                  '**Arkanes Schloss** verschließt eine Tür oder Truhe neben dir: SG +10 zum Knacken und '
                  'Aufbrechen, nur du gehst ungehindert hindurch. Klopfen hebt es auf.',
                  'Kampfverstärkungen: Verderben (−1W4 auf Angriffe und Rettungswürfe von bis zu drei Gegnern), '
                  'Wahrer Schlag, Shillelagh, Vergrößern/Verkleinern (Verbündete ohne Rettungswurf), Mächtige '
                  'Unsichtbarkeit (endet nicht beim Angreifen), Langschritt, Fliegen (über Fallen hinweg), '
                  'Beschleunigter Rückzug (Spurt als Bonusaktion), Blinzeln, Zeichen des Richtens und '
                  'Dimensionstor (auch außer Sicht). Die Flammenklinge rufst du als Bonusaktion herbei und greifst '
                  'unter **Fähigkeit** mit ihr an, schon im selben Zug. Beim Fluch wählst du die Wirkung. '
                  '**Höllischer Tadel** wirkt die App von selbst als Reaktion, wenn ein Gegner den Helden '
                  'verletzt.',
                  'Kontrolle: Nebelwolke (niemand sieht hinein oder hindurch, auch nicht mit Dunkelsicht), Stille '
                  '(darin kann niemand zaubern), Gefühle besänftigen, Magie bannen (auf eine Figur oder ein Feld; '
                  'höhere Zauber nur mit einem Wurf), Verwirrung (W10 zu Beginn jedes Zugs), Verbannung, '
                  'Verwandlung (das Ziel wird zum harmlosen Tier, bis es Schaden nimmt), Tier/Person/Monster '
                  'beherrschen (das Ziel kämpft für die Helden und würfelt bei jedem Schaden neu), Labyrinth, '
                  'Böses und Gutes bannen. Ebenenwechsel und Einkerkerung schicken einen Gegner endgültig aus dem '
                  'Kampf.',
                  'Beschwörungen: Tiere herbeizaubern, Niedere Elementare herbeizaubern, Waldwesen herbeizaubern, '
                  'Elementar herbeizaubern, Fee herbeizaubern, Himmlische herbeizaubern, Riesige Insekten, '
                  'Gegenstände beleben, Tote beleben, Untote erschaffen, Ross finden, Vertrauten finden, '
                  'Phantomross und Treuer Hund. Die Kreatur wählst du beim Wirken, dann tippst du das Zielfeld an. '
                  'Die Kreaturen erscheinen als Verbündete auf freien Feldern daneben und handeln in der '
                  'Initiative direkt nach dir; die Gegner-KI führt ihre Züge. Endet die Konzentration, '
                  'verschwinden sie. Beschworene Kreaturen lassen keine Beute fallen und geben keine '
                  'Erfahrungspunkte. Der Glaubenswächter verbrennt Gegner in seiner Nähe, bis er 60 Schaden '
                  'verteilt hat. Arkanes Schwert und Arkane Hand greifen beim Wirken an und danach unter '
                  '**Fähigkeit** als Bonusaktion.',
                  'Wände und Gelände: Feuerwand, Dornenwand, Klingenschranke, Windwall, Kraftwand, Steinwand, '
                  'Eiswand, Prismatische Wand, Stachelwuchs und Erdbeben. Eine Wand verläuft quer zur Linie von '
                  'dir zum angetippten Feld. Feuer-, Dornen- und Klingenwände verletzen, wer hineingeht oder dort '
                  'seinen Zug beendet oder beginnt; Stachelwuchs verletzt bei jedem Feld, das man sich darin '
                  'bewegt. Die Windwall lenkt Fernkampfangriffe ab. Kraftwand sperrt den Weg, man sieht aber '
                  'hindurch; Stein-, Eis- und Prismatische Wand sind echte Mauern. Felder, auf denen Figuren '
                  'stehen, bleiben frei. Schweben, Schwerkraft umkehren, Elastische Kugel und Kraftkäfig halten '
                  'Figuren fest; in der Kugel kann niemand angreifen oder angegriffen werden. Im Antimagischen '
                  'Feld kann niemand zaubern.',
                  'Zeit, Ebenen und Schutz: Mit Zeitstopp bist du nach **Zug beenden** gleich noch einmal am Zug '
                  '(1W4+1 Züge), bis du eine andere Kreatur angreifst oder verzauberst. Ätherischsein macht dich '
                  'unangreifbar, du greifst aber auch niemanden an; beenden kannst du es unter **Fähigkeit**. '
                  'Gasförmige Gestalt, Gedankenleere, Fähigkeit verbessern und Heldenmahl verstärken Verbündete. '
                  'Die Kugel der Unverwundbarkeit hält schwächere Zauber von außen ab, der Sturm der Vergeltung '
                  'macht taub und lässt danach Säure regnen. Tote erwecken, Wiederauferstehung, Wahre '
                  'Wiederauferstehung und Reinkarnation dauern eine Stunde und gehen deshalb nur außerhalb des '
                  'Kampfs.']),
        ('h', 'Monster'),
        ('list', ['Monster kämpfen nach ihrem Werteblock aus dem SRD: Ghulklauen lähmen (Elfen sind immun), Wölfe '
                  'werfen um, Würgeschlangen packen und umschlingen, Spinnen vergiften, Drachenbisse machen '
                  'zusätzlichen Feuerschaden. Gepackte kommen mit einem Stärkewurf am Zugende frei, oder wenn der '
                  'Packende weg, außer Gefecht oder zu weit entfernt ist.',
                  'Drachen und andere Schreckgestalten haben **Furchterregende Präsenz**: Jeder Held würfelt '
                  'einmal auf Weisheit, sonst ist er verängstigt. **Legendäre Monster** wie Drachen und Liche '
                  'führen am Ende der Züge anderer legendäre Aktionen aus, drei pro Runde (z. B. Schwanzangriff, '
                  'Flügelschlag).',
                  'Zaubernde Monster wie Magier, Liche und Kultisten wirken ihre Zauber aus dem Werteblock, mit '
                  'eigenen Zauberplätzen, und zielen so, dass sie keine Verbündeten treffen. Magier wirken '
                  '**Schild** als Reaktion. **Gegenzauber** geht in beide Richtungen: Ein Monster mit Gegenzauber '
                  'kontert Heldenzauber ab Grad 3, ein Held mit Gegenzauber und freiem Platz ab Grad 3 kontert '
                  'Monsterzauber von selbst (Reaktion, bis 18 m, Sicht nötig).']),
        ('h', 'Fallen, Schlösser und Gefahren'),
        ('list', ['Verborgene Fallen: Ist die passive Wahrnehmung hoch genug, bemerkt ein Held eine Falle neben '
                  'sich von selbst und bleibt davor stehen. Entdeckte Fallen sehen alle Spieler, und Figuren '
                  'laufen um sie herum, wenn die Bewegung reicht. Druckplatten und Gruben blockierst du mit einem '
                  'Eisenkeil (**Benutzen**, Aktion, gelingt immer). Stolperdrähte (Fallnetz, Einstürzende Decke) '
                  'und die einfache Falle entschärfst du mit Diebeswerkzeug (Geschicklichkeit gegen SG 15, '
                  'Aktion); ohne Werkzeug geht es mit einer Klinge, aber mit Nachteil. Ein Stolperdraht schnappt '
                  'bei jedem Fehlschlag zu, andere Fallen erst, wenn du um 5 oder mehr verfehlst.',
                  'Die Fallen im Einzelnen: **Giftpfeile** treffen bis zu vier Figuren in der Nähe (+8, 1W4 Stich, '
                  'dazu Konstitution SG 15 oder 2W10 Gift). Das **Fallnetz** fängt alle auf 2 × 2 Feldern; wer '
                  'einen Stärkewurf SG 10 verfehlt, liegt am Boden. Gefangene befreien sich oder einen Verbündeten '
                  'mit **Benutzen** › **Aus dem Netz befreien** (Aktion, Athletik SG 10); Gegner versuchen es am '
                  'Ende ihres Zuges. Die **Einstürzende Decke** trifft 3 × 3 Felder (Geschicklichkeit SG 15, 4W10 '
                  'Wucht, halb bei Erfolg) und hinterlässt Geröll. Die **Feuerspeiende Statue** speit einen Kegel '
                  'aus der nächsten Statue (Geschicklichkeit SG 13, 4W10 Feuer); **Magie bannen** auf die Statue '
                  '(SG 13) legt sie still. Die **Rollende Kugel** rollt in Laufrichtung (Geschicklichkeit SG 15, '
                  'sonst 10W10 Wucht und liegend) und bleibt am Ende als Felsbrocken liegen. In der '
                  '**Stachelgrube** kommen 2W10 Stich zum Sturz dazu.',
                  '**Giftnadel**: Manche Schlösser verbergen eine Nadel. Misslingt das Knacken oder bricht jemand '
                  'das Schloss auf, sticht sie zu (1 Stich und 2W10 Gift, Konstitution SG 15, sonst eine Stunde '
                  'vergiftet). Eine gefundene Nadel entschärfst du mit **Benutzen** (Diebeswerkzeug, SG 15).',
                  '**Geheimtüren** sind für die Spieler Wand, bis jemand sie findet: mit **Suchen** oder, direkt '
                  'daneben, mit passiver Wahrnehmung (SG 15). Danach sind sie normale Türen.',
                  '**Steinfratze**: **Untersuchen** würfelt Arkane Kunde gegen SG 20 und verrät, was das Maul ist. '
                  '**Hineingreifen** kostet 4W10 Energieschaden.',
                  'Schlösser: Verschlossene Türen halten auf, verschlossene Truhen geben nichts heraus. '
                  '**Benutzen** öffnet dann ein Menü. **Schloss knacken** braucht Diebeswerkzeug und würfelt '
                  'Geschicklichkeit, **Aufbrechen** würfelt Athletik, beides gegen den SG des Schlosses (meist 15) '
                  'und kostet eine Aktion. **Zerschlagen** ist ein Waffenangriff gegen den Gegenstand: Holz hat RK '
                  '15, Stein 17, Eisen 19; eine Tür hält 18 TP aus, eine Truhe 10. Gift und psychischer Schaden '
                  'wirken nicht. Bei 0 TP ist die Tür zerbrochen und lässt sich nicht mehr schließen, aus einer '
                  'zerschlagenen Truhe fällt der Inhalt heraus. Auch Tische, Stühle, Fässer und Kisten lassen sich '
                  'so wegräumen. „Ansehen“ zeigt bei Verschlossenem und Beschädigtem RK und TP.',
                  'Gefahren im Dungeon: **Braunschimmel** entzieht Wärme. Wer sich ihm auf 1,5 m nähert (einmal je '
                  'Zug) oder seinen Zug dort beginnt, würfelt Konstitution SG 12 gegen 4W10 Kälte (halb bei '
                  'Erfolg). Mehrere Felder davon wirken zusammen nur einmal. Feuer in seiner Nähe lässt ihn um bis '
                  'zu drei Felder in Richtung des Feuers wuchern, Kälte vernichtet ihn. **Gelbschimmel** stößt '
                  'Sporen aus, wenn jemand sein Feld betritt: Alle bis 1,5 m würfeln Konstitution SG 15, sonst '
                  '2W10 Gift und eine Minute vergiftet, mit 1W10 Gift zu Beginn jedes Zugs und einem neuen '
                  'Rettungswurf am Zugende. Feuer vernichtet ihn. **Grünschleim** fällt von der Decke auf den '
                  'Nächsten darunter (wer ihn entdeckt hat, weicht mit Geschicklichkeit SG 10 aus) und ätzt 1W10 '
                  'Säure, danach zu Beginn jedes Zugs wieder, bis ihn jemand mit **Benutzen** › **Grünschleim '
                  'abkratzen** entfernt (Aktion, auch bei einem Verbündeten daneben) oder Feuer, Kälte oder '
                  'gleißendes Licht ihn treffen. Entdecken: Wahrnehmung SG 15. **Spinnweben** sind schwieriges '
                  'Gelände; wer hineingerät oder seinen Zug darin beginnt, würfelt Geschicklichkeit SG 12, sonst '
                  'festgesetzt. Befreien wie beim Fallnetz (Stärke SG 12), Feuer verbrennt sie, zerschlagen geht '
                  'auch (RK 10, 15 TP). Spinnen bleiben nicht hängen.',
                  '**Belagerungsgerät** bedienst du mit **Benutzen** daneben. Ein Geschütz muss vor jedem Schuss '
                  '**geladen** und **gezielt** werden, dann **feuert** es; jeder Schritt kostet eine Aktion, beim '
                  'Mangonel und Tribok Laden und Zielen je zwei. Mehrere Helden können sich die Schritte teilen. '
                  'Gefeuert wird mit dem Bonus der Waffe: Balliste +6, 3W10 Stich, 36/144 m; Kanone +6, 8W10 '
                  'Wucht, 180/720 m; Mangonel +5, 5W10 Wucht, 60/240 m; Tribok +5, 8W10 Wucht, 90/360 m. Mangonel '
                  'und Tribok treffen nichts näher als 18 m, jenseits der ersten Reichweite gilt Nachteil. Den '
                  '**Hängenden Kessel** füllst und erhitzt du (Aktion) und kippst ihn aus: Geschicklichkeit SG 15, '
                  '3W6 Feuer (halb bei Erfolg). Den **Rammbock** tragen mindestens vier Figuren; er rammt eine Tür '
                  'oder ein Hindernis daneben (+8, 3W10 Wucht). Belagerungsgerät lässt sich auch zerschlagen '
                  '(Balliste RK 15, 50 TP; Kanone RK 19, 75 TP; Mangonel 100 TP, Tribok 150 TP; Rammbock mit '
                  'Schadensschwelle 5).']),
        ('h', 'Gelände, Wasser, Licht und Kälte'),
        ('list', ['Gelände: Schwieriges Gelände (Geröll, Schlamm, Dickicht, seichtes Wasser und Zauberflächen wie '
                  'Netz, Stachelwuchs, Graupelsturm oder Insektenplage) kostet doppelte Bewegung, die Dornenwand '
                  'vierfache, Geisterwächter bremsen Gegner. Fliegende, Bewegungsfreiheit und Schritt des Landes '
                  '(nur natürliches Gelände) ignorieren es. Die grünen Felder und die Gegner-KI rechnen damit.',
                  'Tiefes Wasser: Ohne Schwimmbewegung kostet jedes Feld doppelt. Wer darin ist, kämpft unter '
                  'Wasser (Nahkampf mit Nachteil außer mit Dolch, Wurfspeer, Kurzschwert, Speer oder Dreizack; '
                  'Fernkampf mit Nachteil außer mit Armbrust, Netz oder Wurfwaffen), ist resistent gegen Feuer und '
                  'hält die Luft an: 1 + KON Minuten, danach noch KON Runden, dann 0 TP. Wasseratmung (Zauber, '
                  'Trank, Umhang des Mantarochens) hilft, Wasserwandeln trägt übers Wasser.',
                  'Stürze: 1W6 Wucht je 3 m, höchstens 20W6, danach liegend. In Gruben und Abgründe fällt, wer '
                  'hineingestoßen wird oder darüber den Flug verliert (liegend, gepackt, außer Gefecht). Ein Held '
                  'mit Federfall wirkt ihn von selbst als Reaktion (ab 6 m oder wenn der Sturz gefährlich wird), '
                  'der Ring des Federfalls verhindert jeden Sturzschaden, Mönche ab Stufe 4 mildern ihn mit '
                  'Langsamem Fall. Die Spielleitung lässt Figuren mit **Betrag › Sturz (m)** beliebig tief fallen.',
                  'Eis und Kälte auf der Karte: Tiefer Schnee und glattes Eis sind schwieriges Gelände. Wer '
                  'glattes Eis in einem Zug zum ersten Mal betritt, würfelt Geschicklichkeit (Akrobatik) gegen SG '
                  '10, sonst liegt er am Boden und bleibt stehen. Dünnes Eis trägt 3W10 × 5 kg je 3 × 3 m (Helden '
                  'wiegen mit Gepäck, Gegner nach Größe). Wird es zu schwer, bricht es, und alle darauf fallen ins '
                  'eiskalte Wasser. Darin hält man so viele Minuten aus, wie der Konstitutionswert beträgt, danach '
                  'kostet jede Minute einen Wurf auf Konstitution gegen SG 10 oder eine Stufe Erschöpfung '
                  '(Resistenz gegen Kälte schützt). Die Stiefel der Winterlande lassen über Eis und Schnee gehen, '
                  'ohne zu rutschen.',
                  'Licht und Sicht: Grundlicht der Karte, Fackeln, Laternen und Kerzen, Dunkelsicht der Völker, '
                  'Blindsicht und wahre Sicht der Gegner aus dem SRD, Empfindlichkeit gegen Sonnenlicht und die '
                  'Zauber Licht, Tanzende Lichter, Dunkelheit, Ewige Flamme, Tageslicht, Dunkelsicht, '
                  'Unsichtbarkeit sehen und Wahre Sicht.']),
        ('h', 'Reiten, Reisen und Freizeit'),
        ('list', ['Reiten: **Fähigkeit › Aufsitzen** auf ein williges Reittier neben dir, das mindestens eine '
                  'Größe größer ist (Halblinge und Gnome sind klein), kostet die halbe Bewegung, **Absitzen** auf '
                  'ein freies Feld daneben ebenso. **Gelenkt** handelt das Reittier in deinem Zug: Du ziehst mit '
                  'seiner Bewegung, es hat nur Spurt, Rückzug oder Ausweichen (einmal pro Zug). **Eigenständig** '
                  'behält es seinen Platz in der Initiative und trägt dich in seinem Zug. Ein fliegendes Reittier '
                  'trägt dich über Gruben und Wasser. Wirst du umgeworfen oder das Reittier weggestoßen: '
                  'Geschicklichkeit gegen SG 10, sonst fällst du liegend daneben. Stürzt das Reittier, springst du '
                  'mit der Reaktion ab, sonst liegst du. Gelegenheitsangriffe treffen das leichter zu treffende '
                  'Ziel des Gespanns. Wer ein Gespann angreift oder verzaubert, wählt zwischen Reiter und '
                  'Reittier. Die Spielleitung setzt Figuren mit **Platzieren** auf ein Reittier, wählt das '
                  'Reittier mit einem zweiten Antippen des Reiters und trennt beide, indem sie eine Figur woanders '
                  'hinstellt.',
                  'Reisen (Spielleitung, **Reise**): Schnell 6 km je Stunde (−5 auf passive Wahrnehmung), normal '
                  '4,5 km, langsam 3 km (heimlich möglich); schwieriges Gelände halbiert die Strecke, eine Stunde '
                  'Galopp schafft 12 km. Ab der 9. Stunde am Tag: Konstitution gegen SG 10 + 1 je Stunde über 8, '
                  'sonst eine Stufe Erschöpfung. Jeder isst täglich eine **Ration (1 Tag)** aus dem Inventar; ohne '
                  'Essen hält man 3 + KON Tage durch, danach kostet jeder Tag eine Stufe. Halbe Wassermenge: '
                  'Konstitution gegen SG 15, ohne Wasser die Stufe ohne Wurf (zwei, wenn man schon erschöpft ist). '
                  'Bei normalem oder langsamem Tempo sucht der Beste in Überleben Nahrung (SG 10, 15 oder 20 je '
                  'nach Gegend) und findet 1W6 + WEI Tagesmengen. Wer höchstens 16 Stunden reist, rastet nachts '
                  'lang; die Erschöpfung sinkt nur mit Essen und Trinken. Klirrende Kälte: Konstitution gegen SG '
                  '10 je Reisestunde (warme Winterkleidung oder Resistenz gegen Kälte schützen). Gluthitze ohne '
                  'genug Wasser: SG 5, +1 je weitere Stunde, Nachteil in mittelschwerer oder schwerer Rüstung, '
                  'Resistenz gegen Feuer schützt. Große Höhe: Jede Reisestunde zählt für den Gewaltmarsch doppelt, '
                  'außer die Gruppe ist eingewöhnt.',
                  'Verirren: Abseits von Straßen würfelt der Beste in Überleben jeden Reisetag gegen den SG der '
                  'Landschaft (Grasland 5; Hügel, Wüste und Arktis 10; Wald, Sumpf und Gebirge 15), langsames '
                  'Tempo +5, schnelles −5, mit guter Karte oder freier Sicht auf Sonne und Sterne mit Vorteil. '
                  'Misslingt der Wurf, läuft die Gruppe 1W6 Stunden in die falsche Richtung: Diese Stunden bringen '
                  'keine Strecke, zählen aber für den Gewaltmarsch. Wer navigiert, sucht nicht nach Futter.',
                  'Zufallsbegegnungen: Je Reisetag und je Nacht ein W20; ab 20 (gering), 18 (mittel) oder 15 '
                  '(hoch) kommt es zu einer Begegnung. Die App schlägt Gegner aus der Landschaft vor, die zur '
                  'Gruppe passen (leicht, mittel oder schwer), und zeigt sie nur der Spielleitung. Ob und wie sie '
                  'die Begegnung spielt, entscheidet sie selbst.',
                  'Freizeit (Spielleitung, **Freizeit**): Jeder Tag ist eine lange Rast und kostet den Lebensstil '
                  '(elend nichts bis aristokratisch 10 GM). Herstellen: Rohstoffe für den halben Preis, 5 GM '
                  'Fortschritt am Tag, bescheiden umsonst. Beruf: bescheiden umsonst, mit Auftreten wohlhabend. '
                  'Genesen ab 3 Tagen: Konstitution gegen SG 15 beendet eine Vergiftung. Forschen kostet 1 GM am '
                  'Tag. Ausbilden: 250 Tage zu je 1 GM für eine Sprache oder ein Werkzeug. Herstellen und '
                  'Ausbilden gehen über mehrere Freizeiten weiter.',
                  'Verfolgungsjagd (Spielleitung, **Verfolgungsjagd**): Die Jagd läuft neben der Karte auf einer '
                  'gedachten Strecke. Wer am Zug ist, läuft sein Tempo oder spurtet (doppelt so weit). Jeder hat 3 '
                  '+ Konstitutionsmodifikator freie Spurts, jeder weitere verlangt Konstitution gegen SG 10, sonst '
                  'eine Stufe Erschöpfung; ab Stufe 5 scheidet man aus. Nach jedem Zug kann ein Zwischenfall den '
                  'Nächsten bremsen (Marktstand, Menschenmenge, Bach, Gestrüpp …): Wurf gegen den SG oder weniger '
                  'Strecke und manchmal Schaden. Abgerechnet wird am Rundenende, wenn alle gelaufen sind: Steht '
                  'ein Verfolger höchstens 1,5 m hinter einem Fliehenden, ist dieser gestellt. Sonst würfelt jeder '
                  'Fliehende außer Sicht (Vorsprung ab 9 m in der Stadt, 18 m in der Wildnis) Heimlichkeit gegen '
                  'die beste passive Wahrnehmung der Verfolger und entkommt bei mehr. Geben alle Verfolger auf, '
                  'sind die Fliehenden entkommen. Die Jagd geht auch mitten im Kampf, wenn ein Gegner flieht. '
                  'Erschöpfung und Schaden bleiben nach der Jagd bestehen.']),
        ('h', 'Gifte, Krankheiten und Wahnsinn'),
        ('list', ['Gifte: Verletzungs- und Kontaktgifte trägst du mit **Gegenstand** als Aktion auf deine Waffe '
                  'auf; sie wirken 1 Minute lang beim nächsten Treffer (Fernkampfwaffen: bei den nächsten drei '
                  'Geschossen). Atemgifte wie Bosheit setzt du auf einem Feld neben dir frei. Speisegifte '
                  'verabreicht die Spielleitung über **Zustände › Gift …**. Der Rettungswurf ist Konstitution; je '
                  'nach Gift gibt es Schaden, Vergiftet für Minuten oder Stunden und dazu Bewusstlos (Schaden '
                  'weckt), Gelähmt, Blind oder Kampfunfähig. Lange Wirkungen laufen über Rasten, Reisen und '
                  'Freizeit ab. Kleine Wiederherstellung, Schutz vor Gift und Handauflegen (5 TP) neutralisieren '
                  'ein Gift.',
                  'Krankheiten (Spielleitung, **Zustände › Krankheit …**): Gackerfieber (eine Stufe Erschöpfung '
                  'bis zur Heilung, Lachanfälle bei Schaden, nach drei verpatzten Rettungswürfen Wahnsinn), '
                  'Kanalpest (bricht nach der nächsten langen Rast aus, keine TP aus langen Rasten, Trefferwürfel '
                  'heilen halb, Erschöpfung steigt oder sinkt nach jeder Rast) und Augenfäule (−1 auf Angriffe, '
                  'nach jeder Rast schlimmer, bei −5 blind). Kleine Wiederherstellung, Heilung und Handauflegen (5 '
                  'TP) heilen sie.',
                  'Wahnsinn (Spielleitung, **Zustände › Wahnsinn …**): kurzzeitig (1W10 Minuten), langzeitig (1W10 '
                  '× 10 Stunden) oder unbefristet; die App würfelt auf der W100-Tabelle. Je nach Wurf ist die '
                  'Figur gelähmt (Schaden beendet es), verängstigt, betäubt, bewusstlos, blind oder taub, kann '
                  'nicht sprechen und zaubern, zittert (Nachteil bei Angriffen und Stärke- und '
                  'Geschicklichkeitswürfen) oder wird bei Schaden verwirrt. Kleine Wiederherstellung heilt kurz- '
                  'und langzeitigen, Mächtige Wiederherstellung jeden Wahnsinn.']),
        ('h', 'Optionale Regeln'),
        ('list', ['Optionale Regeln (Spielleitung, **Optionale Regeln**), jede einzeln: **Flankieren** gibt '
                  'Vorteil im Nahkampf, wenn ein kampffähiger Verbündeter genau gegenüber neben dem Ziel steht '
                  '(auch für Gegner). **Entwaffnen** ersetzt einen Angriff: Waffenangriff gegen Athletik oder '
                  'Akrobatik des Ziels, das bei zweihändiger Waffe oder größerer Gestalt Vorteil hat und bei '
                  'kleinerer Nachteil; gelingt es, kämpft das Ziel bis zum Ende seines nächsten Zugs ohne seine '
                  'Waffe. **Überrennen** (Athletik gegen Athletik, Größe gibt Vorteil oder Nachteil) und '
                  '**Durchschlüpfen** (Akrobatik gegen Akrobatik) kosten die Aktion oder die Bonusaktion; gelingt '
                  'es, darfst du in diesem Zug einmal durch das Feld des Gegners laufen (es zählt als schwieriges '
                  'Gelände). Bei Gleichstand misslingt der Versuch. **Massiver Schaden**: Wer auf einen Schlag '
                  'mindestens die Hälfte seiner maximalen TP verliert und noch steht, würfelt Konstitution gegen '
                  'SG 15. Misslingt das, folgt ein Systemschock (W10): 1 auf 0 TP, 2–3 auf 0 TP, aber stabil, 4–5 '
                  'betäubt, 6–7 erschüttert (keine Reaktionen, Nachteil bei Angriffen und Attributswürfen), 8–10 '
                  'benommen (keine Reaktionen), jeweils bis zum Ende des nächsten eigenen Zugs.']),
        ('h', 'Rast und Erfahrung'),
        ('list', ['Kurze und lange Rast mit Trefferwürfeln und allen Ressourcen.',
                  'Erfahrungspunkte und Stufen nach der Tabelle der Grundregeln.']),
        ('tip', 'Die Spielleitung hat immer das letzte Wort: Mit ausgeschaltetem **Regeln prüfen** und den '
                'TP-Knöpfen kann sie jede Situation von Hand regeln.'),
    ]},
    {'title': 'Zustände im Überblick', 'blocks': [
        ('p', 'Zustände setzt die Spielleitung über **Zustände** auf der Figurenkarte; viele kommen auch von '
              'selbst, etwa durch Zauber, Gifte oder Monsterangriffe. Die App rechnet ihre Folgen in jeden Wurf, jede '
              'Bewegung und jeden Zug ein. Im Charakterbogen zeigt der Knopf für Zustände dieselben Regeln.'),
        ('table', ['Zustand', 'Wirkung'], condition_rows(BASIC_CONDITIONS)),
        ('h', 'Erschöpfung'),
        ('p', 'Erschöpfung hat sechs Stufen; jede Stufe bringt auch die Folgen aller niedrigeren mit. Eine lange '
              'Rast senkt sie um eine Stufe, außer eine Krankheit hält sie fest. Ursachen sind z. B. Gewaltmärsche, '
              'Hunger, Durst, extreme Kälte oder Hitze.'),
        ('table', ['Stufe', 'Folge'], exhaustion_rows()),
        ('h', 'Zustände aus Zaubern'),
        ('p', 'Dazu kommen Zustände, die einzelne Zauber auslösen. Sie stehen mit ihrem Namen auf der Figurenkarte '
              'und enden mit dem Zauber oder nach einem gelungenen Rettungswurf.'),
        ('table', ['Zustand', 'Wirkung'], condition_rows(SPELL_CONDITIONS)),
    ]},
    {'title': 'Daten sichern und übertragen', 'blocks': [
        ('img', 'phone_transfer', 'Daten übertragen: Senden oder Empfangen.'),
        ('p', 'Unter **Optionen › Daten übertragen** schickst du Charaktere, Karten, Gegnerlisten, Spielstände sowie '
              'Kampagnen und die Kartenbibliothek von einem Gerät zum anderen – zum Beispiel vom PC aufs Handy.'),
        ('steps', ['Auf dem empfangenden Gerät **Empfangen** öffnen.',
                   'Auf dem sendenden Gerät **Senden** wählen und die Dateien aussuchen (oder **Alle auswählen**).',
                   'Den QR-Code des Senders scannen oder den 16-stelligen Code eintippen. Die Daten landen automatisch '
                   'am richtigen Ort.']),
        ('h', 'Sitzungsarchiv'),
        ('p', 'Das **Sitzungsarchiv** (DM Spiel) sammelt zu jedem Spielabend Notizen der Spielleitung, das vollständige '
              'Journal aller Würfe und Ereignisse und die Spielstände. Von dort setzt du einen Abend fort. Am PC '
              'exportierst du das Protokoll als Text oder PDF (**Exportordner öffnen** zeigt die Datei im Explorer); '
              'auf dem Handy liest du Notizen und Journal direkt in der App.'),
        ('img', 'pc_archive', 'Das Sitzungsarchiv: Notizen, Journal und Spielstände eines Abends.'),
    ]},
    {'title': 'Optionen', 'blocks': [
        ('img', 'phone_options', 'Die Optionen.'),
        ('list', ['**Design und Hintergründe**: Farbschema, Akzentfarbe, Eckenrundung, Schriftfarben, Hintergrundbilder '
                  '(auch eigene) und durchsichtige Knöpfe. Änderungen wirken sofort. Unter **Charakterbilder** wählst '
                  'du, wie Helden und Gegner gezeichnet werden: Pixel, Realistisch, Zeichnung, Skizze, Buntglas, Neon '
                  'oder Aquarell (gilt nur auf diesem Gerät).',
                  '**Daten übertragen**: siehe Kapitel „Daten sichern und übertragen“.',
                  '**Nach Updates suchen** und **Änderungen**: neue Version laden und lesen, was neu ist.',
                  '**Über die App**: Version, Mitwirkende und Lizenzen. **Gerät und System**: App-Build, Gerät, Bildschirm, '
                  'Speicher und Netzwerk (mit lokaler Adresse); **Infos kopieren** legt alles für einen Fehlerbericht '
                  'in die Zwischenablage.',
                  '**Technische Logs exportieren**: eine Diagnose-Datei für Fehlerberichte.',
                  '**Problem melden**: beschreibe in eigenen Worten, was nicht stimmt, auch wenn die App keinen Fehler '
                  'bemerkt hat. Siehe Kapitel „Fehlerberichte und Datenschutz“.',
                  '**Fehlerberichte senden** (standardmäßig aus): meldet Fehler beim nächsten Start automatisch. Gesendet werden '
                  'nur Version, System, Gerätemodell und Codestellen, keine Spieltexte. Die Berichte sind auf GitHub öffentlich; '
                  'echte Fehler werden automatisch behoben und als neue Version veröffentlicht.',
                  '**Handbuch**: erstellt dieses Handbuch als PDF und öffnet es.']),
        ('img', 'phone_design', 'Design und Hintergründe.'),
        ('pc', 'Am PC gibt es zusätzlich **App neu starten** und den Schalter für die **Bildschirmtastatur** '
               '(für Touchscreens ohne Tastatur). Das Handbuch landet unter Dokumente\\DnD Lokal.'),
        ('android', 'Auf Android fragt die App, wo das Handbuch gespeichert werden soll, und öffnet es danach in deiner '
                    'PDF-App.'),
    ]},
    {'title': 'Fehlerberichte und Datenschutz', 'blocks': [
        ('p', 'DnD Lokal braucht kein Konto. Im Spiel sprechen die Geräte direkt miteinander im WLAN; Charaktere, '
              'Karten, Notizen und Spielstände bleiben auf deinen Geräten.'),
        ('h', 'Wann die App ins Internet geht'),
        ('list', ['**Nach Updates suchen**: fragt bei GitHub nach der neuesten Version und lädt sie, nur wenn du '
                  'den Knopf tippst.',
                  '**Fehlerberichte senden**: nur wenn du den Schalter einschaltest (standardmäßig aus), siehe '
                  'unten.',
                  '**Problem melden**: nur wenn du eine Beschreibung schreibst und auf **Senden** tippst.',
                  'Sonst nie.']),
        ('h', 'Fehlerberichte'),
        ('p', 'Mit **Optionen › Fehlerberichte senden** meldet die App Fehler aus der letzten Sitzung beim '
              'nächsten Start. **Technische Logs exportieren** sendet dann zusätzlich sofort.'),
        ('list', ['**Gesendet** werden App-Version und Build, Plattform, Android- oder Windows-Version, '
                  'Gerätemodell und die technischen Logzeilen mit Fehlerart und Codestellen, etwa „TypeError in '
                  'character_sheet.py, Zeile 412“.',
                  '**Nicht gesendet** werden Fehlertexte, Spieltexte, die Namen von Helden und Spielern, Notizen, '
                  'Karten, Dateipfade und Netzwerkadressen.',
                  'Die Berichte gehen an den Server des Entwicklers (www.bollisoft.ch). Er prüft sie, speichert '
                  'keine IP-Adressen und legt sie als öffentliche Einträge („Issues“) im GitHub-Projekt der App '
                  'an. Gleiche Fehler werden zusammengefasst.',
                  'Eine automatische Aufgabe prüft neue Berichte alle zwei Stunden, behebt echte Fehler samt Test '
                  'und veröffentlicht die Korrektur als neue Version. Du bekommst sie über **Nach Updates '
                  'suchen**.',
                  'Ausschalten geht jederzeit mit demselben Schalter.']),
        ('h', 'Problem melden'),
        ('p', 'Manches ist falsch, ohne dass die App einen Fehler bemerkt: ein Wert stimmt nicht, ein Knopf tut '
              'nichts, etwas sieht seltsam aus. Dafür gibt es **Optionen › Problem melden**. Beschreibe, was du '
              'gemacht hast, was passiert ist und was du erwartet hättest, und tippe auf **Senden**.'),
        ('list', ['Dafür muss der Schalter **Fehlerberichte senden** nicht eingeschaltet sein: Das Senden '
                  'selbst ist deine Zustimmung.',
                  'Mitgesendet werden dieselben Angaben wie bei einem Fehlerbericht: Version, System, '
                  'Gerätemodell und die letzten technischen Logzeilen, keine Spieltexte.',
                  'Deine Beschreibung erscheint **öffentlich** im GitHub-Projekt der App. Schreibe keine Namen, '
                  'Adressen oder anderen persönlichen Angaben hinein.',
                  'Der Entwickler liest jede Meldung. Was er freigibt, setzt die automatische Aufgabe um und '
                  'veröffentlicht es wie eine Fehlerkorrektur als neue Version.',
                  'Höchstens 1000 Zeichen und drei Meldungen pro Stunde.']),
        ('tip', 'Klappt das Senden nicht, bleibt dein Text im Fenster stehen. **Optionen › Gerät und System › '
                'Infos kopieren** legt die Angaben zu App und Gerät in die Zwischenablage, etwa für eine E-Mail.'),
    ]},
    {'title': 'Hilfe bei Problemen', 'blocks': [
        ('h', 'Die Spieler finden die Sitzung nicht'),
        ('list', ['Sind alle Geräte im selben WLAN? Gäste-WLANs trennen Geräte oft voneinander.',
                  'Am PC: Im Einladungsfenster **Verbindungshilfe** öffnen und **Windows-Freigabe einrichten** tippen.',
                  'QR-Code scannen statt den Code abzutippen, oder die Adresse (IP:Port) von Hand eintragen.']),
        ('h', 'Die Verbindung bricht ab'),
        ('p', 'Der Held bleibt in der Sitzung. Einfach erneut beitreten – die Spielleitung lässt den Spieler wieder zu, '
              'und der Stand ist wie vorher.'),
        ('h', 'Etwas funktioniert nicht wie erwartet'),
        ('p', 'Beschreibe es unter **Optionen › Problem melden**. Unter **Optionen › Technische Logs exportieren** '
              'erstellt die App außerdem eine Diagnose-Datei mit den technischen Meldungen der App (ohne '
              'Charakterbögen und Notizen). Sie hilft bei der Fehlersuche.'),
        ('h', 'Die App stürzt ab oder hängt'),
        ('list', ['App beenden und neu starten. Spielstände sichert die App laufend; in einer Sitzung lädt die '
                  'Spielleitung den letzten Stand über **Sitzung laden**.',
                  'Mit eingeschalteten **Fehlerberichten** meldet die App den Fehler beim nächsten Start selbst, '
                  'und die Korrektur kommt mit einem der nächsten Updates.',
                  'Sonst **Optionen › Technische Logs exportieren** und die Datei weitergeben.']),
        ('h', '„Unterschiedliche App-Versionen“'),
        ('p', 'Alle Geräte einer Runde brauchen dieselbe Version. Sie steht unter **Optionen › Über die App**; '
              '**Nach Updates suchen** bringt jedes Gerät auf den neuesten Stand.'),
        ('h', 'Das Update lässt sich nicht installieren'),
        ('android', 'Android installiert ein Update nur, wenn es mit demselben Schlüssel signiert ist wie die '
                    'installierte App. **Optionen › Gerät und System** zeigt unter „Signatur“, ob eine Release- oder '
                    'Debug-Version installiert ist. Eine Debug-Version musst du einmal deinstallieren und die Release-Version '
                    'neu installieren. Sichere vorher alles mit **Daten übertragen** auf einem anderen Gerät, denn beim '
                    'Deinstallieren löscht Android die Daten der App.'),
        ('pc', 'Windows SmartScreen warnt vor Programmen, die es nicht kennt. Mit **Weitere Informationen › '
               'Trotzdem ausführen** startest du die App.'),
        ('h', 'Der QR-Code lässt sich nicht scannen'),
        ('list', ['Den Bildschirm mit dem Code heller stellen und das Handy ruhig in 20 bis 40 cm Abstand halten.',
                  'Hat die App keinen Kamerazugriff, erlaube ihn in den Android-Einstellungen unter Apps › DnD '
                  'Lokal › Berechtigungen.',
                  'Ohne Kamera: die Sitzung unter **Verfügbare DMs** wählen und den Beitrittscode eintippen.']),
        ('h', 'Umzug auf ein neues Gerät'),
        ('p', 'Installiere die App auf dem neuen Gerät, öffne dort **Optionen › Daten übertragen › Empfangen**, '
              'auf dem alten Gerät **Senden** und **Alle auswählen**. Charaktere, Karten, Kampagnen und Spielstände '
              'kommen mit.'),
        ('h', 'Wo liegen meine Daten?'),
        ('pc', 'Im Ordner %APPDATA%\\BolliDnD-Local (in die Adresszeile des Explorers eintippen). Sichere ihn, um '
               'alles aufzuheben.'),
        ('android', 'Im privaten Speicher der App. Zum Sichern oder Umziehen auf ein neues Handy nutze '
                    '**Daten übertragen**.'),
    ]},
]


def images():
    """Alle Bildnamen, die das Handbuch braucht (ohne Endung), in Reihenfolge des Auftretens."""
    names = []
    for chapter in CHAPTERS:
        for block in chapter['blocks']:
            if block[0] == 'img':
                names.append(block[1])
            elif block[0] == 'pair':
                names.extend(block[1:3])
    return list(dict.fromkeys(names))
