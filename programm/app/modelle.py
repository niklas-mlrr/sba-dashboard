"""Anfragekörper der schreibenden Routen - als Pydantic-Modelle.

Pydantic hat einen Haken, der hier gelöst werden muss: FastAPIs
Vorgabeantwort auf einen ungültigen Körper ist ein **englisches,
schemaförmiges 422**::

    {"detail": [{"type": "missing", "loc": ["body", "key"], ...}]}

Die Oberfläche zeigt aber ``koerper.fehler`` **wörtlich** einer Lehrkraft an
(``app/static/app.js``). Ein solcher Text wäre dort schlimmer als gar keiner.

Gelöst ist das nicht durch Verzicht auf Pydantic, sondern durch **einen**
Handler für ``RequestValidationError`` (``app/fehler.py``), der die Fehlerliste
auf genau einen deutschen Satz abbildet - die Zuordnung Feld → Satz steht
unten in :data:`MELDUNGEN`, direkt neben den Feldern, die sie beschreibt.
Der Statuscode bleibt dabei **400**, nicht FastAPIs 422: er war es vorher
schon, die Tests halten ihn fest, und für die Oberfläche ist "ich habe Unsinn
geschickt" ohnehin ein Fall, kein zwei.

Was hier bewusst **nicht** geprüft wird: ob ``wert`` eine schreibbare Zahl ist.
Diese Regel ("ganze Zahl ab 0 oder leer, und leer heißt ``None``, nicht ``0``")
gehört zur Mappe, nicht zum HTTP-Körper, und steht mit ihrer Begründung in
``app.excel.pruefe_wert``. Sie dort *und* hier zu formulieren hieße, sie an
zwei Stellen auseinanderdriften zu lassen; ``wert: object`` reicht das
JSON unverändert durch.

Unbekannte Schlüssel im Körper sind kein Fehler (Pydantic-Vorgabe ``extra=
"ignore"``) - dieselbe Entscheidung wie bei der Konfiguration (``app/settings.py``,
"Unbekannte Schlüssel"): eine neuere Oberfläche darf ein Feld mitschicken, das
eine ältere Fassung des Servers noch nicht liest, ohne dass die Anfrage
scheitert.
"""
from __future__ import annotations

from datetime import date
from typing import Annotated, Any, Literal

from pydantic import BaseModel, StringConstraints

from .excel import erlaubte_spalten_satz

# Leerraum wird abgeschnitten, *dann* wird die Mindestlänge geprüft - ein Feld
# aus lauter Leerzeichen gilt damit als leer, wie in der handgeschriebenen
# Fassung (``not pfad_text.strip()``).
NichtLeer = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class EinstellungenAnfrage(BaseModel):
    """``POST /api/einstellungen`` - Domain und Ablage aus dem Programmfenster.

    Jeder Wert einzeln: beim ersten Start kommt zuerst nur die Domain, nach
    der Anmeldung der Ordner. ``ordner`` ist ein Ordner auf diesem Rechner,
    ``webdav_ordner`` einer im IServ (``Files/…`` oder ``Groups/<Gruppe>/…``);
    beide zugleich geht nicht. Eingestellt wird der **Hauptordner** des
    Dashboards (``app/settings.py``). Trägt er noch keine Kennungsdatei,
    antwortet der Server mit einer Frage (409, ``frage``); ``kennzeichnen``
    ist die Antwort „Ja“ darauf.
    """

    server: NichtLeer | None = None
    ordner: NichtLeer | None = None
    webdav_ordner: NichtLeer | None = None
    kennzeichnen: bool = False


class OrdnerAnlegenAnfrage(BaseModel):
    """``POST /api/webdav/ordner`` - ein neuer Ordner ``name`` in ``pfad``."""

    pfad: NichtLeer
    name: NichtLeer


class ZellAnfrage(BaseModel):
    """``POST /api/cell`` - eine Zahl, mit dem zuletzt gesehenen Versionsstand."""

    key: NichtLeer
    spalte: str
    # Ohne Vorgabewert wäre ein fehlendes ``wert`` ein Fehler; es bedeutet aber
    # "Feld geleert" und ist der reguläre Weg, eine Zelle zu löschen.
    wert: object = None
    # Pflichtfeld: ohne den beim Laden gesehenen Stand darf nicht geschrieben
    # werden (optimistisches Sperren, siehe docs/architektur.md). ``float``
    # akzeptiert auch die Ganzzahl, die JSON aus einer runden mtime macht.
    mtime: float


