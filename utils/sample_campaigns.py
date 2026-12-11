"""Beispielkampagnen: fertig vorbereitete Spielabende mit Karte, Gegnern und Notizen (eigene Geschichten). Ohne Kivy.

Jeder Spielabend nutzt eine Beispielkarte aus utils/sample_content.py. „Beispielkampagne hinzufügen“ legt die
Kampagne im Kampagnenspeicher an (CampaignStore.import_campaigns); danach lassen sich Karten, Gegner und Texte wie
jede eigene Vorbereitung ändern.
"""
from utils.sample_content import MAP_BY_KEY, build_map

SAMPLE_CAMPAIGNS = (
    {'key': 'eichenfurt', 'name': 'Die Schatten von Eichenfurt', 'levels': (1, 3),
     'description': ('Im Holzfällerdorf Eichenfurt verschwinden nachts Menschen. Eine Bande aus dem Wald treibt '
                     'Wegzoll ein – doch hinter ihr steckt ein Kultist, der unter der alten Kapelle die Toten wecken '
                     'will. Für 3–5 Helden der Stufe 1, die bis Stufe 3 aufsteigen.'),
     'plans': (
         {'title': '1 · Ärger im Krummen Kessel', 'map': 'gasthaus',
          'notes': ('Zum Vorlesen: Regen trommelt auf das Schindeldach des Krummen Kessels. Am Kamin wärmen sich '
                    'Holzfäller, als die Tür auffliegt: Vier Fremde in nassen Mänteln verlangen von der Wirtin den '
                    '„Wegzoll für den Wald“.\n\n'
                    'Ablauf: Die Bande (drei Banditen und ihr Schläger Grobian Hask) will Geld und Angst verbreiten. '
                    'Greifen die Helden ein, kommt es zur Schlägerei. Wer einen Banditen nicht tödlich niederstreckt, '
                    'kann ihn danach verhören.\n\n'
                    'Geheimnis: Hask trägt einen Lohnzettel mit dem Siegel einer grauen Hand: „Bringt mir weiter Leute '
                    'aus dem Dorf. Lager am Wolfsbach.“\n\n'
                    'Belohnung: Hedda bietet freie Kost und Logis. In Gästezimmer 3 liegt ihr Notgroschen '
                    '(12 GM, 40 SM), den sie für Hilfe verspricht.'),
          'quests': ('• Die Bande vertreiben oder festnehmen.\n'
                     '• Herausfinden, wer hinter dem „Wegzoll“ steckt.\n'
                     '• Den Holzfäller Jorek finden, der seit drei Nächten fehlt.'),
          'npcs': ('Hedda Krumm – Wirtin, resolut, sorgt sich um ihre Tochter Lina.\n'
                   'Ole Brandt – Schmied, kämpft mit, wenn man ihn ermutigt.\n'
                   'Grobian Hask – Schläger der Bande, feige, plaudert, wenn er verliert.\n'
                   'Talke Wiesner – Bürgermeisterin, zahlt 50 GM für die Zerschlagung der Bande.'),
          'next_steps': ('Der Lohnzettel führt zum Lager am Wolfsbach, einen halben Tag durch den Wald '
                         '(Reise: Wald, Gefahr gering). Ole schmiedet den Helden auf Wunsch eine Waffe zum halben '
                         'Preis.')},
         {'title': '2 · Das Lager am Wolfsbach', 'map': 'banditenlager',
          'notes': ('Zum Vorlesen: Zwischen den Tannen riecht es nach Rauch. Hinter dem Bach ragt eine Palisade aus '
                    'angespitzten Stämmen auf; aus dem Lager klingen Gelächter und das Knurren von Wölfen.\n\n'
                    'Ablauf: Ein Wachposten steht vor dem Tor. Die Furt ist schwieriges Gelände, in der Mitte ist der '
                    'Bach tief. Wer leise ist (Heimlichkeit gegen passive Wahrnehmung 10), erreicht das Tor '
                    'unbemerkt. Rotbart führt die Bande, zwei abgerichtete Wölfe dösen am Feuer.\n\n'
                    'Geheimnis: Im Käfig sitzt Jorek. Er erzählt von einem Mann in grauer Kutte, der Gefangene nachts '
                    'zur alten Kapelle bringen ließ. In Rotbarts Truhe: 35 GM, 120 SM und ein schwerer Eisenschlüssel '
                    'mit einer grauen Hand im Griff.\n\n'
                    'Taktik: Fällt Rotbart, fliehen die übrigen Banditen (Verfolgungsjagd möglich).'),
          'quests': ('• Jorek befreien.\n'
                     '• Rotbart und seine Bande ausschalten.\n'
                     '• Den Schlüssel mit der grauen Hand untersuchen.'),
          'npcs': ('Rotbart – Anführer der Bande, prahlerisch, verteidigt seine Truhe bis zuletzt.\n'
                   'Jorek – Holzfäller, verängstigt, kennt den Weg zur Kapelle.\n'
                   'Der Graue Bruder – bisher nur ein Gerücht: ein Mann in grauer Kutte, der für Gefangene zahlt.'),
          'next_steps': ('Die Spur führt zur verfallenen Kapelle am Friedhof von Eichenfurt; der Eisenschlüssel '
                         'öffnet die Gruft darunter. Die Helden sollten jetzt Stufe 2 erreichen.')},
         {'title': '3 · Die Gruft unter der Kapelle', 'map': 'gruft',
          'notes': ('Zum Vorlesen: Unter dem Altar der verfallenen Kapelle führt eine Treppe in die Tiefe. Die Luft '
                    'ist kalt und riecht nach Moder; irgendwo tropft Wasser, und aus der Dunkelheit kommt ein '
                    'Klappern wie von Knochen.\n\n'
                    'Ablauf: Im Gang hinter dem Eingang liegt eine Druckplatte mit Giftpfeilen (Wahrnehmung SG 15). '
                    'Im Beinhaus nistet ein Rattenschwarm. In der Grabhalle erheben sich Skelette, sobald jemand die '
                    'Sarkophage berührt. In der feuchten Kammer wächst Braunschimmel – Fackeln lassen ihn wuchern! In '
                    'der unteren Kapelle warten Zombies, ehemalige Dorfbewohner.\n\n'
                    'Geheimnis: Hinter einer Geheimtür (SG 15) liegt eine Nische mit einer Truhe (60 GM, '
                    '2 Heiltränke). Vor der verborgenen Grube im Mittelgang warnt nur ein frischer Kratzer.\n\n'
                    'Die Eisentür im Südosten (Schloss SG 15) öffnet der Schlüssel aus dem Banditenlager. Dahinter '
                    'beginnt die Halle des Grauen Bruders.'),
          'quests': ('• Die Untoten der Gruft vernichten.\n'
                     '• Herausfinden, was mit den Gefangenen geschehen ist.\n'
                     '• Die Eisentür öffnen.'),
          'npcs': ('Bruder Anselm – alter Priester oben in der Kapelle; die Gruft war seit 50 Jahren versiegelt.\n'
                   'Die Zombies – in einigen erkennen die Helden Vermisste aus dem Dorf.'),
          'next_steps': ('Hinter der Eisentür bereitet der Graue Bruder sein Ritual vor. Vorher ist eine lange Rast '
                         'ratsam (Gruppenrast, „Wache halten“ mit Gefahr mittel).')},
         {'title': '4 · Das Ritual des Grauen Bruders', 'map': 'ritualhalle',
          'notes': ('Zum Vorlesen: Ein Gang öffnet sich zu einer gewaltigen Höhle. Feuerschalen werfen zuckendes '
                    'Licht auf einen schwarzen Altar, um den Gestalten in Kutten einen dumpfen Gesang anstimmen. Am '
                    'Altar hebt ein hagerer Mann mit grauer Kapuze einen Knochendolch.\n\n'
                    'Ablauf: Der Graue Bruder (Kultfanatiker) will sein Ritual in drei Runden vollenden; vier '
                    'Kultisten schirmen ihn ab, ein Ghul lauert am Käfig. Gelingt das Ritual, stehen die Gefallenen '
                    'als Zombies wieder auf (nach Ermessen der Spielleitung).\n\n'
                    'Geheimnis: Im Käfig sitzt Heddas Tochter Lina. In der Schatzkammer hinter der Tür im Nordosten: '
                    '120 GM, 2 PM, ein Heiltrank und das Tagebuch des Grauen Bruders – er hieß einst Malwin und war '
                    'Anselms Schüler.\n\n'
                    'Ende: Fällt der Graue Bruder, zerfallen die Untoten. Eichenfurt feiert die Helden, Talke Wiesner '
                    'zahlt 100 GM.'),
          'quests': ('• Das Ritual verhindern.\n'
                     '• Lina befreien.\n'
                     '• Den Grauen Bruder besiegen oder gefangen nehmen.'),
          'npcs': ('Der Graue Bruder (Malwin) – verbittert, glaubt, die Toten schulden ihm Gehorsam.\n'
                   'Lina Krumm – mutig, versucht die Kultisten abzulenken.\n'
                   'Bruder Anselm – kann Malwin vor dem Ritual zur Umkehr bewegen (Überzeugen SG 18).'),
          'next_steps': ('Ende der Kampagne; die Helden sollten Stufe 3 erreichen. Malwins Tagebuch erwähnt einen '
                         '„Meister in Grauklamm“ – weiter mit „Die Tiefen von Grauklamm“.')},
     )},
    {'key': 'grauklamm', 'name': 'Die Tiefen von Grauklamm', 'levels': (3, 5),
     'description': ('Die Zwergenmine Grauklamm ist seit einem Einsturz verlassen. Jetzt kommen Kobolde und '
                     'Riesenspinnen aus den Stollen, und nachts hört man Hämmern aus der Tiefe. Die Gilde der '
                     'Bergleute sucht Helden. Für 3–5 Helden der Stufe 3, die bis Stufe 5 aufsteigen.'),
     'plans': (
         {'title': '1 · Die verlassene Mine', 'map': 'mine',
          'notes': ('Zum Vorlesen: Der Stolleneingang gähnt wie ein Maul im Fels. Loren stehen verlassen herum, '
                    'Spitzhacken liegen verstreut, als wären die Bergleute mitten in der Arbeit geflohen.\n\n'
                    'Ablauf: Kobolde haben sich in den oberen Stollen eingenistet. Im Mittelgang ist die Decke '
                    'brüchig (Stolperdraht, Wahrnehmung SG 10). In einer Seitenkammer wächst Braunschimmel. Im '
                    'Seitengang hinter dem Geröll lauert ein Grauschlick, zwei Wolfsspinnen jagen in der '
                    'Kristallhöhle.\n\n'
                    'Geheimnis: In einer Kiste im Lagerraum liegen 200 SM und ein Brecheisen. An den Wänden der '
                    'Kristallhöhle haben die Kobolde Warnzeichen gemalt: eine Spinne über einem Auge.'),
          'quests': ('• Die Kobolde aus der Mine vertreiben.\n'
                     '• Herausfinden, wovor die Kobolde Angst haben.\n'
                     '• Den Weg in die tieferen Stollen finden.'),
          'npcs': ('Meisterin Brunhild Eisenfaust – Vorsteherin der Gilde, zahlt 200 GM für die befreite Mine.\n'
                   'Snik – Koboldanführer, verhandelt, wenn man ihn verschont, und verrät den Weg zur Spinnenhöhle.\n'
                   'Grom – alter Bergmann, erinnert sich an eine vergessene Schmiede tief im Berg.'),
          'next_steps': ('Snik oder die Warnzeichen führen hinab zur Höhle der Weberin. Eine kurze Rast vor dem '
                         'Abstieg hilft.')},
         {'title': '2 · Das Netz der Weberin', 'map': 'spinnenhoehle',
          'notes': ('Zum Vorlesen: Fäden, so dick wie Taue, schimmern im Fackellicht. Knochen hängen in den Netzen '
                    'wie grausiger Schmuck, und am Grund der Höhle glitzert ein schwarzer See.\n\n'
                    'Ablauf: Die Spinnweben sind schwieriges Gelände und halten fest (Geschicklichkeit SG 12); Feuer '
                    'verbrennt sie. Die Ettercap „Weberin“ lenkt zwei Riesenspinnen und zwei Wolfsspinnen, greift aus '
                    'dem Hinterhalt an und zieht sich ins Netz zurück. Über dem Hauptgang hängt Grünschleim an der '
                    'Decke.\n\n'
                    'Geheimnis: Auf einem Beutehaufen am See liegen die Habseligkeiten verschwundener Bergleute: '
                    '150 GM, 40 EM, zwei Heiltränke und eine Zwergenkarte mit einem Hammerzeichen – dem Zeichen der '
                    'vergessenen Schmiede.'),
          'quests': ('• Die Weberin besiegen.\n'
                     '• Die Habseligkeiten der Bergleute bergen.\n'
                     '• Die Zwergenkarte deuten.'),
          'npcs': ('Die Weberin – Ettercap, listig, bietet einen Handel an: freier Abzug gegen frisches Fleisch.\n'
                   'Brunhild Eisenfaust – erkennt die Karte als Weg zur Schmiede ihres Urgroßvaters.'),
          'next_steps': ('Die Karte führt zur vergessenen Schmiede, in der Duergar alte Zwergenwaffen zu neuem Leben '
                         'erwecken. Die Helden sollten jetzt Stufe 4 erreichen.')},
         {'title': '3 · Die vergessene Schmiede', 'map': 'zwergenschmiede',
          'notes': ('Zum Vorlesen: Rotes Glühen dringt aus einer gewaltigen Halle. Essen, die seit hundert Jahren '
                    'kalt sein sollten, brennen wieder; an den Ambossen hämmern graue Zwerge mit leerem Blick. '
                    'Zwischen den Säulen schweben Schwerter, als hielte sie eine unsichtbare Hand.\n\n'
                    'Ablauf: Drei Duergar haben die Schmiede besetzt und belebte Rüstungen und fliegende Schwerter '
                    'erweckt. In der Statuenhalle speit eine Statue Feuer, wenn man auf eine Druckplatte tritt '
                    '(Wahrnehmung SG 15). Der Anführer Kragh wartet im Thronsaal.\n\n'
                    'Geheimnis: In der Truhe neben dem Thron liegen 300 GM, 10 PM und ein meisterhaftes Kettenhemd. '
                    'Die Duergar suchen den „Herdstein“, der die Essen ewig brennen lässt – er steckt im Thron.\n\n'
                    'Ende: Brunhild zahlt 500 GM und lässt jedem Helden eine Waffe aus der Schmiede fertigen.'),
          'quests': ('• Die Duergar aus der Schmiede vertreiben.\n'
                     '• Den Herdstein sichern.\n'
                     '• Grauklamm wieder für die Bergleute öffnen.'),
          'npcs': ('Kragh – Duergar-Anführer, stolz, verachtet Oberflächenbewohner.\n'
                   'Brunhild Eisenfaust – will die Schmiede ihrer Familie zurück.\n'
                   'Snik – taucht auf, wenn man ihn verschont hat, und lenkt eine Rüstung ab.'),
          'next_steps': ('Ende der Kampagne; die Helden sollten Stufe 5 erreichen. Ein Händler aus dem Süden bietet '
                         'viel Gold für den Herdstein – ein Aufhänger für „Die Salzstraße“.')},
     )},
    {'key': 'salzstrasse', 'name': 'Die Salzstraße', 'levels': (2, 4),
     'description': ('Eine Karawane soll Salz durch die Wüste zur Oasenstadt bringen. Gnolle überfallen die '
                     'Wegstationen, das Wasser wird knapp, und am Ende wartet ein Grab, das besser verschlossen '
                     'geblieben wäre. Mit Reisen, Verirren und Zufallsbegegnungen. Für 3–5 Helden der Stufe 2, die '
                     'bis Stufe 4 aufsteigen.'),
     'plans': (
         {'title': '1 · Überfall an der Wegstation', 'map': 'wegstation',
          'notes': ('Vor dem Abend: Die Anreise unter „Reise“ ausspielen – 3 Tage, Landschaft Straße, Tempo normal, '
                    'Gluthitze, Gefahr gering.\n\n'
                    'Zum Vorlesen: Am Abend erreicht die Karawane eine ummauerte Wegstation mit Brunnen und Stall. '
                    'Kaum sind die Kamele versorgt, heulen draußen Hyänen, und im letzten Licht tauchen hagere '
                    'Gestalten mit Hyänenköpfen am Osttor auf.\n\n'
                    'Ablauf: Drei Gnolle und drei Hyänen greifen von Osten an. Die Gnolle wollen die Vorräte, nicht '
                    'die Menschen; wer den Stall schützt, behält die Reittiere. Durch das offene Südtor lässt sich '
                    'den Angreifern in den Rücken fallen.\n\n'
                    'Geheimnis: Ein Gnoll trägt ein Amulett aus blauem Glas mit einer Sonnenkrone – Grabschmuck aus '
                    'der Wüste.'),
          'quests': ('• Die Wegstation und die Karawane verteidigen.\n'
                     '• Wasser und Vorräte für die Wüste sichern.\n'
                     '• Herausfinden, woher das Amulett stammt.'),
          'npcs': ('Samira Dunewald – Karawanenmeisterin, zahlt 10 GM je Held und Tag und 100 GM bei Ankunft.\n'
                   'Tobbe – junger Kameltreiber, erzählt von einer Oase voller Echsenmenschen.\n'
                   'Rhea – Stationswirtin, erkennt das Amulett: „Das Zeichen der Sandkönigin. Lasst es liegen.“'),
          'next_steps': ('Weiter durch die offene Wüste zur Oase: Reise 2 Tage, Landschaft Wüste, Gluthitze, Gefahr '
                         'mittel – die Gruppe kann sich verirren. Wasser rationieren!')},
         {'title': '2 · Die Oase der Echsen', 'map': 'oase',
          'notes': ('Zum Vorlesen: Nach zwei Tagen Sand glitzert Wasser zwischen den Felsen. Palmen wiegen sich im '
                    'heißen Wind, Schilf säumt das Ufer – und zwischen den verfallenen Zelten einer früheren '
                    'Karawane stehen schuppige Gestalten mit Speeren.\n\n'
                    'Ablauf: Vier Echsenmenschen bewachen die Oase, ein Krokodil liegt im tiefen Wasser. Die '
                    'Echsenmenschen sind hungrig, nicht böse: Ein Handel mit Nahrung oder Salz ist möglich '
                    '(Überzeugen SG 13), sonst kämpfen sie um ihr Wasser. Das seichte Ufer ist schwieriges '
                    'Gelände.\n\n'
                    'Geheimnis: In den alten Zelten liegt die Karte der verschollenen Karawane mit einem Kreuz: „Grab '
                    'der Sandkönigin – einen Tag nach Süden.“ Die Echsenmenschen meiden den Süden: „Dort wandert die '
                    'Tote.“'),
          'quests': ('• Wasser für die Karawane sichern, durch Kampf oder Handel.\n'
                     '• Die Karte der verschollenen Karawane finden.\n'
                     '• Entscheiden: weiter zur Stadt oder zum Grab?'),
          'npcs': ('Zischkra – Anführerin der Echsenmenschen, nüchtern, handelt um Salz.\n'
                   'Samira Dunewald – will das Grab nicht riskieren, lässt sich aber von Gold überzeugen.'),
          'next_steps': ('Das Grab liegt einen Tag südlich (Reise: 1 Tag, Wüste, Gefahr mittel). Die Helden sollten '
                         'jetzt Stufe 3 erreichen.')},
         {'title': '3 · Das Grab der Sandkönigin', 'map': 'grab',
          'notes': ('Zum Vorlesen: Halb im Sand versunken ragt ein Tor aus gelbem Stein auf, flankiert von Statuen mit '
                    'Schakalköpfen. Dahinter führt ein langer Gang in die Dunkelheit; die Luft schmeckt nach Staub '
                    'und Harz.\n\n'
                    'Ablauf: Im Eingangsgang rollt eine Steinkugel los, wenn man die Druckplatte betritt '
                    '(Wahrnehmung SG 15); weiter hinten wartet eine Stachelgrube. In der Statuenhalle speit eine '
                    'Statue Feuer. Skelette bewachen die Kammern. In der Grabkammer ruht die Sandkönigin, eine Mumie, '
                    'die erwacht, sobald jemand ihren Sarkophag berührt.\n\n'
                    'Geheimnis: Im Sarkophag liegen 400 GM, 15 PM und drei Heiltränke. Wer das blaue Amulett aus der '
                    'Wegstation auf den Sarkophag legt, kann die Königin besänftigen (Religion SG 15): Sie lässt die '
                    'Helden mit einem Teil des Schatzes ziehen.\n\n'
                    'Ende: Die Karawane erreicht die Oasenstadt, Samira zahlt den versprochenen Lohn.'),
          'quests': ('• Das Grab erkunden und die Fallen überstehen.\n'
                     '• Die Sandkönigin besiegen oder besänftigen.\n'
                     '• Die Karawane sicher in die Stadt bringen.'),
          'npcs': ('Die Sandkönigin – uralt und stolz, spricht eine vergessene Sprache, versteht aber Gesten der '
                   'Ehrerbietung.\n'
                   'Tobbe – folgt den Helden heimlich ins Grab und gerät in Gefahr.'),
          'next_steps': 'Ende der Kampagne; die Helden sollten Stufe 4 erreichen.'},
     )},
)
CAMPAIGN_BY_KEY = {c['key']: c for c in SAMPLE_CAMPAIGNS}


