"""Unterklassen, Talente und weitere Wahlmöglichkeiten nach SRD 5.1 (nur Daten, keine Logik).

Je Klasse gibt es die Unterklasse aus dem SRD. Merkmale stehen je Klassenstufe als {'name', 'desc'}.
``spells`` sind immer vorbereitete Zauber (Domäne, Eid), ``expanded`` erweitert nur die Auswahl (Unhold).
Was die App im Kampf rechnet, steht in core/class_features.py und core/game_features.py.
"""
from core.class_features import (BARBARIAN, BARD, CLERIC, DRUID, FIGHTER, MONK, PALADIN, RANGER, ROGUE,
                                 SORCERER, WARLOCK, WIZARD)

SUBCLASS_LEVEL = {BARBARIAN: 3, BARD: 3, CLERIC: 1, DRUID: 2, FIGHTER: 3, MONK: 3, PALADIN: 3, RANGER: 3,
                  ROGUE: 3, SORCERER: 1, WARLOCK: 1, WIZARD: 2}
SUBCLASS_TITLE = {BARBARIAN: 'Urtümlicher Pfad', BARD: 'Bardenkollegium', CLERIC: 'Göttliche Domäne',
                  DRUID: 'Druidenzirkel', FIGHTER: 'Kriegerischer Archetyp', MONK: 'Mönchstradition',
                  PALADIN: 'Heiliger Eid', RANGER: 'Waldläufer-Archetyp', ROGUE: 'Schurkischer Archetyp',
                  SORCERER: 'Zauberhafter Ursprung', WARLOCK: 'Außerweltlicher Gönner', WIZARD: 'Arkane Tradition'}


def _f(name, desc):
    return {'name': name, 'desc': desc}


