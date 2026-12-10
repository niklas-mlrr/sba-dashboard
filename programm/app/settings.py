"""Einstellungen - deutsche Schlüssel, weil die Lehrkraft sie bearbeitet.

Der Excel-Pfad ist bewusst eine **Liste von Kandidaten**: dieselbe Datei heißt auf
dem einen Rechner ``N:\\Buchausleihe Admins\\...`` und auf dem anderen
``\\\\iserv...\\Gruppen\\Buchausleihe Admins\\...``. Der erste existierende Pfad
gewinnt; existiert keiner, zeigt die Startseite alle geprüften Pfade an, statt mit
einer Ausnahme abzubrechen.

## Ordner schlägt Kandidatenliste

Seit es ein Programmfenster gibt (``app/fenster.py``), stellt die Lehrkraft dort
den **Ordner** ein, in dem die Mappe liegt, und nicht mehr den vollen Dateipfad:
der Dateiname trägt die Jahreszahl (``... 2026.xlsx``) und wechselt mit dem
Schuljahr, der Ordner bleibt. Ist ``excel_ordner`` gesetzt, gilt er allein
(seit 2026-12-09 als Hauptordner, siehe unten) und ``excel_pfad_kandidaten``
nicht mehr; die Fundregel für die Mappe steht bei :func:`mappe_im_ordner`.

Seit 2026-12-08 kann der Ordner auch im WebDAV von IServ liegen
(``webdav_ordner``, z. B. ``Groups/Buchausleihe Admins``). Er schlägt dann
beides, und auf der Platte wird nicht gesucht. In beiden Fällen sucht
``app/ablage.py`` die Mappe mit derselben Regel (:func:`waehle_mappe`). ``excel_ordner``
und ``webdav_ordner`` schließen sich aus (:func:`speichere_benutzerwerte`).

## Der Hauptordner: Kennungsdatei und Jahresordner (2026-12-09)

Ein eingestellter Ordner (``excel_ordner`` oder ``webdav_ordner``) ist der
**Hauptordner** des Dashboards. Als solcher erkennt ihn das Programm an der
Datei :data:`KENNUNGSDATEI` darin; je Schuljahr liegt darunter ein Ordner,
der nur die Jahreszahlen trägt (``2026-2027``, :func:`jahresordner_name`), und
darin Bestandsmappe, Planungsdatei, Mehrjahresbände und ``backups/``. Wo
genau die Dateien liegen, löst ``app/ablage.py`` auf; hier stehen nur Namen
und Regeln, ohne Dateizugriff.

Die Kennungsdatei trägt außerdem die Werte, die auf jedem Rechner gleich
gelten sollen (:data:`GEMEINSAME_SCHLUESSEL`): sie gewinnen gegen die
Konfiguration des Rechners (:meth:`Einstellungen.mit_kennung`). Domain,
Ordner und Port bleiben am Rechner.

Ohne Ordner (nur ``excel_pfad_kandidaten``, etwa im Arbeitskopie-Modus) gilt
das alte Bild: eine Mappe, und Planung und Mehrjahresbände liegen daneben.

Die ``iserv_domain`` darf fehlen: das ist der erste Start, und das
Programmfenster fragt zuerst danach. Der ausgelieferte Standard nennt keine.

``excel_pfad_kandidaten`` bleibt daneben bestehen und bleibt Pflicht: es ist der
ausgelieferte Standard für einen Rechner, auf dem noch niemand etwas eingestellt
hat, und im Arbeitskopie-Modus (``--config``, siehe ``START.sh``) der einzige
Weg, auf eine einzelne Datei zu zeigen.

## Zwei Ebenen: ausgelieferter Standard + Benutzerkonfiguration

``config.json`` im Repo-Wurzelverzeichnis ist der **ausgelieferte Standard**. Er
wird im Normalbetrieb **nie** beschrieben - ein Git-Pull oder eine Neukopie durch
``START.bat`` darf keine Anpassung der Lehrkraft verlieren. JSON kennt keine
Kommentare, ein Hinweis darauf lässt sich also nicht in die Datei selbst
schreiben; er steht deshalb hier.

Die **Benutzerkonfiguration** liegt in einem plattformabhängigen Ordner (siehe
``app.paths``) und enthält **nur die tatsächlich geänderten Schlüssel** - kein
Vollduplikat des Standards. Beim Laden wird sie flach über den Standard gelegt:
Schlüssel des Benutzers gewinnen, unbekannte oder fehlende Schlüssel fallen auf
den Standard zurück. ``match_overrides`` wird dabei ebenfalls flach ersetzt
(nicht schlüsselweise gemischt) - das lässt sich einer Lehrkraft leichter
erklären als ein Mischverhalten, das von Fall zu Fall unterschiedlich wirkt.

Ein fehlendes oder kaputtes Overlay verhindert den Start nicht: fehlt es, gilt
stillschweigend der Standard (das ist der Normalfall bei der Ersteinrichtung);
ist es vorhanden, aber kaputt (z. B. ungültiges JSON durch einen Handeditier-
Versuch), gilt ebenfalls der Standard, aber der Grund wird als Klartext-Hinweis
zurückgegeben, den der Aufrufer auf der Konsole ausgibt (siehe
``app.konfiguration.lade_einstellungen``).

``Einstellungen.laden(pfad)`` bleibt daneben bestehen: sie lädt **genau eine**
Datei ohne jedes Overlay. Das ist der Arbeitskopie-Modus (``--config PATH``,
siehe ``START.sh``) - dort sind Standard und Benutzerkonfiguration bewusst
dieselbe Datei, und genau diese wird auch wieder beschrieben.

## Migration alter Vollkopien

Bevor es dieses Overlay-Modell gab, kopierte ``START.bat`` die gesamte
``config.json`` einmalig nach ``%LOCALAPPDATA%\\sba-dashboard\\config.json`` und
``speichere_excel_pfad`` (heute ``speichere_benutzerwerte``) schrieb bei der
Ersteinrichtung in diese Kopie zurück.
Eine solche Vollkopie würde als Overlay jedes künftige Update des ausgelieferten
Standards maskieren, weil sie für jeden Schlüssel einen (zufällig passenden)
Wert mitbringt. Beim Laden werden deshalb Schlüssel des Overlays, deren Wert
mit dem aktuellen Standard übereinstimmt, einmalig verworfen; nur echte
Abweichungen - allen voran die vom Benutzer gewählte Kandidatenreihenfolge -
bleiben erhalten. Die bereinigte Fassung wird atomar zurückgeschrieben, aber
nur, wenn sich dabei etwas ändert.

## Unbekannte Schlüssel

Eine künftige Programmversion darf neue Schlüssel einführen, die eine ältere
Benutzerkonfiguration noch nicht kennt (oder umgekehrt: ein Overlay enthält
einen Schlüssel, den diese Programmversion nicht mehr liest). Das allein ist
kein Fehler - sonst würde ein Update den Start einer Konfiguration verhindern,
die vorher funktioniert hat. Unbekannte Schlüssel werden stattdessen gesammelt
(``Einstellungen.unbekannte_schluessel``) und bleiben so sichtbar, ohne den
Start zu blockieren.
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

from bestand.core import BestandConfig

from .dateien import schreibe_atomar as _atomar_schreiben
from .paths import benutzer_konfigurationspfad

_BEKANNTE_SCHLUESSEL = frozenset({
    "iserv_domain",
    "excel_ordner",
    "webdav_ordner",
    "excel_pfad_kandidaten",
    "blatt_raster",
    "sicherheitsbestand",
    "match_overrides",
    "port",
    "backups_behalten",
    "mehrjahresbaende_datei",
    "mehrjahresbaende_fach_aliase",
    "buchplanung_datei",
})

# Die Werte, die in der Kennungsdatei des Hauptordners stehen und dort für
# alle Rechner gelten (Entscheidung 2026-12-09). Domain, Ordner und Port
# gehören zum Rechner und stehen deshalb nicht hier.
GEMEINSAME_SCHLUESSEL = (
    "backups_behalten",
    "sicherheitsbestand",
    "blatt_raster",
    "buchplanung_datei",
    "mehrjahresbaende_datei",
    "match_overrides",
    "mehrjahresbaende_fach_aliase",
)

# Woran das Programm seinen Hauptordner erkennt. Sichtbar (kein Punkt vorn):
# Windows-Explorer und die Dateiansicht von IServ zeigen versteckte Dateien
# nicht, und wer den Ordner aufräumt, soll sehen, was er löscht.
KENNUNGSDATEI = "sba-dashboard.json"

# Ein Jahresordner heißt wie das Schuljahr, nur mit Bindestrich: "2026-2027".
_JAHRESORDNER_MUSTER = re.compile(r"(\d{4})-(\d{4})")

_DOMAIN_MUSTER = re.compile(r"[A-Za-z0-9.-]+")

# Vierstellige Jahreszahl im Dateinamen - "Bestand- ... 2026.xlsx". Bewusst
# nicht strenger: welches Jahr gemeint ist, entscheidet die Mappe, nicht dieses
# Muster.
_JAHR_MUSTER = re.compile(r"(?<!\d)(\d{4})(?!\d)")


class EinstellungsFehler(ValueError):
    """Eine Konfiguration ist unbrauchbar; der Aufrufer entscheidet über die Folge."""


def _lies_json_objekt(pfad: Path) -> dict:
    """Liest eine JSON-Datei und meldet Fehler auf Deutsch.

    Wird sowohl für ``Einstellungen.laden`` als auch für den ausgelieferten
    Standard in ``laden_mit_benutzerkonfiguration`` benutzt - in beiden Fällen
    ist ein Fehler hier ein echter, nicht abfangbarer Fehler.
    """
    try:
        with open(pfad, encoding="utf-8") as handle:
            roh = json.load(handle)
    except FileNotFoundError as exc:
        raise EinstellungsFehler(f"config.json nicht gefunden: {pfad}") from exc
    except json.JSONDecodeError as exc:
        raise EinstellungsFehler(f"config.json ist kein gültiges JSON ({pfad}): {exc}") from exc
    if not isinstance(roh, dict):
        raise EinstellungsFehler(
            f"config.json muss ein JSON-Objekt sein, nicht {type(roh).__name__} ({pfad})."
        )
    return roh


def _schreibe_json_atomar(pfad: Path, daten: dict) -> None:
    """Schreibt eine JSON-Datei atomar - über ``app.dateien.schreibe_atomar``.

    Kein schlichtes ``write_text``: die Migration alter Vollkopien in
    ``laden_mit_benutzerkonfiguration`` (siehe Modul-Docstring) schreibt bei
    praktisch jedem Programmstart hierher, und unter Windows scheitert
    ``os.replace`` mit ``PermissionError``, solange irgendein Handle auf die
    Zieldatei offen ist. Nachbardatei, ``fsync`` und Wiederholung stehen in
    ``app.dateien``.
    """
    _atomar_schreiben(pfad, json.dumps(daten, ensure_ascii=False, indent=2) + "\n")


def _ist_textabbildung(wert: object) -> bool:
    """Ein JSON-Objekt, dessen Schlüssel und Werte alle Text sind."""
    return isinstance(wert, dict) and all(
        isinstance(k, str) and isinstance(v, str) for k, v in wert.items())


def _gemeinsame_werte(roh: dict, quelle: str) -> dict[str, object]:
    """Prüft die :data:`GEMEINSAME_SCHLUESSEL`, die in ``roh`` stehen.

    Gibt sie als Felder von :class:`Einstellungen` zurück, nur die vorhandenen:
    Was fehlt, behält seinen Wert (den Standard bzw. den des Rechners). Eine
    Stelle für die Konfiguration des Rechners und die Kennungsdatei des
    Hauptordners, damit ein Wert in beiden an derselben Regel scheitert.
    ``quelle`` steht vorn in der Meldung (``config.json`` oder der Ort der
    Kennungsdatei).
    """
    werte: dict[str, object] = {}

    if "blatt_raster" in roh:
        blatt = roh["blatt_raster"]
        if not isinstance(blatt, str) or not blatt.strip():
            raise EinstellungsFehler(f"{quelle}: 'blatt_raster' muss ein nicht leerer Text sein.")
        werte["blatt_raster"] = blatt

    if "sicherheitsbestand" in roh:
        stock = roh["sicherheitsbestand"]
        if not isinstance(stock, int) or isinstance(stock, bool) or stock < 0:
            raise EinstellungsFehler(f"{quelle}: 'sicherheitsbestand' muss eine ganze Zahl >= 0 sein.")
        werte["sicherheitsbestand"] = stock

    if "match_overrides" in roh:
        overrides = roh["match_overrides"]
        if not _ist_textabbildung(overrides):
            raise EinstellungsFehler(
                f"{quelle}: 'match_overrides' muss ein Objekt aus Text-Schlüsseln und ISBNs sein."
            )
        werte["match_overrides"] = dict(overrides)

    if "backups_behalten" in roh:
        backups = roh["backups_behalten"]
        if not isinstance(backups, int) or isinstance(backups, bool) or not (0 <= backups <= 1000):
            raise EinstellungsFehler(
                f"{quelle}: 'backups_behalten' muss eine ganze Zahl zwischen 0 und 1000 sein."
            )
        werte["backups_behalten"] = backups

    if "mehrjahresbaende_fach_aliase" in roh:
        aliase = roh["mehrjahresbaende_fach_aliase"]
        if not _ist_textabbildung(aliase):
            raise EinstellungsFehler(
                f"{quelle}: 'mehrjahresbaende_fach_aliase' muss ein Objekt aus "
                "IServ-Fachnamen und Spaltennamen sein."
            )
        werte["mehrjahresbaende_fach_aliase"] = dict(aliase)

    werte.update(_dateinamen(roh, quelle))

    return werte


def _dateinamen(roh: dict, quelle: str) -> dict[str, object]:
    """Die beiden Dateinamen unter den :data:`GEMEINSAME_SCHLUESSEL` - ohne
    Pfad, der Ordner ergibt sich aus dem eingestellten Ordner."""
    werte: dict[str, object] = {}

    if "mehrjahresbaende_datei" in roh:
        datei = roh["mehrjahresbaende_datei"]
        if not isinstance(datei, str) or not datei.strip() or "/" in datei or "\\" in datei:
            raise EinstellungsFehler(
                f"{quelle}: 'mehrjahresbaende_datei' muss ein Dateiname ohne Pfad sein - "
                "der Ordner ergibt sich aus dem eingestellten Ordner."
            )
        werte["mehrjahresbaende_datei"] = datei.strip()

    if "buchplanung_datei" in roh:
        planung = roh["buchplanung_datei"]
        if not isinstance(planung, str) or not planung.strip() or "/" in planung or "\\" in planung:
            raise EinstellungsFehler(
                f"{quelle}: 'buchplanung_datei' muss ein Dateiname ohne Pfad sein - "
                "der Ordner ergibt sich aus dem eingestellten Ordner."
            )
        if "{schuljahr}" not in planung:
            raise EinstellungsFehler(
                f"{quelle}: 'buchplanung_datei' muss '{{schuljahr}}' enthalten - je "
                "Schuljahr entsteht eine eigene Datei."
            )
        werte["buchplanung_datei"] = planung.strip()

    return werte


def pruefe_domain(domain: str) -> str | None:
    """Gibt eine deutsche Fehlermeldung zurück, oder None, wenn die Domain taugt.

    Öffentlich, weil ``POST /api/einstellungen`` denselben Satz braucht, bevor
    etwas gespeichert wird: Der Server, den das Fenster schickt, soll an genau
    derselben Regel scheitern wie einer, der in der Datei steht - und mit
    demselben Wortlaut, allen voran dem Hinweis auf das überflüssige ``https://``.
    """
    if not domain:
        return "'iserv_domain' fehlt oder ist leer."
    schema, _, rest = domain.partition("://")
    if rest and schema.lower() in ("http", "https"):
        return (
            f"'iserv_domain' darf kein Schema enthalten - '{schema}://' streichen, "
            f"nur '{rest.rstrip('/')}' eintragen. Das ist ein häufiger Tippfehler."
        )
    if " " in domain or "/" in domain or domain.count(".") == 0 or not _DOMAIN_MUSTER.fullmatch(domain):
        return (
            f"'iserv_domain' ist kein gültiger Hostname ({domain!r}). Erlaubt sind nur "
            "Buchstaben, Ziffern, '-' und '.', mit mindestens einem Punkt, ohne Schema "
            "(kein 'https://') und ohne Pfad."
        )
    return None


def jahresordner_name(schuljahr: str) -> str:
    """``"2026/2027"`` → ``"2026-2027"``: der Ordner eines Schuljahrs im Hauptordner.

    Ein Schrägstrich wäre unter Windows wie im WebDAV ein Pfadtrenner; der
    Bindestrich ist derselbe wie im Namen der Planungsdatei.
    """
    return schuljahr.strip().replace("/", "-")


def ist_jahresordner(name: str) -> bool:
    """``"2026-2027"`` ja, ``"2026-2028"``, ``"Archiv"`` oder ``"2026"`` nein."""
    treffer = _JAHRESORDNER_MUSTER.fullmatch(name.strip())
    if treffer is None:
        return False
    return int(treffer.group(2)) == int(treffer.group(1)) + 1


# Wie die Planungsdatei bis 2026-12-09 hieß. Das Programm liest eine so
# benannte Datei nicht mehr, sie darf aber auch nicht als Bestandsmappe gelten:
# "2026-2027" schlägt "2026" in :func:`waehle_mappe`.
FRUEHERE_PLANUNGSNAMEN = ("Bücherlisten und Planung {schuljahr}.xlsx",)


def waehle_mappe(kandidaten: list[tuple[str, float]],
                 ausser: Callable[[str], bool] | None = None) -> str | None:
    """Welcher Dateiname gewinnt - die Regel aus :func:`mappe_im_ordner`.

    ``kandidaten`` sind Name und Änderungszeit aller Dateien **direkt** im
    Ordner. Ausgesiebt werden hier, was keine ``.xlsx`` ist, Excels eigene
    ``~$``-Sperrdateien und alles, wofür ``ausser`` wahr ist (die Planungsdatei
    und die Mehrjahresbände, :meth:`Einstellungen.ist_andere_mappe`); danach
    gewinnt die größte Jahreszahl im Namen, bei Gleichstand die jüngste
    Änderung. Ohne Dateizugriff, damit dieselbe Regel für einen Ordner auf der
    Platte und einen im WebDAV von IServ gilt (``app/ablage.py``).
    """
    passend = sorted(
        (name, mtime) for name, mtime in kandidaten
        if name.lower().endswith(".xlsx") and not name.startswith("~$")
        and not (ausser is not None and ausser(name))
    )
    if not passend:
        return None

    def schluessel(eintrag: tuple[str, float]) -> tuple[int, float]:
        stamm = eintrag[0].rsplit(".", 1)[0]
        jahre = [int(treffer) for treffer in _JAHR_MUSTER.findall(stamm)]
        return (max(jahre) if jahre else 0, eintrag[1])

    return max(passend, key=schluessel)[0]


def mappe_im_ordner(ordner: Path, ausser: Callable[[str], bool] | None = None) -> Path | None:
    """Die Arbeitsmappe in ``ordner``, nach einer festen Regel gewählt.

    Die Regel muss vorhersagbar sein - eine Lehrkraft, die nicht erklären kann,
    *warum* das Programm diese Datei genommen hat, kann auch nicht erkennen,
    dass es die falsche war. Deshalb in dieser Reihenfolge:

    1. Nur ``.xlsx`` **direkt** im Ordner (mit Hauptordner: im Jahresordner).
       Die Sicherungen liegen eine Ebene tiefer in ``backups/`` (siehe
       ``app.excel.speichere_mappe``) und fallen damit von selbst weg; Planung
       und Mehrjahresbände siebt ``ausser`` aus.
    2. Ohne ``~$…``: das sind Excels eigene Sperrdateien einer geöffneten Mappe,
       keine Arbeitsmappen.
    3. Bei mehreren: die größte vierstellige Jahreszahl im Dateinamen gewinnt -
       beim Schuljahreswechsel liegt die alte Mappe oft noch daneben.
    4. Bei Gleichstand: die jüngste Änderungszeit.

    Öffnet **keine** Datei: diese Funktion läuft bei jeder Anfrage über
    ``excel_pfad()``, und das kann ein Netzlaufwerk sein. Ob die gewählte Mappe
    brauchbar ist, prüft ``app.excel.validiere_excel_mappe`` - einmal, wenn der
    Ordner eingestellt wird.
    """
    try:
        dateien = [
            eintrag for eintrag in ordner.iterdir()
            if eintrag.suffix.lower() == ".xlsx"
            and not eintrag.name.startswith("~$")
            and eintrag.is_file()
        ]
    except OSError:
        # Ordner weg, Netzlaufwerk nicht verbunden, keine Leserechte: alles
        # dasselbe wie "keine Mappe gefunden". Der Aufrufer zeigt den Ordner an.
        return None

    def mtime(pfad: Path) -> float:
        try:
            return pfad.stat().st_mtime
        except OSError:
            return 0.0

    name = waehle_mappe([(pfad.name, mtime(pfad)) for pfad in dateien], ausser)
    return ordner / name if name else None


def pruefe_webdav_ordner(ordner: str) -> str | None:
    """Fehlermeldung, wenn ``ordner`` als Ablage nicht taugt, sonst None.

    Erlaubt sind Ordner unter ``Files`` (eigene Dateien) und unter
    ``Groups/<Gruppe>``. ``Groups`` selbst nicht: dort legt IServ nur die
    Gruppenordner an, niemand sonst darf hinein schreiben. Die oberste Ebene
    (``Homepage``, ``Print``, ``Temp`` …) ist keine Ablage für Mappen.
    """
    teile = [teil for teil in ordner.strip().strip("/").split("/") if teil]
    if any(teil in (".", "..") or "\\" in teil for teil in teile):
        return f"Kein gültiger Ordner: {ordner!r}"
    if not teile or teile[0] not in ("Files", "Groups"):
        return "Bitte einen Ordner unter „Eigene Dateien“ (Files) oder „Gruppen“ (Groups) wählen."
    if teile == ["Groups"]:
        return "Bitte eine Gruppe oder einen Ordner darin wählen - „Gruppen“ selbst geht nicht."
    return None


@dataclass(frozen=True)
class Einstellungen:
    iserv_domain: str
    excel_pfad_kandidaten: tuple[Path, ...]
    blatt_raster: str
    # Der im Programmfenster eingestellte Ordner, der Hauptordner (siehe
    # Modul-Docstring). Gesetzt schlägt er die Kandidatenliste.
    excel_ordner: Path | None = None
    # Der Ordner im WebDAV von IServ, z. B. "Groups/Buchausleihe Admins".
    # Gesetzt schlägt er ``excel_ordner`` und die Kandidaten: die Mappen
    # liegen dann nur dort (``app/ablage.py``), gelesen mit der Anmeldung aus
    # dem Programmfenster.
    webdav_ordner: str | None = None
    sicherheitsbestand: int = 5
    match_overrides: dict[str, str] = field(default_factory=dict)
    port: int = 8765
    backups_behalten: int = 30
    # Die Mehrjahresbände-Übersicht liegt **neben** der Bestandsmappe, im
    # selben Ordner (mit Hauptordner: im Jahresordner): wer das Dashboard nicht
    # hat, sucht sie genau dort. ``{schuljahr}`` darf im Namen stehen.
    mehrjahresbaende_datei: str = "Mehrjahresbände Schulbuchausleihe.xlsx"
    # IServ-Fachname → Spaltenname der Übersicht, für Fächer, die in der Datei
    # anders heißen ("Religion (ev./kath.)"). Leer heißt: die Namen stimmen.
    mehrjahresbaende_fach_aliase: dict[str, str] = field(default_factory=dict)
    # Die Buchplanung liegt **je Schuljahr** in einer eigenen Datei (mit
    # Hauptordner im Jahresordner, sonst neben der Bestandsmappe): sie hält Preisprüfung, Freigaben und
    # Planung eines Schuljahres fest, und der Stand des Vorjahres soll beim
    # Wechsel nicht überschrieben, sondern zum Nachschlagen liegen bleiben.
    # ``{schuljahr}`` wird durch die IServ-Kennung ersetzt, Schrägstrich als
    # Bindestrich ("2026/2027" → "2026-2027"): ein Schrägstrich im Dateinamen
    # wäre unter Windows wie unter Linux ein Pfadtrenner.
    buchplanung_datei: str = "Planungsbücherliste {schuljahr}.xlsx"
    # Nicht Teil der Konfigurationsdatei selbst (daher ohne Gegenstück in
    # config.json): der Ort, an den speichere_benutzerwerte schreibt. Im
    # --config-Modus (Einstellungen.laden) zeigt das Feld auf dieselbe Datei,
    # die auch gelesen wurde. Im Produktivmodus
    # (laden_mit_benutzerkonfiguration) zeigt es auf die Benutzerkonfiguration
    # im plattformabhängigen Ordner, nie auf den ausgelieferten Standard. Bei
    # einer direkt konstruierten Einstellungen-Instanz (z. B. in Tests) bleibt
    # es None; der Aufrufer von speichere_benutzerwerte muss dann selbst wissen,
    # wohin geschrieben wird.
    benutzer_config_pfad: Path | None = None
    # Schlüssel, die beim Laden in der Konfiguration standen, aber von dieser
    # Programmversion nicht ausgewertet werden - gesammelt statt verworfen,
    # damit eine künftige Version neue Schlüssel einführen kann, ohne ältere
    # (oder neuere) Konfigurationen unlesbar zu machen. Siehe Modul-Docstring.
    unbekannte_schluessel: tuple[str, ...] = ()

    @classmethod
    def laden(cls, pfad: Path) -> Einstellungen:
        """Lädt genau diese eine Datei, ohne jedes Overlay.

        Für den Arbeitskopie-Modus (``--config PATH``) und für Tests, die eine
        bestimmte Konfiguration ohne Plattformlogik prüfen wollen.
        """
        pfad = Path(pfad)
        roh = _lies_json_objekt(pfad)
        return cls._aus_rohdaten(roh, benutzer_config_pfad=pfad)

    @classmethod
    def laden_mit_benutzerkonfiguration(
        cls, standard_pfad: Path, benutzer_pfad: Path | None = None,
    ) -> tuple[Einstellungen, str | None]:
        """Lädt den ausgelieferten Standard, legt die Benutzerkonfiguration darüber.

        ``benutzer_pfad`` fehlt normalerweise und wird dann über
        ``app.paths.benutzer_konfigurationspfad`` aufgelöst; Tests geben ihn
        explizit an (typischerweise über ``SBA_CONFIG_DIR``), damit nichts im
        echten Benutzerprofil landet.

        Der ausgelieferte Standard muss gültig sein - ein Fehler dort ist ein
        echter Fehler und wird als ``EinstellungsFehler`` geworfen. Fehlt die
        Benutzerkonfiguration oder ist sie kaputt, verhindert das den Start
        dagegen **nicht**: der Standard gilt, und der Grund kommt als zweiter
        Rückgabewert (Klartext für die Konsole, sonst ``None``) zurück - diese
        Funktion selbst gibt nichts aus, damit sie ohne Seiteneffekt testbar
        bleibt.

        Wird nie im ``--config``-Modus aufgerufen; dafür bleibt
        ``Einstellungen.laden`` zuständig.
        """
        standard_pfad = Path(standard_pfad)
        benutzer_pfad = Path(benutzer_pfad) if benutzer_pfad is not None else benutzer_konfigurationspfad()

        standard_roh = _lies_json_objekt(standard_pfad)

        hinweise: list[str] = []
        overlay_roh: dict = {}
        if benutzer_pfad.is_file():
            try:
                overlay_roh = _lies_json_objekt(benutzer_pfad)
            except EinstellungsFehler as exc:
                hinweise.append(
                    f"Benutzerkonfiguration ist unbrauchbar, der ausgelieferte Standard gilt: {exc}"
                )
                overlay_roh = {}

        # Migration alter Vollkopien (siehe Modul-Docstring): Schlüssel, deren
        # Wert mit dem aktuellen Standard übereinstimmt, sind keine echten
        # Übersteuerungen, sondern Duplikate aus der Zeit vor dem
        # Overlay-Modell. _FEHLEND ist eine eigene Wache, damit ein Schlüssel,
        # den es im Standard gar nicht gibt, nicht fälschlich als "gleich"
        # durchgeht.
        _FEHLEND = object()
        bereinigt = {
            schluessel: wert
            for schluessel, wert in overlay_roh.items()
            if standard_roh.get(schluessel, _FEHLEND) != wert
        }
        migration_noetig = bool(overlay_roh) and bereinigt != overlay_roh

        zusammengefuehrt = {**standard_roh, **bereinigt}
        einstellungen = cls._aus_rohdaten(zusammengefuehrt, benutzer_config_pfad=benutzer_pfad)

        if migration_noetig:
            try:
                _schreibe_json_atomar(benutzer_pfad, bereinigt)
            except OSError as exc:
                hinweise.append(
                    f"Bereinigte Benutzerkonfiguration ({benutzer_pfad}) konnte nicht "
                    f"gespeichert werden, alte Vollkopie bleibt bestehen: {exc}"
                )
            else:
                hinweise.append(
                    f"Benutzerkonfiguration ({benutzer_pfad}) bereinigt: veraltete Duplikate "
                    "des ausgelieferten Standards entfernt, echte Abweichungen (z. B. der "
                    "gewählte Excel-Pfad) bleiben erhalten."
                )

        return einstellungen, ("\n".join(hinweise) if hinweise else None)

    @classmethod
    def _aus_rohdaten(cls, roh: dict, *, benutzer_config_pfad: Path | None) -> Einstellungen:
        """Validiert die zusammengeführten Rohdaten und baut die Einstellungen.

        Gemeinsamer Kern von ``laden`` und ``laden_mit_benutzerkonfiguration``,
        damit beide Wege exakt dieselben Prüfungen durchlaufen.
        """
        # Fehlt die Domain, ist das der erste Start: das Programmfenster fragt
        # danach, bevor es eine Anmeldung zulässt. Steht eine da, muss sie taugen.
        domain_roh = roh.get("iserv_domain")
        if domain_roh is not None:
            domain_fehler = pruefe_domain(str(domain_roh))
            if domain_fehler:
                raise EinstellungsFehler(f"config.json: {domain_fehler}")

        kandidaten = roh.get("excel_pfad_kandidaten")
        if not isinstance(kandidaten, list) or not kandidaten:
            raise EinstellungsFehler(
                "config.json: 'excel_pfad_kandidaten' muss eine nicht leere Liste von Pfaden sein."
            )
        if not all(isinstance(k, str) and k.strip() for k in kandidaten):
            raise EinstellungsFehler(
                "config.json: 'excel_pfad_kandidaten' darf nur nicht leere Textpfade enthalten."
            )

        ordner_roh = roh.get("excel_ordner")
        if ordner_roh is not None and (not isinstance(ordner_roh, str) or not ordner_roh.strip()):
            raise EinstellungsFehler(
                "config.json: 'excel_ordner' muss ein nicht leerer Textpfad sein "
                "(oder fehlen, dann gilt 'excel_pfad_kandidaten')."
            )

        webdav_roh = roh.get("webdav_ordner")
        if webdav_roh is not None:
            if not isinstance(webdav_roh, str):
                raise EinstellungsFehler("config.json: 'webdav_ordner' muss ein Text sein.")
            webdav_fehler = pruefe_webdav_ordner(webdav_roh)
            if webdav_fehler:
                raise EinstellungsFehler(f"config.json: 'webdav_ordner': {webdav_fehler}")

        if "blatt_raster" not in roh:
            raise EinstellungsFehler("config.json: 'blatt_raster' muss ein nicht leerer Text sein.")
        gemeinsam = _gemeinsame_werte(roh, "config.json")

        port = roh.get("port", 8765)
        if not isinstance(port, int) or isinstance(port, bool) or not (1024 <= port <= 65535):
            raise EinstellungsFehler(
                "config.json: 'port' muss eine ganze Zahl zwischen 1024 und 65535 sein "
                "(Ports darunter brauchen unter Linux/macOS Rechte, die niemand haben soll)."
            )

        unbekannt = tuple(sorted(schluessel for schluessel in roh if schluessel not in _BEKANNTE_SCHLUESSEL))

        grundwerte = cls(
            iserv_domain=str(domain_roh) if domain_roh is not None else "",
            excel_pfad_kandidaten=tuple(Path(str(k)) for k in kandidaten),
            blatt_raster=str(roh["blatt_raster"]),
            excel_ordner=Path(ordner_roh.strip()) if isinstance(ordner_roh, str) else None,
            webdav_ordner=(webdav_roh.strip().strip("/") if isinstance(webdav_roh, str)
                           else None),
            port=port,
            benutzer_config_pfad=Path(benutzer_config_pfad) if benutzer_config_pfad is not None else None,
            unbekannte_schluessel=unbekannt,
        )
        # Die gemeinsamen Werte geprüft aus derselben Funktion wie für die
        # Kennungsdatei; mypy sieht im **dict nur "object".
        return replace(grundwerte, **gemeinsam)  # type: ignore[arg-type]

    # ── Der Hauptordner und seine Kennungsdatei ────────────────────────────────

    @property
    def mit_hauptordner(self) -> bool:
        """Ist ein Ordner eingestellt (auf dem Rechner oder im IServ)?

        Dann liegen die Dateien in Jahresordnern unter ihm, und ``app/ablage.py``
        sucht sie dort. Sonst gilt die Kandidatenliste (eine Mappe, alles daneben).
        """
        return self.excel_ordner is not None or self.webdav_ordner is not None

    def mit_kennung(self, roh: dict, quelle: str = KENNUNGSDATEI) -> Einstellungen:
        """Diese Einstellungen mit den gemeinsamen Werten aus der Kennungsdatei.

        Nur die :data:`GEMEINSAME_SCHLUESSEL` zählen; was dort fehlt, behält den
        Wert des Rechners, alles andere in der Datei wird übergangen (eine
        künftige Version darf mehr hineinschreiben). Ein Wert, der nicht taugt,
        ist ein :class:`EinstellungsFehler` mit ``quelle`` vorn: lieber eine klare
        Meldung als stillschweigend eine andere Backupzahl als auf dem
        Nachbarrechner.
        """
        werte = _gemeinsame_werte(
            {k: v for k, v in roh.items() if k in GEMEINSAME_SCHLUESSEL}, quelle)
        return replace(self, **werte)  # type: ignore[arg-type]

    def kennung_inhalt(self) -> dict[str, object]:
        """Was beim Kennzeichnen eines Ordners in die Kennungsdatei kommt.

        Die Werte, die gerade auf diesem Rechner gelten - so ändert sich beim
        Kennzeichnen nichts, und von da an gelten sie auf jedem Rechner.
        """
        return {
            "beschreibung": ("Hauptordner des SBA Dashboards. Die Werte hier gelten auf "
                             "jedem Rechner. Je Schuljahr ein Ordner wie 2026-2027."),
            "backups_behalten": self.backups_behalten,
            "sicherheitsbestand": self.sicherheitsbestand,
            "blatt_raster": self.blatt_raster,
            "buchplanung_datei": self.buchplanung_datei,
            "mehrjahresbaende_datei": self.mehrjahresbaende_datei,
            "match_overrides": dict(self.match_overrides),
            "mehrjahresbaende_fach_aliase": dict(self.mehrjahresbaende_fach_aliase),
        }

    def ist_andere_mappe(self, name: str) -> bool:
        """Ist ``name`` die Planungsdatei oder die Mehrjahresbände - also nicht der Bestand?

        Alle drei sind ``.xlsx`` im selben Ordner, und die Planungsdatei trägt mit
        "2026-2027" die größere Jahreszahl: ohne diese Prüfung gewänne sie die
        Regel aus :func:`waehle_mappe`.
        """
        for vorlage in (self.buchplanung_datei, self.mehrjahresbaende_datei,
                        *FRUEHERE_PLANUNGSNAMEN):
            teile = [re.escape(teil) for teil in vorlage.split("{schuljahr}")]
            if re.fullmatch(r"\d{4}-\d{4}".join(teile), name, flags=re.IGNORECASE):
                return True
        return False

    # ── Pfadauflösung ─────────────────────────────────────────────────────────

    def gepruefte_pfade(self) -> list[tuple[Path, bool]]:
        """Wo ohne eingestellten Ordner nach der Mappe gesucht wurde, mit dem Ergebnis.

        Für die Anzeige, wenn nichts gefunden wurde: "keine Datei gefunden" ohne
        die Angabe, *wo* gesucht wurde, ist auf einem Netzlaufwerk nicht zu
        klären. Mit Hauptordner leer: dann sucht ``app/ablage.py`` im
        Jahresordner, und die Kandidaten gelten nicht.
        """
        if self.mit_hauptordner:
            return []
        return [(pfad, pfad.is_file()) for pfad in self.excel_pfad_kandidaten]

    def excel_pfad(self) -> Path | None:
        """Ohne eingestellten Ordner: der erste existierende Kandidat."""
        for pfad, vorhanden in self.gepruefte_pfade():
            if vorhanden:
                return pfad
        return None

    def mehrjahresbaende_name(self, schuljahr: str) -> str:
        """Der Dateiname der Mehrjahresbände; ``{schuljahr}`` darf darin stehen."""
        return self.mehrjahresbaende_datei.replace("{schuljahr}", jahresordner_name(schuljahr))

    def mehrjahresbaende_pfad(self) -> Path | None:
        """Ohne Hauptordner: die Mehrjahresbände-Übersicht neben der Bestandsmappe.

        Gibt den Pfad zurück, **auch wenn die Datei noch nicht existiert**: vor
        dem ersten Erzeugen gibt es sie nicht, und dann ist genau dieser Pfad
        die Antwort auf die Frage, wo sie entstehen wird. Mit Hauptordner
        ``None``: dann liegt sie im Jahresordner (``app/ablage.py``).
        """
        if self.mit_hauptordner:
            return None
        mappe = self.excel_pfad()
        return mappe.parent / self.mehrjahresbaende_datei if mappe else None

    def buchplanung_pfad(self, schuljahr: str) -> Path | None:
        """Ohne Hauptordner: die Planungsdatei **dieses** Schuljahrs neben der Bestandsmappe.

        Wie :meth:`mehrjahresbaende_pfad`, nur mit dem Schuljahr im Namen -
        jedes Schuljahr bekommt seine eigene Datei.
        """
        if self.mit_hauptordner:
            return None
        mappe = self.excel_pfad()
        return mappe.parent / self.buchplanung_name(schuljahr) if mappe else None

    def buchplanung_name(self, schuljahr: str) -> str:
        """Der Dateiname der Planungsdatei eines Schuljahrs, ohne Ordner."""
        return self.buchplanung_datei.replace("{schuljahr}", jahresordner_name(schuljahr))

    def bestand_config(self, *, excel_path: Path | None = None) -> BestandConfig:
        """Übersetzt in die Konfiguration der Bibliothek (englische Feldnamen).

        ``excel_path`` setzt den Pfad, wenn die Mappe nicht unter einem
        Dateipfad liegt (WebDAV): der Abruf liest sie ohnehin über die Ablage
        und braucht aus der Konfiguration nur Blatt, Sicherheitsbestand und
        Zuordnungen.
        """
        pfad = excel_path or self.excel_pfad()
        if pfad is None:
            raise EinstellungsFehler("Keine der eingetragenen Excel-Dateien wurde gefunden.")
        return BestandConfig(
            excel_path=pfad,
            sheet_name=self.blatt_raster,
            safety_stock=self.sicherheitsbestand,
            match_overrides=dict(self.match_overrides),
        )


def speichere_benutzerwerte(
    einstellungen: Einstellungen,
    *,
    iserv_domain: str | None = None,
    excel_ordner: Path | None = None,
    webdav_ordner: str | None = None,
) -> Einstellungen:
    """Schreibt geänderte Einstellungen in die Benutzerkonfiguration zurück.

    Schreibt **ausschließlich** in ``einstellungen.benutzer_config_pfad`` - nie
    in den ausgelieferten Standard. Im ``--config``-Modus ist das dieselbe
    Datei, die auch gelesen wurde; im Produktivmodus die Benutzerkonfiguration
    im plattformabhängigen Ordner, die dabei bei Bedarf angelegt wird.

    Nur die übergebenen Schlüssel werden verändert; alle anderen Schlüssel der
    Benutzerkonfiguration bleiben stehen. Das ist der Grund für die
    Schlüsselwort-Parameter statt eines ``**felder``: welche Werte das Fenster
    speichern darf, steht damit in der Signatur und nicht erst in einer Prüfung
    im Rumpf.

    Eine Funktion für alle Schlüssel, damit die Stelle, die atomar in das
    Overlay schreibt, eine bleibt.

    ``excel_ordner`` und ``webdav_ordner`` schließen einander aus: wer den
    einen einstellt, entfernt den anderen. Es gilt immer der zuletzt gewählte
    Ort, und in der Datei steht nie ein zweiter, der nur scheinbar gilt.

    Gibt die neuen Einstellungen zurück; der Aufrufer ersetzt damit
    ``AppZustand.einstellungen``.
    """
    ziel = einstellungen.benutzer_config_pfad
    if ziel is None:
        raise EinstellungsFehler(
            "Keine Benutzerkonfiguration bekannt - 'einstellungen' wurde nicht über "
            "Einstellungen.laden() oder Einstellungen.laden_mit_benutzerkonfiguration() geladen."
        )
    ziel = Path(ziel)

    if excel_ordner is not None and webdav_ordner is not None:
        raise EinstellungsFehler("Nur ein Ordner auf einmal: auf dem Rechner oder in IServ.")
    aenderungen: dict[str, str] = {}
    entfernen: tuple[str, ...] = ()
    if iserv_domain is not None:
        aenderungen["iserv_domain"] = iserv_domain
    if excel_ordner is not None:
        aenderungen["excel_ordner"] = str(excel_ordner)
        entfernen = ("webdav_ordner",)
    if webdav_ordner is not None:
        aenderungen["webdav_ordner"] = webdav_ordner.strip().strip("/")
        entfernen = ("excel_ordner",)
    if not aenderungen:
        return einstellungen

    vorhanden: dict = {}
    if ziel.is_file():
        try:
            vorhanden = _lies_json_objekt(ziel)
        except EinstellungsFehler:
            # Die Datei ist bereits kaputt - beim Schreiben heilt sie sich
            # selbst, statt den Speichervorgang an einer fremden Altlast
            # scheitern zu lassen.
            vorhanden = {}

    vorhanden.update(aenderungen)
    for schluessel in entfernen:
        vorhanden.pop(schluessel, None)
    _schreibe_json_atomar(ziel, vorhanden)

    neu = replace(einstellungen, iserv_domain=iserv_domain or einstellungen.iserv_domain)
    if excel_ordner is not None:
        neu = replace(neu, excel_ordner=excel_ordner, webdav_ordner=None)
    if webdav_ordner is not None:
        neu = replace(neu, webdav_ordner=aenderungen["webdav_ordner"], excel_ordner=None)
    return neu
