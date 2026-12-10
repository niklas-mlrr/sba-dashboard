"""Die Widgets des Programmfensters - und sonst nichts.

Getrennt von ``app/fenster.py``, weil dort die Logik steht und hier der Teil, der
einen Bildschirm braucht. Die Trennung ist keine Förmlichkeit: ``import tkinter``
scheitert auf dem Entwicklungs-VPS und in der CI, und ein Modul, das beim Import
scheitert, lässt sich nicht teilweise testen. ``app/fenster.py`` importiert diese
Datei deshalb erst innerhalb von ``starte()``.

Entscheidungen trifft hier nichts. Jeder Knopf ruft eine Methode von
``Fenstersteuerung`` und zeigt deren Rückgabe oder deren ``FensterFehler`` an;
welche Texte das sind, steht dort und ist dort geprüft.
"""
from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from collections.abc import Callable
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import Any

from . import aktualisierung
from .fenster import (
    STATUS_TAKT_MS,
    FensterFehler,
    Fenstersteuerung,
    Hintergrund,
    Rueckfrage,
)

_RAND = 12
_TITEL = "SBA-Dashboard"
_GRAU = "#777"
_ROT = "#a11"
_GRUEN = "#161"

_HINWEIS_DOMAIN = "ohne https://, zum Beispiel meine-schule.de"
_TAKT_HINTERGRUND_MS = 200

_FRAGE_UPDATE = (
    "Eine neue Version des Dashboards ist verfügbar.\n\n"
    "Jetzt aktualisieren? Das Programm wird dafür beendet und startet danach von "
    "selbst neu. Gespeicherte Änderungen bleiben erhalten.\n\n"
    "Die alte Seite im Browser danach bitte schließen; nach der Anmeldung öffnet "
    "sich die neue."
)


def mit_rueckfrage(eltern: tk.Misc, speichern: Callable[[bool], str]) -> str | None:
    """Speichert; fragt der Server, ob der Ordner der des Dashboards werden soll,
    fragt das Fenster die Lehrkraft und speichert bei „Ja“ noch einmal.

    ``None`` heißt: sie hat „Nein“ gesagt, es wurde nichts gespeichert.
    """
    try:
        return speichern(False)
    except Rueckfrage as frage:
        if not messagebox.askyesno("Ordner für das Dashboard?", str(frage), parent=eltern):
            return None
        return speichern(True)


def _schrift(*, groesse: int = 0, fett: bool = False) -> tkfont.Font:
    """Die Systemschrift, abgewandelt.

    Nicht ``("TkDefaultFont", 12, "bold")``: als Tupel ist das ein Familienname,
    den es nicht gibt, und Tk nimmt dann irgendeine Ersatzschrift.
    """
    schrift = tkfont.nametofont("TkDefaultFont").copy()
    if groesse:
        schrift.configure(size=groesse)
    if fett:
        schrift.configure(weight="bold")
    return schrift


def _ueberschrift(rahmen: ttk.Frame, text: str = _TITEL) -> ttk.Label:
    kopf = ttk.Label(rahmen, text=text, style="Ueberschrift.TLabel")
    kopf.grid(row=0, column=0, columnspan=3, sticky="w")
    return kopf