SUBCLASSES = {
    BARBARIAN: {'berserker': {
        'name': 'Pfad des Berserkers',
        'desc': 'Kampfrausch als wilde Raserei: zusätzliche Angriffe, aber Erschöpfung danach.',
        'features': {
            3: [_f('Raserei', 'Beim Kampfrausch kannst du in Raserei verfallen. Dann greifst du in jedem Zug als '
                   'Bonusaktion einmal mit einer Nahkampfwaffe an. Endet der Kampfrausch, erhältst du eine Stufe '
                   'Erschöpfung.')],
            6: [_f('Kopfloser Kampfrausch', 'Im Kampfrausch kannst du nicht bezaubert oder verängstigt werden. '
                   'Beginnt der Kampfrausch, enden diese Zustände.')],
            10: [_f('Einschüchternde Präsenz', 'Aktion: Eine Kreatur in 9 m muss einen Weisheitsrettungswurf '
                    '(SG 8 + Übung + CH) schaffen oder ist bis zum Ende deines nächsten Zugs verängstigt.')],
            14: [_f('Vergeltung', 'Fügt dir eine Kreatur in 1,5 m Schaden zu, darfst du als Reaktion mit deiner '
                    'Nahkampfwaffe zurückschlagen. Die App würfelt das nicht von selbst: die Spielleitung führt den '
                    'Gegenschlag als Angriff aus.')],
        }}},
    BARD: {'lore': {
        'name': 'Kollegium des Wissens',
        'desc': 'Gelehrte Barden: mehr Fertigkeiten, schneidende Worte gegen Gegner und Zauber anderer Klassen.',
        'features': {
            3: [_f('Zusätzliche Übung', 'Übung in drei Fertigkeiten deiner Wahl.'),
                _f('Schneidende Worte', 'Reaktion: Trifft ein Gegner in 18 m einen Verbündeten nur knapp, ziehst du '
                   'einen Bardeninspirationswürfel von seinem Angriffswurf ab. Die App setzt das automatisch ein, '
                   'wenn der Würfel den Treffer abwenden kann.')],
            6: [_f('Zusätzliche magische Geheimnisse', 'Zwei Zauber aus den Listen aller Klassen.')],
            14: [_f('Unvergleichliches Können', 'Einen Bardeninspirationswürfel auf eigene Attributswürfe legen.')],
        }}},
    CLERIC: {'life': {
        'name': 'Domäne des Lebens',
        'desc': 'Heiler: stärkere Heilzauber, schwere Rüstung und göttliche Treffer.',
        'features': {
            1: [_f('Zusätzliche Übung', 'Übung mit schwerer Rüstung.'),
                _f('Jünger des Lebens', 'Heilzauber ab Grad 1 heilen zusätzlich 2 + Grad des Zaubers.')],
            2: [_f('Göttliche Macht kanalisieren: Leben bewahren', 'Aktion: Verteilt 5 × Klerikerstufe TP auf '
                   'Verbündete in 9 m, höchstens bis zur Hälfte ihrer maximalen TP.')],
            6: [_f('Gesegneter Heiler', 'Heilst du andere mit einem Zauber ab Grad 1, heilst du selbst 2 + Grad.')],
            8: [_f('Göttlicher Treffer', 'Einmal pro Zug machen deine Waffentreffer 1W8 gleißenden Zusatzschaden '
                   '(ab Stufe 14 2W8).')],
            17: [_f('Überragende Heilung', 'Heilwürfel deiner Zauber zählen immer mit dem Höchstwert.')],
        },
        'spells': {1: ['Segen', 'Wunden heilen'], 3: ['Kleine Wiederherstellung', 'Geisterwaffe'],
                   5: ['Leuchtfeuer der Hoffnung', 'Wiederbeleben'], 7: ['Todesschutz', 'Glaubenswächter'],
                   9: ['Massen-Wundenheilen', 'Tote erwecken']}}},
    DRUID: {'land': {
        'name': 'Zirkel des Landes',
        'desc': 'Hüter eines Landstrichs: zusätzliche Zauber und Erholung von Zauberplätzen.',
        'features': {
            2: [_f('Zusätzlicher Zaubertrick', 'Ein weiterer Druiden-Zaubertrick.'),
                _f('Natürliche Erholung', 'Einmal pro langer Rast bei einer kurzen Rast Zauberplätze zurück: zusammen '
                   'höchstens die halbe Druidenstufe (aufgerundet), keiner über Grad 5.')],
            3: [_f('Zirkelzauber', 'Zauber deines Landes sind immer vorbereitet (Stufe 3, 5, 7 und 9).')],
            6: [_f('Schritt des Landes', 'Nichtmagisches schwieriges Gelände kostet keine zusätzliche Bewegung.')],
            10: [_f('Schutz der Natur', 'Immun gegen Gift und Krankheiten. Elementare und Feenwesen können dich '
                    'nicht bezaubern oder verängstigen.')],
            14: [_f('Zuflucht der Natur', 'Tiere und Pflanzen müssen einen Rettungswurf schaffen, um dich '
                    'anzugreifen.')],
        }}},
    FIGHTER: {'champion': {
        'name': 'Champion',
        'desc': 'Reine körperliche Stärke: mehr kritische Treffer und ein zweiter Kampfstil.',
        'features': {
            3: [_f('Verbesserter kritischer Treffer', 'Waffenangriffe sind bei 19 und 20 kritisch.')],
            7: [_f('Bemerkenswerter Athlet', 'Die halbe Übung (aufgerundet) auf Stärke-, Geschicklichkeits- und '
                   'Konstitutionswürfe ohne Übung, auch auf die Initiative.')],
            10: [_f('Zusätzlicher Kampfstil', 'Ein zweiter Kampfstil.')],
            15: [_f('Überragender kritischer Treffer', 'Waffenangriffe sind bei 18 bis 20 kritisch.')],
            18: [_f('Überlebender', 'Zu Beginn deines Zugs heilst du 5 + KO TP, wenn du höchstens die Hälfte deiner '
                    'TP hast (nicht bei 0 TP).')],
        }}},
    MONK: {'open_hand': {
        'name': 'Weg der offenen Hand',
        'desc': 'Meister des waffenlosen Kampfs: Gegner umwerfen, wegstoßen und sich selbst heilen.',
        'features': {
            3: [_f('Technik der offenen Hand', 'Treffer des Schlaghagels: Das Ziel wird umgeworfen '
                   '(Geschicklichkeitsrettungswurf), 4,5 m weggestoßen (Stärkerettungswurf) oder hat bis zu deinem '
                   'nächsten Zug keine Reaktion.')],
            6: [_f('Ganzheit des Körpers', 'Aktion, einmal pro langer Rast: Du heilst 3 × Mönchsstufe TP.')],
            11: [_f('Seelenruhe', 'Nach einer langen Rast wirkt auf dich der Zauber Heiligtum.')],
            17: [_f('Bebende Handfläche', 'Für 3 Ki versetzt ein waffenloser Treffer das Ziel in tödliche Schwingungen.')],
        }}},
    PALADIN: {'devotion': {
        'name': 'Eid der Hingabe',
        'desc': 'Ideale Ritter: heilige Waffe, Schutz vor Bezauberung und Vertreiben von Unholden.',
        'features': {
            3: [_f('Göttliche Macht kanalisieren: Heilige Waffe', 'Aktion: 1 Minute lang +CH auf Waffenangriffe, die '
                   'Waffe gilt als magisch.'),
                _f('Göttliche Macht kanalisieren: Unheilige vertreiben', 'Aktion: Unholde und Untote in 9 m müssen '
                   'einen Weisheitsrettungswurf schaffen oder fliehen 1 Minute.')],
            7: [_f('Aura der Hingabe', 'Du und Verbündete in 3 m (ab Stufe 18: 9 m) können nicht bezaubert werden.')],
            15: [_f('Reinheit des Geistes', 'Du stehst ständig unter dem Zauber Schutz vor Bösem und Gutem.')],
            20: [_f('Heiliger Nimbus', 'Aktion: 1 Minute lang strahlendes Licht, das Gegnern 10 gleißenden Schaden '
                    'pro Zug zufügt.')],
        },
        'spells': {3: ['Schutz vor Bösem und Gutem', 'Heiligtum'], 5: ['Kleine Wiederherstellung', 'Zone der Wahrheit'],
                   9: ['Leuchtfeuer der Hoffnung', 'Magie bannen'], 13: ['Bewegungsfreiheit', 'Glaubenswächter'],
                   17: ['Kommunion', 'Flammenschlag']}}},
    RANGER: {'hunter': {
        'name': 'Jäger',
        'desc': 'Spezialist gegen gefährliche Beute: Zusatzschaden, Verteidigung und Mehrfachangriffe.',
        'features': {
            3: [_f('Beute des Jägers', 'Wähle Kolossjäger, Riesentöter oder Hordenbrecher.')],
            7: [_f('Verteidigungstaktik', 'Wähle Der Horde entkommen, Mehrfachangriffs-Verteidigung oder Eiserner '
                   'Wille.')],
            11: [_f('Mehrfachangriff', 'Wähle Salve oder Wirbelangriff.')],
            15: [_f('Überlegene Verteidigung des Jägers', 'Wähle Entrinnen, Der Flut trotzen oder Unheimliches '
                    'Ausweichen.')],
        }}},
    ROGUE: {'thief': {
        'name': 'Dieb',
        'desc': 'Flinke Finger und Kletterkunst, später magische Gegenstände aller Art.',
        'features': {
            3: [_f('Flinke Finger', 'Gewandtes Handeln: Einen Gegenstand als Bonusaktion benutzen.'),
                _f('Fassadenkletterer', 'Klettern kostet keine zusätzliche Bewegung, weitere Sprünge.')],
            9: [_f('Meisterhafte Heimlichkeit', 'Vorteil auf Heimlichkeit bei halber Bewegung.')],
            13: [_f('Magische Gegenstände nutzen', 'Du ignorierst Anforderungen von Klasse, Volk und Stufe an '
                    'magische Gegenstände.')],
            17: [_f('Reflexe des Diebs', 'In der ersten Runde eines Kampfs hast du zwei Züge.')],
        }}},
    SORCERER: {'draconic': {
        'name': 'Drachenblutlinie',
        'desc': 'Drachenblut in den Adern: zähere Haut, mehr TP und stärkere Elementarzauber.',
        'features': {
            1: [_f('Drachenvorfahr', 'Wähle die Drachenart; sie bestimmt deine Schadensart. Du sprichst Drakonisch.'),
                _f('Drakonische Widerstandskraft', '+1 maximale TP je Stufe in dieser Klasse. Ohne Rüstung ist deine '
                   'RK 13 + GE.')],
            6: [_f('Elementare Affinität', 'Zauber mit der Schadensart deines Drachen machen +CH Schaden. Für 1 '
                   'Zauberpunkt erhältst du Resistenz gegen diese Art.')],
            14: [_f('Drachenschwingen', 'Bonusaktion: Flügel mit Fluggeschwindigkeit wie deine Bewegung.')],
            18: [_f('Drachengestalt', 'Für 5 Zauberpunkte eine Aura der Ehrfurcht oder Furcht (9 m).')],
        }}},
    WARLOCK: {'fiend': {
        'name': 'Der Unhold',
        'desc': 'Pakt mit einem Wesen der Unterwelt: Lebenskraft besiegter Gegner und Feuerzauber.',
        'features': {
            1: [_f('Erweiterte Zauberliste', 'Brennende Hände, Befehl, Sengender Strahl, Feuerball und weitere '
                   'Unhold-Zauber stehen dir zur Wahl.'),
                _f('Segen des Dunklen', 'Bringst du einen Gegner auf 0 TP, erhältst du CH + Stufe temporäre TP.')],
            6: [_f('Glück des Dunklen', 'Einmal pro Rast einen W10 auf einen misslungenen Rettungswurf legen '
                   '(automatisch, wenn es reicht).')],
            10: [_f('Teuflische Zähigkeit', 'Resistenz gegen eine Schadensart deiner Wahl (außer magischer Wucht, '
                    'Stich und Hieb).')],
            14: [_f('Durch die Hölle schleudern', 'Einmal pro langer Rast: Ein Treffer schickt das Ziel durch die '
                    'Hölle, 10W10 psychischer Schaden.')],
        },
        'expanded': {1: ['Brennende Hände', 'Befehl'], 2: ['Blindheit/Taubheit', 'Sengender Strahl'],
                     3: ['Feuerball', 'Stinkende Wolke'], 4: ['Feuerschild', 'Feuerwand'],
                     5: ['Flammenschlag', 'Weihen']}}},
    WIZARD: {'evocation': {
        'name': 'Schule der Hervorrufung',
        'desc': 'Meister der Energiezauber: Verbündete verschonen und mehr Schaden.',
        'features': {
            2: [_f('Hervorrufungsgelehrter', 'Hervorrufungszauber kosten dich nur die Hälfte an Gold und Zeit.'),
                _f('Zauber formen', 'Deine Hervorrufungszauber verschonen bis zu 1 + Grad Verbündete in der Fläche: '
                   'Sie schaffen den Rettungswurf und erleiden keinen Schaden.')],
            6: [_f('Mächtiger Zaubertrick', 'Schafft ein Ziel den Rettungswurf gegen deinen Zaubertrick, erleidet es '
                   'die Hälfte des Schadens.')],
            10: [_f('Verstärkte Hervorrufung', 'Hervorrufungszauber machen +IN Schaden.')],
            14: [_f('Überladen', 'Einmal ohne Nachteil: Schaden eines Zaubers bis Grad 5 maximieren.')],
        }}},
}

