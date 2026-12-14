// Filter der Bücherlisten-Übersicht (buecherliste_gruppe.html, #uebersichtsfilter).
//
// Reiter wie bei IServ unter „Anmeldungen“: gewählt ist genau einer. Jede
// Zeile nennt in `data-filter`, wofür sie zählt (planung für Fach- und
// Jahrgangsänderungen, buchreihe, iserv; `filterarten` in
// app/buecherlisten.py); es bleiben die Zeilen, die für den gewählten zählen. „Alle“ (`data-filter=""`) zeigt jede Zeile. Markiert wird
// nur, was zum Reiter gehört: sein `data-markiert` ist eine Klasse am `body`
// (static/app.css), die Haken der Legende (`data-markierung`) werden so
// gesetzt; bei „Alle“ jede. Danach schaltet jeder Haken seine Markierung
// einzeln um, bis zum nächsten Reiter; in der URL steht das nicht. Die Auswahl steht als `?filter=…` in der URL - so behält
// Neuladen sie, und ein neuer Aufruf über das Menü beginnt ohne. Den
// Anfangszustand rendert der Server (`passt_zum_filter`, `markiert`).

// Der gültige Filter aus der Suche der URL (als Liste mit höchstens einem);
// stehen mehrere da, gilt der erste in der Reihenfolge von `erlaubt`.
function filterAusSuche(suche, erlaubt) {
  const gewaehlt = new URLSearchParams(suche).getAll("filter");
  return erlaubt.filter((art) => gewaehlt.includes(art)).slice(0, 1);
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

// Die Auswahl nach einem Klick: genau der angeklickte Reiter, „Alle“ (leere
// Art) leert sie. Ein zweiter Klick auf denselben ändert nichts.
function filterUmschalten(auswahl, art, erlaubt) {
  return art && erlaubt.includes(art) ? [art] : [];
}

// Die Klassen der Markierungen, die diese Auswahl zeigt: die des gewählten
// Reiters, bei „Alle“ alle. `markierungen` bildet Filter auf Klasse ab.
function filterMarkiert(auswahl, markierungen) {
  const alle = [...new Set(Object.values(markierungen))];
  return auswahl.length ? alle.filter((k) => auswahl.some((art) => markierungen[art] === k)) : alle;
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = { filterAusSuche, filterSuche, filterPasst, filterUmschalten, filterMarkiert };
}

if (typeof document !== "undefined") {
  (function () {
    const leiste = document.getElementById("uebersichtsfilter");
    if (!leiste) return;
    const knoepfe = Array.from(leiste.querySelectorAll("[data-filter]"));
    const erlaubt = knoepfe.map((k) => k.dataset.filter).filter(Boolean);
    const markierungen = Object.fromEntries(knoepfe.filter((k) => k.dataset.filter)
      .map((k) => [k.dataset.filter, k.dataset.markiert]));
    const haken = Array.from(document.querySelectorAll(".farblegende-haken[data-markierung]"));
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
      const markiert = filterMarkiert(auswahl, markierungen);
      if (document.body.classList.contains("uebersicht-markierung")) {
        for (const klasse of new Set(Object.values(markierungen))) {
          document.body.classList.toggle(klasse, markiert.includes(klasse));
        }
      }
      for (const kasten of haken) kasten.checked = markiert.includes(kasten.dataset.markierung);
      const url = window.location.pathname + filterSuche(window.location.search, auswahl)
        + window.location.hash;
      window.history.replaceState(window.history.state, "", url);
      // Eben noch verborgene Zeilen hatten keine Höhe: die Teilzeilen neu
      // angleichen (gleicheTeilzeilenAn in buchplanung.js hört auf resize).
      window.dispatchEvent(new Event("resize"));
    }

    for (const kasten of haken) {
      kasten.addEventListener("change", () => {
        document.body.classList.toggle(kasten.dataset.markierung, kasten.checked);
      });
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