class MarkenAnfrage(BaseModel):
    """``POST /api/mehrjahresbaende/marke`` - eine Zelle der Übersicht.

    Angesprochen wird die Zelle über ihre Beschriftung (Jahrgang und Fach), nie
    über einen Zellbezug - aus demselben Grund wie bei ``ZellAnfrage``: eine in
    Excel verschobene Zeile darf keine falsche Zelle treffen.

    ``marke`` darf leer sein: das ist die Marke „darf behalten werden", die in
    der Datei als leere Zelle steht. Welche Buchstaben sonst erlaubt sind, hängt
    an der Legende **dieser** Datei und wird deshalb erst beim Schreiben geprüft
    (``app.mehrjahresbaende.schreibe_marke``).
    """

    jahrgang: int
    fach: NichtLeer
    marke: str = ""
    mtime: float


class ErzeugenAnfrage(BaseModel):
    """``POST /api/mehrjahresbaende/erzeugen`` - beide Schuljahre, beide freiwillig.

    Ohne Angabe gilt das laufende Schuljahr aus IServ und das daraus
    abgeleitete Vorjahr. Übersteuern lässt sich beides, weil der Wechsel
    manchmal vor und manchmal nach dem Schuljahresbeginn erledigt wird.
    """

    schuljahr: str | None = None
    vorjahr: str | None = None


class AbgleichAnfrage(BaseModel):
    """``POST /api/buchplanung/abgleich`` - beide Schuljahre, beide freiwillig.

    Ohne Angabe gilt das ausgewählte Schuljahr (Reiter „Schuljahr“, seit
    2026-12-04; vorher das laufende aus IServ) und das daraus abgeleitete
    Vorjahr.
    """

    schuljahr: str | None = None
    vorjahr: str | None = None


class SchuljahrAnfrage(BaseModel):
    """``POST /api/schuljahr`` - das Schuljahr, das die Bücherlisten zeigen."""

    kennung: NichtLeer


class AnlegenAnfrage(BaseModel):
    """``POST /api/buchplanung/anlegen`` - eine neue Planungsdatei (Vorgabe vom 2026-12-04).

    ``weg`` ist ``kopie``, ``iserv`` oder ``iserv_vorjahr``. Die Kopie
    bekommt beim ersten Mal Fächer und Wahlregeln des Vorjahrs zum
    Bestätigen. Bei den beiden Wegen aus IServ kommt beim ersten Mal ein
    ``token`` zurück, dazu die Frage nach Fach und Jahrgang, wenn ein Buch
    sie braucht; die nächste Anfrage bringt ``token`` und ``auswahl`` (ISBN ->
    [[Fach, Jahrgang], ...]) und bekommt Fächer und Wahlregeln zum
    Ausfüllen. Auf jedem Weg schreibt erst die Anfrage, die ``faecher`` und
    ``regeln`` bringt, dazu ``jahrgaenge``: die Spalten, wie das Menü sie zeigt.
    """

    schuljahr: NichtLeer
    weg: Literal["kopie", "iserv", "iserv_vorjahr"]
    abgelehnte_mitnehmen: bool = False
    token: str | None = None
    auswahl: dict[str, list[tuple[str, int]]] | None = None
    faecher: list[FachangabeEingabe] | None = None
    regeln: list[WahlregelEingabe] = []
    jahrgaenge: list[int] | None = None


class _BuchplanungAnfrage(BaseModel):
    """Was jede Eintragung in die Buchplanung mitbringt.

    ``schuljahr`` steht hier, weil es je Schuljahr **eine eigene Datei** gibt -
    es sagt nicht, was eingetragen wird, sondern wohin. ``mtime`` ist wie
    überall der beim Laden gesehene Stand: ohne ihn wird nicht geschrieben -
    außer eine Anfrage bringt stattdessen ``vorher`` mit, den Stand des einen
    Eintrags, den sie ändert (``app/buchplanung.py::Eintrag``).
    """

    schuljahr: NichtLeer
    mtime: float | None = None


class FachbestaetigungAnfrage(_BuchplanungAnfrage):
    """``POST /api/buchplanung/fach`` - die Freigabe durch die Fachkonferenzleitung.

    Bestätigt wird je Zeile (Buch, Fach, Jahrgang); diese Anfrage setzt Kürzel
    und Datum in alle Zeilen des Fachs. ``kuerzel`` darf leer sein: das nimmt
    die Bestätigung des ganzen Fachs zurück.
    """

    fach: NichtLeer
    kuerzel: str = ""
    datum: date | None = None
    # Der Stand der Bestätigung, den das Kopfmenü gesehen hat.
    vorher: dict[str, Any] | None = None