# -- Wahlen innerhalb der Unterklassen -------------------------------------------------------
DRAGONS = {'Schwarz': 'Säure', 'Blau': 'Blitz', 'Messing': 'Feuer', 'Bronze': 'Blitz', 'Kupfer': 'Säure',
           'Gold': 'Feuer', 'Grün': 'Gift', 'Rot': 'Feuer', 'Silber': 'Kälte', 'Weiß': 'Kälte'}

LANDS = {
    'Arktis': {3: ['Person festhalten', 'Stachelwuchs'], 5: ['Graupelsturm', 'Verlangsamen'],
               7: ['Bewegungsfreiheit', 'Eissturm'], 9: ['Eins mit der Natur', 'Kältekegel']},
    'Küste': {3: ['Spiegelbild', 'Nebelschritt'], 5: ['Wasseratmung', 'Wasserwandeln'],
              7: ['Wasser kontrollieren', 'Bewegungsfreiheit'], 9: ['Elementar herbeizaubern', 'Ausspähung']},
    'Wüste': {3: ['Verschwimmen', 'Stille'], 5: ['Nahrung und Wasser erschaffen', 'Schutz vor Energie'],
              7: ['Verdorren', 'Halluzinatorisches Gelände'], 9: ['Insektenplage', 'Steinwand']},
    'Wald': {3: ['Rindenhaut', 'Spinnenklettern'], 5: ['Blitz herbeirufen', 'Pflanzenwachstum'],
             7: ['Weissagung', 'Bewegungsfreiheit'], 9: ['Eins mit der Natur', 'Baumschritt']},
    'Grasland': {3: ['Unsichtbarkeit', 'Spurlos vorübergehen'], 5: ['Tageslicht', 'Hast'],
                 7: ['Weissagung', 'Bewegungsfreiheit'], 9: ['Traum', 'Insektenplage']},
    'Gebirge': {3: ['Spinnenklettern', 'Stachelwuchs'], 5: ['Blitz', 'Mit Stein verschmelzen'],
                7: ['Stein formen', 'Steinhaut'], 9: ['Wand durchdringen', 'Steinwand']},
    'Sumpf': {3: ['Dunkelheit', 'Säurepfeil'], 5: ['Wasserwandeln', 'Stinkende Wolke'],
              7: ['Bewegungsfreiheit', 'Kreatur aufspüren'], 9: ['Insektenplage', 'Ausspähung']},
    'Unterreich': {3: ['Spinnenklettern', 'Netz'], 5: ['Gasförmige Gestalt', 'Stinkende Wolke'],
                   7: ['Mächtige Unsichtbarkeit', 'Stein formen'], 9: ['Tödliche Wolke', 'Insektenplage']},
}

