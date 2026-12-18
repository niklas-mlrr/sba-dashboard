# Routen

Alle Routen des Dashboards. Die Anfragekörper stehen als Pydantic-Modelle mit
Docstring in [`app/modelle.py`](../app/modelle.py); die Spalte „Körper“ nennt
das Modell. Jede Fehlerantwort hat die Form `{"fehler": "<deutscher Klartext>"}`;
welche Ausnahme zu welchem Status wird, steht als Tabelle in
[`architektur.md`](architektur.md#ausnahme--http-steht-an-genau-einer-stelle).

`tests/test_api_doku.py` vergleicht die Tabellen mit den Routen der Anwendung:
eine neue, umbenannte oder gelöschte Route ohne Zeile hier macht die Suite rot.

Liegen die Mappen im IServ (`webdav_ordner`), braucht jede Route, die eine
Mappe liest oder schreibt, die Anmeldung und antwortet sonst 401.

## Seiten

| Route | Zweck |
|-------|-------|
| `GET /` | Bestandstabelle (serverseitig gerendert) |
| `GET /buecherliste/{ansicht}` | Bücherlisten-Übersicht nach `fach`, `verlag` oder `jahrgang`, Abweichungen zu IServ markiert (braucht Anmeldung) |
| `GET /buecherliste/aenderungen` | Änderungsliste: Einführungen und Ausmusterungen des Schuljahrs zum Genehmigen oder Ablehnen |
| `GET /buecherliste/uebersicht` | Alle Buchreihen in einer Tabelle, Fach wie in der Verlags-, Verlag wie in der Fach-Ansicht; nur lesend, ohne Druck. `?filter=` (einer von `planung` für Fach- und Jahrgangsänderungen, `buchreihe`, `iserv`) zeigt nur Zeilen, die dafür zählen, und nur dessen Markierungen |
| `GET /buecherliste/{ansicht}/{name}` | Bücher eines Fachs, Verlags oder Jahrgangs |
| `GET /buecherliste/{ansicht}/pdf` | Bücherlisten mehrerer Fächer, Verlage oder Jahrgänge als PDF (Druckmenü, Optionen in der URL, Antwort `inline`) |
| `GET /buecherliste/{ansicht}/{name}/pdf` | Bücherliste eines Fachs, Verlags oder Jahrgangs als PDF |
| `GET /mehrjahresbaende` | Übersicht, welche Bücher am Schuljahreswechsel abzugeben sind |

## Bestandstabelle und Abruf

| Route | Zweck | Körper |
|-------|-------|--------|
| `GET /api/rows` | Zeilen als JSON, mit `mtime` und Cache-Alter | |
| `POST /api/cell` | Eine Zahl in „Bestellt“ ändern, nur über den Zeilenschlüssel | `ZellAnfrage` |
| `POST /api/refresh` | Abruf aus IServ starten, **ohne Körper** → 202 | |
| `GET /api/refresh/status` | Fortschritt des Abrufs (immer 200) | |

## Buchplanung

| Route | Zweck | Körper |
|-------|-------|--------|
| `GET /api/buchplanung` | Gespeicherter Stand eines Schuljahrs (`?schuljahr=…`; ohne Datei `planung: null`) | |
| `POST /api/buchplanung/anlegen` | Planungsdatei eines Schuljahrs anlegen: als Kopie, aus IServ oder aus dem IServ-Vorjahr. Die Kopie bekommt gleich Fächer und Wahlregeln des Vorjahrs zum Bestätigen; aus IServ kommt ein `token` mit der Frage nach Fach und Jahrgang zurück, dann Fächer und Wahlregeln zum Ausfüllen (`faecher` als HTML, `vorschlag` als Daten). Geschrieben wird auf jedem Weg erst mit `faecher`, `regeln` und `jahrgaenge` | `AnlegenAnfrage` |
| `POST /api/buchplanung/abgleich` | Beide Schuljahre aus IServ holen und zusammenführen | `AbgleichAnfrage` |
| `POST /api/buchplanung/fach` | Freigabe der Fachkonferenzleitung | `FachbestaetigungAnfrage` |
| `POST /api/buchplanung/faecher` | „Fächer bearbeiten“: die Blätter `Fächer` und `Wahlregeln` als Ganzes; dort kommen neue Fächer dazu, ein Fach ohne Bücher lässt sich umbenennen (`bisher`) und löschen; vor dem Drucken müssen die Fächer aus `pflicht` Kürzel und Kürzel der Fachkonferenzleitung haben | `FaecherAnfrage` |
| `POST /api/buchplanung/fach/angaben` | „Fach bearbeiten“: ein Fach und die Wahlregeln, die es nennen; nur mit Kürzel und Kürzel der Fachkonferenzleitung, ein Fach aus IServ (`vorhandene`) darf in der Datei noch fehlen | `FachangabeAnfrage` |
| `POST /api/buchplanung/buch` | Das Planungsmenü eines Buchs in einem Fach, ganzer Stand in einem Zug | `BuchplanungsAnfrage` |
| `POST /api/buchplanung/buchreihe` | Das Buchmenü der Verlags-Ansicht: Buchreihe, Erscheinen und Auslaufen beim Verlag (Signatur aus der IServ-Anmeldung, sobald sich die Verfügbarkeit ändert) | `VerlagsmenueAnfrage` |
| `POST /api/buchplanung/buch/neu` | „Buchreihe hinzufügen“ auf der Fach-Seite | `BuchHinzufuegenAnfrage` |
| `POST /api/buchplanung/planung` | Eine einzelne Planungszeile | `PlanungsAnfrage` |
| `POST /api/buchplanung/antrag` | Einen Antrag der Änderungsliste genehmigen, ablehnen oder auf offen setzen | `AntragAnfrage` |
| `POST /api/buchplanung/ruecklage` | Rücklage einer Fachschaft | `RuecklageAnfrage` |
| `GET /api/schuljahre` | Schuljahre für „Schuljahr wechseln“ und das ausgewählte | |
| `POST /api/schuljahr` | Schuljahr der Bücherlisten wählen, bis zum nächsten Start | `SchuljahrAnfrage` |

## Mehrjahresbände

| Route | Zweck | Körper |
|-------|-------|--------|
| `GET /api/mehrjahresbaende` | Die Übersicht als JSON | |
| `POST /api/mehrjahresbaende/erzeugen` | Aus zwei Schuljahren neu rechnen und die Datei schreiben | `ErzeugenAnfrage` |
| `POST /api/mehrjahresbaende/marke` | Eine Zelle ändern | `MarkenAnfrage` |

## Programmfenster

| Route | Zweck | Körper |
|-------|-------|--------|
| `GET /api/einstellungen` | Domain, Ordner und gefundene Mappe | |
| `POST /api/einstellungen` | Domain oder Ordner (auf dem Rechner oder im IServ) festlegen; ein Ordner ohne Kennungsdatei bringt 409 mit `frage`, „Ja“ schickt `kennzeichnen` | `EinstellungenAnfrage` |
| `GET /api/webdav/ordner` | Ordnerbrowser: Unterordner von `?pfad=…` im WebDAV von IServ (braucht Anmeldung) | |
| `POST /api/webdav/ordner` | Ordner im IServ anlegen, nie direkt unter `Groups` | `OrdnerAnlegenAnfrage` |
| `POST /api/anmeldung` | Bei IServ anmelden | `AnmeldeAnfrage` |
| `GET /api/anmeldung` | Wer angemeldet ist und wann es verfällt (nie das Passwort) | |
| `DELETE /api/anmeldung` | Abmelden, Client verwerfen | |
| `POST /api/beenden` | Server beenden | |
| `GET /health` | `{"status": "ok", "version": …}` | |
