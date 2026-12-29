# Buchplanung — Listen freigeben, Einführung und Ausmusterung

Eine Bücherliste entsteht nicht an einem Tag. Über ein Schuljahr hinweg
passieren drei Dinge, und jedes gehört jemand anderem:

1. Die **Fachkonferenzleitungen** prüfen die Liste ihres Fachs und geben sie
   mit Kürzel und Datum frei.
2. Dabei werden Bücher **neu eingeführt** oder **ausgemustert**, bei
   Mehrjahresbänden gestaffelt über mehrere Schuljahre und Jahrgänge.
3. Eine **Fachschaft** möchte von einem auslaufenden Buch Exemplare behalten,
   statt sie wegzuwerfen.

IServ hält nichts davon fest. Dieses Paket tut es — in **einer Exceldatei je
Schuljahr**, die im Ordner der Bestandsmappe liegt. Der Grund ist derselbe wie
bei den Mehrjahresbänden: fällt das Dashboard aus, etwa nach einem
IServ-Update, liegt der Stand weiter auf dem Gruppenlaufwerk und ist ohne
dieses Programm lesbar.

Rein lesend gegenüber IServ (nur GET).

Das Paket liegt unter `buecherlisten/`, weil die Buchplanung **keinen eigenen
Reiter** hat: eingetragen wird in den Bücherlisten-Seiten selbst, und die
Bücher kommen aus `buecherlisten/core/daten.py`. Ein Paket der obersten Ebene
je Reiter im Kopf — `bestand/`, `buecherlisten/`, `mehrjahresbaende/` —, und
alles andere darunter.

## Die Datei: ein Bücher-Blatt, zwei Tabellen daneben

| Blatt | Schlüssel | eintragbar |
| `Buchreihen` | ISBN | Bemerkung; Titel, Verlag, Neupreis, Leihpreis (das Soll, ohne Kommentar) |
| `Fächer & Jahrgang` | (ISBN, Fach, Jahrgang, Einführung) | leihbar, Einführung, Einführung Bemerkung, Ausmusterung nach Schuljahr, Ausmusterung Bemerkung, je Antrag Entscheidung/Signatur/Datum, Begründung, Fachlistenbestätigung Kürzel/Datum |
| `Rücklage` | (ISBN, Fach) | Anzahl, Kürzel, Datum, Status, Signatur, Bemerkung |
| `Fächer` | Fach | alles: Kürzel, Fach, Aufgabenfeld, Fachkonferenzleitung (Name, Kürzel), `Jg. 5` bis `Jg. 13`, Bemerkung (siehe „Fächer und Wahlregeln“) |
| `Wahlregeln` | Regel | alles: Regel, Jahrgänge, Optionen, mindestens, höchstens, Bemerkung |
| `Info` | — | (nichts; Schuljahr, Stand und Legende) |

Jeder Titel steht **einmal**, auf `Buchreihen`, mit Fach und Jahrgang als
Aufzählung, und den Preisen aus IServ daneben. Die beiden
anderen Blätter tragen nur ihren Schlüssel und das, was dazu eingetragen wird.

Bis 2026-09-20 standen die Bücher dreimal in der Mappe, einmal je Achse
(Verlag, Fach, Jahrgang), dazu ein eigenes Blatt `Fachbestätigung`.

### Die Datei ist das Soll, IServ wird verglichen

> Was in der Datei steht, gilt. Der Abgleich nimmt nur **neue** Bücher aus
> IServ auf; alles, was die Datei schon kennt, bleibt, wie es dort steht.

Bis 2026-09-25 zog jeder Abgleich Titel, Verlag, Preise, Fächer und Jahrgänge
auf IServ nach. Danach war jede Abweichung verschwunden, bevor sie jemand
gesehen hatte. Seitdem ist es umgekehrt:

* **Die Bücherlisten-Seiten zeigen die Datei.** IServ wird live geholt und
  nur verglichen (`vergleich.py`). Drei Farben: **gelb** ein anderer Wert
  (Titel, Verlag, Preise, leihbar; der IServ-Wert steht beim Überfahren),
  **blau** eine Einführung (laut Datei in Fach und Jahrgang, in IServ noch
  nicht), **rot** eine Ausmusterung (in IServ noch, laut Datei nicht mehr).
  Die Zeile hat vorn einen
  Strich in der Farbe, die Zelle ist hell hinterlegt, der Wert farbig. Ist die
  ganze Buchreihe neu oder ganz ausgemustert, ist die ganze Zeile hinterlegt.
  Bei einer neuen Reihe entscheidet das IServ-Inventar (`GET /series`,
  `_mit_inventar` in `app/api/buecherliste.py`): gibt es die Buchreihe dort
  noch nicht, ist die ganze Zeile einheitlich kräftig blau; gibt es sie schon,
  ist die Zeile nicht hinterlegt - Fach und Jahrgang blau, und was die Datei
  bei Titel, Verlag und Preisen anders führt als die Buchreihe, gelb.
  Eine Zeile, die nur IServ führt, zeigt die Werte aus IServ und hat kein
  Planungsmenü. Die Übersichten markieren jede Gruppe, in der etwas abweicht.
  Ohne Datei zeigen die Seiten IServ wie vorher. Die PDFs bleiben beim Stand
  aus IServ, mit Titel, Verlag, Preisen und leihbar aus der Datei.
* **Verglichen wird mit dem Schuljahr der Datei** (Vorgabe vom 2026-12-04):
  die Seiten holen die Bücherlisten des ausgewählten Schuljahrs und lesen
  dessen Datei; kennt IServ es noch nicht, wird nicht verglichen. Maßgeblich
  ist das Schuljahr im Dateinamen - steht im Blatt „Info“ ein anderes (eine
  im Explorer kopierte Datei), gilt es nicht (`im_schuljahr` in
  `app/buchplanung.py`). Auch der Abgleich nimmt ohne Angabe das
  ausgewählte Schuljahr.
* **Gleich** ist ein Buch, wenn es in der Datei und in einer Bücherliste
  dieses Schuljahrs steht, Titel, Verlag, Neupreis, Leihgebühr und leihbar
  übereinstimmen und seine (Fach, Jahrgang)-Paare in IServ genau die sind, in
  denen die Datei es **dieses Schuljahr** führt: eingeführt in diesem
  Schuljahr oder vorher, ausgemustert nach diesem Schuljahr oder später
  (`wirkt_im_schuljahr`). Ein Buch in zwei Fächern muss in beiden stimmen, ein
  Mehrjahresband in jedem Jahrgang.
* **Angelegt** wird die Datei auf einem von drei Wegen (siehe „Die Datei
  anlegen“). **Der Abgleich** (`POST /api/buchplanung/abgleich`, ohne Knopf
  auf den Seiten) nimmt neue ISBNs auf, samt
  der Ausmusterung nach dem Vorjahr für ihre weggefallenen Paare. Ein Buch,
  das aus IServ verschwindet, bleibt mit allem, was dazu eingetragen ist; es
  ist eine Abweichung, kein Aufräumen. Die übrigen Bücher lässt der Abgleich,
  wie sie sind.
* **Wer in Excel einen Titel oder Preis überschreibt, ändert damit das
  Soll.** Der nächste Abgleich lässt den Wert stehen; was IServ sagt, zeigt
  der Vergleich beim Öffnen der Seite. Die Datei selbst nennt IServ nicht.

Die eintragbaren Spalten sind in der Datei hell hinterlegt. Die übrigen Blätter
(`Info`, die Zusammenfassung `Fach`/`Jahrgang` auf `Buchreihen`) werden bei
jedem Schreiben neu gesetzt.

Gelesen wird über die **Spaltenüberschriften** in Zeile 1, nicht über feste
Buchstaben: wer in Excel eine Spalte einfügt, soll danach nicht stillschweigend
die falsche Spalte beschrieben bekommen.

## Die Datei anlegen: drei Wege

Vorgabe vom 2026-12-04 (`anlegen.py`). Solange es für das ausgewählte
Schuljahr (Reiter „Schuljahr“, `app/schuljahr.py`) keine Datei gibt, steht im
Kopf der Bücherlisten-Seiten „Planungsdatei anlegen“. Das Menü bietet:

1. **Kopie der Planungsdatei des Vorjahrs** (`kopiere_vorjahr`). Weg fallen
   Bücher, die schon vor zwei Jahren ganz ausgemustert wurden: jede ihrer
   Zeilen endet nach dem Vorvorjahr oder früher (eine abgelehnte
   Ausmusterung zählt nicht). Ein Buch, das nach dem Vorjahr ausgemustert
   wurde, bleibt - um diese geht es bei den Rücklagen -, ebenso die alte
   Zeile eines Buchs, das anderswo weiterläuft. Geleert werden Kürzel und
   Datum der Fachkonferenzleitung (auch die Wartemarke): sie galten der
   Liste des Vorjahrs. Mit „abgelehnte Anträge mitnehmen“ bleibt alles
   Abgelehnte stehen; sonst fällt eine Zeile mit abgelehnter Einführung weg,
   und eine abgelehnte Ausmusterung wird samt Begründung geleert. Alles
   andere - Planung, genehmigte und offene Anträge, Bemerkungen, die Angaben
   der Buchreihen, Rücklagen - geht mit.
2. **Die Bücherlisten dieses Schuljahrs aus IServ** und
3. **die Bücherlisten des Vorjahrs aus IServ** (`plane_aus_iserv`) - der
   dritte Weg für die Zeit, in der IServ das neue Schuljahr noch nicht
   angelegt hat, die Planung aber schon beginnt. Dort stehen die Listen des
   Vorjahrs für das neue Schuljahr; eine Ausmusterung wird nicht erkannt
   (was im Vorjahr schon fehlte, ist vor zwei Jahren ausgemustert).

Für 2. und 3. gilt:

* **Rückblick** (`lade_verlauf`, `einfuehrung`): so weit IServ Bücherlisten
  liefert, auch archivierte Schuljahre, je **(Buch, Jahrgang, leihbar)**. Die
  Einführung ist das erste Schuljahr, seit dem das Buch ohne Unterbrechung
  und mit demselben „leihbar“ in der Liste des Jahrgangs steht. Stand es
  schon im ältesten abrufbaren Schuljahr, heißt sie „vor <ältestes + 1>“,
  etwa „vor 2017/2018“. Geholt wird nur, solange noch ein Buch zurückreicht.
* **Fach je Jahrgang**: IServ kennt Fächer nur an der Buchreihe. Hat sie
  mehrere Fächer und steht sie in den Listen mehrerer Jahrgänge (heuer oder,
  bei Weg 2, als Ausmusterung im Vorjahr), fragt das Menü in einer Tabelle
  Fach × Jahrgang, was gilt (`Kandidat.braucht_auswahl`); jeder Jahrgang
  braucht ein Fach und jedes Fach einen Jahrgang (Vorgabe vom 2026-12-11).
  Vorbelegt ist, was die Datei des Vorjahrs für das Buch führt, sonst alles;
  ein Fach, das dort ohne Jahrgang bliebe, ist in allen angekreuzt. Ohne
  Frage gilt jedes Fach in jedem Jahrgang. Das Jahr des Rückblicks steht in
  jedem Fach, das für den Jahrgang gewählt ist.
* **Genehmigt von „System“**: jede Einführung und jede Ausmusterung bis zum
  Vorjahr, mit dem Tag des Anlegens (`SIGNATUR_SYSTEM`).
* Bei Weg 2 endet nach dem Vorjahr, was dort leihbar war und jetzt fehlt
  oder ein Kaufbuch ist (dann mit einer neuen Zeile ab diesem Schuljahr).

* **Fächer und Wahlregeln** (Vorgabe vom 2026-12-16, `app/anlegevorschlag.py`):
  nach der Frage nach Fach und Jahrgang zeigt das Menü beide Blätter wie
  „Fächer bearbeiten“, vorbelegt aus den Listen (siehe „Fächer und
  Wahlregeln“, „Beim Anlegen aus IServ“).

**Auf jedem Weg** (Vorgabe vom 2026-12-18) kommen zuletzt die Fächer und
Wahlregeln zum Bestätigen - bei der Kopie die des Vorjahrs, sonst die aus
IServ. Damit stellt man ein, welche Fächer in welchem Jahrgang unterrichtet
werden. Die Tabelle kann, was sie in „Fächer bearbeiten“ kann: Fächer und
Jahrgangsspalten kommen dazu oder weg, sortiert wird per Klick; nur ein Fach
mit Büchern bleibt und behält seinen Namen. Erst „Anlegen“ schreibt die
Datei, und nur mit Kürzel und Kürzel der Fachkonferenzleitung für jedes Fach
und ohne Fehler an Fächern und Regeln.

Angelegt wird nie über eine vorhandene Datei. Die Kopie entsteht beim
Bestätigen neu aus der Datei des Vorjahrs; aus IServ hält der Server das
Geholte, bis Auswahl, Fächer und Regeln kommen (`app.state.anlegen`, eine
Vorschau je Anwendung); geholt wird jede Liste einmal, auch wenn Rückblick
und Wahlbereiche sie beide lesen.

## Welche Bücher in der Datei stehen

Aus dem **laufenden Schuljahr alle**, aus dem **Vorjahr die leihbaren**.

Das Vorjahr gehört dazu, weil gerade die Bücher interessant sind, die es nicht
mehr gibt: sie sind ausgemustert, und für sie wird eine Rücklage beantragt. Das
gilt aber nur für Leihbücher — ein Buch, das die Familien selbst kaufen, liegt
in keinem Regal der Schule. Verschwindet es aus der Bücherliste, gibt es daran
nichts mehr zu planen.

Dasselbe `leihbar` entscheidet, ob sich eine **Rücklage** eintragen lässt: nur
was die Schule verleiht oder im Vorjahr verliehen hat, hat sie im Regal und kann
sie zurücklegen. Bei einem Kaufbuch fehlt der Block im Menü, und der Server
weist eine Rücklage dazu mit einem Satz ab. Eine leere Eintragung bleibt
erlaubt — sonst ließe sich ein Wunsch von vor dieser Regel nie wieder löschen.

