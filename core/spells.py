"""Zauber im Kampf (SRD 5.1): Wirkung kampfrelevanter Zauber für die Karte.

Die Zauberliste (utils/data/json_data/spells_translated.json) enthält nur Grad, Schule und Beschreibung. Diese Tabelle
ergänzt für häufige Kampfzauber die Werte, die das Spiel auswertet. Format wie die Gegenstandsaktionen
(core/combat.resolve): kind attack|save|auto|heal|stabilize, damage, type, save, half, range (Felder à 1,5 m),
area {'shape', 'size'}. Dazu:
  beams         mehrere Strahlen mit je eigenem Angriffswurf (Sengender Strahl)
  cantrip_beams Zaubertrick mit mehr Strahlen statt mehr Würfeln (Schauriger Strahl)
  upcast        zusätzlicher Schaden bzw. Heilung je Grad über dem Zaubergrad; upcast_beams zusätzliche Strahlen
  conditions    Zustände bei misslungenem Rettungswurf; repeat = am Ende jedes Zugs neuer Rettungswurf
  side          'foes' bzw. 'allies': die Fläche trifft nur Gegner bzw. nur die eigene Seite
  bonus         Bonusaktion statt Aktion
  drain         der Zaubernde heilt die Hälfte des verursachten Schadens
  not_vs        Kreaturentypen, auf die der Zauber nicht wirkt (z. B. Untote bei Befehl)
  kind sleep    Schlaf: pool TP-Würfel, die Kreaturen in der Fläche mit den wenigsten TP schlafen zuerst ein
  kind buff     Verstärkung der eigenen Seite (buff = Wirkung aus core.class_features.SPELL_BUFFS), targets Anzahl
                (upcast_targets mehr je höherem Grad): die Verbündeten, die dem Zielfeld am nächsten stehen
  kind temp     temporäre TP (temp, upcast je Grad)
  kind teleport Teleport auf ein freies Feld in Sicht (Nebelschritt), löst keine Gelegenheitsangriffe aus
  kind mark     markiert eine gegnerische Kreatur (Zeichen des Jägers: buff auf dem Zaubernden mit dem Ziel)
  kind light    Licht (light = (hell, schwach) in Feldern, core/light.py) auf einer Figur der eigenen Seite oder einem
                Feld; point: nur auf einem Feld; one: ein neues Wirken beendet das alte (Licht)
  kind darkness magische Dunkelheit (radius Felder) um ein Feld; bannt Lichtzauber bis Grad 2
  damage2/type2 zweite Schadensart (Flammenschlag: Feuer und Gleißend)
  always        voller Schaden auch bei gelungenem Rettungswurf (Schwachsinn)
  chain         Kettenblitz: so viele weitere Gegner im Umkreis von chain_range Feldern um das erste Ziel
  disintegrate  wer auf 0 TP fällt, zerfällt zu Staub (Auflösen); min_hp: nicht unter 1 TP (Verletzen)
  push          Felder, die ein Ziel bei misslungenem Rettungswurf weggestoßen wird (Windstoß)
  rays          Prismatischer Strahl: W8 je Ziel, Farbe = Schadensart oder Zustand
  repeat_save   Attribut für den neuen Rettungswurf, wenn es nicht das des ersten ist (Schwarze Tentakel)
  harm          Schaden (harm_type) bei misslungenem neuen Rettungswurf am Zugende (Phantastischer Mörder)
  need/worse    so viele Erfolge beenden den Zauber; so viele Fehlschläge führen zu worse (Fleisch zu Stein)
  tiers         Göttliches Wort: Zustände nach den TP des Ziels ((bis TP, Zustände oder 'kill', Runden), …)
  immune        wer diesen Zustand nicht bekommen kann, ist auch hiergegen geschützt (Tanz: bezaubert)
  duration      Dauer der Konzentration, wenn sie von rounds (Dauer der Zustände) abweicht
  kind word     kein Wurf: wirkt bei höchstens threshold TP (Machtwort); kill: das Ziel stirbt
  kind sleep    mit pool_condition: dieser Zustand statt Schlaf (Farbenstrahl: Blind)
  zone          die Fläche bleibt liegen (core/zones.py) und wirkt bei diesen Auslösern: 'start' (Zugbeginn darin),
                'enter' (erstes Betreten im Zug), 'end' (Zugende darin); anchor: folgt dem Zaubernden
                (Geisterwächter); instant False: keine Wirkung beim Wirken; held_damage: wer schon festgehalten wird,
                erleidet den Schaden ohne Rettungswurf (Schwarze Tentakel)
  sustain       in späteren Zügen weiterführen: {'timing': 'action'|'bonus', 'mode': 'recast'|'move', 'range'};
                same_target: nur gegen dasselbe Ziel (Metall erhitzen)
  self          wirkt nur auf den Zaubernden (kein Zielfeld)
  max_targets   höchstens so viele Kreaturen in der Fläche, die nächsten zur Mitte (Verlangsamen)
  no_cover      Deckung hilft nicht beim Rettungswurf (Heilige Flamme)
  kind cure     Zustände beenden (cures; cure_one: nur den ersten vorhandenen): Kleine und Mächtige Wiederherstellung
  kind revive   Wiederbeleben: ein toter Held kehrt mit 1 TP zurück
  cures         bei Heilung: diese Zustände enden mit (Heilung); heal_pool: ein Vorrat für alle (Massenheilung)
  regen         Regenerieren: danach 1 TP zu Beginn jedes Zugs (rounds)
  (Wirkzeit, Ritual, Dauer und Konzentration stehen für alle Zauber in core/spell_meta.py; länger als eine
  Aktion heißt: nur außerhalb des Kampfs, bei 1 Minute im Kampf über 10 Runden)
  all           Verstärkung für alle Verbündeten in Reichweite (Leuchtfeuer der Hoffnung, Heilige Aura);
                others: nicht auf den Zaubernden selbst (Schutzbund)
  options       Varianten zur Auswahl beim Wirken ((Schlüssel, Beschriftung), …): Schutz vor Energie, Feuerschild
  option_conditions  Zustand je Variante (Vergrößern/Verkleinern); option_field: die Wahl kommt als dieses Feld in
                den Zustand (Fluch: curse)
  willing       ein Verbündeter auf dem Zielfeld macht keinen Rettungswurf (Vergrößern/Verkleinern)
  upcast_targets  bei Rettungswurf-Zaubern: max_targets steigt je höherem Grad (Verderben)
  instant False ohne zone: das Wirken ruft nur etwas herbei, die Wirkung kommt über sustain (Flammenklinge);
                sustain now: schon im selben Zug, verb: Beschriftung im Fähigkeiten-Fenster
  no_sight      Teleport auch auf Felder außer Sicht (Dimensionstor)
  kind dispel   Magie bannen: Zauber auf einer Kreatur oder einem Feld enden (bis zum Grad des Zauberplatzes, höhere
                mit einem Wurf auf das Zauberattribut gegen SG 10 + Grad)
  fog           Nebelwolke (kind darkness): stark verdunkelt, auch für Dunkelsicht und wahre Sicht; upcast_radius
  silence       Stille (Fläche ohne Auslöser): darin kann niemand zaubern
  upcast_area   die Fläche wächst je höherem Grad um so viele Felder (Verwirrung)
  banish        die Kreatur verlässt den Kampf für immer (Ebenenwechsel, Einkerkerung)
  dominate      Beherrschen: kämpft für den Zaubernden, neuer Rettungswurf bei Schaden; save_adv: Vorteil beim Wurf
  repeat_dc     fester SG für den neuen Wurf am Zugende (Labyrinth: Intelligenz gegen 20)
  calm_allies   Verbündete in der Fläche verlieren Bezaubert und Verängstigt (Gefühle besänftigen)
  kind summon   Beschwörung: Kreaturen erscheinen als Verbündete beim Zielfeld (core/summons.py, Auswahl über options)
  zone_pool     die Fläche verschwindet, nachdem sie so viel Schaden verteilt hat (Glaubenswächter)
  area wand     gerade Wand quer zur Richtung vom Wirkenden, Mitte im Zielfeld (size = Länge in Feldern)
  barrier       die Felder der Fläche werden gesperrt: True = unsichtbar (Kraftwand), 'opaque' = Mauer (Steinwand)
  per_step      'enter' wirkt auf jedem Feld, das eine Kreatur darin betritt (Stachelwuchs)
  wind          Fernkampfangriffe mit Waffen durch die Fläche verfehlen (Windwall)
  no_magic      wie silence, aber als antimagisches Feld (Antimagisches Feld)
  revive_hp     'full': der Held kehrt mit allen TP zurück (Wiederauferstehung); revive_clean: alle Zustände enden
  zone_damage   Schaden der Fläche in späteren Zügen, wenn er vom Schaden beim Wirken abweicht; zone_type: seine
                Art; zone_auto: ohne Rettungswurf und ohne neue Zustände (Sturm der Vergeltung: Säureregen)
  globe         Kugel der Unverwundbarkeit: Zauber bis zu diesem Grad (je höherem Grad einer mehr) von außerhalb
                erreichen niemanden in der Fläche
  note          Vereinfachung, die im Auswahlfenster steht
Reine Funktionen ohne Kivy.
"""
import re

from core import summons
from core.rules import ability_modifier, proficiency_bonus, spellcasting_ability
from core.spell_meta import META

MINUTE = 10  # Runden
# Prismatischer Strahl: Farben 1–7 (eine 8 heißt: zwei Würfe auf 1–7)
PRISM = (
    {'name': 'Rot', 'type': 'Feuer'}, {'name': 'Orange', 'type': 'Säure'}, {'name': 'Gelb', 'type': 'Blitz'},
    {'name': 'Grün', 'type': 'Gift'}, {'name': 'Blau', 'type': 'Kälte'},
    {'name': 'Indigo', 'condition': 'restrained', 'save': 'Konstitution', 'need': 3, 'worse': 'petrified'},
    {'name': 'Violett', 'condition': 'blinded', 'save': 'Weisheit'},
)

