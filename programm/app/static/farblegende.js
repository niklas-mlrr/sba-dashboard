// Die Haken der Farblegende in Fach, Verlag und Jahrgangsliste
// (_farblegende.html, ``.farblegende[data-schaltergruppe]``): jeder schaltet
// die Farben seiner Gruppe in der Tabelle ein und aus, als Klasse am `body`
// (``farbschalter``, static/app.css). Nach dem Start des Programms gilt, was
// der Server gesetzt hat (Fach und Verlag: Schrift und Buchreihe; Jahrgang:
// IServ-Vergleich); danach bleibt jeder Haken, wie er gesetzt wurde, über das
// Neuladen und alle Seiten derselben Gruppe hinweg, bis das Programm neu
// startet. Gespeichert wird dafür je Haken das Kennzeichen des Programmstarts
// (``data-programmstart``, app/api/gemeinsam.py) mit dem Stand: passt es nicht
// mehr, gilt wieder die Vorauswahl. Die Übersicht hat keine Gruppe: dort setzt
// der Reiter die Haken (static/uebersichtsfilter.js).

// Der Schlüssel im Speicher für einen Haken einer Gruppe.
function hakenSchluessel(gruppe, klasse) {
  return "farbschalter:" + gruppe + ":" + klasse;
}

// Ist der Haken gesetzt? `gespeichert` ist der Wert im Speicher (oder null),
// `start` das Kennzeichen dieses Programmstarts, `vorauswahl` der Stand vom Server.
function hakenStand(gespeichert, start, vorauswahl) {
  if (typeof gespeichert !== "string") return vorauswahl;
  const [kennzeichen, stand] = gespeichert.split("|");
  if (kennzeichen !== start || (stand !== "an" && stand !== "aus")) return vorauswahl;
  return stand === "an";
}

// Der Wert im Speicher für einen Stand.
function hakenWert(start, an) {
  return start + "|" + (an ? "an" : "aus");
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = { hakenSchluessel, hakenStand, hakenWert };
}

if (typeof document !== "undefined") {
  (function () {
    const legende = document.querySelector(".farblegende[data-schaltergruppe]");
    if (!legende) return;
    const gruppe = legende.dataset.schaltergruppe;
    const start = legende.dataset.programmstart;
    for (const haken of legende.querySelectorAll(".farblegende-haken[data-markierung]")) {
      const klasse = haken.dataset.markierung;
      const schluessel = hakenSchluessel(gruppe, klasse);
      const setze = (an) => {
        haken.checked = an;
        document.body.classList.toggle(klasse, an);
      };
      let gespeichert = null;
      // Ohne Speicher (Privatmodus mit gesperrtem Speicher) gilt es nur für diese Seite.
      try { gespeichert = window.localStorage.getItem(schluessel); } catch { /* siehe oben */ }
      setze(hakenStand(gespeichert, start, haken.checked));
      haken.addEventListener("change", () => {
        setze(haken.checked);
        try { window.localStorage.setItem(schluessel, hakenWert(start, haken.checked)); } catch { /* siehe oben */ }
      });
    }
  })();
}
