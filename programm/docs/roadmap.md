# Was noch offen ist

Diese Datei löst `PLAN.md` als Arbeitsliste ab; `PLAN.md`
liegt als abgeschlossener v1-Plan in [`archiv/`](archiv/PLAN.md).

Der **Struktur-Backlog** aus dem Review vom 2026-09-05 ist abgearbeitet (unten,
mit dem, was sich dabei geändert hat). Offen bleiben damit nur noch die beiden
**Funktionslücken**, die niemand außer Niklas erledigen kann — allen voran der
Testlauf auf dem Schul-Laptop. Er blockiert die Inbetriebnahme.

## Jahrgangsliste wie die anderen Listen, Haken in jeder Legende (2026-12-18) — gebaut

Vorgabe Niklas, in drei Runden entschieden:

- **Die Jahrgangsliste** färbt wie Fach und Verlag, nur trägt die ganze Zeile,
  was dort der Jahrgang trägt: Schrift, Hinterlegung nach der Planung (nicht
  mehr nach dem, was an der Liste in IServ zu ändern ist) und die
  IServ-Markierung an jedem Feld. Die Striche zählen sich zusammen: eine
  Buchreihe, die anzulegen und in die Bücherliste einzutragen ist, hat oben
  und unten.
- **Gelbe Felder** behalten in einer markierten Zeile deren Farbe; der Strich
  oben ist gelb, steht dort schon einer, ein zweiter darüber.
- **Jedes Fach** hat eine Markierung: die der Zeile und seine eigene
  zusammen; bei verschiedener Farbe die der Zeile und der eigene Strich
  darüber.
- **„leihbar“ umstellen:** nur das Häkchen gelb markiert, Strich unten. Eine
  Zeile wird dafür nicht geteilt.
- **Einführung abgelehnt** ist in allen Bücherlisten grau und
  durchgestrichen; die grauen Fächer anderer Jahrgänge bleiben nur grau.
- **Jede Gruppe der Legende hat einen Haken**, in allen Tabellen. Nach dem
  Programmstart: Fach und Verlag Schrift und Buchreihe, Jahrgang der
  IServ-Vergleich, die Übersicht nach dem Reiter; danach bleibt jeder
  Haken, wie er gesetzt wurde, bis zum nächsten Start.
- Bestätigt: Verlag und Übersicht zeigen eine Buchreihe, die genau nach dem
  Vorjahr ganz ausgemustert wurde, auch wenn IServ sie schon aus allen
  Bücherlisten genommen hat (`gezeigte_paare`, wie im Fach).

Regeln: `buecherlisten/planung/README.md`, „Die Tabelle der
Jahrgangs-Ansicht“ und „Die Farblegende und ihre Haken“.

## Fächer bearbeiten, Excel-Tabellen (2026-12-18) — gebaut

Vorgabe Niklas, in drei Runden entschieden:

- Der grüne Knopf **„Fach hinzufügen“** in der Fach-Übersicht ist weg (samt
  `POST /api/buchplanung/fach/neu`); ein Fach kommt als neue Zeile in
  „Fächer bearbeiten“ dazu.
- Die **Fächer-Tabelle** dort ist sortierbar wie die übrigen und steht beim
  Öffnen nach Aufgabenfeld und Fach, ohne Aufgabenfeld zuletzt. Auf dem Blatt
  `Fächer` stehen die Fächer nach Fach.
- **Umbenennen und Löschen** nur bei einem Fach ohne Bücher. Bücher hat ein
  Fach mit einer Zeile auf `Fächer & Jahrgang` oder einer Rücklage in der
  Planungsdatei dieses Schuljahrs, abgelehnt oder nicht (`Buchreihen` zählt
  nicht), oder mit einer Buchreihe in den IServ-Listen dieses Schuljahrs.
  Vor- und Folgejahr zählen ausdrücklich nicht. Sonst sind Name und
  Löschzelle grau und nicht anklickbar.
- **Jedes Blatt der Planungsdatei außer `Info`** ist eine Excel-Tabelle mit
  Filtern, bei jedem Speichern genau so groß wie ihr Inhalt; was beim
  Schrumpfen wegfällt, ist gelöscht. Die beiden anderen Mappen bleiben, wie
  sie sind.

Geprüft 2026-12-18: Excel unter Windows öffnet die Datei mit den Tabellen
ohne Reparaturmeldung.

## Striche der IServ-Markierung (2026-12-18) — gebaut

Vorgabe: Der Strich oben betrifft immer die Buchreihe, der unten die
Bücherliste des Jahrgangs. Geändert hat das zwei Fälle, die bis dahin nur den
Strich unten trugen: die Felder einer Buchreihe, die in IServ anzulegen ist
(blau), und Titel, Verlag und Preise, die IServ anders nennt (gelb). Beide
haben jetzt nur den oben. So bleiben, ausdrücklich entschieden:

- **Buchreihe ausgemustert (ganz):** oben und unten. Sie ist aus den
  Bücherlisten zu nehmen, und an sich wäre sie auszumustern; gelöscht wird
  eine Buchreihe in IServ nie, darauf vergleicht nichts.
- **Buchreihe ausgemustert (vorübergehend):** nur unten, die einzige
  Ausnahme. An der Buchreihe ist nichts zu tun.
- **Nur in IServ:** nur oben, auch am Jahrgang (wie seit 2026-11-06).

Regel und Fälle: `buecherlisten/planung/README.md`, Abschnitt „Markierung“.

## Fächer und Wahlregeln (2026-12-15) — gespeichert und bearbeitbar, Wahlbereiche offen

Vorgabe Niklas: ein Fachblatt in der Planungsdatei mit allen Fächern, auch
ohne Buch, ihren Kürzeln, der Fachkonferenzleitung und je Jahrgang, wie das
Fach belegt wird, dazu Regeln wie „Religion oder Werte und Normen“ oder „in
Jg. 11 mindestens 3 aus Ch, Bi, Inf, Ph“. Entschieden in drei Runden:

- Zwei Blätter `Fächer` und `Wahlregeln`, von Hand auszufüllen. Fachnamen
  und Status lassen sich im Menü **aus IServ vorbelegen** (nur leere Felder,
  auch Fächer, die nur als Titel einer Option im Wahlbereich vorkommen).
- Nachtrag 2026-12-16: **Beim Anlegen aus IServ** kommen beide Blätter nach
  der Frage nach Fach und Jahrgang, vorbelegt (Status aus den Listen,
  Kürzel aus dem Vorjahr, je Wahlbereich eine Regel, wo sie eindeutig ist);
  Kürzel und Kürzel der Fachkonferenzleitung sind dort Pflicht, die
  Fachnamen fest. Der **Name der Fachkonferenzleitung fällt weg**, überall:
  das Kürzel reicht (der Druck zeigte ohnehin das Kürzel).
- Nachtrag 2026-12-18: **auch die Kopie** fragt vor dem Schreiben nach
  Fächern und Wahlregeln, und auf beiden Wegen kann die Tabelle, was sie in
  „Fächer bearbeiten“ kann (Fächer und Jahrgänge dazu und weg); die Namen
  sind nur noch bei Fächern mit Büchern fest. **Fehlen einem Fach Kürzel oder
  Leitung** - etwa einem, das IServ erst nach dem Anlegen bekommt -, zeigt
  seine Seite nur „Fach bearbeiten“, und Drucken öffnet erst „Fächer
  bearbeiten“ („Drucken abbrechen“ bricht ab). Erzwungen wird der Eintrag
  erst, bevor etwas mit dem Fach geschieht (Planungs-README, „Ein Fach ohne
  Kürzel oder Fachkonferenzleitung“).
- Nachtrag 2026-12-24: „Fach bearbeiten“ hat kein eigenes Menü mehr, sondern
  öffnet „Fächer bearbeiten“ mit farbig hinterlegtem Fach und hinterlegten
  Regeln. Gespeichert wird damit wie in der Übersicht: ein Fehler an anderer
  Stelle hält auf.
- Status je Jahrgang: Pflicht, Wahlpflicht (braucht eine Regel; ohne eine
  speichert das Menü nicht), Freiwillig (ohne Regel; heißt individuelle
  Ausleihe - so ist heute die Oberstufe). Eine Auswahl Paket/Individuell je
  Jahrgang wurde erwogen und verworfen.
- Wahl zwischen Büchern eines Fachs: Optionen dürfen ISBNs sein.
- Die Fachlistenbestätigung steht einmal je Fach auf `Fächer`.
- Optionen einer Regel bündeln Fächer mit `+` oder `&` („2. FS oder GE und
  DS“ = „Fr, La, GE + DS“, genau eins).
- Fachkonferenzleitung und Aufgabenfeld kommen nur noch aus der Datei; die
  Verbindung zur Schulwebsite ist gekappt (`trg_web.py` entfernt). Auch die
  Mehrjahresbände nehmen ihr Aufgabenfeld aus der Planungsdatei.
- Fächer ohne Buch stehen auf `Fächer`; die Zeile auf `Fächer & Jahrgang`
  bleibt für die Bestätigung der leeren Liste.
- Bearbeitet wird in „Fächer bearbeiten“ (Fach-Übersicht, alles) und „Fach
  bearbeiten“ (Fach-Seite, ein Fach und seine Regeln).
- Nachtrag 2026-12-29: Die Jahrgangs-Übersicht öffnet dasselbe Menü über
  „Jahrgänge bearbeiten“.

Regeln: `buecherlisten/planung/README.md`, „Fächer und Wahlregeln“.

**Offen (zweiter Schritt):** je Jahrgang aus den Regeln Grundpaket und
Wahlbereiche vorschlagen (IServ kennt je Wahlbereich nur „genau eine Option“;
„k aus n“ wird in Kombinationen aufgelöst, gezählt nur Fächer mit Buch im
Jahrgang) und die Jahrgangsliste in IServ damit vergleichen: Paket oder
individuell, Pflichtbuch im Wahlbereich, Wahlbuch im Grundpaket, fehlende
Option. Eingetragen wird in IServ weiter von Hand.

## Jahrgangslisten: eine Zeile je Buchreihe (2026-12-16) — gebaut, zwei Punkte offen

Die Bücherliste eines Jahrgangs hinterlegt seit 2026-12-15, was an ihr in IServ
zu ändern ist, statt was ganz neu oder weg ist. Seit 2026-12-16 hat sie eine
Zeile je Buchreihe:
- Im Fach stehen alle Fächer der Buchreihe, die anderer Jahrgänge grau.
- Teilzeilen gibt es nur bei „leihbar“, wenn es über die Jahre wechselt.
- Hinterlegt ist nur, was das ausgewählte Schuljahr angeht: die Zeile blau
  oder rot, beim Umstellen von „leihbar“ nur das Häkchen gelb.
- Die Jahreszahlen stehen hinter dem Titel bzw. dem Häkchen. Was nicht gilt,
  ist grau, Abgelehntes dazu durchgestrichen.

Regeln: `buecherlisten/planung/README.md`, „Die Tabelle der
Jahrgangs-Ansicht“. Die Hinterlegung nach dem, was an der Liste zu ändern
ist, hat am 2026-12-18 die Hinterlegung nach der Planung samt Markierung an
der ganzen Zeile abgelöst (oben).

**Offen (Vorgabe vom 2026-12-16):** Bücher, die in der IServ-Liste fehlen,
stehen vorerst unten unter „Nicht in IServ“. In welche Tabelle sie gehören
(Grundpaket oder ein Wahlbereich), soll die Fächerübersicht entscheiden;
danach werden sie dort eingeordnet.

**Offen (später umsetzen, Vorgabe vom 2026-12-15):** Je Jahrgangsliste steht ein
Buch höchstens einmal, leihbar oder nicht. Ein Antrag, dessen Annahme zu einem
Jahrgang führen würde, in dem die Buchreihe zugleich als Leih- und als Kaufbuch
gilt, soll nicht angenommen werden können; ein Tooltip am gesperrten Knopf
erklärt, warum. Bis dahin zeigt die Jahrgangsliste so einen Fall in zwei
Teilzeilen.

## Buchmenü in der Verlags-Ansicht (2026-12-14) — gebaut

Vorgabe Niklas: In der Verlags-Ansicht ein Buchmenü mit dem Block „Buchreihe“
und der Möglichkeit, eine Buchreihe zu einem Schuljahr auszumustern (wird nicht
mehr produziert) und Einführungen abzulehnen, weil es sie noch nicht gibt.
Entschieden: Auf `Buchreihen` zwei Spalten `Einführung` und `Ausmusterung nach
Schuljahr`, je mit Signatur und Datum, statt einer Liste einzelner
Ablehnungen; die Begründung ist ein fester Satz, keine eigene Spalte. Was das
Auslaufen ausmustert, ist gleich genehmigt; Einführungen nach dem Auslaufen
werden mit derselben Begründung abgelehnt. Der Verlag hat keine Bestätigung:
verfällt die eines Fachs, wird nicht gefragt. Regeln:
`buecherlisten/planung/README.md`, „Verfügbarkeit beim Verlag“.

Offen: kein Menü „Unterschiede“ bei einem Konflikt (die Seite lädt neu); keine
Vorschau beim Tippen, was das Speichern auslöst - das Menü zeigt nur, was schon
gilt.

## Verlags-PDF mit und ohne IServ-Stand (2026-12-12) — gebaut