HUNTER_PREY = {'colossus': ('Kolossjäger', 'Einmal pro Zug +1W8 Schaden gegen ein Ziel, das nicht mehr alle TP hat.'),
               'giant': ('Riesentöter', 'Reaktion gegen große Gegner, die dich angreifen (handelt die Spielleitung '
                         'aus).'),
               'horde': ('Hordenbrecher', 'Einmal pro Zug ein zusätzlicher Angriff gegen eine andere Kreatur neben '
                         'deinem Ziel.')}
HUNTER_DEFENSE = {'escape': ('Der Horde entkommen', 'Gelegenheitsangriffe gegen dich haben Nachteil.'),
                  'multiattack': ('Mehrfachangriffs-Verteidigung', 'Hat dich eine Kreatur in ihrem Zug getroffen, '
                                  'hat sie für weitere Angriffe gegen dich in diesem Zug −4.'),
                  'steel_will': ('Eiserner Wille', 'Vorteil auf Rettungswürfe gegen Verängstigt.')}
HUNTER_MULTI = {'volley': ('Salve', 'Aktion: Fernkampfangriff gegen jeden Gegner in 3 m um einen Punkt.'),
                'whirlwind': ('Wirbelangriff', 'Aktion: Nahkampfangriff gegen jeden Gegner neben dir.')}
