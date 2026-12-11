# Architektur und Struktur-Befunde

> Diese Datei ist die **kanonische** Beschreibung. `README.md` trägt
> Überblick, Schnellstart und Verweise, `api.md` die Routentabelle (geprüft
> von `tests/test_api_doku.py`), `AGENTS.md` den Einstieg für Coding-Agenten —
> keine davon erklärt etwas, das hier steht, ein zweites Mal. Bis zum
> 2026-09-05 taten sie das, und Cache, Konfigurationsebenen und
> Schreibsicherheit standen dreifach da: an dem Tag noch übereinstimmend, weil
> sie am selben Tag geschrieben worden waren.

## Warum das Raster nicht naiv gelesen werden darf

Vier am echten Workbook gemessene Eigenheiten bestimmen den gesamten Entwurf.
Wer eine davon übersieht, schreibt Zahlen in die falsche Zelle.

### 1. Es gibt keine Bezahlt-Spalte

Die Zustandszeile kennt genau vier Beschriftungen, je Fach viermal 15 Blöcke:
`Angemeldet | Bestand | Bestellt | zu bestellen`. Eine `Bezahlt`-Spalte, wie sie
ältere Fassungen des Skripts erwarten, existiert nicht mehr. Der Kern kann sie
weiterhin füllen (`WRITABLE_ZUSTAENDE`), stößt im aktuellen Workbook aber nie
darauf.

### 2. "zu bestellen" sind echte Formeln

`E3` enthält `=B3-C3-D3`, `M3` enthält `=J3+J4-K3-L3`. Die Mappe wird deshalb
**immer** mit `data_only=False` geladen. Mit `data_only=True` gelesen und wieder
gespeichert wären die Formeln unwiderruflich durch ihren letzten berechneten
Wert ersetzt — und ohne laufendes Excel gäbe es diesen Wert oft gar nicht.

Folge: Der Bedarf wird in Python gerechnet
(`angemeldet - bestand - bestellt`, `app/rows.py`), nie aus der Spalte gelesen.

### 3. Die Merge-Topologie der Bestand-Spalte definiert die Zeilengruppe

Ein Buch, das mehrere Jahrgänge bedient, hat **eine** Bestand-Zelle über mehrere
Jahrgangszeilen:

| Merge | Jahrgänge |
|-------|-----------|
| `K3:K4` | 5–6 |
| `BC4:BC7` | 6–9 |
| `AU9:AU12` | 11–12 |

Die **Angemeldet**-Spalte bleibt dabei je Jahrgang einzeln (`J3=94`, `J4=73`) und
wird summiert — genau das tut auch die Excel-Formel `=J3+J4-K3-L3`.

Der Gruppenschlüssel einer Listenzeile ist deshalb der Anker der Bestand-Zelle:
`GridEntry.key = f"{block}:{fach_label}:{bestand_ref}"`.

### 4. Merges über die volle Blockbreite sind Sperrflächen

`R3:U5`, `AD3:AG6`, `AX6:BA9`, `B12:E13` und elf weitere überdecken einen
kompletten Fachblock in mehreren Jahrgangszeilen. Sie bedeuten **"in diesen
Jahrgängen nicht angeboten"** und sind leer.

Bis zum Refactor wurden sie nur zufällig verschont: `match_book` fand für das Fach
kein Buch und brach die Spalte ab. Jetzt ist es eine ausdrückliche Regel
(`grid.py`, `_blocked_refs`) mit Test. Sichtbarer Unterschied: die zwölf
irreführenden Meldungen `Kein Buch-Match für Fach 'Latein'` je Sperrfläche
verschwinden aus der Konsolenausgabe. Eine Lücke, in der das Fach angeboten
wird, aber kein Buch in der Bücherliste steht, meldet das Skript weiterhin.

Ein Fachblock wird nicht über die Merges der Fach-Zeile erkannt (die kann ein
Bearbeiter jederzeit auflösen), sondern über die Zustandszeile: jede Spalte
`Angemeldet` eröffnet einen Block.

## Aufteilung innerhalb von `app/`

Eine Datei, eine Aufgabe. Bis zum 2026-09-05 vereinte `main.py` vier davon —
App-Factory, sämtliche Routen, das Domänenlesen und die Mappenprüfung — und war
damit die Datei, die jedes neue Feature anfassen musste.

```
app/
  main.py           App-Factory: Zustand, Middleware, Handler, Router. Sonst nichts.
  konfiguration.py  lade_einstellungen - Laden MIT Konsolenhinweis
  sicherheit.py     Host- und Origin-Prüfung (siehe "Warum 127.0.0.1")
  fehler.py         Ausnahme -> HTTP, einmal für die ganze Anwendung
  modelle.py        Anfragekörper als Pydantic-Modelle + deutsche Meldungen
  api/
    seite.py        GET /            und GET/POST /api/einstellungen  (HTML + Fenster)
    tabelle.py      GET /api/rows    und POST /api/cell
    abruf.py        /api/anmeldung, POST /api/refresh, GET /api/refresh/status
    buecherliste.py GET /buecherliste/... (HTML, Datei verglichen mit IServ), GET .../fach/pdf (PDF
                    über buecherlisten.core)
    mehrjahresbaende.py  GET /mehrjahresbaende (HTML) + drei API-Routen
    schuljahr.py    GET /api/schuljahre und POST /api/schuljahr (Reiter „Schuljahr“)
    system.py       GET /health      und POST /api/beenden
    gemeinsam.py    Vorlagen, Einstellungen aus dem Request, der 503-Leerfall
  rows.py           Raster -> Anzeigezeilen, lies_tabelle -> Tabellenstand
  buecherlisten.py  Bücherlisten laden und nach Fach/Verlag/Jahrgang ordnen
  mehrjahresbaende.py  Dateiort, Erzeugen, eine Marke schreiben (über
                    mehrjahresbaende.core)
  schuljahr.py      Die Schuljahre aus IServ und das ausgewählte (je Programmsitzung)
  excel.py          Laden, Sperren, Schreiben, Prüfen einer Mappe
  refresh.py        IServ-Abruf mit instanzgebundenem Fortschritt
  sitzung.py        Die Anmeldung: ein Client, ein Zeitschloss, kein Leck
  cache.py          Sidecar mit Titel, ISBN, Preis
  settings.py       Zwei Konfigurationsebenen
  paths.py          Plattformabhängige Ordner
  dateien.py        Atomares Schreiben kleiner Dateien
  start.py          Freier Port, uvicorn im Nebenthread, Fenster im Hauptthread
  fenster.py        Die Fensterlogik - ohne tkinter, deshalb prüfbar
  _fenster_tk.py    Die Widgets. Keine Entscheidung, nur Anzeige.
```

`rows.py`, `buecherlisten.py`, `mehrjahresbaende.py`, `excel.py`, `refresh.py`, `sitzung.py`, `cache.py`, `settings.py`,
`paths.py`, `dateien.py` und `fenster.py` importieren **kein FastAPI**. Das ist keine Ordnungsliebe, sondern
die Voraussetzung für den nächsten Abschnitt: Ausnahmen, die nichts über HTTP
wissen, lassen sich an einer Stelle auf HTTP abbilden.

### Ausnahme → HTTP steht an genau einer Stelle

`app/fehler.py` registriert einen Handler je Ausnahme. Vorher tat das jede
Route für sich, mit von Route zu Route driftendem Ergebnis: `BlattFehlt` war im
Lesepfad 500 und im Schreibpfad 503.

| Ausnahme | Status | zusätzlich im Körper |
|----------|--------|----------------------|
| `MappeUngeeignet`, `UngueltigeAenderung` | 400 | — |
| ungültiger Anfragekörper | 400 | — |
| `Konflikt` | 409 | `mtime` |
| `LaeuftBereits` | 409 | `status` |
| `Gesperrt` | 423 | `benutzer` |
| `EinstellungsFehler`, `BlattFehlt` | 500 | — |
| `ExcelFehlt` | 503 | — |

Jede Antwort hat die Form `{"fehler": "<deutscher Klartext>"}`, weil
`app/static/app.js` genau dieses Feld wörtlich anzeigt. **Eine** Route fällt
heraus: `GET /` liefert HTML und fängt ihre Fehler weiterhin selbst, mit
denselben Statuscodes — drei Zeilen JSON im Browserfenster wären für die
Lehrkraft die schlechteste aller Antworten.

`MappeUngeeignet` gibt es nur, damit diese Tabelle eindeutig sein kann: eine
*neu ausgewählte* Datei ohne Raster ist eine Eingabe der Lehrkraft (400), ein
fehlendes Blatt in der Mappe, mit der schon gearbeitet wird, ein Serverzustand
(500). Vorher war beides dieselbe Ausnahmeklasse mit zwei Bedeutungen.

### Der Anfragekörper: Pydantic plus ein deutscher Handler

`app/modelle.py` beschreibt die drei schreibenden Routen als Modelle. Der Grund,
das nicht früher zu tun, war echt: FastAPIs Vorgabeantwort auf einen ungültigen
Körper ist ein englisches, schemaförmiges 422, und die Oberfläche zeigt
`fehler` wörtlich an. Gelöst ist das mit **einem** `RequestValidationError`-
Handler, der die Fehlerliste auf einen deutschen Satz abbildet und dabei den
Statuscode 400 behält. Er gibt insbesondere nie den Eingabewert zurück — bei
`POST /api/anmeldung` wäre das das Passwort.

Was Pydantic bewusst **nicht** prüft: ob `wert` eine schreibbare Zahl ist. Diese
Regel gehört zur Mappe und steht mit ihrer Begründung in `app.excel.pruefe_wert`.

## Aufteilung auf die Repos

```
ausleihe-api/      IServ-Client, hält die .env
sba-dashboard/     app/             ← FastAPI, Vorlagen, Zeilenmodell
                   bestand/core/    ← die gesamte Excel-Logik, netzfrei testbar
                   bestand/update_bestand_auto.py   ← nur noch CLI-Schale
                   buecherlisten/   ← Bücherlisten-Kern, trg_web.py, CLI
                   mehrjahresbaende/ ← Vergleich zweier Schuljahre, CLI
```