Jedes (Fach, Jahrgang)-Paar, in dem ein leihbares Buch im Vorjahr stand und
heuer nicht mehr, bekommt beim Abgleich auf `Fächer & Jahrgang` die
`Ausmusterung nach Schuljahr` = Kennung des Vorjahres. Ein von Hand
eingetragener Wert bleibt. Die Fach-Seite zeigt diese Jahrgänge in der
Bücherliste selbst, rot (siehe „Schrift: die Planung“
unter „Die Tabelle der Fach-Ansicht“).

**Nicht** daran hängt die Ausmusterung. Bis 2026-09-20 nahm die Spalte
`Ausmusterung nach Schuljahr` nur bei `leihbar = ja` einen Wert an; das
verwechselte zwei Dinge. Ausgemustert wird eine **Bücherliste**, nicht ein
Bestand: auch ein Kaufbuch steht bis zu einem Schuljahr auf der Liste und
danach nicht mehr, und genau das hält die Spalte fest. Einführung und
Ausmusterung gelten deshalb für jedes Buch.

## Die Planung: (ISBN, Fach, Jahrgang)

Eine Zeile sagt für **ein Buch in einem Fach und einem Jahrgang**, ab wann es
dort geführt wird und nach welchem Schuljahr es dort ausläuft. Eine gestaffelte
Einführung eines Mehrjahresbands sind damit mehrere Zeilen:

| ISBN | Fach | Jg. | Einführung | Ausmusterung nach Schuljahr |
|------|------|-----|------------|------------------------------|
| 978-3-12-… | Erdkunde | 7 | 2027/2028 | |
| 978-3-12-… | Erdkunde | 8 | 2028/2029 | |
| 978-3-50-… | Chemie | 9 | | 2027/2028 |

Das Fach gehört zum Schlüssel, weil ein Buch zu mehreren gehören kann: die
Fachschaft Chemie kann ein Buch auslaufen lassen, ohne dass Biologie davon
betroffen wäre — dieselbe Überlegung wie bei der Rücklage.

Der Jahrgang muss kein heutiges Vorkommen sein: „wird ab 2028/29 auch in
Jahrgang 9 eingeführt" ist gerade der Fall, für den es diese Zeile gibt.

Die Paare kommen aus den Bücherlisten selbst (`collect_entries` in
`../core/daten.py`), nicht aus dem Kreuzprodukt von Fächern und Jahrgängen: ein
Band, der in Jahrgang 7 zu Mathematik und in Jahrgang 8 zu Informatik gehört,
hat zwei Zeilen, nicht vier.

## Eine Fachliste ist ganz oder gar nicht bestätigt (oder wartet)

Kürzel und Datum der Fachkonferenzleitung sind zwei Spalten auf `Fächer`,
einmal je Fach (seit 2026-12-15; bis dahin in jeder Zeile auf `Fächer &
Jahrgang`). Gerechnet wird weiter je Zeile: beim Lesen trägt jede Zeile des
Fachs den Wert vom Blatt `Fächer`, und gesetzt und gelöscht wird er immer für
**alle** Zeilen des Fachs (Entscheidung 2026-10-30). Beim Schreiben steht dort,
was für die ganze Liste gilt (`bestaetigung_der_liste`): die Bestätigung, wenn
jede Zeile bestätigt ist, die Wartemarke, wenn jede wartet, sonst nichts. Eine
Zeile auf `Fächer` dafür entsteht, wenn es sie noch nicht gibt. Eine Liste kennt
genau vier Stände (`fach_status`):