class Hauptfenster:
    """Ein Fenster, vier Seiten, ein gemeinsamer Fuß mit „Beenden“.

    - Start: „Das Programm startet“, bis der Server lauscht.
    - Domain: beim ersten Start, sonst über „Ändern“ auf der Anmeldeseite.
    - Anmeldung: Domain, Benutzername und Passwort.
    - Sitzung: wer angemeldet ist, der Ordner der Mappen und „Seite öffnen“.

    Die Domain lässt sich nur auf der Anmeldeseite ändern, also nur abgemeldet:
    der gehaltene IServ-Client meldet sich bei ihr selbsttätig neu an
    (app/sitzung.py). Der Server weist eine Änderung im angemeldeten Zustand
    ohnehin ab (app/api/seite.py); das Fenster bietet sie dort nur nicht an.
    """

    def __init__(self, steuerung: Fenstersteuerung | None = None, *,
                 version: str = "", programmordner: Path | None = None) -> None:
        # Ohne Steuerung läuft der Server noch nicht: das Fenster zeigt dann
        # "Das Programm startet", bis bereit() oder startfehler() kommt.
        self._steuerung = steuerung
        self.wurzel = tk.Tk()
        self.wurzel.title(_TITEL)
        self.wurzel.minsize(520, 360)
        self.wurzel.protocol("WM_DELETE_WINDOW", self._beenden)
        stil = ttk.Style(self.wurzel)
        stil.configure("Ueberschrift.TLabel", font=_schrift(groesse=12, fett=True))
        stil.configure("Fett.TLabel", font=_schrift(fett=True))

        self._version = version
        self._benutzer = tk.StringVar()
        self._passwort = tk.StringVar()
        self._server = tk.StringVar()
        self._angemeldet = False
        self._timer: str | None = None
        self._ladetimer: str | None = None
        self._ladepunkte = 0
        self._werte: dict[str, Any] = {}
        self._erststart = False
        # Nur im Produktivmodus gesetzt (app/aktualisierung.py): dann gibt es
        # "Updates prüfen" und die stille Prüfung beim Start.
        self._programmordner = programmordner
        self._pruefung: Hintergrund[aktualisierung.Pruefung] | None = None
        self._update_dialog: UpdateDialog | None = None
        #: Gesetzt, wenn das Fenster für ein Update zugeht (app/start.py).
        self.neustart: aktualisierung.Auftrag | None = None

        # Der Fuß wird zuerst gepackt, damit er beim Verkleinern nicht als
        # Erstes aus dem Fenster fällt: "Beenden" muss immer erreichbar sein.
        self._baue_fuss()
        self._seiten = ttk.Frame(self.wurzel)
        self._seiten.pack(side="top", fill="both", expand=True)
        self._startseite = ttk.Frame(self._seiten, padding=_RAND)
        self._domainseite = ttk.Frame(self._seiten, padding=_RAND)
        self._anmeldeseite = ttk.Frame(self._seiten, padding=_RAND)
        self._sitzungsseite = ttk.Frame(self._seiten, padding=_RAND)
        self._seite: ttk.Frame = self._startseite
        self._baue_startseite()
        self._baue_domainseite()
        self._baue_anmeldeseite()
        self._baue_sitzungsseite()
        self._zeige(self._startseite)

        if steuerung is None:
            self._zeige_ladehinweis()
        else:
            self.bereit(steuerung)

    # ── Start ────────────────────────────────────────────────────────────────

    @property
    def steuerung(self) -> Fenstersteuerung:
        # Jeder Weg hierher geht über einen Knopf oder den Statustakt, und
        # beide gibt es erst nach bereit().
        if self._steuerung is None:
            raise RuntimeError("Das Fenster ist noch nicht bereit.")
        return self._steuerung

    def bereit(self, steuerung: Fenstersteuerung) -> None:
        """Der Server lauscht: Einstellungen und Anmeldestand holen, Seite wählen."""
        self._steuerung = steuerung
        self._stoppe_ladehinweis()
        self._lade_einstellungen()
        self._aktualisiere_status()
        if self.steuerung.einrichtungsschritt(self._werte) == "domain":
            self._zeige_domainseite(erststart=True)
        else:
            self._zeige_anmeldestand()
        if self._programmordner is not None:
            ergebnis = aktualisierung.letztes_ergebnis()
            if ergebnis is not None:
                ok, text = ergebnis
                self._melde(text, fehler=not ok)
            # Still: gemeldet wird nur, wenn es ein Update gibt.
            self._pruefe_updates(still=True)

    def startfehler(self, text: str) -> None:
        """Der Start ist gescheitert. Bedienbar bleibt nur "Beenden"."""
        self._stoppe_ladehinweis()
        self._zeile_start.configure(text="Das Programm konnte nicht starten.")
        self._melde(text, fehler=True)

    def _zeige_ladehinweis(self) -> None:
        # Die wandernden Punkte zeigen, dass noch etwas passiert - ein
        # stehender Text sähe nach wenigen Sekunden aus wie ein Hänger.
        self._ladepunkte = self._ladepunkte % 3 + 1
        self._zeile_start.configure(
            text="Das Programm startet, bitte einen Moment warten" + "." * self._ladepunkte)
        self._ladetimer = self.wurzel.after(400, self._zeige_ladehinweis)

    def _stoppe_ladehinweis(self) -> None:
        if self._ladetimer is not None:
            self.wurzel.after_cancel(self._ladetimer)
            self._ladetimer = None

    # ── Aufbau ───────────────────────────────────────────────────────────────

    def _baue_fuss(self) -> None:
        fuss = ttk.Frame(self.wurzel, padding=(_RAND, 0, _RAND, _RAND))
        fuss.pack(side="bottom", fill="x")
        fuss.columnconfigure(0, weight=1)
        self._zeile_meldung = ttk.Label(fuss, text="", wraplength=490, justify="left",
                                        foreground=_ROT)
        self._zeile_meldung.grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 8))
        ttk.Separator(fuss).grid(row=1, column=0, columnspan=3, sticky="ew", pady=(0, 8))
        ttk.Label(fuss, text=f"Version {self._version}" if self._version else "",
                  foreground=_GRAU).grid(row=2, column=0, sticky="w")
        self._knopf_update: ttk.Button | None = None
        if self._programmordner is not None:
            self._knopf_update = ttk.Button(fuss, text="Updates prüfen",
                                            command=self._pruefe_updates)
            self._knopf_update.grid(row=2, column=1, sticky="e", padx=(0, 8))
        self._knopf_beenden = ttk.Button(fuss, text="Beenden", command=self._beenden)
        self._knopf_beenden.grid(row=2, column=2, sticky="e")

    def _baue_startseite(self) -> None:
        rahmen = self._startseite
        _ueberschrift(rahmen)
        self._zeile_start = ttk.Label(rahmen, text="", wraplength=490, justify="left")
        self._zeile_start.grid(row=1, column=0, sticky="w", pady=(_RAND, 0))

    def _baue_domainseite(self) -> None:
        """Nur die Domain der Schule: beim ersten Start und zum Ändern."""
        rahmen = self._domainseite
        rahmen.columnconfigure(0, weight=1)
        self._kopf_domain = _ueberschrift(rahmen, "Willkommen")
        self._text_domain = ttk.Label(rahmen, wraplength=490, justify="left", text="")
        self._text_domain.grid(row=1, column=0, sticky="w", pady=(8, 0))
        self._feld_domain = ttk.Entry(rahmen, textvariable=self._server)
        self._feld_domain.grid(row=2, column=0, sticky="ew", pady=(_RAND, 0))
        self._feld_domain.bind("<Return>", lambda _ereignis: self._speichere_domain())
        ttk.Label(rahmen, text=_HINWEIS_DOMAIN, foreground=_GRAU).grid(
            row=3, column=0, sticky="w")
        knoepfe = ttk.Frame(rahmen)
        knoepfe.grid(row=4, column=0, sticky="w", pady=(_RAND, 0))
        self._knopf_domain = ttk.Button(knoepfe, text="Weiter", command=self._speichere_domain)
        self._knopf_domain.grid(row=0, column=0, sticky="w")
        self._knopf_domain_zurueck = ttk.Button(knoepfe, text="Zurück",
                                                command=self._domain_zurueck)
        self._knopf_domain_zurueck.grid(row=0, column=1, sticky="w", padx=(8, 0))

    def _baue_anmeldeseite(self) -> None:
        rahmen = self._anmeldeseite
        rahmen.columnconfigure(1, weight=1)
        _ueberschrift(rahmen)

        self._zeile_server = ttk.Label(rahmen, text="IServ: —")
        self._zeile_server.grid(row=1, column=0, columnspan=2, sticky="w", pady=(_RAND, 0))
        ttk.Button(rahmen, text="Ändern…",
                   command=lambda: self._zeige_domainseite(erststart=False)).grid(
            row=1, column=2, sticky="e", pady=(_RAND, 0))

        ttk.Separator(rahmen).grid(row=2, column=0, columnspan=3, sticky="ew", pady=_RAND)

        ttk.Label(rahmen, text="IServ-Benutzername").grid(row=3, column=0, sticky="w")
        self._feld_benutzer = ttk.Entry(rahmen, textvariable=self._benutzer)
        self._feld_benutzer.grid(row=3, column=1, columnspan=2, sticky="ew", padx=(8, 0))
        ttk.Label(rahmen, text="Passwort").grid(row=4, column=0, sticky="w", pady=(4, 0))
        self._feld_passwort = ttk.Entry(rahmen, textvariable=self._passwort, show="•")
        self._feld_passwort.grid(row=4, column=1, columnspan=2, sticky="ew",
                                 padx=(8, 0), pady=(4, 0))
        self._feld_passwort.bind("<Return>", lambda _ereignis: self._anmelden())
        self._feld_benutzer.bind("<Return>", lambda _ereignis: self._feld_passwort.focus_set())

        self._knopf_anmelden = ttk.Button(rahmen, text="Anmelden", command=self._anmelden)
        self._knopf_anmelden.grid(row=5, column=1, sticky="w", padx=(8, 0), pady=(8, 0))

    def _baue_sitzungsseite(self) -> None:
        rahmen = self._sitzungsseite
        rahmen.columnconfigure(0, weight=1)
        _ueberschrift(rahmen)

        self._zeile_angemeldet = ttk.Label(rahmen, text="")
        self._zeile_angemeldet.grid(row=1, column=0, sticky="w", pady=(_RAND, 0))
        self._knopf_abmelden = ttk.Button(rahmen, text="Abmelden", command=self._abmelden)
        self._knopf_abmelden.grid(row=1, column=1, sticky="e", pady=(_RAND, 0))
        self._zeile_restzeit = ttk.Label(rahmen, text="", foreground=_GRAU)
        self._zeile_restzeit.grid(row=2, column=0, columnspan=2, sticky="w")

        ttk.Separator(rahmen).grid(row=3, column=0, columnspan=2, sticky="ew", pady=_RAND)

        ttk.Label(rahmen, text="Ordner der Mappen").grid(row=4, column=0, sticky="w")
        self._knopf_ordner = ttk.Button(rahmen, text="Ordner wählen…",
                                        command=self._waehle_iserv_ordner)
        self._knopf_ordner.grid(row=4, column=1, rowspan=2, sticky="ne")
        self._zeile_ordner = ttk.Label(rahmen, text="—", wraplength=360, justify="left",
                                       style="Fett.TLabel")
        self._zeile_ordner.grid(row=5, column=0, sticky="w", pady=(2, 0))
        self._zeile_mappe = ttk.Label(rahmen, text="", wraplength=490, justify="left",
                                      foreground=_GRAU)
        self._zeile_mappe.grid(row=6, column=0, columnspan=2, sticky="w", pady=(2, 0))

        ttk.Separator(rahmen).grid(row=7, column=0, columnspan=2, sticky="ew", pady=_RAND)

        self._knopf_seite = ttk.Button(rahmen, text="Seite öffnen", command=self._seite_oeffnen)
        self._knopf_seite.grid(row=8, column=0, sticky="w")

    def _zeige(self, seite: ttk.Frame) -> None:
        for rahmen in (self._startseite, self._domainseite, self._anmeldeseite,
                       self._sitzungsseite):
            rahmen.pack_forget()
        seite.pack(fill="both", expand=True)
        self._seite = seite

    def _zeige_anmeldestand(self) -> None:
        """Die Anmeldeseite oder, wenn jemand angemeldet ist, die Sitzungsseite."""
        if self._angemeldet:
            self._zeige(self._sitzungsseite)
        else:
            self._zeige(self._anmeldeseite)
            (self._feld_passwort if self._benutzer.get() else self._feld_benutzer).focus_set()

    def _zeige_domainseite(self, *, erststart: bool) -> None:
        self._melde("", fehler=False)
        self._erststart = erststart
        if erststart:
            self._kopf_domain.configure(text="Willkommen")
            self._text_domain.configure(
                text="Bitte zuerst die IServ-Adresse der Schule eingeben. Sie wird "
                     "gespeichert und lässt sich später auf der Anmeldeseite ändern.")
            self._knopf_domain.configure(text="Weiter")
            self._knopf_domain_zurueck.grid_remove()
        else:
            self._kopf_domain.configure(text="IServ-Adresse ändern")
            self._text_domain.configure(
                text="Die IServ-Adresse der Schule. Sie muss normalerweise nie "
                     "geändert werden.")
            self._knopf_domain.configure(text="Speichern")
            self._knopf_domain_zurueck.grid()
        self._zeige(self._domainseite)
        self._feld_domain.focus_set()
        self._feld_domain.icursor("end")

    # ── Knöpfe ───────────────────────────────────────────────────────────────

    def _melde(self, text: str, *, fehler: bool) -> None:
        self._zeile_meldung.configure(text=text, foreground=_ROT if fehler else _GRUEN)

    def _anmelden(self) -> None:
        benutzer, passwort = self._benutzer.get(), self._passwort.get()
        seite_war_offen = self.steuerung.seite_geoeffnet
        try:
            self.steuerung.anmelden(benutzer, passwort)
        except FensterFehler as exc:
            self._melde(str(exc), fehler=True)
            return
        finally:
            # Das Passwort verlässt das Fenster nach dieser einen Anfrage: Feld
            # leeren *und* die Variable überschreiben. Gehalten wird es nur im
            # Server (IServ-Client und WebDAV-Verbindung), siehe app/sitzung.py.
            self._passwort.set("")
            self._feld_passwort.delete(0, "end")
            del passwort
        if self.steuerung.seite_geoeffnet and not seite_war_offen:
            self._melde("Die Seite wurde im Browser geöffnet.", fehler=False)
        else:
            self._melde("", fehler=False)
        self._aktualisiere_status()
        self._lade_einstellungen()
        self._zeige_anmeldestand()
        schritt = self.steuerung.einrichtungsschritt(self._werte)
        if schritt == "ordner":
            # Erste Anmeldung ohne Ordner: gleich fragen, wo gespeichert wird.
            self._waehle_iserv_ordner(
                einleitung="Bitte den Ordner im IServ wählen, in dem die Mappen liegen "
                           "und gespeichert werden.")
        elif schritt == "kennung" and self._werte.get("webdav_ordner"):
            # Ein Ordner von vor 2026-12-09 ohne Kennungsdatei: einmal bestätigen.
            self._waehle_iserv_ordner(
                einleitung="Der eingestellte Ordner ist noch nicht als Ordner des Dashboards "
                           "gekennzeichnet. Bitte ihn (oder einen anderen) wählen und die "
                           "Frage mit „Ja“ beantworten.")

    def _abmelden(self) -> None:
        try:
            self._melde(self.steuerung.abmelden(), fehler=False)
        except FensterFehler as exc:
            self._melde(str(exc), fehler=True)
        # Vor dem Statustakt, damit er das nicht als abgelaufene Anmeldung meldet.
        self._angemeldet = False
        self._aktualisiere_status()
        self._lade_einstellungen()
        self._zeige_anmeldestand()

    def _seite_oeffnen(self) -> None:
        self.steuerung.seite_oeffnen()
        self._melde("Die Seite wurde im Browser geöffnet.", fehler=False)

    def _beenden(self) -> None:
        if not messagebox.askokcancel(
            "Beenden",
            "Das Dashboard beenden? Gespeicherte Änderungen bleiben erhalten.",
            parent=self.wurzel,
        ):
            return
        # Ohne Steuerung läuft noch kein Server; app/start.py räumt einen
        # halb gestarteten nach dem Schließen selbst ab.
        if self._steuerung is not None:
            try:
                self.steuerung.beenden()
            except FensterFehler:
                # Der Server antwortet nicht mehr - dann ist er auch nicht mehr
                # da. Das Fenster offen zu lassen, wäre die falsche Folgerung.
                pass
        self._stoppe_ladehinweis()
        if self._timer is not None:
            self.wurzel.after_cancel(self._timer)
            self._timer = None
        self.wurzel.destroy()

    # ── Updates ──────────────────────────────────────────────────────────────

    def _pruefe_updates(self, still: bool = False) -> None:
        """Fragt GitHub im Hintergrund; das Ergebnis kommt in einem eigenen Fenster.

        ``still`` (beim Start): ein Fenster nur, wenn es ein Update gibt - kein
        "auf dem neuesten Stand", kein Fehler ohne Netz.
        """
        wurzel = self._programmordner
        if wurzel is None or self._pruefung is not None or self._update_dialog is not None:
            return
        if self._knopf_update is not None:
            self._knopf_update.configure(state="disabled")
        pruefung = Hintergrund(lambda _melde: aktualisierung.pruefe(wurzel))
        self._pruefung = pruefung

        def _warte() -> None:
            erledigt = pruefung.ergebnis()
            if erledigt is None:
                self.wurzel.after(_TAKT_HINTERGRUND_MS, _warte)
                return
            self._pruefung = None
            if self._knopf_update is not None:
                self._knopf_update.configure(state="normal")
            if erledigt.wert is not None and erledigt.wert.neu:
                self._zeige_update_dialog(erledigt.wert, _FRAGE_UPDATE)
            elif still:
                return
            elif erledigt.wert is not None:
                self._zeige_update_dialog(None, erledigt.wert.text)
            else:
                self._zeige_update_dialog(
                    None, f"Ob es ein Update gibt, ließ sich nicht prüfen.\n\n{erledigt.fehler}")

        self.wurzel.after(_TAKT_HINTERGRUND_MS, _warte)

    def _zeige_update_dialog(self, pruefung: aktualisierung.Pruefung | None, text: str) -> None:
        if self._update_dialog is not None or self._programmordner is None:
            return

        def geschlossen() -> None:
            self._update_dialog = None

        self._update_dialog = UpdateDialog(self.wurzel, self._programmordner, pruefung, text,
                                           neustarten=self._neustarten, geschlossen=geschlossen)

    def _neustarten(self, auftrag: aktualisierung.Auftrag) -> None:
        """Die neue Fassung liegt bereit: Server beenden, Fenster zu, Helfer übernimmt."""
        self.neustart = auftrag
        # Der Dialog hält dieses Fenster über seine Rückrufe; ohne das Lösen
        # räumte Pythons Zyklensammler beide später in irgendeinem Thread ab,
        # und Tk-Variablen vertragen das nur auf dem Hauptthread.
        self._update_dialog = None
        if self._steuerung is not None:
            try:
                self.steuerung.beenden()
            except FensterFehler:
                pass
        self._stoppe_ladehinweis()
        if self._timer is not None:
            self.wurzel.after_cancel(self._timer)
            self._timer = None
        self.wurzel.destroy()

    def _waehle_iserv_ordner(self, einleitung: str = "") -> None:
        if not self._angemeldet:
            self._melde("Für die Ordner im IServ bitte zuerst anmelden.", fehler=True)
            return

        def gewaehlt(zeile: str) -> None:
            self._melde(zeile, fehler=False)
            self._lade_einstellungen()

        IservOrdnerDialog(self.wurzel, self.steuerung, gewaehlt, einleitung=einleitung,
                          aktuell=str(self._werte.get("webdav_ordner") or ""),
                          lokal_aktuell=str(self._werte.get("ordner") or ""))

    def _speichere_domain(self) -> None:
        try:
            zeile = self.steuerung.speichere_domain(self._server.get())
        except FensterFehler as exc:
            self._melde(str(exc), fehler=True)
            return
        self._melde("" if self._erststart else zeile, fehler=False)
        self._lade_einstellungen()
        self._zeige_anmeldestand()

    def _domain_zurueck(self) -> None:
        """Verwirft die Eingabe: im Feld steht wieder die gespeicherte Domain."""
        self._melde("", fehler=False)
        self._server.set(str(self._werte.get("server") or ""))
        self._zeige_anmeldestand()

    # ── Anzeige ──────────────────────────────────────────────────────────────

    def _lade_einstellungen(self) -> None:
        """Holt Server, Ordner und gefundene Mappe und belegt die Seiten vor."""
        try:
            werte: dict[str, Any] = self.steuerung.einstellungen()
        except FensterFehler as exc:
            self._melde(str(exc), fehler=True)
            return
        self._werte = werte
        self._server.set(str(werte.get("server") or ""))
        self._zeile_server.configure(text=f"IServ: {werte.get('server') or '—'}")
        self._zeile_ordner.configure(text=self.steuerung.ortzeile(werte))
        self._zeile_mappe.configure(
            text=f"Bestandsmappe: {self.steuerung.mappenzeile(werte, angemeldet=self._angemeldet)}")

    def _aktualisiere_status(self) -> None:
        """Fragt den Anmeldestand und plant die nächste Abfrage.

        Der Takt macht das Verfallen sichtbar, ohne es zu verhindern:
        ``GET /api/anmeldung`` gilt ausdrücklich nicht als Benutzung (siehe
        ``app/api/abruf.py``), sonst liefe das Zeitschloss nie ab. Verfällt die
        Anmeldung, wechselt das Fenster selbst zurück auf die Anmeldeseite.
        """
        if self._timer is not None:
            # Auch nach dem Anmelden aufgerufen: ohne das liefe danach ein
            # zweiter Takt neben dem ersten her.
            self.wurzel.after_cancel(self._timer)
            self._timer = None
        try:
            status = self.steuerung.anmeldestatus()
        except FensterFehler as exc:
            self._melde(str(exc), fehler=True)
        else:
            war_angemeldet = self._angemeldet
            self._angemeldet = bool(status.get("angemeldet"))
            self._zeile_angemeldet.configure(text=self.steuerung.anmeldezeile(status))
            self._zeile_restzeit.configure(text=self.steuerung.restzeile(status))
            if war_angemeldet and not self._angemeldet:
                self._melde("Die Anmeldung ist abgelaufen. Bitte neu anmelden.", fehler=True)
            ziel = self._sitzungsseite if self._angemeldet else self._anmeldeseite
            # Nur beim Wechsel: sonst spränge der Fokus alle 15 s ins Passwortfeld.
            if self._seite in (self._anmeldeseite, self._sitzungsseite) and self._seite is not ziel:
                self._zeige_anmeldestand()
        self._timer = self.wurzel.after(STATUS_TAKT_MS, self._aktualisiere_status)

    def laufen(self) -> None:
        self.wurzel.mainloop()