HUNTER_SUPERIOR = {'evasion': ('Entrinnen', 'Kein Schaden bei geschafftem Geschicklichkeitsrettungswurf, halber bei '
                               'misslungenem.'),
                   'tide': ('Der Flut trotzen', 'Verfehlt dich ein Nahkampfangriff, lenkst du ihn auf einen anderen '
                            'Gegner (handelt die Spielleitung aus).'),
                   'uncanny': ('Unheimliches Ausweichen', 'Reaktion: halber Schaden durch einen Angriff.')}

FIEND_RESIST = ('Säure', 'Kälte', 'Feuer', 'Energie', 'Blitz', 'Nekrotisch', 'Gift', 'Psychisch', 'Gleißend',
                'Donner', 'Wucht', 'Stich', 'Hieb')

OPEN_HAND = {'prone': 'umwerfen', 'push': 'wegstoßen', 'no_reaction': 'keine Reaktion'}

# -- Klassenwahlen ohne Unterklasse ----------------------------------------------------------
METAMAGIC = {
    'careful': ('Vorsichtiger Zauber', 1, 'Verbündete in der Fläche schaffen den Rettungswurf (bis zu CH).'),
    'distant': ('Entfernter Zauber', 1, 'Doppelte Reichweite (Berührung wird 9 m).'),
    'empowered': ('Verstärkter Zauber', 1, 'Bis zu CH Schadenswürfel neu würfeln (die App würfelt niedrige neu).'),
    'extended': ('Verlängerter Zauber', 1, 'Doppelte Wirkungsdauer, höchstens 24 Stunden.'),
    'heightened': ('Erhöhter Zauber', 3, 'Ein Ziel hat Nachteil auf den ersten Rettungswurf.'),
    'quickened': ('Beschleunigter Zauber', 2, 'Zauber als Bonusaktion statt als Aktion.'),
    'subtle': ('Subtiler Zauber', 1, 'Ohne Gesten und Worte wirken.'),
    'twinned': ('Doppelter Zauber', 0, 'Ein zweites Ziel (Kosten: Grad des Zaubers, Zaubertrick 1).'),
}
METAMAGIC_COUNT = {3: 2, 10: 3, 17: 4}