EFFECTS = {
    # -- Zaubertricks (Schaden steigt auf Charakterstufe 5, 11 und 17) --
    'Feuerpfeil': {'kind': 'attack', 'damage': '1d10', 'type': 'Feuer', 'range': 24},
    'Kältestrahl': {'kind': 'attack', 'damage': '1d8', 'type': 'Kälte', 'range': 12,
                    'note': 'Verlangsamung des Ziels nicht berechnet'},
    'Schauriger Strahl': {'kind': 'attack', 'damage': '1d10', 'type': 'Energie', 'range': 24, 'cantrip_beams': True},
    'Säurespritzer': {'kind': 'save', 'save': 'Geschicklichkeit', 'damage': '1d6', 'type': 'Säure', 'range': 12},
    'Heilige Flamme': {'kind': 'save', 'save': 'Geschicklichkeit', 'damage': '1d8', 'type': 'Gleißend', 'range': 12,
                       'no_cover': True},
    'Giftstrahl': {'kind': 'save', 'save': 'Konstitution', 'damage': '1d12', 'type': 'Gift', 'range': 2},
    'Berührung des Frosts': {'kind': 'attack', 'damage': '1d8', 'type': 'Nekrotisch', 'range': 24},
    'Schockgriff': {'kind': 'attack', 'damage': '1d8', 'type': 'Blitz', 'range': 1},
    'Flamme erzeugen': {'kind': 'attack', 'damage': '1d8', 'type': 'Feuer', 'range': 6},
    'Böser Spott': {'kind': 'save', 'save': 'Weisheit', 'damage': '1d4', 'type': 'Psychisch', 'range': 12,
                    'note': 'Nachteil beim nächsten Angriff des Ziels nicht berechnet'},
    'Die Sterbenden schonen': {'kind': 'stabilize', 'range': 1},
    'Licht': {'kind': 'light', 'light': (4, 4), 'range': 1, 'rounds': 600, 'one': True,
              'note': 'auf eine Figur der eigenen Seite oder ein Feld'},
    'Tanzende Lichter': {'kind': 'light', 'light': (0, 3), 'range': 24, 'rounds': MINUTE, 'point': True,
                         'note': 'die vier Lichter schweben zusammen über dem Feld'},
    # -- Grad 1 --
    'Magisches Geschoss': {'kind': 'auto', 'damage': '3d4+3', 'type': 'Energie', 'range': 24, 'upcast': '1d4+1',
                           'note': 'alle Geschosse auf ein Ziel'},
    'Brennende Hände': {'kind': 'save', 'save': 'Geschicklichkeit', 'half': True, 'damage': '3d6', 'type': 'Feuer',
                        'area': {'shape': 'kegel', 'size': 3}, 'upcast': '1d6'},
    'Donnerwelle': {'kind': 'save', 'save': 'Konstitution', 'half': True, 'damage': '2d8', 'type': 'Donner',
                    'area': {'shape': 'wuerfel', 'size': 3}, 'range': 2, 'upcast': '1d8', 'push': 2},
    'Wunden heilen': {'kind': 'heal', 'heal': '1d8+MOD', 'range': 1, 'upcast': '1d8'},
    'Heilendes Wort': {'kind': 'heal', 'heal': '1d4+MOD', 'range': 12, 'upcast': '1d4', 'bonus': True},
    'Wunden verursachen': {'kind': 'attack', 'damage': '3d10', 'type': 'Nekrotisch', 'range': 1, 'upcast': '1d10'},
    'Leitender Blitz': {'kind': 'attack', 'damage': '4d6', 'type': 'Gleißend', 'range': 24, 'upcast': '1d6',
                        'note': 'Vorteil für den nächsten Angriff nicht berechnet'},
    'Abscheuliches Lachen': {'kind': 'save', 'save': 'Weisheit', 'range': 6, 'repeat': True,
                             'conditions': ('prone', 'incapacitated'), 'rounds': MINUTE},
    'Feenfeuer': {'kind': 'save', 'save': 'Geschicklichkeit', 'range': 18, 'area': {'shape': 'wuerfel', 'size': 4},
                  'conditions': ('outlined',), 'rounds': MINUTE},
    'Person bezaubern': {'kind': 'save', 'save': 'Weisheit', 'range': 6, 'only_vs': ('humanoid',),
                         'conditions': ('charmed',), 'rounds': 0},
    'Schlaf': {'kind': 'sleep', 'pool': '5d8', 'upcast': '2d8', 'range': 18, 'area': {'shape': 'kugel', 'size': 4},
               'rounds': MINUTE, 'not_vs': ('undead', 'construct'),
               'note': 'wer die wenigsten TP hat, schläft zuerst, auch Verbündete in der Kugel; Schaden weckt auf; '
                       'wirkt nicht auf Elfen, Untote und Konstrukte'},
    'Befehl': {'kind': 'save', 'save': 'Weisheit', 'range': 12, 'conditions': ('prone', 'incapacitated'), 'rounds': 1,
               'not_vs': ('undead',), 'note': '„Kriech!“: das Ziel wirft sich hin und verliert seinen nächsten Zug'},
    'Segen': {'kind': 'buff', 'buff': 'blessed', 'range': 6, 'targets': 3, 'upcast_targets': 1, 'rounds': MINUTE,
              'note': 'die Verbündeten, die dem Zielfeld am nächsten stehen'},
    'Schild des Glaubens': {'kind': 'buff', 'buff': 'shield_of_faith', 'range': 12, 'targets': 1, 'bonus': True,
                            'rounds': 100},
    'Magierrüstung': {'kind': 'buff', 'buff': 'mage_armor', 'range': 1, 'targets': 1, 'rounds': 4800,
                      'note': 'nur ohne Rüstung, 8 Stunden'},
    'Falsches Leben': {'kind': 'temp', 'temp': '1d4+4', 'upcast': '5', 'self': True},
    'Göttliche Gunst': {'kind': 'buff', 'buff': 'divine_favor', 'self': True, 'bonus': True, 'rounds': MINUTE},
    'Heldenmut': {'kind': 'buff', 'buff': 'heroism', 'range': 1, 'targets': 1, 'upcast_targets': 1, 'rounds': MINUTE,
                  'note': 'temporäre TP in Höhe deines Zauberattributs'},
    'Zeichen des Jägers': {'kind': 'mark', 'buff': 'hunters_mark', 'range': 18, 'bonus': True, 'rounds': 600,
                           'note': 'fällt das Ziel, versetzt du das Zeichen als Bonusaktion (Fähigkeiten)'},
    'Verstricken': {'kind': 'save', 'save': 'Stärke', 'range': 18, 'area': {'shape': 'wuerfel', 'size': 4},
                    'conditions': ('restrained',), 'rounds': MINUTE, 'repeat': True,
                    'note': 'Befreien als Stärke-Rettungswurf am Zugende'},
    'Farbenstrahl': {'kind': 'sleep', 'pool': '6d10', 'upcast': '2d10', 'pool_condition': 'blinded',
                     'area': {'shape': 'kegel', 'size': 3}, 'rounds': 1,
                     'note': 'wer die wenigsten TP hat, wird zuerst geblendet (bis zum Ende seines nächsten Zugs)'},
    'Fett': {'kind': 'save', 'save': 'Geschicklichkeit', 'range': 12, 'area': {'shape': 'wuerfel', 'size': 2},
             'conditions': ('prone',), 'note': 'Sturz nur beim Wirken'},
    # -- Grad 2 --
    'Sengender Strahl': {'kind': 'attack', 'damage': '2d6', 'type': 'Feuer', 'range': 24, 'beams': 3,
                         'upcast_beams': 1, 'note': 'alle Strahlen auf ein Ziel'},
    'Zerschmettern': {'kind': 'save', 'save': 'Konstitution', 'half': True, 'damage': '3d8', 'type': 'Donner',
                      'area': {'shape': 'kugel', 'size': 2}, 'range': 12, 'upcast': '1d8'},
    'Säurepfeil': {'kind': 'attack', 'damage': '4d4', 'type': 'Säure', 'range': 18, 'upcast': '1d4',
                   'note': 'Nachschaden und halber Schaden bei Fehlschlag nicht berechnet'},
    'Mondstrahl': {'kind': 'save', 'save': 'Konstitution', 'half': True, 'damage': '2d10', 'type': 'Gleißend',
                   'range': 24, 'upcast': '1d10', 'area': {'shape': 'kugel', 'size': 1}, 'rounds': MINUTE,
                   'zone': ('start', 'enter'), 'instant': False,
                   'sustain': {'timing': 'action', 'mode': 'move', 'range': 12}},
    'Flammende Kugel': {'kind': 'save', 'save': 'Geschicklichkeit', 'half': True, 'damage': '2d6', 'type': 'Feuer',
                        'range': 12, 'upcast': '1d6', 'area': {'shape': 'kugel', 'size': 1}, 'rounds': MINUTE,
                        'zone': ('end',), 'instant': False,
                        'sustain': {'timing': 'bonus', 'mode': 'move', 'range': 6},
                        'note': 'trifft, wer neben der Kugel seinen Zug beendet oder sie abbekommt'},
    'Person festhalten': {'kind': 'save', 'save': 'Weisheit', 'range': 12, 'only_vs': ('humanoid',),
                          'conditions': ('paralyzed',), 'rounds': MINUTE, 'repeat': True},
    'Blindheit/Taubheit': {'kind': 'save', 'save': 'Konstitution', 'range': 6, 'conditions': ('blinded',),
                           'rounds': MINUTE, 'repeat': True},
    'Netz': {'kind': 'save', 'save': 'Geschicklichkeit', 'range': 12, 'area': {'shape': 'wuerfel', 'size': 4},
             'conditions': ('restrained',), 'rounds': MINUTE, 'duration': 600, 'repeat': True,
             'zone': ('start', 'enter'), 'note': 'schwieriges Gelände; befreien als Rettungswurf am Zugende'},
    'Klopfen': {'kind': 'lock', 'mode': 'open', 'range': 12,
                'note': 'verschlossene Tür oder Truhe antippen: das Schloss springt auf (laut, 90 m weit zu hören)'},
    'Arkanes Schloss': {'kind': 'lock', 'mode': 'seal', 'range': 1,
                        'note': 'Tür oder Truhe daneben antippen: magisch verschlossen, SG +10, du öffnest sie weiter'},
    'Nebelschritt': {'kind': 'teleport', 'range': 6, 'bonus': True,
                     'note': 'Zielfeld antippen: frei und in Sicht, ohne Gelegenheitsangriffe'},
    'Unsichtbarkeit': {'kind': 'buff', 'buff': 'invisibility', 'range': 1, 'targets': 1, 'upcast_targets': 1,
                       'rounds': 600, 'note': 'endet für ein Ziel, sobald es angreift oder zaubert'},
    'Verschwimmen': {'kind': 'buff', 'buff': 'blur', 'self': True, 'rounds': MINUTE},
    'Spiegelbild': {'kind': 'buff', 'buff': 'mirror_image', 'self': True, 'rounds': MINUTE,
                    'note': 'ein getroffenes Trugbild verschwindet (RK 10 + GE)'},
    'Magische Waffe': {'kind': 'buff', 'buff': 'magic_weapon', 'range': 1, 'targets': 1, 'bonus': True,
                       'rounds': 600, 'note': '+2 ab Grad 4, +3 ab Grad 6'},
    'Geisterwaffe': {'kind': 'attack', 'damage': '1d8+MOD', 'type': 'Energie', 'range': 12, 'bonus': True,
                     'upcast': '1d8', 'upcast_every': 2, 'rounds': MINUTE,
                     'sustain': {'timing': 'bonus', 'mode': 'recast'}},
    'Dunkelheit': {'kind': 'darkness', 'radius': 3, 'range': 12, 'rounds': 100,
                   'note': 'Dunkelsicht sieht nicht hindurch, bannt Lichtzauber bis Grad 2'},
    'Ewige Flamme': {'kind': 'light', 'light': (4, 4), 'range': 1, 'rounds': 0,
                     'note': 'auf einer Figur bis zur langen Rast'},
    'Dunkelsicht': {'kind': 'buff', 'buff': 'darkvision', 'range': 1, 'targets': 1, 'rounds': 4800},
    'Unsichtbarkeit sehen': {'kind': 'buff', 'buff': 'see_invisible', 'self': True, 'rounds': 600},
    'Windstoß': {'kind': 'save', 'save': 'Stärke', 'area': {'shape': 'linie', 'size': 12}, 'push': 3, 'rounds': MINUTE,
                 'sustain': {'timing': 'bonus', 'mode': 'recast'}},
    'Strahl der Entkräftung': {'kind': 'attack', 'range': 12, 'save': 'Konstitution', 'conditions': ('enfeebled',),
                               'repeat': True, 'rounds': MINUTE},
    'Metall erhitzen': {'kind': 'auto', 'damage': '2d8', 'type': 'Feuer', 'range': 12, 'upcast': '1d8',
                        'rounds': MINUTE, 'sustain': {'timing': 'bonus', 'mode': 'recast'}, 'same_target': True,
                        'note': 'Fallenlassen nicht berechnet'},
    # -- Grad 3 --
    'Tageslicht': {'kind': 'light', 'light': (12, 12), 'range': 12, 'rounds': 600, 'point': True,
                   'note': 'bannt Dunkelheit bis Grad 3'},
    'Feuerball': {'kind': 'save', 'save': 'Geschicklichkeit', 'half': True, 'damage': '8d6', 'type': 'Feuer',
                  'area': {'shape': 'kugel', 'size': 4}, 'range': 30, 'upcast': '1d6'},
    'Blitz': {'kind': 'save', 'save': 'Geschicklichkeit', 'half': True, 'damage': '8d6', 'type': 'Blitz',
              'area': {'shape': 'linie', 'size': 20}, 'upcast': '1d6'},
    'Hast': {'kind': 'buff', 'buff': 'haste', 'range': 6, 'targets': 1, 'rounds': MINUTE,
             'note': 'endet Hast, setzt das Ziel einen Zug aus'},
    'Verlangsamen': {'kind': 'save', 'save': 'Weisheit', 'range': 24, 'area': {'shape': 'wuerfel', 'size': 8},
                     'side': 'foes', 'max_targets': 6, 'conditions': ('slowed',), 'rounds': MINUTE, 'repeat': True},
    'Vampirische Berührung': {'kind': 'attack', 'damage': '3d6', 'type': 'Nekrotisch', 'range': 1, 'upcast': '1d6',
                              'drain': True, 'rounds': MINUTE, 'sustain': {'timing': 'action', 'mode': 'recast'}},
    'Geisterwächter': {'kind': 'save', 'save': 'Weisheit', 'half': True, 'damage': '3d8', 'type': 'Gleißend',
                       'area': {'shape': 'aura', 'size': 3}, 'side': 'foes', 'upcast': '1d8', 'rounds': 100,
                       'zone': ('start', 'enter'), 'anchor': True, 'instant': False,
                       'note': 'begleiten dich; Gegner darin brauchen doppelte Bewegung'},
    'Massen-Heilendes Wort': {'kind': 'heal', 'heal': '1d4+MOD', 'range': 12, 'area': {'shape': 'kugel', 'size': 4},
                              'side': 'allies', 'bonus': True, 'upcast': '1d4'},
    'Furcht': {'kind': 'save', 'save': 'Weisheit', 'area': {'shape': 'kegel', 'size': 6},
               'conditions': ('frightened',), 'rounds': MINUTE, 'repeat': True},
    'Hypnotisches Muster': {'kind': 'save', 'save': 'Weisheit', 'range': 24, 'area': {'shape': 'wuerfel', 'size': 6},
                            'conditions': ('charmed', 'incapacitated'), 'rounds': MINUTE,
                            'note': 'endet nicht automatisch bei Schaden'},
    'Graupelsturm': {'kind': 'save', 'save': 'Geschicklichkeit', 'range': 30, 'area': {'shape': 'kugel', 'size': 8},
                     'conditions': ('prone',), 'rounds': MINUTE, 'zone': ('start', 'enter'), 'instant': False,
                     'zone_color': (0.75, 0.85, 0.95, 0.30), 'note': 'schwieriges Gelände; Sicht nicht berechnet'},
    'Stinkende Wolke': {'kind': 'save', 'save': 'Konstitution', 'range': 18, 'area': {'shape': 'kugel', 'size': 4},
                        'conditions': ('incapacitated',), 'rounds': 1, 'duration': MINUTE,
                        'not_vs': ('undead', 'construct'), 'zone': ('start',), 'instant': False,
                        'zone_color': (0.60, 0.70, 0.30, 0.32), 'note': 'würgt eine Runde lang'},
    'Blitz herbeirufen': {'kind': 'save', 'save': 'Geschicklichkeit', 'half': True, 'damage': '3d10', 'type': 'Blitz',
                          'range': 24, 'area': {'shape': 'kugel', 'size': 1}, 'upcast': '1d10', 'rounds': 100,
                          'sustain': {'timing': 'action', 'mode': 'recast'}},
    # -- Grad 4 und 5 --
    'Verdorren': {'kind': 'save', 'save': 'Konstitution', 'half': True, 'damage': '8d8', 'type': 'Nekrotisch',
                  'range': 6, 'upcast': '1d8'},
    'Kältekegel': {'kind': 'save', 'save': 'Konstitution', 'half': True, 'damage': '8d8', 'type': 'Kälte',
                   'area': {'shape': 'kegel', 'size': 12}, 'upcast': '1d8'},
    'Monster festhalten': {'kind': 'save', 'save': 'Weisheit', 'range': 18, 'conditions': ('paralyzed',),
                           'rounds': MINUTE, 'repeat': True},
    'Massen-Wundenheilen': {'kind': 'heal', 'heal': '3d8+MOD', 'range': 12, 'area': {'shape': 'kugel', 'size': 6},
                            'side': 'allies', 'upcast': '1d8'},
    'Eissturm': {'kind': 'save', 'save': 'Geschicklichkeit', 'half': True, 'damage': '2d8', 'type': 'Wucht',
                 'damage2': '4d6', 'type2': 'Kälte', 'range': 60, 'area': {'shape': 'kugel', 'size': 4}, 'upcast': '1d8',
                 'note': 'glatter Boden nicht berechnet'},
    'Phantastischer Mörder': {'kind': 'save', 'save': 'Weisheit', 'range': 24, 'conditions': ('frightened',),
                              'repeat': True, 'rounds': MINUTE, 'harm': '4d10', 'harm_type': 'Psychisch',
                              'upcast': '1d10'},
    'Schwarze Tentakel': {'kind': 'save', 'save': 'Geschicklichkeit', 'damage': '3d6', 'type': 'Wucht', 'range': 18,
                          'area': {'shape': 'wuerfel', 'size': 4}, 'conditions': ('restrained',), 'repeat': True,
                          'repeat_save': 'Stärke', 'rounds': MINUTE, 'zone': ('start', 'enter'), 'instant': False,
                          'held_damage': True,
                          'note': 'schwieriges Gelände; wer festhängt, erleidet zu Beginn seines Zugs 3W6; befreien '
                                  'mit Stärke-Rettungswurf am Zugende'},
    'Flammenschlag': {'kind': 'save', 'save': 'Geschicklichkeit', 'half': True, 'damage': '4d6', 'type': 'Feuer',
                      'damage2': '4d6', 'type2': 'Gleißend', 'range': 12, 'area': {'shape': 'kugel', 'size': 2},
                      'upcast': '1d6'},
    'Insektenplage': {'kind': 'save', 'save': 'Konstitution', 'half': True, 'damage': '4d10', 'type': 'Stich',
                      'range': 60, 'area': {'shape': 'kugel', 'size': 4}, 'upcast': '1d10', 'rounds': 100,
                      'zone': ('start', 'enter'), 'note': 'schwieriges Gelände'},
    'Tödliche Wolke': {'kind': 'save', 'save': 'Konstitution', 'half': True, 'damage': '5d8', 'type': 'Gift',
                       'range': 24, 'area': {'shape': 'kugel', 'size': 4}, 'upcast': '1d8', 'rounds': 100,
                       'zone': ('start', 'enter'), 'instant': False, 'note': 'die Wolke zieht nicht weiter'},
    'Ansteckung': {'kind': 'attack', 'range': 1, 'save': 'Konstitution', 'conditions': ('poisoned',), 'repeat': True,
                   'need': 3, 'note': 'drei gelungene Rettungswürfe heilen; die Krankheit bestimmt die Spielleitung'},
    # -- Grad 6 --
    'Wahre Sicht': {'kind': 'buff', 'buff': 'truesight', 'range': 1, 'targets': 1, 'rounds': 600},
    'Kettenblitz': {'kind': 'save', 'save': 'Geschicklichkeit', 'half': True, 'damage': '10d8', 'type': 'Blitz',
                    'range': 30, 'chain': 3, 'chain_range': 6, 'upcast_chain': 1,
                    'note': 'im Umkreis von 9 m um das erste Ziel'},
    'Auflösen': {'kind': 'save', 'save': 'Geschicklichkeit', 'damage': '10d6+40', 'type': 'Energie', 'range': 12,
                 'upcast': '3d6', 'disintegrate': True, 'note': 'wer auf 0 TP fällt, zerfällt zu Staub'},
    'Eiskugel': {'kind': 'save', 'save': 'Konstitution', 'half': True, 'damage': '10d6', 'type': 'Kälte', 'range': 60,
                 'area': {'shape': 'kugel', 'size': 12}, 'upcast': '1d6'},
    'Kreis des Todes': {'kind': 'save', 'save': 'Konstitution', 'half': True, 'damage': '8d6', 'type': 'Nekrotisch',
                        'range': 30, 'area': {'shape': 'kugel', 'size': 12}, 'upcast': '2d6'},
    'Sonnenstrahl': {'kind': 'save', 'save': 'Konstitution', 'half': True, 'damage': '6d8', 'type': 'Gleißend',
                     'area': {'shape': 'linie', 'size': 12}, 'conditions': ('blinded',), 'rounds': 1,
                     'duration': MINUTE, 'sustain': {'timing': 'action', 'mode': 'recast'}},
    'Verletzen': {'kind': 'save', 'save': 'Konstitution', 'half': True, 'damage': '14d6', 'type': 'Nekrotisch',
                  'range': 12, 'min_hp': True,
                  'note': 'senkt die TP nicht unter 1; geringere maximale TP nicht berechnet'},
    'Augenbiss': {'kind': 'save', 'save': 'Weisheit', 'range': 12, 'conditions': ('unconscious',), 'rounds': MINUTE,
                  'sustain': {'timing': 'action', 'mode': 'recast'}, 'note': 'Schlafen: Schaden weckt'},
    'Fleisch zu Stein': {'kind': 'save', 'save': 'Konstitution', 'range': 12, 'conditions': ('restrained',),
                         'repeat': True, 'need': 3, 'worse': 'petrified', 'rounds': MINUTE,
                         'not_vs': ('construct', 'elemental'),
                         'note': 'drei Fehlschläge am Zugende: versteinert, drei Erfolge: frei'},
    'Unwiderstehlicher Tanz': {'kind': 'word', 'range': 6, 'save': 'Weisheit', 'conditions': ('restrained',),
                               'repeat': True, 'immune': 'charmed', 'rounds': MINUTE,
                               'note': 'das Tanzen wirkt wie Festgesetzt'},
    # -- Grad 7 --
    'Feuersturm': {'kind': 'save', 'save': 'Geschicklichkeit', 'half': True, 'damage': '7d10', 'type': 'Feuer',
                   'range': 30, 'area': {'shape': 'wuerfel', 'size': 6},
                   'note': 'die zehn Würfel bilden zusammen eine Fläche von 9 × 9 m'},
    'Finger des Todes': {'kind': 'save', 'save': 'Konstitution', 'half': True, 'damage': '7d8+30', 'type': 'Nekrotisch',
                         'range': 12, 'note': 'Getötete als Zombie nicht berechnet'},
    'Prismatischer Strahl': {'kind': 'save', 'save': 'Geschicklichkeit', 'half': True, 'damage': '10d6',
                             'area': {'shape': 'kegel', 'size': 12}, 'rays': PRISM,
                             'note': 'W8 je Ziel: die Farbe bestimmt Schadensart oder Zustand'},
    'Verzögerter Feuerball': {'kind': 'save', 'save': 'Geschicklichkeit', 'half': True, 'damage': '12d6',
                              'type': 'Feuer', 'range': 30, 'area': {'shape': 'kugel', 'size': 4}, 'upcast': '1d6',
                              'note': 'explodiert sofort'},
    'Göttliches Wort': {'kind': 'save', 'save': 'Charisma', 'area': {'shape': 'aura', 'size': 6}, 'side': 'foes',
                        'bonus': True,
                        'tiers': ((20, 'kill', 0), (30, ('blinded', 'deafened', 'stunned'), 600),
                                  (40, ('blinded', 'deafened'), 100), (50, ('deafened',), MINUTE)),
                        'note': 'bei misslungenem Rettungswurf nach TP: bis 50 taub, bis 40 auch blind, bis 30 auch '
                                'betäubt, bis 20 tot'},
    # -- Grad 8 --
    'Sonnenfeuer': {'kind': 'save', 'save': 'Konstitution', 'half': True, 'damage': '12d6', 'type': 'Gleißend',
                    'range': 30, 'area': {'shape': 'kugel', 'size': 12}, 'conditions': ('blinded',), 'repeat': True,
                    'rounds': MINUTE},
    'Brandwolke': {'kind': 'save', 'save': 'Geschicklichkeit', 'half': True, 'damage': '10d8', 'type': 'Feuer',
                   'range': 30, 'area': {'shape': 'kugel', 'size': 4}, 'rounds': MINUTE, 'zone': ('enter', 'end'),
                   'note': 'die Wolke zieht nicht weiter'},
    'Schwachsinn': {'kind': 'save', 'save': 'Intelligenz', 'damage': '4d6', 'type': 'Psychisch', 'always': True,
                    'range': 30, 'conditions': ('feebleminded',),
                    'note': 'neuer Rettungswurf alle 30 Tage (Spielleitung)'},
    'Machtwort: Betäubung': {'kind': 'word', 'threshold': 150, 'range': 12, 'save': 'Konstitution',
                             'conditions': ('stunned',), 'repeat': True},
    # -- Grad 9 --
    'Meteorschwarm': {'kind': 'save', 'save': 'Geschicklichkeit', 'half': True, 'damage': '20d6', 'type': 'Feuer',
                      'damage2': '20d6', 'type2': 'Wucht', 'range': 200, 'area': {'shape': 'kugel', 'size': 8},
                      'note': 'eine der vier Kugeln'},
    'Seltsam': {'kind': 'save', 'save': 'Weisheit', 'range': 24, 'area': {'shape': 'kugel', 'size': 6}, 'side': 'foes',
                'conditions': ('frightened',), 'repeat': True, 'harm': '4d10', 'harm_type': 'Psychisch',
                'rounds': MINUTE},
    'Machtwort: Tod': {'kind': 'word', 'threshold': 100, 'kill': True, 'range': 12},
    # -- Heilung und Schutz --
    'Resistenz': {'kind': 'buff', 'buff': 'resistance', 'range': 1, 'targets': 1, 'rounds': MINUTE,
                  'note': 'wird von selbst eingesetzt, wenn ein Rettungswurf um höchstens 4 verfehlt wird'},
    'Heiligtum': {'kind': 'buff', 'buff': 'sanctuary', 'range': 6, 'targets': 1, 'bonus': True, 'rounds': MINUTE,
                  'note': 'endet, wenn das Ziel angreift oder einen Zauber gegen Gegner wirkt'},
    'Schutz vor Bösem und Gutem': {'kind': 'buff', 'buff': 'prot_evil', 'range': 1, 'targets': 1, 'rounds': 100,
                                   'note': 'Schutz vor Bezaubern, Verängstigen und Besessenheit regelt die '
                                           'Spielleitung'},
    'Beistand': {'kind': 'buff', 'buff': 'aid', 'range': 6, 'targets': 3, 'rounds': 4800, 'note': '8 Stunden'},
    'Gebet der Heilung': {'kind': 'heal', 'heal': '2d8+MOD', 'upcast': '1d8', 'self': True, 'side': 'allies',
                          'area': {'shape': 'kugel', 'size': 6}, 'max_targets': 6},
    'Kleine Wiederherstellung': {'kind': 'cure', 'range': 1, 'cure_one': True,
                                 'cures': ('paralyzed', 'blinded', 'poisoned', 'deafened', 'diseased', 'mad_brief')},
    'Rindenhaut': {'kind': 'buff', 'buff': 'barkskin', 'range': 1, 'targets': 1, 'rounds': 600},
    'Schutz vor Gift': {'kind': 'buff', 'buff': 'poison_ward', 'range': 1, 'targets': 1, 'rounds': 600},
    'Schutzbund': {'kind': 'buff', 'buff': 'warding_bond', 'range': 1, 'targets': 1, 'others': True, 'rounds': 600,
                   'note': 'endet, wenn du auf 0 TP fällst'},
    'Leuchtfeuer der Hoffnung': {'kind': 'buff', 'buff': 'beacon', 'range': 6, 'all': True, 'rounds': MINUTE},
    'Schutz vor Energie': {'kind': 'buff', 'buff': 'energy_ward', 'range': 1, 'targets': 1, 'rounds': 600,
                           'options': (('Säure', 'Säure'), ('Kälte', 'Kälte'), ('Feuer', 'Feuer'), ('Blitz', 'Blitz'),
                                       ('Donner', 'Donner'))},
    'Wiederbeleben': {'kind': 'revive', 'range': 1,
                      'note': 'nur innerhalb einer Minute nach dem Tod (prüft die Spielleitung)'},
    'Todesschutz': {'kind': 'buff', 'buff': 'death_ward', 'range': 1, 'targets': 1, 'rounds': 4800,
                    'note': '8 Stunden'},
    'Steinhaut': {'kind': 'buff', 'buff': 'stoneskin', 'range': 1, 'targets': 1, 'rounds': 600},
    'Feuerschild': {'kind': 'buff', 'buff': 'fire_shield', 'self': True, 'rounds': 100,
                    'options': (('warm', 'Warm: Kälteresistenz, Feuerschaden'),
                                ('kalt', 'Kalt: Feuerresistenz, Kälteschaden'))},
    'Bewegungsfreiheit': {'kind': 'buff', 'buff': 'freedom', 'range': 1, 'targets': 1, 'rounds': 600},
    'Wasseratmung': {'kind': 'buff', 'buff': 'water_breathing', 'range': 6, 'targets': 10, 'rounds': 14400,
                     'note': '24 Stunden'},
    'Wasserwandeln': {'kind': 'buff', 'buff': 'water_walk', 'range': 6, 'targets': 10, 'rounds': 600,
                      'note': '1 Stunde'},
    'Mächtige Wiederherstellung': {'kind': 'cure', 'range': 1, 'cure_one': True,
                                   'cures': ('petrified', 'feebleminded', 'charmed', 'mad', 'exhaustion')},
    'Heilung': {'kind': 'heal', 'heal': '70', 'upcast': '10', 'range': 12,
                'cures': ('blinded', 'deafened', 'feebleminded', 'diseased')},
    'Regenerieren': {'kind': 'heal', 'heal': '4d8+15', 'range': 1, 'regen': True, 'rounds': 600},
    'Heilige Aura': {'kind': 'buff', 'buff': 'holy_aura', 'range': 6, 'all': True, 'rounds': MINUTE,
                     'note': 'Unholde und Untote, die im Nahkampf treffen, werden bei misslungenem '
                             'Konstitutionsrettungswurf blind'},
    'Massenheilung': {'kind': 'heal', 'heal': '700', 'heal_pool': True, 'self': True, 'side': 'allies',
                      'area': {'shape': 'kugel', 'size': 12}, 'cures': ('blinded', 'deafened'),
                      'note': 'die am schwersten Verletzten zuerst'},
    'Voraussicht': {'kind': 'buff', 'buff': 'foresight', 'range': 1, 'targets': 1, 'rounds': 4800,
                    'note': '8 Stunden'},
    # -- Kampfverstärkungen --
    'Wahrer Schlag': {'kind': 'mark', 'buff': 'true_strike', 'range': 6, 'rounds': 2,
                      'note': 'gilt für deinen ersten Angriff gegen das Ziel ab deinem nächsten Zug'},
    'Shillelagh': {'kind': 'buff', 'buff': 'shillelagh', 'self': True, 'bonus': True, 'rounds': MINUTE,
                   'note': 'Keule oder Kampfstab in der Hand'},
    'Verderben': {'kind': 'save', 'save': 'Charisma', 'range': 6, 'area': {'shape': 'kugel', 'size': 2},
                  'side': 'foes', 'max_targets': 3, 'upcast_targets': 1, 'conditions': ('baned',), 'rounds': MINUTE,
                  'note': 'die Gegner, die dem Zielfeld am nächsten stehen'},
    'Langschritt': {'kind': 'buff', 'buff': 'longstrider', 'range': 1, 'targets': 1, 'upcast_targets': 1,
                    'rounds': 600},
    'Beschleunigter Rückzug': {'kind': 'buff', 'buff': 'retreat', 'self': True, 'bonus': True, 'rounds': 100},
    'Flammenklinge': {'kind': 'attack', 'damage': '3d6', 'type': 'Feuer', 'range': 1, 'bonus': True,
                      'upcast': '1d6', 'upcast_every': 2, 'rounds': 100, 'instant': False,
                      'sustain': {'timing': 'action', 'mode': 'recast', 'now': True, 'verb': 'angreifen'},
                      'note': 'Bonusaktion: die Klinge erscheint in deiner Hand'},
    'Vergrößern/Verkleinern': {'kind': 'save', 'save': 'Konstitution', 'range': 6, 'conditions': ('enlarged',),
                               'rounds': MINUTE, 'willing': True,
                               'options': (('vergroessern', 'Vergrößern: +1W4 Waffenschaden, Vorteil bei Stärke'),
                                           ('verkleinern', 'Verkleinern: −1W4 Waffenschaden, Nachteil bei Stärke')),
                               'option_conditions': {'vergroessern': 'enlarged', 'verkleinern': 'reduced'},
                               'note': 'ein Verbündeter macht keinen Rettungswurf'},
    'Zeichen des Richtens': {'kind': 'buff', 'buff': 'branding', 'self': True, 'bonus': True, 'rounds': MINUTE},
    'Blinzeln': {'kind': 'buff', 'buff': 'blink', 'self': True, 'rounds': MINUTE},
    'Fliegen': {'kind': 'buff', 'buff': 'fly', 'range': 1, 'targets': 1, 'upcast_targets': 1, 'rounds': 100},
    'Fluch': {'kind': 'save', 'save': 'Weisheit', 'range': 1, 'conditions': ('cursed',), 'rounds': MINUTE,
              'option_field': 'curse',
              'options': tuple((a, f'{a}: Nachteil bei {a}-Rettungswürfen') for a in
                               ('Stärke', 'Geschicklichkeit', 'Konstitution', 'Intelligenz', 'Weisheit', 'Charisma'))
              + (('Angriffe', 'Angriffe: Nachteil bei Angriffen gegen dich'),
                 ('Schaden', 'Schaden: +1W8 nekrotisch durch deine Waffenangriffe'),
                 ('Zögern', 'Zögern: Weisheitsrettungswurf zu Zugbeginn, sonst verfällt die Aktion'))},
    'Mächtige Unsichtbarkeit': {'kind': 'buff', 'buff': 'greater_invisibility', 'range': 1, 'targets': 1,
                                'rounds': MINUTE},
    'Dimensionstor': {'kind': 'teleport', 'range': 100, 'no_sight': True,
                      'note': 'Zielfeld antippen: frei, auch außer Sicht, ohne Gelegenheitsangriffe'},
    # -- Kontrolle --
    'Nebelwolke': {'kind': 'darkness', 'radius': 4, 'upcast_radius': 4, 'range': 24, 'rounds': 600, 'fog': True,
                   'note': 'stark verdunkelt: niemand sieht hinein oder hindurch, auch mit Dunkelsicht oder wahrer '
                           'Sicht nicht'},
    'Stille': {'kind': 'auto', 'range': 24, 'area': {'shape': 'kugel', 'size': 4}, 'rounds': 100, 'zone': ('silence',),
               'instant': False, 'silence': True, 'zone_color': (0.55, 0.60, 0.78, 0.28),
               'note': 'Taubheit und Immunität gegen Donnerschaden darin nicht berechnet'},
    'Gefühle besänftigen': {'kind': 'save', 'save': 'Charisma', 'range': 12, 'area': {'shape': 'kugel', 'size': 4},
                            'side': 'foes', 'only_vs': ('humanoid',), 'conditions': ('calmed',), 'rounds': MINUTE,
                            'calm_allies': True,
                            'note': 'Verbündete in der Kugel verlieren Bezaubert und Verängstigt'},
    'Magie bannen': {'kind': 'dispel', 'range': 24,
                     'note': 'auf eine Kreatur oder ein Feld mit Zauberfläche, Nebel oder Dunkelheit'},
    'Verwirrung': {'kind': 'save', 'save': 'Weisheit', 'range': 18, 'area': {'shape': 'kugel', 'size': 2},
                   'upcast_area': 1, 'conditions': ('confused',), 'repeat': True, 'rounds': MINUTE,
                   'note': 'zufälliges Umherlaufen bei einer 1 nicht berechnet'},
    'Verbannung': {'kind': 'save', 'save': 'Charisma', 'range': 12, 'conditions': ('banished',), 'rounds': MINUTE,
                   'note': 'kehrt zurück, wenn die Konzentration endet; mehr Ziele auf höherem Grad nicht berechnet'},
    'Verwandlung': {'kind': 'save', 'save': 'Weisheit', 'range': 12, 'side': 'foes', 'conditions': ('polymorphed',),
                    'rounds': 100, 'note': 'nur gegen Gegner: wird zu einem harmlosen Tier mit 1 TP'},
    'Tier beherrschen': {'kind': 'save', 'save': 'Weisheit', 'range': 12, 'side': 'foes', 'only_vs': ('beast',),
                         'conditions': ('dominated',), 'rounds': MINUTE, 'immune': 'charmed', 'dominate': True,
                         'save_adv': 'Vorteil im Kampf'},
    'Person beherrschen': {'kind': 'save', 'save': 'Weisheit', 'range': 12, 'side': 'foes', 'only_vs': ('humanoid',),
                           'conditions': ('dominated',), 'rounds': MINUTE, 'immune': 'charmed', 'dominate': True,
                           'save_adv': 'Vorteil im Kampf'},
    'Monster beherrschen': {'kind': 'save', 'save': 'Weisheit', 'range': 12, 'side': 'foes',
                            'conditions': ('dominated',), 'rounds': 600, 'immune': 'charmed', 'dominate': True,
                            'save_adv': 'Vorteil im Kampf'},
    'Ebenenwechsel': {'kind': 'save', 'save': 'Charisma', 'range': 1, 'side': 'foes', 'banish': True,
                      'note': 'das Ziel landet auf einer anderen Ebene; der Nahkampf-Zauberangriff vorher ist nicht '
                              'berechnet'},
    'Labyrinth': {'kind': 'word', 'range': 12, 'save': 'Intelligenz', 'conditions': ('banished',), 'repeat': True,
                  'repeat_dc': 20, 'rounds': 100,
                  'note': 'zum Entkommen ein Intelligenzwurf gegen SG 20 am Ende jedes Zugs'},
    'Einkerkerung': {'kind': 'save', 'save': 'Weisheit', 'range': 6, 'side': 'foes', 'banish': True,
                     'note': 'die Kreatur ist gebunden und verlässt den Kampf'},
    'Böses und Gutes bannen': {'kind': 'buff', 'buff': 'dispel_evil', 'self': True, 'rounds': MINUTE,
                               'note': 'Bannen durch Berührung regelt die Spielleitung'},
    # -- Beschwörungen --
    'Tiere herbeizaubern': {'kind': 'summon', 'range': 12, 'rounds': 600,
                            'options': summons.options('Tiere herbeizaubern'),
                            'note': 'Feengeister in Tiergestalt'},
    'Niedere Elementare herbeizaubern': {'kind': 'summon', 'range': 18, 'rounds': 600,
                                         'options': summons.options('Niedere Elementare herbeizaubern')},
    'Waldwesen herbeizaubern': {'kind': 'summon', 'range': 12, 'rounds': 600,
                                'options': summons.options('Waldwesen herbeizaubern')},
    'Elementar herbeizaubern': {'kind': 'summon', 'range': 18, 'rounds': 600,
                                'options': summons.options('Elementar herbeizaubern'),
                                'note': 'höherer Herausforderungsgrad auf höherem Grad nicht berechnet'},
    'Fee herbeizaubern': {'kind': 'summon', 'range': 18, 'rounds': 600, 'options': summons.options('Fee herbeizaubern'),
                          'note': 'höherer Herausforderungsgrad auf höherem Grad nicht berechnet'},
    'Tote beleben': {'kind': 'summon', 'range': 2, 'options': summons.options('Tote beleben'),
                     'note': 'gehorchen 24 Stunden; die Leiche oder die Knochen regelt die Spielleitung'},
    'Untote erschaffen': {'kind': 'summon', 'range': 2, 'options': summons.options('Untote erschaffen'),
                          'note': 'nur nachts; gehorchen 24 Stunden'},
    'Ross finden': {'kind': 'summon', 'range': 6, 'options': summons.options('Ross finden'),
                    'note': 'ein neues Ross ersetzt das alte; berittener Kampf regelt die Spielleitung'},
    'Vertrauten finden': {'kind': 'summon', 'range': 2, 'options': summons.options('Vertrauten finden'),
                          'note': 'ein neuer Vertrauter ersetzt den alten; die Hilfeaktion regelt die Spielleitung'},
    'Phantomross': {'kind': 'summon', 'range': 6, 'options': summons.options('Phantomross'),
                    'note': 'Reittier für eine Stunde'},
    'Riesisch Insect': {'kind': 'summon', 'range': 6, 'rounds': 100, 'options': summons.options('Riesisch Insect'),
                        'note': 'die gewöhnlichen Insekten in Reichweite regelt die Spielleitung'},
    'Conjure Celestisch': {'kind': 'summon', 'range': 18, 'rounds': 600,
                           'options': summons.options('Conjure Celestisch')},
    'Treuer Hund': {'kind': 'summon', 'range': 6, 'rounds': 4800,
                    'note': 'bleibt an seinem Platz; Bellen bei Unsichtbaren regelt die Spielleitung'},
    'Gegenstände beleben': {'kind': 'summon', 'range': 24, 'rounds': MINUTE,
                            'options': summons.options('Gegenstände beleben'),
                            'note': 'zwei Gegenstände mehr je höherem Grad'},
    'Glaubenswächter': {'kind': 'save', 'save': 'Geschicklichkeit', 'half': True, 'damage': '20', 'type': 'Gleißend',
                        'range': 6, 'area': {'shape': 'kugel', 'size': 2}, 'side': 'foes', 'rounds': 4800,
                        'zone': ('start', 'enter'), 'instant': False, 'zone_pool': 60,
                        'zone_color': (0.95, 0.85, 0.45, 0.26),
                        'note': 'verschwindet, nachdem er 60 Schaden verteilt hat'},
    'Arkanes Schwert': {'kind': 'attack', 'damage': '3d10', 'type': 'Energie', 'range': 12, 'rounds': MINUTE,
                        'sustain': {'timing': 'bonus', 'mode': 'recast'}},
    'Arkane Hand': {'kind': 'attack', 'damage': '4d8', 'type': 'Energie', 'range': 24, 'upcast': '2d8',
                    'rounds': MINUTE, 'sustain': {'timing': 'bonus', 'mode': 'recast'},
                    'note': 'geballte Faust; Kraftvolle, Greifende und Schützende Hand regelt die Spielleitung'},
    # -- Wände und Gelände --
    'Stachelwuchs': {'kind': 'auto', 'damage': '2d4', 'type': 'Stich', 'range': 30,
                     'area': {'shape': 'kugel', 'size': 4}, 'rounds': 100, 'zone': ('enter',), 'per_step': True,
                     'instant': False, 'zone_color': (0.45, 0.62, 0.28, 0.3),
                     'note': 'Schaden je Feld, das sich eine Kreatur darin bewegt; schwieriges Gelände'},
    'Windwall': {'kind': 'save', 'save': 'Stärke', 'half': True, 'damage': '3d8', 'type': 'Wucht', 'range': 24,
                 'area': {'shape': 'wand', 'size': 10}, 'rounds': MINUTE, 'zone': ('wind',), 'wind': True,
                 'zone_color': (0.78, 0.88, 0.98, 0.26),
                 'note': 'trifft beim Entstehen; Fernkampfangriffe mit Waffen durch die Wand verfehlen'},
    'Feuerwand': {'kind': 'save', 'save': 'Geschicklichkeit', 'half': True, 'damage': '5d8', 'type': 'Feuer',
                  'range': 24, 'upcast': '1d8', 'area': {'shape': 'wand', 'size': 12}, 'rounds': MINUTE,
                  'zone': ('enter', 'end'), 'zone_color': (1.0, 0.45, 0.1, 0.34),
                  'note': 'Ringform und die heiße Seite regelt die Spielleitung'},
    'Klingenschranke': {'kind': 'save', 'save': 'Geschicklichkeit', 'half': True, 'damage': '6d10', 'type': 'Hieb',
                        'range': 18, 'area': {'shape': 'wand', 'size': 20}, 'rounds': MINUTE,
                        'zone': ('enter', 'start'), 'instant': False, 'zone_color': (0.82, 0.82, 0.88, 0.32),
                        'note': 'schwieriges Gelände; Deckung nicht berechnet'},
    'Dornenwand': {'kind': 'save', 'save': 'Geschicklichkeit', 'half': True, 'damage': '7d8', 'type': 'Stich',
                   'range': 24, 'upcast': '1d8', 'area': {'shape': 'wand', 'size': 12}, 'rounds': MINUTE,
                   'zone': ('enter', 'end'), 'zone_color': (0.28, 0.5, 0.2, 0.36),
                   'note': 'trifft beim Entstehen; jedes Feld darin kostet vierfache Bewegung; Sicht nicht berechnet'},
    'Kraftwand': {'kind': 'auto', 'range': 24, 'area': {'shape': 'wand', 'size': 20}, 'rounds': 100,
                  'zone': ('wall',), 'instant': False, 'barrier': True, 'zone_color': (0.6, 0.82, 1.0, 0.24),
                  'note': 'unsichtbar und unzerstörbar: niemand kommt hindurch; Felder mit Figuren bleiben frei'},
    'Steinwand': {'kind': 'auto', 'range': 24, 'area': {'shape': 'wand', 'size': 20}, 'rounds': 100,
                  'zone': ('wall',), 'instant': False, 'barrier': 'opaque', 'zone_color': (0.6, 0.55, 0.5, 0.2),
                  'note': 'nach 10 Minuten dauerhaft; Felder mit Figuren bleiben frei'},
    'Eiswand': {'kind': 'save', 'save': 'Geschicklichkeit', 'half': True, 'damage': '10d6', 'type': 'Kälte',
                'range': 24, 'upcast': '2d6', 'area': {'shape': 'wand', 'size': 20}, 'rounds': 100, 'zone': ('wall',),
                'barrier': 'opaque', 'zone_color': (0.7, 0.9, 1.0, 0.24),
                'note': 'trifft beim Entstehen; Felder mit Figuren bleiben frei; Durchbrechen regelt die Spielleitung'},
    'Prismatische Wand': {'kind': 'auto', 'range': 12, 'area': {'shape': 'wand', 'size': 18}, 'rounds': 100,
                          'zone': ('wall',), 'instant': False, 'barrier': 'opaque',
                          'zone_color': (0.85, 0.5, 0.95, 0.26),
                          'note': 'Blenden und die sieben Schichten beim Durchqueren regelt die Spielleitung'},
    'Erdbeben': {'kind': 'save', 'save': 'Geschicklichkeit', 'range': 100, 'area': {'shape': 'kugel', 'size': 20},
                 'conditions': ('prone',), 'rounds': MINUTE, 'zone': ('start',),
                 'zone_color': (0.55, 0.42, 0.3, 0.22),
                 'note': 'schwieriges Gelände; Risse, Einstürze und Konzentrationswürfe regelt die Spielleitung'},
    'Schweben': {'kind': 'save', 'save': 'Konstitution', 'range': 12, 'conditions': ('levitated',), 'rounds': 100,
                 'willing': True, 'note': 'Verbündete schweben ohne Rettungswurf'},
    'Schwerkraft umkehren': {'kind': 'save', 'save': 'Geschicklichkeit', 'range': 20,
                             'area': {'shape': 'kugel', 'size': 10}, 'conditions': ('levitated',), 'rounds': MINUTE,
                             'note': 'der Rettungswurf zählt als Festhalten; Fallschaden am Ende regelt die '
                                     'Spielleitung'},
    'Elastische Kugel': {'kind': 'save', 'save': 'Geschicklichkeit', 'range': 6, 'conditions': ('enclosed',),
                         'rounds': MINUTE, 'willing': True,
                         'note': 'ein Verbündeter in der Kugel ist geschützt, kann aber nicht heraus wirken'},
    'Kraftkäfig': {'kind': 'word', 'range': 20, 'area': {'shape': 'wuerfel', 'size': 2}, 'conditions': ('caged',),
                   'rounds': 600, 'note': 'Charisma-Rettungswurf nur gegen Teleport hinaus'},
    'Antimagisches Feld': {'kind': 'auto', 'self': True, 'area': {'shape': 'aura', 'size': 2}, 'rounds': 600,
                           'zone': ('silence',), 'anchor': True, 'instant': False, 'silence': True, 'no_magic': True,
                           'zone_color': (0.5, 0.5, 0.6, 0.26),
                           'note': 'darin kann niemand zaubern; Zauberwirkungen und magische Gegenstände darin regelt '
                                   'die Spielleitung'},
    # Letzte Kampfzauber: Zeit, Ebenen, Schutz und Wiederauferstehung
    'Zeitstopp': {'kind': 'buff', 'buff': 'time_stop', 'self': True, 'rounds': MINUTE,
                  'note': '1W4+1 weitere Züge direkt nacheinander; ein Angriff oder Zauber auf eine andere Kreatur '
                          'beendet ihn'},
    'Ätherischsein': {'kind': 'buff', 'buff': 'ethereal', 'self': True, 'rounds': 4800,
                      'note': '8 Stunden; beenden über „Fähigkeit“ (Aktion); weitere Kreaturen auf höherem Grad und '
                              'Bewegung durch Wände regelt die Spielleitung'},
    'Gasförmige Gestalt': {'kind': 'buff', 'buff': 'gaseous', 'range': 1, 'targets': 1, 'rounds': 600,
                           'note': 'nur für die eigene Seite'},
    'Gedankenleere': {'kind': 'buff', 'buff': 'mind_blank', 'range': 1, 'targets': 1, 'rounds': 14400,
                      'note': '24 Stunden; Schutz vor Gedankenlesen und Erkenntniszaubern regelt die Spielleitung'},
    'Heldenmahl': {'kind': 'buff', 'buff': 'heroes_feast', 'range': 6, 'all': True, 'rounds': 14400,
                   'note': '24 Stunden; die maximalen TP steigen für alle um denselben Wurf 2W10'},
    'Fähigkeit verbessern': {'kind': 'buff', 'buff': 'enhance', 'range': 1, 'targets': 1, 'upcast_targets': 1,
                             'rounds': 600,
                             'options': (('Bär', 'Bärenausdauer: 2W6 temporäre TP, Vorteil bei Konstitutionswürfen'),
                                         ('Stier', 'Stierkraft: Vorteil bei Stärkewürfen'),
                                         ('Katze', 'Katzenanmut: Vorteil bei Geschicklichkeitswürfen'),
                                         ('Adler', 'Adlerpracht: Vorteil bei Charismawürfen'),
                                         ('Eule', 'Eulenweisheit: Vorteil bei Weisheitswürfen'),
                                         ('Fuchs', 'Fuchslist: Vorteil bei Intelligenzwürfen'))},
    'Kugel der Unverwundbarkeit': {'kind': 'auto', 'self': True, 'area': {'shape': 'aura', 'size': 2},
                                   'rounds': MINUTE, 'zone': ('globe',), 'anchor': True, 'instant': False, 'globe': 5,
                                   'zone_color': (0.98, 0.86, 0.45, 0.22),
                                   'note': 'nur Zauber von außerhalb; Flächen, die schon liegen, regelt die '
                                           'Spielleitung'},
    'Sturm der Vergeltung': {'kind': 'save', 'save': 'Konstitution', 'damage': '2d6', 'type': 'Donner', 'range': 100,
                             'area': {'shape': 'kugel', 'size': 20}, 'conditions': ('deafened',), 'rounds': MINUTE,
                             'zone': ('start',), 'zone_damage': '1d6', 'zone_type': 'Säure', 'zone_auto': True,
                             'held_damage': True, 'zone_color': (0.35, 0.4, 0.5, 0.28),
                             'note': 'danach Säureregen zu Beginn jedes Zugs; Blitze, Hagel und Sturm ab der dritten '
                                     'Runde regelt die Spielleitung'},
    'Tote erwecken': {'kind': 'revive', 'range': 1, 'note': 'Tod höchstens 10 Tage her; −4 auf Würfe bis zu vier langen Rasten regelt die '
                              'Spielleitung'},
    'Wiederauferstehung': {'kind': 'revive', 'range': 1, 'revive_hp': 'full',
                           'note': 'Tod höchstens 100 Jahre her'},
    'Wahre Wiederauferstehung': {'kind': 'revive', 'range': 1, 'revive_hp': 'full',
                                 'revive_clean': True, 'note': 'auch ohne Körper; alle Zustände enden'},
    'Reinkarnation': {'kind': 'revive', 'range': 1, 'revive_hp': 'full',
                      'note': 'neuer Körper: das neue Volk würfelt die Spielleitung'},
}