class IservOrdnerDialog:
    """Der Ordnerbrowser für das WebDAV von IServ: ein Baum, der beim Aufklappen nachlädt.

    Oben stehen nur „Eigene Dateien“ (``Files``) und „Gruppen“ (``Groups``);
    welche Ordner wählbar sind und wo ein neuer angelegt werden darf, sagt der
    Server (``app/api/iserv_ordner.py``).

    Das Zahnrad rechts oben führt zum Ausweg für einen Ordner auf diesem Rechner
    (Netzlaufwerk). Er steht bewusst nur hier, klein und an der Seite: der
    Regelfall ist der IServ-Ordner.
    """

    _PLATZHALTER = "…"

    def __init__(self, eltern: tk.Tk, steuerung: Fenstersteuerung,
                 gewaehlt: Callable[[str], None], *, einleitung: str = "",
                 aktuell: str = "", lokal_aktuell: str = "") -> None:
        self._steuerung = steuerung
        self._gewaehlt = gewaehlt
        self._infos: dict[str, dict[str, Any]] = {}
        self._lokal_aktuell = lokal_aktuell

        self.fenster = tk.Toplevel(eltern)
        self.fenster.title("Ordner im IServ wählen")
        self.fenster.minsize(460, 420)
        self.fenster.transient(eltern)
        rahmen = ttk.Frame(self.fenster, padding=_RAND)
        rahmen.pack(fill="both", expand=True)
        rahmen.columnconfigure(0, weight=1)
        rahmen.rowconfigure(1, weight=1)

        kopf = ttk.Frame(rahmen)
        kopf.grid(row=0, column=0, columnspan=2, sticky="ew")
        kopf.columnconfigure(0, weight=1)
        ttk.Label(kopf, wraplength=400, justify="left",
                  text=einleitung or "Den Ordner wählen, in dem die Mappen liegen.").grid(
            row=0, column=0, sticky="w")
        # Ein Knopf, der ein Menü aufklappt, statt eines ttk.Menubutton: der
        # trägt einen Aufklapppfeil und sieht damit aus wie eine Auswahlliste.
        self._zahnrad_menue = tk.Menu(self.fenster, tearoff=False)
        self._zahnrad_menue.add_command(label="Ordner auf diesem Rechner wählen…",
                                        command=self._waehle_lokalen_ordner)
        self._zahnrad = ttk.Button(kopf, text="⚙", width=3, command=self._zeige_zahnradmenue)
        self._zahnrad.grid(row=0, column=1, sticky="ne", padx=(8, 0))
        self._baum = ttk.Treeview(rahmen, show="tree", selectmode="browse")
        self._baum.grid(row=1, column=0, sticky="nsew", pady=(8, 0))
        leiste = ttk.Scrollbar(rahmen, orient="vertical", command=self._baum.yview)
        leiste.grid(row=1, column=1, sticky="ns", pady=(8, 0))
        self._baum.configure(yscrollcommand=leiste.set)
        self._baum.bind("<<TreeviewOpen>>", self._aufgeklappt)
        self._baum.bind("<<TreeviewSelect>>", self._ausgewaehlt)

        self._zeile_mappe = ttk.Label(rahmen, text="", wraplength=430, justify="left")
        self._zeile_mappe.grid(row=2, column=0, columnspan=2, sticky="w", pady=(8, 0))
        self._zeile_fehler = ttk.Label(rahmen, text="", wraplength=430, justify="left",
                                       foreground="#a11")
        self._zeile_fehler.grid(row=3, column=0, columnspan=2, sticky="w")

        fuss = ttk.Frame(rahmen)
        fuss.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(_RAND, 0))
        fuss.columnconfigure(1, weight=1)
        self._knopf_neu = ttk.Button(fuss, text="Neuer Ordner…", command=self._neuer_ordner,
                                     state="disabled")
        self._knopf_neu.grid(row=0, column=0, sticky="w")
        self._knopf_waehlen = ttk.Button(fuss, text="Auswählen", command=self._waehlen,
                                         state="disabled")
        self._knopf_waehlen.grid(row=0, column=2, sticky="e")
        ttk.Button(fuss, text="Abbrechen", command=self.fenster.destroy).grid(
            row=0, column=3, sticky="e", padx=(8, 0))

        self._lade_kinder("")
        self._oeffne_bis(aktuell)
        self.fenster.grab_set()

    def _fehler(self, text: str) -> None:
        self._zeile_fehler.configure(text=text)

    def _info(self, pfad: str, *, neu: bool = False) -> dict[str, Any] | None:
        if neu or pfad not in self._infos:
            try:
                self._infos[pfad] = self._steuerung.iserv_ordner(pfad)
            except FensterFehler as exc:
                self._fehler(str(exc))
                return None
        return self._infos[pfad]

    def _lade_kinder(self, pfad: str, *, neu: bool = False) -> None:
        info = self._info(pfad, neu=neu)
        if info is None:
            return
        for kind in self._baum.get_children(pfad):
            self._baum.delete(kind)
        for ordner in info.get("ordner", []):
            knoten = self._baum.insert(pfad, "end", iid=ordner["pfad"],
                                       text=ordner.get("titel") or ordner["name"])
            # Platzhalter, damit der Knoten ein Aufklapp-Dreieck bekommt; die
            # echten Unterordner kommen erst beim Aufklappen.
            self._baum.insert(knoten, "end", iid=f"{knoten}/{self._PLATZHALTER}",
                              text=self._PLATZHALTER)

    def _aufgeklappt(self, _ereignis: object) -> None:
        pfad = self._baum.focus()
        kinder = self._baum.get_children(pfad)
        if len(kinder) == 1 and kinder[0].endswith(self._PLATZHALTER):
            self._lade_kinder(pfad)

    def _oeffne_bis(self, pfad: str) -> None:
        """Klappt den Baum bis zum eingestellten Ordner auf und markiert ihn."""
        teile = [t for t in pfad.split("/") if t]
        for ende in range(1, len(teile) + 1):
            knoten = "/".join(teile[:ende])
            if not self._baum.exists(knoten):
                return
            if ende < len(teile):
                self._lade_kinder(knoten)
                self._baum.item(knoten, open=True)
        if teile:
            self._baum.selection_set(pfad)
            self._baum.see(pfad)

    def _ausgewaehlt(self, _ereignis: object) -> None:
        pfad = self._baum.focus() or (self._baum.selection() or ("",))[0]
        if not pfad or pfad.endswith(self._PLATZHALTER):
            return
        self._fehler("")
        info = self._info(pfad)
        if info is None:
            return
        jahre = info.get("jahre") or []
        if not info.get("waehlbar"):
            self._zeile_mappe.configure(text="Diesen Ordner bitte aufklappen und einen darin wählen.")
        elif info.get("dashboard"):
            text = "Ordner des Dashboards"
            if jahre:
                text += f" (Schuljahre: {', '.join(jahre)})"
            self._zeile_mappe.configure(text=text + ".")
        elif info.get("jahresordner"):
            self._zeile_mappe.configure(
                text="Das ist der Ordner eines Schuljahrs. Bitte den Ordner darüber wählen.")
        else:
            self._zeile_mappe.configure(
                text="Noch kein Ordner des Dashboards - beim Wählen fragt das Programm nach.")
        self._knopf_waehlen.configure(state="normal" if info.get("waehlbar") else "disabled")
        self._knopf_neu.configure(state="normal" if info.get("anlegen") else "disabled")

    def _neuer_ordner(self) -> None:
        eltern = self._baum.focus()
        name = simpledialog.askstring("Neuer Ordner", f"Name des neuen Ordners in {eltern}:",
                                      parent=self.fenster)
        if not name:
            return
        try:
            neu = self._steuerung.lege_iserv_ordner_an(eltern, name)
        except FensterFehler as exc:
            self._fehler(str(exc))
            return
        self._lade_kinder(eltern, neu=True)
        self._baum.item(eltern, open=True)
        if self._baum.exists(neu):
            self._baum.selection_set(neu)
            self._baum.focus(neu)
            self._baum.see(neu)

    def _zeige_zahnradmenue(self) -> None:
        self._zahnrad_menue.tk_popup(
            self._zahnrad.winfo_rootx(),
            self._zahnrad.winfo_rooty() + self._zahnrad.winfo_height())

    def _waehle_lokalen_ordner(self) -> None:
        """Ein Ordner auf diesem Rechner (Netzlaufwerk) statt im IServ."""
        ordner = filedialog.askdirectory(
            parent=self.fenster,
            title="Ordner auf diesem Rechner wählen",
            initialdir=self._lokal_aktuell or None,
            mustexist=True,
        )
        if ordner:
            self._speichere_und_schliesse(
                lambda ja: self._steuerung.speichere_lokalen_ordner(ordner, kennzeichnen=ja))

    def _waehlen(self) -> None:
        pfad = self._baum.focus()
        self._speichere_und_schliesse(
            lambda ja: self._steuerung.waehle_iserv_ordner(pfad, kennzeichnen=ja))

    def _speichere_und_schliesse(self, speichern: Callable[[bool], str]) -> None:
        try:
            zeile = mit_rueckfrage(self.fenster, speichern)
        except FensterFehler as exc:
            self._fehler(str(exc))
            return
        if zeile is None:
            return
        self.fenster.destroy()
        self._gewaehlt(zeile)


