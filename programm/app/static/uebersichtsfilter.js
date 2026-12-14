// Filter der Bücherlisten-Übersicht (buecherliste_gruppe.html, #uebersichtsfilter).
//
// Reiter wie bei IServ unter „Anmeldungen“, nur lassen sich mehrere
// wählen. Jede Zeile nennt in `data-filter`, wofür sie zählt (fach,
// jahrgang, buchreihe, iserv; `Markierung.aenderungsarten`); gedrückte
// Filter ergänzen sich: eine Zeile bleibt, wenn sie für mindestens einen
// zählt. „Alle“ (`data-filter=""`) hebt die Auswahl auf und ist gedrückt,
// solange nichts gewählt ist. Die Auswahl steht als `?filter=…&filter=…` in
// der URL - so behält Neuladen sie, und ein neuer Aufruf über das Menü
// beginnt ohne. Den Anfangszustand rendert der Server (`passt_zum_filter`).

// Die gültigen Filter aus der Suche der URL, in der Reihenfolge von `erlaubt`.
function filterAusSuche(suche, erlaubt) {
  const gewaehlt = new URLSearchParams(suche).getAll("filter");
  return erlaubt.filter((art) => gewaehlt.includes(art));
}

// Die Suche der URL mit dieser Auswahl; andere Parameter bleiben.
function filterSuche(suche, auswahl) {
  const parameter = new URLSearchParams(suche);
  parameter.delete("filter");
  for (const art of auswahl) parameter.append("filter", art);
  const text = parameter.toString();
  return text ? "?" + text : "";
}

// Bleibt eine Zeile mit diesen Arten bei dieser Auswahl stehen?
function filterPasst(arten, auswahl) {
  return auswahl.length === 0 || auswahl.some((art) => arten.includes(art));
}

// Die Auswahl nach einem Klick: „Alle“ (leere Art) leert sie, sonst wird die
// Art umgeschaltet; die Reihenfolge bleibt die von `erlaubt`.
function filterUmschalten(auswahl, art, erlaubt) {
  if (!art) return [];
  const neu = auswahl.includes(art) ? auswahl.filter((a) => a !== art) : [...auswahl, art];
  return erlaubt.filter((a) => neu.includes(a));
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = { filterAusSuche, filterSuche, filterPasst, filterUmschalten };
}

if (typeof document !== "undefined") {
  (function () {
    const leiste = document.getElementById("uebersichtsfilter");
    if (!leiste) return;
    const knoepfe = Array.from(leiste.querySelectorAll("[data-filter]"));
    const erlaubt = knoepfe.map((k) => k.dataset.filter).filter(Boolean);
    const leer = document.getElementById("filter-leer");
    let auswahl = filterAusSuche(window.location.search, erlaubt);

    function anwenden() {
      for (const knopf of knoepfe) {
        const art = knopf.dataset.filter;
        const gedrueckt = art ? auswahl.includes(art) : auswahl.length === 0;
        knopf.setAttribute("aria-pressed", String(gedrueckt));
        knopf.parentElement.classList.toggle("active", gedrueckt);
      }
      let sichtbar = 0;
      for (const zeile of document.querySelectorAll("tr[data-filter]")) {
        const passt = filterPasst(zeile.dataset.filter.split(" ").filter(Boolean), auswahl);
        zeile.hidden = !passt;
        if (passt) sichtbar += 1;
      }
      if (leer) leer.hidden = sichtbar > 0;
      const url = window.location.pathname + filterSuche(window.location.search, auswahl)
        + window.location.hash;
      window.history.replaceState(window.history.state, "", url);
      // Eben noch verborgene Zeilen hatten keine Höhe: die Teilzeilen neu
      // angleichen (gleicheTeilzeilenAn in buchplanung.js hört auf resize).
      window.dispatchEvent(new Event("resize"));
    }

    for (const knopf of knoepfe) {
      knopf.addEventListener("click", (ereignis) => {
        ereignis.preventDefault();
        auswahl = filterUmschalten(auswahl, knopf.dataset.filter, erlaubt);
        anwenden();
      });
    }
    anwenden();
  })();
}