class PlanungsAnfrage(_BuchplanungAnfrage):
    """``POST /api/buchplanung/planung`` - eine Zeile (Buch, Fach, Jahrgang).

    Der Jahrgang muss kein heutiges Vorkommen des Buchs sein: „wird ab 2028/29
    auch in Jahrgang 9 eingeführt" ist der Fall, für den es diese Zeile gibt.
    Sind alle Felder leer, verschwindet die Zeile wieder.
    """

    isbn: NichtLeer
    fach: NichtLeer
    jahrgang: int
    eingefuehrt_ab: str = ""
    ausgemustert_nach: str = ""
    kuerzel: str = ""
    datum: date | None = None
    bemerkung_einfuehrung: str = ""
    bemerkung_ausmusterung: str = ""
    leihbar: bool | None = None


class JahrgangEingabe(BaseModel):
    """Eine Zeile der Planungstabelle im Menü eines Buchs.

    Ohne Kürzel und Datum: bestätigt wird die Liste als Ganzes, oben auf der
    Fach-Seite (``POST /api/buchplanung/fach``). Was mit einer schon
    bestätigten Zeile geschieht, wenn sie sich ändert, entscheidet
    ``buecherlisten/planung/abgleich.py::setze_buchplanung`` - nicht der Körper
    der Anfrage.

    ``leihbar`` gilt je Zeile; ``None`` lässt es, wie es ist. ``bisher_ab`` ist
    die Einführung, mit der die Zeile im Menü stand, ``neu`` heißt: die Zeile
    gab es noch nicht. Ein Jahrgang kann mehrere Zeilen haben, erst damit ist
    die gemeinte klar.
    """

    jahrgang: int
    eingefuehrt_ab: str = ""
    ausgemustert_nach: str = ""
    bemerkung_einfuehrung: str = ""
    bemerkung_ausmusterung: str = ""
    leihbar: bool | None = None
    bisher_ab: str | None = None
    neu: bool = False


class RuecklageEingabe(BaseModel):
    """Der Rücklage-Block desselben Menüs - ohne Stand.

    Welchen Stand eine Rücklage hat (``gewünscht``/``zugesagt``/
    ``zurückgelegt``), setzt nicht die Fachschaft im Menü, sondern wer die
    Bücher zurücklegt; ein schon eingetragener Stand bleibt beim Speichern
    stehen (``buecherlisten/planung/abgleich.py::setze_buchplanung``).
    """

    anzahl: int | None = None
    bemerkung: str = ""


class BuchreiheEingabe(BaseModel):
    """Der Block „Buchreihe“ des Menüs - die Felder, wie IServ sie nennt.

    Korrigiert wird nur in der Datei, nicht in IServ. Ein leerer Preis heißt:
    gilt wie in IServ.
    """

    titel: str = ""
    verlag: str = ""
    neupreis: float | None = None
    leihgebuehr: float | None = None
    bemerkung: str | None = None
    # Die ISBN aus dem Menü: nachgetragen („ISBN folgt“) oder korrigiert.
    isbn: str | None = None


class BuchplanungsAnfrage(_BuchplanungAnfrage):
    """``POST /api/buchplanung/buch`` - das ganze Menü eines Buchs in einem Fach.

    ``zeilen`` ist der **vollständige** Stand dieses (Buch, Fach): ein Jahrgang,
    der nicht mehr darin steht, wurde im Menü gelöscht und verschwindet aus der
    Datei. Eine Liste von Änderungen wäre hier falsch - das Menü zeigt den
    ganzen Stand, also schickt es ihn auch ganz zurück.

    ``buchreihe`` ist der Stand des Blocks „Buchreihe“. Was davon als
    Korrektur gilt, entscheidet der Server gegen die IServ-Werte, die die
    Datei zu jedem Buch kennt.

    ``vorher`` ist der Eintrag, wie das Menü ihn beim Öffnen gesehen hat; ist
    er inzwischen ein anderer, antwortet der Server mit 409 und dem neuen.
    Ohne ``verfall_ok`` wird nicht gespeichert, was die Bestätigung des Fachs
    kosten würde - die Antwort nennt dann nur die Gründe (``warnung``).
    """

    isbn: NichtLeer
    fach: NichtLeer
    zeilen: list[JahrgangEingabe] = []
    ruecklage: RuecklageEingabe | None = None
    buchreihe: BuchreiheEingabe | None = None
    vorher: dict[str, Any] | None = None
    verfall_ok: bool = False