Das Druckmenü des Verlags hat wie das des Fachs „IServ-Stand benutzen“
(zu Beginn aus) und die Antragsinformationen; Genehmigung, Rückgabe und Status
bleiben beim Fach. Die PDF hat eine Tabelle je Verlag, eine Zeile je Buchreihe,
die Spalten Titel, ISBN, Neupreis, Leihgebühr, Fach, Leihbar, Jahrgang - Fach,
Leihbar und Jahrgang in Teilzeilen wie auf der Verlags-Seite
(`docs/buecherlisten-layout.md`, „Spalten je Ansicht“).

- *Mit IServ-Stand:* IServ, wie es ist, ohne die Korrekturen der Datei
  (`daten.build_verlag_tables`). Die Fächer stehen untereinander über die ganze
  Buchreihe, Leihbar und Jahrgang je „leihbar“ - IServ ordnet die Jahrgänge
  keinem Fach zu.
- *Ohne:* die Planungsdatei (`planungsdruck.verlag_tabellen`), dieselben
  Einträge wie die Fach-PDF mit Jahreszahlen, also auch Künftiges; das Fach
  steht einmal über seinen Teilzeilen; ohne Rücklagen und ohne die
  ausgemusterten Buchreihen. Anmerkungen zu Anträgen tragen ihr Fach vorneweg.
  Gedruckt werden kann so auch ein Schuljahr, das es in IServ noch nicht gibt.
- Ohne Planungsdatei druckt der Verlag nur IServ: das Häkchen ist gesetzt und
  gesperrt. Gibt es auch in IServ keine Bücherlisten, ist das Menü gesperrt.

Hergang: Die Form wurde an zwei Beispielen abgestimmt (Vorgaben vom selben
Tag): zuerst eine Zeile je Buchreihe und Fach, dann je Buchreihe mit
Teilzeilen; die Trennung in leihbare und selbst anzuschaffende Tabellen fiel
zugunsten der Spalte „Leihbar“ weg.

## Code-Qualität aus dem Review vom 2026-12-10

Erledigt: Suite parallel (pytest-xdist, Tk-Tests in einem Worker), ESLint
für `app/static/` mit node als Pflicht in der CI (`SBA_NODE_PFLICHT`),
`app.state` als `AppZustand` (`app/zustand.py`). In `app/`, `bestand/` und
`buecherlisten/` hat keine Funktion mehr eine Komplexität über 15.
`app/schuljahr.py` fängt nur noch die Fehler des IServ-Clients
(`ForbiddenError` ohne Verwalter-Rechte, `AusleiheError` am Ende des
Rückwegs); die Test-Fakes werfen dafür dieselben Ausnahmen wie der echte
Client (`OhneVerwalterrechte`, `nicht_gefunden` in `tests/conftest.py`).

Ebenfalls erledigt (zweiter Durchgang am selben Tag): keine Funktion mehr über
Komplexität 15, Ruff erzwingt das (`C90`, `max-complexity = 15`);
`tools/webdav_probe.py` hat Tests gegen den wsgidav-Testserver;
`buecherlisten/core/layout.py` ist in das Paket `buecherlisten/core/pdf/`
aufgeteilt, `layout.py` bleibt als Schnittstelle (alle Importe unverändert,
PDFs byte-gleich). `buecherlisten/planung/abgleich.py` (rund 1100 Zeilen)
bleibt bewusst ein Modul. Die verbliebenen `except Exception` sind gewollte
Grenzen: Routen in `app/api/`, `tools/diagnose.py`, die Schul-Webseiten in
`buecherlisten/core/erzeugen.py`, das Vorjahr in `buecherlisten/planung/laden.py`.

Offene Entscheidungen (Niklas):
- **`ruff format` erzwingen?** Es würde 139 von 149 Dateien umformatieren
  (Stand 2026-12-10), ein großer Diff, der `git blame` überdeckt; abhelfen
  ließe sich mit `.git-blame-ignore-revs`. Bis dahin gilt nur `ruff check`.
- **DOM-Tests für `buchplanung.js` mit jsdom im Repo?** Widerspräche der
  bisherigen Entscheidung „keine JS-Testumgebung im Repo“ (jsdom nur als
  Prüfung von Hand im Scratchpad). Bis dahin: ESLint plus die node-Tests der
  reinen Funktionen.
- **Die datierten „Vorgabe vom …“-Notizen** (73 in Python, 17 in Vorlagen und
  Skripten) bleiben vorerst, wie sie sind. Sie markieren eine Regel als
  ausdrücklich gewünscht und verweisen über das Datum auf das Wiki-Log;
  kürzen ließen sie sich auf „(Vorgabe)“ oder ganz.

## Verlag-Ansicht wie die Fach-Ansicht (2026-12-11) — gebaut

Die Seite eines Verlags hat mit Planungsdatei dieselben Spalten, Farben,
Markierungen und Sortierregeln wie die eines Fachs; das Fach ist dort, was in
der Fach-Ansicht der Jahrgang ist (eine Teilzeile je (Fach, leihbar)). Die
Regeln stehen in `buecherlisten/planung/README.md`, „Die Tabelle der
Verlags-Ansicht“. Vorgaben vom selben Tag: das Menü „Bücherlisten“ heißt Fach,
Verlag, Anträge, Jahrgang; Fach und Jahrgang bekommen Schrift und Markierung;
der Strich vorn folgt den Schriftfarben; die Seite lässt sich nicht bearbeiten.

Hergang gegenüber dem Plan: Der Strich der Fach-Markierung ist nur oben (ein
Fach gehört der Buchreihe, nicht einer Bücherliste), und Fächer, die die Datei
nicht kennt, kommen nur aus IServ oder aus Excel - das Planungsmenü lässt nur
Fächer der Buchreihe zu.

Die Jahrgangs-Ansicht färbt seit 2026-12-14 auf demselben Weg (Wertspalte
Fach, Teilzeile je leihbar; Planungs-README, „Die Tabelle der
Jahrgangs-Ansicht“). Die PDF der Verlage ist seit 2026-12-12 neu (oben,
„Verlags-PDF mit und ohne IServ-Stand“); sie hat Jahreszahlen, aber keine
Markierungen gegen IServ.

## Einheitliche Farbregeln (2026-12-24) — gebaut

Jahrgang und Fach sehen in Fach, Verlag, Jahrgang und Übersicht gleich aus:

- Die Hinterlegung gilt überall der ganzen Buchreihe, über alle Jahrgänge und
  Fächer; wirkt sie erst später, ist sie mit Grau gemischt. Die Unterzeile
  eines Fachs in der Verlags-Ansicht wird nicht mehr für sich hinterlegt.
- Die Schrift der Zeile in der Jahrgangsliste sagt, ob das Buch in die Liste
  kommt oder sie verlässt (bis dahin: nur wenn alle Fächer dieselbe hatten).
- Ein Fach trägt dort nur noch seine eigene Markierung, nicht die der Zeile.
- In der Legende ersetzt das graue Fach „nur in anderen Jahrgängen“ den
  Eintrag „gilt nicht in <Schuljahr>“.

Nachgeschärft am selben Tag: Auch Schrift und Jahreszahlen mischen Grau bei,
was erst später wirkt; durchgestrichen ist nur noch Abgelehntes.

Ergänzt am 2026-12-29: In der Fach-Ansicht trägt die Zeile die Schrift des
Fachs, Rücklagen bleiben auch in der Jahrgangsliste ungefärbt. Ein Fach ist
rot, wenn für jeden seiner Jahrgänge eine Ausmusterung geplant ist; die letzte
entscheidet, ob mit Grau gemischt. Der Hintergrund ist blau, wenn es die
Buchreihe im vorigen Schuljahr noch nicht gab; gab es sie, richtet er sich nach
dem Endstand (am Ende weg: rot) statt nach dem nächsten Ereignis. Jahreszahlen
sind samt Klammern schwarz, abgelehnte grau und durchgestrichen und immer zu
sehen, auch die früherer Schuljahre.

## Fach hinzufügen (2026-12-05) — gebaut

„Fach hinzufügen“ in der Fach-Übersicht legt ein Fach ohne Buchreihe in der
Planungsdatei an (Zeile ohne ISBN und Jahrgang auf `Fächer & Jahrgang`;
`buecherlisten/planung/README.md`, „Ein Fach hinzufügen“). „+ Buch
hinzufügen“ heißt seitdem „Buchreihe hinzufügen“ und ist grün.

Das PDF eines leeren Fachs sagt „Für das Fach … sind im … derzeit keine
Buchreihen vorgesehen.“, mit IServ-Stand „Die IServ-Bücherlisten führen für
das Fach … im … keine Buchreihen.“ **Offen:** Prüfauftrag und
Bestätigungsblock einer leeren Liste haben vorerst den gewohnten Text.

## Zeitstrahl im Menü „Inzwischen geändert" (2026-12-04) — Regel gebaut