class UpdateDialog:
    """Das Ergebnis von „Updates prüfen“ und, wenn es eines gibt, die Frage danach.

    Bei „Jetzt aktualisieren“ lädt der Dialog die neue Fassung im Hintergrund
    (``aktualisierung.vorbereiten``) und zeigt, wie weit es ist. Scheitert das,
    steht der Grund im Dialog, und das Programm läuft unverändert weiter.
    """

    def __init__(self, eltern: tk.Tk, programmordner: Path,
                 pruefung: aktualisierung.Pruefung | None, text: str, *,
                 neustarten: Callable[[aktualisierung.Auftrag], None],
                 geschlossen: Callable[[], None]) -> None:
        self._wurzel = programmordner
        self._pruefung = pruefung
        self._neustarten = neustarten
        self._geschlossen = geschlossen
        self._laeuft = False

        self.fenster = tk.Toplevel(eltern)
        self.fenster.title("Updates")
        self.fenster.minsize(420, 160)
        self.fenster.transient(eltern)
        self.fenster.protocol("WM_DELETE_WINDOW", self._schliessen)
        rahmen = ttk.Frame(self.fenster, padding=_RAND)
        rahmen.pack(fill="both", expand=True)
        rahmen.columnconfigure(0, weight=1)
        self._zeile_text = ttk.Label(rahmen, text=text, wraplength=400, justify="left")
        self._zeile_text.grid(row=0, column=0, sticky="w")
        self._zeile_stand = ttk.Label(rahmen, text="", wraplength=400, justify="left",
                                      foreground=_GRAU)
        self._zeile_stand.grid(row=1, column=0, sticky="w", pady=(8, 0))

        knoepfe = ttk.Frame(rahmen)
        knoepfe.grid(row=2, column=0, sticky="e", pady=(_RAND, 0))
        self._knopf_ja: ttk.Button | None = None
        if pruefung is not None and pruefung.neu:
            self._knopf_ja = ttk.Button(knoepfe, text="Jetzt aktualisieren und neu starten",
                                        command=self._aktualisieren)
            self._knopf_ja.grid(row=0, column=0, padx=(0, 8))
            self._knopf_nein = ttk.Button(knoepfe, text="Später", command=self._schliessen)
        else:
            self._knopf_nein = ttk.Button(knoepfe, text="OK", command=self._schliessen)
        self._knopf_nein.grid(row=0, column=1)
        (self._knopf_ja or self._knopf_nein).focus_set()
        self.fenster.grab_set()

    def _schliessen(self) -> None:
        if self._laeuft:
            return  # mitten im Laden: erst das Ergebnis abwarten
        self.fenster.destroy()
        self._geschlossen()

    def _aktualisieren(self) -> None:
        pruefung = self._pruefung
        if pruefung is None:
            return
        self._laeuft = True
        for knopf in (self._knopf_ja, self._knopf_nein):
            if knopf is not None:
                knopf.configure(state="disabled")
        self._zeile_text.configure(text="Die neue Version wird geladen. Das kann ein paar "
                                        "Minuten dauern; bitte das Fenster offen lassen.")
        wurzel = self._wurzel
        lauf = Hintergrund(lambda melde: aktualisierung.vorbereiten(
            wurzel, pruefung.entfernt, melde=melde))

        def _warte() -> None:
            for meldung in lauf.meldungen():
                self._zeile_stand.configure(text=meldung)
            erledigt = lauf.ergebnis()
            if erledigt is None:
                self.fenster.after(_TAKT_HINTERGRUND_MS, _warte)
                return
            self._laeuft = False
            if erledigt.wert is not None:
                self._zeile_text.configure(text="Das Programm startet jetzt neu …")
                self.fenster.update_idletasks()
                self._neustarten(erledigt.wert)
                return
            self._zeile_text.configure(
                text="Das Update ist gescheitert. Das Programm läuft unverändert weiter."
                     f"\n\n{erledigt.fehler}", foreground=_ROT)
            self._zeile_stand.configure(text="")
            if self._knopf_ja is not None:
                self._knopf_ja.grid_remove()
            self._knopf_nein.configure(text="Schließen", state="normal")

        self.fenster.after(_TAKT_HINTERGRUND_MS, _warte)
