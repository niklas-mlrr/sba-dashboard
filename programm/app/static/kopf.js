// Der Kopf aus base.html - steht auf jeder Seite, auch auf Einrichtung und
// Fehlerseite, und deshalb nicht in app.js, das ohne Tabelle sofort aufhört.
(function () {
  // Kommt die Seite über Vor/Zurück aus dem Back-Forward-Cache, ist sie ein
  // eingefrorener Stand von damals - inzwischen kann ein Abruf gelaufen oder
  // eine Planung geändert worden sein. Dann neu laden. Den HTTP-Zwischenspeicher
  // schließt der Server mit "Cache-Control: no-store" aus (app/frische.py).
  window.addEventListener("pageshow", (ereignis) => {
    if (ereignis.persisted) window.location.reload();
  });
  const dialog = document.getElementById("einstellungen");
  document.getElementById("einstellungen-oeffnen").addEventListener("click", (ereignis) => {
    ereignis.preventDefault();
    dialog.showModal();
  });
  // Aufklappmenü "Bücherliste": Klick öffnet und schließt, ein Klick daneben
  // oder Escape schließt. Die Einträge sind gewöhnliche Links.
  const menue = document.getElementById("buecherliste");
  const menueKnopf = document.getElementById("buecherliste-oeffnen");
  function setzeMenue(offen) {
    menue.classList.toggle("open", offen);
    menueKnopf.setAttribute("aria-expanded", String(offen));
  }
  menueKnopf.addEventListener("click", (ereignis) => {
    ereignis.preventDefault();
    setzeMenue(!menue.classList.contains("open"));
  });
  document.addEventListener("click", (ereignis) => {
    if (!menue.contains(ereignis.target)) setzeMenue(false);
  });
  document.addEventListener("keydown", (ereignis) => {
    if (ereignis.key === "Escape") setzeMenue(false);
  });
  // Reiter „Schuljahr“: der Name des ausgewählten Schuljahrs, und ein Klick
  // öffnet sofort „Schuljahr wechseln“ (Vorgabe vom 2026-12-04). Ohne
  // Anmeldung bleibt „Schuljahr“ stehen; das Menü sagt dann, warum es leer ist.
  const sjName = document.getElementById("schuljahr-name");
  const sjMenue = document.getElementById("schuljahr-menue");
  const sjListe = document.getElementById("schuljahr-liste");
  const sjMeldung = document.getElementById("schuljahr-meldung");
  function sjMelde(text) {
    sjMeldung.textContent = text;
    sjMeldung.hidden = !text;
  }
  async function sjHole(pfad, optionen) {
    const antwort = await fetch(pfad, optionen);
    const daten = await antwort.json().catch(() => ({}));
    if (!antwort.ok) throw new Error(daten.fehler || "Die Schuljahre ließen sich nicht laden.");
    return daten;
  }
  function sjZeige(daten) {
    sjName.textContent = daten.ausgewaehlt.name;
    sjListe.replaceChildren(...daten.schuljahre.map((jahr) => {
      const knopf = document.createElement("button");
      knopf.type = "button";
      knopf.className = "list-group-item"
        + (jahr.kennung === daten.ausgewaehlt.kennung ? " active" : "");
      knopf.dataset.kennung = jahr.kennung;
      const name = document.createElement("h4");
      name.className = "list-group-item-heading";
      name.textContent = jahr.name;
      const zeitraum = document.createElement("p");
      zeitraum.className = "list-group-item-text";
      zeitraum.textContent = jahr.zeitraum;
      knopf.append(name, zeitraum);
      return knopf;
    }));
  }
  sjHole("/api/schuljahre").then(sjZeige).catch(() => {});
  document.getElementById("schuljahr-oeffnen").addEventListener("click", async (ereignis) => {
    ereignis.preventDefault();
    sjMelde("");
    sjMenue.showModal();
    try {
      sjZeige(await sjHole("/api/schuljahre"));
    } catch (fehler) {
      sjListe.replaceChildren();
      sjMelde(fehler.message);
    }
  });
  sjListe.addEventListener("click", async (ereignis) => {
    const knopf = ereignis.target.closest("[data-kennung]");
    if (!knopf) return;
    try {
      await sjHole("/api/schuljahr", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ kennung: knopf.dataset.kennung }),
      });
      window.location.reload();
    } catch (fehler) {
      sjMelde(fehler.message);
    }
  });
  document.getElementById("schuljahr-abbrechen").addEventListener("click", () => sjMenue.close());

  // Platzhalter, bis es eine Hilfeseite gibt: "#" soll nicht nach oben springen.
  document.getElementById("hilfe").addEventListener("click", (ereignis) => {
    ereignis.preventDefault();
  });
})();