class VerfuegbarkeitEingabe(BaseModel):
    """Der Block „Verfügbarkeit“ im Buchmenü der Verlags-Ansicht.

    ``ab``: das Schuljahr, zu dem die Buchreihe erscheint; ``nach``: das
    Schuljahr, nach dem es sie nicht mehr gibt. Leer heißt: nichts bekannt.
    """

    ab: str = ""
    nach: str = ""


class VerlagsmenueAnfrage(_BuchplanungAnfrage):
    """``POST /api/buchplanung/buchreihe`` - das Buchmenü der Verlags-Ansicht.

    Die Buchreihe wie im Fach-Menü und dazu ihre Verfügbarkeit, die für jede
    Zeile des Buchs in jedem Fach gilt. Signiert wird mit der IServ-Anmeldung,
    sobald sich die Verfügbarkeit ändert. ``vorher`` ist der Stand von
    Buchreihe und Verfügbarkeit beim Öffnen; ist er inzwischen ein anderer,
    antwortet der Server mit 409.
    """

    isbn: NichtLeer
    buchreihe: BuchreiheEingabe
    verfuegbarkeit: VerfuegbarkeitEingabe = VerfuegbarkeitEingabe()
    vorher: dict[str, Any] | None = None


class BuchHinzufuegenAnfrage(_BuchplanungAnfrage):
    """``POST /api/buchplanung/buch/neu`` - ein Buch in die Liste eines Fachs aufnehmen.

    Anders als im Bearbeiten-Menü ist die ISBN hier eine Eingabe: sie wählt ein
    Buch aus einem anderen Fach oder legt ein neues an. Die Prüfung, ob sie
    eine ISBN ist, steht im Kern (``fuege_buch_hinzu``) - hier nur, dass sie da ist.

    Ohne ``mtime`` wird geschrieben, auch wenn sich die Datei inzwischen
    geändert hat: das Menü ändert keinen bestehenden Eintrag. ``verfall_ok``
    wie bei ``BuchplanungsAnfrage``. Eine leere ``isbn`` legt das Buch unter
    einem Platzhalter an („ISBN folgt“).
    """

    isbn: str = ""
    fach: NichtLeer
    zeilen: list[JahrgangEingabe] = []
    buchreihe: BuchreiheEingabe
    verfall_ok: bool = False


class FachangabeEingabe(BaseModel):
    """Eine Zeile auf ``Fächer``: ``status`` Jahrgang → Status, leer für nicht unterrichtet.

    ``bisher`` ist in „Fächer bearbeiten“ der Name, unter dem das Fach beim
    Öffnen dastand (leer bei einer neuen Zeile). Weicht ``fach`` davon ab, ist
    das Fach umbenannt - das geht nur bei einem Fach ohne Bücher.
    """

    fach: str = ""
    bisher: str = ""
    kuerzel: str = ""
    aufgabenfeld: str = ""
    fkl_kuerzel: str = ""
    status: dict[int, str] = {}
    bemerkung: str = ""


class WahlregelEingabe(BaseModel):
    """Eine Zeile auf ``Wahlregeln``; Jahrgänge und Optionen als Text, wie eingetragen."""

    name: str = ""
    jahrgaenge: str = ""
    optionen: str = ""
    mindestens: int | None = None
    hoechstens: int | None = None
    bemerkung: str = ""


class FaecherAnfrage(_BuchplanungAnfrage):
    """``POST /api/buchplanung/faecher`` - „Fächer bearbeiten“: alle Fächer und Regeln.

    ``vorhandene`` sind die Fächer aus IServ, die die Übersicht zeigt: ein
    neues Fach darf keines davon anders geschrieben sein, und keines davon
    lässt sich umbenennen oder löschen. ``jahrgaenge`` sind
    die Spalten, wie das Menü sie zeigt - bearbeitet, gelöscht, hinzugefügt;
    ohne bleiben sie, wie sie sind. ``pflicht`` sind Fächer, die danach
    Kürzel und Kürzel der Fachkonferenzleitung haben müssen: vor dem Drucken
    die, denen es fehlt.
    """

    faecher: list[FachangabeEingabe] = []
    regeln: list[WahlregelEingabe] = []
    vorhandene: list[str] = []
    jahrgaenge: list[int] | None = None
    pflicht: list[str] = []


class FachangabeAnfrage(_BuchplanungAnfrage):
    """``POST /api/buchplanung/fach/angaben`` - „Fach bearbeiten“: ein Fach und seine Regeln.

    Kürzel und Kürzel der Fachkonferenzleitung sind hier Pflicht.
    ``vorhandene`` sind die Fächer aus IServ: eines davon darf in der Datei
    noch fehlen und kommt so auf ``Fächer``.
    """

    fach: NichtLeer
    angabe: FachangabeEingabe
    regeln: list[WahlregelEingabe] = []
    vorhandene: list[str] = []


