"""Die Texte vor und unter den Tabellen: Hinweise, Prüfauftrag, Sternchen.

Teil von :mod:`buecherlisten.core.layout` (seit 2026-12-10 ein Paket);
importiert wird weiter über ``buecherlisten.core.layout``.
"""
from __future__ import annotations

from xml.sax.saxutils import escape

# Steht nach der Einleitung, wenn mindestens eine Buchreihe ein Sternchen hat
# (Vorgabe vom 2026-11-10).
STERNCHEN_HINWEIS = (
    "Da IServ Fächer und Jahrgänge nicht zusammen Buchreihen zuordnet, sondern einer "
    "Buchreihe allein, werden bei Buchreihen mit mehreren Fächern und Jahrgängen alle "
    "Jahrgänge mit allen Fächern zugeordnet, auch wenn einzelne Fächer die Buchreihe "
    "nicht für alle Jahrgänge möchten. Betroffene Buchreihen sind mit einem * markiert. "
    "Unter der Tabelle sind die jeweils anderen Fächer aufgeführt."
)


# Texte vor den Tabellen der Fach-Liste aus der Planungsdatei (Vorgabe vom
# 2026-12-01). Ohne Prüfauftrag steht nur der Einleitungssatz, mit ihm die
# Absätze von :func:`_pruefauftrag`; danach, je nachdem, was im PDF vorkommt,
# die Erklärungen zu Jahreszahlen, Anmerkungen und Rücklagen (:func:`_hinweise`).
JAHRESZAHLEN_HINWEIS = (
    "Die Jahreszahlen in Klammern hinter einem Jahrgang geben an, ab welchem Schuljahr eine "
    "Buchreihe in diesem Jahrgang eingeführt werden soll („ab“) und in welchem Schuljahr sie "
    "dort letztmals verwendet werden soll („bis“). Schwarz dargestellte Anträge sind "
    "genehmigt, grau dargestellte Anträge sind noch nicht entschieden, durchgestrichene "
    "Anträge wurden abgelehnt."
)
ANMERKUNGEN_HINWEIS = "Zu bereits entschiedenen Anträgen {verb} unter einer Buchreihe{angaben}."
_ANGABE_MIT_ARTIKEL = {"Bearbeitungsdatum": "das Bearbeitungsdatum",
                       "Bearbeitender": "der Bearbeitende"}
_BEGRUENDUNG = "eine Begründung zur Genehmigung bzw. Ablehnung"
TITEL_HINWEIS = (
    "Da ein Buch durch seine ISBN eindeutig bestimmt ist, darf der Titel in der Liste vom "
    "Originaltitel abweichen und kann auch nachträglich verändert werden, etwa um Buchreihen "
    "für verschiedene Leistungsniveaus besser zu unterscheiden. Die Leihgebühr dient nur der "
    "Information und ergibt sich aus dem Neupreis und der Anzahl der Jahrgänge, für die die "
    "Buchreihe vorgesehen ist."
)
RUECKLAGEN_HINWEIS = (
    "Die Spalte Rücklagen gibt die Anzahl der Exemplare an, die die Fachschaft {fach} von der "
    "jeweiligen Buchreihe nach deren Ausmusterung behalten möchte, anstatt dass sie entsorgt "
    "werden. Hierbei handelt es sich um Wünsche, die unter Umständen nur teilweise oder gar "
    "nicht erfüllt werden können."
)


def buchreihen_woerter(anzahl: int) -> dict[str, str]:
    """Einzahl bei genau einer Buchreihe, sonst Mehrzahl (auch bei keiner):
    ``{folgende_buchreihen}`` und ``{sind}`` der Einleitungssätze."""
    if anzahl == 1:
        return {"folgende_buchreihen": "Folgende Buchreihe", "sind": "ist"}
    return {"folgende_buchreihen": "Folgende Buchreihen", "sind": "sind"}


def _anmerkung_angaben(angaben: tuple[str, ...]) -> tuple[str, str]:
    """Verb und Aufzählung für ANMERKUNGEN_HINWEIS: Bearbeitungsdatum und
    Bearbeitender, soweit gewählt, und - nur falls vorhanden - eine Begründung
    zur Genehmigung bzw. Ablehnung. Genau eine Angabe: „steht“, sonst „stehen“.
    Die Aufzählung beginnt mit ihrem Trennzeichen (Leerzeichen oder Komma)."""
    angaben = angaben or (*_ANGABE_MIT_ARTIKEL, "Begründung")
    teile = [_ANGABE_MIT_ARTIKEL[a] for a in angaben if a in _ANGABE_MIT_ARTIKEL]
    verb = "steht" if len(angaben) == 1 else "stehen"
    if "Begründung" not in angaben:
        text = " " + (teile[0] if len(teile) == 1 else ", ".join(teile[:-1]) + " und " + teile[-1])
    elif teile:
        text = f" {', '.join(teile)} und, falls vorhanden, {_BEGRUENDUNG}"
    else:
        text = f", falls vorhanden, {_BEGRUENDUNG}"
    return verb, text