# Zauber aus dem Volk (Hochelf-Zaubertrick, Tiefling, Dunkelelf) nutzen dieses Attribut, wenn die Klasse keines hat.
# Zauber, die Konzentration erfordern: ein neuer beendet den alten, Schaden erzwingt Rettungswürfe
CONCENTRATION = frozenset({
    'Abscheuliches Lachen', 'Verstricken', 'Mondstrahl', 'Flammende Kugel', 'Person festhalten', 'Netz',
    'Geisterwächter', 'Furcht', 'Hypnotisches Muster', 'Monster festhalten', 'Segen', 'Schild des Glaubens',
    'Fluch', 'Unsichtbarkeit', 'Hast', 'Verlangsamen', 'Fliegen', 'Verschwimmen', 'Feenfeuer', 'Göttliche Gunst',
    'Heldenmut', 'Zeichen des Jägers', 'Magische Waffe', 'Tanzende Lichter', 'Dunkelheit',
    'Windstoß', 'Strahl der Entkräftung', 'Metall erhitzen', 'Graupelsturm', 'Stinkende Wolke', 'Blitz herbeirufen',
    'Phantastischer Mörder', 'Schwarze Tentakel', 'Insektenplage', 'Tödliche Wolke', 'Sonnenstrahl', 'Augenbiss',
    'Fleisch zu Stein', 'Unwiderstehlicher Tanz', 'Brandwolke', 'Seltsam', 'Resistenz', 'Schutz vor Bösem und Gutem',
    'Rindenhaut', 'Leuchtfeuer der Hoffnung', 'Schutz vor Energie', 'Steinhaut', 'Heilige Aura',
    'Wahrer Schlag', 'Verderben', 'Beschleunigter Rückzug', 'Flammenklinge', 'Vergrößern/Verkleinern',
    'Zeichen des Richtens', 'Mächtige Unsichtbarkeit', 'Nebelwolke', 'Stille', 'Gefühle besänftigen', 'Verwirrung',
    'Verbannung', 'Verwandlung', 'Tier beherrschen', 'Person beherrschen', 'Monster beherrschen', 'Labyrinth',
    'Böses und Gutes bannen', 'Tiere herbeizaubern', 'Niedere Elementare herbeizaubern', 'Waldwesen herbeizaubern',
    'Elementar herbeizaubern', 'Fee herbeizaubern', 'Gegenstände beleben', 'Arkanes Schwert', 'Arkane Hand',
    'Riesisch Insect', 'Conjure Celestisch', 'Stachelwuchs', 'Windwall', 'Feuerwand', 'Klingenschranke',
    'Dornenwand', 'Kraftwand', 'Steinwand', 'Erdbeben', 'Schweben', 'Schwerkraft umkehren', 'Elastische Kugel',
    'Antimagisches Feld', 'Gasförmige Gestalt', 'Fähigkeit verbessern', 'Kugel der Unverwundbarkeit',
    'Sturm der Vergeltung',
}) | frozenset(n for n, m in META.items() if m[3] and n != 'Verzögerter Feuerball')  # explodiert hier sofort
# Zauber, die als Reaktion von selbst gewirkt werden (core/game_reactions.py), nicht über die Zauberauswahl
REACTION_SPELLS = ('Schild', 'Höllischer Tadel')
SHIELD_SPELL = 'Schild'
REBUKE_SPELL = 'Höllischer Tadel'  # Reaktion auf Schaden: 2W10 Feuer, GE-Rettungswurf für die Hälfte
REBUKE_RANGE = 12