INVOCATIONS = {  # Schlüssel: (Name, Stufe, Voraussetzung, Text)
    'agonizing': ('Quälende Explosion', 2, 'Schauriger Strahl', 'Schauriger Strahl macht +CH Schaden je Strahl.'),
    'armor_shadows': ('Rüstung der Schatten', 2, '', 'Magierrüstung nach Belieben: ohne Rüstung RK 13 + GE.'),
    'beast_speech': ('Bestiensprache', 2, '', 'Mit Tieren sprechen nach Belieben.'),
    'beguiling': ('Betörender Einfluss', 2, '', 'Übung in Täuschung und Überzeugen.'),
    'devils_sight': ('Teufelssicht', 2, '', 'Normale und magische Dunkelheit bis 36 m durchschauen.'),
    'eldritch_sight': ('Schaurige Sicht', 2, '', 'Magie entdecken nach Belieben.'),
    'eldritch_spear': ('Schaurige Lanze', 2, 'Schauriger Strahl', 'Schauriger Strahl reicht 90 m.'),
    'eyes_rune': ('Augen des Runenkundigen', 2, '', 'Alle Schriften lesen.'),
    'fiendish_vigor': ('Teuflische Stärke', 2, '', 'Falsches Leben nach Belieben auf Grad 1.'),
    'gaze_two_minds': ('Blick zweier Geister', 2, '', 'Durch die Sinne eines berührten Humanoiden wahrnehmen.'),
    'mask_faces': ('Maske der vielen Gesichter', 2, '', 'Selbstverkleidung nach Belieben.'),
    'misty_visions': ('Nebelvisionen', 2, '', 'Stilles Bild nach Belieben.'),
    'repelling': ('Abstoßende Explosion', 2, 'Schauriger Strahl', 'Ein Treffer des Schaurigen Strahls stößt das Ziel '
                  '3 m weg.'),
    'thief_wills': ('Dieb der fünf Schicksale', 2, '', 'Einmal pro langer Rast Verderben wirken.'),
    'voice_chain': ('Stimme des Kettenmeisters', 2, 'Pakt der Kette', 'Durch den Vertrauten sprechen und '
                    'wahrnehmen.'),
    'thirsting_blade': ('Durstige Klinge', 5, 'Pakt der Klinge', 'Zwei Angriffe je Angriffsaktion.'),
    'mire_mind': ('Geist im Sumpf', 5, '', 'Einmal pro langer Rast Verlangsamen wirken.'),
    'one_shadows': ('Eins mit den Schatten', 5, '', 'In Dunkelheit unsichtbar, solange du still stehst.'),
    'sign_omen': ('Unheilvolles Zeichen', 5, '', 'Einmal pro langer Rast Fluch wirken.'),
    'bewitching': ('Bezauberndes Flüstern', 7, '', 'Einmal pro langer Rast Zwang wirken.'),
    'dreadful_word': ('Schreckliches Wort', 7, '', 'Einmal pro langer Rast Verwirrung wirken.'),
    'sculptor_flesh': ('Bildhauer des Fleisches', 7, '', 'Einmal pro langer Rast Verwandlung wirken.'),
    'lifedrinker': ('Lebenstrinker', 12, 'Pakt der Klinge', 'Treffer mit der Paktwaffe machen +CH nekrotischen '
                    'Schaden.'),
    'chains_carceri': ('Ketten von Carceri', 15, 'Pakt der Kette', 'Person festhalten an Himmlischen, Unholden und '
                       'Elementaren.'),
    'master_myriad': ('Meister der unzähligen Formen', 15, '', 'Gestalt ändern nach Belieben.'),
    'visions_realms': ('Visionen ferner Reiche', 15, '', 'Arkanes Auge nach Belieben.'),
    'witch_sight': ('Hexensicht', 15, '', 'Wahre Gestalt von Verwandelten bis 9 m sehen.'),
}
INVOCATION_COUNT = {2: 2, 5: 3, 7: 4, 9: 5, 12: 6, 15: 7, 18: 8}