Bis 2026-09-18 waren `bestand/` und `buecherlisten/` ein drittes Repo,
`sba-bestand`, das hier als Pfad-Abhängigkeit eingebunden war. Die Trennung
kostete drei Repos, zwei mypy-Läufe, zwei Testsuiten, je einen Checkout-Schritt
pro CI-Job und ein Geschwister-Layout, das jeder Klon kennen musste — für zwei
Pakete mit genau einem Leser. Ein Paketrand zwischen zwei Ordnern derselben
Anwendung trennte nichts, was getrennt gehörte. Herkunft und Rest-Verpflichtung
(das eingefrorene GitHub-Repo für `sba-launcher`) stehen in
[`bibliothek.md`](bibliothek.md) und [`verteilung.md`](verteilung.md).

**Die Schichtung selbst bleibt, und darauf kommt es an:** `bestand/core/` liest
kein `os.environ`, lädt keine `.env`, parst keine Argumente und schreibt nichts
nach stdout. Der IServ-Client wird **injiziert**. Genau deshalb können ein
Webserver und ein Kommandozeilenskript dieselben Funktionen aufrufen, und
deshalb laufen beide Testsuiten ohne Netz und ohne die echte Mappe: sie bauen
sich ihr Prüfblatt mit `bestand.core.testing.build_workbook`, das die vier
Befunde oben im Kleinen nachbildet. Die Grenze ist seit der Zusammenlegung eine
Ordner- statt einer Repo-Grenze — nicht weniger verbindlich, nur billiger.

### Die Paketgrenze ist geprüft, nicht nur beschrieben

`bestand/py.typed` gibt es seit dem 2026-09-05. Vorher waren `Snapshot`,
`GridEntry`, `UpdateResult` und `BestandConfig` für mypy hier schlicht `Any`:
sie standen in den Signaturen von `app/refresh.py` für den Leser, geprüft wurde
an der Grenze nichts. Ein vertauschtes Argumentpaar wäre erst zur Laufzeit
aufgefallen.

Zwei Dinge waren dafür nötig, und das zweite ist das unerwartete:

1. Der Marker selbst plus sein Eintrag in `[tool.setuptools.package-data]` von
   `sba-bestand` — `packages.find` sammelte nur `.py`-Dateien ein.
2. `mypy_path = "../sba-bestand"` **hier**. Der editable-Install von setuptools
   legte in `site-packages` keinen Paketordner ab, sondern einen Import-Finder
   (`__editable___sba_bestand_0_1_0_finder.py` plus `.pth`). mypy liest
   `sys.path`, nicht die Import-Hooks der Laufzeit, und sah das Paket damit
   überhaupt nicht — der Marker allein hätte nichts geändert. Nachgeprüft mit
   `reveal_type`, nicht am ausbleibenden Fehler.

Beide Punkte sind mit der Zusammenlegung erledigt: `bestand/` liegt im
Projektbaum, mypy findet es ohne Pfad und ohne Marker, und es steht seit dem
2026-09-18 selbst in `files` — die Prüfung des Bibliothekscodes ist damit von
einem zweiten Repo hierher gewandert, nicht weggefallen. Der Marker bleibt
trotzdem liegen: er kostet nichts und deckt weiter den Klon, den `sba-launcher`
zieht.

Was bleibt, ist die Regel dahinter: in `[tool.mypy]` steht **kein** globales
`ignore_missing_imports`, sondern nur die namentliche Ausnahme. Global gesetzt
würde es einen Bruch der Pfad-Auflösung lautlos verschlucken — `ausleihe` fiele
auf `Any` zurück, und kein Lauf würde rot.

Die CI baut das Geschwister-Layout im Workspace nach (`sba-dashboard/` und
`ausleihe-api/` nebeneinander), der relative Pfad trägt dort also genauso.

Am selben Tag bekam `ausleihe-api` dieselbe Behandlung — es war die letzte
Stelle, an der eine Paketgrenze unkontrolliert war, und sie stand in **beiden**
Nachbar-Repos unter `ignore_missing_imports`. Dasselbe Muster, dieselbe Falle:
Marker plus `package-data`, `mypy_path` um `../ausleihe-api` erweitert (mypy
trennt mehrere Pfade am Komma; ein Doppelpunkt wäre unter Windows Teil eines
Laufwerksbuchstabens), und wieder mit `reveal_type` nachgeprüft — vorher
viermal `Any` bei grünem Lauf.

Was das hier konkret bringt, sind zwei Stellen in `app/refresh.py`:

- `fehlerabbildung()` bildet `AuthError`, `ForbiddenError` und `TransportError`
  auf 401/403/504 ab. Ein Tippfehler in einem dieser Namen war vorher kein
  Fehler, sondern ein `Any`, das jedes `isinstance` klaglos schluckte.
- `melde_an()` setzt `client_factory = AusleiheClient`. Erst jetzt prüft mypy,
  dass die Klasse überhaupt zu `ClientFabrik` passt — also mit drei Strings
  aufrufbar ist und etwas mit `login() -> None` zurückgibt. Gegengeprüft: eine
  andere Klasse aus `ausleihe` an derselben Stelle wird abgelehnt.

`ausleihe.*` steht unter `follow_imports = "silent"` — Typen benutzen, aber
Meldungen aus dem Bibliothekscode dort melden, wo er gepflegt wird.
`ausleihe-api` hat dafür einen eigenen mypy-Lauf und prüft in seiner CI mit.

`bestand.*` und `buecherlisten.*` standen bis 2026-09-18 aus demselben Grund
dort. Mit dem Wegfall ihres eigenen Laufs wäre `silent` aber kein
Arbeitsteilungs-Vermerk mehr, sondern ein blinder Fleck — sie werden hier
geprüft, seit 2026-10-19 auch `buecherlisten.core.layout` (seit 2026-12-10
das Paket `buecherlisten.core.pdf` hinter `layout.py`); nur reportlab selbst
bleibt ohne Typen (`ignore_missing_imports`).

Damit liefern beide Repos `py.typed`, und namentlich ausgenommen bleibt nur, was
wirklich keines hat: `openpyxl.*`, `isbnlib.*`, `reportlab.*`, `requests.*` und
`dotenv.*`.

## Warum 127.0.0.1

Die Mappe enthält Anmeldezahlen je Jahrgang. Ein Server, der im Schulnetz
lauscht, macht daraus eine offene Seite ohne Anmeldung. Das Dashboard hört
ausschließlich auf die Loopback-Adresse; wer es benutzt, sitzt am Rechner.

### Was die Bindung allein nicht abdeckt

Sie hält das **Netz** ab, nicht den **Browser** auf demselben Rechner. Zwei
Wege blieben deshalb bis zum 2026-09-05 offen, und beide sind nicht
theoretisch:

- **Auslösen von einer fremden Seite.** `POST /api/beenden` nimmt keinen
  Körper. Eine beliebige Seite im Nachbartab kann sie mit einem einfachen
  `fetch` auslösen — kein Preflight nötig. Die Antwort bleibt der fremden
  Seite verborgen, die Wirkung nicht: das Dashboard ist zu.
- **DNS-Rebinding.** Eine fremde Domain, deren DNS-Eintrag auf 127.0.0.1
  zeigt, gilt dem Browser als eigene Herkunft. Ihre Seite darf `GET /` und
  `/api/rows` lesen **und auswerten** — also genau die Zahlen, deren
  Offenlegung dieser Abschnitt einen Datenschutzvorfall nennt.

Dagegen stehen zwei Schichten (`app/sicherheit.py`), und sie greifen an
verschiedenen Stellen:

| Schicht | Prüft | Fängt |
|---------|-------|-------|
| `TrustedHostMiddleware` | `Host` gegen `127.0.0.1`/`localhost` | DNS-Rebinding, auch auf den Lesewegen |
| `HerkunftMiddleware` | `Origin` bei POST/PUT/PATCH/DELETE | die fremde Seite im Nachbartab |

Gegen Rebinding hilft der Origin-Vergleich **nicht** — die Herkunft *ist* dann
dieselbe; nur der `Host`-Kopf trägt weiter den Namen des Angreifers. Umgekehrt
hilft die Host-Prüfung nicht gegen den Nachbartab, der das Dashboard korrekt
unter `127.0.0.1` anspricht. Deshalb beide.

Der Port wird in beiden Fällen nicht geprüft: `app.start.freier_port` weicht
bei belegtem Port aus, ein zweites Fenster läuft also regulär unter einem
anderen. Ein fehlender `Origin` gilt als erlaubt — ein Browser setzt ihn bei
jeder zustandsändernden Anfrage einer fremden Seite, ohne ihn kommt die
Anfrage aus `curl` oder `tools/diagnose.py`, und die laufen ohnehin schon auf
diesem Rechner.

Das ist **keine Anmeldung**. Wer am Rechner sitzt, darf weiterhin alles.

Praktische Folge für Tests: der `TestClient` schickt `Host: testserver` und
bekäme sonst durchweg 400. `tests/conftest.py` setzt deshalb
`base_url="http://127.0.0.1"`.

### Ausnahme: der Entwicklungs-VPS hinter Tailscale Serve (2026-10-19)

Auf dem VPS soll das Dashboard, wenn es dort von Hand gestartet wird, auch von
einem zweiten Rechner im Tailnet aus erreichbar sein. Die Bindung bleibt dabei `127.0.0.1`;
`tailscale serve --bg --http=8765 http://127.0.0.1:8765` reicht es ins Tailnet
weiter, erreichbar als `http://<vps-name>:8765`. Welche Geräte überhaupt bis
zum VPS durchkommen, legt die Tailnet-Richtlinie fest, nicht das Dashboard.

Der Browser spricht das Dashboard dann unter dem Tailnet-Namen an, und beide
Schichten oben würden ihn ablehnen. `SBA_ZUSATZ_HOSTS` (kommagetrennt) nimmt
diesen Namen in die Liste auf, für `Host` und `Origin` zugleich.
`START.sh` liest die Variable aus einer nicht versionierten `start.local.env`
neben sich. Muster mit `*` werden verworfen, sonst schaltete Starlette die
Host-Prüfung ab. Ohne die Variable, also auf jedem Schulrechner, ändert sich
nichts.

Grenzen: ohne Bildschirm startet das Dashboard ohne Fenster, also ohne
Anmeldemaske; ein IServ-Abruf braucht dann `POST /api/anmeldung`. Die
Anmeldung gilt je laufender Instanz und damit für alle, die sie gerade
benutzen. Weicht `freier_port` auf 8766 aus, verfehlt die Serve-Zuordnung den
Port.

