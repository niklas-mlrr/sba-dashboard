# Übergabe: weiterentwickeln, betreiben, Schuljahreswechsel

Für alle, die das Programm übernehmen, nachdem die ersten Entwickler die Schule
verlassen haben. Diese Seite und der Rest von `docs/` sind alles, was es an
Doku gibt; ein Wiki o. Ä. existiert für Nachfolger nicht. Bedienung:
[`nachfolge-anleitung.md`](nachfolge-anleitung.md). Begriffe:
[`fachlich.md`](fachlich.md). Für Coding-Agenten: [`../AGENTS.md`](../AGENTS.md).

## Das Repo und die Updates

Der Code liegt öffentlich auf GitHub unter `niklas-mlrr/sba-dashboard`, der
IServ-Client unter `niklas-mlrr/ausleihe-api`. **Beide Repos bleiben bei diesem
Konto.** Wer weiterentwickeln will, lässt sich vom Inhaber als *Collaborator*
eintragen (auf GitHub: Settings → Collaborators); die Anfrage geht am
einfachsten als Issue im Repo oder über die Schule.

**Was auf `main` landet, landet auf dem Rechner der Schule.** Das
Programmfenster holt Updates von `main` dieses Repos (`REPO_URL` und `ZIP_URL`
in `app/aktualisierung.py`): beim Start still, auf Knopfdruck „Auf Updates
prüfen“. Deshalb:

- Auf einem Branch arbeiten und erst nach grüner CI nach `main` mergen.
- Vor dem Merge die Bedienung prüfen, nicht nur die Tests (siehe `AGENTS.md`,
  „Prüfen ohne IServ“).
