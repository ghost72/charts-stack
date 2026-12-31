# charts-config

## Dienstbenachrichtigungen

Im Header unter **🔔 Meldungen** zwischen **Alle Dienstmeldungen**,
**Nur Watchdog** und **Watchdog und Fehllisten** wählen und speichern.
Die Einstellung gilt sofort
global für alle Empfänger der Dienst-Gerätelisten; die bestehenden
Aktivierungsschalter und Empfängerlisten bleiben massgebend. Digest, Watchdog
und persönliche Songrequest-Meldungen sind unabhängig. Auch Dienstfehler werden
im eingeschränkten Modus unterdrückt; der Watchdog erkennt nicht jeden
internen Fehler. Weitere Einzelheiten und Backup-Hinweise stehen im
[Stack-README](../README.md#pushover-getrennte-empfänger--separate-recipients).
Der tägliche Bericht kombiniert die offenen Charts-Hits- und Hitparade-Listen
und verwendet die bereits konfigurierte `PUSHOVER_DEVICE_WATCHDOG`-Empfängerliste.
Der bestehende Watchdog-Aktivierungsschalter gilt ebenfalls; es ist keine
zusätzliche Empfängerkonfiguration nötig.
Jeder angemeldete Config-Benutzer kann den Modus ändern.

## Benutzer einrichten

Der Tab **👤 Benutzer einrichten** erklärt Navidrome- und Songrequest-Zugänge,
Digest-Empfänger und optionales ListenBrainz-Scrobbling. Er verändert selbst
keine Konten oder Einstellungen; der Button öffnet den bestehenden `.env`-Tab.
Separate Pushover-Konten sind über die Geräteauswahl nicht automatisch angebunden.
Auch Administratoren verwenden zum Hören und Anfordern persönliche
Benutzerzugänge; das Navidrome-Administrationskonto ist dafür nicht nötig.
Ein bereits als persönlicher Digest-Empfänger eingetragenes Admin-Gerät braucht
keinen zweiten Digest-Eintrag.

Die Zielkollisionsprüfung unterscheidet ausdrücklich in Klammern benannte
Remixe vom Original und von anderen Remixen; andere Schreibweisen sind nicht
zuverlässig abgedeckt.

## Künstler-Durchmischung

Unter **Künstler & Szenen → Künstler-Durchmischung** kann die Reihenfolge pro
eigener Playlist geändert werden; standardmässig ist jede Option aus. Die
Übersicht zeigt die Schweizer Hauptplaylist, Szenen, lokale Genre-Regeln und
vorhandene Energy-OWN-M3Us. Charts, Hitparaden und Genre-Playlists aus
Ranglisten oder externen Quellen sind ausgeschlossen. Die Schweizer
Hauptplaylist wird nur bei ausschliesslich aktiven Energy-Quellen durchmischt.
Bei Deezer-, Apple- oder Last.fm-Quellen bleibt die Reihenfolge vorsorglich
geschützt (Warnung im Sync-Log). Die Einstellung wird im bestehenden Künstler-Selection-State
gespeichert und beim nächsten erfolgreichen Lauf des jeweiligen Dienstes
angewandt. Navidrome muss die aktualisierte M3U einlesen; ein Player kann
zusätzlich eine eigene Sortierung verwenden. Details im
[charts-sync-README](../charts-sync/README.md#playlist-reihenfolge-playlist_order).

## Fehlende Songs und Zuordnungen

Fehlende Songs und Klangprüfung stehen in separaten Blöcken. Lange Listen und
gespeicherte Zuordnungen sind unabhängig scrollbar; ihre Bedienelemente bleiben
im jeweiligen Bereich verfügbar.

Die separat aktivierbare Klangprüfung zeigt hier vorhandene Dateien mit
Verdacht auf Übersteuerung und Fehler der Prüfung. Die automatische Messung
ist keine Hörprüfung oder Diagnose. Aktivierung und Grenzen:
[charts-upgrade](../charts-upgrade/README.md#optionale-klangprüfung).
Ist `UPGRADE_SOUND_CHECK_ENABLED=0`, wird statt des Klangprüfungsblocks ein
kurzer Hinweis angezeigt; Ladefehler bleiben sichtbar.
Einträge lassen sich direkt anhören (MP3, `TAGEDITOR_AUDIO_ENABLED=1`);
der Schalter ist standardmässig aus und der Sicherheitshinweis zum Audio-Endpunkt
im Abschnitt Tag-Editor gilt auch hier. Eingebettete Cover werden für sichtbare
Einträge aus der vorhandenen Datei geladen. Fehlt ein Cover oder überschreitet
es die Vorschaugrenze, erscheint ein Platzhalter. Es erfolgt kein Cover-Download
aus dem Internet.
Die Auswahl **Anzeigen** enthält Verdachtsfälle und Fehler sowie Ansichten für
bearbeitete und ausstehende Dateien, Fehler, fehlende und mehrdeutige
Zuordnungen. Bearbeitet umfasst auch Fehler und bestätigte Verdachtsfälle;
ein älterer Fehler kann gleichzeitig auf eine erneute Prüfung warten.
Fehlende und mehrdeutige Zuordnungen zählen Titel, nicht Dateien; bei
mehrdeutigen Titeln werden die passenden Dateipfade angezeigt.
Für die drei Ansichten Ausstehend, Ohne Zuordnung und Mehrdeutig werden die
Details erst ab dem nächsten Prüflauf mit der aktualisierten Upgrade-Version
gespeichert. Bis dahin zeigt Config einen Hinweis an.
Ein Verdacht kann mit **Als unproblematisch bestätigen** ausgeblendet werden.
Die Liste gruppiert vorhandene Verdachtsfälle nach ihrem gespeicherten
FFmpeg-Spitzenzählwert: 100–999, 1'000–9'999 und ab 10'000. Grössere Werte
stehen zuerst. Die Grenzen sind eine vorläufige Einteilung des Zählwerts,
keine validierte Wahrscheinlichkeit oder Schwere eines Hörproblems. Länge,
Kanäle und FFmpeg-Version können den Wert beeinflussen; der Zählwert ist keine
exakte Zahl nachgewiesener abgeschnittener Samples. Einträge ohne Zählwert und
Prüfungsfehler bleiben sichtbar, sind aber nicht eingestuft.
Die Bestätigung gilt für den Pfad und den geprüften Dateistand (Änderungszeit
und Grösse). Ändert sich einer dieser Werte, wird erneut geprüft und ein
erneuter Verdacht wieder angezeigt. Bei identischen Werten kann eine
Dateiänderung unbemerkt bleiben. Prüfungsfehler können nicht bestätigt werden.
Bestätigungen liegen in `state/.charts-status/sound-check-confirmed.json` und
gehören zur State-Sicherung; Musikdateien und Prüfbericht werden nicht geändert.

Der Tab **Fehlende Songs** zeigt Fehllisten als Momentaufnahmen mit Quelle und
Dateizeit. Konfigurierte, hier nicht erreichbare Listen werden gemeldet.
Suchversuche und an slskd übergebene Aufträge stammen aus dem Download-State:
„offen / Status unbekannt“ bedeutet nicht zwingend „noch nie gesucht“;
„übergeben“ belegt keinen erfolgreichen Download. Es gibt Suche und Filter
sowie eine Kopierfunktion für Künstler und Titel.
Nicht für den Downloader konfigurierte Listen und global ausgeschlossene
Künstler werden separat gekennzeichnet.

Library-Suchergebnisse und bereits zugeordnete Dateien können mit Play/Pause
angehört werden. Das nutzt den vorhandenen Audio-Endpunkt und erfordert
`TAGEDITOR_AUDIO_ENABLED=1`; dieser ist standardmässig aus. Vor der Aktivierung
den Sicherheitshinweis zum Audio-Endpunkt im Abschnitt Tag-Editor beachten.
Ein fehlender Song ohne Library-Datei hat keine Hörprobe. Offensichtliche
Sampler-Ordner wie Various Artists, Bravo Hits und Kuschelrock werden bei der
Zuordnungssuche ausgeblendet; Fehllisten blenden nur eindeutig so bezeichnete
Künstler aus, da ihnen Album- und Pfadangaben fehlen. Die Herkunftsangabe ist
ein Hinweis, kein sicherer Nachweis; unbekannte Treffer bleiben auswählbar.
Bei längeren Suchanfragen darf ein kürzerer Titel nur an Wortgrenzen
übereinstimmen; so wird etwa „Más“ nicht wegen „Christmas“ gefunden.

Für einen Eintrag kann eine vorhandene Library-Datei nach Suche und Bestätigung
global zugeordnet werden. Zum Anhören den quadratischen Hörprobenknopf links
neben dem Treffer verwenden; ein Klick auf den Treffer öffnet den dunklen Bestätigungsdialog.
Im Library-Suchfeld startet Enter die Suche der jeweiligen Song-Zeile.
Abbrechen und Escape übernehmen keine Änderung. Die Zuordnung gilt für die
gleiche Schreibweise von Künstler und Titel (Gross-/Kleinschreibung und Leerraum werden vereinheitlicht)
über alle Quellen, bleibt gespeichert und kann geändert oder entfernt werden.
Playlist-Dienste verwenden beim nächsten Lauf die gewählte Datei; die anderen
Quelldienste behandeln sie als vorhanden. Der Downloader prüft die Zuordnung
auch bei älteren Fehllisten. Bereits gestartete Transfers werden nicht
abgebrochen. Musikdateien und Tags bleiben unverändert.

Die Datei muss innerhalb von `MUSIC_DIR` liegen. Eine entfernte oder verschobene
Datei wird als nicht verfügbar angezeigt; danach greift wieder das normale
Matching und ggf. der Download. Manche Quellen wie Flashback schreiben
Fehllisten nur bei neuen Beobachtungen; ihre alten Momentaufnahmen können
deshalb noch zugeordnete Titel enthalten. `state/.charts-song-mappings.json`
gehört zum persistenten State und muss mit diesem gesichert werden.

Passwortgeschützte Konfig-Weboberfläche für den charts-stack (Standard-Port
`5058`). Quellen-Finder und Energy-Kanal-Browser erzeugen Snippets, ohne
`.env` oder `charts.json` zu ändern. Das Künstler-Panel verwaltet separat die
Künstler, Szenen und Genre-Playlists; der Tag-Editor ändert ausgewählte Musikdateien.

Alle Eingabefelder, einschließlich Toolbar-Filtern und Auswahllisten, verwenden
das dunkle Theme mit sichtbarem Tastaturfokus. Hauptaktionen sind blau,
Abbrechen/Neu laden neutral, Entfernen rot und Aktivieren/Wiederherstellen grün.
Tab-, Abschnitts- und wichtige Listentitel sind Config-weit hellblau
hervorgehoben; Blöcke haben einen feinen Rahmen, Listen sind farblich abgesetzt. Lange
Ergebnislisten und `.env`-Gruppen sind unabhängig scrollbar und per Tastatur
erreichbar. Aktionen und Warnfarben bleiben unverändert.
Im `.env`-Editor folgen auf die erforderlichen Einstellungen zuerst Benutzer /
Berechtigungen, slskd und Sprache. Danach sind Oberflächen, Quellen, Download /
Import und Benachrichtigungen thematisch gruppiert. Die Anzeigereihenfolge
ändert weder die Vorlage noch gespeicherte Werte.
`TZ` wird zusätzlich als Zeitzone bezeichnet; der Variablenname bleibt gleich.
Unter „Feinabstimmung“ kann `REJECT_KEYWORDS` als kommagetrennte Liste
bearbeitet werden. Die angezeigte Standardliste ist nur ein Platzhalter:
Leer oder nicht gesetzt verwendet den Standard, eine eigene Liste ersetzt ihn
vollständig, `off`/`none` deaktiviert nur die Keyword-Prüfung. Danach
`charts-import` neu erstellen; bestehende Quarantäne-Dateien bleiben dort.
Für Sprache, Schalter, Playlist-Reihenfolge, Recommend-Zeitraum und
Hitparade-/Digest-Zeitwerte gibt es vorgegebene Auswahllisten. Unzulässige neue
Werte werden auch serverseitig ohne Dateiänderung oder Backup abgelehnt.
Gespeicherte abweichende Werte bleiben unverändert erhalten, bis ausdrücklich
eine andere Option gewählt wird. Leer bleibt von „Variable entfernen“ getrennt.
Pfade, Zugangsdaten und JSON bleiben frei editierbar.

Schwester-Dienst des [`charts-dashboard`](../charts-dashboard): charts-config
wurde aus dem Dashboard herausgelöst. Der Quellen-Finder und der
Energy-Kanal-Browser, die früher im Dashboard lagen, leben jetzt hier; das
Dashboard ist ein reiner Status-Monitor.

---

## Was es zeigt

Unter dem Titel des aktiven Tabs steht eine kurze Beschreibung seines Zwecks.
Die Bedienhinweise stehen direkt darunter.
Normale Aktionsbuttons sind in allen Tabs einheitlich blau. Löschen bleibt rot,
Wiederherstellen grün; Tab-Navigation und Audio-Steuerelemente behalten ihren
eigenen Stil. Grössen und Bedienung ändern sich dadurch nicht.

Quellen-Finder und Energy-Kanal-Browser sind **Lese-Werkzeuge**. Künstler- und
Tag-Editor haben begrenzte, passwortgeschützte Schreibfunktionen.

### Quellen-Finder (neue Chart-Quellen finden)

Hilft beim Zusammenstellen der `charts-sync`-`CHARTS`-Liste – man muss die IDs
nicht mehr von Hand aus Weblinks fummeln:

- **Deezer-Playlist-Suche:** Suchbegriff eingeben → passende Playlists mit ID
  und einem **fertigen JSON-Snippet** zum Kopieren
  (`{"service":"deezer","type":"playlist","source":"<id>",…}`).
- **Deezer-Künstler-Suche:** Künstlernamen eingeben (z. B. `Gölä`, `Polo Hofer`)
  → passende Künstler mit ID und Fan-Zahl (hilft, gleichnamige Künstler zu
  unterscheiden) sowie ein **fertiges Snippet** für die Top-Tracks des Künstlers
  (`{"service":"deezer","type":"artist","source":"<id>",…}`).
- **Deezer-Genre-Tabelle:** die stabilen Genre-IDs als Liste (1×/Tag gecacht,
  Refresh beim ersten Aufruf nach Ablauf – siehe `DASHBOARD_GENRE_CACHE_TTL`).
  Fällt der Live-Call aus, greift eine eingebaute statische Fallback-Liste.
- **Last.fm-Tag-Prüfung:** einen Tag (z. B. `country`) eingeben → prüft via
  `tag.getTopTracks`, ob er brauchbar ist, und zeigt das passende Snippet
  (`{"service":"lastfm","method":"tag.getTopTracks","tag":"<tag>",…}`). Dieser
  Teil ist **nur mit `LASTFM_API_KEY`** aktiv; ohne Key ist er ausgegraut.
- **Apple-Music-Ländercharts:** CH, DE, FR, GB oder US und ein Limit von 1–100
  wählen → den öffentlichen Most-played-Feed prüfen, bis zu zehn Titel
  ansehen und ein validiertes `service:"apple"`-Snippet kopieren. Kein Konto
  oder API-Key nötig. Die Prüfung erfolgt erst beim Absenden, verändert
  keine Konfiguration und aktiviert auch keine Überwachung.

Jedes Snippet lässt sich kopieren und direkt in die `CHARTS`-Variable der
`.env`/`compose.yml` (bzw. `charts.json`) einsetzen. Volle Referenz:
[`CHARTS-SOURCES.md`](../CHARTS-SOURCES.md).

### Energy-Kanäle (NRJ) durchsuchen

Ein zweites, ebenfalls **reines Lese-Panel**: eine Liste der bestätigten
Energy-(NRJ-)Webradio-Kanäle, damit man beim Zusammenstellen von
`ENERGY_CHANNELS` nicht die Slugs aus dem README suchen muss. Je Kanal werden
Anzeigename, Slug, Genre, ein **Status-Badge** (aktiv + laufender Modus bzw.
inaktiv) und ein **fertiges JSON-Snippet** für das `ENERGY_CHANNELS`-Array
gezeigt. Der Kanal-Browser schreibt selbst nichts. Das Snippet kannst du im
separaten `.env`-Tab in die bestehende `ENERGY_CHANNELS`-Liste einfügen, sofern
keine externe Kanaldatei mit Vorrang eingerichtet ist. Erstelle nach dem
Speichern die betroffenen Container neu, damit sie die neuen Werte übernehmen.
Der Tab zeigt den Befehl an, führt ihn aber nicht selbst aus.

Der Status stammt aus der laufenden `charts-energy`-Konfiguration (die der
Dienst in seine Status-JSON schreibt und die charts-config read-only liest);
eine fehlende/alte Statusdatei zeigt alle Kanäle einfach „inaktiv" (fail-open).
Je Standard-Modus ist eine zusätzliche Verdrahtung nötig:

- **own** → die (im Snippet angezeigte) `missing-energy-<name>.txt` an
  `MISSING_FILES` anhängen, damit `charts-download` die fehlenden Songs lädt.
- **feed** → `{"service":"energy","theme":"<theme>"}` zur Playlist dieses Themas
  in `charts-sync/charts.json` hinzufügen (Thema bytegleich, z. B. `mundart`).
- **library** → die gemeinsame `missing-energy-library.txt` an `MISSING_FILES`
  anhängen (alle `library`-Kanäle teilen sich diese eine Datei).

Details zu den Modi: [`charts-energy/README.md`](../charts-energy/README.md).

### Künstler & Szenen

Für eine eigene Sprach- oder Regionalplaylist: Definiere sie mit passenden
Quellen in `CHARTS` oder `CHARTS_FILE`, z. B. mit `name: chanson.m3u`.
Setze dann im `.env`-Tab `CHARTS_ARTIST_PLAYLIST=chanson.m3u`, speichere und
erstelle `charts-sync` und `charts-config` mit dem angezeigten Befehl neu.
Unter **Künstler & Szenen** erscheint der gewählte Dateiname. Warte auf den
nächsten Sync, ordne Künstler deinen Szenen zu und wähle die Zielszene.
Ohne Änderung bleibt `mundart.m3u` der Standard. Ein Apple-Länderchart ist
keine Sprach- oder Dialekterkennung.

Das passwortgeschützte Künstler-Panel liest das von `charts-sync` laufend
ergänzte Inventar aller Hauptinterpreten und Gastkünstler aus allen aktiven
charts-sync-Feeds. Pro Eintrag zeigt es Feed-Herkunft und Titelanzahl.
Künstler, die Energy nur als Text liefert, bleiben zunächst ungeprüft; über die
Deezer-Suche oberhalb der Liste wird eine eindeutige Künstler-ID aufgelöst und
verknüpft. Die Aktion in der Tabellenzeile führt zur Suche und füllt den Namen
vor. Namen werden nicht unscharf zusammengeführt.
**Hörprobe** lädt verfügbare Ausschnitte aus den ersten fünf Deezer-Top-Titeln
zur Identitätsprüfung. Sind mehrere verfügbar, wechselt **↻** zum nächsten
Titel desselben Künstlers. Die Vorschau spielt direkt von Deezer; falls sie
fehlt, bleibt der Deezer-Link.
Läuft beim Wechsel bereits eine Hörprobe, startet die nächste automatisch;
eine pausierte Hörprobe bleibt beim Wechsel pausiert.

Die Szene-Zuordnung und Aktivierung sind eine **menschliche Auswahl**, keine
automatische Sprach- oder Mundart-Erkennung. Ein optionaler Beleg kann
mitgespeichert werden. Manuell hinzugefügte Deezer-Künstler können ihre
Deezer-Top-50-Titel zum Filter oder zu den Zusatz-Playlists beitragen. Der
Filter ist anfangs ausgeschaltet und wirkt erst nach ausdrücklicher
Aktivierung; dann bleiben in
`mundart.m3u` nur aktivierte, verknüpfte Künstler der gewählten Zielszene.
Unter **Szene für den Hauptfilter** denselben Szenennamen eintragen wie im
Feld **Szene** der freigegebenen Künstler. Die konfigurierten Quellen und
der Name der Hauptplaylist bleiben bestehen; gefiltert werden die Titel
für ihre M3U und ihre Downloadliste. Andere Playlists bleiben unverändert.

Ein Hinweis unter **Playlist-Einstellungen** erklärt den Unterschied direkt in der Oberfläche.
Das Feld **Szene für den Hauptfilter** ist kein Playlist-Titel. Neuer
Künstlerzustand verwendet den neutralen Startwert `My artists`; vorhandene
gespeicherte Namen wie `Swiss German Mundart` bleiben unverändert. Wähle dort
die Gruppe, deren Künstler der optionale Hauptfilter verwenden soll.
Die Künstler-/Szenenverwaltung ist allgemein: Vorschläge und Szenentreffer
stammen aus **allen konfigurierten charts-sync-Quellen**, nicht nur aus der
Hauptplaylist. Frei gewählte Szenen können etwa `Mundart-Pop`, `French Rock`
oder `Jazz` heissen. Der Playlist-Anzeigename entspricht dem Szenennamen,
ohne erzwungenes `Mundart:`. Neue Dateien heissen z. B.
`charts-french-rock.m3u`, ohne Hash. UI und Schreib-API lehnen
Dateinamenskollisionen ab (etwa `Rock & Pop` und `Rock-Pop`).
Auch bestehende verwaltete `mundart-szene-…m3u` werden beim nächsten Sync
auf `charts-<szenenname>.m3u` umgestellt. Musikdateien bleiben unberührt.
Navidrome kann die umbenannte M3U als neue Playlist importieren; die bisherige
Playlistidentität ist nicht garantiert. Hauptplaylist und Filter bleiben unabhängig.
Deezer-Genre-Playlists sind unabhängig davon verfügbar (siehe unten).
Interne `/api/mundart/`-Pfade und der alte M3U-Verwaltungsmarker bleiben aus
Kompatibilitätsgründen bestehen; sie legen weder Szenennamen noch Sprache fest.
**Zusätzliche M3U pro Szene erstellen** ist vom Hauptfilter unabhängig und standardmässig
aus. Aktiviere die Option und speichere: Der nächste `charts-sync` schreibt
je Szene mit freigegebenen Künstlern eine eigene Playlist aus gefundenen
Bibliothekstiteln. Die normale Zielszene von `mundart.m3u` bleibt bestehen.
Unter **Fehlende Top-Hits automatisch laden** kannst du jede Szene einzeln
einschalten und pro Künstler ein Deezer-Toplimit von 1–100 wählen (Vorgabe: 50).
Ohne globale Automatik gilt das für aktive, verknüpfte und manuell hinzugefügte Künstler.
Alternativ lässt sich einmalig im `.env`-Editor
`CHARTS_SCENE_AUTO_DOWNLOAD_ENABLED` aktivieren und `charts-sync` neu erstellen:
Dann werden alle aktiven, verknüpften Künstler und Szenen berücksichtigt, ohne sie einzeln einzuschalten.
Für Szenen ohne ausgewählte Regel gilt das Toplimit 50; ausgewählte Limits
haben Vorrang. Die zusätzlichen Szenen-M3Us müssen aktiviert bleiben. Die
globale Einstellung ist standardmässig aus und kann alle bereits zugeordneten
Künstler betreffen. Nach dem Speichern laufen Suche, Import und Playlist-Aktualisierung im normalen
Diensttakt. `charts-download` sucht über slskd wie bei normalen Charts; eine
manuelle Anbieterliste ist nicht nötig. Die üblichen Qualitätsfilter, Sperren,
Limits und `DRY_RUN` gelten weiterhin. Lade nur berechtigt verfügbare Musik;
Deezer liefert keine Audiodateien.
Im Feld **Szene** kann ein Künstler mehreren Szenen zugeordnet werden, eine
pro Zeile. Szenen und **Aktiv** werden beim Bearbeiten in Zeilen mit derselben
Deezer-ID übernommen. Bestehende Einzelzuordnungen bleiben erhalten.
Ein Szenenname allein schaltet **Aktiv** für einen ungeprüften Eintrag nicht
frei. Verknüpfe zuerst die passende Identität; ein gemeinsamer Credit ist
nicht automatisch mit einem der beteiligten Künstler gleichzusetzen.
Beim Verknüpfen, Hinzufügen oder Wechseln zwischen den Bereichen in
charts-config bleiben ungespeicherte Eingaben im offenen Browser-Tab
erhalten. Nach **Hinzufügen** springt die Tabelle zur passenden Künstlerzeile.
**Änderungen speichern** steht bei den Playlist-Einstellungen und bei den
Künstler-Zuordnungen; beide Schaltflächen speichern alle Änderungen in
diesem Bereich. Beim Schliessen, Neuladen oder Verlassen der Seite warnt
der Browser bei ungespeicherten Änderungen. Ein Wechsel zwischen den
Config-Bereichen behält den Entwurf.
Die Schreib-API für Künstler, Szenen und den `.env`-Editor erfordert eine
angemeldete Sitzung und `Content-Type: application/json`.
Die Tabelle scrollt separat. Die Spaltenüberschriften und die Schaltfläche
**Änderungen speichern** bleiben beim Bearbeiten langer Listen erreichbar.
Die Künstlerzahl und die Spaltenüberschriften stehen ausserhalb des
vertikalen Scrollbereichs der Künstlerzeilen.
Mit **Künstler** und **Szenen-Playlist** lässt sich die Tabelle nach Namen
und zugeordneten Szenen filtern; beide Filter sind kombinierbar. Der
Playlistfilter zeigt auch bestehende Szenen ohne aktuelle Zuordnung. Er gilt
nicht für Genre-Playlists, die keine Künstlerzuordnungen haben. Ausgeblendete
Zeilen und ungespeicherte Eingaben bleiben beim Speichern erhalten; die Filter
ändern weder die Playlist noch deren Inhalt.
Unter **Szenen-Playlists** kannst du persönliche Szenen und Genre-Playlists
einzeln **deaktivieren** und später wieder aktivieren, etwa Weihnachten nur
für die Saison. Regeln und Künstlerzuordnungen bleiben gespeichert. Beim
nächsten Sync wird die verwaltete M3U entfernt und die gemeinsame Fehlliste
ohne diese Playlist neu aufgebaut. Bis dahin können vorgemerkte Titel noch
gesucht werden; bereits an slskd übergebene Downloads und Musikdateien bleiben
unverändert. Nach dem Aktivieren wird die M3U beim nächsten erfolgreichen
Sync neu erstellt. Für persönliche Szenen muss zusätzlich **Zusätzliche M3U
pro Szene erstellen** global aktiviert sein; Genre-Playlists sind unabhängig.
Fremde Dateien, Symlinks und abweichende Playlist-Titel werden geschützt.
Nach einer Umbenennung zuerst den nächsten Sync abwarten, bevor die Playlist
deaktiviert wird. Ob eine bereits in Navidrome importierte Playlist nach dem
Entfernen der M3U verschwindet, muss vor Ort geprüft werden.
Unter **Szenen-Playlists** entfernt **Endgültig löschen** die Szene aus den
Künstler-Zuordnungen sowie ihre Download- oder Genre-Regel. Künstler und
Deezer-IDs bleiben erhalten; Künstler ohne verbleibende Szene werden deaktiviert.
Andere Szenen, Musikdateien und die Hauptplaylist bleiben unverändert.
Die Szene des aktiven Hauptfilters ist vor dieser Löschung geschützt.
Eine vorhandene verwaltete M3U wird beim nächsten Sync entfernt. Nur bis dahin
bleibt ein Löschauftrag sichtbar; danach gibt es keine dauerhafte Sperre und
der Name kann erneut verwendet werden. Alte Sperreinträge ohne M3U verschwinden
sofort nach Bestätigung. Fremde Dateien und Symlinks werden nicht gelöscht.
Speichere oder verwerfe vorher offene Eingaben. Der Löschdialog ist dunkel;
**Abbrechen** oder Escape nimmt keine Änderung vor.

### Deezer-Genre-Playlists

Vor Nutzung der neuen Mischquellen **charts-config und charts-sync gemeinsam
aktualisieren**: Beide lesen das gemeinsame Regelformat. Im Tab **Künstler &
Szenen**, Bereich **Genre-Playlists**:

1. Einen Playlist-Namen eingeben, z. B. `Weihnachten-Pop` oder `Latino`.
2. Limit (1–100, Vorschlag **50**) setzen. Ein offizielles Deezer-Genre wählen
   und **Genre hinzufügen** drücken, oder einen Weihnachtsvorschlag bzw. eine
   öffentliche Deezer-Playlist-ID wählen und **Quelle hinzufügen** drücken.
   Der Hinweis im Formular nennt die Voraussetzung für Energy Xmas; Details
   stehen in der [Einrichtung](../charts-energy/README.md#energy-xmas-für-genre-playlists).
3. Optional weitere Quellen hinzufügen und deren Limits einzeln anpassen.
   Anschliessend **Genre-Playlist speichern**. Für eine separate Playlist das
   Formular mit einem anderen Namen erneut ausfüllen.

Genres stammen aus Deezers `/genre`-API, nicht aus den Musik-Tags. Bei einem
Katalogfehler werden keine Ersatzgenres angeboten; gespeicherte Quellen bleiben
sichtbar und ihre Limits änderbar. Neue Quellen müssen bestätigt werden.
Normale Genres wie Pop oder Rock enthalten auch nicht-weihnachtliche Titel.
Weihnachtsvorschläge sind öffentliche Deezer-Playlists; Rock und Classical sind
Nutzerlisten und können sich ändern. Keine Quelle wird automatisch aktiviert.

Der nächste Sync führt die Titel der ausgewählten Quellen zusammen und
dedupliziert sie. Ein Limit ist ein Maximum, keine Garantie für die fertige
Playlist-Grösse: Eine Quelle kann weniger Titel liefern. Nur Quelltitel werden
gegen die Library abgeglichen, unabhängig von lokalen Genre-Tags; Dateipfade
werden dedupliziert und Musik-Tags nicht verändert. Ist eine Quelle leer,
defekt, veraltet oder nicht erreichbar, bleibt die vorhandene Playlist erhalten;
für diese Regel entstehen in diesem Lauf keine neuen Downloadaufträge und ein
Fehler wird gemeldet. Eine noch nicht vorhandene Playlist wird dann nicht erstellt.

Fehlende Titel werden automatisch in die vorhandene
`.charts-scene-missing.txt`-Pipeline aufgenommen, mit dem gewählten Playlistnamen
als Herkunft. `charts-download` sucht sie über slskd; Qualitätsfilter,
globale Künstlerausschlüsse, Limits und `DRY_RUN` gelten weiterhin.
Deezer liefert ausschliesslich Metadaten, keine Audiodateien.
Nach einem berechtigten Download und Import ergänzt der nächste Sync die M3U.
Ein leerer oder fehlerhafter Deezer-Abruf ersetzt keine vorhandene Genre-M3U
und erzeugt keine neuen Downloadaufträge für diese Playlist; der Fehler wird gemeldet.

Regeln werden separat von Künstleränderungen gespeichert und wirken beim
nächsten Sync, ohne zusätzlichen automatischen Trigger. Bearbeiten ändert
Quellen und Limits; Umbenennen und endgültiges Löschen funktionieren in der
Playlistübersicht, auch bevor die erste M3U erzeugt wurde.
Dateien heissen `charts-<name>.m3u`, ohne Hash, und teilen den
kollisionsgeschützten Namensraum der Szenen. Genre-Regeln sind unabhängig
vom Hauptfilter und Zusatzszenen-Schalter.
Alte Datei-Tag-Regeln werden nicht automatisch umgedeutet oder gelöscht:
vorhandene Einträge bleiben umbenennbar/löschbar, aber die lokale Genre-Auswahl entfällt.

### Szenen umbenennen

**Szene umbenennen** übernimmt die Künstler-Zuordnungen, das Toplimit und
gegebenenfalls die Szene für den Hauptfilter. Deezer-IDs bleiben gleich;
Titel und M3U-Dateiname folgen beim nächsten Sync dem neuen Szenennamen. Speichere zuvor
offene Änderungen. Eine Umbenennung führt bestehende Szenen nicht zusammen.
Der Umbenennen-Dialog verwendet das dunkle UI-Design, auch auf Mobilgeräten.
Enter bestätigt, Escape oder **Abbrechen** schliesst ihn ohne Änderung.
Leere Namen werden abgelehnt. Auch verwaltete ältere Szenen-M3Us ohne
verbleibende Künstlerzuordnung können umbenannt werden.
**Übersicht aktualisieren** liest die vorhandenen Dateien neu ein und zeigt die
Uhrzeit der Aktualisierung. Der Button startet keinen Sync und erzeugt keine M3U.

Inventar und Auswahl liegen getrennt von `.env` und `charts.json` im gemeinsam
gemounteten Projektverzeichnis `state/`:

- `.charts-artist-inventory.json` – von `charts-sync` aktualisierte
  Feed-Kandidaten, Quellen und Zeitstempel.
- `.charts-artist-selection.json` – lokale Szenen, Deezer-Verknüpfungen und
  Aktivierungen, atomar von charts-config gespeichert.

Eine leere/fehlende Auswahldatei lässt den bisherigen Mundart-Feed unverändert;
neue Künstler werden nicht automatisch freigegeben.

### Manueller Tag-Editor (Schreibzugriff)

Über **Fehlende Metadaten anzeigen / aktualisieren** zeigt der Editor den
letzten Prüfstand des Import-Nachlaufs für passende Manifest-MP3s. Wähle einen
lesbaren Eintrag, ergänze Jahr, Album oder Tracknummer und speichere. Die
angezeigten Dateien werden beim Aktualisieren erneut gelesen; neue
Problemfälle erscheinen erst nach dem nächsten Import-Nachlauf. Nicht
erreichbare Dateien bzw. unlesbare Tags sind separat gekennzeichnet. Die Liste
bleibt auch bei vielen Einträgen in einem begrenzten Bereich scrollbar. Die
Zusammenfassung zählt fehlende Jahre, Alben und Tracknummern getrennt. Ein
vorhandener Albumwert gilt auch dann als befüllt, wenn er dem Songtitel
entspricht; er wird weder als fehlend gemeldet noch automatisch ersetzt.
Über **Filtern nach** lässt sich die Liste auf Jahr, Album, Tracknummer oder
unlesbare Tags einschränken; die Zusammenfassung zeigt weiterhin alle Fälle.

Der Tag-Editor ist ein weiteres **Schreib**-Werkzeug auf der Seite. Durchsuche
die Musik-Library, wähle einen Song und bearbeite seine Tags (Künstler, Titel,
Album, Jahr, Track)
und/oder ersetze das eingebettete Cover (Upload oder Bild-URL), dann
**Speichern**. Die Tag-Änderung wird immer **zuerst an Ort und Stelle** in die
vorhandene `.mp3` geschrieben (fail-open: die Änderung geht nie verloren, auch
wenn das Verschieben unten scheitert), die Änderungszeit der Datei bleibt
**erhalten** (so wird eine „kürzlich hinzugefügt"-Flut vermieden), und es werden
nur die tatsächlich geänderten Felder geschrieben.

Bei jedem erfolgreichen Speichern werden die beiden Stack-Herkunftsmarker
(`TXXX:CHARTS_SOURCE` und `TXXX:CHARTS_ALBUM_SRC`) **entfernt**, damit der
automatische Backfill / die Album-Neukorrektur den Song als handgepflegt
behandelt und die Änderung nie wieder überschreibt. Der Editor **leert nie ein
Feld** – ein leeres Jahr- oder Track-Feld behält den vorhandenen Wert (ein
geleertes Feld auf einem Manifest-Song würde vom Backfill wieder gefüllt). Ein
kleines Badge markiert jeden Treffer als **Stack** (vom Stack geladen, über den
Marker oder das Manifest) oder **kuratiert** (eigene Datei).

**Ordner folgt dem Künstler-Tag (automatisches Verschieben).** Ändert ein
Speichern den *Künstler*, wird die Datei auf der Platte so verschoben, dass ihr
Ordner zum korrigierten Künstler passt – mit einer strikten
**Ein-Ordner-Garantie**:

- Ein vorhandener Künstlerordner mit **gleichem Namen** oder **gleichem
  gefalteten Schlüssel** (Gross-/Kleinschreibung, Bindestrich, Apostroph oder
  Akzent-Varianten wie `Motörhead`/`Motorhead`, `rod stewart`/`Rod Stewart`,
  `DJ.ILHAM`/`DJ ILHAM`) → die Datei wird **automatisch dort einsortiert**, kein
  zweiter Ordner entsteht.
- Leert sich der alte Künstlerordner nach dem Weggang der Datei **vollständig**
  und gibt es keinen passenden Ordner → der alte Ordner wird auf den neuen
  Künstlernamen **umbenannt** (ein Ordner, nimmt alles mit).
- Ein **echt neuer** Künstler ohne Treffer → ein neuer Ordner wird automatisch
  angelegt.
- Ein **Entscheidungsdialog** erscheint nur in zwei wirklich mehrdeutigen Fällen,
  und **es wird nichts verschoben, bis du wählst**:
  - eine *stilisierte Fast-Schreibweise* (z. B. `P!nk`), die zu einem
    vorhandenen `Pink/`-Ordner passt, der noch **andere Songs** enthält → *in
    `Pink/` einsortieren* / *neuen Ordner `P!nk/` anlegen* / *abbrechen*;
  - eine **Song-Kollision** — am Ziel existiert dieser Song bereits (exakte
    Datei oder derselbe Titel unter einem Lidarr-`NN - Titel`-Namen) →
    *vorhandenen behalten, meinen nicht verschieben* / *abbrechen*. Der Editor
    **überschreibt nie** und legt nie ein `(2)` an.
- Ein Abbruch behält die **gespeicherten Tags am alten Pfad** — die
  Tag-Änderung ist bereits geschrieben, nur das Verschieben entfällt.

Verschoben werden **nur Stack-Singles** (`<Künstler>/<Titel>/<Titel>.mp3`);
Lidarr-`<Album> (Jahr)/NN - Titel`-Alben und kuratierte/`Various Artists`-
Compilations bleiben **an Ort und Stelle**. Das Verschieben ist ein reines
`os.rename` (mtime bleibt erhalten, kein Copy-Fallback: ein Cross-Device-Layout
wird hart abgelehnt, die Datei bleibt mit ihren gespeicherten Tags liegen). Die
Ein-Ordner-Dauerhaftigkeit **setzt voraus, dass Lidarr „Rename Tracks" AUS ist**
– sonst kann ein späterer Lidarr-Scan die verschobene Single in einen
`<Album> (Jahr)/`-Ordner umbenennen und wieder eine Dublette erzeugen.

Hinweise und Grenzen:

- **Nur MP3.** Nicht-MP3-Dateien lassen sich auswählen und ansehen, werden aber
  schreibgeschützt angezeigt (Speichern nur für `.mp3`).
- **Nur Cover-Ersatz** (kein Entfernen); eine Cover-URL muss `http`/`https` sein
  (Redirects werden nicht verfolgt – kleiner SSRF-Schutz).
- Dieser Bereich braucht die Library **read-write** unter `/music/Music` (siehe
  Installation). Ohne diesen Mount ist der Editor inaktiv: die Suche liefert
  nichts und nichts ist schreibbar. **`/charts` bleibt read-only** – das
  Manifest wird dort nur gelesen.

**Datei + Bitrate (schreibgeschützt).** Unter dem Track-Feld zeigt eine
schreibgeschützte Zeile den **Library-relativen Pfad** und die **Bitrate/das
Format** des Songs (`320 kbps`, bzw. `FLAC (verlustfrei)` für verlustfreie
Formate). Hilft, alte Nicht-MP3-Dateien (FLAC) zu finden. Rein informativ – wird
nie gespeichert.

**Im Browser abspielen + Herunterladen (optional, standardmäßig AUS).** Ist das
Flag `TAGEDITOR_AUDIO_ENABLED` eingeschaltet, erscheint auf dem Cover des
geladenen Songs ein **Play-Overlay** (spielt die Datei über ein HTML5-`<audio>`-
Element ab, mit Range-/Seek-Unterstützung) und darunter ein **Download-Button**.
Abspielen funktioniert **nur für MP3** – bei FLAC/verlustfreien Formaten ist der
Play-Button deaktiviert (Hinweis „Nur MP3 abspielbar"), da Browser (v. a. Safari)
sie oft nicht dekodieren; der **Download funktioniert für alle Formate** (auch
FLAC).

> **Sicherheitshinweis (wichtig).** Der Audio-/Download-Endpoint
> (`GET /api/tageditor/audio`) ist dreifach abgesichert: **flag-gesteuert**
> (`TAGEDITOR_AUDIO_ENABLED`, **standardmäßig AUS** – ein frischer Clone hat
> keinerlei Audio-Ausgang, fail-closed), **auth-gesteuert** (dieselbe
> Login-Session wie alle anderen `/api/tageditor/*`-Routen – unauthentifiziert
> `401`) **und** **pfad-gesichert** (derselbe `MUSIC_DIR`-Pfad-Guard wie beim
> Speichern – ein Traversal-/Außen-Pfad wird abgelehnt, kein beliebiges Datei-
> Lesen). Das Flag ist eine **zusätzliche** Schranke, kein Ersatz für Login oder
> Pfad-Guard. Schalte es **nur für privaten/authentifizierten** Gebrauch ein.
> Wird charts-config aus dem Internet erreichbar gemacht, verwende ein **starkes
> Passwort** und am besten einen **VPN-/Reverse-Proxy-Zugang** davor. Das ist ein
> privates Werkzeug für die eigene Library, **kein öffentlicher Musik-Server**.

**In MP3 umwandeln (pro Nicht-MP3-Song).** Ist ein Nicht-MP3-Audiofile geladen
(FLAC/M4A/OGG/…), erscheint in der Aktionszeile ein Button **In MP3 umwandeln**.
Nach einer Bestätigung (ehrlicher Warnhinweis: **FLAC→MP3 ist eine
Qualitätsverschlechterung**, verlustfrei → verlustbehaftet, nicht umkehrbar)
wandelt der Dienst die Datei per ffmpeg in **MP3 320 kbps CBR** um, übernimmt
Tags + eingebettetes Cover, behält die mtime („date added") und legt das
Ergebnis als `<name>.mp3` im selben Ordner ab. Das **Original wird NICHT
gelöscht**, sondern reversibel in den Papierkorb
`/music/Music/.charts-trash/flac2mp3-<Datum>/` verschoben (gleiche Konvention
wie das Dedup). Die Herkunftsmarker werden geleert → der Song ist danach
**handgepflegt** (die Automatik fasst ihn nicht mehr an). Schlägt ffmpeg fehl,
bleibt das Original unangetastet und nichts wandert in den Papierkorb. Der
Convert-Button ist **nur auth-geschützt** (wie alle `/api/tageditor/*`-Routen),
**nicht** hinter `TAGEDITOR_AUDIO_ENABLED` – dieses Flag gilt nur für den
Abspiel-/Download-Endpoint. Der bewusste Klick pro Song verstößt nicht gegen die
Regel „die Automatik fasst den handgepflegten Bestand nicht an".

**Song löschen (roter Button, bei geladenem Song).** Rechts am Ende der
Datei-Info-Zeile („Datei … · 261 kbps") sitzt ein **roter** Button
**Song löschen** (gleiche rote Papierkorb-Optik wie die Trash-Verwaltung). Er erscheint nur, wenn ein Song
geladen ist, und funktioniert für **jedes** vom Editor ladbare Audioformat
(nicht nur MP3). Nach einer Bestätigung passiert **beides**: (1) die Audiodatei
wird **reversibel** in den Papierkorb verschoben – jede Löschung in einen
**eigenen, zeitgestempelten** Unterordner
`/music/Music/.charts-trash/tageditor-delete-<JJJJ-MM-TT_HH-MM-SS>/` (mit kurzem
`-<n>`-Zähler, falls zwei Löschungen in dieselbe Sekunde fallen) – **nicht** hart
gelöscht, mit erhaltener mtime, aus dem Papierkorb wiederherstellbar. Der eigene
Ordner pro Löschung sorgt dafür, dass die Datei **immer ihren Originalnamen
behält** (nie eine `(2)`-Dublette, auch beim mehrfachen Löschen/Wiederherstellen
desselben Songs). Und (2) der **Manifest-Eintrag** des Songs
(Schlüssel = Datei-Basename, kleingeschrieben; bei YouTube-/Upload-Songs der
Download-Name `<Artist> - <Titel>.mp3`, gefunden über Artist + Titel – alle
passenden Einträge) wird entfernt, und die zugehörigen **Quelldateien im
Charts-Ordner** wandern in den Papierkorb-Eintrag (versteckter Unterordner
`.charts-sources/`, nicht als eigene Zeile gelistet, wird beim endgültigen
Löschen mitentfernt), damit
**charts-import den Song beim nächsten Lauf nicht erneut importiert** (die
Manifest-Einträge sind persistent – ohne diesen Schritt käme der Song zurück).
Wiederherstellen legt Bibliotheksdatei, Quelldateien und alle Manifest-Einträge
zurück (nichts wird überschrieben). Mit der **alten** Version gelöschte Songs
haben keine Quellen-Sidecar und brauchen ggf. eine manuelle Bereinigung
(Manifest-Eintrag + Datei im Charts-Ordner entfernen). Dafür müssen `/charts`
(State) und `/downloads` im Container schreibbar gemountet sein (`compose.yml`).
Liegt der Song in seinem eigenen Stack-Single-Ordner `<Artist>/<Titel>/` und ist
dieser danach leer, wird der leere Ordner aufgeräumt; ein Ordner mit weiteren
Dateien bleibt unangetastet. Danach kehrt der Editor in den leeren
„Song auswählen"-Zustand zurück. **Anwendungsfall:** ein YouTube-Download kam mit
falschem Artistnamen herein und wurde mit korrektem Namen neu geladen – die
entstandene Dublette entfernt dieser Button mit einem Klick. Der Delete-Endpoint
(`POST /api/tageditor/delete`) liegt hinter demselben Auth-Gate und demselben
`MUSIC_DIR`-Pfad-Guard (Realpath, kein Traversal/Außen-Pfad) wie alle anderen
`/api/tageditor/*`-Routen; er ist **nicht** hinter `TAGEDITOR_AUDIO_ENABLED`.

**Nicht-MP3-Liste (unterhalb des Editors).** Eine schreibgeschützte Liste zeigt
**nur Nicht-MP3-Audiodateien** der Library (FLAC/M4A/OGG/… – keine
txt/cover.jpg/.m3u/.nfo). Papierkorb-, `@eaDir`-, `#recycle`- und Punkt-Ordner
werden übersprungen (gleiche Index-Filterung wie die Suche). Jeder Eintrag zeigt
den Library-relativen Pfad + das Format und bietet **Im Tag-Editor öffnen**, um
den Song oben zu laden (z. B. um ihn in MP3 umzuwandeln).

**Papierkorb-Verwaltung (unterhalb der Nicht-MP3-Liste).** Der ganze Baum unter
`/music/Music/.charts-trash/` wird als **sortierbare Tabelle** mit fünf Spalten
aufgelistet – **PFAD · HERKUNFT · DATUM · GRÖSSE · AKTION** – sowie – ganz oben –
der **Gesamtgrösse** und der **Dateianzahl** des Papierkorbs:

- **PFAD** zeigt nur den bibliotheks­relativen Pfad **ohne** den internen
  Quell-Unterordner-Präfix: `dedup-2026-11-02/When in Rome/The Promise/The
  Promise.mp3` erscheint als `When in Rome/The Promise/The Promise.mp3` (weiter
  im neutralen Label-Chip, umbricht innerhalb der Spalte). Das ist **nur
  Anzeige** – Löschen/Wiederherstellen arbeiten unverändert mit dem echten,
  vollen Papierkorb-Pfad.
- **HERKUNFT** ist ein kleines Badge, aus dem Präfix abgeleitet: `dedup`,
  `Tag-Editor` (tageditor-delete), `FLAC→MP3` (flac2mp3), `Upgrade` (die
  nackten `<JJJJMMTT>/`-Einträge) oder `—`, wenn das Präfix nicht erkannt wird.
- **DATUM** ist das aus dem Präfix geparste Datum (bei Tag-Editor-Löschungen
  inkl. Uhrzeit, z. B. `2026-11-05 16:26:44`) in einer eigenen Spalte.
- **GRÖSSE** die Dateigrösse, **AKTION** die Buttons (Löschen / nur bei
  wiederherstellbaren Zeilen auch Wiederherstellen).

Ein **Klick auf einen Spaltenkopf** sortiert nach dieser Spalte und schaltet
auf-/absteigend um (▲/▼-Anzeige): PFAD/HERKUNFT alphabetisch, DATUM
chronologisch (nach dem echten Zeitstempel; nicht erkennbare Einträge ganz
unten), GRÖSSE numerisch (nach Bytes). Standard-Sortierung: **DATUM absteigend**
(neueste zuerst). Aufgelistet werden **alle** Dateien (auch Nicht-Audio wie
`cover.jpg`, die beim Verschieben mitwandern). Die Liste ist read-only und
TTL-gecacht. Drei Aktionen:

- **Einzelne Datei endgültig löschen** (harter Löschvorgang) – mit Bestätigung
  pro Datei.
- **Ganzen Papierkorb leeren** – mit einer deutlichen Bestätigung. Das ist
  **unwiderruflich**: der Papierkorb IST die letzte reversible Stufe, was hier
  gelöscht wird, ist endgültig weg.
- **Einzelnen Song wiederherstellen (grüner Button)** – erscheint **nur** auf
  Zeilen, die über den „Song löschen"-Button des Tag-Editors gelöscht wurden
  (unter `tageditor-delete-<JJJJ-MM-TT_HH-MM-SS>/`); Convert-/Dedup- und charts-import-
  Upgrade/Replace-Zeilen behalten nur den roten Löschen-Button (ihr Ursprungsort
  ist mehrdeutig, daher ausserhalb des Umfangs). Nach einer leichten Bestätigung
  (Wiederherstellen ist nicht destruktiv) wandert die Datei zurück an ihren
  **exakten ursprünglichen Ort** in der Library, ihr charts-import-
  **Manifest-Eintrag wird neu angelegt** (der Stack kennt den Song wieder), und
  ein zuvor entfernter `<Artist>/<Titel>/`-Ordner wird neu erstellt.
  **Kollision = Ablehnung:** Liegt am ursprünglichen Ort bereits eine Datei
  (z. B. der Song wurde unter dem korrekten Namen neu geladen), wird die
  Wiederherstellung abgelehnt und die vorhandene Datei **nie überschrieben**. Das
  funktioniert, weil das **Löschen** im Tag-Editor eine kleine Restore-Sidecar
  (`<gelöschte-Datei>.trashinfo.json`, in der Liste ausgeblendet) mit dem
  Original­pfad + entferntem Manifest-Eintrag schreibt. **Nur Songs, die mit dem
  Tag-Editor NACH Einführung dieser Funktion gelöscht wurden, sind
  wiederherstellbar** – ältere Löschungen haben keine Sidecar, und der Button
  lehnt mit einer klaren „keine Restore-Daten"-Meldung ab. Nach dem
  Wiederherstellen wird die Papierkorb-Liste sofort neu geladen (die Zeile
  verschwindet, Zähler/Grösse aktualisiert), analog zum Löschen.
  Die Erfolgsmeldungen von Löschen und Wiederherstellen zeigen den Satztext
  normal weiss und den Dateipfad in einem umrandeten Chip (`.te-pathchip`,
  Label-Stil). Der Chip trägt je Aktion die volle Farbpalette des zugehörigen
  Buttons (Hintergrund + Umrandung + Text) – rot beim Löschen (`#3a1616` /
  `#7a2a2a` / `#ffb4b4`), grün beim Wiederherstellen (`#16321f` / `#2a7a3a` /
  `var(--ok)`). Der Chip fliesst im Satz mit und bricht bei langen Pfaden um,
  bleibt dabei aber EIN durchgehendes Label (nur an Anfang und Ende gerundet,
  nicht pro Zeilenfragment). Die zugehörigen Bestätigungsdialoge (Löschen /
  Wiederherstellen) verwenden dieselbe Darstellung.

**Sicherheit:** Liste **und** Löschen/Leeren/Wiederherstellen liegen hinter demselben Auth-Gate
wie jede andere `/api/tageditor/*`-Route (401 anonym). Das Löschen ist **streng
auf `.charts-trash` beschränkt**: über die bestehende MUSIC_DIR-Prüfung hinaus
verlangt eine zusätzliche Realpath-Containment-Prüfung, dass der aufgelöste Pfad
**innerhalb** des Papierkorbs liegt – so kann **keine** Library-Datei ausserhalb
des Papierkorbs über diesen Endpoint gelöscht werden (Schutz gegen Traversal UND
gegen einen Bug, der einen Nicht-Papierkorb-Pfad durchreicht). **Symlinks werden
nie aus dem Papierkorb heraus verfolgt**, und das Leeren verlangt serverseitig
ein **ausdrückliches Confirm-Flag** (kein Ein-Klick). **Das Wiederherstellen
nutzt dieselben Guards** (die Quelle muss streng innerhalb `.charts-trash`
liegen; das Wiederherstellungsziel ist innerhalb `MUSIC_DIR` geschützt und darf
nie wieder im Papierkorb landen), kann also weder ausserhalb des Papierkorbs
lesen noch ausserhalb der Library schreiben.

> **Warum diese manuelle Sicht/Steuerung?** Die automatische Aufbewahrung
> (`TRASH_RETENTION_DAYS`, Default 30, in **charts-import**) löscht nach
> **Datei-mtime**, und Dateien wandern per `os.rename` in den Papierkorb, was
> ihre **ursprüngliche (oft alte) mtime** behält. Eine Datei, die beim Verschieben
> schon alt war, kann also bereits „>30 Tage" sein und beim **nächsten**
> charts-import-Cleanup weggeräumt werden – nicht erst 30 Tage nach dem
> Verschieben. Darum zeigt die Verwaltung die Grössen und lässt gezielt
> prüfen/löschen, statt sich auf den altersbasierten Sweep zu verlassen.

> **ffmpeg** ist seit diesem Feature **Teil des charts-config-Images** (für die
> MP3-320-CBR-Umwandlung), via `apt-get` installiert. Ohne den Audio-/Download-
> Endpoint hat es keine weitere Funktion.

## Woher die Daten kommen

- **Deezer / Last.fm / Apple Music:** direkte Abfrage der öffentlichen HTTP-APIs (WAN). Ohne
  `LASTFM_API_KEY` ist nur der Last.fm-Teil ausgegraut – der Rest läuft.
- **Energy-Live-Status:** aus der Status-JSON, die `charts-energy` nach
  `state/.charts-status/` schreibt.
- **Kein Docker-Zugriff, kein Neustart-Knopf:** anders als das Dashboard braucht
  charts-config die Docker-SDK **nicht**. Das Künstler-Panel schreibt nur die
  lokale Auswahldatei im State-Ordner; `.env` und `charts.json` werden nicht
  geändert. Kein Socket-Mount, kein Proxy, kein Container-Start/-Stop.

## Login

charts-config hat einen **eigenen** Login, getrennt vom Dashboard/songrequest
(es zeigt interne Snippets):

- `CONFIG_USERNAME` (Default `admin`) + `CONFIG_PASSWORD`.
- Ist `CONFIG_PASSWORD` leer, fällt es auf die gemeinsamen
  `APP_USERS`/`APP_PASSWORD` zurück.

Ohne irgendein Passwort startet der Dienst **nicht** (fail-closed) – die Seite
kann von außen erreichbar sein.

## Konfiguration (zentrale `.env`)

| Variable | Default | Zweck |
| --- | --- | --- |
| `CONFIG_PORT` | `5058` | Host-Port der Web-UI |
| `CONFIG_USERNAME` | `admin` | Benutzername für charts-config |
| `CONFIG_PASSWORD` | – | Passwort (leer = Fallback auf `APP_USERS`/`APP_PASSWORD`; fehlt beides, startet der Dienst nicht) |
| `SESSION_SECRET` | – | Zufallsstring für Session-Cookies; leer = erneuter Login nach Neustart |
| `LASTFM_API_KEY` | – | optional, für die Last.fm-Tag-Prüfung (leer = Last.fm-Box ausgegraut) |
| `DASHBOARD_GENRE_CACHE_TTL` | `86400` | Cache-TTL der Deezer-Genre-Tabelle im Quellen-Finder (Sekunden; Refresh beim ersten Aufruf nach Ablauf) |
| `CHARTS_LANG` | – (leer = Englisch) | Sprache für UI **und** Logs (`de`/`fr` verfügbar) – stackweiter Schalter, kein eigener UI-Umschalter |
| `CONFIG_DONATE` | `1` | dezenter Spenden-Footer (PayPal/Revolut); `0`/`false`/`no` blendet ihn aus |
| `TAGEDITOR_INDEX_TTL` | `300` | Rebuild-Takt des Tag-Editor-Suchindex (Sekunden); von compose gesetzt |
| `TAGEDITOR_COVER_MAX_BYTES` | `8388608` | max. Cover-Upload/-Download-Größe (8 MiB); von compose gesetzt |
| `TAGEDITOR_COVER_FETCH_TIMEOUT` | `15` | Timeout für Cover-URL-Abruf (Sekunden); von compose gesetzt |
| `TAGEDITOR_AUDIO_ENABLED` | `0` | Im-Browser-Abspielen + Download eines geladenen Songs (**standardmäßig AUS**, fail-closed). An = Audio-Endpoint zusätzlich hinter Login **und** Pfad-Guard; nur für privaten/authentifizierten Zugriff einschalten (siehe Sicherheitshinweis) |
| `TAGEDITOR_CONVERT_TIMEOUT` | `600` | Timeout (Sekunden) für eine einzelne FLAC→MP3-ffmpeg-Umwandlung; begrenzt ein hängendes ffmpeg |

### Tab „.env“

Mehrzeilige Werte wie `CHARTS` nutzen die volle Gruppenbreite und ein höheres,
vertikal vergrösserbares Textfeld. Die Darstellung formatiert oder verändert
gespeicherte JSON-Werte nicht automatisch. Ist `CHARTS_FILE` gesetzt und
erfolgreich geladen, hat diese Datei Vorrang vor dem `CHARTS`-Wert.
Für Verwaltung über das `CHARTS`-Feld stattdessen `CHARTS_FILE` leeren und
speichern; die bisherige JSON-Datei muss nicht gelöscht werden.

Der passwortgeschützte Tab steht am Ende der Navigation und zeigt die Einstellungen nach Gruppen aus
`.env.example`, übernimmt deren Kommentare als Hilfe und verlinkt mit 📖 auf die
jeweilige Service-Dokumentation. Beim Speichern wird die zentrale `.env` aus
der aktuellen Vorlage neu aufgebaut; gespeicherte Werte werden übernommen und
aktive zusätzliche Variablen am Ende erhalten. Kommentare und Formatierung aus
der alten `.env` werden durch die aktuelle Vorlage ersetzt.
Unveränderte Werte behalten ihre ursprüngliche Compose-Schreibweise (auch
`$VAR`-/`${VAR}`-Ausdrücke); neu eingegebene oder geänderte Werte werden
hingegen als wörtliche Werte gespeichert.
„Eigene Variablen“ sind aktive Schlüssel, die der eingebundenen Vorlage
fehlen. Werte regulärer Variablennamen können einzeln angezeigt und bearbeitet
werden; sie sind zunächst verborgen und werden nicht automatisch gelöscht.
Bei Änderungen an eigenen Variablen schlägt der Editor vorsichtshalber die
Neuerstellung aller Stack-Dienste vor, da deren Abhängigkeiten unbekannt sind.

Zugangsdaten wie Passwörter, API-Schlüssel und Tokens sind zunächst verborgen.
Das Auge lädt den jeweiligen Wert erst auf Klick; es zeigt geschlossen/offen
den aktuellen Zustand und sitzt im Eingabefeld. Punkte stehen für einen
verborgenen Wert, ohne dessen Länge anzuzeigen. Änderungen bleiben auch beim Verbergen erhalten.
Ein unverändertes Feld wird nicht neu geschrieben; das Leeren eines angezeigten
Werts oder das separate Kästchen leert ihn ausdrücklich. Nicht angezeigte leere
Passwortfelder lassen bestehende Werte unverändert. **Jeder angemeldete
Config-Benutzer kann Werte anzeigen**, es gibt keine getrennte Admin-Rolle.
Zugang einschränken und HTTPS verwenden; nach dem Anzeigen liegt der Wert im
Browser. Individuelle Fremdvariablen mit unzulässigen Namen bleiben nur als
Namen sichtbar und unverändert. Vor einer tatsächlichen Dateiänderung
entsteht eine private Sicherung in `.env-backups/`. `charts-config` bleibt
unprivilegiert; für diese Funktion sind `.env` und das separate
Sicherungsverzeichnis read-write gemountet, `.env.example` ist read-only. Der
konfigurierte `PUID:PGID` muss die Host-`.env` und `.env-backups/` schreiben
dürfen.

Das Speichern führt **keinen** Container-Neustart aus. Direkt unter der
Speicherbestätigung und nochmals am Ende des Tabs steht ein
kopierbaren `docker compose up -d --no-deps --force-recreate ...`-Befehl für
die betroffenen Dienste an; im Projektordner ausführen. Dafür ist kein
Image-Rebuild nötig.
Änderungen an `MIN_BITRATE` betreffen auch den Quarantänevergleich von
`charts-import`.

## Zugriff

Im LAN direkt über `http://<host>:5058`. Für den Zugriff von außen hinter einen
Reverse Proxy legen (z. B. `config.deine-domain.tld` → `http://<host>:5058`,
kein WebSocket nötig) und **HTTPS** verwenden – das Login nutzt ein Session-Cookie.

## Sicherheit

- Läuft als **unprivilegierter User** (`PUID:PGID`), **nicht** als root.
- **Kein** Docker-Zugriff: der Quellen-Finder spricht mit Deezer/Last.fm/Apple Music (WAN) und
  liest die charts-energy-Status-JSON. Kein Socket-Mount, kein Proxy, kein
  Container-Start/-Stop.
- Mountet `state/` und den Download-Ordner read-write für Künstler-Auswahl,
  Manifest und Tag-Editor-Quelldateien. `charts.json` bleibt unberührt.
- Für den authentifizierten `.env`-Tab ist nur die fest konfigurierte
  `.env`-Datei read-write gemountet; `.env.example` ist read-only und
  `.env-backups/` ist ein separates Mount-Ziel. Das Projektverzeichnis und der
  Docker-Socket werden nicht gemountet; der Editor kann nur den festen
  `.env`-Pfad bearbeiten.

## Installation

charts-config ist Teil des charts-stack und wird **nicht** einzeln installiert,
sondern über das gemeinsame Stack-Projekt (eine `compose.yml` + eine zentrale
`.env` im `charts-stack`-Ordner). Siehe das Haupt-README für die vollständige
Installation. Nur diesen Dienst neu bauen/starten:
`docker compose up -d --build charts-config` aus dem `charts-stack`-Ordner.

### Künstler-/Szenen-Panel – Deployment

Das Inventar wird von `charts-sync` erzeugt, charts-config zeigt und speichert
die Auswahl. Nach dem Einspielen dieser Funktion beide Dienste neu bauen und
erstellen:

```bash
docker compose up -d --build charts-sync charts-config
```

Inventar und Auswahl liegen im gemeinsamen `state/`. Bestehende Installationen
müssen zuerst gemäss Haupt-README migriert werden. Der Filter bleibt deaktiviert, bis er im
Künstler-Panel ausdrücklich eingeschaltet wird.

### Manueller Tag-Editor – Mount und Rebuild

Der Tag-Editor braucht die Musik-Library **read-write** gemountet. Die Stack-
`compose.yml` ergänzt das beim `charts-config`-Dienst bereits:

```yaml
    volumes:
      - ${MUSIC_ROOT:-/volume2/music}/Charts:/charts             # Status + Manifest + lokale Auswahl
      - ./lang:/lang:ro                                          # Sprachdateien
      - ${MUSIC_ROOT:-/volume2/music}/Music:/music/Music         # read-write für den Tag-Editor
```

`/charts` ist read-write (unter anderem für Manifestpflege und die lokale
Künstler-Auswahl); `/music/Music` bleibt für den Tag-Editor read-write. Nach
dem Einspielen des neuen Codes das Image neu
bauen, damit die neuen Abhängigkeiten (`mutagen`, `Pillow`) installiert werden:

```bash
docker compose build --no-cache charts-config
docker compose up -d charts-config
```

**Neue Sprach-Keys brauchen einen Restart.** Die `lang/{en,de,fr}.json` sind
read-only unter `/lang` gemountet; ein `--no-cache`-Rebuild allein zieht
geänderte Sprachdateien **nicht**. Nach dem Kopieren der aktualisierten `lang/`-
Dateien in den NAS-Mount `docker restart charts-config` ausführen, damit der
Loader die Tabelle neu einliest – sonst erscheinen neue Labels als rohe Keys.
Auf Synology notfalls den Container neu erstellen
(`docker compose up -d --force-recreate charts-config`).

## Sprache

charts-config folgt dem stackweiten `CHARTS_LANG` (leer = Englisch; `de`/`fr`
verfügbar). Ein Schalter für den ganzen Stack, kein eigener UI-Umschalter –
Sprache ändern = `.env` anpassen + Container neu starten (kein Rebuild, die
Sprachdateien kommen read-only aus dem `/lang`-Mount).

Auch der `.env`-Editor übersetzt sämtliche Vorlagengruppen, Feldbeschreibungen
und Dokumentationslabels. Technische Variablennamen, Beispielwerte, gespeicherte
Werte und Geheimnisse werden **nicht** übersetzt. Die englische `.env.example`
bleibt die kanonische Vorlage; beim Speichern bleiben deren Kommentare Englisch.
Die UI-Texte liegen unter `config.env.*` in den gemeinsamen `lang/*.json`.
Bei neuen Vorlagenfeldern oder Überschriften diese Schlüssel in **allen drei**
Sprachen ergänzen. Die Vollständigkeitstests prüfen das gesamte Vorlagenschema,
einschliesslich optionaler Felder und mehrfach genutzter Einstellungen.

Fallback: fehlende Übersetzung → Englisch; noch unbekanntes Vorlagenfeld oder
unbekannte Gruppe → vollständiger Originalkommentar bzw. Originalüberschrift
(einschliesslich Inline-Hinweisen, ohne Satz- oder Längenkürzung), nie ein roher
Übersetzungsschlüssel. Dashboard-Zustände, Zahlen/Zeiten und zugängliche
Bedienelementbeschriftungen folgen ebenfalls `CHARTS_LANG`; unbekannte
technische Zustände und externe Künstler-/Songnamen bleiben unverändert.

Die Pushover-Auswahl `PUSHOVER_DEVICE_<SERVICE>` wird dem jeweiligen Dienst
zugeordnet, einschliesslich `SONGREQUEST`. Leer bedeutet **kein Versand**;
es gibt keinen Rückgriff auf eine globale Geräteliste. Token und Benutzerschlüssel
bleiben gemeinsame, im Editor verdeckte Zugangsdaten.
Das separate Feld `PUSHOVER_DEVICE_HITPARADE_USERS` legt die Empfänger der
Hitparaden-Neueintritte fest; es ist unabhängig von Digest und technischen
Hitparade-Meldungen. Details stehen im [Hitparade-README](../charts-hitparade/README.md).

Gezielte Offline-Prüfung in der privaten Entwicklungsarbeitskopie (aus
`charts-config/`, nur synthetische Testdateien; Tests sind nicht im öffentlichen
Release enthalten):

```bash
../.venv/bin/python -m pytest -q tests/test_env_editor.py tests/test_i18n.py \
  --basetemp=.pytest-tmp-ui
```

> 🇬🇧 English version: [README.en.md](README.en.md)