Die Konsole nennt seit 2026-10-30 unter „Im Tailnet:" die Adressen
`http://<name>:<port>/` für jeden Namen aus `SBA_ZUSATZ_HOSTS`, weil
`127.0.0.1` dem zweiten Rechner nichts nützt. Ist der Start ausgewichen,
steht dort stattdessen, dass diese Instanz im Tailnet nicht erreichbar ist
(`app/start.py`, `tailnet_adressen`).

## Warum die Mappe nie im Speicher bleibt

Sie liegt auf einem Netzlaufwerk und kann jederzeit in Excel geöffnet oder von
jemand anderem gespeichert werden. Jede Anfrage lädt sie neu und merkt sich nur
die Änderungszeit. Ein gehaltenes Workbook würde still veralten und beim
Speichern fremde Änderungen überschreiben.

## Der Schreibpfad: vier Schutzschichten

`POST /api/cell` ändert genau eine Zahl. Vier Schichten stehen davor, und alle
vier sind nötig:

**Kein freier Zellbezug.** Die Route nimmt den Zeilenschlüssel entgegen
(`0:Deutsch:C3`), nie eine Referenz wie `"K3"`. Der Schlüssel wird gegen das
*frisch geparste* Raster aufgelöst. Ein Bearbeiter, der eine Zeile einfügt,
verschiebt damit keine Zahl in die falsche Zelle — und ein manipulierter Aufruf
kann keine beliebige Zelle der Mappe beschreiben. Schreibbar ist seit dem
2026-09-05 nur noch `bestellt` (`SCHREIBBARE_SPALTEN` in `app/excel.py`).

