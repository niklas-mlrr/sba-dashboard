// Druckmenü der Bücherlisten (Vorlage: templates/_druckmenue.html).
//
// Dieselbe Datei für Fach, Verlag und Jahrgang: Stand, Bestätigung, Rückgabe,
// Anträge und Reihenfolge gibt es nur bei Fach, die Schülerliste nur bei
// Jahrgang, die Auswahl und "Doppelseitig" nur auf der Übersicht. Was fehlt, wird hier
// übersprungen.
//
// Regeln, die hier und nirgends sonst stehen:
//   * Mit "IServ-Stand benutzen" sind Bestätigung, Rückgabe, Gesendet und
//     Anträge gesperrt: sie gibt es nur ohne. "Gesendet" schreibt in die Datei
//     und steht deshalb bei jedem Öffnen des Menüs wieder auf aus. Ohne "Bestätigungsaufforderung" sind
//     die Rückgabe-Felder gesperrt, ohne "Jahreszahlen" die
//     Häkchen unter "Antragsinformationen:" und ohne "Für doppelseitigen Druck optimieren" das
//     Häkchen "falls nötig". Gesperrte Felder schickt der Browser nicht mit.
//   * Offene Anträge (Vorgabe vom 2026-12-02): ein Fach, dessen Liste dieses
//     Schuljahrs ein offener Antrag ändert, bekommt keine Bestätigung.
//     Seite eines Fachs: "Bestätigungsaufforderung" ist gesperrt, der Grund
//     steht dahinter (data-gesperrt). Übersicht: ist sie angehakt, sind diese
//     Fächer abgewählt und gesperrt (data-offen am Listeneintrag) und hinter
//     "Alle" steht, dass nur die übrigen gedruckt werden; bei "Alle" sind sie
//     ohne Häkchen wieder dabei, sobald sie abgehakt wird. Haben alle Fächer
//     der Planungsdatei offene Anträge, ist das Häkchen selbst gesperrt.
//     Der Server prüft dasselbe (app/api/buecherliste.py).
//   * Die Auswahl steht bei jedem Öffnen auf "Alle".
//   * Wechsel auf "Individuell": die Häkchen zeigen die Gruppen der zuletzt
//     gewählten Option. "alle" heißt alle; sonst steht in data-gruppen die
//     Liste der Namen (JSON), die der Server ausgerechnet hat. Eine solche
//     Option schaltet selbst auf "Individuell": nur so steht die fertige
//     Auswahl in der PDF-URL, und F5 im PDF-Tab zeigt dieselben Fächer.
//     "nicht versendete" bringt die Fächer im Stand "offen" mit (data-gruppen).
//   * Fächer: mit "IServ-Stand benutzen" stehen nur die aus IServ zur Wahl,
//     ohne nur die der Planungsdatei (data-quellen am Listeneintrag). Die
//     übrigen sind ausgeblendet und gesperrt, also nicht in der PDF-URL, und
//     zählen in "n von m" nicht mit.
//   * Ohne einen einzigen angehakten Eintrag lässt sich kein PDF öffnen.
// Alle anderen Felder behalten ihren Wert, bis die Seite neu geladen wird.
(function () {
  const dialog = document.getElementById("druckmenue");
  const oeffnen = document.getElementById("druck-oeffnen");
  const formular = document.getElementById("druckformular");
  const iservStand = document.getElementById("druck-iserv-stand");
  const bestaetigung = document.getElementById("druck-bestaetigung");
  const bestaetigungZeile = document.getElementById("druck-bestaetigung-zeile");
  const bestaetigungHinweis = document.getElementById("druck-bestaetigung-hinweis");
  const alleHinweis = document.getElementById("druck-alle-hinweis");
  const rueckgabeBis = document.getElementById("druck-rueckgabe-bis");
  const rueckgabeAn = document.getElementById("druck-rueckgabe-an");
  const rueckgabe = document.getElementById("druck-rueckgabe");
  const gesendet = document.getElementById("druck-gesendet");
  const gesendetZeile = document.getElementById("druck-gesendet-zeile");
  const antraege = document.getElementById("druck-antraege");
  const antragsinfo = document.getElementById("druck-antragsinfo");
  const antragDetails = ["datum", "bearbeiter", "begruendung"].map((name) => ({
    haekchen: document.getElementById(`druck-antrag-${name}`),
    zeile: document.getElementById(`druck-antrag-${name}-zeile`),
  }));
  const doppelseitig = document.getElementById("druck-doppelseitig");
  const fallsNoetig = document.getElementById("druck-falls-noetig");
  const fallsNoetigZeile = document.getElementById("druck-falls-noetig-zeile");
  const starten = document.getElementById("druck-starten");

  // Die Fächer der Übersicht mit ihrem Planungsstand; offene Anträge nur dort.
  const fachEintraege = Array.from(formular.querySelectorAll("#druck-gruppenliste li"));
  const offeneAntraege = (eintrag) => Number(eintrag.dataset.offen || 0);
  // Fächer der Planungsdatei: nur die bekommen ohne IServ-Stand eine Bestätigung.
  const planungsfaecher = fachEintraege.filter((li) => (li.dataset.quellen || "").split(" ").includes("planung"));
  const alleMitAntrag = planungsfaecher.length > 0 && planungsfaecher.every((li) => offeneAntraege(li) > 0);
  // Gilt die Bestätigung gerade - also angehakt und nicht gesperrt?
  const bestaetigungAktiv = () => Boolean(bestaetigung) && bestaetigung.checked && !bestaetigung.disabled;

  function sperren() {
    if (iservStand) {
      const ohneIserv = !iservStand.checked;
      const wegenAntraegen = bestaetigung.hasAttribute("data-gesperrt") || alleMitAntrag;
      bestaetigung.disabled = !ohneIserv || wegenAntraegen;
      bestaetigungZeile.classList.toggle("gesperrt", bestaetigung.disabled);
      bestaetigungHinweis.hidden = !(ohneIserv && wegenAntraegen);
      const mitBestaetigung = bestaetigungAktiv();
      for (const feld of [rueckgabeBis, rueckgabeAn]) feld.disabled = !mitBestaetigung;
      rueckgabe.classList.toggle("gesperrt", !mitBestaetigung);
      // Wie die Bestätigung: der Stand gehört zur Planungsliste, nicht zu IServ.
      gesendet.disabled = !ohneIserv;
      gesendetZeile.classList.toggle("gesperrt", !ohneIserv);
      antragsinfo.disabled = !ohneIserv;
      antraege.classList.toggle("gesperrt", !ohneIserv);
      const mitAntraegen = ohneIserv && antragsinfo.checked;
      for (const { haekchen, zeile } of antragDetails) {
        haekchen.disabled = !mitAntraegen;
        zeile.classList.toggle("disabled", !mitAntraegen);
      }
    }
    if (doppelseitig) {
      fallsNoetig.disabled = !doppelseitig.checked;
      fallsNoetigZeile.classList.toggle("disabled", !doppelseitig.checked);
    }
  }
  if (iservStand) {
    for (const feld of [iservStand, bestaetigung, antragsinfo]) feld.addEventListener("change", sperren);
  }
  if (doppelseitig) doppelseitig.addEventListener("change", sperren);

  // ── Auswahl (nur auf der Übersicht) ───────────────────────────────────────
  const individuell = document.getElementById("druck-individuell");
  let auswahlZuruecksetzen = () => {};
  let auswahlPruefen = () => {};
  if (individuell) {
    const liste = document.getElementById("druck-gruppenliste");
    const listenKnopf = document.getElementById("druck-gruppenliste-knopf");
    const listenText = document.getElementById("druck-gruppenliste-text");
    const optionen = Array.from(formular.querySelectorAll('input[type="radio"][data-gruppen], #druck-individuell'));
    const haekchen = Array.from(liste.querySelectorAll('input[type="checkbox"]'));
    let zuletzt = optionen[0];

    // Steht das Fach in der Quelle, die gedruckt wird? Ohne data-quellen
    // (Verlag, Jahrgang) immer.
    function inQuelle(h) {
      const quellen = h.closest("li").dataset.quellen;
      if (quellen === undefined) return true;
      const quelle = iservStand && iservStand.checked ? "iserv" : "planung";
      return quellen.split(" ").includes(quelle);
    }
    const sichtbare = () => haekchen.filter(inQuelle);

    // Fällt das Fach wegen offener Anträge aus der Wahl? Nur mit Bestätigung.
    const blockiert = (h) => bestaetigungAktiv() && offeneAntraege(h.closest("li")) > 0;

    function quelleAnwenden() {
      // Bei "Alle" gehören alle dazu, die nicht blockiert sind - auch die, die
      // vorher wegen der Bestätigung abgewählt wurden.
      const alleGewaehlt = !individuell.checked && zuletzt.dataset.gruppen === "alle";
      for (const h of haekchen) {
        const da = inQuelle(h);
        const li = h.closest("li");
        const gesperrt = blockiert(h);
        li.hidden = !da;
        const grund = li.querySelector(".sperrgrund");
        if (grund) grund.hidden = !gesperrt;
        if (gesperrt) h.checked = false;
        else if (alleGewaehlt) h.checked = true;
        h.disabled = !da || !individuell.checked || gesperrt;
      }
      if (alleHinweis) alleHinweis.hidden = !sichtbare().some(blockiert);
    }

    auswahlPruefen = () => {
      quelleAnwenden();
      const liste = sichtbare();
      const angehakt = liste.filter((h) => h.checked).length;
      listenText.textContent = `${angehakt} von ${liste.length}`;
      starten.disabled = liste.length === 0 || (individuell.checked && angehakt === 0);
    };
    // Nach sperren(): das ist zuerst eingetragen.
    if (iservStand) for (const feld of [iservStand, bestaetigung]) feld.addEventListener("change", () => auswahlPruefen());

    function listeOffen(offen) {
      liste.classList.toggle("open", offen);
      listenKnopf.setAttribute("aria-expanded", String(offen));
    }

    function uebernimm(option) {
      const gruppen = option.dataset.gruppen;
      if (gruppen === undefined) return;
      if (gruppen === "alle") {
        for (const h of haekchen) h.checked = true;
        return;
      }
      let namen;
      try {
        namen = new Set(JSON.parse(gruppen));
      } catch (fehler) {
        for (const h of haekchen) h.checked = true;
        return;
      }
      for (const h of haekchen) h.checked = namen.has(h.value);
    }

    for (const option of optionen) {
      option.addEventListener("change", () => {
        const eigene = option === individuell;
        if (eigene) uebernimm(zuletzt);
        else zuletzt = option;
        // Eine Option mit fertiger Namensliste wählt sie selbst aus und gibt
        // an "Individuell" ab - sonst stünde in der URL wieder "alle".
        if (!eigene && option.dataset.gruppen && option.dataset.gruppen !== "alle") {
          uebernimm(option);
          individuell.checked = true;
          listenKnopf.disabled = false;
          auswahlPruefen();
          return;
        }
        listenKnopf.disabled = !eigene;
        if (!eigene) listeOffen(false);
        auswahlPruefen();
      });
    }
    for (const h of haekchen) h.addEventListener("change", auswahlPruefen);
    listenKnopf.addEventListener("click", () => listeOffen(!liste.classList.contains("open")));
    dialog.addEventListener("click", (ereignis) => {
      if (!liste.contains(ereignis.target)) listeOffen(false);
    });

    auswahlZuruecksetzen = () => {
      optionen[0].checked = true;
      optionen[0].dispatchEvent(new Event("change"));
    };
  }

  oeffnen.addEventListener("click", () => {
    if (gesendet) gesendet.checked = false;
    auswahlZuruecksetzen();
    sperren();
    auswahlPruefen();
    dialog.showModal();
  });
  document.getElementById("druck-abbrechen").addEventListener("click", () => dialog.close());
  // Das PDF öffnet sich über target="_blank" im neuen Tab; das Menü ist dann fertig.
  formular.addEventListener("submit", () => window.setTimeout(() => dialog.close(), 0));
})();