class RuecklageAnfrage(_BuchplanungAnfrage):
    """``POST /api/buchplanung/ruecklage`` - der Wunsch einer Fachschaft."""

    isbn: NichtLeer
    fach: NichtLeer
    anzahl: int | None = None
    status: str = ""
    kuerzel: str = ""
    datum: date | None = None
    bemerkung: str = ""


class AntragAnfrage(_BuchplanungAnfrage):
    """``POST /api/buchplanung/antrag`` - eine Zeile der Änderungsliste entscheiden.

    ``art`` ist ``einfuehrung`` oder ``ausmusterung``. ``ergebnis`` ist
    ``genehmigt``, ``abgelehnt`` oder leer (zurück auf offen); ``None`` lässt
    die Entscheidung stehen und speichert nur die ``begruendung`` - die des
    Antrags ``art``, jeder hat seine eigene (seit 2026-11-06). Die Werte
    prüft der Kern (``entscheide_antrag``), nicht dieses Modell.

    Kürzel und Datum fehlen mit Absicht: entschieden wird mit dem Namen der
    IServ-Anmeldung und dem heutigen Tag (``api_antrag``).
    """

    isbn: NichtLeer
    fach: NichtLeer
    jahrgang: int
    art: NichtLeer
    ergebnis: str | None = None
    begruendung: str | None = None
    # Die Einführung der Zeile - nötig, wenn der Jahrgang mehrere Zeilen hat.
    eingefuehrt_ab: str | None = None


class AnmeldeAnfrage(BaseModel):
    """``POST /api/anmeldung`` - die Zugangsdaten, die das Programmfenster sendet.

    Angemeldet wird einmal im Fenster (``app/sitzung.py``); ``/api/refresh``
    nimmt deshalb keinen Körper.

    ``passwort`` wird **nicht** beschnitten: ein Leerzeichen am Rand kann Teil
    des Passworts sein. Nur die Mindestlänge gilt, wie in der handgeschriebenen
    Fassung (``not passwort``).
    """

    benutzer: NichtLeer
    passwort: Annotated[str, StringConstraints(min_length=1)]


# Feldname → der eine Satz, den die Lehrkraft zu sehen bekommt. Die Schlüssel
# sind über alle Modelle hinweg eindeutig; wo sich das einmal ändert, muss
# hier auf (Modell, Feld) umgestellt werden - bis dahin wäre das eine Ebene
# Umweg ohne Nutzen.
MELDUNGEN: dict[str, str] = {
    "server": "Bitte die Adresse des IServ-Servers eingeben, etwa 'meine-schule.de'.",
    "ordner": "Bitte den Ordner angeben, in dem die Excel-Datei liegt.",
    "webdav_ordner": "Bitte einen Ordner im IServ wählen.",
    "pfad": "Es fehlt der Ordner, in dem der neue Ordner entstehen soll.",
    "name": "Bitte einen Namen für den neuen Ordner eingeben.",
    "key": "Es fehlt der Schlüssel der Zeile.",
    "spalte": erlaubte_spalten_satz(),
    "mtime": "Es fehlt eine gültige Änderungszeit der geladenen Datei.",
    "jahrgang": "Es fehlt der Jahrgang der Zeile.",
    "art": "Es fehlt, ob über die Einführung oder die Ausmusterung entschieden wird.",
    "fach": "Es fehlt das Fach der Spalte.",
    "isbn": "Es fehlt die ISBN des Buchs.",
    "verlag": "Es fehlt der Verlag.",
    "kuerzel": "Bitte das Kürzel eintragen, mit dem bestätigt wird.",
    "schuljahr": "Es fehlt das Schuljahr, zu dem die Datei gehört.",
    "weg": "Bitte wählen, wie die Planungsdatei angelegt wird.",
    "kennung": "Es fehlt das Schuljahr, das gewählt wird.",
    "auswahl": "Die Zuordnung von Fach und Jahrgang ist nicht lesbar.",
    "benutzer": "Bitte IServ-Benutzername und Passwort eingeben.",
    "passwort": "Bitte IServ-Benutzername und Passwort eingeben.",
}

# Wenn der Körper als Ganzes unbrauchbar ist (kein JSON, ein Array statt eines
# Objekts), zeigt ``loc`` auf ``("body",)`` und nicht auf ein Feld.
KOERPER_UNBRAUCHBAR = "Die Anfrage enthielt keine lesbaren Daten."
