# Bestandsliste im Browser — Anleitung

Diese Anleitung setzt kein Programmierwissen voraus. Sie beschreibt, was das
Programm tut, wie man es bedient und was zu tun ist, wenn etwas nicht geht.

Wer den Code verstehen will, liest stattdessen
[`architektur.md`](architektur.md).

---

## 1. Was das Programm ist

Die **Bestands- und Nachbestellungsliste** ist eine Excel-Datei im
IServ-Gruppenordner `Buchausleihe Admins`. Sie ist 62 Spalten breit: für jedes
Fach vier Spalten, für jeden Jahrgang eine Zeile. Das ist zum Lesen und Rechnen
gebaut, nicht zum Bearbeiten.

Dieses Programm zeigt dieselbe Datei als **gewöhnliche Liste** — eine Zeile je
Buch, sortierbar und filterbar, ohne nach rechts zu scrollen. Man kann darin
Zahlen ändern und die aktuellen Anmeldezahlen auf Knopfdruck aus IServ holen.

Drei Dinge, die dabei wichtig sind:

- **Die Excel-Datei bleibt die Datenbank.** Das Programm legt keine eigene
  Datenbank an. Was Sie hier ändern, steht danach in der Excel-Datei, und wer
  sie in Excel öffnet, sieht es.
- **Es läuft nur auf Ihrem Rechner.** Die Seite ist nicht aus dem Schulnetz
  erreichbar. In der Datei stehen Anmeldezahlen je Jahrgang; das gehört nicht
  auf eine offene Seite.
- **Es speichert kein Passwort.** Sie melden sich einmal im Programmfenster mit
  Ihren eigenen IServ-Zugangsdaten an. Die Anmeldung gilt, solange Sie arbeiten,
  und verfällt nach 30 Minuten ohne Abruf. Auf die Festplatte wird davon nichts
  geschrieben — beim nächsten Start ist alles wieder leer.

---

## 2. Starten

**Doppelklick auf `START.bat`.** Das ist alles.

