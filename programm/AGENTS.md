# sba-dashboard: Hinweise für Coding-Agenten

Lokale Weboberfläche (FastAPI, Jinja-Templates, reines JavaScript ohne
Build-Schritt, tkinter-Programmfenster) für die Schulbuchausleihe einer Schule.
Sie liest und schreibt drei Excel-Dateien und holt Daten **nur lesend** aus
IServ. Läuft produktiv unter Windows auf dem Rechner einer Lehrkraft, gestartet
mit `START.bat`.

Diese Datei liegt in `programm/`, weil oben im Repo nur `START.bat` und
`programm/` liegen dürfen (`tests/test_programmordner.py`). **Alle Befehle
laufen in `programm/`.**

## Zuerst lesen

1. [`../.github/README.md`](../.github/README.md): Überblick, Ordner, Befehle
2. [`docs/fachlich.md`](docs/fachlich.md): Begriffe der Schulbuchausleihe
3. [`docs/architektur.md`](docs/architektur.md): **kanonisch** für jedes *Warum*;
   vor jeder Änderung an Schreibpfad, Anmeldung, Ablage oder Konfiguration den
   passenden Abschnitt lesen
4. Je nach Aufgabe: [`docs/api.md`](docs/api.md) (Routen),
   [`docs/verteilung.md`](docs/verteilung.md) (Auslieferung, Updates),
   [`docs/buecherlisten-layout.md`](docs/buecherlisten-layout.md) (PDFs),
   [`docs/bibliothek.md`](docs/bibliothek.md) (die drei Pakete und ihre CLIs),
   die READMEs in `buecherlisten/planung/` und `mehrjahresbaende/` (Regeln),
   [`docs/roadmap.md`](docs/roadmap.md) (offen, Hergänge),
   [`docs/uebergabe.md`](docs/uebergabe.md) (Betrieb, Schuljahreswechsel)

## Einrichten und prüfen

Das Repo `ausleihe-api` (IServ-Client) muss **daneben** liegen:
`<ordner>/ausleihe-api/` und `<ordner>/sba-dashboard/`.

```bash
uv sync --all-groups
npm ci
uv run pytest                 # offline, parallel, mit Abdeckung
uv run pytest -n0 --no-cov tests/test_x.py   # ein Prozess, schnell, für pdb
uv run ruff check app tests bestand buecherlisten mehrjahresbaende tools
uv run mypy
npm run lint
```

Alles vier muss grün sein; die CI prüft dasselbe auf Linux (Python 3.10, 3.11)
und Windows und verlangt 90 % Abdeckung.

## Harte Regeln

- **Gegen IServ nur lesen.** Das Dashboard ruft die Ausleihe-API nur mit GET
  auf; das bleibt so. Keine schreibenden Aufrufe, auch nicht zum Testen. Mehr:
  `../../ausleihe-api/AGENTS.md`.
- **Keine echten Daten ins Repo.** Die Mappen enthalten Anmeldezahlen und Namen
  (Kürzel). `*.xlsx`, `*.pdf`, `config.local.json`, `start.local.env` sind
  ignoriert; nichts davon mit `git add -f` hinzufügen. Tests und Beispiele
  benutzen die leere Vorlage (`vorlage/`) und erfundene Werte.
- **Nicht in den echten Hauptordner schreiben.** Zum Ausprobieren
  `./START.sh` (Arbeitskopie aus der Vorlage) oder einen eigenen Testordner.
- **Windows ist die Zielplattform.** Dateisperren, `os.replace` bei offenen
  Handles, Tk und Konsolen-Kodierung verhalten sich dort anders. Was
  plattformabhängig ist, braucht einen Test, der auf dem Windows-Runner läuft.
- **`main` ist die Auslieferung.** Jeder Commit auf `main` kommt beim nächsten
  Update auf den Rechner der Schule ([`docs/uebergabe.md`](docs/uebergabe.md)).
  Nur grüne Stände nach `main`.