TIMES = {'action': 'Aktion', 'bonus': 'Bonusaktion', 'reaction': 'Reaktion'}
LONG_COMBAT = '1 Minute'  # so lange Zauber gehen auch im Kampf: 10 Runden lang jede Runde die Aktion
LONG_COMBAT_TURNS = 10
RITUAL_CLASSES = ('Barde', 'Kleriker', 'Druide', 'Magier')  # Ritualzauber (Hexenmeister nur mit Buch der Schatten)
NARRATIVE_NOTE = 'Die Wirkung beschreibt die Spielleitung.'
_COMPONENTS = {'V': 'V', 'S': 'G', 'M': 'M'}  # verbal, Gesten, Material

RACE_ABILITY = {'Elf (Hochelf)': 'Intelligenz', 'Tiefling': 'Charisma', 'Elf (Dunkelelf)': 'Charisma'}
SHAPES = {'kugel': 'Kugel', 'kegel': 'Kegel', 'linie': 'Linie', 'wuerfel': 'Würfel', 'aura': 'Umkreis', 'wand': 'Wand'}
_DICE = re.compile(r'^(\d+)d(\d+)$')


def spell_level(name):
    from utils.data_manager import SPELL_DATA
    level = (SPELL_DATA.get(name) or {}).get('level')
    return level if type(level) is int else None


