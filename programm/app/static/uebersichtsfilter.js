// Filter der Bücherlisten-Übersicht (buecherliste_gruppe.html, #uebersichtsfilter).
//
// Jede Zeile nennt in `data-filter`, wofür sie zählt (fach, jahrgang,
// buchreihe, iserv; `Markierung.aenderungsarten`). Angehakte Filter ergänzen
// sich: eine Zeile bleibt, wenn sie für mindestens einen zählt; ohne Haken
// bleiben alle. Die Auswahl steht als `?filter=…&filter=…` in der URL - so
// behält Neuladen sie, und ein neuer Aufruf über das Menü beginnt ohne. Der
// Server rendert den Anfangszustand selbst (`passt_zum_filter`); dieses
// Skript filtert beim Umschalten ohne Neuladen und schreibt die URL nach.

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

if (typeof module !== "undefined" && module.exports) {
  module.exports = { filterAusSuche, filterSuche, filterPasst };
}

if (typeof document !== "undefined") {
  (function () {
    const formular = document.getElementById("uebersichtsfilter");
    if (!formular) return;
    const kaestchen = Array.from(formular.querySelectorAll('input[name="filter"]'));
    const erlaubt = kaestchen.map((k) => k.value);
    const anzahl = document.getElementById("filter-anzahl");
    const leer = document.getElementById("filter-leer");

    function anwenden() {
      const auswahl = kaestchen.filter((k) => k.checked).map((k) => k.value);
      const zeilen = Array.from(document.querySelectorAll("tr[data-filter]"));
      let sichtbar = 0;
      for (const zeile of zeilen) {
        const passt = filterPasst(zeile.dataset.filter.split(" ").filter(Boolean), auswahl);
        zeile.hidden = !passt;
        if (passt) sichtbar += 1;
      }
      anzahl.textContent = `${sichtbar} von ${zeilen.length} Buchreihen`;
      anzahl.hidden = auswahl.length === 0;
      if (leer) leer.hidden = sichtbar > 0;
      const url = window.location.pathname + filterSuche(window.location.search, auswahl)
        + window.location.hash;
      window.history.replaceState(window.history.state, "", url);
      // Eben noch verborgene Zeilen hatten keine Höhe: die Teilzeilen neu
      // angleichen (gleicheTeilzeilenAn in buchplanung.js hört auf resize).
      window.dispatchEvent(new Event("resize"));
    }

    // Die URL gilt, nicht was der Browser beim Neuladen im Formular behält.
    const ausUrl = filterAusSuche(window.location.search, erlaubt);
    for (const k of kaestchen) k.checked = ausUrl.includes(k.value);
    formular.addEventListener("change", anwenden);
    formular.addEventListener("submit", (ereignis) => ereignis.preventDefault());
    anwenden();
  })();
}