- **`requirements.txt` und `wheels/` gehören zusammen.** Nach einer Änderung an
  Abhängigkeiten `uv export …` (Befehl im README) und
  `uv run python tools/wheelhouse.py`; nach einer Änderung an `ausleihe-api`
  `uv run python tools/wheelhouse.py --nur-ausleihe`. Sonst schlägt
  `tests/test_wheelhouse.py` fehl, und die Schulrechner (ohne PyPI) können nicht
  installieren.
- **Oben im Repo kommt nichts dazu** außer `START.bat` und `programm/`.

## Konventionen

- **Deutsch** in Bezeichnern, Docstrings, Fehlermeldungen, Commits und Doku.
  Bibliotheksnamen und Fremdbegriffe bleiben, wie sie sind.
- **Fehler an die Oberfläche** sind deutscher Klartext für Lehrkräfte:
  `{"fehler": "…"}`. Welche Ausnahme welcher Status wird, steht an **einer**
  Stelle: `app/fehler.py`.
- **Neue oder geänderte Route:** Zeile in `docs/api.md`, sonst schlägt
  `tests/test_api_doku.py` fehl. Anfragekörper als Pydantic-Modell in
  `app/modelle.py`, mit Docstring.
- `app.state` nur über `zustand(request)` (`app/zustand.py`).
- PDF-Layout nur über `buecherlisten.core.layout` importieren.
- Ruff erzwingt Komplexität ≤ 15 (`C90`), `zip(..., strict=…)` (B905);
  verschachtelte `def` zählen zur äußeren Funktion.
- **Docstrings sagen den zeitlosen Grund**, keine Datumsgeschichte; Hergänge
  gehören in `docs/roadmap.md` und Commit-Nachrichten.
- **Doku nicht doppeln:** `architektur.md` ist kanonisch, alles andere verlinkt
  dorthin.

## Prüfen ohne IServ

- Tests laufen ohne Netz: IServ ist ein Fake (`tests/conftest.py`), das WebDAV
  von IServ ein lokaler wsgidav-Server (`tests/webdav_server.py`), die Mappe die
  leere Vorlage, gefüllt über den Kern.
- Die Oberfläche ausprobieren: `./START.sh` (Arbeitskopie) oder
  `uv run python -m app.start --kein-fenster`. Ohne Bildschirm gibt es kein
  Programmfenster; Seiten, die IServ brauchen, verlangen dann eine Anmeldung
  über `POST /api/anmeldung` mit echten Zugangsdaten, die nur lesend benutzt
  werden.
- JavaScript: `tests/test_oberflaeche.py` prüft den Vertrag zwischen Skript und
  Vorlage, node-Tests die reinen Funktionen. Für mehr DOM-Verhalten jsdom
  **außerhalb** des Repos installieren (`npm install --no-save jsdom` in einem
  Temp-Ordner); `window.location` lässt sich dort nicht ersetzen,
  `HTMLDialogElement.showModal` muss gestubbt werden.
- PDFs nachmessen: [`docs/buecherlisten-layout.md`](docs/buecherlisten-layout.md#nachmessen).

## Bekannte Fallen

- `subprocess.run(..., text=True)` liest unter Windows cp1252; node schreibt
  UTF-8. Immer `encoding="utf-8"` angeben.
- pytest läuft mit `--capture=sys`; fd-Capture schließt unter Windows Tcls
  Standardkanäle. Tk-Tests tragen `@baut_fenster` und laufen in einem Worker.
- Ruffs UP036-Autofix löscht Laufzeit-Versionsprüfungen (`tools/diagnose.py`
  hat deshalb ein `noqa`).
- Nach dem Verschieben des Projektordners zeigen die Skripte im venv ins Leere
  („Failed to spawn“): `.venv` löschen, `uv sync --all-groups`.
- Typen aus `ausleihe-api` kommen nur über `mypy_path`; ob sie ankommen, mit
  `reveal_type` prüfen, nie am Ausbleiben von Fehlern.