PACT_BOONS = {'chain': ('Pakt der Kette', 'Vertrauten finden mit besonderen Formen (Kobold, Pseudodrache, Quasit, '
                        'Sprite).'),
              'blade': ('Pakt der Klinge', 'Deine ausgerüstete Nahkampfwaffe ist eine Paktwaffe: du bist geübt '
                        'damit, sie gilt als magisch.'),
              'tome': ('Pakt des Buchs', 'Drei Zaubertricks aus den Listen aller Klassen.')}

FEATS = {'grappler': ('Ringer', 'Stärke 13', 'Vorteil auf Angriffe gegen eine Kreatur, die du gepackt hältst. '
                      'Packen und Stoßen kann jeder Held statt eines Angriffs.')}

# Mehrfachklassen: Voraussetzungen und Übungen (SRD 5.1, Kapitel Mehrfachklassen)
MULTICLASS_NEEDS = {BARBARIAN: (('Stärke',),), BARD: (('Charisma',),), CLERIC: (('Weisheit',),),
                    DRUID: (('Weisheit',),), FIGHTER: (('Stärke', 'Geschicklichkeit'),),
                    MONK: (('Geschicklichkeit',), ('Weisheit',)), PALADIN: (('Stärke',), ('Charisma',)),
                    RANGER: (('Geschicklichkeit',), ('Weisheit',)), ROGUE: (('Geschicklichkeit',),),
                    SORCERER: (('Charisma',),), WARLOCK: (('Charisma',),), WIZARD: (('Intelligenz',),)}
MULTICLASS_PROFS = {BARBARIAN: ['Schilde', 'Einfache Waffen', 'Kriegswaffen'],
                    BARD: ['Leichte Rüstung'],
                    CLERIC: ['Leichte Rüstung', 'Mittelschwere Rüstung', 'Schilde'],
                    DRUID: ['Leichte Rüstung', 'Mittelschwere Rüstung', 'Schilde'],
                    FIGHTER: ['Leichte Rüstung', 'Mittelschwere Rüstung', 'Schilde', 'Einfache Waffen', 'Kriegswaffen'],
                    MONK: ['Einfache Waffen', 'Kurzschwerter'],
                    PALADIN: ['Leichte Rüstung', 'Mittelschwere Rüstung', 'Schilde', 'Einfache Waffen',
                              'Kriegswaffen'],
                    RANGER: ['Leichte Rüstung', 'Mittelschwere Rüstung', 'Schilde', 'Einfache Waffen',
                             'Kriegswaffen'],
                    ROGUE: ['Leichte Rüstung', 'Diebeswerkzeug'],
                    SORCERER: [], WARLOCK: ['Leichte Rüstung', 'Einfache Waffen'], WIZARD: []}