def meta(name):
    """(englischer Name, Wirkzeit, Ritual, Konzentration, Dauer, Reichweite, Komponenten) aus core/spell_meta.py."""
    return META.get(name) or ('', 'action', False, False, 'sofort', 'selbst', '')


def casting_time(name):
    """'action', 'bonus', 'reaction' oder ein Text wie '1 Minute'."""
    return meta(name)[1]


def long_cast(name):
    """Wirkzeit länger als eine Aktion als Text ('1 Minute', '10 Minuten', '1 Stunde' …) oder None."""
    time = casting_time(name)
    return None if time in TIMES else time


def is_ritual(name):
    return bool(meta(name)[2])


def can_ritual(character, name):
    """Als Ritual wirken (ohne Zauberplatz, 10 Minuten länger): Barde, Kleriker, Druide und Magier."""
    if not is_ritual(name) or name not in known(character):
        return False
    from core import class_features as cf
    return any(cf.level_in(character, cls) for cls in RITUAL_CLASSES)


def duration_rounds(name):
    """Wirkungsdauer in Runden (1 Minute = 10); 0 bei sofort, bis gebannt oder besonders."""
    match = re.match(r'(\d+) (Runde|Minute|Stunde|Tag)', meta(name)[4])
    if not match:
        return 0
    return int(match.group(1)) * {'Runde': 1, 'Minute': MINUTE, 'Stunde': 60 * MINUTE,
                                  'Tag': 1440 * MINUTE}[match.group(2)]