Der Grund ist inhaltlich, nicht technisch: `angemeldet` und `bestand` kommen aus
IServ und werden bei jedem Abruf überschrieben — eine Eingabe dort hielt bis zum
nächsten Abruf und sah bis dahin aus wie eine Zahl, auf die man sich verlassen
kann. `zu bestellen` ist eine Formel. Übrig bleibt `bestellt`: es kommt aus dem
Blatt `bestellt` derselben Mappe, und was dort (noch) nicht steht, lässt der
Abruf seither unangetastet stehen (siehe „Der Abruf"). Es ist damit die einzige
Spalte, in der eine Eingabe von Hand Bestand hat — und die Oberfläche zeigt auch
nur dort ein Eingabefeld.

**Optimistisches Sperren.** Der Browser muss die `mtime` mitschicken, die er beim
Laden gesehen hat. Weicht sie ab, hat jemand anderes gespeichert (oder der
Abruf lief) → HTTP 409, die Seite lädt neu. Ohne diese Prüfung würde ein Klick
in einem seit einer Stunde offenen Tab stillschweigend einen frischen Abruf
überschreiben.

**Schreibvorgänge serialisieren.** `arbeitsmappe_sperren` hält ein lokales
Thread-Schloss und zusätzlich eine Betriebssystem-Sperre auf einer Sidecar-Datei
neben der Mappe. Die Sperre umfasst Laden, Versionsprüfung, Änderung und
Speichern. Manuelle Änderungen und Refresh verwenden denselben Weg. Dadurch
können zwei Prozesse nicht beide dieselbe alte Fassung laden und nacheinander
speichern. Auf dem SMB-Laufwerk gilt dies, sofern der Server Dateisperren
weitergibt.

**Atomar speichern.** `atomic_save_workbook` (in `bestand.core`, nicht mehr im
IServ-Client — siehe [`verteilung.md`](verteilung.md)) schreibt in eine Nachbardatei,
`fsync`t und ersetzt dann per `os.replace`. Ein Abbruch mittendrin — WLAN weg,
Akku leer — lässt die alte Mappe unberührt. Jeder Speichervorgang legt zusätzlich
ein Backup in `backups/` an; der Ordner wird auf `backups_behalten` (Standard 30)
gekürzt, sonst füllt er auf dem Netzlaufwerk unbemerkt zu.

### "Die Datei ist in Excel geöffnet"

Der häufigste Fehler im Alltag. `PermissionError` beim Ersetzen heißt unter
Windows praktisch immer: die Mappe ist offen. Das wird zu HTTP **423** mit
Klartext. Liegt eine `~$<name>.xlsx` daneben, steht der Benutzername darin und
wird mitgenannt.

Das Format dieser Datei ist unangenehm: Byte 0 ist die Länge des Namens,
danach folgt er — je nach Excel-Version als UTF-16LE ab Byte 2 oder als 8-Bit-Text
ab Byte 1. Beides blind zu probieren reicht nicht: `j.klein` als UTF-16 gelesen
ergibt druckbaren CJK-Unsinn, der als Name durchginge. Byte 1 entscheidet — in
der UTF-16-Fassung ist es das Nullbyte des ersten Zeichens.

Eine vorhandene `~$…`-Datei allein blockiert das Schreiben **nicht**: sie kann
verwaist sein (Excel abgestürzt). Erst der echte `PermissionError` ist einer.
Die Startseite weist trotzdem darauf hin.

## Die Mehrjahresbände-Übersicht

Am Schuljahreswechsel muss jede Klasse wissen, welche Bücher abzugeben sind und
welche bleiben. Die Auskunft steht schon in IServ: vergleicht man die
Jahrgangs-Bücherlisten des abgelaufenen Schuljahres mit denen des neuen, ergibt
sich jede Zelle von selbst. Die Regeln stehen vollständig in
[`mehrjahresbaende/README.md`](../mehrjahresbaende/README.md); hier stehen die
drei Entscheidungen dahinter.

**Die Exceldatei bleibt die Ausgabe, nicht das Dashboard.** Die Übersicht wurde
seit Jahren in `Mehrjahresbände Schulbuchausleihe.xlsx` gepflegt, und dort sucht
sie jede Kollegin auch dann, wenn dieses Programm nicht läuft, nicht startet
oder niemanden mehr hat, der es pflegt. Sie wird deshalb in **dieselbe Datei mit
demselben Aufbau** geschrieben — Aufgabenfelder als verbundene Kopfzellen,
gedrehte Fachnamen, Legende darunter — und liegt neben der Bestandsmappe, im
selben Ordner (`Einstellungen.mehrjahresbaende_pfad`). Das ist der Grund, warum
auch die Sonderfall-Buchstaben mit ausgeschriebenen Buchtiteln in die Legende
wandern: eine Marke, die nur das Dashboard auflösen kann, wäre auf Papier
wertlos.

Die Gestaltung wird dabei **gerechnet und nicht aus der alten Datei geklont**:
Spalten kommen und gehen (ein neues Fach, ein Fach ohne Aufgabenfeld), und ein
geklonter Stil aus der fünften Spalte passt dann an keiner Stelle mehr. Die
Regeln (ungerade Zeilen grau, links dick, zwischen den Fächern gestrichelt, am
Anfang eines Aufgabenfelds mittel) sind aus der vorhandenen Datei abgelesen und
stehen in `mehrjahresbaende/core/mappe.py`.

Zeilen gibt es nur für die Jahrgänge, die im Vorjahr **mindestens ein**
leihbares Buch hatten. Eine Zeile aus lauter `---` wäre keine Auskunft, sondern
eine Frage danach, warum sie dasteht.

**Die Seite liest die Datei, nicht IServ.** Die Bücherlisten-Seiten laden bei
jedem Aufruf live (siehe `app/buecherlisten.py`) — die Übersicht nicht. Sie ist
eine Entscheidung, keine Abfrage: sie entsteht einmal im Jahr, wird von Hand
nachkorrigiert, und genau der korrigierte Stand soll auf der Seite stehen. Nur
„Aus IServ erzeugen" geht ins Netz, und nur das braucht eine Anmeldung.

**„Erzeugen" überschreibt, es führt nicht zusammen.** Ein Lauf schreibt alle
Zellen neu, auch die von Hand geänderten; die Oberfläche fragt vorher. Die
Alternative wäre, gerechnete und nachgebesserte Werte in derselben Datei
nebeneinander zu halten — nach einem Jahr wüsste niemand mehr, welche Zelle
welcher Art ist, und die Datei hätte zwei Wahrheiten statt einer. Erhalten
bleibt nur die **Spaltenfolge** der vorhandenen Datei: wer sie kennt, soll seine
Fächer wiederfinden.

Der Schreibpfad ist derselbe wie bei der Bestandsmappe — Schloss, `mtime`-Vergleich,
atomar ersetzen, Sicherung in `backups/` (siehe oben, „Der Schreibpfad"). Eine
zweite, laxere Fassung für die zweite Datei wäre genau die Drift, gegen die die
erste angetreten ist.

## Die Buchplanung: Listen freigeben, Einführung und Ausmusterung

Eine Bücherliste ist über ein Schuljahr hinweg ein Arbeitsablauf: die
Fachkonferenzleitungen geben ihre Fächer frei, dabei werden Bücher eingeführt und ausgemustert, und
Fachschaften bitten darum, Exemplare zurückzulegen. IServ hält nichts davon
fest. Die Regeln stehen vollständig in
[`buecherlisten/planung/README.md`](../buecherlisten/planung/README.md); hier stehen die vier
Entscheidungen dahinter.

**Eine Exceldatei je Schuljahr, nicht eine Datenbank.** Derselbe Grund wie bei
den Mehrjahresbänden: fällt das Dashboard aus — etwa nach einem IServ-Update —,
liegt der Stand weiter auf dem Gruppenlaufwerk und ist ohne dieses Programm
lesbar. Je Schuljahr eine eigene Datei, weil der Stand des Vorjahres beim
Wechsel nicht überschrieben, sondern zum Nachschlagen liegen bleiben soll;
der Dateiname trägt das Schuljahr (`Einstellungen.buchplanung_pfad`).

**Das ausgewählte Schuljahr, nicht das laufende** (seit 2026-12-04). Der
Reiter „Schuljahr“ wählt, welches Schuljahr die Bücherlisten zeigen, bis zum
nächsten Programmstart (`app/schuljahr.py`, `AppZustand.schuljahr` in `app/zustand.py`). Angeboten
wird dabei auch das Schuljahr nach dem neuesten in IServ, weil die Planung
beginnt, bevor IServ es anlegt. Für dieses Schuljahr zeigen die Seiten die
Datei allein, ohne Vergleich (`Buecherlisten.in_iserv`, `ohne_vergleich`);
Bestand und Mehrjahresbände bleiben vorerst beim laufenden. Angelegt wird die
Datei auf einem von drei Wegen (`buecherlisten/planung/anlegen.py`).

Schlüssel ist dabei immer die **Kennung** des Schuljahrs (`2026/2027`), nie
sein Anzeigename (`Schuljahr 26/27`). IServ liefert beides im selben Objekt,
und sie sehen sich ähnlich genug, um verwechselt zu werden — mit zwei Folgen:
der nächste Abruf fragt nach einem Schuljahr, das es nicht gibt (`Nicht
gefunden: /schoolyears/Schuljahr%2026%2F27`, am 2026-09-19 passiert), und die
Planungsstatus lassen sich nicht mehr rechnen, weil aus „Schuljahr 26/27"
keine Jahreszahl zu lesen ist. `Buecherlisten` trägt deshalb beide Felder
getrennt (`schuljahr` für die Anzeige, `kennung` als Schlüssel), und die
Testfakes geben ihnen **verschiedene** Werte — ein Fake, in dem beide gleich
sind, hätte den Fehler mitgetragen.

**Ein Bücher-Blatt, zwei Schlüsseltabellen daneben.** `Buchreihen` trägt jeden
Titel **einmal**, mit einer Bemerkung je Buch; `Fächer & Jahrgang` hat eine Zeile je
(ISBN, Fach, Jahrgang) mit Einführung, Ausmusterung, je einer Bemerkung dazu
(seit 2026-12-04), der Entscheidung über
beide Anträge (Änderungsliste) und der Bestätigung der Fachkonferenzleitung; `Rücklage` eine Zeile je (ISBN, Fach). Dazu `Info` mit
Schuljahr, Stand und Legende. Bis 2026-09-20 standen die Bücher dreimal in der
Mappe, einmal je Achse (Verlag, Fach, Jahrgang), dazu ein eigenes Blatt für die
Fachbestätigung — dieselben Titel an drei Stellen, und wer die Datei öffnete,
musste erst herausfinden, welche Liste er vor sich hatte. Widerspruchsfrei
bleibt die Mappe durch **eine** Regel: aus jedem Blatt wird nur seine eigene
Eintragungs-Spalte zurückgelesen, alles andere wird bei jedem Schreiben neu
gesetzt. Dieselbe Regel wie beim Mehrjahresbände-Blatt.

**Gespeichert je Zeile, bestätigt je Fach — ganz oder gar nicht
(2026-10-30).** Kürzel und Datum der Fachkonferenzleitung stehen in den
Zeilen auf `Fächer & Jahrgang`, gesetzt und gelöscht werden sie aber immer für
das ganze Fach. Eine Liste ist `offen`, `Antrag ausstehend` oder `bestätigt`;
einen Zwischenstand „teilweise" gibt es nicht mehr. Bestätigen lässt sie sich
erst, wenn kein Antrag auf Einführung zum laufenden oder Ausmusterung nach dem
vorigen Schuljahr mehr offen ist.

Eingetragen wird die Bestätigung **nur** über das Menü „Liste bestätigen" oben
auf der Fach-Seite — das Planungsmenü eines Buchs kennt weder Kürzel noch
Datum. Nach jeder Eintragung entscheidet `halte_bestaetigung` für jedes
bestätigte Fach: ändert sich die Liste **des laufenden Schuljahrs**
(`verfallsgruende`), verfällt die Bestätigung in allen Zeilen; sonst übernimmt
eine neue Zeile sie. Eine Ausmusterung, die erst in drei Jahren greift, ändert
nichts an der Liste, die bestätigt wurde. Wird ein Buch dagegen ab sofort
eingeführt oder ist es ab sofort weg — die Fachkonferenzleitung hat diese
Liste nie gesehen. Die Regeln stehen in `buecherlisten/planung/README.md`.

**Die Einführung sagt, ob ein Jahrgang eingeführt oder geplant ist.** Eine
Zeile auf `Fächer & Jahrgang` ohne Einführung ist eingeführt — so kommen die
Paare aus den Bücherlisten an —, eine mit Einführung ist geplant. Zwei Dinge
hängen daran: das Menü lässt die Einführung eines eingeführten Jahrgangs nicht
ändern (daran ist nichts mehr zu entscheiden) und verlangt sie für einen
geplanten, und ein entfernter geplanter Jahrgang verschwindet wirklich, statt
als leere Zeile zurückzukommen. Bis 2026-09-25 stand das in einer eigenen
Spalte `in der Bücherliste`; eine zweite Spalte `in IServ` auf `Buchreihen`
markierte von Hand angelegte Bücher und ist ebenfalls entfernt, seit die Datei
IServ-Werte nicht mehr festhält (siehe unten).

**In der Datei steht das laufende Schuljahr und aus dem Vorjahr, was leihbar
war.** Ein Kaufbuch, das aus der Bücherliste verschwindet, liegt in keinem
Regal der Schule — es gibt daran nichts zurückzulegen. Dasselbe `leihbar`
entscheidet deshalb auch, ob sich eine **Rücklage** eintragen lässt; bei einem
Kaufbuch fehlt der Block im Menü, und der Server weist sie ab.

**`leihbar` steht je (Fach, Jahrgang), nicht je Buchreihe** (seit 2026-10-10),
wie `borrowable` in IServ am Eintrag einer Jahrgangsliste. Wechselt es in
einem schon geführten Jahrgang, endet dessen Zeile mit dem Vorjahr und eine
neue beginnt mit dem Schuljahr — ein Paar hat dann zwei Zeilen, unterschieden
an der Einführung, ohne Überschneidung. So bleibt nachvollziehbar, bis wann
ein Buch verliehen wurde, und der Wechsel läuft als Antrag über die
Änderungsliste wie jede andere Einführung und Ausmusterung. Einzelheiten in
`buecherlisten/planung/README.md`.

Die **Ausmusterung** hängt seit 2026-09-20 nicht mehr daran. Vorher nahm die
Spalte nur bei leihbaren Büchern einen Wert an — das verwechselte zwei Dinge:
ausgemustert wird eine Bücherliste, nicht ein Bestand. Auch ein Kaufbuch steht
bis zu einem Schuljahr auf der Liste und danach nicht mehr.

**Kein Status wird gespeichert, jeder wird gerechnet.** „bestätigt",
„Antrag ausstehend", „läuft aus" folgen aus den eingetragenen Werten
(`buecherlisten/planung/modelle.py`). Ein gespeicherter Status könnte den Werten
widersprechen, aus denen er stammt, und niemand wüsste, welcher recht hat.

**Preise werden nicht bestätigt (seit 2026-09-24).** Die Preisprüfung — je Buch
und je Verlagsliste, mit „geprüfter Preis", Kürzel und Datum auf `Buchreihen` —
ist entfernt. Der Preis gilt, wie er in IServ steht; auf `Buchreihen` bleibt nur
die Bemerkung je Buch.

**Der Abgleich führt zusammen, er überschreibt nicht.** Anders als bei den
Mehrjahresbänden: dort ist die Datei die gerechnete Ausgabe eines Vergleichs,
hier ist sie der Arbeitsstand von vier Personen. Aus IServ kommen Titel,
Verlag, die (Fach, Jahrgang)-Paare und die Preise; alles von Hand Eingetragene
bleibt, solange sein Schlüssel existiert. Was wegfällt — ein Buch, das im
laufenden Schuljahr nicht mehr vorkommt und auch im Vorjahr nicht leihbar war
—, fällt **mit einer Warnung** weg, die im Blatt `Info` landet.

Eingetragen wird in den Bücherlisten-Seiten selbst (Fach: Freigabe,
Einführung, Ausmusterung, Rücklage), nicht auf einem eigenen Reiter —
dort stehen die Bücher ohnehin. Der Schreibpfad ist wieder derselbe: Schloss,
`mtime`-Vergleich, atomar ersetzen, Sicherung.

**Je Buch ein Menü, kein Aufklapper.** In der Fach-Ansicht öffnet ein Klick auf
die Buchzeile einen `<dialog>` im Aufbau des Druckmenüs: Einführung und
Ausmusterung je Jahrgang, „+ Jahrgang" für eine Neueinführung, die Rücklage,
darunter Abbrechen und Speichern. Bis 2026-09-20 stand das als eingeklappte
Tabellenzeile unter dem Buch, und **jedes Feld** speicherte für sich beim
Verlassen. Beides ist entfallen:

* Ein Menü speichert auf einen Knopfdruck, also auch mehrere Jahrgänge und die
  Rücklage auf einmal. Nacheinander abgeschickte Einzelanfragen würden an der
  zweiten am `mtime`-Vergleich scheitern — schon die erste schreibt die Datei
  neu. Deshalb gibt es `POST /api/buchplanung/buch`: alle Zeilen eines
  (Buch, Fach) in **einem** Schreibvorgang. `zeilen` ist dabei der ganze Stand,
  nicht eine Liste von Änderungen — das Menü zeigt alles, also schickt es auch
  alles zurück, und ein fehlender Jahrgang heißt „gelöscht".
* Der Inhalt des Menüs steht je Buch fertig gerendert in einem `<template>` und
  wird beim Öffnen in den einen Dialog der Seite geklont. Eine zweite Fassung
  der Darstellung in JavaScript wäre die Doppelung, die mit der Vorlage
  auseinanderläuft; ein `<tr hidden>` je Buch war es nicht, wurde aber von
  `static/sortieren.js` beim Sortieren von seiner Buchzeile getrennt.

**Verglichen wird der Eintrag, nicht die Datei (2026-10-30).** Die Menüs der
Fach-Seite (Buchmenü, „Liste bestätigen", „Bestätigung zurückziehen") schicken
statt der `mtime` den Schnappschuss des Eintrags mit, den sie beim Öffnen
gezeigt haben (`vorher`, gebaut von `eintrag_stand`/`fach_stand` in
`app/planungsansicht.py`). Der Server rechnet denselben Schnappschuss unter dem
Schloss aus der Datei neu (`_aendere`, `Eintrag`): ist er gleich, wird
gespeichert — auch wenn inzwischen jemand ein anderes Buch geändert hat. Ist
er anders, antwortet er mit 409 und dem neuen Stand; das Menü „Unterschiede"
legt dann neuen Stand und Eingabe nebeneinander, führt zusammen, was nur eine
Seite geändert hat, und lässt je Widerspruch per Haken wählen (`dreiwege` in
`static/buchplanung.js`). Einführung und Ausmusterung werden dabei als
Zeitstrahl verglichen (`zeitstrahl`, Regel vom 2026-12-04), je Jahrgang: hat nur eine Seite ihn gegenüber `vorher` geändert oder beide gleich, gilt das.
Sonst wird gewählt - sind nur Bemerkungen verschieden, in der Tabelle wie der
Preis, sonst im Zeitstrahl vom ersten bis zum letzten Punkt („ab", „bis", auch
„seit jeher" und „ohne Ausmusterung"), den nur eine Seite hat, mit einem Häkchen
je solchem Punkt: links der neue Stand, rechts die Eingabe, in der Mitte das
Ergebnis. Ob die Wahl aufgeht, prüft die Kette (auf eine Einführung folgt eine
Ausmusterung derselben Art oder nichts mehr, auf eine Ausmusterung eine
Einführung oder nichts). Die Anträge-Seite und der Abgleich bleiben beim
`mtime`-Vergleich.

**Erst warnen, dann verfallen lassen.** Kostet eine Eintragung im Buchmenü die
Bestätigung der Fachliste (`verfallsgruende`), schreibt der Server ohne
`verfall_ok` nichts, sondern antwortet mit den Gründen (`warnung`). Das Menü
zeigt sie über den Knöpfen, und „Speichern" heißt dann „Trotzdem speichern";
jede weitere Eingabe nimmt das zurück.

Im Menü wird der **Stand** einer Rücklage (`gewünscht`/`zugesagt`/
`zurückgelegt`) nicht gesetzt: die Fachschaft äußert einen Wunsch, sie sagt ihn
sich nicht selbst zu. Ein schon eingetragener Stand bleibt beim Speichern
stehen. Gewünschte Rücklagen stehen in der Bücherliste in einer eigenen Spalte
zwischen `Leihbar` und `Status` — und nur dann, wenn diese Liste überhaupt eine
hat: eine Spalte aus lauter leeren Zellen ist der Normalfall und sagt nichts.

Was geplant ist, steht danach in der **Jahrgang-Spalte** der Bücherliste:
`7 (ab 2028/2029), 8 (ab 2028/2029)` bzw. `9 (bis 2029/2030)`. Der Zusatz
hängt immer am einzelnen Jahrgang, auch wenn er für alle gleich ist
(seit 2026-09-25) — so ist jeder Jahrgang für sich lesbar, und eine
gestaffelte Einführung sieht nicht anders aus als eine gemeinsame. Sortiert
wird weiter nach den nackten Jahrgängen (`data-wert`).

**Korrekturen an der Buchreihe (2026-09-24).** Vor Einführung und Ausmusterung
steht im Menü der Block „Buchreihe“ (ISBN, Titel, Verlag, Neupreis,
Leihgebühr), nachgebaut nach dem IServ-Dialog „Buchreihe bearbeiten“.
Gespeichert wird in der Buchplanungs-Datei, **nicht** in IServ: ein
Schreibzugriff dort wäre der erste des Dashboards und stünde gegen die
Nur-GET-Regel der Ausleihe-API. Die ISBN ist der Schlüssel und im Menü nur zu
lesen (grau, `readonly`). Deshalb braucht die Änderung kein eigenes Blatt: sie
steht auf `Buchreihen` in der Zeile des Buchs.

Seit 2026-09-25 hält die Datei **keine IServ-Werte** mehr fest. Bis dahin trug
eine geänderte Zelle den IServ-Wert als Kommentar, und an ihm unterschied der
Abgleich eine Korrektur von einem veralteten Wert. Seit die Datei das Soll ist
und die Seiten bei jedem Öffnen live gegen IServ vergleichen, war der
Kommentar nur noch eine zweite, schnell veraltete Kopie dessen, was der
Vergleich ohnehin zeigt. Die Eingabe gilt jetzt, wie sie ist; ein leerer Preis
ist leer. Im PDF wirken die Werte der Datei an **einer** Stelle:
`buecherlisten/core/daten.py::wende_korrekturen_an` bzw. `korrigiere_eintrag`
legen sie für jedes Buch der Datei auf die Rohdaten jeder Bücherliste, bevor
irgendetwas sie auswertet - auch das Gruppieren nach Verlag. Die
Verlagsvorschläge im Feld „Verlag“ filtern auf
„beginnt mit“ und sind ein eigenes kleines Typeahead: `<datalist>` filtert in
Chrome auf „enthält“ und lässt sich nicht wie IServ gestalten.

**Bücher hinzufügen (2026-09-25).** Mit „+ Buch hinzufügen“ unter der
Fach-Liste (seit 2026-12-05 „Buchreihe hinzufügen“, grün wie die
Hinzufügen-Knöpfe bei IServ) öffnet sich dasselbe Menü mit freier ISBN
(`POST /api/buchplanung/buch/neu`, `abgleich.py::fuege_buch_hinzu`).
Dasselbe Typeahead schlägt bei ISBN und Titel die Bücher anderer Fächer vor,
und ein Treffer füllt die Buchreihe. Eine unbekannte ISBN legt ein Buch an, das
nur in der Datei steht: auf `Buchreihen` hat es „in IServ: nein“. Ohne diese
Markierung verwürfe der nächste Abgleich es als verschwunden. Auf der Fach-Seite
steht es als normale Zeile mit „(ab …)“ im Jahrgang. Die Seite ist sonst live
aus IServ, deshalb hängt `app/planungsansicht.py` diese Zeilen an.

## Die Anmeldung: einmal im Fenster, mit Zeitschloss

`POST /api/anmeldung` prüft die Zugangsdaten **synchron** (`AusleiheClient(...)`,
`login()`) und antwortet erst dann. Nur an dieser Stelle lässt sich
"Passwort falsch" noch als 401 beantworten; wäre die Anmeldung Teil des
Hintergrundlaufs, stünde der Fehler in einem Statusobjekt, das niemand liest.

Bis zum 2026-09-10 war das der Körper von `POST /api/refresh`: **jeder** Abruf
brachte Benutzername und Passwort mit, der Browser fragte beide jedes Mal neu ab,
und das Passwort überlebte die eine Anfrage nicht. Mit dem Programmfenster
(`app/fenster.py`) meldet man sich einmal an; `/api/refresh` nimmt keinen Körper
mehr und holt den angemeldeten Client aus `AppZustand.anmeldung` (`app/zustand.py`).

### Warum das Passwort jetzt im Speicher liegt

Weil es nicht anders geht. `AusleiheClient` hält das Passwort selbst
(`ausleihe/client.py`) und **braucht** es weiter: läuft die IServ-Sitzung ab,
meldet er sich bei einem 401 selbsttätig neu an. Einen angemeldeten Client ohne
Passwort gibt es nicht — "nur die Sitzung halten" wäre eine Zusage, die das
Programm nicht einhalten könnte.

Die Zusage, die stattdessen gilt und die `tests/test_sitzung.py` festhält:

* **Zwei Besitzer, eine Lebensdauer.** Das Passwort liegt im Client-Objekt und
  in der WebDAV-`Verbindung` (`app/webdav.py`, seit 2026-12-08), über die die
  Mappen im IServ gelesen und gespeichert werden. Beide entstehen bei derselben
  Anmeldung und fallen gemeinsam weg. Sonst liegt es nirgends — nicht in einem
  Feld von `Anmeldung`, nicht im Fortschrittszustand des Abrufs, nicht in einer
  Antwort und nicht im Log. `Anmeldung.__repr__` lässt den Client bewusst aus,
  `Verbindung` nimmt das Passwort nicht ins `repr`; `status()` gibt nur
  Benutzername und Restzeit.
* **Nie auf der Platte.** Anders als Server und Ordner, die in der
  Benutzerkonfiguration landen, wird hiervon nichts gespeichert.
* **Ein Zeitschloss, 30 Minuten.** `Anmeldung` verwirft Client und Verbindung
  nach einer halben Stunde ohne Benutzung. Benutzung ist ein Abruf, ein
  Entscheid in der Änderungsliste und jeder Zugriff auf eine Mappe im IServ
  (`Anmeldung.verbindung()`). Das ist der einzige wirksame Hebel auf die
  Liegezeit: er verkürzt sie von "bis der Laptop abends zuklappt" auf die
  tatsächliche Arbeitsphase. `GET /api/anmeldung` zählt dabei **nicht** als
  Benutzung — der Fenster-Timer fragt alle 15 Sekunden, und würde das die Frist
  verlängern, liefe sie nie ab.

Was ausdrücklich **nicht** zugesagt wird: dass das Passwort nach dem Verwerfen
aus dem Speicher verschwunden *ist*. Python-Strings sind unveränderlich, sie
lassen sich nicht überschreiben; `abmelden` macht sie unerreichbar, mehr nicht.
Ein `bytearray`-Umweg, der danach aussieht, als könnte er mehr, wäre schlimmer
als dieser Absatz. Offen bleibt damit auch die Auslagerungsdatei — auf einem
Laptop ohne Laufwerksverschlüsselung kann eine Speicherseite mit dem Passwort
auf der Platte landen. Das kann dieses Programm nicht verhindern, nur benennen;
es steht deshalb als Prüfpunkt in `docs/schul-laptop-test.md`.

Ein **laufender** Abruf wird vom Zeitschloss nicht gestört: `RefreshManager.starte`
bekommt den Client als Parameter und hält eine eigene Referenz. Verfällt die
Anmeldung mitten in einem langen Lauf, läuft er zu Ende; erst der nächste Abruf
verlangt eine neue. Deshalb braucht es dort keinen Wächter.

### Die Domain ist an die Anmeldung gebunden

Aus demselben Grund, aus dem das Passwort im Client liegt, folgt eine zweite
Einschränkung: der gehaltene Client ist an **eine** Domain gebunden und meldet
sich bei einem 401 dort selbsttätig neu an. Wird `iserv_domain` unter ihm
gewechselt, arbeitet das Dashboard ab da mit einer Anmeldung, die zu keiner
Einstellung mehr passt — und der nächste Abruf scheitert an einer Stelle, die
nichts mehr mit der Ursache zu tun hat.

`POST /api/einstellungen` weist eine **abweichende** Domain deshalb mit **409**
ab, solange jemand angemeldet ist; dieselbe Domain mit einem neuen Ordner bleibt
erlaubt, sonst könnte niemand die Mappe umstellen, ohne sich abzumelden. Das
Programmfenster bietet „Ändern…“ für den Server nur auf der Anmeldeseite an, also
nur abgemeldet (`app/_fenster_tk.py`) — das ist Bequemlichkeit, die Prüfung im
Server ist die Zusage. `tests/test_domainsperre.py`
hält beide Seiten fest.

| Fehler | Status | Klartext |
|--------|--------|----------|
| `AuthError` | 401 | Zugangsdaten stimmen nicht |
| `ForbiddenError` | 403 | Konto hat keine Ausleihe-Verwalter-Rolle |
| `TransportError` | 504 | IServ hat nicht geantwortet |
| Diagnosen aus `apply_snapshot` | 422 | Zuordnung mehrdeutig, **nichts gespeichert** |
| Mappe in Excel offen | 423 | siehe oben |

Die letzten beiden treten erst im Lauf auf und stehen deshalb als `fehlercode`
im Statusobjekt, nicht als HTTP-Status. `GET /api/refresh/status` antwortet immer
mit 200 — es ist eine Abfrage, kein zweiter Versuch.

**Zugangsdaten** kommen ausschließlich im Körper von `POST /api/anmeldung` an und
gehen direkt in den Client. Der Abruf selbst fasst sie nicht mehr an. Fehlt die
Anmeldung oder ist sie verfallen, antwortet `/api/refresh` mit **401** und dem
Satz, der aufs Programmfenster verweist (`NichtAngemeldet`/`Abgelaufen` in
`app/fehler.py`).

**Was der Abruf überschreibt — und was nicht.** `angemeldet`, `bezahlt` und
`bestand` kommen aus IServ und werden bedingungslos gesetzt. `bestellt` nicht: es
kommt aus dem Blatt `bestellt` derselben Mappe und wird nur dort geschrieben, wo
die ISBN in diesem Blatt vorkommt. Bis zum 2026-09-05 setzte
`bestand.core.update.apply_snapshot` die Zelle sonst auf `None` und löschte damit
bei jedem Lauf, was jemand von Hand eingetragen hatte — der einzige Ort im ganzen
Programm, an dem ein Abruf eine Eingabe vernichtete. Ein fehlender Eintrag im
Blatt heißt „unbekannt", nicht „nichts bestellt". Der stehen gelassene Wert geht
trotzdem in die Bedarfsrechnung ein, sonst bestellte das Blatt `zu Bestellen`
dieselben Bücher erneut.

**Was sich wirklich geändert hat.** `zusammenfassung.geaenderte_refs` führt die
Zellbezüge der Zellen, deren Wert sich bewegt hat — nicht alle geschriebenen
(`geschrieben`), denn nach dem zweiten Abruf desselben Stands wären das
sämtliche Zellen des Rasters. Die Oberfläche hebt genau diese Zellen nach dem
Neuladen zehn Sekunden lang hervor; sie findet sie über `data-refs` an jeder
Zahlenzelle (`app/templates/index.html`), weil der Browser sein „vorher" mit dem
Neuladen verloren hat.

**Ganz oder gar nicht.** Meldet `apply_snapshot` Diagnosen, ist die Zuordnung
Fach → Buch mehrdeutig; dann wird *nichts* gespeichert. Eine halb aktualisierte
Bestandsliste wäre schlimmer als eine veraltete, weil ihr niemand ansieht, welche
Zahl von wann ist.

Jede mit `create_app` gebaute FastAPI-Instanz besitzt einen eigenen
`RefreshManager`. Er hält Status und Lauf-Lock der Instanz. Ein zweiter Abruf in
derselben Instanz bekommt 409. Der gemeinsame Workbook-Lock schützt die Datei
zusätzlich vor anderen App-Instanzen und manuellen Zelländerungen.

### Fortschritt

Die Jahrgangs-Bücherlisten werden bewusst nicht über `fetch_snapshot(eager=True)`
geladen, sondern in `RefreshManager._lade_jahrgaenge` selbst durchlaufen. Erst danach
steht ihre Anzahl fest — und nur mit ihr lässt sich der längste Abschnitt des
Abrufs als bewegter Balken zeigen statt als stehender. Ein Jahrgang, der im Raster
steht, aber in IServ keine Bücherliste hat, ist kein Fehler: seine Zellen bleiben
leer, und der Bericht sagt warum.

### Der Sidecar-Cache

Titel, ISBN und Preis stehen nicht in der Mappe, sondern kommen aus IServ. Der
Abruf legt sie als `<Mappe>.dashboard-cache.json` daneben. Die ISBN wird dabei
mit `bestand.core.format_isbn` formatiert (`978-3-06-205222-4`): im Live-Test
stand in der Mappe die Strichfassung und im Cache die nackte Ziffernfolge — zwei
Schreibweisen derselben Zahl in derselben Tabellenzeile.

Der Cache ist **reine Anzeige**. Keine Zahl der Tabelle wird je aus ihm gelesen.
Das ist nicht nur eine Beschreibung, sondern die Begründung dafür, wie hart mit
ihm umgegangen werden darf: eine kaputte Cache-Datei darf niemals eine Anfrage
scheitern lassen. `laden()` wirft deshalb unter keinen Umständen. Ungültiges
JSON, ein `stand`, der kein Zeitstempel ist, eine Eintragsliste, die ein Array
ist, ein Preis als `"12,50"` — jeder dieser Fälle wird zu einem leeren oder
teilweise gefüllten Cache, nicht zu einem Fehler. Ein einzelner kaputter Eintrag
wird bereinigt, statt die ganze Datei zu verwerfen.

Geschrieben wird atomar: Nachbardatei, `fsync`, `os.replace`. Ohne das
hinterlässt ein Abbruch mittendrin eine halbe JSON-Datei, die beim nächsten Start
genau so aussieht wie ein Cache, der nie geschrieben wurde — nur dass sie
existiert und die Frage „lief der Abruf?" falsch beantwortet.

### Ein Cache-Fehler ist eine Warnung, kein gescheiterter Abruf

Der Cache wird geschrieben, **nachdem** die Mappe erfolgreich gespeichert wurde.
Zu diesem Zeitpunkt sind die Zahlen sicher. Schlägt danach das Schreiben des
Caches fehl, wäre „Abruf fehlgeschlagen" eine Lüge mit Folgen: die Lehrkraft
würde ihn wiederholen, obwohl er getan hat, was er sollte. Der Lauf endet
deshalb erfolgreich, und in den Warnungen steht, dass Titel und ISBN diesmal
leer bleiben können.

### Speicherort: geteilt vor schreibbar

Der Sidecar bleibt primär neben der Mappe, weil er gemeinsame Anzeigedaten sind
— ein Abruf von einem Rechner füllt Titel und ISBN für alle, die die Mappe
öffnen, und der Cache verschwindet mit ihr, ohne dass ihn jemand extra
aufräumen muss. Das Gruppenlaufwerk kann aber schreibgeschützt oder kurz nicht
erreichbar sein. Deshalb weicht `speichern()` bei einem `OSError` auf einen
zweiten, plattformabhängigen Ordner im lokalen Benutzerprofil aus
(`cache_pfad_lokal`, überschreibbar über `SBA_CACHE_DIR`). Scheitert auch das,
bleibt es bei der Warnung oben.

Der Trade-off ist bewusst **geteilt vor garantiert schreibbar**, weil der Cache
reine Anzeige ist: im schlimmsten Fall fehlt eine Spalte, nie steht eine falsche
Zahl in der Tabelle. Beim Lesen werden beide Orte tolerant geparst, und der mit
dem neueren `stand` gewinnt — damit ein Abruf, der auf den lokalen Ordner
ausweichen musste, beim nächsten Laden trotzdem sichtbar wird.

## Zwei Ebenen: ausgelieferter Standard + Benutzerkonfiguration

`config.json` im Repo ist der ausgelieferte Standard und wird im Normalbetrieb
nie beschrieben — eine Anpassung der Lehrkraft darf einen Git-Pull oder eine
Neukopie durch `START.bat` nicht verlieren. Vorher war genau das der Fall: die
Ersteinrichtung schrieb den gewählten Excel-Pfad in die versionierte Datei
zurück.

Anpassungen landen jetzt in einer Benutzerkonfiguration in einem
plattformabhängigen Ordner:

| Plattform | Pfad |
|-----------|------|
| Windows | `%LOCALAPPDATA%\sba-dashboard\config.json` |
| macOS | `~/Library/Application Support/sba-dashboard/config.json` |
| Linux | `$XDG_CONFIG_HOME/sba-dashboard/config.json`, sonst `~/.config/…` |

`SBA_CONFIG_DIR` überschreibt den Ordner auf jeder Plattform; die Tests setzen
sie immer, damit nichts im echten Benutzerprofil landet.

Diese Datei enthält **nur tatsächlich geänderte Schlüssel**, kein Vollduplikat,
und wird flach über den Standard gelegt. Fehlt sie oder ist sie kaputt, gilt der
Standard — der Start wird dadurch nie verhindert. Ein *zusammengesetztes*
Ergebnis, das semantisch ungültig ist (etwa ein Port aus dem Overlay außerhalb
1024–65535), bricht dagegen mit Klartext ab: zu raten, welche Ebene schuld ist,
wäre schlimmer als ein deutlicher Fehler.

`config.beispiel.json` ist damit weggefallen. Sie war byteweise identisch zur
ausgelieferten `config.json` und damit eine zweite Wahrheit ohne Zusatznutzen.

### Migration einer alten Vollkopie

Auf schon eingerichteten Rechnern lag unter `%LOCALAPPDATA%` eine vollständige
Kopie der alten `config.json`, angelegt von der früheren `START.bat`. Sie würde
jedes künftige Update des Standards maskieren. Beim ersten Laden mit dem
Ebenenmodell wird sie einmalig bereinigt: Schlüssel, die weiterhin mit dem
Standard übereinstimmen, werden verworfen, echte Abweichungen — allen voran der
gewählte Excel-Pfad — bleiben erhalten. Zurückgeschrieben wird nur, wenn sich
dabei wirklich etwas ändert.

Der Arbeitskopie-Modus (`--config PATH`, benutzt von `START.sh`) bleibt
unverändert: dort sind Standard und Benutzerkonfiguration bewusst dieselbe
Datei, und geschrieben wird genau dorthin.

### Die Mappen im IServ: `webdav_ordner` und die Umschaltung

Seit 2026-12-08 kann die Ablage ein Ordner im WebDAV von IServ sein
(`webdav_ordner`, etwa `Groups/Buchausleihe Admins`). Ist er gesetzt, liegen
Bestandsmappe, Planungsdateien und Mehrjahresbände dort, und auf der Platte
wird nicht mehr gesucht (`gepruefte_pfade()` ist leer). Welche Datei dabei
gewinnt, entscheidet dieselbe Regel wie auf der Platte
(`app.settings.waehle_mappe`); die Suche über PROPFIND steht in `app/ablage.py`,
die Einstellungen bleiben ohne Netz.

Die Verbindung kommt aus der Anmeldung. Damit nicht jede Funktion zwischen
Route und Mappe die Anmeldung durchreichen muss, setzt eine ASGI-Middleware
(`ZugangMiddleware` in `app/main.py`) je Anfrage die `ContextVar`
`app.ablage.zugang`; der Abruf-Thread bekommt den Kontext der Anfrage mit
(`contextvars.copy_context()` in `RefreshManager.starte`). Ohne Anmeldung gibt es
keinen Weg zur Mappe: JSON-Routen antworten 401, die Startseite zeigt
„Bitte im Programmfenster anmelden".

`excel_ordner` und `webdav_ordner` schließen sich aus: wer den einen speichert,
entfernt den anderen aus der Benutzerkonfiguration. Es gilt immer der zuletzt
gewählte Ort. Ein IServ-Ordner darf beim Wählen noch leer sein (dort wird
gespeichert); liegt schon eine Mappe darin, wird sie geprüft wie auf der Platte.
Wählbar sind `Files` und alles darunter sowie Ordner unter `Groups/<Gruppe>`;
`Groups` selbst nicht (`app.settings.pruefe_webdav_ordner`). Den Ordnerbrowser
des Programmfensters bedienen `GET`/`POST /api/webdav/ordner`
(`app/api/iserv_ordner.py`). Wie die Dateien unter dem Ordner liegen, steht im
nächsten Abschnitt; auf der Platte und im IServ gleich.

### Der Hauptordner: Kennungsdatei und Jahresordner (2026-12-09)

Entscheidung Niklas, 2026-12-09. Der eingestellte Ordner (`excel_ordner` oder
`webdav_ordner`) ist der **Hauptordner** des Dashboards:

```
Buchausleihe Admins/
├── sba-dashboard.json        ← Kennungsdatei: „das ist der Ordner des Dashboards"
├── 2025-2026/
└── 2026-2027/                ← ein Ordner je Schuljahr, nur die Jahreszahlen
    ├── Bestand- und Nachbestellungsliste 2026.xlsx
    ├── Planungsbücherliste 2026-2027.xlsx
    ├── Mehrjahresbände Schulbuchausleihe.xlsx
    └── backups/
```

- **Kennungsdatei `sba-dashboard.json`.** Ohne sie ist ein Ordner nicht der
  des Dashboards. Wer im Programmfenster einen Ordner ohne sie wählt, bekommt
  die Frage „Soll er dafür benutzt werden?" (`POST /api/einstellungen` antwortet
  409 mit `frage`; „Ja" schickt `kennzeichnen`). Dann schreibt das Programm die
  Datei mit den Werten, die gerade auf dem Rechner gelten. Eine vorhandene
  überschreibt es nie. Wird ein Jahresordner unter einem gekennzeichneten
  Ordner gewählt, gilt der Ordner darüber, mit Hinweis. Fehlt die Datei bei
  einem schon eingestellten Ordner (eingestellt vor dem 2026-12-09 oder
  gelöscht), kommt das Programm an keine Datei (`OhneKennung`, eine
  `EinstellungsFehler`), und das Fenster öffnet nach der Anmeldung den
  Ordnerbrowser.
- **Gemeinsame Werte.** In der Kennungsdatei stehen `backups_behalten`,
  `sicherheitsbestand`, `blatt_raster`, die Dateinamen (`buchplanung_datei`,
  `mehrjahresbaende_datei`) sowie die Zuordnungen `match_overrides` und
  `mehrjahresbaende_fach_aliase` (`GEMEINSAME_SCHLUESSEL` in
  `app/settings.py`). Sie gelten vor der Konfiguration des Rechners, damit das
  Programm überall gleich arbeitet. Domain, Ordner und Port bleiben am Rechner.
  Geprüft wird mit denselben Regeln wie `config.json`. `aktuelle_einstellungen`
  legt die Werte über die des Rechners (`app.ablage.mit_kennung`), und was in die
  Benutzerkonfiguration zurückgeschrieben wird, kommt aus
  `lokale_einstellungen`. Die Datei wird je Ordner eine Minute gemerkt: eine
  Änderung von Hand wirkt spätestens nach einer Minute, und die Anfragen an das
  IServ steigen nur um eine GET je Minute.
- **Jahresordner.** Er heißt wie die IServ-Kennung, mit Bindestrich statt
  Schrägstrich (`2026/2027` → `2026-2027`). Bestand und Mehrjahresbände liegen im
  Ordner des **laufenden** Schuljahrs: mit Anmeldung das aus IServ
  (`Auswahl.laufendes`, über die ContextVar `app.ablage.schuljahr_quelle`, die
  `ZugangMiddleware` setzt), ohne Anmeldung das nach dem Kalender (ab 1. August
  das neue). Die Planungsdatei liegt im Ordner ihres Schuljahrs. Den
  Jahresordner legt das Programm erst an, wenn es dort zum ersten Mal speichert,
  und die Sicherungen landen in seinem `backups/`.
- **Bücherlisten ohne Datei und ohne Jahresordner** (Entscheidung Niklas,
  2026-12-09). Die Bücherlisten öffnen sich auch, wenn es für das Schuljahr
  weder Planungsdatei noch Jahresordner gibt: Sie zeigen IServ und das Menü
  „Planungsdatei anlegen“. Ordner und Datei entstehen erst beim Anlegen (aus
  IServ, als Kopie des Vorjahrs oder beim Abgleich). Dafür heißt ein fehlender
  Ordner für `WebdavDatei.gibt_es` nur „keine Datei“, wie `Path.is_file` auf
  der Platte; `zustand` und `lade` melden ihn weiter als Fehler. Vorher brach
  im IServ schon die Seite ab, weil das Menü den fehlenden Vorjahresordner
  nachsah. Tests: `tests/test_buecherliste_ohne_jahresordner.py`.
- **Welche Datei der Bestand ist.** Im Jahresordner liegen drei `.xlsx`. Die
  Regel „größte Jahreszahl gewinnt" nähme sonst die Planungsdatei (`2026-2027`),
  deshalb siebt `Einstellungen.ist_andere_mappe` Planung und Mehrjahresbände aus.
  Der Fehler lag schon vorher im flachen Ordner, nur stand dort bisher keine
  Planungsdatei neben der Mappe.
- **Alte Dateien bleiben liegen.** Excel-Dateien direkt im Hauptordner liest das
  Programm nicht, es fasst sie aber auch nicht an. Startseite und Ordnerwahl
  nennen sie (`lose_dateien`), damit jemand sie in den Jahresordner verschiebt.
- **Keine Bestandsmappe nötig.** Das Dashboard führt auch die Bücherlisten, also
  lässt sich ein Ordner ohne Bestandsmappe wählen. Taugt die vorhandene
  Bestandsmappe nicht, wird trotzdem gespeichert, und die Meldung steht im
  Hinweis (bis 2026-12-09 wurde abgelehnt).
- **Ohne Ordner** (nur `excel_pfad_kandidaten`, Arbeitskopie-Modus `--config`)
  bleibt alles wie vorher: eine Mappe, Planung und Mehrjahresbände daneben.

**Die Planungsdatei heißt `Planungsbücherliste 2026-2027.xlsx`** (Entscheidung
Niklas, 2026-12-09; bis dahin `Bücherlisten und Planung 2026-2027.xlsx`). Das
Schuljahr steht darin wie im Ordnernamen. Eine Datei mit dem alten Namen liest
das Programm nicht mehr, wählt sie aber auch nicht als Bestandsmappe
(`FRUEHERE_PLANUNGSNAMEN` in `app/settings.py`). Trägt eine Kennungsdatei noch
den alten Namen in `buchplanung_datei`, gilt dieser, bis jemand ihn dort ändert.
Die Namen von Bestand und Mehrjahresbänden stehen noch nicht fest (Niklas
erläutert sie später); `mehrjahresbaende_datei` darf `{schuljahr}` enthalten.

**403 heißt nicht immer „Passwort falsch".** IServ beantwortet ein falsches
Passwort mit 403, ein Schreiben in einem Ordner ohne Schreibrechte (etwa einem
Gruppenordner, in dem das Konto nur lesen darf) aber auch. `Verbindung.anfrage`
trennt die beiden: Kommt 403 auf eine schreibende Anfrage (PUT, MOVE, COPY,
LOCK, MKCOL, DELETE), fragt sie einmal per PROPFIND an der Basis nach. Geht
das durch, ist es `KeineSchreibrechte` (HTTP 403, die Meldung nennt den
Ordner), sonst `AnmeldungAbgelehnt` (401). Die Anmeldung bleibt in beiden
Fällen bestehen; ein 403 auf eine lesende Anfrage ist immer `AnmeldungAbgelehnt`.

**Anfragen je Vorgang** (gezählt gegen wsgidav, IServ-Betrieb). Vor dem
Sparplan (2026-12-09 früh): Startseite 5, `/api/rows` 4, eine Zelle 17, ein
Abruf 18, ein Schritt im Ordnerbrowser 2. Am Windows-Rechner von Hand gestoppt
(ungefähr, kann abweichen): eine
Zelle 4 s, ein Abruf 9 s (WebDAV davon geschätzt 4 s, der Rest
Ausleihe-Abfrage und Rechnen), der Ordnerbaum 2 s, Ordner wählen bis zur Liste
im Browser 7 s - grob 0,25 s je Anfrage. Seit dem Sparplan (Einzelheiten in
`roadmap.md`): Startseite 2, `/api/rows` 2, Zelle 11, Abruf 13, Ordnerbrowser 1.

Zwei Regeln halten das: Innerhalb einer Anfrage an das Dashboard wird jeder
Ordner höchstens einmal gelistet (`webdav.eine_liste_je_aufruf`, jede
schreibende WebDAV-Anfrage vergisst die Listen), und unter der eigenen Sperre
antworten `gibt_es`/`zustand` aus dem, was der Zug zuletzt gesehen hat
(`WebdavDatei._gemerkt`). Frisch gelistet wird immer nach dem LOCK, direkt
vor dem Schreiben (`~$`-Datei, Stand) und beim Warten auf eine fehlende Mappe.

### Was validiert wird

Nicht aus Ordnungsliebe, sondern weil jeder dieser Werte einen Fehlerweg hat,
der sonst erst spät und unverständlich auffällt: `iserv_domain` (ein
`https://`-Präfix ist der häufigste Tippfehler und wird ausdrücklich benannt;
fehlen darf sie, siehe unten), `webdav_ordner`,
`port` (1024–65535; darunter bräuchte es Rechte, die niemand haben soll),
`backups_behalten` (0–1000), `blatt_raster`, `excel_pfad_kandidaten` und
`sicherheitsbestand`. Unbekannte Schlüssel sind **kein** Fehler — eine spätere
Fassung darf welche ergänzen —, werden aber gesammelt und beim Start genannt,
damit ein Tippfehler im Schlüsselnamen nicht stillschweigend wirkungslos bleibt.

### Die Domain fragt der erste Start ab — die Kandidatenpfade stehen im öffentlichen Repo

Bis 2026-12-08 nannte `config.json` die echte Domain, damit der allererste Start
nicht an der Anmeldung scheiterte. Seitdem fragt das Programmfenster beim ersten
Start zuerst nach der Domain (`einrichtung: "domain"` in
`GET /api/einstellungen`) und speichert sie in der Benutzerkonfiguration; der
ausgelieferte Standard nennt keine mehr. Eine Benutzerkonfiguration, in der die
Domain fehlt, weil sie früher gleich dem Standard war und deshalb verworfen
wurde (Migration oben), fragt einmal nach. Ohne Domain weist
`POST /api/anmeldung` mit 409 ab.

Die echten Kandidatenpfade stehen weiter in `config.json`, und die drei Repos
sind öffentlich. Das ist eine Entscheidung, kein Versäumnis: ein Pfad ist keine
Zugangsberechtigung, und die Kandidaten sind nur Vorschläge — die Auswahl der
Lehrkraft wandert in die Benutzerkonfiguration, nicht in den Standard.

Was dagegen nie im Repo liegen darf, wird durch `.gitignore` und die Vorlage
gehalten: Zugangsdaten (sie werden nirgends gespeichert, siehe „Die Anmeldung"),
personenbezogene Zahlen und die echte Arbeitsmappe.
`vorlage/` ist die bereinigte, mit `tools/erzeuge_vorlage.py` erzeugte
Strukturvorlage. Die Arbeitskopie, die `START.sh` daraus zieht, liegt seit dem
2026-09-05 sichtbar im Projektordner statt im versteckten `.local/` — in einem
Ordner, den niemand aufklappt, fand sie auch niemand. Sie und die zugehörige
`config.local.json` sind in `.gitignore`, und `START.bat` schließt beide vom
robocopy-Spiegel aus (`*.xlsx` trifft dabei auch `vorlage/`, siehe die
Begründung dort).

Seit dem 2026-09-10 hat das Programmfenster ein Feld für den Server, und die
Eingabe wandert als `iserv_domain` in die Benutzerkonfiguration; seit dem
2026-12-08 ist sie beim ersten Start Pflicht, und der Standard im Repo nennt
keine Domain mehr.

## Das Programmfenster: warum der Server in den Nebenthread wanderte

Bis zum 2026-09-10 bestand die Bedienung aus einem Konsolenfenster und einem
Browser-Tab. Wer den Tab versehentlich schloss, hatte keinen bedienbaren Weg
mehr, den Server zu beenden — nur noch "das schwarze Fenster zuklappen", was auf
dem Schul-Laptop niemand als Beenden erkennt. Und sobald die Konsole gar nicht
mehr aufgeht (der nächste Schritt, siehe `docs/roadmap.md`), wäre überhaupt kein
Bedienelement übrig.

Das Fenster ist **tkinter**, aus der Standardbibliothek. Der python.org-Installer
bringt es mit, `requirements.txt` bleibt unberührt — und diese Datei wird in der
CI gegen `uv export` geprüft, eine neue Laufzeitabhängigkeit wäre also nicht nur
ein Paket mehr, sondern ein weiterer Schritt in der Verteilung.

**Es redet über HTTP mit dem Server, wie der Browser.** Keine internen Objekte,
dieselben Routen, dieselben deutschen Fehlertexte — die liegen damit weiter an
genau einer Stelle. Benutzt wird `urllib.request`, nicht `requests` (das ist hier
keine direkte Abhängigkeit, siehe oben).

**Die Reihenfolge kehrt sich um.** Tk muss auf dem Hauptthread laufen. Also läuft
`server.run()` jetzt in einem Daemon-Thread und das Fenster im Hauptthread; ist
das Fenster zu, setzt `app/start.py` `should_exit` und sammelt den Thread ein.
uvicorn kommt damit von sich aus zurecht — es installiert seine Signalhandler nur
auf dem Hauptthread und überspringt sie sonst. Ohne Bildschirm (`--kein-fenster`,
oder kein `DISPLAY` unter Linux) bleibt es beim alten Ablauf: Server auf dem
Hauptthread, beenden mit Strg+C.

**Das Fenster steht vor dem Server.** Die Importe hinter dem Server (FastAPI,
openpyxl, der IServ-Client) brauchen auf einem Schul-Laptop mehrere Sekunden, in
denen sonst nur die Konsole zu sehen wäre. `app/start.py` baut deshalb nur das
Nötigste und übergibt `fenster.starte()` eine Funktion `hochfahren`; das Fenster
erscheint sofort mit „Das Programm startet …“ und grauen Knöpfen, während
`Startlauf` sie im Nebenthread ausführt: Konfiguration laden, Anwendung bauen,
Port suchen, Server starten und warten, bis uvicorn lauscht (`started`). Das
Ergebnis — Adresse oder Klartextfehler — holt das Fenster im 100-ms-Takt ab,
weil Tk nur vom Hauptthread aus angefasst werden darf. Erst dann fragt es
Einstellungen und Anmeldestand ab; vorher liefe die erste Anfrage ins Leere.
Ein Fehler beim Start (kaputte Konfiguration, alle Ports belegt) bleibt im
Fenster stehen, bedienbar ist dann nur noch „Beenden“.

**Die Logik steckt in `Fenstersteuerung`, die Widgets in `app/_fenster_tk.py`.**
Diese Trennung ist der Grund, warum das Fenster überhaupt geprüft ist: der
Entwicklungsrechner hat keinen Bildschirm und die CI auch nicht.
`tests/test_fenster.py` hängt die Steuerung an einen `TestClient` und prüft jeden
Weg, den ein Knopf nimmt. Die Tk-Hülle enthält dafür **keine Entscheidung**, nur
Widgets und Weiterleitungen — sie ist deshalb aus der Abdeckungsmessung
ausgenommen (`pyproject.toml`, mit Begründung), und einige Tests bauen
trotzdem ein echtes Fenster, wo es einen Bildschirm gibt (lokal unter
`xvfb-run`).

## Wie hier dokumentiert wird

Dokumentation liegt an drei Orten mit je einer Aufgabe: `roadmap.md` hält die
Arbeitsliste und die Hergänge von Änderungen, dieses Dokument ist kanonisch für
das *Warum*, und die Docstrings sagen, was eine Stelle tut. Das private Wiki der
ersten Entwickler fasst nur zusammen; **alles, was Nachfolger brauchen, steht im
Repo** (`docs/`, `AGENTS.md`). Ein Verweis ins Wiki ist für sie ein toter
Link und gehört nicht in Code oder Doku.

In den Docstrings steht nur der zeitlose Grund einer Entscheidung —
keine datierte Erzählung („bis zum TT.MM.JJJJ war es anders"). Der Grund: eine
datierte Erzählung im Code ist beim nächsten Commit sofort falsch und wird dann
stillschweigend ignoriert; Hergänge gehören dorthin, wo sie gepflegt werden
(`roadmap.md` und die Commit-Nachrichten). Bestehende Docstrings, die nach dem alten
Stil erzählen, werden beim nächsten Anfassen ihrer Stelle auf den zeitlosen
Kern gekürzt — nicht in einem eigenen Umbaulauf.

## Warum das venv nach %LOCALAPPDATA%

`START.bat` spiegelt `programm/` nach `%LOCALAPPDATA%\sba-dashboard\app\`
und legt das venv daneben. Ausgeführt wird von dort, nicht aus dem
Programmordner: der darf verschoben, neu entpackt oder durch eine neuere
Fassung ersetzt werden, ohne dass die eingerichtete Umgebung daran zerbricht.
(Der Grund war ursprünglich ein anderer — der Programmordner lag auf dem
Netzlaufwerk, und ein venv auf SMB ist quälend langsam. Er gilt nicht mehr, der
Aufbau hat sich trotzdem bewährt.) Kopiert wird nur der Programmcode — die
Excel-Datei bleibt auf dem Netzlaufwerk, sonst gäbe es zwei Wahrheiten.

Eine Kopie von `requirements.txt` im venv bezeichnet den zuletzt erfolgreich
installierten Stand. `START.bat` führt `pip install` erneut aus, wenn die
gespiegelte Datei davon abweicht. Der Marker wird erst nach erfolgreicher
Installation ersetzt. Ein abgebrochenes Update wird beim nächsten Start daher
erneut versucht.

Der IServ-Client wird in dasselbe venv **installiert**, nicht über den
`PYTHONPATH` untergeschoben. Ein `PYTHONPATH` koppelt die *laufende* Anwendung
an eine Ordnerstruktur; ein halb gespiegelter Baum oder ein Fenster mit altem
`PYTHONPATH` bricht sie dann an einer Stelle, an der niemand mehr sucht. Er
liegt als fertiges Rad in `programm/wheels/` (gebaut von `tools/wheelhouse.py`
aus dem Geschwister-Repo), also braucht der Install weder Netz noch
Build-Backend. Derselbe Marker-Mechanismus wie bei `requirements.txt` — eine
Kopie des installierten Rads im venv, Vergleich Byte für Byte — entscheidet, ob
neu installiert wird; `--no-deps` hält `requirements.txt` als einzige Quelle für
Paketversionen.

Warum es überhaupt drei Repos bleiben und was die Alternativen wären (uv-
Workspace, versionierte Wheels), steht mit Migration und Rollback in
[`verteilung.md`](verteilung.md).