Hat jemand anderes einen Eintrag geändert, während sein Buchmenü offen war,
zeigt das Menü „Inzwischen geändert" Einführung und Ausmusterung je strittigem
Jahrgang als Zeitstrahl: links der neue Stand, rechts die Eingabe, in der Mitte
das Ergebnis mit den Schuljahren (`zeitstrahl`, `kette`, `mitZeitstrahl`,
`zeitstrahlBild` in `app/static/buchplanung.js`; Mockups D und E im
Design-Canvas „Unterschiede-Menü Mockup").

**Regel (Niklas, 2026-12-04), je Jahrgang:**

1. Neuer Stand wie `vorher`: die Eingabe gilt.
2. Eingabe wie `vorher`: der neue Stand gilt.
3. Neuer Stand wie Eingabe: passt.
4. Sonst haben beide den Jahrgang geändert, und es wird gewählt. Sind die Punkte
   („ab", „bis", leihbar) gleich und nur Bemerkungen verschieden, werden die
   Bemerkungen verglichen wie Preis und Titel (nur eine Seite geändert: gilt;
   beide verschieden: Tabelle oben). Sonst steht der Jahrgang als Zeitstrahl im
   Menü, vom ersten bis zum letzten Punkt, den nur eine Seite hat; jeder solche
   Punkt hat ein Häkchen (vorgewählt: die Eingabe), seine Bemerkung kommt mit.

Ob die Wahl aufgeht, prüft die Kette: auf jede Einführung eine Ausmusterung
derselben Art oder „ohne Ausmusterung", auf jede Ausmusterung eine Einführung
oder nichts; im selben Schuljahr die Einführung zuerst. Geht sie nicht auf, sagt
das Menü, wo, und „Übernehmen" ist gesperrt.

Damit geht nichts still durch, was beide im selben Jahrgang verschieden geändert
haben (auch: verschoben gegen gelöscht, verschieden verschoben, „bis" gelöscht
gegen geändert). Der Preis: eine Frage auch, wo es zusammenpasste (Sonderfall 1:
dort Einführung verschoben, hier „bis" ergänzt; dort neue Zeile, hier eine
spätere). Vorher (`63ba1a7`, `8ee05d2`) führte eine Kettenregel Punkte mit
`vorher` zusammen und fragte seltener; Niklas wählte die einfachere Regel.

Die Sonderfälle aus Mockup E (Tests in `tests/test_buchplanung_js.py`): 1. und
4. Frage; 2., 3., 5. Frage; 6. Bemerkungen wie oben; 7. nur eine Seite hat „bis"
ergänzt - keine Frage. Mockup E zeigt noch die alte Wahl je Paar (neu oder
deins); die Häkchen je Punkt sehen im Menü genauso aus.

## WebDAV statt Netzlaufwerk (2026-12-03, zweiter Durchgang 2026-12-08) — gebaut, Speicherarchitektur gebaut 2026-12-09

Idee: Das Dashboard liest und schreibt die Mappen direkt über das WebDAV von
IServ, damit vor allem zu Hause kein Netzlaufwerk eingerichtet werden muss.
Ablauf später: Domain angeben, anmelden (dieselbe Anmeldung wie für den
Abruf), im Ordnerbrowser `Files` oder `Groups` und darunter einen Ordner wählen
(nicht `Groups` selbst, dort darf niemand anlegen). Die Unterordner
(`backups/`, Planung, Mehrjahresbände) findet bzw. legt das Programm darunter an.

Gemessen mit [`tools/webdav_probe.py`](../tools/webdav_probe.py) am IServ der
Schule, Ordner `Files`:

- WebDAV ist an, Zwei-Faktor stört nicht. DAV-Klassen `1, 3, extended-mkcol, 2`;
  PUT, MOVE, COPY, LOCK/UNLOCK vorhanden. Eine Anfrage dauert etwa 150–280 ms,
  die Mappen sind 22–27 KB groß - Neuladen bei jeder Anfrage ist unkritisch.
- **Kein ETag**, weder per PROPFIND noch im GET/HEAD-Kopf. Ersatz, der
  funktioniert: `getlastmodified` plus `If-Unmodified-Since` beim PUT (veraltet:
  HTTP 412). Sekundengenau - zwei Schreiber in derselben Sekunde fängt erst der
  LOCK ab.
- Atomar speichern geht als PUT in eine Nachbardatei plus `MOVE` mit
  `Overwrite: T`; Backups per `COPY`. Umlaute kommen als NFC zurück.
- LOCK ist exklusiv und wird durchgesetzt (PUT ohne Token: 423). Das Token muss
  beim MOVE als getaggte If-Liste (`<url> (<token>)`) mitgehen, sonst prüft der
  Server es auch an der Nachbardatei. Lokal (wsgidav) hob der MOVE die eigene
  Sperre auf - am IServ noch nicht gemessen.
- **Excel über ein Windows-WebDAV-Netzlaufwerk geöffnet (2026-12-03):** Excel
  setzt eine WebDAV-Sperre, `lockdiscovery` nennt den IServ-Benutzer als
  Besitzer; LOCK, PUT und MOVE des Skripts bekommen 423.
- **Schulrechner, Excel über das Schullaufwerk (SMB), 2026-12-04:** keine
  WebDAV-Sperre. Einziges Zeichen ist die `~$`-Datei (Name lesbar: der in Office
  eingetragene Name des Rechners, nicht der IServ-Benutzer). LOCK (200), PUT
  (204) und MOVE (204) des Skripts gehen durch, während Excel die Datei offen
  hat - **IServ schützt zwischen SMB und WebDAV nichts.** Nach dem Schließen
  verschwindet die `~$`-Datei, es bleibt nichts liegen.
- **MOVE hebt am IServ die eigene Sperre auf** (wie bei wsgidav): nach dem
  Ersetzen neu sperren oder gar nicht mehr gesperrt annehmen.
- **Mac, Finder mit `https://…/webdav/`, 2026-12-04:** Finder setzt eine
  WebDAV-Sperre, Besitzer `http://www.apple.com/webdav_fs/` (kein Name), aber
  nur zeitweise: beobachtet 13:58:04 bis vor 13:58:53, Excel war bis etwa
  14:00 offen, danach nur noch die `~$`-Datei (2026-12-08 dagegen bis zum
  Schließen). Solange die Sperre steht, 423 für
  das Skript. Die `~$`-Datei ist erst leer, dann steht der Name in **Mac Roman**
  darin (cp1252 las "MŸller"; seit 2026-12-04 liest `app/excel.py` beides).
  ⚠️ **Nach Öffnen, Speichern und Schließen in Excel war die Datei 0 Byte
  groß.** Vermutete Ursache (nicht gemessen): Finder lädt ohne `Content-Length`
  (chunked) hoch, und der Server speichert den Inhalt nicht. Für das Dashboard
  ohne Belang (es schickt die Länge mit), aber: Mappen am Mac **nicht** über ein
  Finder-WebDAV-Laufwerk in Excel bearbeiten.
- **Mac, Finder mit `smb://iserv-trg-oha.de`:** über Hotspot und zu Hause keine
  Verbindung; im Schul-WLAN geht es (2026-12-08, unten).

- **Excel am Schulrechner speichert auch, während das Skript die WebDAV-Sperre
  hält** (`--excel-test`, 2026-12-04). Der Schutz fehlt also in beide
  Richtungen.
- **Ordnerübersicht:** oberste Ebene `Files, Groups, Homepage, Print, Temp,
  Windows`. Unter `Groups` stehen nur die Gruppen, in denen der Benutzer
  Mitglied ist (hier u. a. „Buchausleihe Admins").

**Zweiter, ruhiger Durchgang (2026-12-08).** Vier Wege, je `--nur-lesen` →
`--beobachten` (alle 5 s; öffnen, 30 s, ändern + speichern, 90 s, schließen,
30 s) → `--nur-lesen` → `--excel-test` → `--nur-lesen`, Testkopie
`Files/WebDAV-Test.xlsx`. Beim Schulrechner lief das Skript am Mac (dort kein
Python), Excel am Schulrechner; gemessen wird ohnehin nur der Zustand am Server.
Uhrzeiten von Hand, auf etwa 5 s genau.

| Weg | WebDAV-Sperre durch Excel | `~$`-Datei über WebDAV | Skript-LOCK / PUT / MOVE bei offener Datei | Speichern |
|---|---|---|---|---|
| Schulrechner, Schullaufwerk | keine | ab ~10 s nach Doppelklick, Office-Name lesbar | 200 / 204 / 204; Excel speichert trotz Skript-Sperre ohne Meldung | Datei bleibt da |
| Mac, `smb://` im Schul-WLAN | keine | wie Schulrechner, Name (Mac Roman) lesbar | 200 / 204 / 204; Excel speichert trotz Skript-Sperre ohne Meldung | Datei bleibt da |
| Mac, Finder `https://…/webdav/` | ja (Apple, kein Name), diesmal bis zum Schließen | erst leer, nach ~5 s mit Name | 423 / 423 / 423 | **Datei ~5 s verschwunden** (Finder ersetzt sie) |
| Windows zu Hause, IServ-Netzlaufwerk | ja, Besitzer = IServ-Benutzer | **bleibt leer** (Name nicht lesbar) | 423 / 423 / 423 | Sperre ~5 s weg, `~$` bleibt |

- **`~$` auf allen vier Wegen**: erscheint spätestens ~20 s nach dem Doppelklick
  (mit „Bearbeitung aktivieren"), verschwindet beim Schließen binnen 5–10 s,
  nichts bleibt liegen. Einzige Lücke: Windows-WebDAV beim Aktivieren der
  Bearbeitung (Sperre und `~$` ~5 s weg, Excel war da noch schreibgeschützt).
- **Kein 0-Byte-Fall** mehr: nach jedem Speichern 30 KB, auch über
  Finder-WebDAV. Der Fall vom 2026-12-04 bleibt ein Einzelfall ohne Ursache.
- **Mac Finder-WebDAV ersetzt beim Speichern die Datei**: 13:00:42 „Datei
  verschwunden", 13:00:47 wieder da, mit Sperre. Wer in diesem Fenster liest,
  bekommt 404; wer schreibt, findet keine Sperre.
- **Windows-WebDAV gibt die Sperre beim Speichern kurz frei** (15:39:14 nur
  `~$`, 15:39:20 wieder gesperrt).
- **Mac `smb://` geht im Schul-WLAN** und verhält sich wie der Schulrechner.
  Über Hotspot und zu Hause scheiterte er (2026-12-04): SMB nur im Schulnetz.
- MOVE hebt die eigene Sperre auf (zweimal bestätigt).
- **Falsches Passwort gibt HTTP 403, nicht 401** - und zwar auf alles, auch
  OPTIONS, Antwort nach 2,2 s statt ~0,2 s (ein Lauf mit Tippfehler, Niklas
  sicher). Der nächste Lauf mit richtigem Passwort ging sofort.

Folgerung: Die WebDAV-Sperre zeigt ein Öffnen in Excel nur bei einem
WebDAV-Laufwerk an und hat selbst dort Lücken beim Speichern (Windows: Sperre
kurz weg; Mac: Datei kurz weg); gegen Excel über SMB schützt sie in keiner
Richtung. Verlässlich ist nur die `~$`-Datei - sie lag auf allen Wegen die ganze
Zeit, in der Excel bearbeiten konnte. Das Dashboard muss vor jedem Schreiben
selbst nach ihr sehen (wie heute im Pfadbetrieb), nimmt die WebDAV-Sperre als
zusätzlichen Hinweis und als Schutz gegen ein zweites Dashboard und hält eine
fehlende Mappe zunächst für „gerade wird gespeichert". Restrisiko: Excel öffnet
die Mappe in den Sekunden zwischen Prüfung und MOVE.

Offen:

1. Datenschutz: Die Mappen enthalten nur Buchdaten, keine Schülerdaten; in der
   Planungsdatei stehen Signaturen der bearbeitenden Lehrkräfte. Kurze Nachfrage
   bei der Schule, kein Hindernis.
2. ~~LOCK auf eine fehlende Datei~~ - **gemessen 2026-12-08 19:38** (Phase 2,
   `Files`, aktuelles Prüfskript): IServ antwortet 201 und legt eine leere
   Datei an (0 Byte), wie wsgidav. Ein Lauf um 18:10 hatte die Zeile nicht, er
   lief noch mit einem alten Stand des Skripts; beide bestätigten sonst alles
   oben (kein ETag, If-Unmodified-Since 204/412, MOVE 204, COPY 201, LOCK
   exklusiv, PUT ohne Token 423, Umlaute NFC). Folge in `WebdavDatei`: eine
   fehlende Mappe wird nie gesperrt; verschwindet sie im Fenster zwischen
   Ordnerliste und LOCK (~0,2 s), zeigt das 201, und die selbst angelegte leere
   Datei wird freigegeben und gelöscht, solange sie leer ist.
3. Klein: welches Laufwerk am Schulrechner (`net use` zeigt `\\…\…` für SMB,
   `…@SSL\DavWWWRoot` für WebDAV - die Messung spricht für SMB). Ob IServ nach
   mehreren Fehlversuchen zusätzlich sperrt, ist nicht gemessen.

### Umbauplan (Entwurf 2026-12-04, angepasst 2026-12-08, freigegeben 2026-12-08)

Stand: Schritt 1 ist gebaut (`app/ablage.py`, nur die Pfad-Umsetzung, Verhalten
unverändert). Alle Lese- und Schreibstellen der Bestandsmappe, der
Planungsdatei und der Mehrjahresbände gehen über eine `Datei`
(`gibt_es`, `zustand`, `lade`, `sperren`, `speichere`, `lege_an`, `geoeffnet`,
`geoeffnet_von`, `cache_anker`). Noch auf Pfaden: die Suche nach der Mappe im
Ordner (`settings.mappe_im_ordner`) und die Einrichtung.

Stand 2026-12-08 spät: **auch Schritt 4 ist gebaut und eingeschaltet.** Ablauf
nach Niklas' Vorgabe: beim ersten Start fragt das Fenster nach der IServ-Domain
(gespeichert, über ⚙ änderbar; `config.json` nennt keine mehr), nach der ersten
Anmeldung geht der Ordnerbrowser auf (Ordner unter `Files` und unter
`Groups/<Gruppe>`, `Groups` selbst nicht; „Neuer Ordner…" per MKCOL), über
„Ordner wählen…" oder ⚙ jederzeit änderbar. Das Passwort kommt aus der
Anmeldung im Fenster: `Anmeldung` hält neben dem Abruf-Client die
WebDAV-`Verbindung`, beide fallen gemeinsam weg; jeder Mappenzugriff setzt das
Zeitschloss zurück. Ohne Anmeldung zeigt das Dashboard im IServ-Betrieb keine
Zahlen (401). Der Ordner auf dem Rechner bleibt als „Auf diesem Rechner…"
wählbar; es gilt der zuletzt gewählte. Ein IServ-Ordner darf beim Wählen leer
sein. Einzelheiten in [`architektur.md`](architektur.md#die-mappen-im-iserv-webdav_ordner-und-die-umschaltung).

**Erledigt am 2026-12-09: die Speicherarchitektur** (Entscheidung Niklas). Der
gewählte Ordner ist der Hauptordner und trägt die Kennungsdatei
`sba-dashboard.json`. Darin stehen die Werte, die auf jedem Rechner gleich
gelten: Backupzahl, Sicherheitsbestand, Datei- und Blattnamen, Zuordnungen.
Darunter liegt je Schuljahr ein Ordner `2026-2027` mit Bestand, Planung,
Mehrjahresbänden und `backups/`. Einen Ordner ohne Kennungsdatei nimmt das
Programm erst nach der Frage „Soll er dafür benutzt werden?". Alte Dateien
direkt im Ordner fasst es nicht an, es nennt sie nur. Auf der Platte und im
IServ gleich. Einzelheiten in
[`architektur.md`](architektur.md#der-hauptordner-kennungsdatei-und-jahresordner-2026-12-09).
Nebenbei behoben: im selben Ordner hätte die Planungsdatei (`2026-2027`) als
Bestandsmappe gegolten.

Ebenfalls 2026-12-09: Die Bücherlisten öffnen sich ohne Planungsdatei und
ohne Jahresordner. Beides entsteht erst, wenn die Datei angelegt wird.

**Offen:**
- Die Namen von Bestand und Mehrjahresbänden. Niklas erläutert sie später.
  Die Planungsdatei heißt seit 2026-12-09 `Planungsbücherliste 2026-2027.xlsx`.
- Ob der Weg über ein Netzlaufwerk bleibt.
- Handtest A2b3, A2b3a und A2b3b (`schul-laptop-test.md`). Dabei die Mappe im
  Gruppenordner der Schule in `2026-2027/` verschieben.

**Handtest am echten IServ, 2026-12-09, nur Windows, Zeiten von Hand gestoppt
und nur ungefähr** (Prüfliste A2b2-A2b7 in
[`schul-laptop-test.md`](schul-laptop-test.md); der Mac steht noch aus):
Baum steht nach 2 s (A2b2), Ordner wählen bis zur Liste im Browser 7 s
(A2b3), „Neuer Ordner…" geht (A2b4), eine Zelle speichern 4 s mit
Sicherung in `backups/` (A2b5, wie erwartet), ein Abruf 9 s (A2b7). A2b6
offen: das Konto hat keine Gruppe, in der es nur lesen darf. Abweichung: nach
dem Abruf war keine Zusammenfassung zu sehen - sie stand nur im
Fortschrittsdialog, den der Neulade-Hinweis verdeckte und der zwei Sekunden
später weg war. Behoben: der Server bildet einen Satz („Abruf von 10:42 Uhr:
3 Zellen geändert, 2 Titel nachzubestellen (45 Exemplare).",
`app/refresh.py`, `abrufsatz`), die Seite zeigt ihn samt Warnungen nach dem
Neuladen oben stehen. 4 s für 17 Anfragen sind grob 0,25 s je Anfrage.

**Sparplan WebDAV-Anfragen (2026-12-09, freigegeben und umgesetzt).** Gezählt
gegen wsgidav, wer welche Anfrage stellt. Eine Zelle kostete im IServ-Betrieb
17 Anfragen; die Ordnerliste (PROPFIND Tiefe 1) kam siebenmal, meist
Millisekunden nacheinander. Dazu MKCOL `backups/` bei jedem Speichern und ein
UNLOCK nach dem MOVE, obwohl der MOVE die Sperre schon aufhebt (am IServ
gemessen; wsgidav antwortet darauf mit 409). Umgesetzt:

1. Solange die eigene Sperre gilt, beantworten `gibt_es`/`zustand` die Frage
   aus der Liste, die `_hole_sperre` nach dem LOCK geholt hat.
2. Nach dem Speichern liefert `zustand` den Eintrag aus dem PROPFIND auf die
   neue Fassung.
3. MKCOL `backups/` nur, wenn die frische Ordnerliste ihn nicht zeigt.
4. Kein UNLOCK nach erfolgreichem MOVE. Ließe ein Server die Sperre stehen,
   liefe sie nach 60 s ab; ein anderes Dashboard wartet bis zu 30 s.
5. Eine Ordnerliste je Anfrage an das Dashboard (`webdav.eine_liste_je_aufruf`,
   gesetzt in `app/main.py`). Jede schreibende WebDAV-Anfrage vergisst sie;
   frisch gelistet wird weiter nach dem LOCK, direkt vor dem Schreiben und
   beim Warten auf eine fehlende Mappe. Der erste Blick vor dem LOCK nimmt
   die Liste, mit der die Anfrage eben die Mappe gefunden hat. Der Abruf-Thread
   erbt den Kontext seiner Anfrage und schaltet den Speicher deshalb ab.

Ergebnis (gezählt, IServ-Betrieb): Zelle 17 → 11, Startseite 5 → 2,
`/api/rows` 4 → 2, Schritt im Ordnerbrowser 2 → 1, Abruf 18 → 13. Bei
grob 0,25 s je Anfrage erwartet: Zelle knapp 3 s statt 4 s, ungefähr. Die Tests zählen mit
(`tests/test_iserv_ablage.py`, `tests/test_webdav_ablage.py`). Am IServ noch
nicht gestoppt (A2b5 im nächsten Durchgang). Nicht gemacht: `_kuerze_backups`
seltener aufrufen (-1, aber `backups_behalten` gälte dann nur ungefähr).

Vorbereitet 2026-12-09, ohne Messung am IServ: ein 403 beim Schreiben meldet
jetzt „keine Schreibrechte" statt „Passwort falsch", wenn ein lesendes PROPFIND
mit derselben Anmeldung durchgeht (`KeineSchreibrechte`, HTTP 403). Gezählt:
eine Zelle speichern kostet 17 WebDAV-Anfragen, die Liste 4 (Einzelheiten in
`architektur.md`); die Prüfliste misst jetzt die Sekunden dafür (A2b5, A2b7).

Stand 2026-12-08 abends: Schritte 2, 3 und die Tests aus 5 sind gebaut -
`WebdavDatei` in `app/ablage.py`, der Client in `app/webdav.py` (`requests`).
Noch nicht eingeschaltet: `ablage._datei_fuer` macht weiter aus jedem Pfad eine
`PfadDatei`, bis die Einstellungen (Schritt 4) einen WebDAV-Ordner kennen.
Was beim Bauen dazukam:

- **Versionsstand rückt immer weiter.** `getlastmodified` ist sekundengenau;
  trägt die hochgeladene Nachbardatei dieselbe Sekunde wie die ersetzte
  Fassung, lädt `WebdavDatei` nach einer Sekunde noch einmal hoch. Sonst sähe
  ein zweites Dashboard mit der alten Fassung keinen Unterschied. Kostet nur
  beim zweiten Speichern innerhalb derselben Sekunde Zeit.
- **Fehlende Mappe:** `lade`, `zustand` und `sperren` warten bis zu 10 s (Takt
  1 s); `gibt_es` wartet nur, wenn `~$` daneben liegt - eine Mappe, die es
  wirklich nicht gibt (neue Planungsdatei), soll nicht jedes Mal 10 s kosten.
  `lege_an` schickt `If-None-Match: *` und überschreibt nie.
- **Ein zweites Dashboard** erkennt man am Sperrbesitzer `SBA Dashboard`; auf
  dessen Sperre wird bis zu 30 s gewartet (wie im Pfadbetrieb), sie gilt nicht
  als „in Excel geöffnet". Jede andere WebDAV-Sperre schon.
- **Fehler:** 401/403 → `AnmeldungAbgelehnt` (HTTP 401), Netz weg oder
  unerwarteter Status → `NichtErreichbar` (eine `ExcelFehlt`, HTTP 503).
  Speichern, das scheitert, ist wie im Pfadbetrieb 423 mit „bisherige Fassung
  unverändert"; die Nachbardatei wird gelöscht, die Sperre freigegeben.
- **Cache:** bei WebDAV nur lokal (`SBA_CACHE_DIR/webdav/<Hash der URL>/`), kein
  Sidecar neben der Mappe.
- **Tests:** `tests/webdav_server.py` startet wsgidav auf 127.0.0.1 über
  `tmp_path` (wsgiref, Anfragekörper auf `Content-Length` begrenzt).
  `tests/test_webdav_ablage.py` deckt die Fälle aus Schritt 5 ab; Tests mit der
  Marke `beide_ablagen` laufen zusätzlich über WebDAV (`nur_pfad` nimmt die aus,
  die die Mappe über ihren lokalen Pfad prüfen). Für sie stempelt der Server
  jeden PUT mit einer eigenen, fortlaufenden Sekunde (`fortlaufende_zeit`):
  sonst wartete jedes Speichern in derselben Sekunde eine Sekunde lang auf eine
  neue Änderungszeit, und die Suite brauchte doppelt so lange.

1. **Schicht „Ablage"** (`app/ablage.py`), Umsetzungen Pfad (heutiges
   Verhalten) und WebDAV (`requests`). Darüber läuft alles, was das Dashboard
   liest und schreibt: Mappe, Planungs- und Mehrjahresbände-Datei, Backups,
   Suche nach der Mappe des Jahres, Abruf. openpyxl lädt und speichert dafür im
   Speicher. Die Kommandozeilenwerkzeuge bleiben beim Pfad; Sidecar-Cache und
   Einstellungen liegen bei WebDAV lokal.
2. **Speichern über WebDAV:** Ordnerliste (PROPFIND): Mappe fehlt → nicht
   sperren und nicht schreiben, sondern als „wird gerade gespeichert" kurz
   warten und neu lesen (neu 2026-12-08, Mac-Finder) → LOCK (kurze Laufzeit)
   → Ordnerliste erneut: `~$`/`.~lock` vorhanden → 423 mit Namen; Mappe fehlt
   oder `getlastmodified` nicht wie erwartet → Konflikt → Backup per COPY → PUT
   in eine Nachbardatei mit `Content-Length` → Größe kontrollieren (0 Byte ist
   nie Erfolg) → MOVE mit getaggter If-Liste. Die Sperre gilt nur fürs
   Speichern; MOVE hebt sie auf, bei Fehlern UNLOCK und Nachbardatei löschen.
   **Gebaut 2026-12-08.**
3. **„Geöffnet von …":** Name aus der `~$`-Datei (cp1252 oder Mac Roman); ist
   sie leer (Windows-WebDAV), Besitzer der WebDAV-Sperre (IServ-Benutzer), beim
   Apple-Eintrag „auf einem Mac geöffnet"; ohne beides „von jemandem geöffnet".
   Auch Lesen: Mappe kurz nicht da (404) → einmal nach ~5 s neu versuchen,
   erst dann „Mappe nicht gefunden". HTTP 403 (so meldet IServ ein falsches
   Passwort) wie 401: „Benutzername oder Passwort falsch". **Gebaut
   2026-12-08**; „auf einem Mac" steht als „von jemandem an einem Mac" in der
   Meldung, weil die Oberfläche „geöffnet von …" setzt.
4. **Einstellungen:** Domain, Anmeldung wie beim Abruf, Ordnerbrowser nur mit
   `Files` und `Groups` → Gruppenordner; `Groups` selbst nicht wählbar.
   Unterordner (`backups/` usw.) per MKCOL. **Gebaut 2026-12-08** (siehe oben).
5. **Tests:** `wsgidav` als Fixture in der CI; die API-Tests laufen gegen beide
   Ablagen, dazu `~$` vorhanden, `~$` leer mit Sperre, fremde Änderung,
   Sperre, Mappe kurz verschwunden, 0-Byte-Schutz. **Gebaut 2026-12-08**
   (wsgidav ist Dev-Abhängigkeit, die CI holt sie mit `uv sync --all-groups`).
6. **Commits:** Ablage + Pfad-Umsetzung ohne Verhaltensänderung → WebDAV mit
   Tests → Einstellungen und Ordnerbrowser → Doku.

## Die Buchplanung (2026-09-19) — gebaut

Neu sind das Paket `buecherlisten/planung/`, die fünf Routen unter `/api/buchplanung`
und die Bedienelemente in den Bücherlisten-Seiten: in der Fach-Ansicht die Freigabe
durch die Fachkonferenzleitung sowie je Buch ein Aufklapper für Einführung,
Ausmusterung und Rücklage. Gespeichert wird in einer Exceldatei je Schuljahr
neben der Bestandsmappe. Was dabei entschieden wurde, steht in
[`architektur.md`](architektur.md#die-buchplanung-listen-freigeben-einführung-und-ausmusterung),
die Regeln in [`../buecherlisten/planung/README.md`](../buecherlisten/planung/README.md).

Damit sind zwei Platzhalter erledigt: die **Status-Spalte** der Bücherlisten
zeigt jetzt die Freigabe (nur beim Fach), und **„nicht bestätigte"** im
Druckmenü hakt die Fächer ohne Freigabe an. Offen bleibt daneben nur noch
**„veränderte"** — dafür fehlt weiterhin die Festlegung, was als Änderung zählt.

**Geändert am 2026-11-06:** Das Druckmenü der Fächer folgt einer neuen Vorgabe
(Stand, Fächer, Reihenfolge, Bestätigung, Rückgabe, Gesendet, Anträge,
Doppelseitig). „nicht bestätigte" und „veränderte" sind darin durch **„nicht
versendete"** ersetzt, das wie „Gesendet" („Fach auf Warten auf Rücklauf
setzen") bis zum 2026-12-02 gesperrt war; seitdem gibt es den Stand (unten).
Die Antrags-Häkchen werden schon mitgeschickt; „Antragsinformationen“ wirkt
seit 2026-11-10 (unten), Bearbeitungsdatum, Bearbeitender und Begründung seit
2026-11-12: Jede Buchreihe trägt dann in ihrer Zeile, unter den Zellen und
über alle Spalten, je genehmigtem oder abgelehntem Antrag (Ausmusterung ab
nach dem Vorjahr, Einführung ab diesem Schuljahr) eine Anmerkung „Jahrgang
<Jahrgang> <Einführung/Ausmusterung> <ESJ/ASJ> <genehmigt/abgelehnt> am <Datum> durch
<Signatur> Begründung: <Text>“, bündig untereinander, nur mit dem
Angehakten (``app/planungsdruck.py``).

**Geändert am 2026-12-11: das Häkchen „Jahreszahlen“ ist weg** (Vorgabe
Niklas). Das Fach-PDF ohne IServ-Stand nutzt immer die ganze Tabelle: alles,
was im Vorjahr leihbar war, was es in diesem oder einem späteren Schuljahr
gibt, geben soll (offen) oder geben sollte (abgelehnt). Jahreszahlen stehen
bei offenen und abgelehnten Anträgen ab der Ausmusterung nach dem Vorjahr und
der Einführung zu diesem Schuljahr, bei genehmigten erst ab der Ausmusterung
nach diesem und der Einführung zum nächsten Schuljahr; das war schon die
Regel mit Häkchen. Genehmigt nach dem Vorjahr ausgemusterte leihbare
Buchreihen bleiben in der dritten Tabelle (wegen der Rücklagen; selbst
anzuschaffende fehlen dort). Unter „Anträge:“ stehen nur noch
Bearbeitungsdatum, Bearbeitender und Begründung. Dabei behoben: eine
abgelehnte Ausmusterung von vor dem Vorjahr ließ das Buch aus der Liste
fallen; sie gilt jetzt wie jede abgelehnte nie.

**Geändert am 2026-12-11: „Anträge:“ heißt „Antragsinformationen:“** (Vorgabe
Niklas), nur die Beschriftung im Druckmenü der Fächer; die Häkchen darunter
bleiben.

**Geändert am 2026-12-11: aus „Gesendet“ wird „Status“** (Vorgabe Niklas).
Das Feld heißt „Status: Auf Rücklauf(-datum) setzen“ und lässt sich nur mit
„Genehmigungsaufforderung“ anhaken; der Server schreibt `gesendet` auch nur
zusammen mit `bestaetigung`. Ohne Abgabedatum wartet das Fach wie bisher ohne
Datum.

**Erledigt am 2026-12-02: „Gesendet" und der Stand „Warten auf Rücklauf".**
„Gesendet" im Druckmenü der Fächer (nur ohne IServ-Stand) setzt die gedruckten
Fächer nach dem Erzeugen des PDFs auf „Warten auf Rücklauf“; „nicht
versendete" sind die Fächer im Stand „offen". Gespeichert wie eine Bestätigung,
in denselben zwei Spalten (Regeln in `buecherlisten/planung/README.md`). Das
Feld „Rückgabe bis" ist ein Datumsfeld.

**Erledigt am 2026-11-10: „IServ-Stand benutzen" im PDF der Fächer.** Die
Fächer kommen aus den IServ-Bücherlisten, ohne die Korrekturen der Buchplanung
und ohne Bestätigung. Vor den Tabellen steht statt der Einleitung „Folgende
Buchreihen führt die IServ-Bücherliste / führen die IServ-Bücherlisten für das Fach <Fach>
im <Schuljahr>." - Einzahl nur, wenn das Schuljahr genau eine Bücherliste hat.
In der Fußzeile steht links unten „IServ-Bücherlisten" (nach derselben Regel
„IServ-Bücherliste"), „Erstellt: <Datum>" eine Zeile darüber. Ohne IServ-Stand
steht an derselben Stelle „Planungsbücherliste" (immer Einzahl) - das PDF zeigt
dann den Stand der Buchplanung. Das gilt für jedes Bücherlisten-PDF (Fach,
Verlag, Jahrgang, mit und ohne Bestätigung): „Erstellt: <Datum>" steht immer
eine Zeile über der Quelle. Offen: „IServ-Stand benutzen" auch für den
Jahrgang (für den Verlag gebaut am 2026-12-12). Ohne Bücherlisten in IServ ist das Häkchen gesperrt
(„Bücherlisten noch nicht angelegt"). Für jeden Seriendruck, mit und ohne
IServ-Stand, gilt: jedes Fach, jeder Verlag und jeder Jahrgang zählt seine
Seiten selbst und nennt sich in der Fußzeile.

**Sternchen (2026-11-10, nur mit IServ-Stand):** Eine Buchreihe, die IServ
mehreren Fächern zuordnet und die in mehreren Jahrgängen steht, bekommt hinter
den Jahrgängen ein „*". Jede weitere Kombination der anderen Fächer einen Stern
mehr, gezählt je Fach über beide Tabellen. Direkt unter der Tabelle steht je
Stern eine kleine Zeile ohne Trennlinie: „* auch für Chemie, Physik". Nur wenn
es Sternchen gibt, folgt auf den ersten Satz ein zweiter Absatz: „Da IServ
Fächer und Jahrgänge nicht zusammen Buchreihen zuordnet, … Betroffene Buchreihen
sind mit einem * markiert. Unter der Tabelle sind die jeweils anderen Fächer
aufgeführt."

**Erledigt am 2026-11-10: das Fach-PDF ohne IServ-Stand kommt aus der
Planungsdatei** (`app/planungsdruck.py`). IServ liefert dann nur Schuljahr und
Schulanschrift; ohne Datei lässt sich das Druckmenü der Fächer nicht öffnen
(Verlag und Jahrgang drucken weiter IServ mit den Korrekturen der Datei). Die
Fächerauswahl zeigt mit IServ-Stand die Fächer aus IServ, ohne die der Datei
(mit Anträgen, also auch nur beantragte), und genau diese hat die PDF: ein
Fach ohne Genehmigtes bekommt ohne Antragsinformationen leere Tabellen, eines
nur in der anderen Quelle keine Liste. **Seit 2026-12-11 gibt es nur noch die
Fassung mit Jahreszahlen** (unten, „Geändert am 2026-12-11“); die beiden
Punkte beschreiben den Stand davor.
- *Ohne „Antragsinformationen“:* nur, was genehmigt ist und dieses Schuljahr
  gilt (der entschiedene Stand der Fach-Ansicht); keine Jahreszahlen, also
  auch keine genehmigten späteren Änderungen.
- *Mit „Antragsinformationen“:* dieselben Einträge wie die Fach-Ansicht, hinter
  dem Jahrgang der Zusatz mit Jahreszahlen („7 (ab 2027/2028)"). Offen ist die
  Jahreszahl samt Präfix grau, abgelehnt durchgestrichen; einen Jahrgang nur
  wegen offener (abgelehnter) Einführungen ganz; gilt das für jeden Jahrgang
  der Zeile - neues Buch beantragt bzw. abgelehnt -, die ganze Zeile. Eine
  genehmigte Ausmusterung nach dem Vorjahr fehlt. Die Spalte „Jahrgang“ bricht
  dann um, wenn es Zeilen spart, nur an Leerzeichen und nie zwischen Jahrgang
  und erster Jahreszahl oder zwischen Präfix und Jahreszahl. Ein Jahrgang mit
  Jahreszusatz steht allein in seiner Zeile bzw. seinen Zeilen („5, 6," /
  „7 (ab 2027/2028)," / „8"); bricht sein Zusatz um, läuft er bündig unter
  „ab“/„bis“/„von“ weiter (hängender Einzug). Die Texte des PDFs sind
  unverändert.
- *Ausgemusterte:* eine dritte Tabelle „Leihbare nach vorigem Schuljahr
  ausgemusterte Buchreihen“ (nur, wenn es welche gibt; Spalten wie die
  leihbaren) mit den Buchreihen, die im Fach in jedem Jahrgang, in dem sie im
  Vorjahr leihbar waren, nach dem Vorjahr genehmigt ausgemustert werden.
  Jahrgänge ohne Zusatz, mit und ohne Antragsinformationen gleich. Wird die
  Buchreihe im Fach ab diesem Schuljahr wieder leihbar eingeführt (nicht
  abgelehnt), fehlt sie hier. Ist sie in anderen Fächern für dieses Schuljahr
  oder ein späteres genehmigt leihbar, trägt sie ein Sternchen (je Kombination
  ein Stern mehr); unter der Tabelle steht „* weiterhin leihbar in Physik: 7,
  8“, je weiteres Fach eine Zeile, Fächer und Jahrgänge bündig untereinander.
  Die Jahrgänge tragen den Zusatz aus Genehmigtem („9 (ab 2027/2028)“); ein
  Jahrgang mit Zusatz steht allein in seinen Zeilen, bricht er um, läuft er
  bündig unter „ab“/„bis“/„von“ weiter, der nächste Jahrgang wieder am Anfang
  der Spalte.
- *Rücklagen:* hat in einer Tabelle leihbarer Buchreihen (auch der dritten)
  mindestens eine eine Rücklage des Fachs (Anzahl), steht dort als letzte
  Spalte „Rücklagen“ (eng: „Rückl.“), mit und ohne Antragsinformationen.

**Erledigt am 2026-11-10: „Klasse“ heißt in den PDFs „Jahrgang“** (eng:
„Jg.“) - in Fach- und Verlagslisten, mit und ohne IServ-Stand. Die
Überschriften heißen „Leihbare Buchreihen“ und „Selbst anzuschaffende
Buchreihen“, die Leertexte entsprechend („Keine leihbaren Buchreihen …“).

**Erledigt am 2026-12-04: „Schuljahr noch nicht angelegt"** (Vorgabe vom
2026-11-10). Das Druckmenü gilt für das ausgewählte Schuljahr. Ist es in IServ
noch nicht angelegt, ist „IServ-Stand benutzen" gesperrt, mit „(Schuljahr noch
nicht angelegt)" dahinter; der Jahrgang lässt sich dann nicht drucken, der
Verlag (seit 2026-12-12) nur aus der Planungsdatei.

**Erledigt am 2026-12-04: Schuljahr-Reiter und drei Wege, die Planungsdatei
anzulegen.** Rechts neben „Bestand“ öffnet der Reiter „Schuljahr“ sofort das
Menü „Schuljahr wechseln“ wie in IServ, mit dem nächsten Schuljahr obenauf
(„noch nicht in IServ“); die Wahl gilt bis zum nächsten Start und vorerst nur
für die Bücherlisten. Ohne Datei bietet „Planungsdatei anlegen“ die Kopie der
Vorjahresdatei oder die Bücherlisten dieses bzw. des vorigen Schuljahrs aus
IServ, mit Rückblick, seit wann jedes Buch im Jahrgang steht, und der Frage
nach Fach je Jahrgang (Planungs-README, „Die Datei anlegen“). Ersetzt den Knopf
„Aus IServ aktualisieren“.

**Offen: das Schuljahr auch für Bestand und Mehrjahresbände** (Vorgabe vom
2026-12-04: „später für alles“). Bis dahin arbeiten beide mit dem laufenden
IServ-Schuljahr.

**Offen: die Fach-Aliase.** Dasselbe Thema wie bei den Mehrjahresbänden, aber
unkritischer: die Buchplanung übernimmt die IServ-Fachnamen unverändert, ein
Abgleich mit anderen Schreibweisen findet nicht statt.

**Entfernt am 2026-09-24: die Preisprüfung.** Preise werden nicht mehr
bestätigt - weder in der Verlags-Ansicht noch in der Mappe (Spalten „geprüfter
Preis", „Kürzel" und „Datum" auf `Buchreihen` entfallen; „Bemerkung" bleibt).
Der Preis gilt, wie er in IServ steht.

**Neu am 2026-09-24: die Buchreihe im Planungsmenü.** Titel, Verlag,
Neupreis und Leihgebühr lassen sich im Menü eines Buchs korrigieren; die ISBN
steht dort nur zum Lesen (grau hinterlegt). Die Korrektur steht auf
`Buchreihen` und gilt in allen Bücherlisten und im PDF. IServ selbst bleibt
unverändert. Seit 2026-09-25 steht der IServ-Wert nicht mehr als Kommentar an
der Zelle; die Abweichung zeigt der Live-Vergleich auf den Seiten.

**Teils erledigt am 2026-12-04: Korrekturen ins nächste Schuljahr mitnehmen.**
Als Kopie der Vorjahresdatei angelegt, bringt die neue Datei Titel, Verlag,
Preise und leihbar des Vorjahrs mit. Aus IServ angelegt, gelten weiter die
Werte aus IServ. Offen: das Kommandozeilen-Skript
`buecherlisten/generate_booklists.py` kennt die Korrekturen nicht.

**Erledigt am 2026-12-04: eine Datei je Schuljahr, ausgewähltes Schuljahr**
(Entscheidung 2026-11-05). Die Fach-Ansicht rechnet gegen das Schuljahr des
Reiters „Schuljahr“. Beim Anlegen als Kopie entscheidet ein Häkchen, ob
**abgelehnte Anträge mitgenommen** werden; ohne sie steht eine längst
vergangene abgelehnte Einführung nicht mehr in jedem späteren Schuljahr grau
da. Die alte Zeile eines Buchs, das in einem Fach und Jahrgang ausgemustert
wurde (etwa Mathe 9) und anderswo weiterläuft (Mathe 10, Physik 9 und 10),
bleibt in jedem Fall: IServ ordnet Fächern nur Buchreihen zu, nicht
Jahrgängen, und ohne diese Erinnerung stünde das Buch wieder auf der
Mathe-Liste.

**Offen: zusammengehörige Anträge mit ablehnen** (Entscheidung 2026-11-05).
Wird eine Einführung abgelehnt, ist ihre Ausmusterung gegenstandslos; wird
eine Ausmusterung abgelehnt, die Wiedereinführung danach (bzw. beim Wechsel
alles an der anderen Teilzeile). Die Änderungsliste soll diese Anträge dann
mit ablehnen. Bis dahin färbt die Fach-Ansicht auch Unlogisches: es fällt
nur der abgelehnte Antrag selbst weg (Planungs-README, „Unlogisches darf
gefärbt werden“).

**Festgelegt am 2026-10-30: Grundlage der Farben je Ansicht.** In der
Fach-Ansicht färben Einführung und Ausmusterung nach der Planung (Einführungs-
und Ausmusterungsjahr), nicht nach dem Vergleich mit IServ. In der **Verlags-
und Jahrgangsansicht** bleibt der Vergleich mit IServ - wie genau, wird
festgelegt, wenn diese Ansichten an der Reihe sind.

## Der Reiter „Mehrjahresbände" (2026-09-19) — gebaut, zwei Punkte offen

Neu sind das Paket `mehrjahresbaende/`, der gleichnamige Reiter zwischen
„Bücherlisten" (so heißt der erste Reiter jetzt) und „Bestand" sowie die vier
Routen darunter. Was dabei entschieden wurde, steht in
[`architektur.md`](architektur.md#die-mehrjahresbände-übersicht), die Regeln
selbst in [`../mehrjahresbaende/README.md`](../mehrjahresbaende/README.md).

**Offen 1: die Fach-Aliase nach dem ersten echten Lauf.** IServ-Fachnamen und
Spaltennamen der Datei müssen zusammenpassen; wo sie es nicht tun (die
vorhandene Datei hat z. B. eine Spalte „Religion (ev./kath.)"), braucht es einen
Eintrag in `mehrjahresbaende_fach_aliase` (`config.json`). Welche das sind,
zeigt erst ein Lauf gegen die echten Bücherlisten: ein nicht zuordenbares Fach
bekommt eine eigene, neue Spalte, und die fällt in der Tabelle sofort auf.

**Offen 2: das Bedien-Design der Seite.** Die Matrix mit einem Auswahlfeld je
Zelle ist ein erster Vorschlag, kein festgelegter Entwurf. Ändern lässt sich
daran alles, ohne die Domäne anzufassen — `mehrjahresbaende/core/` weiß nichts
von HTML.

## sba-bestand ist hier aufgegangen (2026-09-18) — erledigt, mit einem Nachfolgepunkt

`bestand/` und `buecherlisten/` waren ein eigenes Repo, `sba-bestand`, das hier
als editierbare Pfad-Abhängigkeit hing. Das kostete für zwei Pakete mit genau
einem Leser: drei Repos, zwei mypy-Läufe, zwei Testsuiten, je einen
Checkout-Schritt pro CI-Job, einen zweiten robocopy-Spiegel samt pip-Install in
`START.bat` und ein Geschwister-Layout, das jeder Klon kennen musste.
Übernommen wurde alles, samt Historie (`git subtree`) und samt der beiden CLIs.
Begründung und Herkunft: [`bibliothek.md`](bibliothek.md),
[`verteilung.md`](verteilung.md#das-eingefrorene-repo-sba-bestand).

Zwei Dinge sind dabei aufgefallen und stehen bewusst offen:

**Nachfolgepunkt 1: `sba-launcher` hängt am eingefrorenen GitHub-Repo.** Er
klont `niklas-mlrr/sba-bestand` und startet daraus
`bestand/update_bestand_auto.py`. Das Repo bleibt deshalb online, ist aber ein
Stand von heute: eine Korrektur in `bestand/core/`, die auch den Bestands-Abruf
des Launchers betrifft, muss bis auf Weiteres **in beiden** Repos landen. Der
Weg heraus ist eine Änderung in `sba-launcher` (Klon-URL, Venv-Pfad, Skriptpfad
in `core/bestand.py`) und gehört in dessen Repo, nicht hierher.

**Nachfolgepunkt 2: `app/buecherlisten.py` baut `collect_entries` nach.** Das
war richtig, solange `buecherlisten/` nicht im venv lag — dieser Grund ist jetzt
weg, und `app/api/buecherliste.py` importiert das Paket ohnehin schon. Die
Doppelung aufzulösen ist aber eine Verhaltensänderung an zwei Seiten (HTML und
PDF) und keine Nebenwirkung eines Ordnerumzugs; sie braucht einen eigenen
Durchgang mit eigenen Tests.

## Das Programmfenster (2026-09-10) — erledigt, mit einem Nachfolgepunkt

Anlass war eine einzige Beobachtung: wer den Browser-Tab versehentlich schließt,
hat keinen bedienbaren Weg mehr, den Server zu beenden. Das Programm hat seither
ein eigenes Fenster (tkinter, Standardbibliothek) mit Anmeldung, „Seite öffnen",
„Beenden" und den Einstellungen hinterm Zahnrad. Was sich dabei sonst geändert
hat, steht in [`architektur.md`](architektur.md#das-programmfenster-warum-der-server-in-den-nebenthread-wanderte):

- Die **IServ-Anmeldung** passiert nur noch im Fenster, einmal statt bei jedem
  Abruf. Sie verfällt nach 30 Minuten ohne Abruf; gespeichert wird nichts.
  `POST /api/refresh` nimmt keinen Körper mehr.
- **Server und Ordner der Mappe** sind im Fenster einstellbar und überleben den
  Neustart. Eingestellt wird der **Ordner**, nicht die Datei — der Dateiname
  trägt die Jahreszahl und wechselt mit dem Schuljahr.
- Die **Einrichtungsseite im Browser** ist damit nur noch ein Hinweis; sie hatte
  als einziges Eingabefeld einen von Hand getippten UNC-Pfad, die
  fehleranfälligste Stelle der ganzen Ersteinrichtung.
- Der **Server läuft im Nebenthread**, weil Tk den Hauptthread braucht.

**Nachfolgepunkt: die Konsole verstecken — erledigt 2026-12-11.** `START.bat`
richtet sichtbar ein und übergibt dann mit `start ""` an `pythonw.exe`; das
schwarze Fenster schließt sich gleich danach. `app/start.py` leitet ohne Konsole
alles nach `%LOCALAPPDATA%\sba-dashboard\start.log` und öffnet bei einem
gescheiterten Start (Code außer 0 und 75, Ausnahme, kein tkinter) ein Terminal
mit diesem Protokoll. Ein toter Serverthread zählt seither als Fehler (vorher
Code 0). Der Update-Helfer wartet nur noch auf die Python-Prozesse, nicht mehr
auf ein `cmd.exe`. Ein kurzes Aufblitzen bleibt: eine .bat öffnet beim
Doppelklick immer ein Fenster. Die Überlegungen von damals:

Das schwarze Fenster hat seinen
Zweck verloren — alles, was darin stand, steht jetzt im Programmfenster, und der
Satz „dieses Fenster nicht schließen" war schon immer eine Zumutung. Der Weg
dorthin ist `pythonw.exe` statt `python.exe` in `START.bat` (plus eine
`.pyw`-Endung, wo eine gebraucht wird). Was dabei zu bedenken ist, und warum es
nicht einfach eine Zeile ist:

- `pythonw` hat **kein stdout/stderr**. Jedes `print` aus `app/start.py` und
  jeder Traceback gehen ins Leere; ein Start, der an der Konfiguration scheitert,
  endet dann ohne eine einzige Spur. Vorher braucht es also einen Ort für diese
  Meldungen — eine Logdatei im Benutzerprofil und/oder ein Fehlerfenster vor dem
  Start des Servers.
- Die Einrichtung in `START.bat` (pip, robocopy) **muss** sichtbar bleiben: beim
  ersten Start dauert sie Minuten. Verstecken lässt sich nur der letzte Schritt.
- `tools/diagnose.py` und der Handtest leben von der Konsolenausgabe; sie müssen
  weiter an sie herankommen (`--kein-fenster` plus `python.exe` bleibt der Weg).


## Sieben Punkte aus dem ersten Blick auf die Oberfläche (2026-09-05)

Niklas hat die laufende Fassung zum ersten Mal angesehen und sieben Dinge
notiert. Alle sind erledigt; zwei davon waren keine Geschmacksfragen, sondern
Fehler.

**Der eine, der niemandem aufgefallen war:** der Abruf **leerte** die
Bestellt-Zelle, wenn die ISBN im Blatt `bestellt` nicht vorkam. Genau die
Spalte, die man von Hand pflegt, verlor also bei jedem Lauf ihre Einträge. Ein
fehlender Eintrag im Blatt heißt „unbekannt", nicht „nichts bestellt" — die
Zelle bleibt jetzt stehen, und ihr Wert geht weiter in die Bedarfsrechnung ein
(`sba-bestand`, `apply_snapshot`).

**Der andere:** der Warntext im Abruf-Dialog behauptete, Bestand und Bestellt
kämen beide aus IServ. Bestellt kommt aus dem Blatt `bestellt` derselben Mappe.
Der Satz nennt jetzt beides getrennt.

Der Rest waren Sichtbarkeitsfragen — und die sind es nicht nur oberflächlich:

- **Bestand ist nicht mehr bearbeitbar** (Oberfläche *und* `SCHREIBBARE_SPALTEN`).
  Es kommt aus IServ; ein Eingabefeld war eine Zusage, die der nächste Abruf
  gebrochen hat. Damit ist Bestellt die einzige Eingabespalte — und die einzige,
  in der eine Eingabe seit heute wirklich Bestand hat.
- **Bestellt sieht jetzt wie ein Eingabefeld aus.** Vorher zeigte es seinen
  Rahmen erst beim Überfahren mit der Maus; wer nicht zufällig darüberfuhr,
  erfuhr nie, dass hier etwas einzutragen ist.
- **Der Abruf-Knopf steht in der Kopfzeile** statt zwischen Suchfeld und
  Zeilenzähler, heißt „Aktuelle Daten aus IServ abrufen" und trägt die
  Haupt-Auszeichnung. „zu bestellen" ist eine rote Plakette mit Zeilenmarke, und
  die Gesamtsumme steht als eigene Auszeichnung neben dem Zähler.
- **Spinner überall dort, wo gewartet wird:** in der Anmeldung bei IServ (die
  synchron in der Anfrage läuft und bis dahin ohne jede Rückmeldung war), im
  Fortschritt, im Zellfeld während des Speicherns über das Netzlaufwerk, und als
  Schicht über der Seite, wenn sie von selbst neu lädt.
- **Geänderte Zellen leuchten zehn Sekunden.** Der Browser verliert sein
  „vorher" beim Neuladen, der Server nicht: `zusammenfassung.geaenderte_refs`
  führt die Zellbezüge, die Vorlage trägt `data-refs` an jeder Zahlenzelle. Nur
  wirklich geänderte Werte zählen — sonst leuchtete nach dem zweiten Abruf die
  ganze Tabelle und sagte damit nichts.
- **Die Arbeitskopie liegt sichtbar im Projektordner** statt in `.local/`.

**Nebenbefund, mitgenommen:** wer die Seite während eines laufenden Abrufs neu
lud (oder ein zweites Fenster öffnete), sah gar keine Rückmeldung — obwohl das
Dashboard ausdrücklich für mehrere Fenster gedacht ist. Der Fortschritt wird beim
Laden jetzt nachgeholt (`standNachladen` in `app.js`).

Geprüft ist das mit der Testsuite, dazu einmal mit `jsdom` gegen die echt
gerenderte Seite (Hervorhebung, `sessionStorage`-Sperre gegen doppeltes
Aufleuchten, Spinner-Zustände, Fortschritt bis zum Neuladen). Das ist bewusst
keine eingecheckte JS-Testumgebung — die bleibt, wie in
[`architektur.md`](architektur.md) begründet, außen vor; `tests/test_oberflaeche.py`
hält weiterhin den Vertrag zwischen Skript und Vorlage. Wie es **aussieht**,
kann hier niemand beurteilen: kein Browser, kein Bildschirm.

## Der Windows-Job hat sofort einen echten Fehler gefunden

Genau dafür war er da. `os.replace` — der letzte Schritt jedes atomaren
Schreibvorgangs — scheitert unter Windows mit `PermissionError` (`WinError 5`),
solange **irgendein** Handle auf die Zieldatei offen ist. Unter POSIX gelingt
dasselbe `rename` klaglos, deshalb konnte das lokal nie auffallen.

Betroffen war der Sidecar-Cache: vier lesende Threads gegen 60 Schreibvorgänge,
und **beide** Speicherorte fielen mit `WinError 5` aus. Das ist kein
Testartefakt — das Dashboard ist ausdrücklich für mehrere gleichzeitige Fenster
gedacht (Prüfliste, Abschnitt G), der Sidecar liegt auf dem Gruppenlaufwerk,
und ein Abruf schreibt ihn genau dann, wenn ein anderes Fenster ihn beim
Seitenaufbau liest. Auf dem Schul-Laptop hätte das gelegentlich die Meldung
„Titel und ISBN konnten diesmal nicht zwischengespeichert werden" erzeugt,
ohne dass etwas kaputt gewesen wäre.

Behoben durch kurzes Wiederholen (`_ersetze_mit_wiederholung`, sieben Versuche
über gut eine halbe Sekunde): ein Leser hält die Datei nur für die Dauer eines
`read()`. Hört der Fehler nicht auf, ist es kein Leser mehr, und der Rückfall
auf den lokalen Ordner greift wie zuvor. Zwei neue Tests stellen den
Windows-Fehler unter POSIX nach, damit beides prüfbar bleibt.

**Dieselbe Ursache traf auch die Leseseite.** Mit der Wiederholung beim
Schreiben war `WinError 5` weg, der nächste Lauf scheiterte im selben Test
aber an einem *leeren* Cache: während `os.replace` läuft, beantwortet Windows
ein `open()` mit einer Zugriffsverletzung, und `_datei_lesen` machte daraus
unter seinem gemeinsamen `except OSError` stillschweigend „kein Cache
vorhanden". Ein Seitenaufbau, der zufällig in einen Abruf fällt, hätte Titel
und ISBN leer gezeigt. Die Leseseite wiederholt jetzt mit denselben Werten.

**Und dieselbe Ursache steckte in der Arbeitsmappe selbst** (`sba-bestand`,
`atomic_save_workbook`) — dort ungefunden, weil die CI nur den Cache
provoziert. Erreichbar ist sie mit Absicht: der Lesepfad (`GET /` und
`/api/rows`) lädt die Mappe **ohne** Sperre, damit ein Leser nie auf einen
Schreiber warten muss; nur der Schreibpfad nimmt `arbeitsmappe_sperren`. Zwei
Fenster — Abschnitt G der Prüfliste — überlappen sich also genau so. Die Folge
wäre nicht nur ein verlorener Schreibvorgang, sondern eine falsche Erklärung:
`app/excel.py` übersetzt jeden `PermissionError` in „Die Datei ist gerade in
Excel geöffnet", und die Lehrkraft hätte Excel geschlossen und dieselbe
Meldung wieder bekommen. Der bestehende Test
`test_lesen_waehrend_des_schreibens_…` trifft den Fall nicht, weil er den Save
*vor* dem Ersetzen anhält.

**Zweiter Befund aus demselben Fehlschlag:** Pytest war auf Windows nach zwei
Minuten fertig, der Prozess lief danach aber weitere zehn Minuten, bis die CI
ihn abbrach. Ursache war der fehlgeschlagene Test selbst — er setzte sein
Stopp-Signal erst *nach* der Schleife, in der die Ausnahme flog, sodass vier
Leser-Threads endlos weiterliefen und der Interpreter beim Beenden auf sie
wartete. Jetzt stehen sie in einem `finally` und sind Daemon-Threads: ein
Fehlschlag kann den Lauf nicht mehr aufhängen. Das ist auch der Grund, warum
`--timeout` je Test hier nicht half — die Tests waren längst durch.

## Die CI ist gelaufen — was sie bestätigt hat

Der erste Lauf hat die Annahme abgeräumt, die beim Einrichten offen blieb: das
Standard-`GITHUB_TOKEN` checkt die beiden öffentlichen Geschwister-Repos ohne
zusätzliches Secret in den Workspace aus, `astral-sh/setup-uv@v10.0.1` greift,
und der Abgleich von `requirements.txt` gegen `uv export` läuft in neun
Sekunden durch. Linux 3.10 und 3.11 sind grün.

Zwei Dinge, die dabei aufgefallen sind und behoben wurden:

- Es gab **keine Zeitgrenze**, weder je Job noch je Test. Ein Lauf, der nicht
  von selbst endet, hätte die GitHub-Vorgabe von 360 Minuten ausgeschöpft.
  Jetzt: `timeout-minutes: 30` je Job und `pytest-timeout` mit
  `--timeout-method=thread`, das im Ernstfall den Stack jedes Threads ausgibt
  statt schweigend weiterzulaufen.
- Die Suite brauchte **74 Sekunden** statt der angenommenen zehn. Der
  Nachmessung nach war das keine langsame Datei-Ein- und -Ausgabe, sondern ein
  Fehler in `bestand.core.grid`, der auch das Dashboard selbst betraf — siehe
  den nächsten Abschnitt. Nach der Behebung: 9,6 Sekunden.

## Nebenbefund aus der CI: `parse_grid` war 92x zu langsam

Die auffällige Laufzeit der Testsuite hatte eine Ursache, die den Schul-Laptop
unmittelbar betrifft. `bestand.core.grid` fragte für jede Zelle über
`"K3" in merged` ab, ob sie in einem Zellenverbund liegt. Openpyxl baut dabei
jedes Mal ein neues `CellRange` samt Prüfung seiner vier Deskriptoren — am
echten Blatt (142 Zellenverbünde) **1496 µs je Abfrage**. `parse_grid` stellt
rund 250.000 solcher Abfragen und brauchte damit **gut drei Sekunden**.

Das Dashboard ruft `parse_grid` bei **jedem** Seitenaufruf und **jeder**
Zellenänderung auf. Die drei Sekunden lagen also auf jedem Klick, zusätzlich
zur Wartezeit über das Netzlaufwerk.

Behoben in `sba-bestand` durch einen reinen Ganzzahlvergleich der vier Grenzen
(`merge_deckt_ab`) — inhaltlich dieselbe Prüfung, die `CellRange.__contains__`
am Ende auch macht, nur ohne Objektbau: 7,5 µs statt 1496 µs.
`parse_grid` fällt damit von **3,09 s auf 0,034 s** (Faktor 92), das Raster
ist unverändert (72 Zeilen, 16 Sperrflächen), und alle 43 Tests von
`sba-bestand` bleiben grün.

Beim Testlauf auf dem Schul-Laptop ist das die Erklärung, falls jemand die
Oberfläche von früher als zäh in Erinnerung hat. Nicht mituntersucht:
`sba-launcher/core/catalog.py` hat eigene Kopien derselben Hilfsfunktionen mit
demselben Muster (`cell_ref in merged`, Zeilen 70 und 79).

**Wird nicht mehr nachgezogen** (Entscheidung Niklas, 2026-09-05): `sba-launcher`
wird voraussichtlich nicht weiterentwickelt und nicht mehr benutzt. Die Notiz
bleibt als Fundstelle stehen, falls das Repo doch wiederbelebt wird — dann wäre
vor dem Handgriff erst zu messen, ob es dort überhaupt weh tut: im Dashboard lag
der Aufruf auf **jedem** Seitenaufbau und jeder Zellenänderung, in einem
Katalogaufbau läuft er vermutlich einmal.

## Nur Niklas kann es erledigen

### 1. Testlauf auf dem Schul-Laptop

Der einzige Punkt, an dem wirklich Hardware fehlt. Alles andere ist offline
geprüft. Ablauf und Abnahmekriterien stehen in
[`schul-laptop-test.md`](schul-laptop-test.md); `tools/diagnose.py` sammelt die
Messwerte, die dabei anfallen, in eine Datei, die man mitschicken kann.

Am 2026-09-04 wurde die Liste **offline vorweggenommen**, soweit das ohne
Windows geht (Abschnitt „Trockenlauf" dort). Ergebnis: die Diagnose läuft mit
Rückgabewert 0 durch, meldet beide Geschwister-Pakete als installiert und das
Raster mit den erwarteten 72 Zeilen und 16 Sperrflächen; die Migration einer
alten Vollkopie (Abschnitt C) kürzt sie auf den einen abweichenden Schlüssel
ein, lässt den ausgelieferten Standard unangetastet und schreibt beim zweiten
Start nichts mehr; das Cache-Ausweichen auf den lokalen Ordner funktioniert
samt Rücklesen. Am Gerät bleibt damit das, was Windows, SMB, IServ und eine
Uhr braucht.

Besonders zu prüfen, weil hier zuletzt etwas Grundlegendes umgestellt wurde:

- Der erste Start nach der Umstellung installiert `ausleihe-api` und
  `sba-bestand` ins venv (vorher `PYTHONPATH`). Dauert das länger als ein paar
  Sekunden? Läuft es beim **zweiten** Start ohne Neuinstallation durch?
- Eine schon vorhandene `%LOCALAPPDATA%\sba-dashboard\config.json` aus der alten
  Fassung: bleibt der ausgewählte Excel-Pfad nach der Migration erhalten?
- Ist der Sidecar-Cache auf dem Gruppenlaufwerk schreibbar, oder weicht das
  Dashboard auf den lokalen Ordner aus? (Die Antwort steht in den Warnungen des
  Abrufs.)

### 2. Gestaltungsvorlage — für Kopf und Bücherlisten erledigt (2026-09-17)

Die Referenz lag die ganze Zeit vor: `ausleihe-ausgabe/automation/out/`
(gitignored) enthält Screenshots und HTML des echten Moduls, und dessen
Stylesheets (Bootstrap 3.3.7 plus `sbl_app.<hash>.css`) sind unter
`https://ausleihe.<domain>/` ohne Anmeldung abrufbar. Kopf, Bücherlisten-
Tabellen und das Druckmenü übernehmen diese Werte; die Abschnitte in
`app/static/app.css` nennen jeweils die Quelle.

Offen:

- **Bestandstabelle** — hat weiterhin ihre eigenen Marken in `:root`; ob sie
  ebenfalls ins IServ-Aussehen wechselt, ist noch nicht entschieden.
- **Cache-Busting** — `/static/*` hat keine Versionsnummer. Nach jeder
  Gestaltungsänderung zeigt der Browser erst nach Strg+F5 die neue Fassung;
  das hat am 2026-09-17 eine Rückmeldung zum Aussehen verfälscht.
- **Status-Spalte** der Bücherlisten und „nicht bestätigte" im Druckmenü sind
  seit der Buchplanung (2026-09-19) echt; nur die Option „veränderte" ist noch
  ein Platzhalter.

### „veränderte" drucken — der Rest des geplanten Stands

„Stand speichern" ist mit der Buchplanung gebaut (oben); „offene" (früher
„nicht bestätigte", dann „nicht versendete") folgt jetzt dem hier beschriebenen
Muster — der Server legt die Fächerliste ins HTML, das Skript hakt sie an und
schreibt sie beim Absenden als „individuell" in die PDF-URL, damit sie feste
Fächer enthält; die Option selbst bleibt angewählt (seit 2026-12-05, ebenso
„Alle", wenn Fächer mit offenen Anträgen herausfallen). Offen ist nur noch „veränderte". Der PDF-Druck ist
weiterhin darauf ausgelegt (seit
2026-09-17 `GET /buecherliste/fach/pdf`, Optionen in der URL; die Auswahl
heißt bei den anderen Ansichten `verlage`/`jahrgaenge`):

- **Stand speichern** - die aktuelle Bücherliste wird als Vergleichsstand
  abgelegt. Ändert Daten, also POST; Speicherort eher neben der Mappe auf dem
  Gruppenlaufwerk, damit alle denselben Stand sehen.
- **Prüfen** - der (noch gesperrte) Knopf hinter „veränderte" im Druckmenü
  vergleicht sofort mit dem Stand und hakt die geänderten Fächer bei
  „Individuell" an. Erst danach wird das PDF geöffnet.
- **Warum erst prüfen, dann drucken:** die PDF-URL enthält so die fertige
  Fächerliste. F5 im PDF-Tab zeigt dieselben Fächer, auch wenn inzwischen ein
  neuer Stand gespeichert wurde - würde die Route selbst prüfen, käme dann
  eine leere Auswahl heraus.
- **Offen:** was als Änderung zählt (nur ISBN neu/entfallen oder auch Preis,
  Leihbar, Jahrgang); was angezeigt wird, wenn nichts geändert ist.
  „offene" folgt demselben Muster.

## Struktur-Backlog (Review vom 2026-09-05) — abgearbeitet

Ein Struktur-Review fand 16 Punkte. Alle 16 sind erledigt: sechs in Commit
`24aaa08` (dazu `sba-bestand` `6478e4c`) — der dritte `os.replace`-Ort, die
doppelte Plattform-Ordner-Auflösung, die zwei Formen von
`/api/refresh/status`, die erinnerte Testisolation und zwei Fehler in
`app.js` —, die restlichen zehn danach. Was sich dabei geändert hat, in der
Reihenfolge der Liste:

1. **`Host`- und `Origin`-Prüfung.** Der einzige Punkt, der ein Versprechen
   des Projekts brach und nicht nur die Wartbarkeit. `app/sicherheit.py`:
   `TrustedHostMiddleware` gegen DNS-Rebinding (eine fremde Domain, die auf
   127.0.0.1 zeigt, durfte `/api/rows` lesen **und auswerten**) und eine
   eigene `HerkunftMiddleware` gegen die fremde Seite im Nachbartab, die
   `POST /api/beenden` auslösen konnte. Begründung, Grenzen und die Frage,
   warum ein fehlender `Origin` erlaubt bleibt: `architektur.md`, „Was die
   Bindung allein nicht abdeckt". Der `TestClient` schickt `Host: testserver`
   und braucht seither `base_url="http://127.0.0.1"` (`conftest.py`).
2. **Fehler-auf-HTTP-Abbildung** steht in `app/fehler.py`, einmal statt in
   jeder Route. `BlattFehlt` war vorher im Lesepfad 500 und im Schreibpfad
   503; es ist jetzt überall 500. Neu ist dafür `MappeUngeeignet` (400): eine
   *neu ausgewählte* Datei ohne Raster ist eine Eingabe der Lehrkraft, ein
   fehlendes Blatt in der Arbeitsmappe ein Serverzustand — vorher war beides
   dieselbe Klasse mit zwei Bedeutungen, und genau daran scheiterte eine
   zentrale Abbildung. `GET /` behält seinen eigenen Zweig, weil es HTML
   liefert, benutzt aber dieselben Statuscodes.
3. **`main.py` ist reine Verdrahtung** (75 Zeilen statt 345). Die Routen
   liegen als vier `APIRouter` in `app/api/`, `lies_tabelle` in `app/rows.py`,
   `validiere_excel_mappe` in `app/excel.py`, `lade_einstellungen` in
   `app/konfiguration.py`. Die Dateiliste steht in `architektur.md`,
   „Aufteilung innerhalb von `app/`".
4. **Pydantic-Modelle** in `app/modelle.py` plus **ein**
   `RequestValidationError`-Handler, der auf `{"fehler": "<deutsch>"}` mit
   Status 400 abbildet — nicht auf FastAPIs englisches, schemaförmiges 422.
   Er gibt insbesondere nie den Eingabewert zurück; bei `POST /api/refresh`
   wäre das das Passwort, und ein Test hält das fest.
5. **Die `object`-Notausgänge sind weg.** `Schreibergebnis.ws`/`.eintrag`
   sind `Worksheet` bzw. `GridEntry` ohne `None`-Vorgabe, und `lies_tabelle`
   gibt einen `Tabellenstand` zurück oder `None` — der Leerfall steht damit
   einmal im Rückgabetyp statt viermal im Inhalt.
6. **mypy in der CI**, streng genug, um etwas zu finden: `disallow_untyped_defs`
   (sonst überspringt mypy eine untypisierte Funktion samt Rumpf). Er lief
   auf jedem Runner mit dessen eigener Plattform — nur so wird der
   `msvcrt`-Zweig der Dateisperre überhaupt geprüft. Dafür wechselte
   `app/excel.py` von `os.name == "nt"` auf `sys.platform == "win32"`, die
   Schreibweise, die `app/paths.py` schon benutzte und die als einzige ein
   Typprüfer versteht.
7. **`pytest-cov`** mit `--cov` in den `addopts` (95 % am 2026-09-05, mit
   Zweigmessung). Die Schwelle von 85 % steht **nur** im CI-Aufruf: als
   `fail_under` hätte sie jeden Teillauf während der Arbeit an einer einzelnen
   Datei rot gemacht, und eine Schwelle, die bei richtiger Arbeit anschlägt,
   wird binnen einer Woche abgeschaltet.
8. **`app/static/app.js`** rechnet und rät nichts mehr: sortiert wird über
   `data-wert` an jeder Zelle statt über den angezeigten Text, und `„—"`
   steht als `data-leer` einmal in der Vorlage. `tests/test_oberflaeche.py`
   prüft den Vertrag zwischen Skript und Seite — und liest die Namen dafür
   **aus `app.js` selbst**, sodass eine neue `getElementById`-Zeile
   automatisch eine Prüfung nach sich zieht.
9. **`architektur.md` ist kanonisch.** Das README trägt Routentabelle,
   Schnellstart und Verweise; was in `architektur.md` steht, wiederholt es
   nicht mehr. Die Wiki-Seite fasst zusammen.
10. **`PLAN.md` liegt in `docs/archiv/`** und steht nicht mehr in derselben
    Liste wie die lebenden Dokumente. Zahlen, die jeder Commit falsch machen
    kann („231 Tests", „9,6 s"), stehen weder im README noch in der
    Wiki-Seite.

### Zwei Funde, die dabei angefallen sind

**mypy hat einen echten Laufzeitfehler gefunden, bevor es jemand tat.** Der
Handler für `LaeuftBereits` rief seine Hilfsfunktion als
`_antwort(exc, 409, status=…)` auf — und der Parameter für den Statuscode hieß
ebenfalls `status`. Jeder Aufruf hätte mit `TypeError` abgebrochen. Erreichbar
war der Weg durchaus: `POST /api/refresh` prüft `manager.laeuft()`, aber
zwischen dieser Prüfung und `manager.starte()` liegt die Anmeldung bei IServ,
also eine knappe Sekunde Netz, in der ein zweites Fenster starten kann. Die
Suite hatte den Weg nie genommen, weil die Vorprüfung im Normalfall greift;
jetzt gibt es einen Test dafür.

**Die Abdeckung hat gezeigt, wo die Suite gar nicht hinsah.**
`app/konfiguration.py` stand bei 53 %: der Produktivpfad
`lade_einstellungen(None)` — Standard plus Benutzerkonfiguration, also genau
das, was jeder Start auf dem Schul-Laptop tut — wurde von keinem Test
aufgerufen. Die beiden Ebenen selbst waren geprüft, der Bootstrap darum herum
nicht. `tests/test_konfiguration.py` schließt das.

## Nachtrag: die Paketgrenze zu `bestand.core` (2026-09-05)

Der 17. Punkt, der im Backlog als Anschlussarbeit stand: `bestand.core` war
durchgehend annotiert, lieferte aber kein `py.typed`, und damit waren
`Snapshot`, `GridEntry`, `UpdateResult` und `BestandConfig` für mypy hier
`Any`. Erledigt in `sba-bestand` `e9d0321` und hier.

Erwartet war „zwei Zeilen"; es waren drei Befunde. Der Reihe nach:

**Der Marker allein reichte nicht.** mypy sah `bestand` weiterhin nicht,
py.typed hin oder her — der editable-Install von setuptools stellt das Paket
über einen Import-Finder bereit, nicht über einen Ordner in `site-packages`,
und mypy liest `sys.path`. Erst `mypy_path = "../sba-bestand"` machte die Typen
echt. Geprüft wurde das mit `reveal_type`, nicht am ausbleibenden Fehler — der
erste Lauf nach dem Marker meldete „Success", und das war die falsche Antwort
aus dem richtigen Grund. Begründung: `architektur.md`, „Die Paketgrenze ist
geprüft, nicht nur beschrieben".

**`apply_snapshot` nahm `snapshot` und `config` unannotiert.** Auch mit
gültigem Marker blieb der Aufruf aus `app/refresh.py` deshalb ungeprüft: eine
unannotierte Signatur ist implizit `Any`. Jetzt `snapshot: Snapshot,
config: BestandConfig` — nachgestellt geprüft, dass ein vertauschtes
Argumentpaar auch wirklich auffällt.

**`write_stand(ws, grid, result.stand, result)` war an drei Stellen ein
Typfehler** — hier, in `update_bestand_auto.py` und in `bestand.core` selbst.
`UpdateResult.stand` ist `datetime | None`, weil eine frisch gebaute
`UpdateResult` noch keinen Stand hat (das Dashboard baut eine, um die
Diagnosen von `load_bestellt_counts` hineinzureichen); `write_stand` verlangte
`datetime`. Kein Laufzeitfehler, `apply_snapshot` setzt das Feld immer — aber
die Signatur log, und drei Aufrufer schrieben denselben Fehler ab. Behoben in
der Bibliothek, nicht an den Aufrufstellen: `when` nimmt jetzt `None` und
heißt dann „nimm `result.stand`".

Nebenbei bekam `sba-bestand` seinen eigenen mypy-Lauf. Ohne den wäre `py.typed`
ein Versprechen an jeden Nutzer des Pakets, das dort nichts prüft — ein Bruch
fiele in diesem Repo auf statt in dem, das ihn verursacht. Er fand die zwei
weiteren Kleinigkeiten, die in `e9d0321` mit drinstehen.

## Nachtrag: die Paketgrenze zu `ausleihe` (2026-09-05)

Dieselbe Behandlung für `ausleihe-api`, am selben Tag. Es war die letzte
Paketgrenze im Geschwister-Layout, die niemand prüfte — und die einzige, die in
**beiden** Nachbar-Repos unter `ignore_missing_imports` stand. Erledigt in
`ausleihe-api` `d6c1af7`, `sba-bestand` `fff3af0` und hier.

Der Ablauf war der bekannte: Marker plus `package-data`, am gebauten Rad
geprüft; `mypy_path` erweitert (hier auf zwei Pfade, komma-getrennt, weil ein
Doppelpunkt unter Windows zum Laufwerksbuchstaben gehört); mit `reveal_type`
nachgeprüft statt am ausbleibenden Fehler. Vor der Pfadzeile meldeten beide
Repos „Success" und offenbarten auf Nachfrage siebenmal `Any`.

`ausleihe-api` war bereits durchgehend annotiert, hatte aber
`disallow_untyped_defs = false` — die Prüfung hätte beim ersten untypisierten
Neuzugang lautlos aufgehört. Angezogen; das Paket bestand sie sofort.

Die vier Befunde lagen alle in `sba-bestand`, keiner hier:

- `load_grade_books` gab `list[dict]` zurück, also `list[dict[Any, Any]]`,
  während `match_book` `list[dict[str, Any]]` verlangt. Das ist der einzige
  echte **Datenfluss** zwischen den beiden Repos — nicht bloß ein
  Ausnahmetyp —, und er war ungeprüft, obwohl beide Seiten annotiert aussahen.
- `cell.subject` ist `str | None`; die Schleife in `apply_snapshot` verließ
  sich auf die Kopplung an `skip_reason`, die kein Typprüfer sehen kann.
- Zweimal derselbe Name für zwei Dinge in einer Funktion (`book`, `s`) — beim
  zweiten fiel es erst auf, als `Series` echte Typen bekam.

Hier war keine Codeänderung nötig, aber zwei Stellen in `app/refresh.py` werden
jetzt wirklich geprüft, gegengeprüft mit absichtlich falschem Code:
`fehlerabbildung()` (ein Tippfehler in `AuthError`, `ForbiddenError` oder
`TransportError` war vorher ein `Any`, das jedes `isinstance` schluckte) und
`client_factory = AusleiheClient` in `melde_an()` (mypy prüft erst jetzt, dass
die Klasse überhaupt zu `ClientFabrik` passt).

Damit liefern alle drei Repos `py.typed`, und `openpyxl.*` ist die einzige
verbliebene namentliche Ausnahme. `sba-launcher` bleibt außen vor
(Entscheidung 2026-09-05, oben unter „Nebenbefund aus der CI").

## Nachtrag: ein venv ohne pip (2026-09-09)

Der erste Start auf einem fremden Windows-Rechner — Lukas' privatem, ohne
Netzlaufwerk, IServ oder echte Mappe. Der Schul-Laptop-Test oben bleibt davon
unberührt, der Startpfad selbst lief aber zum ersten Mal fremd und ist sofort
in eine Sackgasse gelaufen. Behoben in `d83ea4c`.

Die Ersteinrichtung war irgendwo nach `python -m venv` abgebrochen —
geschlossenes Fenster, Virenscanner, unklar. Zurück blieb ein Torso:
`Scripts\python.exe` da, `pip` nicht. `START.bat` prüfte nur auf den
Interpreter, hielt das venv damit für fertig und übersprang `ensurepip` samt
`pip install --upgrade pip setuptools wheel`. Jeder weitere Start endete mit
`No module named pip` — und, weil die Meldung darunter „meist fehlt dafür der
Internetzugang" rät, wurde erst das Netz verdächtigt.

Der bestehende Aufräumpfad griff nicht: `:pipfehler` löscht das venv nur bei
`VENV_NEU=1`, also nur, wenn *dieser* Lauf es angelegt hat. Beim Folgestart war
es fremd und blieb liegen. Damit war der Zustand **stabil**: kein Neustart kam
je heraus, von Hand half nur `rmdir` auf den Ordner oder
`python -m ensurepip --default-pip`.

Geprüft wird jetzt `Scripts\python.exe` **und** `Scripts\pip.exe`. Fehlt pip,
wird das venv verworfen und neu angelegt — ein halbes venv ist nichts wert, und
Reparieren wäre eine Wette darauf, dass sonst alles heil ist. Scheitert das
`rmdir`, weil noch ein Fenster die Dateien hält, bricht der Start über das neue
Label `:venvrestfehler` mit dem zu löschenden Pfad im Klartext ab, statt in
denselben pip-Fehler weiterzulaufen. `test_start_verwirft_ein_venv_ohne_pip`
hält Prüfung, Reihenfolge und Ausfallpfad fest.

`START.sh` braucht nichts davon: dort verwaltet `uv` die Umgebung, der Zustand
kann gar nicht entstehen.

Die zeitlose Lehre steht als Kommentar über der Prüfung in `START.bat`: die
Existenz eines Interpreters ist kein Beweis für eine vollständige Umgebung. Ein
Setup, das sich mit einem einzigen `if exist` überspringt, baut eine Sackgasse
für genau den Fall, für den die Prüfung da ist — den abgebrochenen Lauf.

Nebenbefund ohne Codeänderung: „Bitte NICHT als Administrator starten" wurde
als Anforderung gelesen („wie starte ich es *nicht* als Admin?"). Es ist reiner
Hinweistext — Doppelklick ist bereits der nicht-erhöhte Fall. Der Satz bleibt,
weil er für die Schule stimmt (gemappte Netzlaufwerke sind in einem elevated
Prozess unsichtbar, `%LOCALAPPDATA%` zeigt bei fremdem Admin-Konto auf ein
anderes Profil). Falls er noch einmal jemanden aufhält, wäre die Ergänzung
„(Doppelklick genügt)" der ganze Fix.

## Bewusst zurückgestellt

### Versionierte Wheels für die drei Repos

Heute binden sich die Repos über Pfade aneinander; ausgeliefert wird per Install
ins venv. Das trägt, solange eine Person an allen drei Repos gleichzeitig
arbeitet. Der Wechsel auf versionierte Wheels lohnt sich, sobald ein zweiter
Rechner eine *andere* Fassung von `sba-bestand` fahren soll als der
Entwicklungsstand. Begründung und Umschaltpunkt: [`verteilung.md`](verteilung.md).

### Bestand im Browser bearbeiten

Nicht mehr vorgesehen — **war** es bis zum 2026-09-05, und der Punkt stand hier
als „bekannte Eigenschaft, keine Panne". Das war er auch für Bestand: die Spalte
kommt aus IServ und wird bei jedem Abruf überschrieben, eine Eingabe hielt also
bis zum nächsten Lauf. Die Oberfläche sagte es an der Spalte dazu, aber ein Feld,
in das man tippen kann, ist eine Zusage, die ein Hinweistext nicht zurücknimmt.
Deshalb ist es weg (`SCHREIBBARE_SPALTEN`), und der eigentliche Weg bleibt IServ.

Für Bestellt lag der Fall anders, und da war es eine Panne: die Spalte kommt
nicht aus IServ, sondern aus dem Blatt `bestellt` derselben Mappe — und stand die
ISBN dort nicht, **leerte** der Abruf die Zelle. Behoben, siehe oben.

### `zu Bestellen` im Browser bearbeiten

Nicht vorgesehen. Das Blatt wird beim Abruf neu aufgebaut; eine Bearbeitung
darin wäre beim nächsten Lauf weg, ohne dass es jemand merkt.

### Das Passwort gar nicht halten

Erwogen und verworfen, als die Anmeldung ins Fenster wanderte: schöner wäre es,
nach dem `login()` nur die IServ-Sitzung zu behalten und das Passwort sofort zu
verwerfen. Das geht mit diesem Client nicht — `AusleiheClient` hält es selbst und
braucht es für die Neuanmeldung nach einem 401 (`ausleihe/client.py`). Machbar
wäre es nur mit einer Änderung in `ausleihe-api` (ein Modus „kein erneuter Login")
und hätte den Preis, dass jede abgelaufene IServ-Sitzung eine neue Eingabe
verlangt, auch mitten in der Arbeit. Das Zeitschloss von 30 Minuten ist der
Kompromiss; die vollständige Abwägung steht in
[`architektur.md`](architektur.md#warum-das-passwort-jetzt-im-speicher-liegt).

## Erledigt und damit hier nur noch als Stichwort

Lesen, Schreiben, IServ-Abruf, Windows- und macOS-Start, Programmfenster mit
Anmeldung und Einstellungen, Ersteinrichtung mit geprüfter Mappe, prozessübergreifende Schreibsperre, gehärteter Sidecar-Cache,
Trennung von ausgeliefertem Standard und Benutzerkonfiguration, eigenständige
Auslieferung ohne `PYTHONPATH`, Host- und Origin-Prüfung, zentrale
Fehlerabbildung, CI mit Ruff, mypy, pytest und Abdeckungsmessung auf Linux und
Windows. Wo das jeweils steht, sagt [`architektur.md`](architektur.md).