def narrative(name):
    """Zauber ohne eigene Kartenwirkung: Die App zieht Zauberplatz und Aktion ab, beginnt die Konzentration und
    zeigt den Text; was er bewirkt, entscheidet die Spielleitung (Identifizieren, Teleportieren …)."""
    return name in META and name not in EFFECTS and name not in REACTION_SPELLS


def effect_of(name):
    """Kartenwirkung aus EFFECTS; für Erzählzauber eine schlichte Wirkung ohne Ziel."""
    effect = EFFECTS.get(name)
    if effect is not None or not narrative(name):
        return effect
    time = casting_time(name)
    return {'kind': 'narrative', 'self': True, 'bonus': time == 'bonus', 'reaction': time == 'reaction'}


def info_line(name):
    """„Wirkzeit 1 Aktion · Reichweite 18 m · V, G, M · Dauer 1 Minute · Konzentration · Ritual“."""
    _en, time, ritual, conc, duration, reach, comps = meta(name)
    parts = [f"Wirkzeit {'1 ' + TIMES[time] if time in TIMES else time}", f'Reichweite {reach}',
             ', '.join(_COMPONENTS.get(c, c) for c in comps), f'Dauer {duration}']
    if conc:
        parts.append('Konzentration')
    if ritual:
        parts.append('Ritual')
    return ' · '.join(p for p in parts if p)


def short_desc(name, limit=200):
    """Anfang der Beschreibung bis zum letzten ganzen Satz vor ``limit`` Zeichen."""
    from utils.data_manager import SPELL_DATA
    text = ' '.join(str((SPELL_DATA.get(name) or {}).get('desc', '')).split('Auf höheren Stufen')[0].split())
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind('. '), cut.rfind('! '), cut.rfind('? '))
    return cut[:end + 1] if end > limit // 3 else cut.rsplit(' ', 1)[0] + ' …'


def known(character):
    return {s for spells in (getattr(character, 'spells', None) or {}).values() for s in spells}


