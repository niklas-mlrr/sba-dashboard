# Bücherlisten-PDFs: Layout-Vorgaben und Nachmessen

Die Bücherlisten-PDFs (`buecherlisten/core/pdf/`) bauen die offizielle
Bücherliste aus dem IServ-Modul Schulbuchausleihe nach. Diese Seite hält fest,
**was** gelten soll und **wie** man es nachprüft, damit eine versehentlich
verstellte Zahl auffällt, ohne das Original neu auszumessen. Die Zahlen selbst
stehen in `buecherlisten/core/pdf/masse.py`; was dort steht, gilt.

Tests: `tests/test_fach_pdf_layout.py` (Abstände, Bestätigungsblock),
`tests/bibliothek/test_tabellenbreiten.py` (Spaltenbreiten).

## Referenz

Vorbild ist ein **echtes, von IServ erzeugtes** Bücherlisten-PDF
(Jahrgangsliste). Es liegt nicht im Repo (`*.pdf` in `.gitignore`); bei Bedarf
über den IServ-Client holen:
`client.admin.get_booklist_pdf(schoolyear_id, booklist_id)`
(`GET /schoolyears/:id/booklists/:bl_id/pdf`, Admin-Rolle, nur lesend). Das
Layout war über alle bisher gesehenen Jahrgänge gleich.

## Vorgaben

Festgelegt von den Auftraggebern. Alle gelten gleichzeitig.

**Deckungsgleich mit dem Original:** Kopfbereich, Überschrift, Tabellen und
Fußzeile sitzen an derselben Stelle, in derselben Schrift, Größe und Farbe wie
bei IServ. Bewusste Abweichungen, und nur diese:

- Im Kopf dürfen sich Label- und Wertzeile bei keinem Zeichen berühren; die
  Wertzeile sitzt dafür tiefer als im Original (siehe Kopfbereich).
- In der Fußzeile steht links `Erstellt: TT.MM.JJJJ` und die Quelle statt der
  URL, rechts der Kontext (`Fächer`, `<Fach>`, `Jahrgang 5` …).
- Zeilenabstände in Einleitung und Tabellen sind luftiger als bei IServ
  (Original: 9,25 pt Grundlinienabstand, 14,25 pt Tabellenzeile). Die
  Tabellenwerte sind auf die ISBN-Ausrichtung kalibriert; nicht ohne
  Neukalibrierung ändern.

**Inhalt der Tabellen:**

- Je Fach zuerst die leihbaren, dann die selbst anzuschaffenden Buchreihen,
  bei Bedarf als dritte Tabelle die nach dem Vorjahr ausgemusterten leihbaren.
  Bei den selbst anzuschaffenden entfällt die Leihgebühr.
- ISBN **mit Bindestrichen** (`isbnlib.mask()`), Jahrgänge **komma-getrennt**
  (`5, 6`, nicht `5/6`).
- Titel, Verlag, Fach und Jahrgang linksbündig; Neupreis, Leihgebühr und
  Rücklagen rechtsbündig. Die **Kopfzeile ist durchgehend linksbündig**, auch
  über rechtsbündigen Spalten.
- Tabellen sind blocksatzartig: links bündig mit „Liste für“ und Überschrift,
  rechts bündig mit „gültig für“. Linien beginnen und enden textbündig.

**Spaltenbreiten:**

- ISBN, Neupreis, Leihgebühr, Rücklagen und Leihbar (Verlagsliste) brechen nie
  um und sind so breit wie ihr breitester Wert oder Kopf.
- Die umbrechenden Spalten (je Ansicht unten) beginnen so breit wie ihr
  breitestes Wort, nie schmaler als ihr Kopf, ohne feste Mindestbreite. Der
  Platz wird so verteilt, dass die Tabelle **insgesamt die wenigsten Zeilen**
  braucht. In der Verlagsliste zählt eine verbundene Zelle (Titel über die
  Teilzeilen einer Buchreihe, das Fach über seine) über alle ihre Zeilen: Ein
  Titel über zwei Teilzeilen darf zweizeilig sein, ohne dass es Höhe kostet;
  braucht er mehr, wachsen ihre Zeilen gleichmäßig, wie reportlab sie setzt
  (`umbruch._hoehe`).