def buchreihen_beschreibung(book_count: int, grade_count: int | None, *, fett: bool = False) -> str:
    """„die durch ihre ISBN beschriebenen Buchreihen und deren zugeordnete
    Jahrgänge“ - bei genau einer Buchreihe in der Einzahl, und dann auch
    „deren zugeordneter Jahrgang“, wenn ihr genau ein Jahrgang zugeordnet ist
    (``grade_count``). ``fett``: ISBN und Jahrgang wie im Bestätigungsblock
    hervorgehoben."""
    einzahl = book_count == 1
    isbn = "<b>ISBN</b>" if fett else "ISBN"
    if einzahl and grade_count == 1:
        jahrgang = "zugeordneter Jahrgang"
        gesetzt = "zugeordneter <b>Jahrgang</b>"
    else:
        jahrgang = "zugeordnete Jahrgänge"
        gesetzt = "zugeordnete <b>Jahrgänge</b>"
    jahrgang = gesetzt if fett else jahrgang
    if einzahl:
        return f"die durch ihre {isbn} beschriebene Buchreihe und deren {jahrgang}"
    return f"die durch ihre {isbn} beschriebenen Buchreihen und deren {jahrgang}"


def _rueckgabe(return_by: str | None, return_to: str | None) -> str:
    """Der Schluss des ersten Prüfauftrag-Satzes: wohin und bis wann (fett) die
    unterschriebene Liste zurückgeht - nur, was bekannt ist."""
    teile = [f"bis zum <b>{return_by}</b>"] if return_by else []
    if return_to:
        teile.append(f"an <b>{return_to}</b>")
    return " ".join(["und geben Sie die unterschriebene Bücherliste", *teile, "zurück"])


def _pruefauftrag(subject: str, schoolyear_name: str, books_text: str, rueckgabe: str) -> list[str]:
    """Die Absätze des Prüfauftrags (Vorgabe vom 2026-12-01), noch vor den
    Erklärungen zu Jahreszahlen und Anmerkungen. Der Absatz zu Titel und
    Leihgebühr (:data:`TITEL_HINWEIS`) folgt hinter ihnen."""
    return [
        f"Bitte prüfen Sie als Fachkonferenzleitung {subject} im Namen der Fachschaft "
        f"{subject} die folgende Bücherliste {subject}, das heißt {books_text}, für das "
        f"{schoolyear_name}. Genehmigen Sie die Bücherliste anschließend bitte, oder beantragen "
        "Sie die Änderung um handschriftliche Anmerkungen (Durchstreichungen, Eintragungen "
        f"neuer Buchreihen und Jahrgänge, …) {rueckgabe}.",
        f"Die Genehmigung bezieht sich ausschließlich auf das {schoolyear_name}. "
        "Rücklagen und Vorhaben für spätere Schuljahre bleiben dabei unberücksichtigt. "
        "Bitte notieren Sie sie trotzdem möglichst früh, damit sie rechtzeitig in die Planung "
        "einfließen können.",
    ]


def _hat_jahreszahlen(zeilen: list[dict]) -> bool:
    """Steht in der Spalte „Jahrgang“ ein Zusatz oder ein Stil (Antragsinformationen)?"""
    return any(
        "(" in zeile["klasse"] or zeile.get("stil")
        or any(stil for _, stil in zeile.get("klasse_teile", ()))
        for zeile in zeilen
    )


