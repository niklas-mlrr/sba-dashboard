# sba-dashboard

Weboberfläche für die Schulbuchausleihe. Sie zeigt die
**Bestands- und Nachbestellungsliste** (das 62 Spalten breite Excel-Raster) als
filter- und sortierbare Liste, führt die **Bücherlisten** samt Planung je
Schuljahr und die Übersicht der **Mehrjahresbände**. Den Stand holt sie auf
Knopfdruck aus IServ.

Die Anwendung läuft lokal auf dem Rechner der Lehrkraft und hört nur auf
`127.0.0.1`. Die Mappen enthalten personenbezogene Zahlen.

## Aufbau dieses Ordners

```
START.bat     der einzige Einstieg für die Lehrkraft: Doppelklick
programm/     alles andere: Code, Tests, Doku, mitgelieferte Pakete
.github/      CI und diese README (nur für GitHub, nicht im ZIP-Download)
```

Für eine Codebase ist das ungewöhnlich, aber gewollt: Der Ordner landet so,
wie er ist, auf dem Rechner einer Lehrkraft, und dort soll es genau eine Datei
zum Doppelklicken geben. Der ZIP-Download von GitHub enthält nur `START.bat` und
`programm/` (`export-ignore` in `.gitattributes`), `tests/test_programmordner.py`
hält das fest. **Alle Befehle unten laufen in `programm/`.**

## Was es kann

- **Bestandstabelle.** Das Raster als Liste. Änderbar ist nur „Bestellt“; der
  Abruf aus IServ füllt den Rest.
- **Bücherlisten** nach Fach, Verlag und Jahrgang, gestaltet wie das
  IServ-Modul Schulbuchausleihe, jede mit Druck als PDF. Beim Jahrgang druckt
  „Schülerliste“ die Druckversion aus IServ.
- **Planung je Buch.** Ein Klick auf eine Buchzeile öffnet das Planungsmenü:
  Einführung und Ausmusterung je Jahrgang, Rücklage für die Fachschaft,
  Bemerkungen und Korrekturen an der Buchreihe (Titel, Verlag, Neupreis,
  Leihgebühr; IServ selbst bleibt unverändert). Fächer und Buchreihen lassen
  sich hinzufügen. Die Fachkonferenzleitung bestätigt die Liste eines Fachs als
  Ganzes.
- **Änderungsliste.** Jede Einführung und Ausmusterung des Schuljahrs je Fach
  und Jahrgang, zum Genehmigen oder Ablehnen mit Kürzel, Datum und Begründung.
- **Planungsdatei je Schuljahr.** Anlegen als Kopie des Vorjahrs, aus IServ
  oder aus dem IServ-Vorjahr; Abgleich mit IServ; Schuljahr wechseln. Die Regeln
  stehen in [`buecherlisten/planung/README.md`](../programm/buecherlisten/planung/README.md).
- **Mehrjahresbände.** Vergleicht die Jahrgangs-Bücherlisten zweier Schuljahre
  und schreibt die Übersicht, welche Bücher abzugeben sind.
- **Programmfenster** (tkinter). Domain der Schule, Anmeldung bei IServ,
  Ordnerwahl, „Seite öffnen“, „Auf Updates prüfen“, Beenden, auch wenn der
  Browser-Tab längst zu ist.

Was offen ist, steht in [`docs/roadmap.md`](../programm/docs/roadmap.md); vor
allem der **Testlauf auf dem Schul-Laptop**
([Prüfliste](../programm/docs/schul-laptop-test.md)).

## Wo die Daten liegen

Die Excel-Dateien liegen nie in diesem Ordner. Das Programm arbeitet in einem
**Hauptordner**, den man im Programmfenster wählt: auf dem Rechner bzw.
Netzlaufwerk oder im WebDAV von IServ (etwa `Groups/Buchausleihe Admins`).