def casting_ability(character, spell=None):
    from core import race_traits
    if spell and spell in race_traits.race_spell_names(character) and race_traits.spell_ability(character):
        return race_traits.spell_ability(character)  # Zauber aus dem Volk: Attribut des Volks
    return spellcasting_ability(character, spell) or RACE_ABILITY.get(getattr(character, 'race', ''), 'Charisma')


def casting_numbers(character, spell=None):
    """(Angriffsbonus, Rettungswurf-SG, Modifikator) für Zauber dieses Charakters."""
    mod = ability_modifier(character, casting_ability(character, spell))
    bonus = proficiency_bonus(character.level) + mod
    return bonus, 8 + bonus, mod


def cantrip_tier(level):
    return 1 + (level >= 5) + (level >= 11) + (level >= 17)


def free_slot_levels(character, spell):
    """Grade, auf denen der Zauber gerade gewirkt werden kann (Zaubertricks: [0])."""
    level = spell_level(spell)
    if level is None:
        return []
    if level == 0:
        return [0]
    out = set()
    for key, count in (getattr(character, 'current_spell_slots', None) or {}).items():
        try:
            slot = int(key)
        except (TypeError, ValueError):
            continue
        if slot >= level and type(count) is int and count > 0:
            out.add(slot)
    race_key = race_cast(character, spell)
    if race_key:
        from core import race_traits
        out.add(race_traits.race_spell_entry(character, spell)[0])
    return sorted(out)


def race_cast(character, spell, slot_level=None):
    """Zauber aus dem Volk, einmal pro langer Rast ohne Zauberplatz: Ressourcen-Schlüssel oder ''."""
    from core import class_features as cf
    from core import race_traits
    entry = race_traits.race_spell_entry(character, spell)
    if not entry or not entry[0] or not entry[1]:
        return ''
    if slot_level is not None and slot_level != entry[0]:
        return ''
    return entry[1] if cf.resource_left(character, entry[1]) > 0 else ''


def pay(character, spell, slot_level=None):
    """Verbraucht den Zauber aus dem Volk (wenn frei und der Grad passt) oder einen Zauberplatz.
    ValueError, wenn nichts frei ist. Liefert eine Notiz für die Meldung."""
    from core import class_features as cf
    level = spell_level(spell)
    if not level:
        return ''
    key = race_cast(character, spell, slot_level)
    if key:
        cf.spend(character, key)
        return 'aus dem Volk, ohne Zauberplatz'
    slot = str(slot_level if slot_level is not None else level)
    slots = getattr(character, 'current_spell_slots', None) or {}
    if not isinstance(slots.get(slot), int) or slots[slot] <= 0:
        raise ValueError('Keine Zauberplätze auf diesem Grad verfügbar.')
    slots[slot] -= 1
    character.current_spell_slots = slots
    return ''


def castable(character, reactions_only=False):
    """Bekannte Zauber: [{'name', 'level', 'effect', 'slots', 'ritual'}], Zaubertricks zuerst. Erzählzauber haben
    effect['kind'] == 'narrative'. ``reactions_only``: nur Reaktionszauber (Gegenzauber, Federfall)."""
    out = []
    for name in known(character):
        effect = effect_of(name)
        level = spell_level(name)
        if effect is None or level is None or (reactions_only and not effect.get('reaction')):
            continue
        out.append({'name': name, 'level': level, 'effect': effect, 'slots': free_slot_levels(character, name),
                    'ritual': can_ritual(character, name)})
    return sorted(out, key=lambda e: (e['level'], e['name']))


def _scale(dice, factor):
    """„2d6+3“ × factor beim Würfelanteil: Zaubertricks auf höheren Stufen."""
    parts = []
    for sign, part in re.findall(r'([+-]?)([^+-]+)', str(dice)):
        match = _DICE.match(part)
        parts.append(sign + (f'{int(match.group(1)) * factor}d{match.group(2)}' if match else part))
    return ''.join(parts).lstrip('+')


def _add(dice, extra, times):
    """„8d6“ + 2 × „1d6“ = „10d6“; Würfel gleicher Art und feste Zahlen werden zusammengefasst."""
    if not times or not extra:
        return dice
    counts, flat, mod = {}, 0, ''
    for sign, part in re.findall(r'([+-]?)([^+-]+)', '+'.join([str(dice)] + [str(extra)] * times)):
        factor = -1 if sign == '-' else 1
        match = _DICE.match(part)
        if match:
            counts[int(match.group(2))] = counts.get(int(match.group(2)), 0) + factor * int(match.group(1))
        elif part == 'MOD':
            mod = '+MOD'
        else:
            flat += factor * int(part)
    text = '+'.join(f'{n}d{sides}' for sides, n in sorted(counts.items(), reverse=True) if n > 0)
    return (text + (f'{flat:+d}' if flat else '') + mod).lstrip('+')


def build(character, name, slot_level, numbers=None, caster_level=None):
    """Fähigkeit für combat.resolve, schon mit Angriffsbonus, SG, Skalierung und Strahlen. ValueError bei Unsinn.
    ``numbers`` (Angriffsbonus, SG, Modifikator) und ``caster_level`` ersetzen die Werte des Charakters (Gegner mit
    Zauberwirken aus dem Werteblock)."""
    effect = EFFECTS.get(name)
    level = spell_level(name)
    if effect is None or level is None:
        raise ValueError('Dieser Zauber hat auf der Karte keine Wirkung.')
    if level == 0:
        slot_level = 0
    elif type(slot_level) is not int or slot_level < level or slot_level > 9:
        raise ValueError('Ungültiger Zaubergrad.')
    bonus, dc, mod = numbers if numbers is not None else casting_numbers(character, name)
    action = {k: v for k, v in effect.items() if k not in ('note', 'upcast', 'upcast_every', 'upcast_beams',
                                                           'cantrip_beams', 'upcast_targets', 'upcast_chain',
                                                           'options', 'option_conditions', 'option_field',
                                                           'upcast_radius', 'upcast_area')}
    action.update(magical=True, spell=True, to_hit=bonus, dc=dc, mod=mod, beams=int(effect.get('beams', 1)))
    if level == 0:
        tier = cantrip_tier(int(caster_level or getattr(character, 'level', 1) or 1))
        if effect.get('cantrip_beams'):
            action['beams'] = tier
        elif effect.get('damage'):
            action['damage'] = _scale(effect['damage'], tier)
    else:
        steps = (slot_level - level) // int(effect.get('upcast_every', 1))
        key = 'heal' if effect.get('kind') == 'heal' else 'damage'
        if effect.get('upcast') and key in effect:
            action[key] = _add(effect[key], effect['upcast'], steps)
        action['beams'] += int(effect.get('upcast_beams', 0)) * (slot_level - level)
        if effect.get('kind') == 'sleep':
            action['pool'] = _add(effect['pool'], effect.get('upcast'), slot_level - level)
        if effect.get('kind') == 'buff':
            action['targets'] = int(effect.get('targets', 1)) + int(effect.get('upcast_targets', 0)) * (slot_level - level)
        elif effect.get('max_targets') and effect.get('upcast_targets'):  # Verderben: mehr Ziele
            action['max_targets'] = int(effect['max_targets']) + int(effect['upcast_targets']) * (slot_level - level)
        if effect.get('buff') == 'branding':  # Zeichen des Richtens: +1W6 je höherem Grad
            action['dice'] = 2 + slot_level - level
        if effect.get('upcast_radius'):  # Nebelwolke: größerer Radius
            action['radius'] = int(effect['radius']) + int(effect['upcast_radius']) * (slot_level - level)
        if effect.get('upcast_area') and effect.get('area'):  # Verwirrung: größere Kugel
            action['area'] = dict(effect['area'], size=int(effect['area']['size'])
                                  + int(effect['upcast_area']) * (slot_level - level))
        if effect.get('kind') == 'temp':
            action['temp'] = _add(effect['temp'], effect.get('upcast'), slot_level - level)
        if effect.get('buff') == 'magic_weapon':
            action['weapon_bonus'] = 1 + (slot_level >= 4) + (slot_level >= 6)
        if effect.get('buff') == 'aid':  # Beistand: +5 TP, je höherem Grad 5 mehr
            action['max_hp'] = 5 * (slot_level - 1)
        if effect.get('chain'):
            action['chain'] = int(effect['chain']) + int(effect.get('upcast_chain', 0)) * (slot_level - level)
        if effect.get('harm') and 'damage' not in effect:  # Phantastischer Mörder: höherer Grad, mehr Schaden
            action['harm'] = _add(effect['harm'], effect.get('upcast'), steps)
    if effect.get('all'):  # Leuchtfeuer der Hoffnung, Heilige Aura: alle Verbündeten in Reichweite
        action['targets'] = 99
    if (effect.get('conditions') or effect.get('banish')) and 'damage' not in action:
        action['damage'] = '0'
    return action