- Alle Köpfe starten kurz („Jg.“, „Leihgeb.“, „Rückl.“, „Leihb.“). Bleibt Platz, gewinnt
  die Kombination mit den **meisten langen Köpfen**, bei Gleichstand die mit den
  vorderen Spalten. Der Rest geht gleichmäßig an die Zwischenräume.
- **Mindestabstand 8 pt** zwischen zwei Spalten, nie unterschritten, auch nicht
  bei Überlauf (IServ: 16 pt).
- Umbruch nur an Leerzeichen. Passt die Tabelle sonst nicht, werden nur die zu
  langen Wörter getrennt: zuerst hinter Bindestrichen, sonst zeichenweise.
- „Länge“ und „breiter“ heißt immer **gemessene Textbreite** (`stringWidth`),
  nie Zeichenanzahl.

**Vertikal:**

- Text sitzt mittig in jeder echten Textzeile zwischen zwei Trennlinien.
  „Abstand“ heißt oben: Versalhöhe bis Linie, unten: Grundlinie bis Linie
  (Unterlängen zählen nicht).
- Die ISBN (8 pt statt 10 pt) sitzt ebenfalls mittig; nur ihre y-Position wird
  verschoben. Bei mehrzeiligen Einträgen steht sie auf der obersten Textzeile.

## Spalten je Ansicht

Die Spaltenfolge ist Daten, nicht Code: `Spalte` und `Listenart` in
`core/pdf/listen.py`. Alle anderen Sollwerte gelten für alle Ansichten.

| Ansicht | Spalten | umbrechend |
|---------|---------|------------|
| `fach` | Jahrgang, Titel, Verlag, ISBN, Neupreis, Leihgebühr | Jahrgang, Titel, Verlag |
| `verlag` | Titel, ISBN, Neupreis, Leihgebühr, Fach, Leihbar, Jahrgang | Titel, Fach, Jahrgang |
| `jahrgang` | Titel, Fach, Verlag, ISBN, Neupreis, Leihgebühr | Titel, Fach, Verlag |

Die Verlagsliste hat **eine** Tabelle („Buchreihen“, `Listenart.eine_tabelle`)
und eine Zeile je Buchreihe in mehreren Tabellenzeilen, je Teilzeile eine
(`teile`, `render_table`): Titel, ISBN und Preise stehen in der ersten und
reichen über alle (`SPAN`), ebenso das Fach über seine Teilzeilen; „Leihbar“
(„ja“/„nein“) und Jahrgang stehen je Teilzeile. Die graue Trennlinie steht
erst unter der letzten, und `NOSPLIT` hält die Buchreihe auf einer Seite.
Zwischen den Teilzeilen steht eine dünnere, hellere Linie (0,5 pt,
`TEILZEILEN_RULE_COLOR`), nur in den Spalten, in denen dort eine neue Zelle
beginnt - nie unter Titel, ISBN und Preisen: durchgezogen, wo ein neues Fach
beginnt, gestrichelt zwischen „ja“ und „nein“ desselben Fachs
(`TEILZEILEN_DASH`, wie auf der Verlags-Seite).

Aus der Planungsdatei kommt bei Bedarf als letzte Spalte „Rückl.“ dazu. Eine
Zeile mit Anträgen (Datum, Bearbeitende, Begründung) bekommt darunter eine über
alle Spalten gespannte Zeile im 8-pt-Raster (`_anmerkungen_tabelle`); die
Trennlinie steht dann erst darunter, und `NOSPLIT` hält beide zusammen.

## Maße

Seite **A4** (595,28 × 841,89 pt). Die Ränder des Originals sind
**asymmetrisch**: Textkante links 72,00 pt (`LEFT_MARGIN`), rechts 537,28 pt
(`RIGHT_EDGE`), Inhalts- und Tabellenbreite 465,28 pt (`CONTENT_WIDTH`). Nicht
„aus Versehen“ symmetrisch machen.

### Kopfbereich

Absolut gezeichnet, Grundlinien vom oberen Seitenrand:

| Element | Schrift | Grundlinie | x |
|---------|---------|------------|---|
| „Liste für“ / „gültig für“ | Helvetica 8 pt | 45,74 | links 72,00 / rechts 537,28 |
| Schuljahr / Fach | Helvetica-Bold 12 pt | 60,08 (Original 56,02) | links / rechts |
| „Bücherliste <Fach>“ | Helvetica-Bold 24 pt | 105,73 | links |

- Die Wert-Grundlinie ist berechnet, nicht gemessen:
  `HEADER_LABEL_BASELINE − (0,225·8 + 0,962·12 + HEADER_LINE_CLEARANCE)`.
  0,225 ist die Unterlänge der Helvetica-FontBBox, 0,962 die höchste Stelle der
  Helvetica-Bold-FontBBox (Umlaut-Versal „Ü“). Mit 56,02 überlappten sie um rund
  2,5 pt. ⚠️ ReportLabs `getAscentDescent` liefert für Helvetica nur 718 (ohne
  Akzente); für Kollisionen die FontBBox aus der AFM nehmen.
- Das Schuljahr ist das `name`-Feld aus IServ („Schuljahr 26/27“), es enthält
  das Präfix schon. Rechts steht nur der Fachname. Labels sind schwarz.
- Mit Bestätigungsblock stehen „Zu bestätigen durch“ und gegebenenfalls
  „Rückgabe bis … an …“ als Blöcke auf denselben beiden Grundlinien dazwischen,
  mit gleichen Lücken (mindestens `MIN_HEADER_BLOCK_GAP`); wird es eng, schrumpft
  nur deren große Schrift bis 7 pt.

### Tabellen

| Eigenschaft | Wert |
|-------------|------|
| Schrift Daten und Kopf | Helvetica 10 pt, Kopf **nicht fett** |
| Schrift ISBN-Werte | Helvetica 8 pt (Eigenheit des Originals) |
| Linie unter der Kopfzeile | 1,0 pt schwarz |
| Linie unter jeder Datenzeile | 1,0 pt grau `Color(0.6667, 0.6667, 0.6667)` |
| Außenpolster erste und letzte Spalte | 0 (Tabelle textbündig) |
| Zellenpolster oben und unten | `CELL_VPAD` 2 pt |
| Zeilenhöhe `LEADING` | 11,5 pt, für **alle** Zellen erzwungen |
| Mindestabstand Spalten | `MIN_GAP` 8 pt |
| Sicherheitszuschlag je Breite | `WIDTH_EPSILON` 0,5 pt |
| Abschnittstitel | Helvetica-Bold 16 pt, `Color(0.6627, 0.2667, 0.2588)` ≈ `#A94442` |

Vertikale Zentrierung über drei Konstanten:

```python
("LEADING", (0, 0), (-1, -1), CELL_STYLE.leading),          # 11.5
("TOPPADDING",    (0, 0), (-1, -1), CELL_VPAD - VPAD_SHIFT),
("BOTTOMPADDING", (0, 0), (-1, -1), CELL_VPAD + VPAD_SHIFT),
("TOPPADDING",    (isbn, 1), (isbn, -1), CELL_VPAD - VPAD_SHIFT + ISBN_VSHIFT),
("BOTTOMPADDING", (isbn, 1), (isbn, -1), CELL_VPAD + VPAD_SHIFT - ISBN_VSHIFT),
```

Zwei Invarianten tragen das, beim Nachjustieren erhalten:

- `TOP + BOTTOM = 2 × CELL_VPAD` in jeder Variante: der Versatz ändert die
  y-Position, nie die Zeilenhöhe. Wer den Abstand ändern will, ändert nur
  `CELL_VPAD`.
- `ISBN_VSHIFT` wird oben auf- und unten abgeschlagen: die ISBN-Zelle treibt die
  Zeilenhöhe nicht. Hergeleitet aus gleicher Mitte des Kastens Versalhöhe bis
  Grundlinie: `Grundlinie_ISBN = Grundlinie_Body − 0,718 · (10 − 8) / 2`.

Gemessen über 128 Tabellenzeilen: 4,16 pt oben wie unten, Abweichung 0,000 pt.

### Spaltenbreiten: der Algorithmus

`core/pdf/umbruch.py`, aufgerufen aus der Tabellenerzeugung:

```
verfügbar = CONTENT_WIDTH − MIN_GAP × (Spaltenzahl − 1)   # vor jeder Rechnung

1) Köpfe kurz; nicht umbrechende Spalten = max(Kopf, breitester Wert).
1b) _notfall_trennen: passt nicht jede umbrechende Spalte auf ihr breitestes
    Stück, wird nur das breiteste zu lange Wort getrennt, dann neu geprüft.
2) _aufteilen: je umbrechende Spalte alle verschiedenen Umbrüche; vollständige
   Suche über die Kombinationen, Schlüssel (Tabellenzeilen, Zellzeilen,
   Gesamtbreite) minimal; Tabellenzeilen mit verbundenen Zellen nach _hoehe.
3) _lange_koepfe: meiste lange Köpfe, die noch passen; Gleichstand: vordere.
4) Rest gleichmäßig auf die Zwischenräume, nie unter MIN_GAP; lieber läuft
   die Tabelle rechts über.
```

- **Vollständige Suche statt greedy:** Die höchste Zelle bestimmt die
  Zeilenhöhe; greedy verschenkt Breite und nimmt nie zurück. Die Suche ist
  billig, weil sich die Zeilenzahl nur an Wortfolgen-Breiten ändert (langsamste
  Tabelle etwa 50 ms).
- Spart ein Umbruch keine Höhe, bricht nichts um (zweiter Schlüssel).
- Notfall-getrennte Zellen bekommen ihre Zeilen fest (`<br/>`), weil reportlab
  die interne Trennmarke nicht kennt.

### Fußzeile

Zwei Zeilen, Helvetica **6 pt schwarz** (nicht grau), Grundlinien vom
**unteren** Seitenrand:

| Grundlinie | links (72,00) | rechts (537,28) |
|------------|---------------|-----------------|
| 25,692 pt (`FOOTER_PAGE_BASELINE`) | `Erstellt: TT.MM.JJJJ` | `Seite n von N` |
| 20,142 pt (`FOOTER_INFO_BASELINE`) | Quelle | Schule, Ort – Bücherliste <Kontext> (Schuljahr …) |

- Die Quelle ist „IServ-Bücherlisten“ (bzw. Einzahl bei genau einer Liste) oder
  „Planungsbücherliste“, je nachdem, woraus das PDF stammt.
- **Der Ort steht doppelt**, weil der Schulname ihn enthält und IServ ihn noch
  einmal anhängt. Das ist so im Original, nicht „aufräumen“.
- „Seite n von N“: N steht beim Bauen noch nicht fest. `make_footer()` legt nur
  eine Angabe ab, `FooterCanvas` puffert die Seiten und zeichnet in `save()`
  nach. N zählt **je Gruppe** (Fach, Verlag, Jahrgang), nicht je Dokument.
  Leerseiten für Duplexdruck bleiben weiß und zählen nicht mit.

### Abstände zwischen Blöcken

Die Absatzstile bringen kein `spaceBefore`/`spaceAfter` mit; zwischen zwei
Blöcken steht ein eigener Abstand, **sichtbar** gemessen von der Grundlinie der
letzten Zeile bis zur Versalhöhe des Nächsten. Nach der Einleitung und nach
jeder Tabelle bis zur nächsten Überschrift oder zur Bestätigung stehen
`ABSCHNITT_ABSTAND` = 17,07 pt (wie Text → Überschrift in der IServ-Liste).
Enger wird er nie, auch nicht auf knappen Seiten; Leerraum zum Eintragen kommt
nur dazu. Konstanten in `core/pdf/masse.py`, Anordnung in `core/pdf/story.py`.

## Fallen

- **`SimpleDocTemplate` ist unbrauchbar:** sein Frame hat 6 pt Innenpolster,
  Tabellen in Frame-Breite passen dann nicht und werden still zentriert.
  Deshalb `BaseDocTemplate` mit `Frame(..., *Padding=0)`.
- **Die Oberkante eines `Paragraph` ist nicht die Versalhöhe.** Die erste
  Grundlinie liegt `fontSize` unter der Oberkante; Versalhöhe = Grundlinie +
  `0,718 · fontSize`.
- **`colWidths` ist die volle Spaltenbreite inklusive Polster.** Reine
  Inhaltsbreite ergibt negative Textbreiten und einen `ValueError`.