```
Buchausleihe Admins/
├── sba-dashboard.json        Kennungsdatei: "das ist der Ordner des Dashboards"
├── 2025-2026/
└── 2026-2027/                ein Ordner je Schuljahr
    ├── Bestand- und Nachbestellungsliste 2026.xlsx
    ├── Planungsbücherliste 2026-2027.xlsx
    ├── Mehrjahresbände Schulbuchausleihe.xlsx
    └── backups/
```

Ohne Kennungsdatei ist ein Ordner nicht der des Dashboards; wer einen solchen
wählt, wird gefragt, ob er dafür benutzt werden soll. In der Kennungsdatei
stehen die Werte, die auf allen Rechnern gleich sein müssen (Dateinamen,
Sicherheitsbestand, Zuordnungen). Bestand und Mehrjahresbände liegen im Ordner
des laufenden Schuljahrs, die Planungsdatei im Ordner ihres Schuljahrs.
Excel-Dateien direkt im Hauptordner liest das Programm nicht, nennt sie aber,
damit jemand sie einsortiert. Einzelheiten:
[Mappen im IServ](../programm/docs/architektur.md#die-mappen-im-iserv-webdav_ordner-und-die-umschaltung),
[Hauptordner](../programm/docs/architektur.md#der-hauptordner-kennungsdatei-und-jahresordner-2026-12-09).

## Dokumente

| Dokument | Wofür |
|----------|-------|
| [`docs/nachfolge-anleitung.md`](../programm/docs/nachfolge-anleitung.md) | Bedienung, ohne Vorwissen |
| [`docs/uebergabe.md`](../programm/docs/uebergabe.md) | Übernehmen: Repo und Updates, Zugänge, Betrieb, Schuljahreswechsel |
| [`docs/fachlich.md`](../programm/docs/fachlich.md) | Begriffe und Jahresablauf der Schulbuchausleihe |
| [`docs/architektur.md`](../programm/docs/architektur.md) | Warum es so gebaut ist (**kanonisch**) |
| [`docs/api.md`](../programm/docs/api.md) | Alle Routen mit Anfragemodell |
| [`docs/verteilung.md`](../programm/docs/verteilung.md) | Wie es auf den Laptop kommt, Updates, Migration und Rollback |
| [`docs/bibliothek.md`](../programm/docs/bibliothek.md) | Die Pakete `bestand`, `buecherlisten`, `mehrjahresbaende` und ihre CLIs |
| [`docs/buecherlisten-layout.md`](../programm/docs/buecherlisten-layout.md) | Layout-Vorgaben der Bücherlisten-PDFs, Nachmessen |
| [`docs/roadmap.md`](../programm/docs/roadmap.md) | Was offen ist, Hergänge von Änderungen |
| [`docs/schul-laptop-test.md`](../programm/docs/schul-laptop-test.md) | Prüfliste für den Testlauf |

Was in `architektur.md` steht, wird hier nicht wiederholt, sondern verlinkt.
**Coding-Agenten** beginnen mit [`programm/AGENTS.md`](../programm/AGENTS.md).
`docs/archiv/` enthält abgeschlossene Dokumente, die nur noch als Beleg dienen.

## Sicherheit in Kürze

- **Nur lokal.** Alle Anfragen müssen an `127.0.0.1` oder `localhost` gehen
  (`Host`-Prüfung gegen DNS-Rebinding), zustandsändernde Anfragen mit fremdem
  `Origin` werden abgelehnt. Das ist keine Anmeldung; Begründung und Grenzen in
  [`architektur.md`](../programm/docs/architektur.md#was-die-bindung-allein-nicht-abdeckt).
- **Zugangsdaten werden nie gespeichert.** Sie liegen für die Laufzeit im
  IServ-Client und verfallen nach 30 Minuten ohne Benutzung. Solange jemand
  angemeldet ist, lässt sich die Domain nicht wechseln
  ([Anmeldung](../programm/docs/architektur.md#die-anmeldung-einmal-im-fenster-mit-zeitschloss)).
- **Schreiben in die Bestandsmappe** nur in „Bestellt“, nur über den
  Zeilenschlüssel und nur mit der beim Laden gesehenen `mtime`
  ([vier Schutzschichten](../programm/docs/architektur.md#der-schreibpfad-vier-schutzschichten)).

## Entwickeln

**Zum Entwickeln** müssen beide Repos nebeneinander liegen: `pyproject.toml`
bindet den IServ-Client über den Pfad `../../ausleihe-api`, und ohne ihn bricht
`uv sync` ab („Distribution not found“). Das gilt auch für `START.sh` und die CI.
**Zum Ausführen** unter Windows nicht: `START.bat` installiert den Client aus
`wheels/`.

```
<irgendein-ordner>/
  ausleihe-api/     IServ-Client + .env
  sba-dashboard/    dieses Repo
    programm/       das Python-Projekt (pyproject.toml bindet ../../ausleihe-api)
```

In `programm/`:

```
app/                Weboberfläche: FastAPI, Templates, Programmfenster, WebDAV-Ablage
bestand/            Excel-Kern (core/) + das Bestands-CLI
buecherlisten/      Bücherlisten-Kern (core/, PDF in core/pdf/), Buchplanung (planung/), Listen-CLI
mehrjahresbaende/   Mehrjahresbände-Kern (core/) + das Übersichts-CLI
tests/              Tests der Weboberfläche; tests/bibliothek/ die der drei Pakete
tools/              Diagnose, WebDAV-Prüfung, Vorlage, Wheelhouse; nicht Teil des Starts
vorlage/            leere Excel-Vorlage für START.sh und die Tests
wheels/             fertige Räder für den Schul-Laptop (siehe unten)
docs/               die Dokumente oben
```

```bash
cd programm
uv sync --all-groups
npm ci                   # nur ESLint, das Programm selbst braucht kein npm
uv run pytest            # offline, ohne IServ und ohne echte Excel-Datei
uv run pytest --no-cov   # schneller während der Arbeit
uv run ruff check app tests bestand buecherlisten mehrjahresbaende tools
uv run mypy              # Dateiliste und Strenge in pyproject.toml
npm run lint             # ESLint für app/static
```

Die Suite misst ihre eigene Abdeckung (`--cov` in den `addopts`); die Schwelle
von 90 % erzwingt nur die CI. Die JS-Tests (`tests/test_*_js.py`) brauchen
`node` und werden ohne es übersprungen, in der CI nicht.

Die CI (`.github/workflows/ci.yml`) führt ESLint, Ruff, Mypy und Pytest auf
Linux mit Python 3.10 und 3.11 sowie auf Windows aus. Windows ist dabei
Pflicht: Dateisperre, Schreibpfad und `~$…`-Sperrdatei verhalten sich dort
anders, und dort läuft die Anwendung produktiv. Ein weiterer Job prüft, dass
`requirements.txt` dem `uv export` entspricht.

`tools/diagnose.py` prüft auf einem fremden Rechner die Kette vom Python bis zur
Arbeitsmappe und schreibt einen Bericht zum Weitergeben; es schreibt nie in die
Mappe und braucht keine Zugangsdaten. `tools/webdav_probe.py` prüft, ob das
WebDAV eines IServ kann, was das Dashboard braucht.

**Konfiguration.** `config.json` ist der ausgelieferte Standard und wird im
Betrieb nie beschrieben. Domain und Ordner aus dem Programmfenster landen in
einer Benutzerkonfiguration im plattformabhängigen Ordner (`SBA_CONFIG_DIR`
überschreibt ihn); `--config PATH` schaltet in den Arbeitskopie-Modus. Ohne
gewählten Ordner gilt die Liste `excel_pfad_kandidaten` aus `config.json`, der
erste existierende Pfad gewinnt. Einzelheiten in
[`architektur.md`](../programm/docs/architektur.md#zwei-ebenen-ausgelieferter-standard--benutzerkonfiguration).

```bash
uv run python -m app.start                  # freier Port, Fenster; Browser nach der Anmeldung
uv run python -m app.start --kein-browser   # Browser nur über "Seite öffnen"
uv run python -m app.start --kein-fenster   # nur Server, beenden mit Strg+C
uv run uvicorn app.main:app --host 127.0.0.1 --port 8765   # ohne Beenden-Knopf
```

Ohne Bildschirm (Entwicklungs-VPS, CI) fällt der Start von selbst auf
`--kein-fenster` zurück. Eine Anmeldemaske gibt es dann nicht; ein Abruf braucht
ein `POST` auf `/api/anmeldung`. Auf dem Entwicklungs-VPS erlaubt
`SBA_ZUSATZ_HOSTS` (aus der nicht versionierten `start.local.env`) die
Tailnet-Namen, damit das Dashboard hinter Tailscale Serve erreichbar ist
([Begründung](../programm/docs/architektur.md#ausnahme-der-entwicklungs-vps-hinter-tailscale-serve-2026-10-19)).

## macOS und Linux: mit Arbeitskopie starten

`START.bat` ist nur für Windows. Auf macOS und Linux startet `START.sh` das
Dashboard mit einer lokalen Arbeitskopie, standardmäßig aus der leeren
Excel-Vorlage (dieselben Blätter, Merges, Formeln und Formate wie die echte
Mappe, aber keine Arbeitsdaten). Das Geschwister-Layout bleibt nötig.

```bash
cd sba-dashboard/programm
chmod +x START.sh       # nur beim ersten Mal
./START.sh              # braucht uv: brew install uv
```

Die Kopie liegt danach als `Bestand- und Nachbestellungsliste 2026.xlsx` in
`programm/`, daneben `config.local.json`, die auf sie zeigt. Beides steht in
`.gitignore` und wird von `START.bat` nicht gespiegelt. Zum Zurücksetzen die
Mappe löschen. Mit einer echten Mappe:

```bash
SBA_ORIGINAL_EXCEL="/voller/Pfad/Bestand- und Nachbestellungsliste 2026.xlsx" ./START.sh
```

Die Vorlage erzeugt `tools/erzeuge_vorlage.py` aus einer echten Mappe: es leert
die Arbeitsdaten, entfernt Kommentare und Hyperlinks und setzt harmlose
Dokumenteigenschaften.

## Auf dem Schul-Laptop

`START.bat` sucht ein Python ab 3.10, spiegelt `programm/` nach
`%LOCALAPPDATA%\sba-dashboard\`, legt beim ersten Mal ein venv an, installiert
die Pakete und den IServ-Client aus `programm/wheels/` und startet
`python -m app.start`. Die Schulrechner erreichen PyPI nicht; deshalb liegen
alle Räder im Repo. Warum, für welche Plattformen und wie `START.bat` Python
findet: [`verteilung.md`](../programm/docs/verteilung.md#ohne-pypi-wheels-und-die-python-suche-von-startbat).

`requirements.txt` wird erzeugt, nicht von Hand gepflegt. **Nach jeder
Änderung an den Abhängigkeiten beides neu bauen:**

```bash
uv export --no-dev --no-hashes --no-emit-project \
    --no-emit-package iserv-ausleihe-api \
    --format requirements-txt -o requirements.txt
uv run python tools/wheelhouse.py
```

**Nach jeder Änderung an `ausleihe-api`:**

```bash
uv run python tools/wheelhouse.py --nur-ausleihe
```

`tests/test_wheelhouse.py` schlägt fehl, wenn einer der beiden Schritte
vergessen wurde.

**Updates** holt das Programmfenster selbst („Auf Updates prüfen“, dazu eine
stille Prüfung beim Start): die neueste Fassung von `main`, per Git oder als
ZIP. Lokale Änderungen werden verworfen, gepusht wird nie. Danach startet das
Programm neu
([Einzelheiten](../programm/docs/verteilung.md#updates-über-das-programmfenster-2026-12-10)).