def summary(character, name, slot_level=None):
    """Kurzbeschreibung für das Auswahlfenster: „Angriff +5 · 1W10 Feuer · Reichweite 24 Felder“."""
    level = spell_level(name) or 0
    if narrative(name):  # Erzählzauber: Wirkzeit, Reichweite, Dauer und der Anfang der Beschreibung
        return f'{info_line(name)}\n{short_desc(name, 160)} {NARRATIVE_NOTE}'
    try:
        action = build(character, name, slot_level if slot_level is not None else level)
    except ValueError as exc:
        return str(exc)
    effect = EFFECTS[name]
    parts = []
    kind = action.get('kind')
    if kind == 'attack':
        parts.append(f"Angriff {action['to_hit']:+d}" + (f" · {action['beams']} Strahlen" if action['beams'] > 1 else ''))
    elif kind == 'save':
        parts.append(f"{str(action.get('save', ''))[:2].upper()}-Rettungswurf SG {action['dc']}")
    elif kind == 'auto':
        parts.append('trifft automatisch')
    elif kind == 'stabilize':
        parts.append('stabilisiert eine sterbende Figur')
    elif kind == 'sleep' and effect.get('pool_condition'):
        from core import conditions
        parts.append(f"{conditions.name(effect['pool_condition'])}: Kreaturen mit zusammen "
                     f"{_pretty(action['pool'], 0)} TP")
    elif kind == 'sleep':
        parts.append(f"schläfert Kreaturen mit zusammen {_pretty(action['pool'], 0)} TP ein (1 Minute)")
    elif kind == 'word':
        limit = effect.get('threshold')
        what = 'tötet' if effect.get('kill') else 'wirkt'
        parts.append(f'{what} ohne Rettungswurf' + (f' bei höchstens {limit} TP' if limit else ''))
    elif kind == 'buff':
        count = action.get('targets', 1)
        rule = buff_rule(name, action)
        who = '1 Verbündeten' if count == 1 else f'bis zu {count} Verbündete'
        if effect.get('all'):
            who = 'alle Verbündeten in Reichweite'
        elif effect.get('others'):
            who = 'einen anderen Verbündeten'
        parts.append(rule if effect.get('self') else f'{rule} für {who}')  # „nur du selbst“ folgt unten
    elif kind == 'cure':
        from core import conditions
        names = ', '.join('eine Stufe Erschöpfung' if k == conditions.EXHAUSTION else conditions.name(k)
                          for k in effect.get('cures', ()))
        parts.append(('beendet einen davon: ' if effect.get('cure_one') else 'beendet ') + names)
    elif kind == 'revive':
        parts.append('ein toter Held kehrt mit ' + ('allen TP' if effect.get('revive_hp') == 'full' else '1 TP')
                     + ' ins Leben zurück')
    elif kind == 'temp':
        parts.append(f"{_pretty(action['temp'], 0)} temporäre TP für dich")
    elif kind == 'teleport':
        parts.append(f"Teleport bis {effect.get('range', 6)} Felder" + (', auch außer Sicht' if effect.get('no_sight')
                                                                       else ''))
    elif kind == 'mark':
        from core.class_features import SPELL_BUFFS
        parts.append(SPELL_BUFFS[effect['buff']][1])
    elif kind == 'light':
        from core import light
        bright, dim = effect['light']
        parts.append(f'{light.light_text(bright, dim)} für {light.duration_text(effect.get("rounds", 0))}')
    elif kind == 'darkness':
        from core import light
        what = 'Nebel' if effect.get('fog') else 'magische Dunkelheit'
        parts.append(f"{what} im Umkreis von {light.meters(action.get('radius', effect.get('radius', 3)))}")
    elif kind == 'dispel':
        parts.append(f'beendet Zauber bis Grad {max(level, slot_level or level)}, höhere mit einem Wurf '
                     '(SG 10 + Grad)')
    elif kind == 'summon':
        parts.append(summons.describe(name, slot_level, level, name in CONCENTRATION))
    dice = action.get('damage')
    if dice and dice != '0':
        text = _pretty(dice, action.get('mod', 0))
        if effect.get('rays'):
            text += ' je Farbe'
        if action.get('damage2'):
            text += f" {action.get('type', '')} + {_pretty(action['damage2'], 0)} {action.get('type2', '')}"
        else:
            text += f" {action.get('type', '')}"
        tail = ' (halb bei Erfolg)' if action.get('half') else (' (auch bei Erfolg)' if action.get('always') else '')
        parts.append(text.strip() + tail)
    if action.get('chain'):
        parts.append(f"springt auf bis zu {action['chain']} weitere Gegner")
    if effect.get('push'):
        parts.append(f"stößt {meters(effect['push'])} weg")
    if action.get('harm'):
        parts.append(f"{_pretty(action['harm'], 0)} {effect.get('harm_type', '')} Schaden bei jedem misslungenen "
                     f"Rettungswurf am Zugende")
    if effect.get('tiers'):
        parts.append('Wirkung nach den TP des Ziels')
    if effect.get('banish'):
        parts.append('bei misslungenem Rettungswurf verlässt das Ziel den Kampf')
    if effect.get('dominate'):
        parts.append('neuer Rettungswurf bei jedem Schaden; im Kampf mit Vorteil')
    if effect.get('barrier'):
        parts.append('sperrt die Felder' + (' wie eine Mauer' if effect['barrier'] == 'opaque' else
                                            ', man sieht hindurch'))
    if effect.get('wind'):
        parts.append('Fernkampfangriffe mit Waffen hindurch verfehlen')
    if effect.get('per_step'):
        parts.append('trifft je Feld, das eine Kreatur darin geht')
    if effect.get('silence'):
        parts.append('bleibt liegen: darin kann niemand zaubern')
    elif effect.get('globe'):
        top = int(effect['globe']) + max(0, int(slot_level or 0) - level)
        parts.append(f'begleitet dich: Zauber bis Grad {top} von außerhalb erreichen niemanden darin')
    elif effect.get('zone'):
        when = {'start': 'zu Zugbeginn darin', 'enter': 'beim Betreten', 'end': 'am Zugende darin'}
        triggers = [when[t] for t in effect['zone'] if t in when]  # Wände: nur 'wall'/'wind', ohne Auslöser
        if triggers:
            parts.append(('bleibt liegen' if not effect.get('anchor') else 'begleitet dich') + ' und wirkt '
                         + ' und '.join(triggers)
                         + ('' if effect.get('instant', True) else ' (nicht schon beim Wirken)'))
        else:
            parts.append('bleibt liegen')
    if effect.get('sustain'):
        parts.append(sustain_text(name))
    if action.get('heal'):
        amount = _pretty(action['heal'], action.get('mod', 0))
        parts.append(f'heilt zusammen bis zu {amount} TP' if effect.get('heal_pool') else f'heilt {amount}')
        if effect.get('cures'):
            from core import conditions
            parts.append('beendet ' + ', '.join(conditions.name(k) for k in effect['cures']))
    if effect.get('regen'):
        parts.append('danach 1 TP zu Beginn jedes Zugs (1 Stunde)')
    if long_cast(name) == LONG_COMBAT:
        parts.append(f'Wirkzeit {LONG_COMBAT}: im Kampf {LONG_COMBAT_TURNS} Runden lang die Aktion, mit Konzentration')
    elif long_cast(name):
        parts.append(f'Wirkzeit {long_cast(name)}: nur außerhalb des Kampfs')
    if effect.get('zone_pool'):
        parts.append(f"höchstens {effect['zone_pool']} Schaden insgesamt")
    if effect.get('options'):
        keys = [label.split(':')[0] for _k, label in effect['options']]
        parts.append('Auswahl beim Wirken: ' + (', '.join(keys[:-1]) + ' oder ' + keys[-1] if len(keys) > 1
                                                else keys[0]))
    if effect.get('conditions') and tuple(effect['conditions']) == ('prone',):
        parts.append('Liegend')
    elif effect.get('conditions'):
        from core import conditions
        names = ', '.join(conditions.name(k) for k in effect['conditions'])
        if effect.get('option_conditions'):  # Vergrößern/Verkleinern
            names = ' oder '.join(conditions.name(k) for k in effect['option_conditions'].values())
        rounds = int(effect.get('rounds', 0) or 0)
        if rounds == MINUTE:
            duration = '1 Minute'
        elif rounds:
            duration = f"{rounds} {'Runde' if rounds == 1 else 'Runden'}"
        else:
            duration = 'bis entfernt'
        parts.append(f"{names} ({duration}" + (', neuer Rettungswurf je Zug)' if effect.get('repeat') else ')'))
    area = action.get('area') or effect.get('area') or {}
    if area.get('shape') in SHAPES:
        parts.append(f"{SHAPES[area['shape']]} {area.get('size', 1)} Felder")
    if action.get('max_targets'):
        parts.append(f"bis zu {action['max_targets']} Kreaturen")
    if effect.get('self') and area.get('shape') in SHAPES:
        parts.append('um dich herum')
    elif effect.get('self'):
        parts.append('nur du selbst')
    elif area.get('shape') not in ('kegel', 'linie', 'aura') and kind != 'teleport':
        parts.append('Berührung' if effect.get('range', 1) <= 1 else f"Reichweite {effect.get('range', 1)} Felder")
    if name in CONCENTRATION:
        parts.append('Konzentration')
    if effect.get('side') == 'foes':
        parts.append('nur Gegner')
    elif effect.get('side') == 'allies':
        parts.append('nur Verbündete')
    if effect.get('bonus'):
        parts.append('Bonusaktion')
    if effect.get('drain'):
        parts.append('heilt dich um den halben Schaden')
    if effect.get('note'):
        parts.append(effect['note'])
    return ' · '.join(parts)


def buff_rule(name, action=None, option=None):
    """Kurzregel einer Verstärkung mit den Werten dieses Wirkens (Beistand auf Grad 4: +15, Schutz vor Energie:
    gewählte Art). '' bei anderen Zaubern."""
    from core.class_features import FIRE_SHIELD_OPTIONS, SPELL_BUFFS
    effect = EFFECTS.get(name) or {}
    if effect.get('kind') != 'buff':
        return ''
    action = action or {}
    rule = SPELL_BUFFS[effect['buff']][1]
    if action.get('weapon_bonus', 1) > 1:
        rule = rule.replace('+1', f"+{action['weapon_bonus']}")
    if effect['buff'] == 'aid' and action.get('max_hp', 5) != 5:
        rule = rule.replace('+5', f"+{action['max_hp']}")
    if effect['buff'] == 'branding' and action.get('dice', 2) != 2:
        rule = rule.replace('+2W6', f"+{action['dice']}W6")
    if effect['buff'] == 'energy_ward' and option:
        rule = f'resistent gegen {option}'
    if effect['buff'] == 'heroes_feast' and action.get('max_hp'):
        rule = rule.replace('mehr maximale TP', f"+{action['max_hp']} maximale TP")
    if effect['buff'] == 'time_stop' and action.get('turns'):
        rule = f"{action['turns']} weitere Züge direkt nacheinander, bis du auf eine andere Kreatur wirkst"
    if effect['buff'] == 'enhance' and option:
        rule = dict(options(name)).get(option, rule).split(': ', 1)[-1]
    if effect['buff'] == 'fire_shield' and option in FIRE_SHIELD_OPTIONS:
        resist, dtype = FIRE_SHIELD_OPTIONS[option]
        rule = f'resistent gegen {resist}, 2W8 {dtype}schaden für jeden, der dich aus 1,5 m im Nahkampf trifft'
    return rule


def options(name):
    """[(Schlüssel, Beschriftung)] der Varianten, die man beim Wirken wählt (leer: keine Wahl)."""
    return [tuple(o) for o in (EFFECTS.get(name) or {}).get('options', ())]


def option_keys(name):
    return [key for key, _label in options(name)]


def sustain_text(name):
    """„Aktion in späteren Zügen: …“ für Zauber, die man weiterführt (Fähigkeiten-Fenster, Zauberfenster)."""
    effect = EFFECTS.get(name) or {}
    info = effect.get('sustain') or {}
    timing = 'Bonusaktion' if info.get('timing') == 'bonus' else 'Aktion'
    if info.get('mode') == 'move':
        return f"{timing} in späteren Zügen: Fläche bis {meters(info.get('range', 6))} verschieben"
    if info.get('now'):  # Flammenklinge
        return f'{timing}, auch schon in diesem Zug: damit angreifen, ohne Zauberplatz'
    if effect.get('same_target'):
        return f'{timing} in späteren Zügen: erneut gegen dasselbe Ziel, ohne Zauberplatz'
    return f'{timing} in späteren Zügen: erneut wirken, ohne Zauberplatz'


def meters(tiles):
    return f'{tiles * 1.5:g} m'.replace('.', ',')


def maximize(dice):
    """„2d8+MOD“ → „16+MOD“: jeder Würfel mit dem Höchstwert (Überragende Heilung)."""
    parts = []
    for sign, part in re.findall(r'([+-]?)([^+-]+)', str(dice)):
        match = _DICE.match(part)
        parts.append(sign + (str(int(match.group(1)) * int(match.group(2))) if match else part))
    return ''.join(parts).lstrip('+')


def _pretty(dice, mod):
    text = str(dice).replace('MOD', f'{mod}').replace('+-', '-')
    return text.replace('d', 'W')


def slow_text(name):
    """Wirkzeit eines langsamen Zaubers als Text (Gebet der Heilung: 10 Minuten)."""
    return long_cast(name) or '10 Minuten'


def needs_target(name):
    effect = effect_of(name) or {}
    if effect.get('instant') is False and not effect.get('zone'):  # Flammenklinge: erst herbeirufen
        return False
    return not effect.get('self') and not effect.get('all') and (effect.get('area') or {}).get('shape') != 'aura'


def target_side(name):
    """Wen ein Zauber mit Einzelziel trifft, für die Markierung auf der Karte: 'foes' (Feuerpfeil), 'allies'
    (Heilendes Wort), 'any' (Vergrößern/Verkleinern) oder None (Flächen, Felder, Verstärkungen, Beschwörungen)."""
    effect = EFFECTS.get(name) or {}
    if not effect or not needs_target(name) or effect.get('area'):
        return None
    kind = effect.get('kind')
    if kind in ('heal', 'cure', 'revive', 'stabilize'):
        return 'allies'
    if kind == 'save' and effect.get('willing'):
        return 'any'
    return 'foes' if kind in ('attack', 'auto', 'save', 'word', 'mark') else None


def no_target_text(name):
    """Hinweis, wenn kein Ziel markiert ist (Probe-Abenteuer: die Goblins stehen hinter der geschlossenen Tür)."""
    who = {'foes': 'Kein Gegner', 'allies': 'Kein Verbündeter'}.get(target_side(name), 'Keine Figur')
    return f'{name}: {who} in Sicht und Reichweite. Wände und geschlossene Türen verdecken die Sicht.'


def shield_slot(character, spell=SHIELD_SPELL):
    """Schild oder Höllischer Tadel (Reaktion): niedrigster freier Grad, wenn der Charakter den Zauber kennt,
    sonst None."""
    if spell not in known(character):
        return None
    levels = [lv for lv in free_slot_levels(character, spell) if lv]
    return min(levels) if levels else None


def rebuke_damage(slot_level):
    """Höllischer Tadel: 2W10 Feuer, +1W10 je Grad über 1."""
    return f'{1 + max(1, int(slot_level))}d10'