- Ein kaputtes Update lässt sich zurücknehmen: der Austausch hebt die vorige
  Fassung in `%LOCALAPPDATA%\sba-dashboard\vorherige-version` auf, und ein
  Revert auf `main` kommt beim nächsten Update an. Einzelheiten:
  [`verteilung.md`](verteilung.md#updates-über-das-programmfenster-2026-12-10).

**Falls der Inhaber nicht erreichbar ist:** Repo forken, in
`app/aktualisierung.py` `REPO_URL` und `ZIP_URL` auf den Fork setzen und das
Programm **einmal von Hand** auf den Rechner der Schule bringen (ZIP des Forks
entpacken, `START.bat`). Bis dahin holt die installierte Fassung weiter vom
alten Repo. Dasselbe gilt für `ausleihe-api`, dessen Rad in `wheels/` liegt.

## Was man an Zugängen braucht

- **IServ-Konto mit der Verwalter-Rolle der Schulbuchausleihe**
  (`mod_sbl_role_admin`). Mit der Helfer-Rolle gehen Bücherlisten, aber keine
  Anmeldezahlen, keine Schuljahresliste und keine IServ-Druckversionen.
  Welche Rolle was darf: `ausleihe-api/docs/auth.md`.
- **Schreibrechte auf den Hauptordner** im IServ (etwa die Gruppe
  `Buchausleihe Admins`) oder auf dem Netzlaufwerk.
- Zum Entwickeln: Python ≥ 3.10, [`uv`](https://docs.astral.sh/uv/), node 22,
  Git, und beide Repos nebeneinander geklont (README, „Entwickeln“). Für die
  Tests braucht es **keine** IServ-Zugangsdaten.

## Betrieb auf dem Rechner der Schule

`START.bat` richtet alles unter `%LOCALAPPDATA%\sba-dashboard\` ein:

| Pfad | Inhalt |
|------|--------|
| `app\sba-dashboard\` | Spiegel von `programm/`, daraus läuft das Programm |
| `venv\` | Python-Umgebung; `requirements.installed.txt` merkt den installierten Stand |
| `config.json` | Benutzerkonfiguration: Domain, Ordner, Abweichungen vom Standard |
| `start.log` | was das Programm beim Start ausgibt; Fehlerursache Nummer eins |
| `update.log` | jeder Update-Versuch |
| `vorherige-version\` | die Fassung vor dem letzten Update |

Vor Ort einmalig nötig: Python ab 3.10 (64 Bit, für alle Benutzer, mit
PATH-Eintrag) und, für Updates per Git, Git. Ohne Git kommt das Update als ZIP.
`github.com` muss über den Proxy der Schule erreichbar sein.

**Wenn etwas nicht geht**, der Reihe nach: `start.log` lesen,
`tools/diagnose.py` laufen lassen (Bericht ohne Zugangsdaten, schreibt nie in
die Mappen), Prüfliste [`schul-laptop-test.md`](schul-laptop-test.md). Typische
Fallen der Schulrechner:

- Im PATH steht zuerst ein **Python 2.7**; `START.bat` sucht deshalb selbst
  (Registry, übliche Ordner) nach einem Python ab 3.10 mit `venv`.
- **PyPI ist nicht erreichbar**; deshalb liegen alle Pakete als Räder in
  `wheels/`. Online geht es nur als Rückfall über den PAC/WPAD-Proxy.
- **Nicht als Administrator starten:** gemappte Laufwerke sind dann
  unsichtbar, und `%LOCALAPPDATA%` gehört dem Admin-Konto.
- **„Die Datei ist in Excel geöffnet“** kann auch ein zweites Programmfenster
  oder ein Virenscanner sein: unter Windows scheitert das Ersetzen einer Datei,
  solange irgendein Handle offen ist. Das Programm wiederholt kurz; hält es an,
  ist es wirklich Excel.

## Schuljahreswechsel

- **Jahresordner** legt das Programm selbst an, sobald es zum ersten Mal in ein
  Schuljahr speichert. Welches Schuljahr „laufend“ ist, sagt IServ; ohne
  Anmeldung gilt ab dem 1. August das neue.
- **Planungsdatei** des nächsten Schuljahrs: in den Bücherlisten über das Menü
  „Planungsdatei anlegen“ (Kopie des Vorjahrs oder aus IServ).
- **Bestandsmappe und Mehrjahresbände** liegen im Ordner des *laufenden*
  Schuljahrs. Nach dem Wechsel ist dieser Ordner leer, bis jemand die
  Bestandsmappe des neuen Jahres hineinlegt; Excel-Dateien direkt im
  Hauptordner nennt das Programm, liest sie aber nicht. Ob es dafür einen
  eigenen Ablauf geben soll, ist offen ([`roadmap.md`](roadmap.md), „das
  Schuljahr auch für Bestand und Mehrjahresbände“).
- **Mehrjahresbände** für das neue Jahr: „Aus IServ erzeugen“ im Reiter.

## Wenn sich draußen etwas ändert

- **Neue Python-Version auf den Schulrechnern:** in `tools/wheelhouse.py` die
  Liste `ZIELE` erweitern, `uv run python tools/wheelhouse.py` und prüfen, dass
  alle kompilierten Pakete (pydantic-core, pillow, markupsafe,
  charset-normalizer) für die Version Räder haben. Fehlt eins, versucht pip zu
  kompilieren und scheitert ohne Visual C++.
- **IServ oder das Ausleihe-Modul ändert seine API:** Der Abruf und die
  Bücherlisten brechen ab, die Excel-Dateien bleiben lesbar. Reparatur in
  `ausleihe-api` (dort `docs/`, vor allem wie man Endpunkte ohne Schreiben
  findet), danach das Rad neu bauen: `uv run python tools/wheelhouse.py --nur-ausleihe`.
- **Das Layout der IServ-Bücherlisten ändert sich:** Vorgaben und Nachmessen in
  [`buecherlisten-layout.md`](buecherlisten-layout.md).
- **Die Excel-Vorlage der Bestandsliste ändert sich** (neue Fächer, Spalten):
  Das Raster wird selbst erkannt, aber nach Regeln, die in
  [`architektur.md`](architektur.md#warum-das-raster-nicht-naiv-gelesen-werden-darf)
  stehen. Die leere Vorlage für Tests neu erzeugen: `tools/erzeuge_vorlage.py`.

## Offen bei der Übergabe

Die vollständige Liste steht in [`roadmap.md`](roadmap.md). Das Wichtigste:

- Der vollständige **Testlauf auf einem Schulrechner** nach
  [`schul-laptop-test.md`](schul-laptop-test.md) steht aus.
- Der **echte Neustart nach einem Update** über `START.bat` und der Start ohne
  Konsole sind auf Windows nur in der CI und in Simulation geprüft.
- **Schuljahr für Bestand und Mehrjahresbände** (siehe oben).
- Die **Fach-Aliase** der Mehrjahresbände (`mehrjahresbaende_fach_aliase`)
  zeigen sich erst bei einem Lauf gegen echte Bücherlisten.
