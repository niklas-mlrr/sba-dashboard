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
from collections.abc import Callable
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import Any

from .fenster import STATUS_TAKT_MS, FensterFehler, Fenstersteuerung, Rueckfrage

_RAND = 12

# Die Domain gehört zur Anmeldung: der gehaltene IServ-Client meldet sich bei
# ihr selbsttätig neu an (app/sitzung.py). Deshalb sperrt das Fenster das Feld,
# solange jemand angemeldet ist - und sagt auch, warum. Der Server weist eine
# Änderung im angemeldeten Zustand ohnehin ab (app/api/seite.py); die Sperre
# hier erspart nur den Weg über die Fehlermeldung.
_HINWEIS_DOMAIN = "ohne https://, zum Beispiel meine-schule.de"
_HINWEIS_DOMAIN_GESPERRT = (
    "Änderbar nur im abgemeldeten Zustand - bitte zuerst abmelden."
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


class Hauptfenster:
    """Ein Fenster mit drei Ansichten: die Domain beim ersten Start, die Bedienung
    und (hinterm Zahnrad) die Einstellungen."""

    def __init__(self, steuerung: Fenstersteuerung | None = None, *,
                 version: str = "") -> None:
        # Ohne Steuerung läuft der Server noch nicht: das Fenster zeigt dann
        # "Das Programm startet", bis bereit() oder startfehler() kommt.
        self._steuerung = steuerung
        self.wurzel = tk.Tk()
        self.wurzel.title("Schulbuchausleihe — Bestand")
        self.wurzel.minsize(520, 360)
        self.wurzel.protocol("WM_DELETE_WINDOW", self._beenden)

        self._version = version
        self._benutzer = tk.StringVar()
        self._passwort = tk.StringVar()
        self._server = tk.StringVar()
        self._ordner = tk.StringVar()
        self._angemeldet = False
        self._timer: str | None = None
        self._ladetimer: str | None = None
        self._ladepunkte = 0

        self._ersteinrichtung = ttk.Frame(self.wurzel, padding=_RAND)
        self._bedienung = ttk.Frame(self.wurzel, padding=_RAND)
        self._einstellungen = ttk.Frame(self.wurzel, padding=_RAND)
        self._werte: dict[str, Any] = {}
        self._baue_ersteinrichtung()
        self._baue_bedienung()
        self._baue_einstellungen()
        self._zeige(self._bedienung)

        if steuerung is None:
            self._setze_bedienbar(False)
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
        """Der Server lauscht: Knöpfe frei, Einstellungen und Anmeldestand holen."""
        self._steuerung = steuerung
        self._stoppe_ladehinweis()
        self._zeile_status.configure(text="")
        self._setze_bedienbar(True)
        self._lade_einstellungen()
        self._aktualisiere_status()
        if self.steuerung.einrichtungsschritt(self._werte) == "domain":
            self._zeige(self._ersteinrichtung)
            self._feld_erstdomain.focus_set()
        else:
            self._feld_benutzer.focus_set()

    def startfehler(self, text: str) -> None:
        """Der Start ist gescheitert. Bedienbar bleibt nur "Beenden"."""
        self._stoppe_ladehinweis()
        self._zeile_status.configure(text="Das Programm konnte nicht starten.")
        self._melde(text, fehler=True)

    def _setze_bedienbar(self, bedienbar: bool) -> None:
        zustand = "normal" if bedienbar else "disabled"
        for knopf in (self._knopf_anmelden, self._knopf_seite, self._knopf_zahnrad,
                      self._knopf_ordner, self._feld_benutzer, self._feld_passwort):
            knopf.configure(state=zustand)

    def _zeige_ladehinweis(self) -> None:
        # Die wandernden Punkte zeigen, dass noch etwas passiert - ein
        # stehender Text sähe nach wenigen Sekunden aus wie ein Hänger.
        self._ladepunkte = self._ladepunkte % 3 + 1
        self._zeile_status.configure(
            text="Das Programm startet, bitte einen Moment warten" + "." * self._ladepunkte)
        self._ladetimer = self.wurzel.after(400, self._zeige_ladehinweis)

    def _stoppe_ladehinweis(self) -> None:
        if self._ladetimer is not None:
            self.wurzel.after_cancel(self._ladetimer)
            self._ladetimer = None

    # ── Aufbau ───────────────────────────────────────────────────────────────

    def _baue_ersteinrichtung(self) -> None:
        """Beim ersten Start: nur die Domain der Schule, sonst nichts."""
        rahmen = self._ersteinrichtung
        rahmen.columnconfigure(0, weight=1)
        ttk.Label(rahmen, text="Willkommen", font=("TkDefaultFont", 12, "bold")).grid(
            row=0, column=0, sticky="w")
        ttk.Label(rahmen, wraplength=480, justify="left",
                  text="Bitte zuerst die IServ-Adresse der Schule eingeben. Sie wird "
                       "gespeichert und lässt sich später über das Zahnrad ändern.").grid(
            row=1, column=0, sticky="w", pady=(8, 0))
        self._feld_erstdomain = ttk.Entry(rahmen, textvariable=self._server)
        self._feld_erstdomain.grid(row=2, column=0, sticky="ew", pady=(_RAND, 0))
        self._feld_erstdomain.bind("<Return>", lambda _ereignis: self._speichere_erstdomain())
        ttk.Label(rahmen, text=_HINWEIS_DOMAIN, foreground="#777").grid(
            row=3, column=0, sticky="w")
        ttk.Button(rahmen, text="Weiter", command=self._speichere_erstdomain).grid(
            row=4, column=0, sticky="w", pady=(_RAND, 0))
        self._zeile_erstmeldung = ttk.Label(rahmen, text="", wraplength=480, justify="left",
                                            foreground="#a11")
        self._zeile_erstmeldung.grid(row=5, column=0, sticky="w", pady=(8, 0))
        rahmen.rowconfigure(6, weight=1)
        ttk.Button(rahmen, text="Beenden", command=self._beenden).grid(
            row=7, column=0, sticky="e")

    def _baue_bedienung(self) -> None:
        rahmen = self._bedienung
        rahmen.columnconfigure(1, weight=1)

        kopf = ttk.Label(rahmen, text="Schulbuchausleihe — Bestand",
                         font=("TkDefaultFont", 12, "bold"))
        kopf.grid(row=0, column=0, columnspan=2, sticky="w")
        self._knopf_zahnrad = ttk.Button(rahmen, text="⚙", width=3,
                                         command=self._zeige_einstellungen)
        self._knopf_zahnrad.grid(row=0, column=2, sticky="e")

        self._zeile_server = ttk.Label(rahmen, text="Server: —")
        self._zeile_server.grid(row=1, column=0, columnspan=3, sticky="w", pady=(8, 0))
        self._zeile_ordner = ttk.Label(rahmen, text="Ordner: —", wraplength=380, justify="left")
        self._zeile_ordner.grid(row=2, column=0, columnspan=2, sticky="w")
        self._knopf_ordner = ttk.Button(rahmen, text="Ordner wählen…",
                                        command=self._waehle_iserv_ordner)
        self._knopf_ordner.grid(row=2, column=2, sticky="e")
        self._zeile_mappe = ttk.Label(rahmen, text="Bestandsmappe: —", wraplength=460, justify="left")
        self._zeile_mappe.grid(row=3, column=0, columnspan=3, sticky="w")

        ttk.Separator(rahmen).grid(row=4, column=0, columnspan=3, sticky="ew", pady=_RAND)

        ttk.Label(rahmen, text="IServ-Benutzername").grid(row=5, column=0, sticky="w")
        self._feld_benutzer = ttk.Entry(rahmen, textvariable=self._benutzer)
        self._feld_benutzer.grid(row=5, column=1, columnspan=2, sticky="ew", padx=(8, 0))
        ttk.Label(rahmen, text="Passwort").grid(row=6, column=0, sticky="w", pady=(4, 0))
        self._feld_passwort = ttk.Entry(rahmen, textvariable=self._passwort, show="•")
        self._feld_passwort.grid(row=6, column=1, columnspan=2, sticky="ew",
                                 padx=(8, 0), pady=(4, 0))
        self._feld_passwort.bind("<Return>", lambda _ereignis: self._anmelden())

        self._knopf_anmelden = ttk.Button(rahmen, text="Anmelden", command=self._anmelden)
        self._knopf_anmelden.grid(row=7, column=1, sticky="w", padx=(8, 0), pady=(8, 0))

        self._zeile_status = ttk.Label(rahmen, text="", wraplength=460, justify="left")
        self._zeile_status.grid(row=8, column=0, columnspan=3, sticky="w", pady=(8, 0))
        self._zeile_meldung = ttk.Label(rahmen, text="", wraplength=460, justify="left",
                                        foreground="#a11")
        self._zeile_meldung.grid(row=9, column=0, columnspan=3, sticky="w")

        rahmen.rowconfigure(10, weight=1)
        fuss = ttk.Frame(rahmen)
        fuss.grid(row=11, column=0, columnspan=3, sticky="ew", pady=(_RAND, 0))
        fuss.columnconfigure(0, weight=1)
        self._knopf_seite = ttk.Button(fuss, text="Seite öffnen", command=self._seite_oeffnen)
        self._knopf_seite.grid(row=0, column=0, sticky="w")
        ttk.Button(fuss, text="Beenden", command=self._beenden).grid(row=0, column=1, sticky="e")
        if self._version:
            ttk.Label(fuss, text=f"Version {self._version}", foreground="#777").grid(
                row=1, column=0, columnspan=2, sticky="w", pady=(8, 0))

    def _baue_einstellungen(self) -> None:
        rahmen = self._einstellungen
        rahmen.columnconfigure(1, weight=1)

        ttk.Label(rahmen, text="Einstellungen",
                  font=("TkDefaultFont", 12, "bold")).grid(row=0, column=0, columnspan=3,
                                                           sticky="w")
        ttk.Label(rahmen, text="IServ-Server").grid(row=1, column=0, sticky="w", pady=(_RAND, 0))
        self._feld_server = ttk.Entry(rahmen, textvariable=self._server)
        self._feld_server.grid(
            row=1, column=1, columnspan=2, sticky="ew", padx=(8, 0), pady=(_RAND, 0))
        self._hinweis_server = ttk.Label(rahmen, text=_HINWEIS_DOMAIN, wraplength=460,
                                         justify="left", foreground="#777")
        self._hinweis_server.grid(row=2, column=1, columnspan=2, sticky="w", padx=(8, 0))

        ttk.Button(rahmen, text="Server speichern", command=self._speichere_domain).grid(
            row=3, column=1, sticky="w", padx=(8, 0), pady=(4, 0))

        ttk.Label(rahmen, text="Ordner der Mappen").grid(row=4, column=0, sticky="nw",
                                                        pady=(_RAND, 0))
        self._zeile_einstellungsort = ttk.Label(rahmen, text="—", wraplength=380,
                                                justify="left")
        self._zeile_einstellungsort.grid(row=4, column=1, columnspan=2, sticky="w",
                                         padx=(8, 0), pady=(_RAND, 0))
        knoepfe = ttk.Frame(rahmen)
        knoepfe.grid(row=5, column=1, columnspan=2, sticky="w", padx=(8, 0), pady=(4, 0))
        ttk.Button(knoepfe, text="Im IServ wählen…", command=self._waehle_iserv_ordner).grid(
            row=0, column=0, sticky="w")
        ttk.Button(knoepfe, text="Auf diesem Rechner…", command=self._waehle_ordner).grid(
            row=0, column=1, sticky="w", padx=(8, 0))
        ttk.Label(rahmen, text="Die Excel-Datei darin findet das Programm selbst. Für den "
                               "IServ bitte vorher anmelden.",
                  foreground="#777", wraplength=380, justify="left").grid(
            row=6, column=1, columnspan=2, sticky="w", padx=(8, 0))

        self._zeile_einstellungsmeldung = ttk.Label(rahmen, text="", wraplength=460,
                                                    justify="left")
        self._zeile_einstellungsmeldung.grid(row=7, column=0, columnspan=3, sticky="w",
                                            pady=(_RAND, 0))

        rahmen.rowconfigure(8, weight=1)
        fuss = ttk.Frame(rahmen)
        fuss.grid(row=9, column=0, columnspan=3, sticky="ew")
        fuss.columnconfigure(0, weight=1)
        ttk.Button(fuss, text="Zurück", command=self._zeige_bedienung).grid(
            row=0, column=1, sticky="e")

    def _zeige(self, rahmen: ttk.Frame) -> None:
        self._ersteinrichtung.pack_forget()
        self._bedienung.pack_forget()
        self._einstellungen.pack_forget()
        rahmen.pack(fill="both", expand=True)

    # ── Knöpfe ───────────────────────────────────────────────────────────────

    def _melde(self, text: str, *, fehler: bool) -> None:
        self._zeile_meldung.configure(text=text, foreground="#a11" if fehler else "#161")

    def _versuch(self, aufgabe: Callable[[], str]) -> None:
        """Führt eine Steuerungsmethode aus und zeigt Text oder Fehler in derselben Zeile."""
        try:
            self._melde(aufgabe(), fehler=False)
        except FensterFehler as exc:
            self._melde(str(exc), fehler=True)

    def _anmelden(self) -> None:
        if self._angemeldet:
            self._versuch(self.steuerung.abmelden)
            self._aktualisiere_status()
            return
        benutzer, passwort = self._benutzer.get(), self._passwort.get()
        seite_war_offen = self.steuerung.seite_geoeffnet
        try:
            zeile = self.steuerung.anmelden(benutzer, passwort)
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
        self._setze_status(zeile, angemeldet=True)
        self._aktualisiere_status()
        self._lade_einstellungen()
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

    def _einstellungsmeldung(self, aufgabe: Callable[[], str]) -> bool:
        try:
            zeile = aufgabe()
        except FensterFehler as exc:
            self._zeile_einstellungsmeldung.configure(text=str(exc), foreground="#a11")
            return False
        self._zeile_einstellungsmeldung.configure(text=zeile, foreground="#161")
        self._lade_einstellungen()
        return True

    def _waehle_ordner(self) -> None:
        """Ein Ordner auf diesem Rechner (Netzlaufwerk) - der Weg von vor WebDAV."""
        gewaehlt = filedialog.askdirectory(
            parent=self.wurzel,
            title="Ordner des Dashboards wählen",
            initialdir=self._ordner.get() or None,
            mustexist=True,
        )
        if gewaehlt:
            self._ordner.set(gewaehlt)
            self._einstellungsmeldung(lambda: mit_rueckfrage(
                self.wurzel, lambda ja: self.steuerung.speichere_lokalen_ordner(
                    gewaehlt, kennzeichnen=ja)) or "Nicht gespeichert.")

    def _waehle_iserv_ordner(self, einleitung: str = "") -> None:
        if not self._angemeldet:
            text = "Für die Ordner im IServ bitte zuerst anmelden."
            self._melde(text, fehler=True)
            self._zeile_einstellungsmeldung.configure(text=text, foreground="#a11")
            return

        def gewaehlt(zeile: str) -> None:
            self._melde(zeile, fehler=False)
            self._zeile_einstellungsmeldung.configure(text=zeile, foreground="#161")
            self._lade_einstellungen()

        IservOrdnerDialog(self.wurzel, self.steuerung, gewaehlt, einleitung=einleitung,
                          aktuell=str(self._werte.get("webdav_ordner") or ""))

    def _speichere_domain(self) -> None:
        self._einstellungsmeldung(lambda: self.steuerung.speichere_domain(self._server.get()))

    def _speichere_erstdomain(self) -> None:
        try:
            self.steuerung.speichere_domain(self._server.get())
        except FensterFehler as exc:
            self._zeile_erstmeldung.configure(text=str(exc))
            return
        self._zeile_erstmeldung.configure(text="")
        self._lade_einstellungen()
        self._zeige(self._bedienung)
        self._feld_benutzer.focus_set()

    def _zeige_einstellungen(self) -> None:
        self._zeile_einstellungsmeldung.configure(text="")
        self._zeige(self._einstellungen)

    def _zeige_bedienung(self) -> None:
        self._zeige(self._bedienung)

    # ── Anzeige ──────────────────────────────────────────────────────────────

    def _lade_einstellungen(self) -> None:
        """Holt Server, Ordner und gefundene Mappe und belegt beide Ansichten vor."""
        try:
            werte: dict[str, Any] = self.steuerung.einstellungen()
        except FensterFehler as exc:
            self._melde(str(exc), fehler=True)
            return
        self._werte = werte
        self._server.set(str(werte.get("server") or ""))
        self._ordner.set(str(werte.get("ordner") or ""))
        ort = self.steuerung.ortzeile(werte)
        self._zeile_server.configure(text=f"Server: {werte.get('server') or '—'}")
        self._zeile_ordner.configure(text=f"Ordner: {ort}")
        self._zeile_einstellungsort.configure(text=ort)
        self._zeile_mappe.configure(
            text=f"Bestandsmappe: {self.steuerung.mappenzeile(werte, angemeldet=self._angemeldet)}")

    def _setze_status(self, zeile: str, *, angemeldet: bool) -> None:
        self._angemeldet = angemeldet
        self._zeile_status.configure(text=zeile)
        self._knopf_anmelden.configure(text="Abmelden" if angemeldet else "Anmelden")
        zustand = "disabled" if angemeldet else "normal"
        self._feld_benutzer.configure(state=zustand)
        self._feld_passwort.configure(state=zustand)
        self._feld_server.configure(state=zustand)
        self._hinweis_server.configure(
            text=_HINWEIS_DOMAIN_GESPERRT if angemeldet else _HINWEIS_DOMAIN,
            foreground="#a60" if angemeldet else "#777",
        )

    def _aktualisiere_status(self) -> None:
        """Fragt den Anmeldestand und plant die nächste Abfrage.

        Der Takt macht das Verfallen sichtbar, ohne es zu verhindern:
        ``GET /api/anmeldung`` gilt ausdrücklich nicht als Benutzung (siehe
        ``app/api/abruf.py``), sonst liefe das Zeitschloss nie ab.
        """
        try:
            status = self.steuerung.anmeldestatus()
        except FensterFehler as exc:
            self._melde(str(exc), fehler=True)
        else:
            self._setze_status(
                self.steuerung.statuszeile(status), angemeldet=bool(status.get("angemeldet")),
            )
        self._timer = self.wurzel.after(STATUS_TAKT_MS, self._aktualisiere_status)

    def laufen(self) -> None:
        self.wurzel.mainloop()


class IservOrdnerDialog:
    """Der Ordnerbrowser für das WebDAV von IServ: ein Baum, der beim Aufklappen nachlädt.

    Oben stehen nur „Eigene Dateien“ (``Files``) und „Gruppen“ (``Groups``);
    welche Ordner wählbar sind und wo ein neuer angelegt werden darf, sagt der
    Server (``app/api/iserv_ordner.py``).
    """

    _PLATZHALTER = "…"

    def __init__(self, eltern: tk.Tk, steuerung: Fenstersteuerung,
                 gewaehlt: Callable[[str], None], *, einleitung: str = "",
                 aktuell: str = "") -> None:
        self._steuerung = steuerung
        self._gewaehlt = gewaehlt
        self._infos: dict[str, dict[str, Any]] = {}

        self.fenster = tk.Toplevel(eltern)
        self.fenster.title("Ordner im IServ wählen")
        self.fenster.minsize(460, 420)
        self.fenster.transient(eltern)
        rahmen = ttk.Frame(self.fenster, padding=_RAND)
        rahmen.pack(fill="both", expand=True)
        rahmen.columnconfigure(0, weight=1)
        rahmen.rowconfigure(1, weight=1)

        ttk.Label(rahmen, wraplength=430, justify="left",
                  text=einleitung or "Den Ordner wählen, in dem die Mappen liegen.").grid(
            row=0, column=0, columnspan=2, sticky="w")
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

    def _waehlen(self) -> None:
        pfad = self._baum.focus()
        try:
            zeile = mit_rueckfrage(self.fenster, lambda ja: self._steuerung.waehle_iserv_ordner(
                pfad, kennzeichnen=ja))
        except FensterFehler as exc:
            self._fehler(str(exc))
            return
        if zeile is None:
            return
        self.fenster.destroy()
        self._gewaehlt(zeile)