def _hinweise(subject: str, tables: dict[str, list[dict]], *, ruecklagen: bool,
              anmerkung_angaben: tuple[str, ...], pruefen: bool) -> list[str]:
    """Die Erklärungen vor den Tabellen, je nachdem, was im PDF vorkommt:
    Jahreszahlen, Anmerkungen zu Anträgen, mit Prüfauftrag Titel und Leihgebühr,
    Rücklagen (Vorgabe vom 2026-12-01)."""
    zeilen = [*tables["leih"], *tables["kauf"]]
    hinweise: list[str] = []
    # Die Jahrgänge einer Buchreihe mit Teilzeilen (Verlagsliste) stehen in diesen.
    if _hat_jahreszahlen([teil for zeile in zeilen for teil in zeile.get("teile") or (zeile,)]):
        hinweise.append(JAHRESZAHLEN_HINWEIS)
    if any(zeile.get("anmerkungen") for zeile in (*zeilen, *tables.get("ausgemustert", ()))):
        verb, angaben = _anmerkung_angaben(anmerkung_angaben)
        hinweise.append(ANMERKUNGEN_HINWEIS.format(verb=verb, angaben=angaben))
    if pruefen:
        hinweise.append(TITEL_HINWEIS)
    if ruecklagen:
        hinweise.append(RUECKLAGEN_HINWEIS.format(fach=escape(subject)))
    return hinweise


def _sternchen(
    fach: str, tables: dict[str, list[dict]],
) -> tuple[dict[str, list[dict]], dict[str, list[tuple[str, str]]]]:
    """Markiert Buchreihen mehrerer Fächer und Jahrgänge (Vorgabe vom 2026-11-10).

    Jede Kombination der anderen Fächer bekommt einen Stern mehr ("*", "**",
    …), in der Reihenfolge ihres ersten Auftretens, über beide Tabellen des
    Fachs hinweg - gleiche Kombination, gleiches Zeichen. Das Zeichen steht
    mit einem Leerzeichen hinter den Jahrgängen.

    Zurück kommen die Tabellen mit markierten Kopien der Zeilen und je Tabelle
    die Erklärzeilen ``(Sterne, "auch für <Fächer>")`` der Sterne, die in ihr
    vorkommen, aufsteigend.
    """
    sterne: dict[tuple[str, ...], str] = {}
    markiert: dict[str, list[dict]] = {}
    erklaerungen: dict[str, list[tuple[str, str]]] = {}
    for bucket in ("leih", "kauf"):
        zeilen: list[dict] = []
        in_tabelle: dict[str, tuple[str, ...]] = {}
        for zeile in tables[bucket]:
            andere = tuple(sorted((f for f in zeile.get("faecher", ()) if f != fach),
                                  key=str.casefold))
            if not andere or zeile.get("jahrgang_anzahl", 0) < 2:
                zeilen.append(zeile)
                continue
            stern = sterne.setdefault(andere, "*" * (len(sterne) + 1))
            in_tabelle[stern] = andere
            zeilen.append({**zeile, "klasse": f"{zeile['klasse']} {stern}"})
        markiert[bucket] = zeilen
        erklaerungen[bucket] = [(stern, "auch für " + ", ".join(andere))
                                for stern, andere in sorted(in_tabelle.items(),
                                                            key=lambda e: len(e[0]))]
    return markiert, erklaerungen


# Hinweis unter der Tabelle der ausgemusterten Buchreihen aus der
# Planungsdatei (Vorgabe vom 2026-11-10): je weiteres Fach eine Zeile, Fächer
# und Jahrgänge bündig untereinander.
WEITER_TEXT = "weiterhin leihbar in"

# Je Fach (Fach, Gruppen); eine Gruppe ist (Kopf, Zusatz): „5, 6,“ ohne
# Zusatz, oder „7 (“ mit „ab 2027/2028),“ (app/planungsdruck.py, _gruppen).
Weiter = tuple[tuple[str, tuple[tuple[str, str], ...]], ...]


def _weiter_sterne(zeilen: list[dict]) -> tuple[list[dict], list[tuple[str, Weiter]]]:
    """Markiert ausgemusterte Buchreihen, die in anderen Fächern weiterhin
    leihbar sind (``weiter``: (Fach, Jahrgänge) je Fach, app/planungsdruck.py).

    Wie :func:`_sternchen`: jede Kombination bekommt einen Stern mehr, in der
    Reihenfolge ihres ersten Auftretens; das Zeichen hängt mit geschütztem
    Leerzeichen an den Jahrgängen. Zurück kommen die markierten Zeilen und je
    Stern seine Fächer, aufsteigend."""
    sterne: dict[Weiter, str] = {}
    markiert: list[dict] = []
    for zeile in zeilen:
        weiter = tuple(zeile.get("weiter", ()))
        if not weiter:
            markiert.append(zeile)
            continue
        stern = sterne.setdefault(weiter, "*" * (len(sterne) + 1))
        markiert.append({**zeile, "klasse": f"{zeile['klasse']}\xa0{stern}"})
    return markiert, [(stern, weiter) for weiter, stern in sterne.items()]
