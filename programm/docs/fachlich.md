# Fachliches: Begriffe und Jahresablauf der Schulbuchausleihe

Der Code setzt die Begriffe der Schulbuchausleihe stillschweigend voraus. Diese
Seite erklärt sie und ordnet jedem Begriff die Stelle in IServ, in den
Excel-Dateien und im Code zu. Die Bedienung erklärt
[`nachfolge-anleitung.md`](nachfolge-anleitung.md).

## Die Beteiligten

| Rolle | Was sie tut | Im Programm |
|-------|-------------|-------------|
| **Team der Schulbuchausleihe** | führt Bestand, bestellt nach, gibt aus und nimmt zurück; pflegt die Bücherlisten in IServ | arbeitet mit dem Dashboard; braucht in IServ die Verwalter-Rolle der Ausleihe für Anmeldezahlen und Schuljahre |
| **Fachkonferenz** und ihre **Leitung** | entscheidet, welche Bücher ein Fach nutzt; die Leitung gibt die Bücherliste des Fachs frei | „Liste bestätigen“ mit Kürzel und Datum; Bestätigungsblock im Fach-PDF |
| **Fachschaft** | möchte von einem auslaufenden Buch Exemplare behalten | Rücklage |
| **Entscheidende** über Anträge | genehmigen oder lehnen Einführungen und Ausmusterungen ab | Änderungsliste; entschieden wird mit dem Namen der IServ-Anmeldung |
| **Eltern** | melden ihr Kind in IServ zur Ausleihe an, zahlen die Leihgebühr | Anmeldezahlen in der Bestandsliste |

## Begriffe

| Begriff | Bedeutung | IServ-API | Code / Datei |
|---------|-----------|-----------|--------------|
| **Buchreihe** | ein Titel mit ISBN, unabhängig von der Zahl der Exemplare | `series` | Blatt `Buchreihen` der Planungsdatei |
| **Exemplar** | ein physisches Buch mit Barcode | `books` | – |
| **Bücherliste** | die Bücher eines Jahrgangs für ein Schuljahr, wie IServ sie Eltern zeigt | `booklists` (je `grade`) | `buecherlisten/core/daten.py` |
| **Jahrgang** | Klassenstufe 5 bis 13 | `grade` | Spalte „Jahrgang“ (Kurzkopf „Jg.“) |
| **leihbar** / **selbst anzuschaffen** | wird ausgeliehen oder von den Eltern gekauft | `items[].borrowable` | zwei Tabellen je Fach |
| **Neupreis** / **Leihgebühr** | Kaufpreis / Gebühr für die Ausleihe | `price` / `fee` | Spalten der Bücherlisten |
| **Mehrjahresband** | ein Buch für mehrere Jahrgänge (etwa 5/6); wird einmal ausgegeben und über die Jahre behalten | `isMultiYear`, `grades` | Reiter „Mehrjahresbände“, `mehrjahresbaende/` |
| **Anmeldung** | Eltern melden ihr Kind für ein Schuljahr zur Ausleihe an; daraus folgt, wie viele Exemplare gebraucht werden | `enrollments` (Verwalter) | Spalte „Angemeldet“ |
| **Befreiung** / **Ermäßigung** | Leihgebühr entfällt oder sinkt auf Antrag | `exemption_*` / `remission_*` | – |
| **Bestand** | vorhandene Exemplare einer Buchreihe | aus den Exemplaren | Spalte „Bestand“, kommt aus IServ |
| **Bestellt** | schon nachbestellte, noch nicht eingetroffene Exemplare | – | Spalte „Bestellt“, die einzige, die man im Dashboard ändert |
| **zu bestellen** | Angemeldet − Bestand − Bestellt; in Python gerechnet, nie aus der Excel-Formel gelesen | – | Spalte „zu bestellen“; das Bestands-CLI schlägt den **Sicherheitsbestand** (Standard 5) auf |
| **Einführung** | ein Buch wird ab einem Schuljahr in Fach und Jahrgang neu benutzt | – | Planungsdatei, blau markiert |
| **Ausmusterung** | ein Buch wird nach einem Schuljahr nicht mehr benutzt | `abolished` (nur ganz abgeschafft) | Planungsdatei, rot markiert |
| **Antrag** | jede Einführung und Ausmusterung ist ein Antrag, bis jemand sie genehmigt oder ablehnt | – | Änderungsliste, Spalten „Antrag …“ |
| **Freigabe** / **Bestätigung** | die Fachkonferenzleitung gibt die ganze Liste eines Fachs frei; jede spätere Änderung lässt sie verfallen | – | `Fächer & Jahrgang`, Fachlistenbestätigung |
| **Rücklage** | Exemplare eines auslaufenden Buchs, die eine Fachschaft behält | – | Blatt `Rücklage`, Spalte „Rückl.“ |
| **Schuljahr** | Kennung `2026/2027`, Anzeigename „Schuljahr 26/27“, Ordnername `2026-2027` | `schoolyears` (`id`, `name`) | `app/schuljahr.py` |
| **Schülerliste** | die Druckversion einer Jahrgangs-Bücherliste direkt aus IServ | `booklists/:id/pdf` | Druckmenü, Ansicht Jahrgang |