MULTICLASS_SKILLS = {BARD: 1, RANGER: 1, ROGUE: 1}  # eine Fertigkeit aus der Klassenliste
FULL_CASTERS = (BARD, CLERIC, DRUID, SORCERER, WIZARD)
HALF_CASTERS = (PALADIN, RANGER)
# Zauberplätze nach Zauberwirkerstufe (Tabelle Mehrfachklassen-Zauberwirker)
CASTER_SLOTS = {
    1: (2,), 2: (3,), 3: (4, 2), 4: (4, 3), 5: (4, 3, 2), 6: (4, 3, 3), 7: (4, 3, 3, 1), 8: (4, 3, 3, 2),
    9: (4, 3, 3, 3, 1), 10: (4, 3, 3, 3, 2), 11: (4, 3, 3, 3, 2, 1), 12: (4, 3, 3, 3, 2, 1),
    13: (4, 3, 3, 3, 2, 1, 1), 14: (4, 3, 3, 3, 2, 1, 1), 15: (4, 3, 3, 3, 2, 1, 1, 1),
    16: (4, 3, 3, 3, 2, 1, 1, 1), 17: (4, 3, 3, 3, 2, 1, 1, 1, 1), 18: (4, 3, 3, 3, 3, 1, 1, 1, 1),
    19: (4, 3, 3, 3, 3, 2, 1, 1, 1), 20: (4, 3, 3, 3, 3, 2, 2, 1, 1),
}

# -- Anzeige -------------------------------------------------------------------------------
CHOICE_TITLES = {'subclass': 'Unterklasse', 'style': 'Kampfstil', 'expertise': 'Expertise',
                 'mc_skill': 'Fertigkeit', 'mc_skills': 'Fertigkeit', 'lore_skills': 'Zusätzliche Übung',
                 'secrets': 'Magische Geheimnisse', 'land': 'Land des Zirkels', 'land_cantrip': 'Zaubertrick',
                 'dragon': 'Drachenvorfahr', 'metamagic': 'Metamagie', 'hunter_prey': 'Beute des Jägers',
                 'hunter_defense': 'Verteidigungstaktik', 'hunter_multi': 'Mehrfachangriff',
                 'hunter_superior': 'Überlegene Verteidigung', 'pact': 'Paktgeschenk',
                 'tome_cantrips': 'Zaubertricks des Buchs', 'invocations': 'Invokationen',
                 'fiend_resist': 'Teuflische Zähigkeit', 'feat': 'Talent',
                 'race_dragon': 'Drachenabstammung', 'race_cantrip': 'Zaubertrick des Hochelfen'}


def choice_label(key, value):
    """'Kampfstil: Verteidigung', 'Metamagie: Beschleunigter Zauber, …' – für Meldungen und Übersichten."""
    from core.class_features import STYLE_NAMES
    tables = {'metamagic': METAMAGIC, 'invocations': INVOCATIONS, 'pact': PACT_BOONS, 'feat': FEATS,
              'hunter_prey': HUNTER_PREY, 'hunter_defense': HUNTER_DEFENSE, 'hunter_multi': HUNTER_MULTI,
              'hunter_superior': HUNTER_SUPERIOR}

    def name(item):
        if key == 'style':
            return STYLE_NAMES.get(item, item)
        if key in tables and item in tables[key]:
            return tables[key][item][0]
        return str(item)

    values = value if isinstance(value, (list, tuple)) else [value]
    return f"{CHOICE_TITLES.get(key, key)}: " + ', '.join(name(v) for v in values)
