# Verteilungsgrenze: zwei Repos, ein venv

Stand: 2026-09-04, zur Zusammenlegung fortgeschrieben am 2026-09-18, zum
Programmordner (nur `START.bat` oben, alles andere in `programm/`, Client als
Rad) am 2026-11-15 — siehe [den Abschnitt dazu](#der-programmordner-auf-dem-rechner-der-lehrkraft-2026-11-15). Diese
Datei beantwortet eine Frage, die der Wartbarkeits-Durchgang aufgeworfen hat:
**wie kommen `ausleihe-api` und `sba-dashboard` auf den Schul-Laptop, ohne dass
die Anwendung davon abhängt, wo genau die Ordner liegen?**

Es waren drei Repos, bis `sba-bestand` am 2026-09-18 in `sba-dashboard`
aufgegangen ist. Die Abwägung unten ist deshalb an zwei Stellen eingetroffen und
wird nicht nachträglich glattgezogen: Möglichkeit 1 („Monorepo") war für *alle
drei* Repos verworfen — und ist für genau eines davon am Ende doch gewählt
worden. Der Unterschied ist der, der in der Begründung schon stand: `sba-bestand`
war keine wiederverwendbare Bibliothek mit eigenen Nutzern, sondern hatte genau
einen Leser. `ausleihe-api` hat drei und bleibt getrennt.

Bis hierher galt: das Geschwister-Layout ist verbindlich, und `START.bat` setzt
zur Laufzeit einen `PYTHONPATH` auf die beiden Nachbarordner. Das funktioniert,
koppelt aber die *laufende* Anwendung an eine Ordnerstruktur. Ein halb
gespiegelter Ordner, ein umbenannter Nachbar oder ein Fenster mit altem
`PYTHONPATH` bricht sie an einer Stelle, an der niemand mehr sucht.

## Die drei Möglichkeiten

### 1. uv-Workspace / Monorepo

Ein Workspace verlangt **eine** Wurzel mit einer `pyproject.toml`, die die
Mitglieder auflistet. Die drei Projekte sind aber drei eigene GitHub-Repos, und
`~/projects/sba/` ist absichtlich kein Repo. Ein Workspace hieße also entweder
die drei Repos zusammenlegen, oder ein viertes Repo als Wurzel einführen, das
die anderen drei als Submodule oder Unterordner trägt.

Dagegen sprechen drei Dinge:

* `ausleihe-api` ist die einzige wirklich wiederverwendbare Bibliothek und wird
  auch von `ausleihe-ausgabe` und `sba-launcher` benutzt. Sie in ein
  Dashboard-Monorepo zu ziehen macht sie zum Anhängsel eines Werkzeugs.
* Die Repo-Trennung ist die Übergabegrenze: ein Nachfolger kann `sba-dashboard`
  verstehen, ohne die Scan-Station zu lesen.
* Der Gewinn wäre ein gemeinsamer Lockfile. Den gibt es faktisch schon, weil
  `uv.lock` des Dashboards die Pfad-Abhängigkeiten mitauflöst.

**Verworfen** — Aufwand an der Repo-Struktur, Gewinn nur an der Lockfile.

### 2. Versionierte Wheels

`ausleihe-api` und (damals) `sba-bestand` würden Versionen bekommen, gebaut und
veröffentlicht (PyPI oder GitHub Releases); `sba-dashboard` hinge an
`iserv-ausleihe-api==0.2.*`.

Das ist die richtige Antwort, sobald es mehrere Nutzer mit unterschiedlichen
Stufen gibt. Heute nicht: jede Änderung an `bestand/core/` bräuchte einen
Versionsschub, einen Build und eine Freigabe, bevor das Dashboard sie sieht.
Bei einer Person, die an allen drei Repos gleichzeitig arbeitet, ist das genau
der Schritt, der in der Praxis übersprungen wird — und dann ist die Version im
Lockfile eine Lüge.

**Zurückgestellt** — richtig für später, jetzt Prozessaufwand ohne Nutzen.
Wann es sich lohnt: sobald ein zweiter Rechner eine *andere* Fassung von
`sba-bestand` fahren soll als der Entwicklungsstand.

### 3. Pfad-Abhängigkeiten in der Entwicklung, echter Install in der Auslieferung

**Gewählt.** Die Grenze läuft zwischen Entwickeln und Ausliefern:

* **Entwickeln** bleibt wie bisher: `[tool.uv.sources]` bindet die beiden
  Nachbarrepos als editable-Pfad ein. Eine Änderung in `bestand/core/` ist im
  Dashboard sofort sichtbar, ohne Build und ohne Versionsschub. Das
  Geschwister-Layout bleibt für Entwicklung und Tests verbindlich.
* **Ausliefern** hängt an nichts mehr außer dem venv. `START.bat` spiegelt die
  Quellbäume wie bisher nach `%LOCALAPPDATA%`, installiert dann aber
  `ausleihe-api` als gewöhnliches (nicht editable) Paket in dasselbe venv:

  ```bat
  pip install --no-build-isolation --no-deps "%CODE%\ausleihe-api"
  ```

  Bis 2026-09-18 stand hier ein zweiter Pfad, `"%CODE%\sba-bestand"`. Er ist
  weggefallen, ohne die Regel zu brechen: `bestand/` und `buecherlisten/` liegen
  jetzt im gespiegelten `sba-dashboard`-Baum selbst, also im
  Arbeitsverzeichnis, aus dem `python -m app.start` läuft. Sie werden von dort
  importiert wie `app` — und hängen damit an genau derselben einen Kopie, nicht
  an einem Ordner daneben.

  Danach ist kein `PYTHONPATH` mehr gesetzt. Die Spiegelordner sind nur noch
  Bauzutat, nicht Laufzeitabhängigkeit.

Drei Details, die diese Variante überhaupt tragfähig machen:

* `--no-build-isolation` benutzt das `setuptools`, das beim Anlegen des venv
  mitinstalliert wird, statt bei jedem Update eines aus dem Netz zu holen.
  Damit läuft ein Update auch dann, wenn der Laptop gerade offline ist.
* `--no-deps` hält `requirements.txt` als **einzige** Quelle für Paketversionen.
  Sonst könnte ein Sibling-Install eine andere `openpyxl`-Fassung nachziehen als
  die aus dem Lockfile exportierte.
* Neu installiert wird nur, wenn `robocopy` gemeldet hat, dass sich an den
  Geschwisterbäumen etwas geändert hat (Rückgabecode 1), oder wenn das venv neu
  ist. Ein gewöhnlicher Start baut also nichts.

## Was noch mit umgezogen ist

`atomic_save_workbook` lag in `ausleihe/inventory_excel.py`, also im
IServ-Client. Die Funktion kennt weder IServ noch HTTP, nur Dateisystem und
openpyxl. Sie liegt jetzt in `bestand/core/excel_io.py`, wo die CLI der
Bestandsliste und das Dashboard sie beide brauchen. `match_book` bleibt in
`ausleihe-api`: es prüft Buchdaten der API auf Eindeutigkeit und wird auch von
`sba-launcher` benutzt.

`reportlab` ist in `sba-bestand` von einer Pflicht- zu einer
Extra-Abhängigkeit geworden (`sba-bestand[pdf]`). Nur
`buecherlisten/generate_booklists.py` braucht es. Vorher installierte der
Schul-Laptop reportlab **und** Pillow — rund 15 MB Pakete, die das Dashboard nie
importiert, und zwei zusätzliche Räder, an denen die Ersteinrichtung scheitern
konnte.

**Seit 2026-09-17 braucht das Dashboard reportlab doch.** Es druckt die
Bücherlisten nach Fach, Verlag und Jahrgang (`GET /buecherliste/{ansicht}/pdf`)
mit `buecherlisten.core`. Damit hatte das Extra seinen Sinn verloren: es sollte
*anderen* Nutzern von `sba-bestand` die 15 MB ersparen, und der einzige andere
Nutzer war das Bestands-CLI — im selben Repo. Seit 2026-09-18 stehen
`reportlab>=4,<5` und `pypdf>=5,<7` deshalb als gewöhnliche Abhängigkeiten in
`pyproject.toml`; `[pdf]` und `uv sync --extra pdf` gibt es nicht mehr. Für
`requirements.txt` und den Schul-Laptop ändert sich dadurch **nichts**: das
Dashboard zog das Extra ohnehin immer mit, reportlab, Pillow und pypdf standen
schon vorher darin. Das Risiko von oben gilt unverändert: findet pip für die
Python-Version des Laptops kein Pillow-Rad, scheitert die Ersteinrichtung.
Prüfpunkt G2-7 in `schul-laptop-test.md`.

## Das eingefrorene Repo `sba-bestand`

Der lokale Ordner `sba-bestand` ist am 2026-09-18 gelöscht worden, das GitHub-Repo
`niklas-mlrr/sba-bestand` **nicht**. Der Grund ist `sba-launcher`: er klont es
(`core/gitops.py`), legt daneben ein eigenes `.venv-bestand` an und startet
`bestand/update_bestand_auto.py` (`core/bestand.py`, `gui/tab_bestand.py`,
`scripts/seed_from_iserv.py`). Ein Löschen oder Archivieren hätte den Launcher
sofort gebrochen.

Damit ist das Repo dort ein **eingefrorener Stand**: Änderungen an
`bestand/core/` in diesem Repo erreichen den Launcher nicht mehr. Wer das
zusammenführen will, hat zwei Wege — den Launcher auf `sba-dashboard` umstellen
(Klon-URL, Venv-Pfad, Skriptpfad in `core/bestand.py`), oder das CLI aus dem
Launcher herauslösen. Bis dahin gilt: eine Korrektur, die auch den
Bestands-Abruf des Launchers betrifft, muss **in beiden** Repos landen.

## Das Programmfenster braucht Tk — und bringt keine Abhängigkeit mit

Das Fenster (seit 2026-09-10, siehe [`architektur.md`](architektur.md#das-programmfenster-warum-der-server-in-den-nebenthread-wanderte))
ist **tkinter** aus der Standardbibliothek. `requirements.txt` ändert sich damit
nicht, und das ist hier keine Kleinigkeit: die Datei ist erzeugt, wird in der CI
gegen `uv export` geprüft, und jede neue Laufzeitabhängigkeit wäre ein weiteres
Paket, das die Ersteinrichtung auf dem Schul-Laptop aus dem Internet holen muss.

Tk ist beim Installer von python.org standardmäßig dabei („tcl/tk and IDLE", in
der Vorauswahl angehakt). Fehlt es — ein abgewähltes Häkchen, eine abgespeckte
Store-Fassung, ein Linux ohne `python3-tk` —, ist das **kein Startfehler**: der
Start fällt auf den Ablauf ohne Fenster zurück und nennt den Grund im Klartext
(`app.fenster.tkinter_verfuegbar`, ausgewertet in `app/start.py`). Ohne Fenster
gibt es dann allerdings keine Anmeldemaske, und damit keinen Abruf ohne
`POST /api/anmeldung` von Hand. Auf dem Schul-Laptop ist das deshalb ein Punkt
der Prüfliste (A2b), nicht eine Annahme.

## Der Programmordner auf dem Rechner der Lehrkraft (2026-11-15)

Der Programmordner liegt **lokal** auf dem Rechner der Person, die das Programm
benutzt — ein entpackter ZIP-Download von GitHub, ein Klon oder eine Kopie
dieses Repos. Auf dem Netzlaufwerk liegen nur die Excel-Dateien, daran ändert
sich nichts. Damit dieser Ordner für jemanden ohne technisches Vorwissen
verständlich ist, liegt oben nur noch `START.bat`; alles andere steckt in
`programm/`:

```
sba-dashboard/
  START.bat
  programm/    app/, bestand/, ..., wheels/, pyproject.toml, START.sh, ...
  .github/     nur für GitHub; per export-ignore nicht im ZIP-Download
```

Drei Folgen, die über das Verschieben hinausgehen:

* **Der IServ-Client kommt als Rad mit.** Der Abschnitt „Gewählt" oben setzte
  voraus, dass `ausleihe-api` als Nachbarordner neben dem Programmordner liegt.
  Auf dem Rechner der Lehrkraft tut es das nicht. `tools/wheelhouse.py` baut den
  Client deshalb aus dem Geschwister-Repo nach `programm/wheels/`, und
  `START.bat` installiert ihn von dort (`--no-index --no-deps --force-reinstall`).
  Die Grenze aus Möglichkeit 3 bleibt: entwickelt wird weiter gegen den
  editable-Pfad (`../../ausleihe-api`), ausgeliefert wird ein Install. Das ist
  **nicht** Möglichkeit 2: es gibt keine Versionen und keine Veröffentlichung,
  nur einen Bauschritt (`uv run python tools/wheelhouse.py --nur-ausleihe`), und
  `tests/test_wheelhouse.py` vergleicht das Rad mit dem Quellbaum daneben — ein
  vergessener Neubau fällt also in der Suite auf, nicht in der Schule. Das Rad
  wird mit festem `SOURCE_DATE_EPOCH` gebaut, gleicher Quellcode ergibt
  gleiche Bytes; daran erkennt `START.bat`, ob neu installiert werden muss.
  `setuptools` und `--no-build-isolation` sind damit weggefallen.
* **Gespiegelt wird nur `programm/`**, an denselben Ort wie vorher
  (`%LOCALAPPDATA%\sba-dashboard\app\sba-dashboard`). Ein eingerichteter
  Rechner behält venv, Benutzerkonfiguration und Cache.
* **Fehlt `programm/` neben `START.bat`** — typisch, wenn eine ZIP-Datei nur im
  Explorer geöffnet und nicht entpackt wurde —, sagt `START.bat` genau das.

## Ohne PyPI: `wheels/` und die Python-Suche von `START.bat`

Die Schulrechner erreichen PyPI nicht direkt (pip endet mit `WinError 10061`).
`wheels/` enthält deshalb jedes Paket aus `requirements.txt` plus `pip` als
fertiges Rad für 64-Bit-Windows auf x64 (Python 3.10 bis 3.15) und auf ARM
(3.11 bis 3.15), dazu das Rad von `ausleihe-api`, zusammen knapp 90 MB, und
liegt bewusst im Repo. Fehlt ein Rad, versucht pip zu kompilieren, und das
scheitert ohne Visual C++ (2026-11-15 auf einem ARM-Laptop mit Python 3.15).
Deshalb auch `uvicorn` ohne `[standard]`: httptools, pyyaml, watchfiles und
websockets braucht die App nicht.

`START.bat` installiert zuerst ohne Internet aus `wheels/` (der Ordner wird
nicht nach `%LOCALAPPDATA%` gespiegelt). Nur wenn das scheitert, geht es übers
Netz, mit dem Proxy, den Windows per PAC/WPAD für pypi.org nennt. Bei späteren
Starts vergleicht es `requirements.txt` und das Rad des Clients Byte für Byte
mit dem zuletzt erfolgreich installierten Stand und installiert nur bei einer
Änderung. `tests/test_wheelhouse.py` schlägt fehl, sobald `wheels/` nicht mehr
zu `requirements.txt` oder zum Quellbaum von `ausleihe-api` passt.

`ausleihe-api` steht nicht in `requirements.txt`: als Pfad-Abhängigkeit hätte
es in einer Datei, die auf einem fremden Rechner mit `pip install -r`
verarbeitet wird, keine gültige Adresse.

**Python** sucht `START.bat` nicht nur als erstes `python` im PATH: auf den
Schulrechnern ist das ein Python 2.7, das Python 3 liegt ohne py-Launcher
daneben. Durchsucht werden jeder PATH-Treffer, die Registry (PEP 514) und die
üblichen Installationsordner; genommen wird das erste Python ab 3.10 mit `venv`.

## Updates über das Programmfenster (2026-12-10)

„Auf Updates prüfen“ steht unten im Programmfenster neben „Beenden“. Beim Start
fragt das Programm außerdem still nach und meldet sich nur, wenn es eine neue
Version gibt. Code: `app/aktualisierung.py`, Fenster: `Hauptfenster._pruefe_updates`
in `app/_fenster_tk.py`.

* **Dialoge des Systems,** wie bei „Beenden“ (seit 2026-12-10): die Frage nach
  dem Update als Ja/Nein, „auf dem neuesten Stand“ als Info, ein Fehler beim
  Prüfen als Warnung, ein gescheitertes Update als Fehler. Während die neue
  Fassung lädt, steht der Fortschritt grau in der Meldezeile des Hauptfensters;
  „Beenden“ ist dann gesperrt und sagt warum.

* **Nur im Produktivmodus.** `START.bat` setzt `SBA_PROGRAMMORDNER=%~dp0`;
  ohne die Variable (Mac, VPS, `uv run`) gibt es den Knopf nicht. Ein Update
  verwirft lokale Änderungen, auf einem Entwicklungsrechner wäre das die
  ungesicherte Arbeit.
* **Welcher Stand?** Lokal aus `.git` (ohne das Programm `git`) oder aus
  `programm/STAND`, das `git archive` per `export-subst` mit dem Commit füllt.
  Auf GitHub aus `info/refs?service=git-upload-pack`, wie `git ls-remote`, ohne
  das Stundenkontingent der API.
* **Holen, drei Wege:** `git fetch` in den Klon → frischer `git clone --depth 1`
  nach `.sba-update/neu` → das ZIP von `codeload.github.com`. Der Proxy kommt
  wie bei pip aus PAC/WPAD (PowerShell), Git bekommt ihn als `http.proxy`.
  Ein ZIP-Rechner mit Git wird dabei zum Klon.
* **Nie pushen:** nur fetch, clone und Download. Kein Credential-Helper, keine
  Abfrage, und die Push-Adresse jedes Klons ist `kein-push-erlaubt`.
* **Austauschen** erst, wenn das Programm weg ist. `START.bat` ist dann längst
  zu: es übergibt an `pythonw.exe` und wartet nicht (wichtig, weil `cmd.exe`
  eine Batchdatei während der Ausführung nachliest). Das Programm endet mit
  Code 75, und ein Helfer (`python -m app.aktualisierung abschliessen`, ohne
  Konsole) wartet auf die Prozesskette aus Programm und venv-Starter. Dann `git checkout -f` + `clean`
  oder ein Tausch per Umbenennen im Programmordner, mit Zurückrollen. Scheitert
  `checkout`, baut er einen Klon aus den schon geholten Objekten, ohne Netz.
  Ein portables `programm/python` bleibt in jedem Fall.
* **Danach** startet der Helfer `START.bat` wie ein Doppelklick
  (`os.startfile`). Das neue Fenster zeigt das Ergebnis einmal an. Spuren:
  `%LOCALAPPDATA%\sba-dashboard\update.log`; der Stand vor dem letzten Update
  (ohne `wheels`) liegt in `%LOCALAPPDATA%\sba-dashboard\vorherige-version`.

Grenzen: Ohne Verbindung zu `github.com` gibt es kein Update. Das Programm läuft
dann unverändert weiter und sagt es. Ein Programmordner ohne Schreibrechte
(etwa unter `C:\Program Files`) lässt sich nicht aktualisieren. Rechner mit einer
Fassung von vor dem Knopf brauchen ein letztes Update von Hand.

## Migration

Auf einem Laptop, der schon einmal mit der alten `START.bat` gestartet wurde,
genügt ein Doppelklick auf die neue:

1. `robocopy` spiegelt die geänderten Quellbäume und meldet Änderungen.
2. `requirements.txt` hat sich geändert (reportlab und Pillow sind weg), also
   läuft `pip install -r` erneut. Die beiden nicht mehr benötigten Pakete
   bleiben im venv liegen; das ist Ballast, kein Fehler.
3. Der IServ-Client wird ins venv installiert.
4. Der Start setzt keinen `PYTHONPATH` mehr.

Seit 2026-11-15 kommt bei einem schon eingerichteten Rechner hinzu: der erste
Start installiert den Client einmal aus `programm\wheels` neu (es gibt noch
keine Kopie des installierten Rads im venv) und löscht den nicht mehr
gebrauchten Spiegel `%LOCALAPPDATA%\sba-dashboard\app\ausleihe-api`.

Ein vorhandenes venv muss **nicht** gelöscht werden. Wer sauber anfangen will,
löscht `%LOCALAPPDATA%\sba-dashboard\venv`; der nächste Start legt es neu an.
Die Benutzerkonfiguration und die Arbeitsmappe sind davon nicht betroffen.

## Rollback

Der Weg zurück ist eine Änderung an `START.bat` und sonst nichts:

1. Vor `python -m app.start` wieder
   `set "PYTHONPATH=%CODE%\ausleihe-api"` setzen. (Vor 2026-09-18 stand
   `%CODE%\sba-bestand` mit davor; der Ordner existiert nicht mehr.)
2. Den Abschnitt „3b" (`pip install --no-build-isolation ...`) entfernen oder
   überspringen.
3. `%LOCALAPPDATA%\sba-dashboard\venv` löschen, damit die installierten
   Geschwister-Pakete nicht mehr die gespiegelten Quellbäume überdecken.
   Diesen Schritt nicht vergessen: sonst importiert Python weiter aus
   `site-packages` und ein `PYTHONPATH` sieht wirkungslos aus.

Der Umzug von `atomic_save_workbook` ist davon unabhängig und wird nicht
zurückgerollt — er betrifft nur, aus welchem Modul die Funktion importiert wird.
Wer ihn doch zurückdrehen muss: die Datei `bestand/core/excel_io.py` nach
`ausleihe/inventory_excel.py` zurückkopieren und die beiden Importstellen
(`app/excel.py`, `bestand/update_bestand_auto.py`) umbiegen.