- **Nie unter das breiteste Einzelwort gehen** (`_max_word_width`), sonst läuft
  die Tabelle lautlos über den rechten Rand.
- **Mindestabstände vorab vom Budget abziehen**, nicht hinterher erzwingen.
- **`splitLongWords=0`** im Zellstil plus `WIDTH_EPSILON`: sonst trennt reportlab
  bei Rundungsdifferenzen ein Wort zeichenweise („Westermann“).
- **Klartext- und `Paragraph`-Zellen haben verschiedene Zeilenhöhen** (12,0
  gegen 11,5 pt). Erst `LEADING` für alle angleichen, dann kalibrieren.
- **Wortgrenzen sind normale Leerzeichen, nicht `\xa0`**; reportlab trennt dort
  nicht.
- **`KeepTogether` wrappt mit unbegrenzter Höhe**; ein Abstand darin hielte sich
  immer für „oben auf der Seite“. Unter Überschriften deshalb fester `Spacer`.
- Bei mehrzeiligen Einträgen ist der Abstand ISBN-Grundlinie bis untere Linie
  zwangsläufig groß. Das ist richtig (ISBN auf der obersten Zeile), keine
  Regression.

## Nachmessen

Ohne Zusatzpaket: Test-Helfer `_sichtbar` in `tests/test_fach_pdf_layout.py`
(pypdf, Grundlinie aus `tm`/`cm`). Für Ad-hoc-Messungen `pdfplumber`, das
**keine** Abhängigkeit des Projekts ist:

```bash
uv run --with pdfplumber python messung.py   # lässt pyproject.toml und uv.lock unberührt
```

```python
import pdfplumber
pg = pdfplumber.open("Bücherliste Fächer 2026-2027.pdf").pages[0]
for w in pg.extract_words(extra_attrs=["fontname", "size", "matrix"], use_text_flow=True):
    if w["top"] < 120:   # Kopfbereich und Überschrift
        print(w["text"], w["x0"], w["x1"], 841.89 - w["matrix"][5], w["size"], w["fontname"])
```

- **Grundlinie** = `matrix[5]` (von unten); von oben = `841.89 − matrix[5]`.
- ⚠️ **`char["top"]`/`["bottom"]` taugen nicht für vertikale Abstände:** sie
  sind für jedes Zeichen genau 1 em hoch, „D“, „e“ und „g“ liefern dieselben
  Werte. Sichtbare Kanten aus Grundlinie plus Versalhöhe (Helvetica 0,718 em)
  rechnen, Textzeilen nach `matrix[5]` gruppieren, Body (≥ 9 pt) und ISBN
  getrennt auswerten.
- Spaltenkanten stecken in `pg.lines`; die Linie unter der Kopfzeile ist je
  Spalte zerlegt, `min(x0)`/`max(x1)` ergibt die Tabellenbreite.

Regressionsprüfung nach Layout-Änderungen: alle Fächer rendern und prüfen, dass
jede Tabellenlinie genau von 72,00 bis 537,28 läuft:

```python
import glob, pdfplumber
for f in glob.glob("out/*.pdf"):
    for pg in pdfplumber.open(f).pages:
        reihen = {}
        for l in (l for l in pg.lines if l["x0"] >= 60):
            reihen.setdefault(round(l["top"], 2), []).append(l)
        for t, segs in reihen.items():
            x0, x1 = min(s["x0"] for s in segs), max(s["x1"] for s in segs)
            assert abs(x0 - 72.00) < 0.05 and abs(x1 - 537.28) < 0.05, (f, t, x0, x1)
```

Für Umbauten ohne gewollte Änderung: PDFs vorher und nachher mit
`pdftoppm -r 72 -png` rendern und seitenweise mit `cmp` vergleichen.

Ohne pdfplumber geht auch der rohe Content-Stream
(`rl_config.pageCompression = 0`): `q`/`Q` und `cm` führen den Versatz, `re`
sind Rechtecke in lokalen Koordinaten, `Tm`/`Td` setzen Grundlinien. ⚠️ Ohne
`q`/`cm`/`Q` mitzuführen vergleicht man lokale mit absoluten Koordinaten.