## Die drei Excel-Dateien

Alle liegen im Jahresordner des Hauptordners (siehe README, „Wo die Daten
liegen“). Das Dashboard liest und schreibt sie; Excel bleibt die Datenbank, und
wer das Programm nicht hat, kann sie trotzdem öffnen.

- **Bestands- und Nachbestellungsliste** (`Bestand- und Nachbestellungsliste
  2026.xlsx`): ein 62 Spalten breites Raster, je Fach vier Spalten
  (Angemeldet, Bestand, Bestellt, zu bestellen), je Jahrgang eine Zeile.
  Mehrjahresbände haben eine verbundene Bestand-Zelle über ihre Jahrgänge. Warum
  das Raster nicht naiv gelesen werden darf:
  [`architektur.md`](architektur.md#warum-das-raster-nicht-naiv-gelesen-werden-darf).
- **Planungsbücherliste** je Schuljahr (`Planungsbücherliste 2026-2027.xlsx`):
  Freigaben, Einführungen, Ausmusterungen, Rücklagen, Korrekturen an
  Buchreihen. Die Datei ist das Soll, IServ wird nur verglichen. Regeln:
  [`buecherlisten/planung/README.md`](../buecherlisten/planung/README.md).
- **Mehrjahresbände** (`Mehrjahresbände Schulbuchausleihe.xlsx`): je Jahrgang und
  Fach, ob ein Buch am Schuljahresende abzugeben ist. Marken: `X` abgeben, leer
  behalten, `---` gibt es nicht, `B` ausgemustert, darf behalten werden, `A`,
  `C` … bei mehreren Büchern in einem Fach. Regeln:
  [`mehrjahresbaende/README.md`](../mehrjahresbaende/README.md).

## Ablauf über ein Schuljahr

Die Reihenfolge, in der die Teile des Programms gebraucht werden. Genaue
Termine legt die Schule jedes Jahr fest.

1. **Bücherlisten für das nächste Schuljahr planen.** Planungsdatei des
   nächsten Schuljahrs anlegen (Kopie des Vorjahrs oder aus IServ). Die
   Fachkonferenzen beschließen Einführungen und Ausmusterungen; sie werden als
   Anträge eingetragen und in der Änderungsliste entschieden. Rücklagen werden
   vermerkt.
2. **Listen freigeben.** Jede Fachkonferenzleitung bestätigt die Liste ihres
   Fachs. Dafür lassen sich Fach-PDFs mit Bestätigungsblock drucken; „nicht
   bestätigte“ im Druckmenü wählt die fehlenden.
3. **IServ angleichen.** Das Team der Ausleihe pflegt die Listen in IServ nach.
   Die Bücherlisten-Seiten zeigen, wo IServ noch von der Planungsdatei abweicht
   (gelb, blau, rot), bis beides übereinstimmt.
4. **Anmeldung.** Eltern melden in IServ an; die Zahlen holt der Abruf in die
   Bestandsliste.
5. **Nachbestellen.** Wo Angemeldet größer ist als Bestand plus Bestellt, steht
   Bedarf. Bestellte Mengen werden in „Bestellt“ eingetragen.
6. **Schuljahreswechsel.** „Aus IServ erzeugen“ im Reiter Mehrjahresbände sagt
   jeder Klasse, welche Bücher abzugeben sind. Rückgabe und Ausgabe selbst
   laufen in IServ, nicht im Dashboard.

Zum technischen Wechsel des Schuljahrs (neuer Jahresordner, neue
Bestandsmappe): [`uebergabe.md`](uebergabe.md#schuljahreswechsel).