| Stand | wann |
|-------|------|
| `Antrag ausstehend` | ein Antrag auf Einführung **zum** laufenden oder Ausmusterung **nach dem** vorigen Schuljahr ist noch offen (`blockierende_antraege`) — angezeigt als „1 Antrag ausstehend" / „N Anträge ausstehend" |
| `bestätigt` | sonst, wenn jede Zeile des Fachs ein echtes Kürzel trägt |
| `Warten auf Rücklauf` | sonst, wenn jede Zeile die Wartemarke trägt (siehe unten) — angezeigt als „Warten auf Rücklauf", mit Abgabedatum als „Rücklauf in spätestens N Tagen" (0: „Rücklauf spätestens heute", 1: „Rücklauf spätestens morgen"), danach „Rücklauf seit heute überfällig" (1 Tag drüber), „… seit N Tagen überfällig" (N = Tage über dem Abgabetag) (gelb wie das Label „Bedarf" in IServ) |
| `offen` | sonst |

### Warten auf Rücklauf (seit 2026-12-02)

„Status: Auf Rücklauf(-datum) setzen“ im Druckmenü der Fächer (nur ohne
IServ-Stand und nur mit „Genehmigungsaufforderung“) setzt die gedruckten
Fächer auf diesen Stand (`sende_faecher`), nachdem das PDF erzeugt ist. Er ist
**wie eine Bestätigung gespeichert**, in denselben zwei Spalten auf `Fächer` -
nur mit anderem Inhalt:

| Spalte | Bestätigung | Warten auf Rücklauf |
|--------|-------------|------------------------|
| `Fachlistenbestätigung Datum` | Tag der Bestätigung | Tag des Drucks |
| `Fachlistenbestätigung Kürzel` | Kürzel der Fachkonferenzleitung | Abgabedatum (`dd.mm.yyyy`), sonst der Text „Warten auf Rücklauf“ |

Erkannt wird das Warten an der **Wartemarke** (`ist_wartemarke`): der Text oder
ein Datum im Kürzel. Ein Kürzel ist nie beides, deshalb zählt
`Planungszeile.bestaetigt` nur ein echtes Kürzel, und **die Bestätigung kann
das Warten nicht auslösen**: `bestaetige_fach` weist ein Kürzel ab, das wie die
Marke aussieht. Das Abgabedatum gibt es nur mit „Genehmigungsaufforderung“ und
Rückgabe „bis“ (ein Datumsfeld).

* **Beendet** wird es durch „Liste bestätigen“, „Warten zurücknehmen“ (leeres
  Kürzel, wie das Zurückziehen), einen neuen Druck mit „Status“ (überschreibt
  Datum und Abgabe) und **ohne Warnung** durch jede Eintragung, die die Liste
  dieses Schuljahrs ändert (`verfallsgruende`) oder danach einen Antrag zum
  laufenden Schuljahr offen lässt (`blockierende_antraege`) - dieselbe Regel
  wie bei der Bestätigung, nur ohne Rückfrage. Was nur kommende Jahre betrifft,
  auch ein dafür offener Antrag, lässt es stehen; eine neue Zeile übernimmt
  Marke und Druckdatum des Fachs.
* **Unverändert** lässt „Status“ ein bestätigtes Fach und eines mit offenem
  Antrag zum laufenden Schuljahr. „offene“ im Druckmenü sind die
  Fächer im Stand `offen`: nicht bestätigt, ohne offenen Antrag, nicht wartend.
* Die PDF-Route schreibt, ein **GET mit Schreibwirkung**, nur bei `gesendet=1`
  zusammen mit `bestaetigung=1` und nur, wenn `Sec-Fetch-Site` `same-origin`
  oder `none` ist; F5 im PDF-Tab zählt als neuer Druck.

Solange ein Antrag aussteht, lehnt `bestaetige_fach` ab. Ein abgelehnter Antrag
ist entschieden und hält nichts auf; eine spätere Einführung (2027/2028) auch
nicht.

### Wann eine Änderung die Bestätigung kostet

Nach jeder Eintragung prüft `halte_bestaetigung` jedes vorher bestätigte Fach
(`app/buchplanung.py::_aendere`, einmal für alle Eintragungen):

* **Sie verfällt** — in allen Zeilen des Fachs —, wenn `verfallsgruende` etwas
  nennt: eine Einführung zum laufenden oder eine Ausmusterung nach dem vorigen
  Schuljahr kommt dazu, fällt weg oder verschiebt sich (auch nur in „leihbar"),
  oder die Liste dieses Schuljahrs führt sonst ein Buch mehr oder weniger.
  Ebenso, wenn danach ein Antrag aussteht (etwa nach „Zurücksetzen" auf der
  Änderungsliste).
* **Sie bleibt** bei allem anderen — eine Bemerkung, eine Ausmusterung nach
  2029/2030, eine Einführung ab 2028/2029 für einen neuen Jahrgang. Eine Zeile,
  die es vorher nicht gab, übernimmt dann Kürzel und Datum des Fachs.

| Änderung | Bestätigung |
|----------|-------------|
| Ausmusterung nach 2029/2030 eingetragen | bleibt |
| Ausmusterung nach 2025/2026 eingetragen | verfällt, Antrag steht aus |
| laufendes Buch erst ab 2028/2029 | verfällt |
| neuer Jahrgang ab 2027/2028 | bleibt, die Zeile übernimmt sie |
| Bemerkung geändert | bleibt |

Der Gedanke dahinter: die Fachkonferenzleitung hat eine Liste bestätigt. Was
erst in drei Jahren greift, ändert diese Liste nicht. Was das laufende Jahr
betrifft, schon — und diese Liste hat sie nie gesehen.

Ein Abgleich, der ein Buch aus IServ mitbringt, geht nicht durch
`halte_bestaetigung`: die neue Zeile hat kein Kürzel, und die Liste ist damit
`offen`, bis sie neu bestätigt wird.

### Eingeführt oder geplant

`Fächer & Jahrgang` trägt beide Arten von Zeile nebeneinander: die (Fach,
Jahrgang)-Paare, in denen das Buch schon eingeführt ist, und die, für die eine
Einführung geplant ist. Unterschieden werden sie an der **Einführung**: eine
Zeile ohne ist eingeführt (so kommen die Paare aus den Bücherlisten an), eine
Zeile mit ist geplant — auch dann, wenn ihr Schuljahr das der Datei ist.
Seit 2026-12-04 zählt außerdem als eingeführt, wessen Einführung ins Vorjahr
oder früher fällt, auch „vor …“ (`ist_eingefuehrt`) - so kommen die Zeilen
einer aus IServ angelegten Datei an. Das Menü zeigt dann die Jahreszahl statt
„eingeführt“, und das Schuljahr „vor 2017/2018“ rechnet wie 2016/2017
(`schuljahr_zahl`). Daran hängen zwei Dinge:

* Das Planungsmenü lässt die Einführung eines eingeführten Jahrgangs nicht
  ändern und ihn nicht entfernen — offen ist nur die Ausmusterung. Ein
  geplanter Jahrgang ist ganz offen, braucht aber eine Einführung: ein
  geleertes Feld würde ihn sonst still zu einem eingeführten machen.
* Ein entfernter geplanter Jahrgang verschwindet wirklich, statt beim nächsten
  Lesen als leere Zeile zurückzukommen.

### Vollzogen, und was eine Eingabe annimmt (Vorgabe vom 2026-12-12)

Vollzogen ist eine Einführung vor dem Schuljahr der Datei (`ist_eingefuehrt`)
und eine Ausmusterung vor dem Vorjahr (`ausmusterung_vergangen`). Ihr Schuljahr
und ihre Bemerkung stehen im Menü als Text ohne Rahmen da, und der Server
lehnt eine Änderung ab (`_gepruefte_einfuehrung`/`_gepruefte_ausmusterung` in
`abgleich.py`; Leerraum zählt dabei nicht, Excel speichert `\r\n`). Ihre
Entscheidung steht nicht unter der Zeile, sondern im Tooltip auf Schuljahr und
Bemerkung; ein Klick darauf klappt die Bemerkung auf und zeigt die Entscheidung
unter der Zeile, bis woanders hingeklickt wird. Die Entscheidung über die
andere, offene Hälfte bleibt sichtbar.

Neu eingetragen oder geändert wird:

* eine Einführung frühestens zum Schuljahr der Datei,
* eine Ausmusterung frühestens nach dem Vorjahr (das trägt auch „Leihbar“
  umschalten ein).

Früheres stünde ohne Antrag als „im Einsatz“ bzw. „ausgemustert“ da, an der
Änderungsliste vorbei. Ein Schuljahr darf als `2026/2027` oder `2026/27`
kommen und wird als `2026/2027` gespeichert (`schuljahr_aus_eingabe`); `26/27`
wird nicht erkannt.
Abgelehnt wird, wenn das zweite Jahr nicht auf das erste folgt (`2026/2030`),
das Jahr nicht zwischen 2000 und 2099 liegt oder `vor …` getippt wird; das
schreibt nur das Anlegen aus IServ. Gelesen wird aus Excel weiter großzügiger
(`schuljahr_zahl`).

Ob ein Buch zu Recht in einem Jahrgang steht, sagt nicht die Datei, sondern
der Vergleich mit IServ (`vergleich.py`).

Bis 2026-09-25 hielt eine Spalte `in der Bücherliste` (`ja`/`nein`) fest,
welche Zeile aus IServ stammt, und auf `Buchreihen` eine Spalte `in IServ`,
welches Buch von Hand angelegt ist. Die erste folgt aus der Einführung, die
zweite braucht es nicht mehr, seit die Datei IServ nicht mehr nennt; eine
ältere Datei wird gelesen, als hätte sie sie nicht, und verliert sie beim
nächsten Speichern.

## Anträge: Einführung und Ausmusterung genehmigen

Seit 2026-09-30 ist jede Einführung und jede Ausmusterung ein **Antrag**, über
den entschieden wird. Die Seite „Änderungen“ im Menü „Bücherlisten“
(`GET /buecherliste/aenderungen`) listet dazu je (Buch, Fach, Jahrgang) auf:

* jede **Einführung** ab dem laufenden Schuljahr oder später,
* jede **Ausmusterung** nach dem Vorjahr oder später - nach dem Vorjahr heißt,
  das Buch fehlt schon in der Liste dieses Schuljahrs.

Eine Zeile mit beidem (ein Buch nur für ein Schuljahr) ergibt zwei Anträge.
Gerechnet wird das in `aenderungen_im_schuljahr` (`aenderungen.py`), entschieden
in `entscheide_antrag` (`abgleich.py`).

Seit 2026-10-02 ordnet `aenderungsliste` (bzw. die reine `ordne_aenderungen`)
jeden Antrag für sich ein: nach **Fach**, dann nach der **Rangfolge** aus
Jahrgang und Wechseljahr (`?sortierung=jg,wechsel`, je `-ab` für absteigend;
die Köpfe „Jg.“ und „Jahr“ stellen sie um wie bei den Bücherlisten,
`naechster_rang`). Das **Wechseljahr** ist bei „ab X“ das Jahr X, bei „nach Y“
das Jahr Y+1. Was in Fach, Jahrgang und Wechseljahr gleich ist, bildet einen
**Abschnitt** und steht auf gleicher Höhe: links die Ausmusterungen, rechts
die Einführungen. Innerhalb einer Seite zuerst nach der **Reichweite**
(`reichweite`): Bücher, deren nächster anderer Jahrgang darüber liegt
(Abstand 1, 2 …), dann Bücher nur für diesen Jahrgang, dann Bücher, die nach
unten weiterreichen (größter Abstand zuerst); reicht ein Buch in beide
Richtungen, zählt der kleinere Abstand, bei Gleichstand der nach oben. Danach
Leihbuch vor Kaufbuch, dann Titel.

Das Raster der Seite baut `baue_tabelle` in `app/aenderungsliste.py`: Titel
nur an der obersten Stelle eines Buchs im Fach, je Buch eine Zelle über
seine Zeilen (die kürzere Seite gestreckt), Kästen desselben Buchs hängen
über Abschnitte zusammen, Einrückung je Fach und Spalte nur dort, wo ein Buch
getrennt steht, und Gruppen aus Abschnitten mit gleichem Wert im vorderen
Kriterium (die Mitte zeigt ihn fett, das andere Kriterium grau; ausgerichtet
von `verteile` in `app/static/mittelspalte.js`). Entschieden wird jeder
Antrag für sich, im Buchmenü, das ein Klick auf seine Jahrgangszeile öffnet.

Auf `Fächer & Jahrgang` stehen dafür hinter „Einführung“ und hinter
„Ausmusterung nach Schuljahr“ je vier Spalten:

| Spalte | Inhalt |
|--------|--------|
| `Antrag Einführung` / `Antrag Ausmusterung` | `genehmigt` oder `abgelehnt`; leer ist offen |
| `… Signatur`, `… Datum` | wer wann entschieden hat (bis 2026-11-04 `… Kürzel`) |
| `Begründung Einführung` / `Begründung Ausmusterung` | Freitext je Antrag (seit 2026-11-06) |

Bis 2026-11-06 gab es **eine** Spalte `Begründung` für beide Anträge der
Zeile. Sie war zu dem Zeitpunkt überall leer; sie wird nicht mehr gelesen und
fällt beim nächsten Speichern weg. Die Änderungsliste speichert die Begründung
beim Antrag, zu dem sie gehört. Die `Bemerkung` auf `Buchreihen` (je
Buchreihe) und die Bemerkungen auf `Fächer & Jahrgang` sind davon unberührt.

Seit 2026-12-04 hat jede Planungszeile **zwei** Bemerkungen: `Einführung
Bemerkung` direkt hinter `Einführung` und `Ausmusterung Bemerkung` direkt
hinter `Ausmusterung nach Schuljahr`; im Buchmenü stehen sie genauso je
hinter ihrem Schuljahr. Bis dahin gab es eine Spalte `Bemerkung` am Ende der
Zeile. Eine ältere Datei wird gelesen, als stünde ihr Text bei der
Einführung - bei der Ausmusterung nur, wenn die Zeile allein eine
Ausmusterung hat (`mappe.py::_alte_bemerkung`); beim nächsten Speichern fällt
die alte Spalte weg. Schaltet man im Menü „leihbar“ um und die Zeile wird
geteilt, zieht die Bemerkung zur Ausmusterung mit der Ausmusterung in die
neue Zeile.

* **Entschieden wird mit Signatur.** Die Signatur ist der IServ-Name dessen,
  der angemeldet ist, das Datum ist heute - beides kommt nicht aus dem Browser
  (`api_antrag`). „Zurücksetzen“ macht den Antrag wieder offen. Eine ältere
  Datei mit `… Kürzel` wird gelesen und bekommt beim nächsten Speichern die
  neuen Überschriften (`_ALTE_KOEPFE` in `mappe.py`), ebenso `Kürzel`/`Datum`
  der Fachkonferenzleitung, die seitdem `Fachlistenbestätigung Kürzel`/`…
  Datum` heißen. `Rücklage` hat eine Spalte `Signatur` für den, der den Status
  ändert; gesetzt wird sie noch nicht, was dort steht, bleibt.
* **Die Entscheidung gilt dem, worüber entschieden wurde.** Ändert sich das
  Schuljahr oder „leihbar“ der Zeile (seit 2026-10-30) - im Planungsmenü oder
  in Excel -, fällt sie beim nächsten Speichern weg (`_neue_zeile`), die
  Begründung bleibt. Ein anderer Jahrgang ist ohnehin eine andere Zeile. Jede
  andere Eintragung (Bemerkung, „Liste bestätigen“, Abgleich) lässt sie
  stehen. „2027/28“ und „2027/2028“ sind dasselbe Schuljahr.
* **„Abgelehnt“ ändert nichts von selbst.** Das Buch bleibt geplant, bis
  jemand die Planung im Menü ändert; die Entscheidung ist ein Vermerk, keine
  Löschung. Die Bücherlisten und PDFs bleiben, wie sie sind.
* Was in `Antrag …` weder `genehmigt` noch `abgelehnt` heißt, bleibt in der
  Datei stehen und gilt als offen. Eine Datei ohne die Spalten liest sich als
  „alles offen“ und bekommt sie beim nächsten Speichern.

Das Planungsmenü zeigt die Entscheidungen unter der Zeile, über die ganze
Breite und nur zum Lesen: „Einführung [genehmigt] durch MÜ am 12.10.2026.
Begründung: …“, je Antrag eine Zeile mit seiner Begründung; ein offener
Antrag steht dort nur, wenn er begründet ist. Was das Programm beim Anlegen
aus IServ genehmigt hat (Signatur „System“, Einführung wie Ausmusterung),
steht dort nur, wenn der Antrag auf der Änderungsliste stünde (Einführung ab
diesem Schuljahr, Ausmusterung nach dem Vorjahr oder später); die Anmerkungen
der PDFs lassen es immer aus (`vom_system_entschieden`, Vorgabe vom 2026-12-04). Die Zeile ist in zwei Hälften hinterlegt - oben nach dem
Antrag auf Einführung, unten nach dem auf Ausmusterung: genehmigt in der Farbe
ihres Status, offen weiß, abgelehnt grau überdeckt.

## Die Tabelle der Fach-Ansicht

Neu gefasst am 2026-11-06: die Regeln stehen hier in der Reihenfolge, in der
sie vorgegeben wurden; frühere Entscheidungen sind nur noch genannt, wo sie
etwas erklären. „Dieses Schuljahr“ (SJ) ist das ausgewählte - vorerst das
laufende (`stand.schuljahr`), später in den Einstellungen wählbar. Die Farben
rechnet `farben.py`, den Vergleich mit IServ `vergleich.py`, den Zusatz
`zusatz.py`, die Sortierung `static/sortieren.js`.

### Spalten

Titel, Leihbar, Jahrgang, Verlag, ISBN, Neupreis, Leihgebühr, Rücklagen -
„Rücklagen“ nur, wenn in der Tabelle mindestens eine steht. Hat eine
Buchreihe leihbare und nicht leihbare Jahrgänge, bestehen Leihbar und
Jahrgang aus zwei übereinanderliegenden Teilzellen: alle leihbaren Jahrgänge
in der einen, alle nicht leihbaren in der anderen.

### Sortierung

Eine Liste von Sortierebenen (Tabellen mit `data-ebenen`), zu Beginn Jahrgang
aufsteigend, dann ISBN aufsteigend. Ein Klick auf eine Überschrift setzt ihre
Spalte an die erste Stelle; die übrigen rücken um eine nach hinten und
behalten ihre Richtung. Stand sie schon vorn, kehrt sich ihre Richtung um,
sonst behält sie ihre letzte (noch keine: aufsteigend).

| Spalte | sortiert |
|--------|----------|
| Titel, Verlag | alphabetisch |
| Leihbar | nur leihbar, beides, nur nicht leihbar |
| Jahrgang | alle Jahrgänge der Zeile (leihbar oder nicht), Zahl für Zahl: der kleinste gegen den kleinsten, bei Gleichstand der zweitkleinste; wer keinen zweiten hat, steht vor einem mit zweitem |
| ISBN | nach Zahl, ein „X“ am Ende zählt als 10, Platzhalter nach den gültigen |
| Neupreis, Leihgebühr, Rücklagen | nach Zahl |

Danach wird innerhalb jedes Buches sortiert:

* die **zwei Teilzellen** nach Leihbar und Jahrgang in der Reihenfolge und
  Richtung, die beide in den Sortierebenen haben (ohne eigene Ebene zählt
  Leihbar aufsteigend); nach Jahrgang die Teilzelle mit den kleineren
  Jahrgängen zuerst, absteigend umgekehrt. Bis 2026-11-06 entschied nur die
  vordere der beiden, bei Gleichstand immer leihbar zuerst.
* die **Jahrgänge einer Zelle** nach der Richtung der Jahrgangsebene, auch
  wenn sie nicht vorn steht - absteigend steht „9, 7, 5“ da (seit
  2026-11-06; jeder Wert ist ein `.jahrgangswert` mit `data-jahrgang`).

Der Server liefert die Anfangsreihenfolge schon so (`_fach_reihenfolge`,
`Markierung.teilzeilen`); das Skript ordnet bei jedem Klick neu und setzt den
Strich vorn aus den `data-farben` der Werte in der neuen Lesefolge.

### Welche Buchreihen und Jahrgänge dastehen

Die Tabelle eines Fachs zeigt jede Buchreihe, die IServ im ausgewählten
Schuljahr in den Bücherlisten des Fachs führt, und jede, die laut
Planungsdatei im Fach im Vorjahr lief, im ausgewählten Schuljahr läuft oder
später laufen soll. Der Status der Einführung ist dabei egal: auch eine
abgelehnte Einführung steht da (grau). Ob eine Buchreihe läuft, richtet sich
nach den Ausmusterungen mit ihrem Status - eine abgelehnte findet nicht
statt, das Buch läuft weiter (`ohne_abgelehnte_ausmusterungen`). Das gilt je
Fach und Jahrgang (`Vergleich.gezeigte_paare`, `gruppen_nach_fach_aus_datei`):
in der Zeile stehen nur die Jahrgänge, für die es im Fach zutrifft. Was vor
dem Vorjahr endete, steht nicht mehr da (außer IServ führt es noch).

**IServ kennt kein Fach je Jahrgang** (Entscheidung 2026-11-06): eine
Jahrgangsliste führt die Buchreihe, und die Fächer der Buchreihe gelten für
jeden ihrer Jahrgänge. Führt Physik ein Buch in Jg. 9 und 10, Mathe nur in 10,
liest sich IServ auch als (Mathe, 9). Führt IServ eine Buchreihe in einem
Jahrgang, den die Planungsdatei für ein Fach nicht vorsieht (weder im Vorjahr,
noch in diesem oder einem späteren Schuljahr), wohl aber für ein anderes, steht
der Jahrgang in diesem Fach weder da noch ist er markiert. Verglichen wird
deshalb je Jahrgang (`Abweichung.iserv_jahrgaenge`, Modulkopf von
`vergleich.py`). Eine aus IServ übernommene Zeile wie (Mathe, 9) ist in der
Datei eingeführt und lässt sich im Menü nicht löschen - nur ausmustern, oder
in Excel löschen. Ob die Buchreihe die richtigen Fächer hat, prüft die
Fach-Ansicht nicht.

Bis 2026-11-04 standen ganz ausgemusterte Leihbücher in einer eigenen
Tabelle „Ausmusterungen zu diesem Schuljahr“ unter der Liste; die gibt es
nicht mehr.

### Zusatz hinter dem Jahrgang

Je Eintrag (Fach, Jahrgang, leihbar) und Planungszeile die zeitlich nächsten
Ereignisse, in dieser Reihenfolge: Ausmusterung nach dem Vorjahr (nur offen),
Einführung zu diesem Schuljahr (nur offen), Ausmusterung nach diesem Schuljahr, Einführung zum nächsten, Ausmusterung
nach dem nächsten, … **Ein abgelehnter Antrag zählt immer**, gleich zu welchem
Schuljahr (Vorgabe vom 2026-12-29; in den PDFs nur ab den beiden ersten).
Sonst zählt Früheres nie: ein alter Eintrag ohne Entscheidung gilt als
vollzogen. Eine Zeile ohne Einführung gilt als längst eingeführt.

Der Zusatz ist **schwarz**, samt Klammern und gleich welche Schrift Jahrgang
oder Zeile haben (`jahreszusatz`). Nur das Jahr eines abgelehnten Antrags ist
samt „ab“, „bis“ oder „von“ grau und durchgestrichen (`Teil.farbe`; Vorgabe
vom 2026-12-29).

| Ereignisse | Zusatz |
|------------|--------|
| ein ASJ | `bis ASJ` |
| ESJ, dann ASJ, ESJ = ASJ und beide genehmigt | `ESJ` |
| ESJ, dann ASJ, sonst | `von ESJ bis ASJ` |
| ein ESJ | `ab ESJ` |

Die Ergebnisse stehen durch „, “ getrennt in einer Klammer hinter dem
Jahrgang (bis 2026-11-04 „; “); ohne Ergebnis kein Zusatz. Im Ergebnis gleicht
das der Tabelle vom 2026-10-31 mit ihren Ausnahmen; neu ist nur eine
Ausmusterung vor der Einführung (aus Excel): `bis ASJ, ab ESJ`. So hat jeder
Antrag, über den noch zu entscheiden ist oder der abgelehnt wurde, ein Jahr
mit Kasten.

An jeder Jahreszahl, deren Antrag offen oder abgelehnt ist, hängt ein Kasten
(`zusatzantrag` in `app.css`): oben die Art („Einführung“/„Ausmusterung“),
unten der Status, beide mit der Jahreszahl in einem Rahmen. Rahmen und beide
Kästen sind rot bei Ablehnung, grau bei offen; die Jahreszahl ist bei
Ablehnung grau. Ein genehmigter Antrag hat keinen Kasten; ein Antrag, über
den nicht zu entscheiden ist (`zu_entscheidende_antraege`), auch nicht. Der
Rahmen ist 2 px dick (ganze Pixel sind scharf); die beiden kleinen Kästen
reichen bis an seine Außenkante und haben außen denselben Radius. Zwischen
zwei Kästen nach einem Umbruch bleiben 4 px; ebenso weit steht ein Kasten von
der Zeilengrenze (bzw. der gestrichelten Linie zwischen zwei Teilzellen) ab:
Zelle und Teilzelle mit Kasten tragen `mit-antrag` und haben dort 2 px statt
8 px Zellrand.

**Verkehrt herum:** Eine Ausmusterung vor der Einführung (ASJ < ESJ) lässt
sich im Menü nicht eintragen. Steht sie in Excel, nennt die Seite die Stellen
beim Laden im Fehlermenü (`verkehrte_zeitraeume` in `app/planungsansicht.py`).

### Schrift: die Planung

Die Jahrgangszahl färbt sich nach den zeitlich nächsten offenen oder
genehmigten Ereignissen, je Eintrag (also je leihbar bzw. nicht leihbar):

| Ereignis | Schrift |
|----------|---------|
| Ausmusterung nach dem Vorjahr | rot |
| Ausmusterung nach diesem Schuljahr oder später | rot, mit Grau gemischt |
| Einführung zu diesem Schuljahr | blau |
| Einführung zu einem späteren Schuljahr | blau, mit Grau gemischt |

Durchgestrichen ist nur Abgelehntes. Die Jahreszahlen dahinter haben diese
Farben nicht („Zusatz hinter dem Jahrgang“).

Trifft mehreres zu, färbt das zeitlich nächste Ereignis, bis IServ es
umgesetzt hat - dann das nächste (Entscheidung 2026-11-05). Umgesetzt ist
eine Einführung, wenn die Bücherliste des Jahrgangs das Buch mit dem
richtigen Häkchen führt und der Buchreihe der Jahrgang zugewiesen ist; eine
Ausmusterung, wenn die Bücherliste es nicht mehr führt - je Jahrgang, das
Fach zählt nicht. Ein Ereignis nach diesem Schuljahr kann IServ noch nicht
umsetzen. Gibt es nur ein Ereignis, färbt es immer: nach dem Vorjahr
ausgemustert und nichts danach bleibt rot.

**Die Zeile** (Titel, Leihbar, Verlag, ISBN, Preise; nicht Jahrgang und
Rücklagen) trägt die Schrift des **Fachs**, über alle seine Jahrgänge
(`Markierung.zeilenschrift`, `_fachfarbe`; Vorgabe vom 2026-12-29):

| Schrift | wenn für alle Jahrgänge des Fachs … |
|---------|-------------------------------------|
| blau | die Zahl blau ist; die erste Einführung entscheidet, ob mit Grau gemischt |
| rot | eine Ausmusterung geplant ist, nach der sie nicht weiterlaufen; die letzte entscheidet, ob mit Grau gemischt |
| grau, durchgestrichen | es nur abgelehnte Einführungen gibt |
| keine | sonst, also auch, wenn nur für einen keine Ausmusterung geplant ist |

Gibt es nur abgelehnte Anträge und das Buch läuft nicht, ist die Zahl grau
und durchgestrichen (`_Plan.grau`, `Wert.durch`) - in jeder Bücherliste, auch
am Fach der Verlags-Ansicht (Vorgabe vom 2026-12-18; bis dahin war nur die
Jahrgangsliste durchgestrichen). Eine abgelehnte Ausmusterung bei einem Buch, das läuft, färbt
nicht. **Unlogisches darf gefärbt werden** (Entscheidung 2026-11-05): es fällt
nur der abgelehnte Antrag selbst weg. Wird eine Einführung abgelehnt, färbt
die Ausmusterung derselben Zeile trotzdem rot (`_Zeilen.nur_ausmusterung`);
das richtet später das Mit-Ablehnen zusammengehöriger Anträge
(`docs/roadmap.md`).

**Was erst später wirkt, ist mit Grau gemischt** (`-spaeter`, Vorgabe vom
2026-12-24), an Schrift und Strich vorn wie am Hintergrund: aktuell sind nur
eine Einführung zum ausgewählten Schuljahr und eine Ausmusterung nach dem
Vorjahr (`Wert.farbe`). Rein grau bleibt, was nicht gilt.

### Hintergrund: ganz neu, ganz weg

Der Hintergrund gilt der **ganzen Buchreihe**, über alle Jahrgänge und Fächer
(Vorgabe vom 2026-12-24) - in jeder Bücherliste derselbe. Geprüft einmal für
die Buchreihe und einmal für jede Teilzeile (leihbar, nicht leihbar):

| Im vorigen Schuljahr … | und dann … | Hintergrund |
|------------------------|------------|-------------|
| gab es sie noch nicht | wird sie zum ausgewählten oder einem späteren Schuljahr eingeführt | blau |
| gab es sie | ist sie nach dem letzten geplanten Ereignis weg | rot |
| gab es sie | ist sie nach dem letzten geplanten Ereignis da, auch nach einer Lücke | keiner |
| gab es sie nicht | gibt es nur abgelehnte Einführungen | grau |

(Vorgabe vom 2026-12-29.) Neu zu diesem Schuljahr und später ausgemustert ist
also blau, bis das Schuljahr wechselt. Weg ist sie erst, wenn sie in keinem
Jahrgang und Fach mehr läuft; löst eines das andere lückenlos ab, läuft sie
weiter (`_ganz`, `_vereinigt`).

**Wirkt es erst später, ist die Farbe mit Grau gemischt** (`-spaeter`): blau,
wenn die erste Einführung nach dem ausgewählten Schuljahr liegt; rot, wenn die
letzte Ausmusterung nach diesem Schuljahr oder später liegt („nach dem
Vorjahr“ wirkt jetzt). Offene Anträge zählen mit, abgelehnte nicht. Wie weit
IServ ist, zählt nicht. Beim Wechsel auf ein Kaufbuch, das danach bleibt, ist
die Leihbuch-Teilzeile rot, die Kaufbuch-Teilzeile blau, die Zeile ohne
Hintergrund.

### Markierung: der Vergleich mit IServ

Helle Hinterlegung des Texts mit einem Strich in der Farbe; die Spalten
Leihbar und Rücklagen werden nie markiert. **Der Strich oben betrifft immer
die Buchreihe, der unten die Bücherliste des Jahrgangs** (Entscheidung
2026-12-18). Einzige Ausnahme: Geht eine Buchreihe nur vorübergehend, haben
ihre Felder nur den Strich unten - sie ist aus den Bücherlisten zu nehmen, an
ihr selbst ist nichts zu tun. Geht sie ganz, haben die Felder beide: aus den
Bücherlisten nehmen, und an sich wäre sie auszumustern (gelöscht wird eine
Buchreihe in IServ nie, deshalb vergleicht nichts darauf). Aus der
Planungsdatei zählen nur genehmigte Anträge
(`entschiedener_stand`, Entscheidung 2026-11-05): eine Ausmusterung nach dem
Vorjahr gilt erst, wenn sie genehmigt ist, eine Einführung zu diesem Schuljahr
ebenso; abgelehnte Einführungen gelten nie, ältere Anträge gelten als
vollzogen, spätere werden noch nicht verglichen.

Für jede Buchreihe, in IServ oder in der Datei:

* **ISBN nur in IServ**, die Datei kennt sie nicht: jedes Feld (außer Leihbar
  und Rücklagen) rot mit Strich oben, auch der Jahrgang (seit 2026-11-06; bis
  dahin hatte er beide Striche); hinter dem Titel unmarkiert „nur in IServ“
  (ohne Menü).
* **Titel, Verlag, Neupreis, Leihgebühr** einzeln: weicht der Wert ab, ist er
  gelb mit Strich oben (bis 2026-12-18 unten); gezeigt wird der der Datei, im
  Tooltip der aus IServ.
  Verglichen wird mit der Buchreihe im Inventar, auch wenn sie in keiner
  Bücherliste steht (Variante B, Entscheidung 2026-11-04).

Für jede Buchreihe, die IServ hat oder die die Datei für dieses Schuljahr
vorsieht:

* **Soll laufen, gibt es in IServ aber nicht** (keine Buchreihe im Inventar;
  ist das Inventar nicht zu bekommen, gilt sie als neu): jedes Feld blau mit
  Strich oben (bis 2026-12-18 unten), der Jahrgang mit beiden Strichen.
* **IServ führt sie in den Bücherlisten, sie soll dieses Schuljahr aber in
  keinem Jahrgang laufen** und die Datei kennt sie: jedes Feld rot mit Strich
  unten, dazu oben, wenn sie nicht wieder eingeführt werden soll - keine
  genehmigte Einführung kommt (seit 2026-11-06; bis dahin hielt auch eine
  offene den Strich oben auf, `Markierung.reihe_weg`).

Nur am Jahrgang, wenn die ISBN auf beiden Seiten ist:

* **Soll im Jahrgang laufen, die Bücherliste des Jahrgangs führt sie aber
  nicht** (für kein Fach) oder mit dem anderen Häkchen: blau mit Strich unten,
  dazu oben, wenn der Jahrgang auch an der Buchreihe fehlt. Fehlt er nur an
  der Buchreihe, ist nichts markiert - der Strich oben kommt nur zusammen mit
  dem unten (seit 2026-11-06). Zu viele Jahrgänge an der Buchreihe schaden
  nicht. Die Zuweisung kommt aus `series_data.gradesFlat` der Bücherlisten;
  für Bücher ohne sie holt die Fach-Ansicht einmal das Inventar
  (`client.series.get_all()`); ist es nicht zu bekommen, wird die Buchreihe
  nicht verglichen.
* **Die Bücherliste des Jahrgangs führt sie, laut Datei läuft sie in dem
  Jahrgang aber in keinem Fach** (wohl aber in anderen Jahrgängen): rot mit
  Strich unten, in jedem Fach der Buchreihe. Bei einer Ausmusterung darf der
  Jahrgang an der Buchreihe stehen bleiben. Führt die Datei das Fach im
  Jahrgang mit dem anderen Häkchen, ist der IServ-Eintrag dort ebenfalls rot
  (ein Wechsel).

Mit IServ verglichen wird nur, was in diesem Schuljahr gilt: eine Einführung
„ab 2027/2028“ ist blau geschrieben, aber nicht markiert.

### Strich vorn

Er zeigt die Schriftfarben der Jahrgänge (blau, rot), Grau für eine abgelehnte
Einführung und Gelb für abweichende Felder. Gelb steht allein vorn oder, wenn es
auch andere Farben gibt, als zweiter Strich rechts daneben. Blau, Grau und
Rot teilen sich den Strich in gleich hohe Abschnitte, je vorkommender Farbe
einer, in der Reihenfolge, in der sie beim Lesen auftauchen: erst die obere
Teilzeile Jahrgang für Jahrgang, je Jahrgang die Zahl, dann die Jahreszahlen
des Zusatzes, dann die untere (`Markierung.strich_planung`, `strich_stil()`;
im Browser `sortierStrichStil`). Grau ist eine graue Jahrgangszahl oder eine
Jahreszahl einer abgelehnten Einführung - eine Ablehnung, die in der Zeile
nicht zu sehen ist, färbt nicht; ein offener Antrag und eine abgelehnte
Ausmusterung auch nicht. Die IServ-Markierungen gehen nicht
in den Strich ein. Ändert die Sortierung die Lesefolge, ändert sich der Strich
mit.

### Tooltips

„Buchreihe“ steht wörtlich da, nicht der Titel. `<JG>` ist „Jahrgang 5“ oder
„Jahrgänge 5, 7-8“ (`jahrgaenge_text`). Die Zeile: „Buchreihe bearbeiten“
(sie ist der Knopf fürs Buchmenü).

Titel, Verlag, ISBN, Neupreis, Leihgebühr:

| Markierung | Tooltip |
|------------|---------|
| gelb | „Bisher: <IServ-Wert>“ |
| blau | „Buchreihe muss in IServ angelegt werden“ |
| rot, mit „nur in IServ“ | „Buchreihe existiert nur in IServ“ ⏎ „Buchreihe ist aus <Bücherliste/Bücherlisten> für <JG> zu entfernen“ |
| rot, ohne „nur in IServ“ | „Buchreihe wird [vorübergehend ]ausgemustert“ ⏎ „Buchreihe ist aus <Bücherliste/Bücherlisten> für <JG> zu entfernen“ - „vorübergehend“ nur ohne Strich oben |
| rot, die Datei plant sie nur mit einer noch nicht genehmigten Einführung, IServ führt sie schon | statt beider Zeilen: „IServ führt Buchreihe bereits, obwohl die Einführung noch nicht genehmigt ist.“ |

`<JG>` sind dort alle rot markierten Jahrgänge der Zeile (`Markierung.entfernen`).

Eine genehmigte oder abgelehnte Jahreszahl im Zusatz: „<Einführung/
Ausmusterung> der Buchreihe in <JG> <genehmigt/abgelehnt>“ ⏎ „am <Datum>“ ⏎
„durch <Signatur>“ ⏎ „Begründung: <Begründung>“, jede Zeile nur, soweit
bekannt. Eine offene hat keinen.

Der Jahrgang, je Aussage eine Zeile, erst die Schrift, dann IServ
(`_schrift_hinweis`, `_iserv_hinweise`):

| was | Tooltip |
|-----|---------|
| rot (nach dem Vorjahr) | „Ausmusterung der Buchreihe in <JG>[ beantragt]“ |
| blau | „Einführung der Buchreihe in <JG>[ für ESJ][ beantragt]“ - „für ESJ“, wenn ESJ nach dem ausgewählten Schuljahr liegt |
| rot | „Ausmusterung der Buchreihe in <JG> nach ASJ[ beantragt]“ |
| grau | „Einführung der Buchreihe in <JG>[ für ESJ] abgelehnt“ ⏎ „am …“ ⏎ „durch …“ - die zeitlich nächste abgelehnte; „für ESJ“, wenn sie nicht zum ausgewählten Schuljahr war |
| rot markiert (Strich egal) | „Buchreihe ist aus Bücherliste für <JG> zu entfernen“ |
| blau, Strich oben | „<JG> ist der Buchreihe hinzuzufügen“ |
| blau, Strich unten | „Buchreihe ist Bücherliste für <JG> hinzuzufügen“ |
| rot in der einen, blau in der anderen Teilzeile | statt der drei: „Buchreihe ist in Bücherliste für <JG> auf <leihbar/nicht leihbar> zu setzen“ |

„beantragt“ hängt an, solange der Antrag, der die Farbe gibt, offen ist. Bis
2026-11-06 hieß es „… in IServ zu entfernen“, und ein roter Strich oben am
Jahrgang hatte die eigene Zeile „Jahrgang N ist aus der Buchreihe zu
entfernen“.

`markierung(stand, buch, abweichung, im=…, nach=…)`: `im` wählt die Einträge der
Zeile, `nach` die Wertspalte (`jahrgang` oder `fach`). Die Fach-Ansicht ruft es
mit `im_fach`, die Verlags-Ansicht über `verlag_markierung` (nächster
Abschnitt), die Jahrgangs-Ansicht mit `nach=fach` („Die Tabelle der
Jahrgangs-Ansicht“). `strich("iserv")` gibt den Strich einer Ansicht mit
Schwerpunkt IServ.

## Die Tabelle der Verlags-Ansicht

Seit 2026-12-11 sieht die Seite eines Verlags (`/buecherliste/verlag/<Name>`),
sobald es die Planungsdatei gibt, aus wie die eines Fachs: das **Fach** ist dort,
was in der Fach-Ansicht der Jahrgang ist. Alle Regeln der Fach-Ansicht
(„Schrift“, „Hintergrund“, „Markierung“, „Strich vorn“, „Tooltips“, Zusatz und
Antragskästen) gelten unverändert; hier steht nur, was die Verlags-Ansicht
anders oder zusätzlich macht. Ohne Datei bleibt die alte Tabelle aus IServ.
Gerechnet wird in `farben.verlag_markierung`, die Zeilen baut
`gruppen_nach_verlag_aus_datei` (`app/buecherlisten.py`), die Vorlage
`verlagzeile` (`buecherliste_gruppe.html`).

### Zeilen und Teilzeilen

Eine Zeile ist eine Buchreihe. Welche dastehen, entscheidet dieselbe Regel wie
in jedem Fach (`Vergleich.gezeigte_paare`), unter dem Verlag der Datei; dazu
Bücher, die nur IServ in einem Fach führt - unter dem Verlag aus IServ, wenn die
Datei das Buch nicht kennt. Führt IServ einen anderen Verlag als die Datei, steht
das Buch unter dem der Datei, mit „Verlag in IServ: …“ unter dem Titel.

Jede Zeile hat **je Fach eine Teilzeile**, und die teilt sich, wenn nötig, in
leihbar und nicht leihbar: Das **Fach steht einmal da** und reicht über seine
Unterzeilen; die Spalten Leihbar und Jahrgang haben je „leihbar“ eine Unterzeile
mit Häkchen und den Jahrgängen dieses Fachs mit diesem „leihbar“, gleich hoch
(`gleicheTeilzeilenAn`; die Zelle des Fachs ist so hoch wie ihre Unterzeilen
zusammen, `data-umfasst`). So bleibt, welcher Jahrgang zu welchem Fach gehört
und woran ein Antrag hängt.
Jede Teilzeile wird wie in der Fach-Ansicht gerechnet (`markierung` mit
`im_fach`, Zusatz und Antragskästen je Jahrgang); was der ganzen Buchreihe gilt
(Hintergrund der Zeile, ganz markierte Zeile, gelbe Felder, „nur in IServ“),
rechnet ein Durchgang über alle Einträge.

### Spalten

Titel, **Fach**, Leihbar, Jahrgang, ISBN, Neupreis, Leihgebühr - ohne Verlag
(er steht in der Überschrift) und **ohne Rücklagen**: eine Rücklage gehört einer
Fachschaft und steht in der Fach-Ansicht, wo sie auch eingetragen wird.

### Fach: Schrift

Das Fach hat die Farbe, die in der Fach-Ansicht seine Zeile hat („Schrift: die
Planung“): blau ab der ersten Einführung, rot nach der letzten Ausmusterung,
sonst neutral - dann färben nur die Jahrgänge einzeln. Der
Tooltip fasst die Jahrgänge zusammen: „Einführung der Buchreihe in Mathe
(Jahrgänge 9-10) für 2027/2028 beantragt“.

### Fach: Markierung

IServ nennt der Buchreihe Fächer (`subjectsFlat`). Verglichen wird, anders als
beim Jahrgang, **je Fach** gegen den entschiedenen Stand
(`entschiedener_stand`): welche Fächer die Datei dieses Schuljahr führt, gegen
die, die IServ nennt (`Abweichung.iserv_faecher`):

| Fall | Markierung | Tooltip |
|------|------------|---------|
| die Datei führt das Fach, IServ nennt es nicht | blau | „Fach <F> ist der Buchreihe hinzuzufügen“ - gibt es die Buchreihe in IServ noch nicht: „Buchreihe muss in IServ angelegt werden“ |
| IServ nennt das Fach, die Datei führt es nicht mehr, die Buchreihe aber in einem anderen Fach | rot | „Fach <F> ist aus der Buchreihe zu entfernen“ |

Rot ist ein Fach nur, solange die Buchreihe im gewählten Schuljahr **noch
läuft**, nur nicht mehr in diesem Fach. Läuft sie in keinem Fach mehr, bleiben
ihre Fächer in IServ, wie sie sind: kein Fach ist markiert, und die Jahrgänge
sagen mit ihrem Strich oben, dass die Buchreihe ganz geht.

Ein Fach gehört der Buchreihe, nicht einer Bücherliste: sein Strich ist **immer
nur oben** (`Wert.striche`). Ein rotes Fach, das die Datei nicht mehr kennt,
steht als Teilzeile da, mit allen Jahrgängen, die IServ in dem Fach führt; die
Jahrgänge folgen ihrer eigenen Regel (rot ist nur, was die Datei in **keinem**
Fach führt). Ein Buch ohne Fach in IServ (`(ohne Fach)`) nennt keines, ein
solches Fach ist also nie rot. Eine Einführung, die noch nicht genehmigt ist,
färbt die Schrift, markiert aber nicht - wie beim Jahrgang.

### Hintergrund

Wie in der Fach-Ansicht: die Zeile nach der ganzen Buchreihe, **die
Unterzeile** (Fach, leihbar) nach allen Einträgen mit ihrem „leihbar“, über
alle Fächer. Mathe ganz neu und Physik ganz weg: nichts ist hinterlegt, das
zeigt die Schrift.

### Strich vorn

Wie in der Fach-Ansicht die Schriftfarben (nicht IServ): ein gleich hoher
Abschnitt je Farbe in Lesefolge - jetzt Teilzeile für Teilzeile erst das Fach,
dann die Jahrgänge, dann die Jahreszahlen. Gelb daneben, wenn ein Feld
abweicht. Ändert die Sortierung die Lesefolge, ändert sich der Strich
(`sortierLesefolge` in `static/sortieren.js`).

### Sortierung

Sortierebenen wie in der Fach-Ansicht, zu Beginn **Fach, Jahrgang, ISBN**
aufsteigend; ein Klick setzt die Spalte nach vorn, ein zweiter kehrt sie um.

| Spalte | sortiert |
|--------|----------|
| Fach | alle Fächer der Zeile, ohne Beachtung der Schreibweise: das alphabetisch erste gegen das erste, bei Gleichstand das zweite; wer keines mehr hat, steht vor einem mit weiterem (`fachliste`) |
| Jahrgang, ISBN, Leihbar, Preise | wie in der Fach-Ansicht |

Jede Zeile ist **eine Buchreihe** und in ihre **Fächer** unterteilt, jedes Fach
wenn nötig in leihbar und nicht leihbar. **Jedes Fach bleibt ein Block** (seine
Zelle steht einmal). Dieselben Ebenen ordnen auch die Zeilen innerhalb der
Buchreihe, in ihrer Reihenfolge und Richtung (`sortierTeilzeilenFolge`):

1. die Fächer als Blöcke - nach Fach alphabetisch; nach Leihbar wie die Zeilen
   über alle Teilzeilen des Fachs (nur leihbar, beides, nur Kaufbuch); nach
   Jahrgang über alle seine Jahrgänge;
2. darin die Teilzeilen des Fachs nach Leihbar und Jahrgang wie in der
   Fach-Ansicht.

Ein Kriterium ohne eigene Ebene zählt zuletzt, aufsteigend. Beispiel (Mathe
leihbar 5, 6 und Kaufbuch 11, Physik leihbar 8, Chemie Kaufbuch 7): nach
Jahrgang Mathe (5, 6 vor 11), Chemie, Physik; nach Leihbar Physik, Mathe
(leihbar vor Kaufbuch), Chemie. Die Jahrgänge einer Zelle folgen der Richtung
der Jahrgangsebene. Der Server liefert dieselbe Anfangsreihenfolge
(`_verlag_reihenfolge`, `farben._verlag_teilzeilen_folge`).

### Die PDF

Die PDF eines Verlags folgt derselben Form (Vorgabe vom 2026-12-12): eine
Tabelle, eine Zeile je Buchreihe, Fach, Leihbar und Jahrgang in Teilzeilen,
das Fach einmal über seinen. Ohne „IServ-Stand benutzen“ kommt sie aus dieser
Datei, mit allen Jahrgängen dieses und späterer Schuljahre samt Jahreszahlen
(`app/planungsdruck.py`, `verlag_tabellen`), mit IServ-Stand aus IServ, wie es
ist. Markierungen gegen IServ und Rücklagen hat sie nicht.

### Das Buchmenü des Verlags (Vorgabe vom 2026-12-14)

Ein Klick auf eine Buchreihe der Datei öffnet „Buchreihe bearbeiten“ mit zwei
Blöcken: der **Buchreihe** wie im Fach-Menü (ISBN, Titel, Verlag, Preise,
Bemerkung) und der **Verfügbarkeit beim Verlag** (siehe unten). Gespeichert
wird mit `POST /api/buchplanung/buchreihe`. Jahrgänge, Rücklagen und „Buchreihe
hinzufügen“ gibt es hier nicht: sie gehören je Fach und werden dort
eingetragen; Anträge entscheidet die Seite „Anträge“. Eine Zeile „nur in IServ“
hat kein Menü. Bis 2026-12-14 ließ sich die Verlags-Seite gar nicht bearbeiten.

Der Verlag hat keine Liste und damit keine Bestätigung: gefragt wird nicht.
Ändert die Verfügbarkeit die Liste eines Fachs in diesem Schuljahr, verfällt
dort die Bestätigung oder das Warten auf Rücklauf ohne Rückfrage
(`halte_bestaetigung`). Hat jemand Buchreihe oder Verfügbarkeit inzwischen
geändert (`vorher`), antwortet der Server mit 409, und die Seite lädt neu - ein
Menü „Unterschiede“ wie im Fach gibt es hier nicht.

## Die Tabelle der Jahrgangs-Ansicht (Vorgabe vom 2026-12-16, Farben vom 2026-12-18)

Die Bücherliste eines Jahrgangs (`/buecherliste/jahrgang/N`) färbt mit Datei
nach einem eigenen Modell (`farben.jahrgangszeile`, `Jahrgangszeile`): **eine
Zeile je Buchreihe**. Teilzeilen hat nur „leihbar“. **Schrift, Hinterlegung
und Markierung sind die des Jahrgangs in der Fach-Ansicht, nur an der ganzen
Zeile** (Vorgabe vom 2026-12-18). Bis dahin hinterlegte die Zeile, was an der
Liste in IServ zu ändern war (blau hinzufügen, rot entfernen, das Häkchen
gelb), und nur das Fach war markiert.

- **Spalten** wie bei IServ: Titel, Fach, Verlag, ISBN, Neupreis, Leihgebühr,
  Leihbar (dazu Rücklagen, wenn es welche gibt). Grundpaket und Wahlbereiche
  sind die aus IServ, verglichen mit den Wahlregeln („Wahlbereiche aus den
  Wahlregeln“).
- **Welche Bücher dastehen:** jedes der IServ-Liste und jedes, das die Datei
  in diesem Jahrgang zeigt (`gezeigte_paare`: auch das genau nach dem Vorjahr
  Ausgemusterte und was erst noch eingeführt wird). Was in der IServ-Liste
  fehlt, steht an der Stelle, an die es nach Status und Wahlregeln gehört;
  unter „Nicht in IServ“ bleibt, was keine hat (Fach ohne Status, kein
  Vorschlag).
- **Fach:** alle Fächer der Buchreihe, auch die, die sie nur in anderen
  Jahrgängen führen. Die stehen grau da (`fach-anderswo`: keine Planung, also
  nicht durchgestrichen und auch ohne den Haken der Schrift grau), mit dem
  Tooltip, in welchen Jahrgängen sie es tun. Jedes Fach hat seine eigene
  Schrift, nicht die der Zeile.
- **Schrift** (ganze Zeile außer Fach und Rücklagen): was mit dem Buch in **dieser
  Bücherliste** geschieht, über alle Fächer und beide „leihbar“
  (`_wert_der_liste`, Vorgabe vom 2026-12-24):
  - blau: es kommt neu in die Liste
  - rot: es verlässt die Liste, kein Fach behält es
  - mit Grau gemischt: erst später
  - grau und durchgestrichen: nur abgelehnte Einführungen

  Führt ein Fach das Buch durchgehend weiter, oder übernimmt eines lückenlos,
  ist die Zeile ungefärbt (`_vereinigt`); die Änderung zeigt dann das Fach.
- **Hintergrund** wie überall („Hintergrund: ganz neu, ganz weg“): der der
  ganzen Buchreihe, nicht nur dieses Jahrgangs. Ist die Zeile nicht
  hinterlegt und hat Leihbar zwei Teilzeilen, sind die hinterlegt wie die
  Teilzeilen der Fach-Ansicht.
- **Markierung** (`_zeilenmarkierung`): was die Fach-Ansicht am Jahrgang und
  an den Feldern der Zeile zeigt, an **jedem Feld** der Zeile (Titel,
  Verlag, ISBN, Preise; nicht Fach, Leihbar und Rücklagen), **die Striche
  zusammengezählt**. Unten steht, was an dieser Bücherliste zu tun ist, oben,
  was an der Buchreihe:

  | Fall | Feld |
  |------|------|
  | Buchreihe in IServ anzulegen und in die Bücherliste einzutragen | blau, oben und unten |
  | Buchreihe anzulegen, in diesem Jahrgang aber erst später | blau, oben |
  | Jahrgang fehlt an der Buchreihe und in der Bücherliste | blau, oben und unten |
  | fehlt nur in der Bücherliste | blau, unten |
  | Bücherliste führt sie, die Datei in diesem Jahrgang nicht | rot, unten |
  | dazu kommt sie nicht in diese Liste zurück | rot, oben und unten |
  | nur in IServ | rot, oben |

  Der Strich oben kommt wie in der Fach-Ansicht nur zusammen mit dem unten,
  außer beim Anlegen und bei „nur in IServ“. Bei Rot misst er sich an dieser
  Liste, nicht an der Buchreihe (Vorgabe vom 2026-12-24): nur unten
  („vorübergehend“) ist die Zeile, wenn eine genehmigte Einführung in diesen
  Jahrgang geplant ist. Der Tooltip nennt erst, was die
  Buchreihe angeht, dann was an der Liste zu tun ist.
- **Gelbe Felder** (Titel, Verlag, Preise lauten in IServ anders): ohne
  Markierung der Zeile gelb mit Strich oben wie in der Fach-Ansicht; ist die
  Zeile markiert, behält das Feld ihre Farbe, und der Strich oben ist gelb -
  steht dort schon einer, ein zweiter darüber (`markierung-dazu-aenderung`).
  Der Tooltip nennt dazu „Bisher: <IServ-Wert>“.
- **Fächer:** ein Fach ist nur mit dem markiert, was an ihm selbst zu tun ist,
  wie in der Verlags-Ansicht: blau, wenn IServ der Buchreihe das Fach nicht
  nennt, rot, wenn es eines nennt, das die Datei nicht mehr führt; immer mit
  Strich oben (Vorgabe vom 2026-12-24).
- **„leihbar“ umstellen:** führt IServ die Buchreihe in der Liste mit dem
  anderen Häkchen, ist nur das Häkchen gelb markiert, das dieses Schuljahr
  gilt, mit dem Strich unten (es gehört der Bücherliste). Gezeigt wird der
  Wert der Datei, der Tooltip nennt den aus IServ. Die Zeile selbst wird
  dafür nicht markiert: eine Buchreihe steht pro Schuljahr in einer
  Jahrgangsliste nur leihbar oder nur nicht leihbar. Der gelbe Strich vorn
  steht dann auch da.
- **Jahreszahlen** (je Planungszeile, wie der Zusatz der Fach-Ansicht) stehen
  hinter dem Titel. Wechselt „leihbar“ über die Jahre, hat Leihbar je Wert
  eine Teilzeile, und die Jahreszahlen stehen dahinter. Pro Schuljahr ist eine
  Buchreihe in einem Jahrgang entweder leihbar oder nicht (das regeln die
  Anträge). Haben die Fächer verschiedene Jahreszahlen, steht vor jeder Gruppe
  ihr Fach. Sie sind schwarz, Abgelehntes grau und
  durchgestrichen; blass ist nur das
  Häkchen einer Teilzeile, die im ausgewählten Schuljahr nicht gilt.
- **Strich vorn:** die Schriftfarben der Zeile und der Fächer dieses
  Jahrgangs, Grau für eine abgelehnte Einführung; gelb daneben, wenn ein Feld
  oder das Häkchen abweicht.
- Mit IServ verglichen wird nur, was im ausgewählten Schuljahr gilt, gegen
  den entschiedenen Stand, wie überall.
- Zu bearbeiten ist hier nichts: geplant wird im Fach.

Die Legende hat „Sport“ als Muster und dieselben drei Gruppen wie Fach und
Verlag; ihr IServ-Vergleich nennt die Aufgaben an der ganzen Zeile mit
eigenen Einträgen. Die erste Gruppe heißt „Planung (Zeile, Fach)“ (in der
Fach-Liste „Planung (Zeile, Jahrgang)“, sonst „Planung (Jahrgang, Fach)“) und hat
dazu das graue Fach „nur in anderen Jahrgängen“; im IServ-Vergleich
steht dazu das gelb markierte Häkchen („leihbar“ umstellen). Die senkrechten
Striche vorn stehen in keiner Legende.

## Die Farblegende und ihre Haken (Vorgabe vom 2026-12-18)

Über jeder farbigen Bücherliste (Fach, Verlag, Übersicht, Jahrgang) steht
die Farblegende mit drei Gruppen: Schrift (in Fach „Zeile, Jahrgang“, in Verlag und
Übersicht „Fach, Jahrgang“, in der Jahrgangsliste „Zeile, Fach“), Buchreihe
(Hinterlegung) und IServ-Vergleich (Markierung; nur, wenn IServ das
Schuljahr kennt). **Jede Gruppe hat einen Haken**, der ihre Farben in der
Tabelle ein- und ausschaltet; was aus ist, steht in der Legende blass da.
Ohne den Haken der Schrift fehlen Schriftfarben, Durchstreichen, das Grau von
„gilt nicht“ und der Strich vorn; ohne den der Buchreihe die Hinterlegung;
ohne den des IServ-Vergleichs die Markierungen und der gelbe Strich vorn. Die
Tooltips bleiben.

| Seite | gesetzt nach dem Programmstart |
|-------|-------------------------------|
| Fach, Verlag | Schrift und Buchreihe |
| Jahrgang | IServ-Vergleich |
| Übersicht | was der Reiter zeigt („Alle“: alles) |

In Fach, Verlag und Jahrgang gilt die Vorauswahl nur nach dem Programmstart:
danach bleibt jeder Haken, wie er gesetzt wurde, auch beim Neuladen und auf
den anderen Seiten - Fach und Verlag gemeinsam, die Jahrgangslisten für
sich - bis zum nächsten Start (`static/farblegende.js`, gespeichert mit dem
Kennzeichen des Starts, `programmstart` in `app/api/gemeinsam.py`). Auf der
Übersicht setzt jeder Reiter die Haken neu (`static/uebersichtsfilter.js`).
Bis 2026-12-18 hatten Fach, Verlag und Jahrgang nur den Haken am
IServ-Vergleich (aus nach dem Start, Entscheidung 2026-12-04).

## Verfügbarkeit beim Verlag: Erscheinen und Auslaufen

Auf `Buchreihen` stehen hinter der Bemerkung `Einführung` (das Schuljahr, zu
dem die Buchreihe erscheint) und `Ausmusterung nach Schuljahr` (das, nach dem
es sie nicht mehr gibt), je mit `… Signatur` und `… Datum` dessen, der sie
eingetragen hat (`Verfuegbarkeit`, `verfuegbarkeit.py`). Eingetragen wird im
Buchmenü des Verlags mit der IServ-Anmeldung als Signatur und dem heutigen
Datum, oder direkt in Excel; ohne Signatur gilt dann „System“.

Daraus folgt für jede Zeile des Buchs in jedem Fach
(`wende_verfuegbarkeit_an`):

| Zeile | Folge | Begründung |
|-------|-------|------------|
| geplante Einführung vor dem Erscheinen | Einführung abgelehnt | „Die Buchreihe erscheint laut Verlag erst zum Schuljahr …“ |
| läuft über das Auslaufen hinaus (ohne oder mit späterer Ausmusterung) | Ausmusterung nach diesem Schuljahr, genehmigt | „Die Buchreihe läuft beim Verlag aus und ist nach dem Schuljahr … nicht mehr erhältlich.“ |
| geplante Einführung nach dem Auslaufen | Einführung abgelehnt | dieselbe |

* Unberührt bleibt Vollzogenes (eine Einführung vor diesem, eine Ausmusterung
  vor dem Vorjahr), eine frühere Ausmusterung und eine Ablehnung, die jemand
  selbst entschieden hat.
* Die Regel läuft beim Lesen (`app/buchplanung.py::im_schuljahr`) und vor
  jedem Speichern (`_aendere`, auch nach dem Abgleich). Ein Eintrag in Excel
  wirkt damit sofort, und was später im Fach geplant wird, fällt ebenso darunter.
* An der Begründung erkennt die Regel, was sie selbst gesetzt hat. Fällt der
  Wert weg oder verschiebt er sich, nimmt sie es zurück und setzt es neu, wo es
  noch gilt. Eine zurückgenommene Ausmusterung läuft danach weiter: was vorher
  dort stand, kennt die Datei nicht mehr.
* Eingegeben wird wie jedes Schuljahr (`2026/27`, `2026/2027`); das Auslaufen
  frühestens nach dem Vorjahr und nicht vor dem Erscheinen. Ein Auslaufen vor
  dem Vorjahr aus Excel mustert nichts aus.
* Eine abgelehnte Einführung zum laufenden Schuljahr ändert die Liste nicht
  (wie jede Ablehnung, siehe „Anträge“) und kostet deshalb keine Bestätigung.
* Das Fach-Menü zeigt die Verfügbarkeit unter „Einführung und Ausmusterung“
  zum Lesen, das Buchmenü des Verlags darunter, was daraus schon folgt.
* Eine neue Datei als Kopie übernimmt die Verfügbarkeit; eine korrigierte ISBN
  nimmt sie mit.

## Status werden gerechnet, nie eingetragen

Kein Status wird gespeichert; jeder folgt aus den eingetragenen Werten
(`modelle.py`). Ein gespeicherter Status könnte den Werten widersprechen, aus
denen er stammt — und niemand wüsste, welcher von beiden recht hat.

| Status | wann |
|--------|------|
| `offen` / `Antrag ausstehend` / `bestätigt` (Fach) | siehe „Eine Fachliste ist ganz oder gar nicht bestätigt" |
| `geplant` / `im Einsatz` / `läuft aus` / `ausgemustert` | aus den beiden Schuljahren der Zeile gegen das Schuljahr der Datei |

## Preise werden nicht bestätigt

Bis 2026-09-24 gab es auf `Buchreihen` die Spalten `geprüfter Preis`, `Kürzel`
und `Datum` und in der Verlags-Ansicht die Knöpfe „prüfen" und „Preise
bestätigen". Sie sind entfernt: der Preis gilt, wie er in IServ steht. Übrig
ist die Spalte `Bemerkung` je Buch.

## Die Angaben der Buchreihe ändern

Seit 2026-09-24 lassen sich Titel, Verlag, Neupreis und Leihgebühr eines
Buchs im Planungsmenü ändern, im Block „Buchreihe“ vor Einführung und
Ausmusterung. Der Block ist dem IServ-Dialog „Buchreihe bearbeiten“
nachgebaut. Die ISBN steht dort nur zum Lesen, grau hinterlegt: sie ist der
Schlüssel des Buchs. **Gespeichert wird in dieser Datei, nicht in IServ**: das
Dashboard bleibt dort nur-lesend.

Von 2026-09-25 bis 2026-10-10 gehörte auch „Leihbar“ dazu, als Häkchen unter
den Preisen. Seitdem steht es je Zeile (siehe „Leihbar je Fach und Jahrgang“).

* **Die Eingabe gilt, wie sie ist.** Auf `Buchreihen` steht der eingegebene
  Wert, ohne Kommentar. Ein leerer Preis ist leer.
* **IServ nennt der Vergleich, nicht die Datei.** Weicht IServ ab, markiert
  die Seite die Zelle gelb, und im Menü steht klein darunter „in IServ: …“ -
  beides live beim Öffnen gerechnet (`app/buecherlisten.py`).
* **Die Werte wirken überall.** Die Seiten zeigen ohnehin die Datei. Für das
  PDF legt `wende_korrekturen_an` in `../core/daten.py` die Werte der Datei
  auf die Rohdaten jeder Bücherliste, für jedes Buch, das die Datei kennt.

Bis 2026-09-25 trug eine im Menü geänderte Zelle den IServ-Wert als
Kommentar („in IServ: 22,50 €“), nur diese Zellen wirkten im PDF, und ein
leerer Preis hieß „wie in IServ“. Ein alter Kommentar wird nicht mehr gelesen
und fällt beim nächsten Speichern weg.

Fächer und Jahrgänge, die IServ im selben Dialog führt, lassen sich hier nicht
ändern: sie kommen aus den Bücherlisten, nicht aus der Buchreihe.

Die Datei gilt je Schuljahr. Eine neue Datei bringt die geänderten Angaben des
Vorjahrs nur als Kopie der Vorjahresdatei mit (siehe „Die Datei anlegen“);
aus IServ angelegt, gelten die Werte aus IServ.

## Leihbar je Fach und Jahrgang

Seit 2026-10-10 steht „leihbar“ nicht mehr je Buchreihe auf `Buchreihen`,
sondern je Zeile auf `Fächer & Jahrgang`, direkt hinter `Jahrgang`. So führt
es auch IServ: `borrowable` gehört zum Eintrag einer Jahrgangsliste, nicht
zur Buchreihe. Ein Buch kann in Jahrgang 7 leihbar und in Jahrgang 8 ein
Kaufbuch sein.

Im Planungsmenü ist es die Spalte „Leihbar“ der Tabelle „Einführung und
Ausmusterung“. Umgeschaltet wird so (`leihbarSchritt` in
`app/static/buchplanung.js`, sichtbar vor dem Speichern):

* **Die Zeile galt schon vor diesem Schuljahr** (keine Einführung oder eine
  ältere): sie bleibt, wie sie war, bekommt aber die Ausmusterung nach dem
  Vorjahr, und ihr Häkchen wird grau. Darunter beginnt eine neue Zeile mit
  Einführung = Schuljahr der Datei, dem umgeschalteten Häkchen und der
  bisherigen Ausmusterung.
* **Klick auf das Häkchen der neuen Zeile**, solange darüber die
  Vorgängerin steht: der Wechsel wird zurückgenommen - die neue Zeile fällt
  weg, die alte bekommt ihre Ausmusterung zurück (meist leer).
* **Sonst** (eine Zeile ab diesem Schuljahr ohne Vorgängerin, eine künftige
  oder neue): nur das Häkchen wechselt.
* Eine **ausgemusterte** Zeile hat ein graues Häkchen und lässt sich nicht
  umschalten.

Ein Jahrgang hat damit mehrere Zeilen, unterschieden an der Einführung. Ihre
Zeiträume dürfen sich nicht überschneiden (`_pruefe_zeitraeume`); das prüft
der Server auch für Eintragungen ohne das Menü. Welche Zeile das Menü meint,
sagt `bisher_ab` (die Einführung beim Öffnen) bzw. `neu`. Für Status, Zusatz
„(ab …)“/„(bis …)“ und Vergleich zählt die Zeile, die dieses Schuljahr wirkt
(`massgebliche_zeile`).

**Vor jedem Speichern** (jede Eintragung und der Abgleich, `app/buchplanung.py`)
verbindet `verbinde_fortlaufende` zwei Zeilen eines Jahrgangs, die lückenlos
aneinander anschließen (ausgemustert nach X, eingeführt ab X+1) und gleich
leihbar sind: das ist kein Wechsel, sondern ein Buch, das durchgehend im
Regal steht. Gespeichert wird eine fortlaufende Zeile mit der Einführung der
früheren und der Ausmusterung der späteren; die beiden Anträge zum Wechsel
fallen weg, ihre Begründungen bleiben. Von den Bemerkungen geht keine
verloren: die zur Einführung ist die der früheren Zeile, die beiden zum
Wechsel stehen vor der zur Ausmusterung der späteren. Ist „leihbar“ verschieden
oder liegt ein Jahr dazwischen, bleiben es zwei Zeilen.

Ein Wechsel ist eine Ausmusterung und eine Einführung - beide stehen als
Antrag auf der Änderungsliste, „ganz neu“ oder „ganz weg“ ist das Buch dabei
nicht (`verbleib_der_buecher`). Die Bücherlisten-Seiten zeigen ein halbes
Häkchen, wenn ein Buch in den Jahrgängen einer Zeile teils leihbar ist; der
Vergleich mit IServ geht je Paar (`leihbar_anders`), und das PDF bekommt
„leihbar“ je Jahrgang (`korrekturen_fuer_iserv`). Eine Rücklage ist möglich,
sobald irgendeine Zeile des Buchs leihbar ist.

Eine ältere Datei (mit `leihbar` auf `Buchreihen`) wird gelesen, als stünde
der Wert in jeder Zeile des Buchs, und beim nächsten Speichern umgestellt.

## Eine Buchreihe hinzufügen

Unter der Fach-Liste steht „Buchreihe hinzufügen“, grün wie die
Hinzufügen-Knöpfe bei IServ (bis 2026-12-05 „+ Buch hinzufügen“). Es öffnet
dasselbe Menü, aber die ISBN
ist frei. ISBN und Titel schlagen die Bücher der Datei vor, die zu diesem Fach
noch nicht gehören. `fuege_buch_hinzu` nimmt das Buch über seine Jahrgänge auf,
und jeder Jahrgang braucht ein Schuljahr der Einführung, weil eine leere
Planungszeile verschwindet.

* **Bekannte ISBN** (anderes Fach, Vorjahr): Es bleibt dasselbe Buch. Weicht
  die Buchreihe ab, gilt die Eingabe wie oben.
* **Neue ISBN**: Sie muss eine gültige ISBN-10 oder -13 sein und wird als
  ISBN-13 gespeichert. Das Buch steht dann nur in der Datei. Der Abgleich
  behält es, solange es einen Jahrgang hat. Führt IServ die ISBN selbst,
  bleiben seine Werte und die Planung die der Datei, und Abweichungen zu IServ
  werden markiert. Den Hinweis „nicht in IServ“ auf den Seiten prüft das
  Dashboard live.
* **Keine ISBN** (seit 2026-10-30): Das Buch kommt erst kurz vor den Ferien,
  und noch kennt niemand seine ISBN. Es bekommt einen Platzhalter
  (`OHNE-ISBN-1`, `-2`, …), der nie eine echte ISBN sein kann, und steht
  überall als „ISBN folgt“. In seinem Menü ist das ISBN-Feld dann offen:
  dort eingetragen, prüft `ersetze_isbn` sie wie eine neue ISBN, lehnt eine
  ab, die schon zu einem Buch der Datei gehört, und zieht Jahrgänge,
  Anträge, Bestätigung, Rücklagen und Bemerkung auf die echte ISBN um. Eine
  echte ISBN lässt sich so nicht ändern.

Werden im Menü alle Jahrgänge eines Buchs entfernt, fällt es aus der Datei -
das gilt für jedes Buch ohne Jahrgang. Ein Buch aus IServ trifft das nur, wenn
all seine Jahrgänge eine Einführung tragen; eingeführte lassen sich im Menü
nicht entfernen.

Dasselbe gilt für Excel: löscht man die Zeilen eines Buchs auf „Fächer &
Jahrgang“, liest das Dashboard das Buch samt Bemerkung und Rücklagen nicht mehr
und schreibt es beim nächsten Speichern nicht zurück (`lies_mappe`). Steht es
noch in IServ, kommt es beim nächsten Abgleich als neues Buch wieder.

Die Fach-Seite zeigt solche Bücher in ihrer Liste, weil sie aus der Datei
kommt (`gruppen_nach_fach_aus_datei` in `app/buecherlisten.py`); ein erst
künftig eingeführtes Buch steht dort mit „(ab …)“. Das PDF bleibt beim Stand
aus IServ.

## Ein Fach ohne Kürzel oder Fachkonferenzleitung

Vorgabe vom 2026-12-18. Ein Fach braucht Fachkürzel und Kürzel der
Fachkonferenzleitung, **bevor etwas mit ihm geschieht** - nicht schon, wenn
es entsteht. Das betrifft vor allem ein Fach, das IServ erst nach dem Anlegen
der Datei bekommt: die Datei kennt es noch nicht, die Fach-Übersicht zeigt es
aus IServ (`unvollstaendige_faecher` in `app/faecheransicht.py`,
`ohne_pflichtangaben` in `faecher.py`).

* **Seite des Fachs:** sie öffnet gleich „Fächer bearbeiten“ mit dem
  markierten Fach, und das Menü bleibt offen. Weder Buchreihen noch Bestätigung noch Drucken sind
  erreichbar. „Speichern“ geht nur mit beiden Kürzeln und ohne Fehler in
  beiden Blättern; „Abbrechen“ führt zurück zur Übersicht. Ein Fach nur aus
  IServ kommt dabei auf `Fächer`.
* **Drucken auf der Fach-Übersicht:** fehlen einem Fach der Auswahl Kürzel
  oder Leitung, öffnet der Druckknopf erst „Fächer bearbeiten“. Ein Hinweis
  nennt die Fächer; „Abbrechen“ heißt dort „Drucken abbrechen“ und bricht den
  Druck ab. „Speichern“ geht nur, wenn diese Fächer danach vollständig sind
  (`pflicht`), dann öffnet sich das Druckmenü.
* **Der Server** druckt ein solches Fach nicht (409) - das fängt alte Links
  ab. „Fächer bearbeiten“ zeigt jedes Fach aus IServ als Zeile, auch ohne
  Eintrag auf `Fächer`; eine leere Zeile davon wird nicht gespeichert.

Ohne Planungsdatei gilt nichts davon: dort gibt es nichts einzutragen.

## Ein Fach hinzufügen

Ein neues Fach kommt in „Fächer bearbeiten“ als neue Zeile dazu (siehe
„Fächer und Wahlregeln“); dort lässt sich ein Fach ohne Bücher auch
umbenennen und löschen. Abgelehnt wird ein leerer Name, „(ohne Fach)“ und
einer, den es schon gibt - in der Datei oder in IServ, Groß- und
Kleinschreibung zählt nicht (`setze_faecher`; für Skripte und Tests auch
`fuege_fach_hinzu`). Die Bücher kommen danach auf der Seite des Fachs mit
„Buchreihe hinzufügen“ dazu. Bis 2026-12-18 hatte die Fach-Übersicht dafür
einen eigenen grünen Knopf „Fach hinzufügen“, der nur nach dem Namen fragte.

Ein Fach gibt es sonst nur über seine Bücher. Das neue steht deshalb auf
`Fächer` (siehe „Fächer und Wahlregeln“), mit der Bestätigung seiner leeren
Liste; so lässt sie sich bestätigen, zurückziehen und auf Rückmeldung setzen.
Im Modell ist es eine `Fachzeile` (`Buchplanung.leere_faecher`,
`bestaetigungszeilen`). Bis 2026-12-15 stand es als Zeile ohne ISBN und
Jahrgang auf `Fächer & Jahrgang`; eine solche Zeile wird weiter gelesen. Eine
Zeile ohne ISBN, aber mit Jahrgang ist kein Fach und wird übergangen.

Mit der ersten Buchreihe fällt die Zeile weg: dann steht das Fach über deren
Zeilen in der Datei. Die Bestätigung geht dabei nach denselben Regeln über wie
bei jeder neuen Zeile (`halte_bestaetigung`): eine Buchreihe erst für ein
späteres Schuljahr übernimmt sie, eine zum laufenden lässt sie verfallen. Der
Abgleich lässt ein leeres Fach stehen, die Kopie ins nächste Schuljahr nimmt es
ohne Bestätigung mit. Die Wege aus IServ kennen es nicht.

Gedruckt wird ein leeres Fach wie jedes andere, und das Druckmenü bietet es mit
und ohne „IServ-Stand benutzen“ an. Ohne leihbare und selbst anzuschaffende
Buchreihe lautet die Einleitung aus der Planungsdatei „Für das Fach … sind im …
derzeit keine Buchreihen vorgesehen.“, mit IServ-Stand „Die IServ-Bücherlisten
führen für das Fach … im … keine Buchreihen.“ (bei genau einer Bücherliste im
Schuljahr in der Einzahl; `Listenart.einleitung_leer`). Mit Prüfauftrag bleibt
vorerst der gewohnte Text.

Mit Prüfauftrag steht in jeder leeren Tabelle (leihbare oder selbst
anzuschaffende Buchreihen) über dem Satz „Keine … Buchreihen in diesem Fach.“
der Kopf „Jahrgang | ISBN | Titel“, zum Eintragen von Hand (Vorgabe vom
2026-12-08; `layout.leere_tabelle`). Die Spalten teilen sich die Breite, die
nach dem Mindestabstand bleibt, zu 1/6, 1/3 und 1/2. Unter dem Kopf steht die
schwarze Linie wie sonst; unter dem Satz steht keine graue Trennlinie, die
gehört nur unter Buchreihen.

## Fächer und Wahlregeln

Vorgabe vom 2026-12-15. Ein Fach gibt es sonst nur über seine Bücher. Die
Blätter `Fächer` und `Wahlregeln` führen **jedes** Fach, auch eines ohne Buch,
und sagen, wie es je Jahrgang belegt wird - als Grundlage, um später die
Wahlbereiche der Jahrgangslisten zu prüfen und anzulegen. Beide werden von
Hand ausgefüllt; beim Anlegen aus IServ sind sie vorbelegt und werden dort
ausgefüllt (siehe unten), die Kopie übernimmt sie aus dem Vorjahr
(`faecher.py`).

**`Fächer`**, eine Zeile je Fach: Kürzel, Fach (der Name wie in IServ und auf
`Fächer & Jahrgang` - darüber hängen die Bücher am Fach), Aufgabenfeld,
das Kürzel der Fachkonferenzleitung (ihr Name steht seit 2026-12-16 nicht
mehr in der Datei; eine ältere Spalte „Fachkonferenzleitung“ fällt beim
nächsten Schreiben weg), je Jahrgang ein Status und eine
Bemerkung. **Welche Jahrgänge es gibt, sagen die Spalten** `Jg. N` des Blatts
(`Buchplanung.jahrgangsspalten`); ohne das Blatt sind es 5 bis 13. Möglich
sind 1 bis 13, jeder einmal. Eine Wahlregel nennt nur Jahrgänge, die es gibt;
ein Bereich wie „5-10“ meint die darin, die es gibt.

| Status | heißt |
|--------|-------|
| `Pflicht` | jeder belegt es |
| `Wahlpflicht` | gewählt nach einer Wahlregel, die das Fach im Jahrgang nennt; ohne eine speichert das Menü nicht |
| `Freiwillig` | gewählt ohne Regel; der Jahrgang wird dann **individuell** ausgeliehen, weil Grundpaket und Wahlbereiche die Wahl nicht abbilden |
| leer | in diesem Schuljahr nicht unterrichtet |

Excel bietet die drei Werte als Auswahl an und warnt bei anderen. „P“, „WP“,
„F“ und „frei“ werden beim Lesen ausgeschrieben, ein anderer Text bleibt
stehen und ist ein Fehler.

**`Wahlregeln`**, eine Zeile je Regel:

| Regel | Jahrgänge | Optionen | mindestens | höchstens |
|-------|-----------|----------|------------|-----------|
| Religion/WuN | 5-13 | Re, WN | 1 | 1 |
| 2. FS oder GE+DS | 6-10 | Fr, La, GE + DS | 1 | 1 |
| Naturwiss. 11 | 11 | Ch, Bi, Inf, Ph | 3 | |

- **Optionen** sind durch Komma (oder Semikolon) getrennt; die Fächer einer
  Option sind mit `+` oder `&` verbunden („GE + DS“, „GE & DS“) und stehen
  über ihr **Kürzel**. „Eine 2. Fremdsprache oder GE und DS“ braucht keine
  eigene Regel für die Fremdsprachen: es ist „genau eins aus Fr, La, GE + DS“.
- **mindestens** und **höchstens** zählen Optionen, nicht Fächer;
  `höchstens` leer heißt: ohne Obergrenze.
- **Jahrgänge** wie „5-10“, „5 bis 10“, „11“ oder „5, 7“. Die Zelle ist als
  Text formatiert; hat Excel aus „5-10“ trotzdem den 5. Oktober gemacht, wird
  daraus beim Lesen wieder „5-10“.
- Regeln, Jahrgänge und Optionen werden gespeichert, wie sie eingetragen
  sind. Ein Tippfehler geht so beim nächsten Speichern nicht verloren.

**Wahl zwischen Büchern eines Fachs.** Statt eines Kürzels kann eine Option
eine ISBN sein (mit oder ohne Bindestriche): „Englisch 11“, Jahrgang 11,
Optionen „978-3-06-…, 978-3-12-…“, genau eins. Gezählt wird das Fach der
Bücher; es ist in diesen Jahrgängen Wahlpflicht. Jedes Buch muss dieses
Schuljahr in jedem Jahrgang der Regel stehen (`buecher_der_regeln`) - so
fällt eine neue Auflage auf, deren ISBN die Regel noch nicht kennt. Wird eine
ISBN korrigiert (`ersetze_isbn`), ändert sie sich in den Regeln mit. Die Menüs
zeigen zu jeder ISBN den Titel. Zwei Bücher eines Fachs heißen nicht von
selbst Wahl: Lehrbuch und Arbeitsheft gehören meist zusammen.

**Geprüft** wird in zwei Stufen (`fehler`, `hinweise`). Ein **Fehler** macht
eine Angabe unbrauchbar oder widersprüchlich, und das Menü speichert nicht:

- ein Fach oder Kürzel zweimal, ein unbekannter Status;
- eine Regel ohne Namen oder zweimal, nicht lesbare Jahrgänge oder Optionen,
  ein Kürzel, das bei keinem Fach steht, eine ISBN, die kein Buch der Datei ist
  oder in einem Jahrgang der Regel nicht steht, eine Option zweimal,
  `mindestens` fehlt, ist größer als die Zahl der Optionen oder als
  `höchstens`;
- ein Fach auf Wahlpflicht, das keine Regel im Jahrgang nennt (über Kürzel
  oder Buch), und ein Fach, das eine Regel nennt, dort aber nicht
  Wahlpflicht ist.

Ein **Hinweis** hält nichts auf: ein Fach in zwei Regeln desselben Jahrgangs
- das kann gewollt sein.

**Fächer ohne Buch** stehen nur auf `Fächer`; dort steht auch die
Fachlistenbestätigung jedes Fachs (siehe „Eine Fachliste ist ganz oder gar
nicht bestätigt“). Ein Fach mit Buchreihe steht dort, sobald etwas zu ihm
eingetragen oder seine Liste bestätigt ist.

**Bearbeiten** im Dashboard:

- **„Fächer bearbeiten“** in der Fach-Übersicht, links neben dem Drucker:
  alle Fächer (die der Datei, auch ohne Zeile auf `Fächer`) und
  alle Regeln in zwei Tabellen. Spalten der Fächer: Fachkürzel, Fach,
  Aufgabenfeld, Fachkonferenzleitung (Kürzel; der Name steht in „Fach
  bearbeiten“), Jahrgänge 5 bis 13, Bemerkungen. Der Status zeigt nur P, WP
  oder F, aufgeklappt „P – Pflicht“ usw.; jede Spalte ist so breit wie ihr
  längster Eintrag oder ihre Überschrift, die Bemerkung nimmt den Rest und
  klappt wie im Buchmenü beim Anklicken auf, und die Überschriften bleiben
  beim Rollen stehen (Vorgabe vom 2026-12-15). Über den Jahrgängen steht
  „Bearbeiten“: danach ist jede Zahl ein Feld mit „ד davor (löschen), und
  rechts steht eine Spalte „+“ - ein Klick darauf macht sie zu einer
  Jahrgangsspalte, in deren Kopf eine Zahl muss. „Fertig“ behält das,
  „Abbrechen“ stellt die Tabelle wieder her. Eine umbenannte Spalte nimmt
  ihre Einträge mit, eine gelöschte ihre Einträge weg - erst mit
  „Speichern“. Neue Fächer und Regeln kommen dazu, jede Regel lässt sich
  entfernen. Ein neues Fach darf keines aus Datei oder IServ anders
  geschrieben sein (`setze_faecher`).

  Die Fächer-Tabelle ist sortierbar wie die übrigen Tabellen (Klick auf
  Fachkürzel, Fach, Aufgabenfeld, Fachkonferenzleitung oder Bemerkungen;
  erster Klick aufsteigend, jeder weitere umgekehrt, Leeres am Ende). Beim
  Öffnen steht sie nach Aufgabenfeld und darin nach Fach, ein Fach ohne
  Aufgabenfeld hinter allen anderen (`ordne_zeilen`). Das ist nur die
  Anzeige: auf dem Blatt `Fächer` stehen die Fächer nach Fach.

  **Gesperrt** ist ein Fach mit Büchern: mit einer Zeile auf `Fächer &
  Jahrgang` oder einer Rücklage in der Planungsdatei dieses Schuljahrs,
  abgelehnt oder nicht, oder mit einer Buchreihe in den IServ-Bücherlisten
  dieses Schuljahrs (Vorgabe vom 2026-12-18; `Buchreihen` zählt nicht).
  Name und Löschzelle sind dann grau und nicht anklickbar. Jedes andere Fach
  lässt sich umbenennen und löschen; die Bestätigung seiner leeren Liste
  zieht beim Umbenennen mit, und die Regeln bleiben, weil sie das Kürzel
  nennen. Der Server prüft dasselbe (`setze_faecher`, `umbenannt`).
- **„Fach bearbeiten“** auf der Fach-Seite, vor „Liste bestätigen“, öffnet
  dasselbe Menü mit allen Fächern und Regeln. Die Zeile des Fachs und die
  Regeln, die sein Kürzel oder eines seiner Bücher nennen
  (`regeln_des_fachs`), sind farbig hinterlegt. Gespeichert wird nur mit
  Kürzel und Kürzel der Fachkonferenzleitung dieses Fachs; ein Fehler an
  anderer Stelle der beiden Blätter hält wie in der Übersicht auf.
- Ändert sich ein Kürzel, ändert es sich in den Regeln mit.
- Das Menü prüft die `mtime` der ganzen Datei; Fehler und Hinweise des
  gespeicherten Stands stehen oben im Menü.

**Aus IServ vorbelegen** (Vorgabe vom 2026-12-15, `app/faecheransicht.py`):
ein Knopf im Menü füllt **nur leere** Status und legt fehlende Fächer
als neue Zeilen an; gespeichert wird erst mit „Speichern“. Je Jahrgangsliste:
in einer individuellen Liste ist jedes Fach `Freiwillig`; in einer Paketliste
ist ein Fach mit Buch im Grundpaket `Pflicht`, eines mit Buch in einem
Wahlbereich `Wahlpflicht`. Trägt kein Buch einer Option ein Fach, ist der
Titel der Option das Fach - so kommen auch Fächer vor, die IServ nur als
Überschrift kennt. Pflicht geht vor Wahlpflicht vor Freiwillig.

**Im Druck** nehmen die Fach-PDFs die Fachkonferenzleitung (ihr Kürzel) und
Aufgabenfeld nur aus `Fächer` (`app/faecheransicht.py`, `zuordnungen_aus`);
fehlt eines für ein gedrucktes Fach, warnt der Druck, und die Kopfzeile zeigt
einen Platzhalter bzw. das Fach steht hinter denen mit Aufgabenfeld. Ein
Aufgabenfeld „A“ heißt dabei „Aufgabenfeld A“, wie in der
Mehrjahresbände-Übersicht, die ihre Aufgabenfelder ebenfalls von hier nimmt.
Die Schulwebsite wird seit 2026-12-15 nicht mehr gefragt.

**Beim Anlegen aus IServ** (Vorgabe vom 2026-12-16, `app/anlegevorschlag.py`)
kommen nach der Frage nach Fach und Jahrgang beide Blätter, vorbelegt:

- **Fächer**: jedes Fach der neuen Datei und jedes, das IServ nur als Titel
  einer Option kennt. Ein Fach mit Büchern bleibt und behält seinen Namen;
  andere kommen dazu oder weg wie in „Fächer bearbeiten“. Der Status je
  Jahrgang wie bei „Aus IServ vorbelegen“, mit den Fächern, die die Auswahl
  Fach × Jahrgang dem Buch im Jahrgang gegeben hat. Kürzel, Aufgabenfeld und
  Kürzel der Leitung aus der Datei des Vorjahrs, wenn es sie gibt. Die
  Spalten sind zuerst die Jahrgänge, für die IServ eine Liste hat. **Pflicht**
  sind Kürzel und Kürzel der Fachkonferenzleitung; Aufgabenfeld, Status und
  Bemerkung dürfen leer bleiben.
- **Wahlregeln**: je Wahlbereich einer Paketliste eine. In IServ wählt man
  je Wahlbereich genau eine Option. Daraus wird:

  | Optionen in IServ | Regel |
  |-------------------|-------|
  | jede andere Fächer, keine zwei teilen eines („Fr“, „La“, „GE + DS“) | „Fr, La, GE + DS“, mind. 1, höchst. 1 |
  | genau alle Kombinationen von k aus n Fächern („Bi + Ch“, „Bi + Ph“, „Ch + Ph“) | „Bi, Ch, Ph“, mind. k, höchst. k |
  | alle dasselbe eine Fach | die ISBNs der Bücher je Option, mind. 1, höchst. 1 |

  Alles andere ist nicht eindeutig: keine Regel, das Menü nennt den
  Wahlbereich mit seinen Optionen, und die Regel ist von Hand einzutragen -
  ohne sie steht das Fach auf Wahlpflicht ohne Regel, und die Datei lässt
  sich nicht anlegen. Gleiche Wahlbereiche mehrerer Jahrgänge sind eine
  Regel; heißen zwei verschiedene gleich, stehen ihre Jahrgänge im Namen.
  Die Optionen nennen die Fächer über ihre Kürzel; wird im Menü ein Kürzel
  getippt, setzt es sich ein, solange die Optionen nicht von Hand geändert
  sind.

Noch nicht gebaut: Grundpaket und Wahlbereiche je Jahrgang aus den Regeln
vorschlagen und mit IServ vergleichen (`docs/roadmap.md`).

## Wahlbereiche aus den Wahlregeln

Vorgabe vom 2026-12-29 (`app/wahlbereiche.py`). Die Bücherliste eines
Jahrgangs wird mit `Fächer` und `Wahlregeln` verglichen; eingetragen wird in
IServ weiter von Hand.

**Was wohin gehört.** Pflicht kommt ins Grundpaket, jede Wahlregel wird ein
Wahlbereich. IServ lässt je Wahlbereich genau eine Option wählen, „2 aus Bi,
Ch, Ph“ wird deshalb zu „Biologie + Chemie“, „Biologie + Physik“ und „Chemie +
Physik“, und ein Buch steht in jeder Option mit seinem Fach.

- Kann ein Fach dazukommen, ohne dass sich an den Büchern etwas ändert, ist
  das keine eigene Option, es steht in Klammern: 3 bis 4 aus Bi, Ch, Ph, If ohne Buch in
  If ergibt „Biologie + Chemie + Physik + (Informatik)“ und die drei
  Optionen mit Informatik.
- Was in jeder Auswahl steckt, ist keine Wahl und gehört ins Grundpaket.
  Ebenso die übrigen Bücher eines Fachs, dessen Regel nur ISBNs nennt.
- Teilen sich zwei Regeln ein Buch, werden sie ein Wahlbereich; in zweien
  stünde es doppelt.

**Wann ein Vorschlag erscheint.** Verglichen wird, welche Bücher sich
zusammenstellen lassen. Sind es genau die, die die Regeln erlauben, und keines
doppelt, bleibt die Liste, wie sie ist, gleich wie sie aufgeteilt ist und
heißt. Nur eines müssen die Titel leisten: Nennen sie Fächer, muss jede
erlaubte Auswahl darin vorkommen. „Bio + Chemie + Physik“ allein lässt nicht
erkennen, dass Informatik (ohne Buch) dazu gewählt werden kann; vorgeschlagen
wird dann der Titel mit „+ (Informatik)“. Zusammen geprüft wird nur, was über Bücher oder Namen zusammenhängt: ein
falscher Wahlbereich stört die anderen nicht. Ein Buch, das in der Liste ganz
fehlt, kommt nur dazu und ist für sich kein Grund für einen Vorschlag.

**Farben**, alles in einer Ansicht, mit dem Haken des IServ-Vergleichs:

| Fall | Farbe |
|------|-------|
| Buch steht in der Liste, gehört (auch) hierher | gelb, Strich unten blau |
| Buch gehört nicht hierher | gelb, Strich unten rot |
| Buch fehlt ganz in der Liste | blau wie sonst |
| Wahlbereich oder Option fehlt | Überschrift blau, ohne Strich |
| Wahlbereich oder Option ist zu viel | Überschrift rot, ohne Strich |
| darin ändert sich etwas | Überschrift gelb, ohne Strich |

Ohne „Paketansicht“ steht jede Buchreihe einmal da, ohne diese Farben.

**Kein Vorschlag**, die Liste bleibt, wie IServ sie hat:

- mehr als 5 Optionen in einem Wahlbereich: ein Hinweis nennt die
  individuelle Ausleihe als Möglichkeit;
- ein Fach ist `Freiwillig`, die Liste aber ein Paket: ein Hinweis sagt es;
- `Fächer` oder `Wahlregeln` haben einen Fehler: ein Hinweis nennt den ersten;
- eine individuelle Liste, oder ein Jahrgang ohne Status: ohne Hinweis.

Weicht eine Liste ab, steht in der Jahrgangs-Übersicht „Wahlbereiche prüfen“.
Für ein Schuljahr, das IServ noch nicht kennt, steht die Einteilung ohne Farben
da. Die PDFs ändern sich nicht.

## Aufbau des Pakets

| Modul | Inhalt |
|-------|--------|
| `modelle.py` | die Begriffe und die gerechneten Status |
| `aenderungen.py` | die Änderungsliste: Anträge, Abschnitte, Reihenfolge |
| `mappe.py` | die Arbeitsmappe lesen und schreiben (openpyxl) |
| `laden.py` | beide Schuljahre aus IServ, über `../core/daten.py` |
| `anlegen.py` | eine neue Datei: Kopie, oder aus IServ mit Rückblick und Fach je Jahrgang |
| `abgleich.py` | zusammenführen und die einzelnen Eintragungen |
| `vergleich.py` | die Datei mit IServ vergleichen, je Buch |
| `verfuegbarkeit.py` | Erscheinen und Auslaufen beim Verlag und was daraus folgt |
| `zusatz.py`, `farben.py` | Zusatz hinter dem Jahrgang und die Farben der Fach-Ansicht |
| `faecher.py` | Fächer und Wahlregeln: die Begriffe, das Lesen der Texte, die Prüfung |

Kein HTTP, keine Einstellungen, keine Sperren — das steht im Dashboard
(`app/buchplanung.py`, `app/api/buchplanung.py`). Eingetragen wird in den
Bücherlisten-Seiten selbst, nicht auf einem eigenen Reiter.