def level_text(campaign):
    low, high = campaign['levels']
    return f'Stufe {low}–{high}'


def plan_data(plan):
    """Vorbereitung eines Spielabends: Karte mit Gegnern, Notizen (mit den wichtigen Personen), Aufgaben, Ausblick."""
    spec = MAP_BY_KEY[plan['map']]
    notes = plan['notes'] + '\n\nWichtige Personen:\n' + plan['npcs'] + f"\n\nKarte: {spec['name']}."
    return {'type': 'prepared', 'map_data': build_map(plan['map']), 'enemies': [], 'notes': notes,
            'quests': plan['quests'], 'npcs': plan['npcs'], 'next_steps': plan['next_steps']}


def campaign_payload(key):
    """Daten für CampaignStore.import_campaigns."""
    from utils.formats import encode_session
    campaign = CAMPAIGN_BY_KEY[key]
    return {'name': campaign['name'], 'description': campaign['description'],
            'plans': [{'title': plan['title'], 'scheduled': '', 'data': encode_session(plan_data(plan))}
                      for plan in campaign['plans']]}


def install(store, key):
    """Legt die Beispielkampagne an; ein schon vergebener Name bekommt „(2)“. Liefert (Kampagnen-ID, Name)."""
    from datetime import datetime, timedelta
    cid, name = store.import_campaigns([(campaign_payload(key), None)])[0]
    # Zuletzt bearbeitete Vorbereitungen stehen oben: der erste Spielabend bekommt den jüngsten Zeitstempel.
    base = datetime.now().astimezone()
    with store.connect() as db:
        for index, plan in enumerate(CAMPAIGN_BY_KEY[key]['plans']):
            stamp = (base - timedelta(seconds=index)).isoformat(timespec='seconds')
            db.execute('UPDATE preparations SET updated=? WHERE campaign_id=? AND title=?', (stamp, cid, plan['title']))
    return cid, name