`START.bat` ist die einzige Datei oben im Programmordner. Daneben liegt nur der
Ordner `programm` — darin steckt das Programm selbst, dort muss man nichts
anfassen. (Windows blendet die Endung oft aus, dann heißt die Datei nur
„START".) Kam der Programmordner als ZIP-Datei, muss er zuerst entpackt werden:
Rechtsklick auf die ZIP-Datei, **Alle extrahieren…**, dann im entpackten Ordner
`START.bat` doppelklicken.

Kurz blitzt ein schwarzes Fenster auf und schließt sich von selbst. Beim ersten
Start und nach einem Update mit neuen Paketen bleibt es einige Minuten offen,
weil es das Programm einrichtet; auch dann bitte warten, nicht schließen und
nicht noch einmal doppelklicken. Danach erscheint das **Programmfenster**.
Das zeigt zuerst ein paar Sekunden „Das Programm startet …“; solange sind die
Knöpfe grau. Danach melden Sie sich dort mit Ihrem IServ-Konto an; dann öffnet sich der Browser
mit der Liste von selbst. Ohne Anmeldung öffnet **Seite öffnen** die Liste.

> **Das Programmfenster nicht schließen, solange Sie arbeiten.** Darin läuft
> das Programm. Wenn Sie es schließen, ist die Seite im
> Browser tot.

Das Programmfenster ist die Schaltzentrale. Darin:

| Feld oder Knopf | Wo | Wofür |
|-----------------|----|-------|
| **Ändern…** neben „IServ: …" | Anmeldeseite | Die IServ-Adresse der Schule ändern |
| Benutzername, Passwort, **Anmelden** | Anmeldeseite | Die IServ-Anmeldung für den Abruf (Abschnitt 5) |
| „Angemeldet als …", **Abmelden** | nach der Anmeldung | Wer angemeldet ist und wann die Anmeldung verfällt |
| **Ordner wählen…** | nach der Anmeldung | Den Ordner im IServ wählen, in dem die Mappen liegen; darunter steht der gewählte. Das Zahnrad ⚙ rechts oben im Ordnerbrowser wählt stattdessen einen Ordner auf diesem Rechner |
| **Seite öffnen** | nach der Anmeldung | Öffnet die Liste im Browser, falls Sie den Tab versehentlich geschlossen haben |
| **Beenden** | immer, unten rechts | Beendet das Programm sauber |

Beim **allerersten Mal** dauert es ein paar Minuten: das Programm richtet sich
im Benutzerprofil ein und lädt die benötigten Bausteine aus dem Internet. Beim
zweiten Start geht es in wenigen Sekunden.

Das Fenster sagt Ihnen auch die Adresse (etwa `http://127.0.0.1:8765/`). Falls
sich der Browser nicht von selbst öffnet, tippen Sie diese Adresse dort ein.

### Beim ersten Start: Domain, Anmeldung, Ordner

1. Das Fenster fragt zuerst nach der **IServ-Adresse der Schule** (etwa
   `iserv-trg-oha.de`, ohne `https://`). **Weiter**. Sie wird gespeichert.
2. Mit IServ-Benutzername und Passwort **anmelden**.
3. Ist noch kein Ordner eingestellt, geht danach von selbst der
   **Ordnerbrowser** auf. Oben stehen **Eigene Dateien** (`Files`) und
   **Gruppen** (`Groups`). Eine Gruppe aufklappen (etwa „Buchausleihe Admins"),
   den Ordner des Dashboards markieren — darunter steht dann „Ordner des
   Dashboards (Schuljahre: …)" — und **Auswählen**. Ist er es noch nicht,
   fragt das Programm „Soll er dafür benutzt werden?"; nach **Ja** liegt die
   Datei `sba-dashboard.json` darin. „Gruppen" selbst lässt sich nicht
   wählen; dort legt nur IServ Ordner an. Mit **Neuer Ordner…** entsteht ein
   Unterordner im markierten Ordner.
4. Zurück im Browser die Seite neu laden (F5).

Die Mappen werden dann direkt über das WebDAV von IServ gelesen und
gespeichert — ein Netzlaufwerk braucht es dafür nicht, auch nicht zu Hause.
Ohne Anmeldung zeigt die Seite deshalb keine Zahlen, sondern „Bitte im
Programmfenster anmelden"; nach 30 Minuten ohne Arbeit am Dashboard verfällt
die Anmeldung. Das Passwort wird nirgends gespeichert.

Ändern lässt sich der Ordner nach der Anmeldung jederzeit über **Ordner
wählen…**; es gilt immer der zuletzt gewählte Ordner. Für einen Ordner auf
einem Netzlaufwerk wie früher steht im Ordnerbrowser rechts oben ein
**Zahnrad ⚙** mit **Ordner auf diesem Rechner wählen…**.

**Wie der Ordner aufgebaut ist.** Im Ordner des Dashboards liegt die Datei
`sba-dashboard.json` und je Schuljahr ein Ordner, der nur die Jahreszahlen
trägt, etwa `2026-2027`. Darin liegen Bestandsliste, Planungsdatei,
Mehrjahresbände und der Unterordner `backups` mit den Sicherungen. Fehlt im
Ordner des laufenden Schuljahrs die Bestandsliste, sagt die Seite das. Die
Datei lässt sich dann über IServ (Dateien) hineinlegen. Excel-Dateien direkt im
Ordner des Dashboards liest das Programm nicht. Es nennt sie nur, damit sie
jemand in den richtigen Jahresordner verschiebt.

In `sba-dashboard.json` stehen die Einstellungen, die auf jedem Rechner gleich
sein sollen: wie viele Sicherungen bleiben (`backups_behalten`), der
Sicherheitsbestand, die Datei- und Blattnamen und die Zuordnungen. Wer daran
etwas ändert, ändert es für alle. Nach spätestens einer Minute gilt der neue
Wert.

**Warum den Ordner und nicht die Datei?** Weil der Dateiname die Jahreszahl
trägt und mit dem Schuljahr wechselt. Im Jahresordner nimmt das Programm die
`.xlsx` mit der höchsten Jahreszahl im Namen, ohne die Planungsdatei und die
Mehrjahresbände. Sperrdateien, die Excel beim Öffnen anlegt (`~$…`), übergeht
es, die Sicherungen im Unterordner `backups` ebenfalls.

Auf der Anmeldeseite steht der **IServ-Server** (etwa `iserv-trg-oha.de`). Mit
**Ändern…** lässt er sich ändern, ohne `https://` davor. Er wird für die
Anmeldung gebraucht und muss normalerweise nie geändert werden. Weil
„Ändern…" nur auf der Anmeldeseite steht, geht das nur, solange niemand
angemeldet ist. Wer den Server wechseln muss, klickt also zuerst auf
**Abmelden**.

Das Programm öffnet die gefundene Datei und prüft, ob sie wirklich die
Bestandsliste ist, bevor es sich den Ordner merkt. Ein falscher Ordner kann den
funktionierenden also nicht verdrängen. Beides bleibt gespeichert und steht beim
nächsten Start wieder da — auch nach einem Update des Programms.

---

## 3. Die Liste lesen

Eine Zeile ist **ein Buch in einem Jahrgang** — oder in mehreren, wenn es ein
Mehrjahresband ist (dann steht in der Spalte Jahrgang zum Beispiel `5-6`).

| Spalte | Bedeutung |
|--------|-----------|
| Fach | Das Fach aus der Kopfzeile der Excel-Datei |
| Jahrgang | Ein Jahrgang, oder eine Spanne bei Mehrjahresbänden |
| Titel, ISBN | Aus IServ. Leer, solange noch kein Abruf gelaufen ist |
| Angemeldet | Wie viele Schüler das Buch ausleihen. Kommt aus IServ |
| Bestand | Wie viele Exemplare die Schule hat. Kommt aus IServ |
| Bestellt | Wie viele bestellt, aber noch nicht da sind. **Änderbar** |
| zu bestellen | Angemeldet minus Bestand minus Bestellt. Wird gerechnet |

Oben gibt es einen Schalter **„nur Zeilen mit Bedarf"**. Er blendet alles aus,
wo nichts fehlt. Für eine Bestellung ist das meist die einzige interessante
Ansicht.

**Titel und ISBN sind leer?** Dann ist auf diesem Rechner noch kein Abruf
gelaufen. Sie stehen nicht in der Excel-Datei, sondern kommen aus IServ.
Einmal abrufen (siehe unten), dann sind sie da.

---

## 4. Eine Zahl ändern

Nur **Bestellt** lässt sich ändern — es ist die einzige Spalte mit einem
Eingabefeld. In das Feld klicken, Zahl eintippen, das Feld verlassen.
Gespeichert wird sofort.

- Erlaubt sind ganze Zahlen ab 0 — oder ein **leeres Feld**.
- **Leer ist nicht dasselbe wie 0.** Leer heißt „nichts bestellt", `0` heißt
  „nachgesehen, es ist nichts offen". Die Excel-Datei unterscheidet das, und
  das Programm auch.
- **Angemeldet**, **Bestand** und **zu bestellen** kann man nicht ändern. Die
  ersten beiden kommen aus IServ und würden beim nächsten Abruf ohnehin
  überschrieben; die dritte ist eine Rechnung.

> **Ihr Eintrag bleibt stehen.** Der Abruf ergänzt „Bestellt" aus dem Blatt
> `bestellt` derselben Excel-Datei — aber nur dort, wo für dieses Buch auch
> wirklich eine Bestellung eingetragen ist. Was Sie von Hand eintippen, löscht
> er nicht mehr. (Bis September 2026 war das anders.)

### Jede Änderung wird gesichert

Vor jedem Speichern legt das Programm eine Kopie der Excel-Datei im Unterordner
`backups` neben der Datei an, benannt mit Datum und Uhrzeit. Es behält die
letzten 30 und löscht ältere. Wenn etwas schiefgeht, ist die Datei von vorhin
also noch da: einfach aus `backups` zurückkopieren.

---

## 5. Zahlen aus IServ holen

**Zuerst anmelden:** im Programmfenster Benutzername und Passwort eintragen —
**Ihre eigenen IServ-Zugangsdaten**, nicht die von jemand anderem — und auf
**Anmelden** klicken. Darunter steht danach, als wer Sie angemeldet sind und
wann die Anmeldung verfällt.

Dann im Browser der blaue Knopf **„Aktuelle Daten aus IServ abrufen"** oben
rechts, und im Dialog auf **Abrufen**. Der Abruf dauert ein paar
Sekunden und zeigt einen Fortschrittsbalken.

> **„Bitte im Programmfenster anmelden"?** Dann ist die Anmeldung noch nicht
> erfolgt oder inzwischen verfallen — sie hält 30 Minuten ab dem letzten Abruf.
> Einfach im Programmfenster erneut anmelden und den Abruf noch einmal starten.
> Das ist Absicht: so liegt Ihr Passwort nicht den ganzen Tag im Speicher.

Wenn Sie zwischendurch sicher sein wollen, dass niemand an Ihrem Rechner einen
Abruf startet: **Abmelden** im Programmfenster. Das Programm läuft weiter, die
Liste bleibt bedienbar. Am Ende steht in der
Zusammenfassung, wie viele Zellen sich geändert haben und was nachbestellt
werden müsste.

**Die Seite lädt danach von selbst neu, und alle Zahlen, die der Abruf geändert
hat, sind zehn Sekunden lang gelb hinterlegt.** So sieht man auf einen Blick,
was neu ist. Danach verschwindet die Markierung von selbst.

Was der Abruf tut: Anmeldezahlen, Bestandszahlen, Titel und ISBN aus IServ holen
und in die Excel-Datei schreiben, außerdem das Blatt „zu Bestellen" neu
aufbauen.

### Wenn der Abruf nicht klappt

| Meldung | Was los ist |
|---------|-------------|
| „Zugangsdaten stimmen nicht" | Benutzername oder Passwort falsch. Erneut versuchen |
| „Konto hat keine Ausleihe-Verwalter-Rolle" | Ihr IServ-Konto darf diese Zahlen nicht sehen. Ansehen und Ändern geht trotzdem — nur der Abruf nicht. Wer die Rolle vergeben kann, ist die IServ-Administration |
| „IServ hat nicht geantwortet" | Netzverbindung weg oder IServ gerade nicht erreichbar. Später erneut versuchen |
| „Die Zuordnung Fach zu Buch ist nicht eindeutig" | In IServ stehen für ein Fach mehrere Bücher, und das Programm kann nicht raten, welches gemeint ist. **Es wurde nichts gespeichert.** Die Liste darunter sagt, welche Fächer betroffen sind — das muss jemand Technisches auflösen |
| „Die Datei ist gerade in Excel geöffnet" | Siehe Abschnitt 8 |

Wichtig beim vorletzten Fall: Das Programm speichert lieber **gar nichts** als
die Hälfte. Eine halb aktualisierte Liste wäre schlimmer als eine veraltete,
weil man ihr nicht ansieht, welche Zahl von wann ist.

Kommt am Ende ein Hinweis, dass **Titel und ISBN nicht zwischengespeichert**
werden konnten: Die Bestandszahlen sind trotzdem gespeichert. Nur die beiden
Anzeigespalten können leer bleiben. Kein Grund, den Abruf zu wiederholen.

---

## 6. Mehrjahresbände: wer was abgeben muss

Oben in der Leiste steht **„Mehrjahresbände"**. Dahinter liegt die Tabelle, die
für jeden Jahrgang und jedes Fach sagt, ob das Buch am Schuljahresende abzugeben
ist — dieselbe, die früher von Hand in
`Mehrjahresbände Schulbuchausleihe.xlsx` gepflegt wurde. Diese Datei gibt es
weiterhin, sie liegt im selben Ordner wie die Bestandsliste und wird vom
Programm geschrieben; wer nur nachsehen will, kann sie also auch einfach in
Excel öffnen.

**„Aus IServ erzeugen"** (Knopf oben rechts) vergleicht dafür die Bücherlisten
des vergangenen Schuljahres mit denen des laufenden und füllt die ganze Tabelle
neu. Das ist der Knopf für **einmal im Jahr** — er überschreibt dabei auch alles,
was Sie von Hand geändert haben, und fragt deshalb vorher nach.

**Einzelne Zellen ändern:** In jeder Zelle steht ein kleines Auswahlfeld. Was
dort steht, ist sofort gespeichert. Was die Zeichen bedeuten, steht unter der
Tabelle in der Legende — `X` heißt abgeben, ein leeres Feld heißt behalten, `---`
heißt „gibt es in diesem Fach nicht", `B` heißt „die Reihe wird ausgemustert,
darf behalten werden". Kommen Buchstaben wie `A` oder `C` vor, betrifft das ein
Fach mit mehreren Büchern; die Legende nennt dann die Titel einzeln.

---

## 7. Bücherlisten: Listen bestätigen, Bücher ein- und ausmustern

Oben in der Leiste steht **„Bücherlisten"** mit den drei Ansichten Verlag, Fach
und Jahrgang. Sie zeigen immer den Stand aus IServ. Was darüber hinaus über ein
Schuljahr hinweg entschieden wird — Freigaben der
Fachkonferenzen, Einführungen, Ausmusterungen, Rücklagen — speichert das
Programm in einer eigenen Exceldatei je Schuljahr, im selben Ordner wie die
Bestandsliste (`Planungsbücherliste 2026-2027.xlsx`). Wer nur nachsehen
will, kann sie in Excel öffnen; das Programm muss dafür nicht laufen.

**Einmal zu Beginn: „Aus IServ aktualisieren"** (Knopf oben). Er holt die
Bücherlisten dieses und des vorigen Schuljahres und legt die Datei an. Später
drückt man ihn wieder, wenn sich in IServ etwas geändert hat. Er überschreibt
dabei **nichts** von dem, was Sie eingetragen haben — nur Titel, Verlage,
Jahrgänge und Preise kommen frisch aus IServ.

### Schritt 1: die Fachkonferenzen (Ansicht „Fach")

Öffnen Sie ein Fach. Hinter dem Namen steht der Stand der Liste: **offen**
(grau), **„N Anträge ausstehend"** (orange) oder **bestätigt** (grün). Rechts
öffnet **„Liste bestätigen"** ein Menü mit Kürzel und Datum (vorbelegt mit
heute) — die Liste wird immer als **Ganzes** freigegeben, nicht Buch für Buch.
Bei einer bestätigten Liste steht dort stattdessen **„Bestätigung
zurückziehen"**.

Solange über eine Einführung zu diesem oder eine Ausmusterung nach dem vorigen
Schuljahr nicht entschieden ist (Ansicht „Anträge"), ist „Liste bestätigen"
grau. Ändert sich danach etwas an der Liste dieses Schuljahrs, verfällt die
Bestätigung — das Buchmenü warnt vorher. Kommt beim Aktualisieren aus IServ ein
Buch dazu, ist die Liste wieder **offen**.

Im Druckmenü wählt **„nicht bestätigte"** genau die Fächer aus, deren Freigabe
noch fehlt oder unvollständig ist.

### Schritt 2: Einführung, Ausmusterung, Rücklage (ebenfalls Ansicht „Fach")

Hinter jedem Buch steht **„Planung…"**. Ein Klick klappt darunter zwei Dinge
auf:

**Links: je Jahrgang eine Zeile.** „Einführung" und „Ausmusterung nach
Schuljahr", jeweils ein Schuljahr in der Schreibweise `2028/2029`, dazu Kürzel
und Datum der Bestätigung für genau diese Zeile. Das ist bewusst je Jahrgang
einzeln: Wird ein Mehrjahresband gestaffelt eingeführt — erst Jg. 7, ein Jahr
später Jg. 8 —, tragen Sie beides getrennt ein. Gezeigt werden nur die Zeilen
**dieses Fachs**; gehört das Buch auch zu einem anderen, hat jenes seine
eigenen. In der letzten Zeile lässt sich ein **weiterer Jahrgang** eintragen,
auch einer, der das Buch heute noch gar nicht hat. Gespeichert wird, sobald Sie
ein Feld verlassen.

**„Leihbar" steht je Zeile**, als Häkchen hinter dem Jahrgang: ein Buch kann
in einem Jahrgang Leihbuch und im nächsten Kaufbuch sein. Wird das Häkchen
eines Jahrgangs umgestellt, der schon vor diesem Schuljahr geführt wurde,
bleibt die alte Zeile stehen, wird aber nach dem Vorjahr ausgemustert (ihr
Häkchen ist dann grau), und darunter erscheint eine neue Zeile ab diesem
Schuljahr mit dem neuen Wert. Ein Klick auf das Häkchen der neuen Zeile nimmt
das wieder zurück. Beides steht danach als Antrag unter „Änderungen".

**Rechts: die Rücklage.** Wie viele Exemplare die Fachschaft behalten möchte,
statt sie wegzuwerfen, dazu ein Stand (gewünscht / zugesagt / zurückgelegt) und
eine Bemerkung. Dann **„Rücklage speichern"**.

**Oben im Menü: die Buchreihe.** ISBN, Titel, Verlag, Neupreis und Leihgebühr,
aufgebaut wie der Dialog „Buchreihe bearbeiten" in IServ. Die ISBN ist grau
hinterlegt und lässt sich nicht ändern. Stimmt bei den übrigen Feldern etwas
nicht, korrigieren Sie es hier. Die Korrektur gilt in allen Bücherlisten und
PDFs des Programms; **in IServ ändert sich nichts**, dort müsste der Fehler
gesondert behoben werden. Beim Verlag schlägt das Feld nach dem ersten
Buchstaben die bekannten Verlage vor; ein neuer lässt sich einfach eintippen.
Weicht IServ ab, steht unter dem Feld klein, was IServ dazu sagt. Das rechnet
das Programm bei jedem Öffnen der Seite neu. Wer den IServ-Wert wieder
einträgt, gleicht die Angabe an IServ an. Ein geleerter Preis bleibt leer.

### Schritt 3: Änderungen genehmigen (Menü „Bücherlisten" → „Änderungen")

Hier stehen alle Bücher, die ab diesem Schuljahr oder später **eingeführt**
werden, und alle, die nach dem letzten Schuljahr oder später **ausgemustert**
werden. Links steht, was geht, rechts, was kommt. Auf gleicher Höhe steht,
was im selben Fach und Jahrgang zusammen wechselt: eine Ausmusterung „bis
2026/27“ neben einer Einführung „ab 2027/28“. Eine leere Seite heißt „kein
Vorgänger“ oder „kein Nachfolger“.

Jede **Jahrgangszeile** ist ein Antrag. Ein Buch für mehrere Jahrgänge hat
seinen Titel nur an der obersten Stelle; darunter stehen nur noch seine
Jahrgangszeilen. Stehen sie direkt untereinander, hängt der farbige Kasten
zusammen. Steht dazwischen ein anderes Buch, ist der Kasten in dieser Spalte
eingerückt, damit man das Buch wiederfindet; die Maus darauf hebt es an allen
Stellen gelb hervor.

**Sortierung:** nach Fach, dann nach Jahrgang und dem Jahr des Wechsels. In
der Mitte zwischen den Spalten steht fett, wonach zuerst sortiert wird, und
grau das andere. Ein Klick auf „Jg.“ oder „Jahr“ im Kopf stellt das um; ein
zweiter Klick dreht die Richtung. Innerhalb eines Jahrgangs kommen zuerst
Bücher, die aus dem Jahrgang darüber weiterlaufen, dann Bücher nur für diesen
Jahrgang, dann Bücher, die im nächsten Jahrgang weiterlaufen; danach
Leihbücher vor Kaufbüchern und nach Titel. Gehört ein Buch zu zwei Fächern,
steht es unter beiden.

1. Tragen Sie oben Ihr **Kürzel** ein. Das Datum steht schon auf heute. Das
   Kürzel merkt sich der Browser für das nächste Mal.
2. Klicken Sie auf eine **Jahrgangszeile**. Es öffnet sich ein Menü mit
   Verlag, ISBN, Schuljahr, Neupreis und Begründung.
3. Klicken Sie dort auf **„Genehmigen"** oder **„Ablehnen"**. Jeder Antrag
   wird für sich entschieden; die Entscheidung steht danach mit Kürzel und
   Datum im Menü und als Etikett in der Tabelle. **„Zurücksetzen"** macht sie
   wieder offen. Unter „Ersetzt durch“ bzw. „Ersetzt“ kommen Sie mit einem
   Klick zum Menü des anderen Buchs.
4. Die **Begründung** gilt für Einführung und Ausmusterung desselben Buchs in
   diesem Jahrgang. Sie wird bei jedem Klick mitgespeichert; „Begründung
   speichern“ speichert nur sie. Ein „¶“ in der Tabelle zeigt, dass eine
   Begründung eingetragen ist.

Mit den Knöpfen über der Tabelle zeigen Sie nur offene, genehmigte oder
abgelehnte Anträge an, nur Einführungen oder nur Ausmusterungen, nur
Ersetzungen oder nur Bücher ohne Partner. Was nicht passt, wird blass.

Wird später das Schuljahr einer Einführung oder Ausmusterung geändert, ist
der Antrag wieder offen, denn über das neue Schuljahr hat noch niemand
entschieden. „Abgelehnt" ändert an der Planung selbst nichts. Das Buch bleibt
eingetragen, bis jemand es im Planungsmenü ändert.

### Was in der Datei steht

Vier Blätter:

* **Buchreihen** — jeder Titel einmal, mit Fach, Jahrgang und Preisen. Drin sind alle Bücher des laufenden Schuljahres und aus dem
  Vorjahr die leihbaren; nur die liegen noch im Bestand der Schule. Titel,
  Verlag und Preise gelten, wie sie hier stehen. Was IServ anders
  führt, zeigt das Programm auf den Bücherlisten-Seiten, nicht in der Datei.
* **Fächer & Jahrgang** — eine Zeile je Buch, Fach und Jahrgang, mit „leihbar“ (ja/nein),
  Einführung, Ausmusterung, der Entscheidung über beide (Spalten „Antrag …",
  mit Kürzel und Datum), einer Begründung und der Bestätigung der
  Fachkonferenzleitung. Den
  Titel schlagen Sie auf „Buchreihen" nach; hier steht nur die ISBN.
* **Rücklage** — eine Zeile je Buch und Fach, mit Anzahl und Stand.
* **Info** — Schuljahr, Vorjahr, Stand und die Legende aller Status.

Wenn Sie direkt in Excel arbeiten wollen: Es werden nur die **hell
hinterlegten** Spalten gelesen. Alles andere schreibt das Programm bei jedem
„Aus IServ aktualisieren" neu; Änderungen daran gehen verloren.

---

## 8. „Die Datei ist gerade in Excel geöffnet"

Der häufigste Fehler im Alltag — und meist der eigene zweite Bildschirm.

**Lösung:** Die Bestandsliste in Excel schließen und es erneut versuchen. Steht
in der Meldung ein Name, hat diese Person die Datei offen; dann hilft nur ein
kurzer Anruf.

Zwei Dinge, die dabei zu wissen sind:

- Das Programm **kann** die Datei lesen, während sie in Excel offen ist. Nur
  Schreiben geht nicht.
- Manchmal liegt neben der Datei eine Datei mit `~$` am Anfang, obwohl niemand
  sie offen hat — Excel ist dann irgendwann abgestürzt und hat sie
  liegengelassen. Sie allein blockiert nichts; wenn das Speichern trotzdem
  klappt, ist alles in Ordnung. Man kann sie gefahrlos löschen, wenn sicher ist,
  dass niemand die Datei offen hat.

---

## 9. Beenden

Knopf **„Beenden"** im Programmfenster. Die Seite selbst hat keinen eigenen Beenden-Knopf.

Der Knopf im Programmfenster ist der Weg, der immer funktioniert: Er ist auch
dann noch da, wenn Sie den Browser-Tab schon zugemacht haben. Und wenn Sie das
Programmfenster einfach zuklappen, fragt es nach und beendet dann ebenfalls
alles. Es geht dabei nichts verloren, weil jede Änderung sofort gespeichert wird.

---

## 10. Wenn gar nichts geht

Der Reihe nach:

1. **Ist der Ordner erreichbar?** Liegen die Mappen im IServ, im Browser bei
   IServ anmelden und den Ordner `Buchausleihe Admins` öffnen; liegen sie auf
   dem Netzlaufwerk, dasselbe im Explorer. Geht das nicht, geht auch das
   Programm nicht — das ist kein Fehler des Programms.
2. **Alle Fenster des Programms schließen und neu starten.** Das löst
   erstaunlich viel, besonders nach einem Verbindungsabbruch.
3. **Ist ein schwarzes Fenster mit einer Meldung aufgegangen?** Das passiert
   nur, wenn das Programm nicht normal starten kann. Steht dort eine Meldung im
   Klartext, ist sie für Sie geschrieben und meist die Antwort. Derselbe Text
   steht danach in `%LOCALAPPDATA%\sba-dashboard\start.log`.
4. **`tools/diagnose.py` laufen lassen.** Das Werkzeug prüft die üblichen
   Ursachen der Reihe nach und schreibt einen Bericht, den man weitergeben kann.
   Wie: siehe [`schul-laptop-test.md`](schul-laptop-test.md).
5. **Bericht weitergeben** an die Person, die das Programm an der Schule
   betreut (siehe [`uebergabe.md`](uebergabe.md)). Am hilfreichsten sind
   der Bericht aus Schritt 4 und der Text aus dem schwarzen Fenster (oder die
   Datei `start.log` aus Schritt 3).

Was Sie **nicht** tun müssen: nichts neu installieren, nichts in der
Excel-Datei reparieren, nichts löschen. Die Excel-Datei ist durch die Backups
und durch die Art, wie gespeichert wird, gegen Abstürze geschützt — ein Abbruch
mitten im Speichern lässt die alte Fassung unberührt.

---

## 11. Für den Fall, dass jemand Technisches übernimmt

- Der Quellcode liegt auf GitHub: `niklas-mlrr/sba-dashboard`, dazu die
  Bibliothek `niklas-mlrr/ausleihe-api` (der IServ-Client). Das Excel-Tooling
  war bis zum 2026-09-18 ein drittes Repo, `niklas-mlrr/sba-bestand`, und liegt
  jetzt hier in `bestand/` und `buecherlisten/` — siehe
  [`bibliothek.md`](bibliothek.md).
- Zuerst lesen: [`uebergabe.md`](uebergabe.md) (Repo, Updates, Zugänge,
  Schuljahreswechsel) und [`fachlich.md`](fachlich.md) (Begriffe). Wer mit
  einem Coding-Agenten arbeitet, lässt ihn mit [`../AGENTS.md`](../AGENTS.md)
  beginnen.
- Warum es so gebaut ist: [`architektur.md`](architektur.md).
- Wie es auf den Laptop kommt und wie man das zurückdreht:
  [`verteilung.md`](verteilung.md).
- Was noch offen ist: [`roadmap.md`](roadmap.md).
- Alle Tests laufen ohne Netz und ohne die echte Excel-Datei:
  `uv sync --all-groups && uv run pytest`. Die Skripte in
  `app/static/` prüft ESLint: `npm ci && npm run lint` (nur für die
  Entwicklung; das Programm selbst braucht kein node).
