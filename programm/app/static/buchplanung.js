// Die Buchplanung in den Bücherlisten-Seiten - drei Knöpfe und ein Menü.
//
// Dieselbe Regel wie in app.js und mehrjahresbaende.js: so dumm wie möglich.
// Das Skript rechnet keinen Status aus und entscheidet nichts;
// es schickt die Eingabe an den Server und trägt ein, was zurückkommt.
// Welche Status es gibt, steht in buecherlisten/planung/modelle.py - hier steht
// nirgends eine Liste davon.
//
//   1. Aktualisieren: beide Schuljahre aus IServ holen und die Datei anlegen.
//      Danach wird die Seite neu geladen - sie zeigt dann überall den Stand.
//   2. Liste bestätigen / Bestätigung zurückziehen: zwei Menüs im Kopf der
//      Fach-Ansicht (Kürzel und Datum bzw. nur die Rückfrage). Ob bestätigt
//      werden darf, entscheidet der Server.
//   3. Das Planungsmenü: ein Klick auf eine Buchzeile öffnet den Dialog mit
//      der Buchreihe (Titel, Verlag, Preise - korrigiert wird nur in
//      der Datei, nicht in IServ), Einführung, Ausmusterung und Rücklage
//      dieses Buchs in diesem Fach.
//      Gespeichert wird alles auf einmal - ein Menü, ein Knopf, eine Anfrage
//      (POST /api/buchplanung/buch). Abbrechen verwirft.
//   4. „Buchreihe hinzufügen“ unter der Fach-Liste: dasselbe Menü mit freier
//      ISBN, deren Vorschläge die Bücher anderer Fächer sind
//      (POST /api/buchplanung/buch/neu). Neue Fächer kommen in „Fächer
//      bearbeiten“ dazu (POST /api/buchplanung/faecher).
//   5. Die Änderungsliste: ein Klick auf eine Jahrgangszeile öffnet ihr Buchmenü
//      (<template id="antrag-N">); darin Genehmigen, Ablehnen, Zurücksetzen
//      und die Begründung (POST /api/buchplanung/antrag). Kürzel und Datum
//      setzt der Server aus der IServ-Anmeldung. „Ersetzt durch …“ im Menü wechselt
//      zum Menü des Partners, ohne den Dialog zu schließen.
//
// Der Menü-Inhalt wird NICHT hier gebaut: er steht je Buch fertig gerendert in
// einem <template class="planung-vorlage"> (templates/_buchplanung.html) und
// wird beim Öffnen in den einen Dialog der Seite geklont. Eine zweite Fassung
// der Darstellung in JavaScript wäre genau die Doppelung, die mit der Vorlage
// auseinanderläuft.
//
// Die Menüs der Fach-Seite schicken den Eintrag mit, wie sie ihn beim Öffnen
// gesehen haben (``vorher``). Hat ihn inzwischen jemand anderes geändert,
// antwortet der Server mit 409 und dem neuen Stand, und das Menü
// „Unterschiede“ legt beide nebeneinander (``dreiwege``). Ein 409 ohne neuen
// Stand (die Anträge-Seite vergleicht noch die ganze Datei) lädt nach.
//
// Eine Ausnahme von "rechnet nichts": was ein Klick auf „Leihbar“ in einer
// Zeile des Menüs bewirkt (leihbarSchritt). Das ist Formularbearbeitung - es
// entsteht eine Zeile oder fällt weg -, und man soll sie vor dem Speichern
// sehen. Ob das Ergebnis zulässig ist (keine zwei Zeilen zur selben Zeit),
// prüft trotzdem der Server.

// „leihbar“ gilt je Zeile. Ein Klick auf das Häkchen der Zeile ``nummer``:
//
//   teilen     - die Zeile galt schon vor diesem Schuljahr (``alt``): sie
//                bleibt, wie sie war, endet aber mit dem Vorjahr; darunter
//                beginnt mit dem Schuljahr eine neue mit umgeschaltetem Häkchen.
//   zurueck    - die Zeile beginnt mit diesem oder einem künftigen Schuljahr,
//                und es gibt ihre Vorgängerin (gleicher Jahrgang, endet genau
//                im Jahr vor ihrer Einführung, schon mit dem gewünschten
//                Häkchen): die Zeile fällt weg, und die Vorgängerin läuft weiter.
//   umschalten - sonst (eine künftige oder neue Zeile): nur das Häkchen.
//
// ``zeilen`` stehen da, wie vor dem Klick: {jahrgang, eingefuehrt_ab,
// ausgemustert_nach, leihbar, alt}. Rein, ohne DOM - geprüft mit node
// (tests/test_buchplanung_js.py).
const leihbarSchritt = (function () {
  function jahr(text) {
    const treffer = /^\s*(\d{4})/.exec(text || "");
    return treffer ? Number(treffer[1]) : null;
  }
  return function (zeilen, nummer, schuljahr) {
    const zeile = zeilen[nummer];
    if (zeile.alt) return { art: "teilen" };
    const jetzt = jahr(schuljahr);
    const gewuenscht = !zeile.leihbar;
    const beginn = jahr(zeile.eingefuehrt_ab);
    if (jetzt !== null && beginn !== null && beginn >= jetzt) {
      const vorgaenger = zeilen.findIndex((andere, i) => i !== nummer
        && andere.jahrgang === zeile.jahrgang && andere.leihbar === gewuenscht
        && jahr(andere.ausgemustert_nach) === beginn - 1);
      if (vorgaenger >= 0) return { art: "zurueck", vorgaenger: vorgaenger };
    }
    return { art: "umschalten" };
  };
})();

// Hat jemand anderes einen Eintrag geändert, während sein Menü hier offen war,
// liegen drei Stände vor: ``vorher`` (was das Menü beim Öffnen gesehen hat),
// ``aktuell`` (was jetzt in der Datei steht) und ``eingabe`` (was hier
// eingetragen wurde). Alle drei sind Schnappschüsse derselben Form
// (``eintrag_stand``/``fach_stand`` in app/planungsansicht.py): Feldgruppen
// (``buchreihe``, ``ruecklage``, ``fach``) und ``zeilen``, geschlüsselt nach
// „Jahrgang|Einführung“.
//
// Je Feld - und je Zeile, wenn eine Seite sie gar nicht hat:
//   gleich in aktuell und eingabe   -> das gilt,
//   nur hier geändert               -> die Eingabe gilt,
//   nur dort geändert               -> der neue Stand gilt,
//   beide geändert, verschieden     -> ein Konflikt: das Menü „Unterschiede“
//                                      fragt, vorgewählt ist die Eingabe.
// ``mitWahl`` setzt die Antworten ein. Rein, ohne DOM - geprüft mit node
// (tests/test_buchplanung_js.py).
const dreiwegeVergleich = (function () {
  function stabil(wert) {
    if (wert === undefined || wert === null) return "null";
    if (typeof wert !== "object") return JSON.stringify(wert);
    return "{" + Object.keys(wert).sort()
      .filter((k) => wert[k] !== undefined)
      .map((k) => JSON.stringify(k) + ":" + stabil(wert[k])).join(",") + "}";
  }
  const gleich = (a, b) => stabil(a) === stabil(b);
  // ``{wert}`` - so ist es entschieden; ``null`` - ein Konflikt.
  function entscheide(v, a, e) {
    if (gleich(a, e)) return { wert: a };
    if (gleich(v, a)) return { wert: e };
    if (gleich(v, e)) return { wert: a };
    return null;
  }
  return { gleich: gleich, entscheide: entscheide };
})();

const dreiwege = (function () {
  const entscheide = dreiwegeVergleich.entscheide;
  const alle = (...teile) => [...new Set(teile.flatMap((t) => Object.keys(t || {})))];

  return function (vorher, aktuell, eingabe) {
    vorher = vorher || {};
    aktuell = aktuell || {};
    eingabe = eingabe || {};
    const ergebnis = {};
    const konflikte = [];
    for (const gruppe of alle(vorher, aktuell, eingabe)) {
      const v = vorher[gruppe];
      const a = aktuell[gruppe];
      const e = eingabe[gruppe];
      if (gruppe === "zeilen") {
        ergebnis.zeilen = {};
        for (const schluessel of alle(v, a, e)) {
          const zv = (v || {})[schluessel];
          const za = (a || {})[schluessel];
          const ze = (e || {})[schluessel];
          const ganz = entscheide(zv, za, ze);
          if (ganz) {
            if (ganz.wert !== undefined && ganz.wert !== null) ergebnis.zeilen[schluessel] = ganz.wert;
            continue;
          }
          if (zv && za && ze) {
            const zeile = {};
            for (const feld of alle(zv, za, ze)) {
              const eins = entscheide(zv[feld], za[feld], ze[feld]);
              if (eins) {
                zeile[feld] = eins.wert;
              } else {
                zeile[feld] = ze[feld];
                konflikte.push({ pfad: ["zeilen", schluessel, feld], neu: za[feld], deins: ze[feld], zeile: za });
              }
            }
            ergebnis.zeilen[schluessel] = zeile;
          } else {
            if (ze) ergebnis.zeilen[schluessel] = ze;
            konflikte.push({ pfad: ["zeilen", schluessel], neu: za, deins: ze, zeile: za || ze });
          }
        }
        continue;
      }
      if ((a === null || a === undefined) && (e === null || e === undefined)) {
        ergebnis[gruppe] = null;
        continue;
      }
      const felder = {};
      for (const feld of alle(v, a, e)) {
        const vv = (v || {})[feld];
        const aa = (a || {})[feld];
        const ee = (e || {})[feld];
        const eins = entscheide(vv, aa, ee);
        if (eins) {
          felder[feld] = eins.wert;
        } else {
          felder[feld] = ee;
          konflikte.push({ pfad: [gruppe, feld], neu: aa, deins: ee });
        }
      }
      ergebnis[gruppe] = felder;
    }
    return { ergebnis: ergebnis, konflikte: konflikte };
  };
})();

// ``wahl[i]`` ist "neu" oder "deins" für ``konflikte[i]``.
function mitWahl(ergebnis, konflikte, wahl) {
  const stand = JSON.parse(JSON.stringify(ergebnis));
  konflikte.forEach((konflikt, i) => {
    if (wahl[i] !== "neu") return;
    let ziel = stand;
    for (const teil of konflikt.pfad.slice(0, -1)) {
      if (ziel[teil] === undefined || ziel[teil] === null) ziel[teil] = {};
      ziel = ziel[teil];
    }
    const letzter = konflikt.pfad[konflikt.pfad.length - 1];
    if (konflikt.neu === undefined) delete ziel[letzter];
    else ziel[letzter] = konflikt.neu;
  });
  return stand;
}

// ── Der Zeitstrahl im Menü „Unterschiede“ ───────────────────────────────────
//
// Einführung und Ausmusterung lassen sich nicht Feld für Feld zusammenführen
// (Regel von Niklas, 2026-12-04). Verglichen wird je Jahrgang:
//
// 1. Neuer Stand wie ``vorher``: die Eingabe gilt.
// 2. Eingabe wie ``vorher``: der neue Stand gilt.
// 3. Neuer Stand wie Eingabe: passt.
// 4. Sonst haben beide den Jahrgang geändert. Die Zeilen werden zu Punkten:
//    „ab“ (leer: seit jeher) und „bis“ (leer: ohne Ausmusterung), jeweils mit
//    „leihbar“ und ihrer Bemerkung. Sind die Punkte beider Seiten dieselben,
//    werden nur die Bemerkungen verglichen wie Preis und Titel (``dreiwege``:
//    was nur eine Seite geändert hat, gilt; sonst die Tabelle oben). Sonst
//    steht der Jahrgang im Menü - vom ersten bis zum letzten Punkt, den nur
//    eine Seite hat. Jeder solche Punkt hat ein eigenes Häkchen (vorgewählt:
//    die Eingabe); Punkte beider Seiten stehen fest, ihre Bemerkung wie oben.
//
// Ob die Wahl aufgeht, prüft die Kette: auf jede Einführung folgt eine
// Ausmusterung derselben Art oder „ohne Ausmusterung“, auf jede Ausmusterung
// eine Einführung oder nichts; im selben Schuljahr kommt die Einführung zuerst.
//
// ``zeitstrahl`` gibt ``dreiwege`` ohne die Zeilen zurück, dazu die Konflikte
// der Bemerkungen und je Jahrgang einen ``strahl``; ``mitZeitstrahl`` baut aus
// der Wahl die Zeilen, ``zeitstrahlBild`` rechnet, was im Menü steht. Rein,
// ohne DOM - geprüft mit node (tests/test_buchplanung_js.py).
const ZEITFELDER = ["eingefuehrt_ab", "ausgemustert_nach"];

function schuljahrZahl(text) {
  const treffer = /^\s*(\d{4})/.exec(text || "");
  return treffer ? Number(treffer[1]) : null;
}

const zeitwahlId = (jahrgang, punkt) => jahrgang + ":" + punkt;
const alsText = (wert) => (wert === undefined || wert === null ? "" : wert);
const kurzesSj = (jahr) => jahr + "/" + String(jahr + 1).slice(2);

// Die Punkte und ihre Kette. ``jahr`` ist ``null`` für seit jeher („ab“) bzw.
// ohne Ausmusterung („bis“); die Kennung ``id`` ist Art, Jahr und leihbar.
const kette = (function () {
  const FELD = { ab: ["eingefuehrt_ab", "bemerkung_einfuehrung"],
                 bis: ["ausgemustert_nach", "bemerkung_ausmusterung"] };

  function punkteDerZeile(zeile) {
    const leihbar = Boolean(zeile.leihbar);
    return ["ab", "bis"].map((typ) => {
      const jahr = schuljahrZahl(zeile[FELD[typ][0]]);
      return {
        id: typ + ":" + (jahr === null ? "-" : jahr) + ":" + (leihbar ? "L" : "K"),
        typ: typ, jahr: jahr, leihbar: leihbar,
        text: jahr === null ? "" : alsText(zeile[FELD[typ][0]]).trim(),
        bemerkung: alsText(zeile[FELD[typ][1]]),
      };
    });
  }

  const ort = (p) => (p.jahr !== null ? p.jahr : p.typ === "ab" ? -Infinity : Infinity);
  function vergleiche(x, y) {
    const ox = ort(x);
    const oy = ort(y);
    if (ox !== oy) return ox < oy ? -1 : 1;
    if (x.typ !== y.typ) return x.typ === "ab" ? -1 : 1;
    return Number(y.leihbar) - Number(x.leihbar);
  }
  const sortiert = (punkte) => punkte.slice().sort(vergleiche);

  // Darf ``nach`` auf ``vor`` folgen? ``null`` ist Anfang bzw. Ende.
  function passt(vor, nach) {
    if (vor === null) return nach === null || nach.typ === "ab";
    if (vor.typ === "ab") return nach !== null && nach.typ === "bis" && nach.leihbar === vor.leihbar;
    if (vor.jahr === null) return nach === null;
    return nach === null || nach.typ === "ab";
  }

  // Die Stellen, an denen die Kette bricht: ``i`` heißt zwischen ``punkte[i]``
  // und ``punkte[i + 1]`` (-1: vor dem ersten, ``length - 1``: nach dem letzten).
  function brueche(punkte) {
    const stellen = [];
    for (let i = -1; i < punkte.length; i++) {
      const vor = i < 0 ? null : punkte[i];
      const nach = i + 1 < punkte.length ? punkte[i + 1] : null;
      if (!passt(vor, nach)) stellen.push(i);
    }
    return stellen;
  }

  // Der Abschnitt, in dem gewählt wird: vom ersten bis zum letzten Punkt, den
  // nur eine Seite hat - die Kennungen aller Punkte darin, oder ``null``.
  // Außerhalb stehen nur Punkte beider Seiten, also geht „alles vom neuen
  // Stand“ wie „alles aus der Eingabe“ darin auf.
  function abschnitt(punkte) {
    const alle = Object.values(punkte);
    const orte = alle.filter((p) => p.neu !== p.deins).map(ort);
    if (!orte.length) return null;
    const unten = Math.min(...orte);
    const oben = Math.max(...orte);
    return alle.filter((p) => ort(p) >= unten && ort(p) <= oben).map((p) => p.id);
  }

  // Die Punkte, die mit ``wahl`` gelten - außerhalb des Abschnitts die beider Seiten.
  function gewaehlt(strahl, wahl) {
    const drin = new Set(strahl.abschnitt || []);
    return sortiert(Object.values(strahl.punkte).filter((p) => {
      if (p.neu && p.deins) return true;
      if (!drin.has(p.id)) return false;
      const id = zeitwahlId(strahl.jahrgang, p.id);
      return id in wahl ? Boolean(wahl[id]) : p.deins;
    }));
  }

  // Zeilen aus der Kette: jede Einführung bis zur nächsten Ausmusterung ihrer Art.
  // Bricht die Kette, entsteht trotzdem etwas Zeichenbares.
  function zeilen(punkte, jahrgang, bemerkung) {
    const vergeben = new Set();
    const ergebnis = [];
    punkte.forEach((p, i) => {
      if (p.typ !== "ab") return;
      let ende = null;
      for (let j = i + 1; j < punkte.length && ende === null; j++) {
        if (punkte[j].typ === "bis" && punkte[j].leihbar === p.leihbar && !vergeben.has(j)) {
          vergeben.add(j);
          ende = punkte[j];
        }
      }
      ergebnis.push({
        jahrgang: jahrgang, eingefuehrt_ab: p.text, ausgemustert_nach: ende ? ende.text : "",
        leihbar: p.leihbar, bemerkung_einfuehrung: bemerkung(p),
        bemerkung_ausmusterung: ende ? bemerkung(ende) : "",
      });
    });
    return ergebnis;
  }

  function name(p) {
    const art = "„" + (p.leihbar ? "leihbar" : "nicht leihbar") + "“";
    if (p.typ === "ab") return art + (p.jahr === null ? " seit jeher" : " ab " + kurzesSj(p.jahr));
    return art + (p.jahr === null ? " ohne Ausmusterung" : " bis " + kurzesSj(p.jahr));
  }

  // Was an der ersten Bruchstelle nicht stimmt, als Satz - sonst ``null``.
  function fehler(punkte, jahrgang) {
    const [stelle] = brueche(punkte);
    if (stelle === undefined) return null;
    const vor = stelle < 0 ? null : punkte[stelle];
    const nach = stelle + 1 < punkte.length ? punkte[stelle + 1] : null;
    let satz;
    if (vor === null) {
      satz = name(nach) + " hat keine Einführung davor.";
    } else if (nach === null) {
      satz = "Bei " + name(vor) + " fehlt die Ausmusterung oder „bis –“.";
    } else if (vor.typ === "ab" && nach.typ === "ab") {
      satz = "„" + (nach.leihbar ? "leihbar" : "nicht leihbar") + "“"
        + (nach.jahr === null ? " seit jeher" : " ab " + kurzesSj(nach.jahr))
        + " beginnt, bevor „" + (vor.leihbar ? "leihbar" : "nicht leihbar") + "“ ausgemustert ist.";
    } else if (vor.typ === "ab") {
      satz = name(vor) + " endet mit einer Ausmusterung von „"
        + (nach.leihbar ? "leihbar" : "nicht leihbar") + "“.";
    } else {
      satz = name(vor) + " und " + name(nach) + " widersprechen sich.";
    }
    return "Jg. " + jahrgang + ": " + satz + " Bitte „ab“ oder „bis“ anders wählen.";
  }

  return { punkteDerZeile: punkteDerZeile, sortiert: sortiert, abschnitt: abschnitt,
           gewaehlt: gewaehlt, zeilen: zeilen, fehler: fehler, ort: ort };
})();

const zeitstrahl = (function () {
  const entscheide = dreiwegeVergleich.entscheide;
  const ohneZeilen = (stand) => {
    const kopie = Object.assign({}, stand || {});
    delete kopie.zeilen;
    return kopie;
  };

  // Ein Jahrgang. ``quelle`` (neu | deins) heißt: die Zeilen dieser Seite
  // gelten, wie sie sind. Sonst die Punkte beider Seiten mit ihrer Bemerkung.
  function strahlDes(jahrgang, v, a, e, konflikte) {
    const vomJahrgang = (zeilen) => Object.entries(zeilen).filter(([, z]) => z.jahrgang === jahrgang);
    const alt = vomJahrgang(v);
    const neu = vomJahrgang(a);
    const deins = vomJahrgang(e);
    const strahl = {
      jahrgang: jahrgang, quelle: null, punkte: {}, abschnitt: null, zeigen: false,
      neu: Object.fromEntries(neu), deins: Object.fromEntries(deins),
    };
    // Was ein Jahrgang ist: seine Punkte mit Bemerkung, gleich welcher Schlüssel.
    const gestalt = (liste) => liste.flatMap(([, z]) => kette.punkteDerZeile(z)
      .map((p) => p.id + "\u0000" + p.bemerkung)).sort().join("\u0001");
    const [gv, ga, ge] = [alt, neu, deins].map(gestalt);
    if (ga === gv) strahl.quelle = "deins";
    else if (ge === gv || ge === ga) strahl.quelle = "neu";
    if (strahl.quelle) return strahl;

    const vorher = {};
    for (const [, zeile] of alt) {
      for (const p of kette.punkteDerZeile(zeile)) vorher[p.id] = p.bemerkung;
    }
    const punkte = strahl.punkte;
    for (const [seite, liste] of [["deins", deins], ["neu", neu]]) {
      for (const [, zeile] of liste) {
        for (const p of kette.punkteDerZeile(zeile)) {
          const punkt = punkte[p.id] || (punkte[p.id] = {
            id: p.id, typ: p.typ, jahr: p.jahr, leihbar: p.leihbar, text: p.text,
            neu: false, deins: false, bemerkungen: {},
          });
          punkt[seite] = true;
          punkt.bemerkungen[seite] = p.bemerkung;
        }
      }
    }
    for (const p of Object.values(punkte)) {
      if (p.neu && p.deins) {
        const fest = entscheide(p.id in vorher ? vorher[p.id] : undefined,
                                p.bemerkungen.neu, p.bemerkungen.deins);
        if (fest) {
          p.bemerkung = fest.wert;
        } else {
          p.bemerkung = p.bemerkungen.deins;
          konflikte.push({ pfad: ["_bemerkung", zeitwahlId(jahrgang, p.id)],
                           neu: p.bemerkungen.neu, deins: p.bemerkungen.deins,
                           punkt: { jahrgang: jahrgang, typ: p.typ, text: p.text } });
        }
      } else {
        p.bemerkung = p.bemerkungen[p.neu ? "neu" : "deins"];
      }
      delete p.bemerkungen;
    }
    strahl.abschnitt = kette.abschnitt(punkte);
    strahl.zeigen = strahl.abschnitt !== null;
    return strahl;
  }

  return function (vorher, aktuell, eingabe) {
    const basis = dreiwege(ohneZeilen(vorher), ohneZeilen(aktuell), ohneZeilen(eingabe));
    const ergebnis = basis.ergebnis;
    const konflikte = basis.konflikte.slice();
    const strahlen = [];
    if (![vorher, aktuell, eingabe].some((stand) => stand && stand.zeilen)) {
      return { ergebnis: ergebnis, konflikte: konflikte, strahlen: strahlen };
    }
    const v = (vorher && vorher.zeilen) || {};
    const a = (aktuell && aktuell.zeilen) || {};
    const e = (eingabe && eingabe.zeilen) || {};
    const jahrgaenge = [...new Set([v, a, e].flatMap((z) => Object.values(z).map((x) => x.jahrgang)))]
      .sort((x, y) => x - y);
    for (const jahrgang of jahrgaenge) strahlen.push(strahlDes(jahrgang, v, a, e, konflikte));
    const abgleich = { ergebnis: ergebnis, konflikte: konflikte, strahlen: strahlen };
    ergebnis.zeilen = {};
    ergebnis.zeilen = mitZeitstrahl(abgleich, [], {}).zeilen;
    return abgleich;
  };
})();

// Die Zeilen eines Jahrgangs: die der ``quelle`` mit ihren Schlüsseln, sonst
// wie die Wahl sie bestimmt, unter Schlüsseln des
// neuen Stands (``bisher_ab`` beim Speichern): erst dieselbe Einführung, dann
// dieselbe Einführung mit anderem „leihbar“, dann eine übrige Zeile derselben
// Art, dann der Schlüssel der Eingabe; sonst ist die Zeile neu.
// ``wahl[zeitwahlId(...)]`` ist ``true``, wenn ein Punkt gelten soll.
function zeilenDesStrahls(strahl, wahl, bemerkungen, vergeben) {
  if (strahl.quelle) {
    const zeilen = {};
    for (const [schluessel, zeile] of Object.entries(strahl[strahl.quelle])) {
      vergeben.add(schluessel);
      zeilen[schluessel] = Object.assign({}, zeile);
    }
    return zeilen;
  }
  const bemerkung = (p) => {
    const id = zeitwahlId(strahl.jahrgang, p.id);
    return id in bemerkungen ? alsText(bemerkungen[id]) : p.bemerkung;
  };
  const zeilen = kette.zeilen(kette.gewaehlt(strahl, wahl), strahl.jahrgang, bemerkung);
  const ergebnis = {};
  const frei = (k) => !vergeben.has(k);
  const ab = (z) => schuljahrZahl(z.eingefuehrt_ab);
  const offen = zeilen.slice();
  const ordne = (finde) => {
    for (const zeile of offen.slice()) {
      const schluessel = finde(zeile);
      if (schluessel === undefined) continue;
      vergeben.add(schluessel);
      ergebnis[schluessel] = zeile;
      offen.splice(offen.indexOf(zeile), 1);
    }
  };
  const neu = Object.entries(strahl.neu).sort(([, x], [, y]) => (ab(x) || 0) - (ab(y) || 0));
  ordne((z) => (neu.find(([k, x]) => frei(k) && ab(x) === ab(z) && Boolean(x.leihbar) === z.leihbar) || [])[0]);
  ordne((z) => (neu.find(([k, x]) => frei(k) && ab(x) === ab(z)) || [])[0]);
  ordne((z) => (neu.find(([k, x]) => frei(k) && Boolean(x.leihbar) === z.leihbar) || [])[0]);
  ordne((z) => (Object.entries(strahl.deins).find(([k, x]) => frei(k) && !(k in strahl.neu)
    && ab(x) === ab(z) && Boolean(x.leihbar) === z.leihbar) || [])[0]);
  let nummer = 0;
  for (const zeile of offen) {
    let schluessel;
    do { schluessel = "neu:" + strahl.jahrgang + ":" + (nummer += 1); } while (!frei(schluessel));
    vergeben.add(schluessel);
    ergebnis[schluessel] = zeile;
  }
  return ergebnis;
}

// Der ganze Stand: erst die Haken der Tabelle (``mitWahl``), dann die Zeitstrahlen.
function mitZeitstrahl(abgleich, wahlTabelle, wahlZeit) {
  const stand = mitWahl(abgleich.ergebnis, abgleich.konflikte, wahlTabelle || []);
  const bemerkungen = stand._bemerkung || {};
  delete stand._bemerkung;
  if (!abgleich.strahlen.length && !stand.zeilen) return stand;
  stand.zeilen = {};
  const vergeben = new Set();
  for (const strahl of abgleich.strahlen) {
    Object.assign(stand.zeilen, zeilenDesStrahls(strahl, wahlZeit || {}, bemerkungen, vergeben));
  }
  return stand;
}

// Was der Zeitstrahl eines Jahrgangs zeigt - die Schuljahre des Abschnitts;
// Schuljahre darin ohne „ab“ oder „bis“ sind eine Zeile „⋮“.
//
//   zeilen   - je Zeile: ``sj`` („2027/28“ oder „⋮“), ``titel`` (alle Schuljahre)
//   kaesten  - je Zeile der Datei ein Kasten: ``seite`` neu | mitte | deins,
//              ``von``/``bis`` (Zeilennummern), ``leihbar``, offene Kanten,
//              ``halb`` (links | rechts, wenn sich die Auswahl überschneidet) und
//              an den Seiten ``eintraege`` - „ab …“ oben, „bis …“ unten, mit
//              ``wahl`` (die Kennung), wo ein Häkchen hingehört
//   marken   - das Schuljahr in jedem Kasten der Mitte, ohne Kasten mittig
//   leer     - Zeilen ohne Buch in der Mitte
//   fehler   - Text, wenn die gewählte Kette nicht aufgeht, sonst ``null``
const zeitstrahlBild = (function () {
  return function (strahl, stand, wahl) {
    wahl = wahl || {};
    if (!strahl.abschnitt) return null;
    const jahrgang = strahl.jahrgang;
    const drin = new Set(strahl.abschnitt);
    const imAbschnitt = strahl.abschnitt.map((id) => strahl.punkte[id]);
    const jahre = imAbschnitt.filter((p) => p.jahr !== null).map((p) => p.jahr);
    if (!jahre.length) return null;
    let von = Math.min(...jahre);
    let bis = Math.max(...jahre);
    // Seit jeher bzw. ohne Ausmusterung: ein Schuljahr davor bzw. danach zeigen.
    if (imAbschnitt.some((p) => p.jahr === null && p.typ === "ab")) von -= 1;
    if (imAbschnitt.some((p) => p.jahr === null && p.typ === "bis")) bis += 1;

    const ergebnis = Object.values(stand.zeilen || {}).filter((z) => z.jahrgang === jahrgang);
    const alle = Object.values(strahl.neu).concat(Object.values(strahl.deins), ergebnis);
    // Spannend ist ein Schuljahr mit einem „ab“ oder „bis“ - sonst „⋮“.
    const spannend = new Set();
    for (const z of alle) {
      for (const feld of ZEITFELDER) {
        const j = schuljahrZahl(z[feld]);
        if (j !== null) spannend.add(j);
      }
    }
    const gruppen = [];
    for (let j = von; j <= bis; j++) {
      const letzte = gruppen[gruppen.length - 1];
      if (!spannend.has(j) && letzte && !letzte.spannend) letzte.jahre.push(j);
      else gruppen.push({ spannend: spannend.has(j), jahre: [j] });
    }
    const zeileVon = (j) => gruppen.findIndex((g) => g.jahre.includes(j));
    const zeilen = gruppen.map((g) => ({
      sj: g.spannend ? kurzesSj(g.jahre[0]) : "⋮", ruhig: !g.spannend,
      titel: g.jahre.map(kurzesSj).join(", "),
    }));

    function lage(zeile) {
      const beginn = schuljahrZahl(zeile.eingefuehrt_ab);
      const ende = schuljahrZahl(zeile.ausgemustert_nach);
      if ((ende !== null && ende < von) || (beginn !== null && beginn > bis)) return null;
      const offenOben = beginn === null || beginn < von;
      const offenUnten = ende === null || ende > bis;
      const oben = offenOben ? 0 : zeileVon(beginn);
      return { von: oben, bis: Math.max(oben, offenUnten ? gruppen.length - 1 : zeileVon(ende)),
               offenOben: offenOben, offenUnten: offenUnten };
    }

    const gilt = new Set(kette.gewaehlt(strahl, wahl).map((p) => p.id));
    const kaesten = [];
    for (const seite of ["neu", "deins"]) {
      for (const zeile of Object.values(strahl[seite])) {
        const l = lage(zeile);
        if (!l) continue;
        const eintraege = kette.punkteDerZeile(zeile).map((punkt) => {
          const p = strahl.punkte[punkt.id];
          const waehlbar = drin.has(p.id) && !(p.neu && p.deins);
          const sichtbar = p.jahr !== null && p.jahr >= von && p.jahr <= bis;
          if (!sichtbar && !waehlbar) return null;
          return {
            text: (p.typ === "ab" ? "ab " : "bis ") + (p.jahr === null ? "–" : kurzesSj(p.jahr)),
            wahl: waehlbar ? zeitwahlId(jahrgang, p.id) : null,
            gewaehlt: waehlbar && gilt.has(p.id),
          };
        });
        kaesten.push(Object.assign({
          seite: seite, leihbar: Boolean(zeile.leihbar), halb: null, ueberschneidung: false,
          eintraege: l.von === l.bis ? eintraege.filter(Boolean)
            : eintraege.map((x) => x || { text: "", wahl: null, gewaehlt: false }),
        }, l));
      }
    }

    const lagen = ergebnis.map(lage);
    const schneidet = (x, y) => x && y && y.von <= x.bis && x.von <= y.bis;
    const mitte = [];
    ergebnis.forEach((zeile, i) => {
      const l = lagen[i];
      if (!l) return;
      const ueber = lagen.some((m, j) => j !== i && schneidet(l, m));
      const zweiter = lagen.some((m, j) => j < i && schneidet(l, m));
      const kasten = Object.assign({
        seite: "mitte", leihbar: Boolean(zeile.leihbar), eintraege: [],
        halb: ueber ? (zweiter ? "rechts" : "links") : null, ueberschneidung: ueber,
      }, l);
      mitte.push(kasten);
      kaesten.push(kasten);
    });
    const marken = [];
    const leer = [];
    zeilen.forEach((z, i) => {
      const dort = mitte.filter((k) => k.von <= i && i <= k.bis);
      if (!dort.length) {
        leer.push(i);
        marken.push({ zeile: i, sj: z.sj, ruhig: z.ruhig, titel: z.titel, halb: null });
      }
      for (const k of dort) marken.push({ zeile: i, sj: z.sj, ruhig: z.ruhig, titel: z.titel, halb: k.halb });
    });

    const fehler = kette.fehler(kette.gewaehlt(strahl, wahl), jahrgang);
    return { jahrgang: jahrgang, zeilen: zeilen, kaesten: kaesten, marken: marken, leer: leer, fehler: fehler };
  };
})();

// Wie ein Konflikt im Menü „Unterschiede“ dasteht: was, und beide Werte als Text.
const beschreibe = (function () {
  const namen = {
    "buchreihe.titel": "Titel", "buchreihe.verlag": "Verlag",
    "buchreihe.neupreis": "Neupreis", "buchreihe.leihgebuehr": "Leihgebühr",
    "buchreihe.bemerkung": "Bemerkung zum Buch",
    "ruecklage.anzahl": "Rücklage: Exemplare", "ruecklage.bemerkung": "Rücklage: Bemerkung",
    "fach.kuerzel": "Kürzel", "fach.datum": "Datum",
  };
  const zeilenfelder = {
    jahrgang: "Jahrgang", leihbar: "Leihbar", eingefuehrt_ab: "Einführung",
    ausgemustert_nach: "Ausmusterung", bemerkung_einfuehrung: "Bemerkung zur Einführung",
    bemerkung_ausmusterung: "Bemerkung zur Ausmusterung",
  };
  function wert(feld, inhalt) {
    if (inhalt === undefined || inhalt === null || inhalt === "") return "–";
    if (inhalt === true) return "ja";
    if (inhalt === false) return "nein";
    if (feld === "neupreis" || feld === "leihgebuehr") {
      return Number(inhalt).toFixed(2).replace(".", ",") + " €";
    }
    if (feld === "datum") {
      const teile = /^(\d{4})-(\d{2})-(\d{2})$/.exec(inhalt);
      if (teile) return teile[3] + "." + teile[2] + "." + teile[1];
    }
    return String(inhalt);
  }
  function zeilenname(zeile) {
    if (!zeile) return "Jahrgang";
    return "Jg. " + zeile.jahrgang + (zeile.eingefuehrt_ab ? " (ab " + zeile.eingefuehrt_ab + ")" : "");
  }
  function zeilentext(zeile) {
    if (!zeile) return "nicht vorhanden";
    const teile = ["Jg. " + zeile.jahrgang];
    if (zeile.eingefuehrt_ab) teile.push("ab " + zeile.eingefuehrt_ab);
    if (zeile.bemerkung_einfuehrung) teile.push(zeile.bemerkung_einfuehrung);
    if (zeile.ausgemustert_nach) teile.push("bis " + zeile.ausgemustert_nach);
    if (zeile.bemerkung_ausmusterung) teile.push(zeile.bemerkung_ausmusterung);
    teile.push(zeile.leihbar ? "leihbar" : "Kaufbuch");
    return teile.join(", ");
  }
  return function (konflikt) {
    const pfad = konflikt.pfad;
    if (pfad[0] === "_bemerkung") {
      // Die Bemerkung zu einem Punkt, den beide Seiten haben (``zeitstrahl``).
      const p = konflikt.punkt;
      const wo = p.typ === "ab" ? (p.text ? "ab " + p.text : "eingeführt")
        : (p.text ? "bis " + p.text : "ohne Ausmusterung");
      return { feld: "Jg. " + p.jahrgang + " (" + wo + "): " + zeilenfelder[
        p.typ === "ab" ? "bemerkung_einfuehrung" : "bemerkung_ausmusterung"],
               neu: wert(null, konflikt.neu), deins: wert(null, konflikt.deins) };
    }
    if (pfad[0] === "zeilen" && pfad.length === 2) {
      return { feld: zeilenname(konflikt.zeile), neu: zeilentext(konflikt.neu),
               deins: zeilentext(konflikt.deins) };
    }
    if (pfad[0] === "zeilen") {
      return { feld: zeilenname(konflikt.zeile) + ": " + (zeilenfelder[pfad[2]] || pfad[2]),
               neu: wert(pfad[2], konflikt.neu), deins: wert(pfad[2], konflikt.deins) };
    }
    return { feld: namen[pfad.join(".")] || pfad.join("."),
             neu: wert(pfad[1], konflikt.neu), deins: wert(pfad[1], konflikt.deins) };
  };
})();

if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    leihbarSchritt, dreiwege, mitWahl, beschreibe, zeitstrahl, mitZeitstrahl, zeitstrahlBild,
  };
}

// In der Bücherliste steht „Leihbar“ halb, wenn das Buch in den Jahrgängen
// einer Zeile teils leihbar ist, teils nicht. Halb gibt es nur als
// Eigenschaft, nicht als Attribut - die Vorlage setzt ``data-teilweise``.
if (typeof document !== "undefined") {
  for (const feld of document.querySelectorAll("input.nur-lesen[data-teilweise]")) {
    feld.indeterminate = true;
  }
}

// Ist ein Buch teils leihbar, teils nicht, stehen in „Leihbar“ und „Jahrgang“
// je zwei Teilzeilen (.teilzeile in buecherliste_gruppe.html). Die beiden
// Teilzeilen einer Gruppe sind gleich hoch - die Gruppen untereinander nicht
// (Entscheidung 2026-10-31). Das kann CSS über zwei Zellen hinweg nicht, also
// misst es dieses Skript: beim Laden und wenn sich die Breite ändert. Die
// letzte Gruppe reicht bis zum Boden der Zeile, falls die höher ist (etwa
// durch einen umgebrochenen Titel).
function gleicheTeilzeilenAn() {
  for (const zeile of document.querySelectorAll("tr")) {
    const zellen = [...zeile.querySelectorAll(":scope > td.teilzeilen")];
    if (zellen.length < 2) continue;
    const spalten = zellen.map((zelle) => [...zelle.querySelectorAll(":scope > .teilzeile")]);
    for (const teile of spalten) for (const teil of teile) teil.style.minHeight = "";
    // Die Zelle des Fachs (Verlags-Ansicht) hat je Fach eine Gruppe, die über
    // `data-umfasst` Teilzeilen der anderen Zellen reicht: sie ist so hoch wie
    // diese zusammen und gibt selbst keine Höhe vor.
    const gruppiert = (teile) => teile.length > 0 && teile[0].dataset.umfasst !== undefined;
    const glatt = spalten.filter((teile) => !gruppiert(teile));
    if (glatt.length === 0) continue;
    const anzahl = Math.min(...glatt.map((teile) => teile.length));
    const hoehen = [];
    for (let i = 0; i < anzahl; i += 1) {
      const hoehe = Math.max(...glatt.map((teile) => teile[i].getBoundingClientRect().height));
      for (const teile of glatt) teile[i].style.minHeight = hoehe + "px";
      hoehen.push(hoehe);
    }
    for (const teile of spalten.filter(gruppiert)) {
      let stelle = 0;
      for (const gruppe of teile) {
        const bis = stelle + Number(gruppe.dataset.umfasst);
        gruppe.style.minHeight = hoehen.slice(stelle, bis).reduce((a, b) => a + b, 0) + "px";
        stelle = bis;
      }
    }
    const rest = zellen[0].getBoundingClientRect().height - hoehen.reduce((a, b) => a + b, 0);
    if (rest > 0 && anzahl) {
      for (const teile of spalten) {
        const letzte = teile[teile.length - 1];
        letzte.style.minHeight = parseFloat(letzte.style.minHeight) + rest + "px";
      }
    }
  }
}

if (typeof window !== "undefined" && typeof document !== "undefined") {
  gleicheTeilzeilenAn();
  let geplant = false;
  window.addEventListener("resize", () => {
    if (geplant) return;
    geplant = true;
    window.requestAnimationFrame(() => {
      geplant = false;
      gleicheTeilzeilenAn();
    });
  });
}

(function () {
  if (typeof document === "undefined") return;
  const wurzel = document.getElementById("buchplanung");
  if (!wurzel) return;
  const schuljahr = wurzel.dataset.schuljahr;
  const menue = document.getElementById("planungsmenue");
  const leerzeile = document.getElementById("planung-leerzeile");
  const fehlermenue = document.getElementById("fehlermenue");

  // ── Meldungen ─────────────────────────────────────────────────────────────
  //
  // Eine Zeile mit Meldungen unter dem Kopf gibt es nicht (Entscheidung
  // 2026-10-30). Was ein Menü meldet - eine fehlende Eingabe, eine Ablehnung
  // durch den Server -, steht rot in dessen Fuß, über den Knöpfen. Alles
  // andere (Server nicht erreichbar, Datei geändert, Abgleich gescheitert)
  // öffnet das Fehlermenü; ``danach`` läuft, wenn es geschlossen wird.

  function meldeImMenue(dialog, text) {
    const ziel = dialog && dialog.querySelector("[data-planung-meldung]");
    if (!ziel) {
      if (text) zeigeFehler(text);
      return;
    }
    nimmWarnungZurueck(dialog);
    ziel.textContent = text;
    // Nur die Fehlerklasse setzen: welche Grundklassen die Stelle trägt, sagt
    // die Vorlage, nicht dieses Skript.
    ziel.classList.add("fehlerhaft");
    ziel.hidden = !text;
  }

  // Würde das Speichern die Bestätigung der Liste kosten, schreibt der Server
  // nicht, sondern nennt die Gründe. Dann steht über den Knöpfen gelb, woran
  // es liegt, und „Speichern“ heißt „Trotzdem speichern“. Jede Änderung im
  // Menü nimmt das zurück; beim nächsten Speichern fragt der Server neu.
  function zeigeWarnung(dialog, gruende) {
    const ziel = dialog.querySelector("[data-planung-meldung]");
    const knopf = dialog.querySelector(".modal-footer .btn-primary");
    ziel.textContent = "Die Bestätigung der Liste verfällt durch: " + gruende.join("; ") +
      ". Trotzdem speichern?";
    ziel.classList.remove("fehlerhaft");
    ziel.classList.add("warnung");
    ziel.hidden = false;
    if (!knopf.dataset.text) knopf.dataset.text = knopf.textContent;
    knopf.textContent = "Trotzdem speichern";
    dialog.dataset.verfallOk = "1";
  }

  function nimmWarnungZurueck(dialog) {
    if (!dialog || !dialog.dataset.verfallOk) return;
    delete dialog.dataset.verfallOk;
    const ziel = dialog.querySelector("[data-planung-meldung]");
    const knopf = dialog.querySelector(".modal-footer .btn-primary");
    ziel.classList.remove("warnung");
    ziel.textContent = "";
    ziel.hidden = true;
    if (knopf.dataset.text) knopf.textContent = knopf.dataset.text;
  }

  for (const art of ["input", "change"]) {
    document.addEventListener(art, (ereignis) => {
      const dialog = ereignis.target.closest && ereignis.target.closest("dialog");
      if (dialog && !dialog.dataset.speichert) nimmWarnungZurueck(dialog);
    }, true);
  }

  let nachDemFehler = null;
  function zeigeFehler(text, danach) {
    if (!fehlermenue) {
      window.alert(text);
      if (danach) danach();
      return;
    }
    fehlermenue.querySelector("[data-fehlermenue-text]").textContent = text;
    nachDemFehler = danach || null;
    if (!fehlermenue.open) fehlermenue.showModal();
  }

  if (fehlermenue) {
    fehlermenue.addEventListener("close", () => {
      const danach = nachDemFehler;
      nachDemFehler = null;
      if (danach) danach();
    });
    if (fehlermenue.hasAttribute("data-sofort")) fehlermenue.showModal();
  }

  // Während gespeichert wird, liegt über dem Menü ein grauer Schleier mit
  // „Wird gespeichert…“ in der Mitte; darunter lässt sich nichts ändern. Ohne
  // Menü (der Abgleich aus der Kopfzeile) deckt er die ganze Seite ab.
  function verschleiere(dialog, text) {
    const schleier = document.createElement("div");
    schleier.className = dialog ? "speicher-schleier" : "speicher-schleier seiten-schleier";
    schleier.setAttribute("role", "status");
    const satz = document.createElement("span");
    satz.textContent = text;
    schleier.appendChild(satz);
    const gesperrt = dialog ? [...dialog.children] : [];
    for (const teil of gesperrt) teil.inert = true;
    if (dialog) dialog.dataset.speichert = "1";
    (dialog || document.body).appendChild(schleier);
    return {
      text(neu) { satz.textContent = neu; },
      weg() {
        schleier.remove();
        for (const teil of gesperrt) teil.inert = false;
        if (dialog) delete dialog.dataset.speichert;
      },
    };
  }

  // ── Planungsdatei anlegen (Vorgabe vom 2026-12-04) ─────────────────────────
  //
  // Der erste Klick schickt den Weg. Die Kopie bekommt gleich Fächer und
  // Wahlregeln des Vorjahrs (Schritt 2). Aus IServ kommt ein ``token``
  // zurück, und es geht in bis zu zwei Schritten weiter:
  //   1. fragt der Server nach Fach und Jahrgang (``auswahl``): je Buch eine
  //      Tabelle, Fächer in den Zeilen, Jahrgänge in den Spalten, vorbelegt
  //      mit der Vorauswahl. „Weiter“ schickt die Häkchen.
  //   2. Fächer und Wahlregeln (``faecher``, das HTML aus _faechermenue.html,
  //      ``anlegeschritt``) - gebaut wie „Fächer bearbeiten“ und genauso zu
  //      bedienen, darum trägt das Menü dann auch dessen Klasse. „Anlegen“
  //      schickt Auswahl, Fächer, Jahrgänge und Regeln; erst das schreibt.
  // Wird das Menü geschlossen, beginnt das Anlegen beim nächsten Öffnen neu.

  function setzeAnlegeknopf(dialog, text) {
    dialog.querySelector('[data-planung="anlegen"]').textContent = text;
  }
  function passeAnlegeknopfAn(dialog) {
    setzeAnlegeknopf(dialog, "Weiter");
  }

  function zeigeFaecherschritt(dialog, html) {
    const ziel = dialog.querySelector("[data-anlegen-faecher]");
    ziel.innerHTML = html;
    for (const feld of ziel.querySelectorAll("[data-teile]")) {
      feld.dataset.zusammengesetzt = feld.value;
    }
    dialog.querySelector("[data-anlegen-wege]").hidden = true;
    dialog.querySelector("[data-anlegen-auswahl]").hidden = true;
    ziel.hidden = false;
    dialog.classList.add("faecher-modal");
    dialog.dataset.schritt = "faecher";
    setzeAnlegeknopf(dialog, "Anlegen");
    richteFaecherEin(dialog);
    const erstes = ziel.querySelector('[data-faecher-zeile] [data-feld="kuerzel"]');
    if (erstes) erstes.focus();
  }

  // Die Optionen einer vorgeschlagenen Regel nennen die Fächer über ihre
  // Kürzel. Wird ein Kürzel getippt, setzt es sich dort ein - solange niemand
  // die Optionen von Hand geändert hat (sie stehen dann nicht mehr so da, wie
  // sie zuletzt zusammengesetzt wurden). Ohne Kürzel steht noch der Name.
  function setzeKuerzelEin(dialog) {
    const kuerzel = new Map();
    for (const zeile of dialog.querySelectorAll("[data-anlegen-faecher] [data-faecher-zeile]")) {
      const fach = zeile.querySelector('[data-feld="fach"]').value.trim().toLowerCase();
      const wert = zeile.querySelector('[data-feld="kuerzel"]').value.trim();
      if (wert) kuerzel.set(fach, wert);
    }
    for (const feld of dialog.querySelectorAll("[data-anlegen-faecher] [data-teile]")) {
      if (feld.value !== feld.dataset.zusammengesetzt) continue;
      const text = JSON.parse(feld.dataset.teile).map((option) => option.map(([art, wert]) =>
        (art === "fach" ? kuerzel.get(wert.toLowerCase()) || wert : wert)).join(" + "))
        .join(", ");
      feld.value = text;
      feld.dataset.zusammengesetzt = text;
    }
  }
  document.addEventListener("input", (ereignis) => {
    const feld = ereignis.target;
    if (feld.dataset && feld.dataset.feld === "kuerzel" && feld.closest("[data-anlegen-faecher]")) {
      setzeKuerzelEin(feld.closest("dialog"));
    }
  });
  document.addEventListener("change", (ereignis) => {
    if (ereignis.target.name === "anlegen-weg") passeAnlegeknopfAn(ereignis.target.closest("dialog"));
  });

  // Die Fächer des Schritts, wie „Fächer bearbeiten“ sie einsammelt: eine
  // Zeile ohne jede Eintragung zählt nicht.
  function anlegefaecher(dialog, jahrgaenge) {
    return Array.from(dialog.querySelectorAll("[data-anlegen-faecher] tbody[data-faecher] [data-faecher-zeile]"),
      (zeile) => fachangabe(zeile, jahrgaenge)).filter(hatEintrag);
  }

  function zeigeAuswahl(dialog, buecher) {
    const ziel = dialog.querySelector("[data-anlegen-tabellen]");
    ziel.replaceChildren(...buecher.map((buch) => {
      const block = document.createElement("div");
      block.className = "anlegen-buch";
      block.dataset.isbn = buch.isbn;
      const titel = document.createElement("h4");
      titel.textContent = buch.titel + " ";
      const zusatz = document.createElement("small");
      zusatz.textContent = buch.isbn + (buch.verlag ? " · " + buch.verlag : "");
      titel.appendChild(zusatz);
      const tabelle = document.createElement("table");
      tabelle.className = "anlegen-matrix";
      const kopf = tabelle.createTHead().insertRow();
      kopf.appendChild(document.createElement("th"));
      for (const jahrgang of buch.jahrgaenge) {
        const zelle = document.createElement("th");
        zelle.textContent = "Jg. " + jahrgang;
        kopf.appendChild(zelle);
      }
      const vorauswahl = new Set(buch.vorauswahl.map(([fach, jg]) => fach + "\u0000" + jg));
      const koerper = tabelle.createTBody();
      for (const fach of buch.faecher) {
        const zeile = koerper.insertRow();
        const name = document.createElement("th");
        name.textContent = fach;
        zeile.appendChild(name);
        for (const jahrgang of buch.jahrgaenge) {
          const haken = document.createElement("input");
          haken.type = "checkbox";
          haken.dataset.fach = fach;
          haken.dataset.jahrgang = String(jahrgang);
          haken.checked = vorauswahl.has(fach + "\u0000" + jahrgang);
          haken.setAttribute("aria-label", fach + ", Jahrgang " + jahrgang);
          zeile.insertCell().appendChild(haken);
        }
      }
      block.append(titel, tabelle);
      return block;
    }));
    dialog.querySelector("[data-anlegen-wege]").hidden = true;
    dialog.querySelector("[data-anlegen-auswahl]").hidden = false;
  }

  function gewaehlt(dialog) {
    const auswahl = {};
    for (const block of dialog.querySelectorAll(".anlegen-buch")) {
      auswahl[block.dataset.isbn] = [...block.querySelectorAll("input:checked")]
        .map((haken) => [haken.dataset.fach, Number(haken.dataset.jahrgang)]);
    }
    return auswahl;
  }

  function setzeAnlegenZurueck(dialog) {
    for (const schluessel of ["token", "weg", "schritt", "auswahl", "abgelehnte"]) {
      delete dialog.dataset[schluessel];
    }
    dialog.querySelector("[data-anlegen-tabellen]").replaceChildren();
    const faecher = dialog.querySelector("[data-anlegen-faecher]");
    faecher.replaceChildren();
    faecher.hidden = true;
    dialog.classList.remove("faecher-modal");
    dialog.querySelector("[data-anlegen-auswahl]").hidden = true;
    dialog.querySelector("[data-anlegen-wege]").hidden = false;
    passeAnlegeknopfAn(dialog);
  }

  async function legeAn(dialog) {
    const koerper = { schuljahr: dialog.dataset.schuljahr };
    if (dialog.dataset.schritt === "faecher") {
      const jahrgaenge = jahrgaengeDerKoepfe(dialog);
      if (typeof jahrgaenge === "string") {
        meldeImMenue(dialog, jahrgaenge);
        return;
      }
      Object.assign(koerper, { weg: dialog.dataset.weg, token: dialog.dataset.token,
                               abgelehnte_mitnehmen: dialog.dataset.abgelehnte === "1",
                               auswahl: JSON.parse(dialog.dataset.auswahl || "{}"),
                               faecher: anlegefaecher(dialog, jahrgaenge), jahrgaenge: jahrgaenge,
                               regeln: wahlregeln(dialog) });
    } else if (dialog.dataset.token) {
      Object.assign(koerper, { weg: dialog.dataset.weg, token: dialog.dataset.token,
                               auswahl: gewaehlt(dialog) });
    } else {
      const weg = dialog.querySelector('input[name="anlegen-weg"]:checked');
      if (!weg) {
        meldeImMenue(dialog, "Bitte wählen, wie die Planungsdatei angelegt wird.");
        return;
      }
      Object.assign(koerper, {
        weg: weg.value,
        abgelehnte_mitnehmen: dialog.querySelector('[data-anlegen="abgelehnte"]').checked,
      });
    }
    meldeImMenue(dialog, "");
    const schleier = verschleiere(dialog, koerper.faecher ? "Wird angelegt…"
      : koerper.token || koerper.weg === "kopie" ? "Wird vorbereitet…" : "Wird aus IServ geholt…");
    let antwort;
    let daten;
    try {
      antwort = await fetch("/api/buchplanung/anlegen", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(koerper),
      });
      daten = await antwort.json().catch(() => ({}));
    } catch (fehler) {
      schleier.weg();
      meldeImMenue(dialog, "Der Server ist nicht erreichbar: " + fehler);
      return;
    }
    schleier.weg();
    if (!antwort.ok) {
      // Die geholten Listen sind weg (409): von vorn, mit dem Grund im Fuß.
      if (antwort.status === 409 && koerper.token) setzeAnlegenZurueck(dialog);
      meldeImMenue(dialog, daten.fehler || "Das Anlegen ist fehlgeschlagen.");
      return;
    }
    if (daten.token || daten.faecher !== undefined) {
      if (daten.token) dialog.dataset.token = daten.token;
      dialog.dataset.weg = koerper.weg;
      if (koerper.abgelehnte_mitnehmen) dialog.dataset.abgelehnte = "1";
      if (daten.faecher === undefined) {
        zeigeAuswahl(dialog, daten.auswahl);
        setzeAnlegeknopf(dialog, "Weiter");
        return;
      }
      dialog.dataset.auswahl = JSON.stringify(koerper.auswahl || {});
      zeigeFaecherschritt(dialog, daten.faecher);
      return;
    }
    verschleiere(dialog, "Angelegt");
    setTimeout(() => window.location.reload(), 600);
  }

  const anlegenMenue = document.getElementById("anlegen-menue");
  if (anlegenMenue) {
    anlegenMenue.addEventListener("close", () => setzeAnlegenZurueck(anlegenMenue));
    passeAnlegeknopfAn(anlegenMenue);
  }

  // Escape schließt ein Menü - aber nicht, während es speichert.
  document.addEventListener("cancel", (ereignis) => {
    if (ereignis.target.dataset && ereignis.target.dataset.speichert) ereignis.preventDefault();
  }, true);

  function mtime() {
    const wert = parseFloat(wurzel.dataset.mtime);
    return Number.isFinite(wert) ? wert : null;
  }

  // Der Server schickt den ganzen neuen Stand zurück. Statt ihn hier Zelle für
  // Zelle einzubauen - Statuslabel, Jahrgang-Spalte, Übersichtszähler -, wird
  // die Seite neu geladen: sie liest ohnehin Datei und IServ neu, und der eine
  // zusätzliche Aufruf ist billiger als eine zweite Fassung der Darstellung,
  // die mit der Vorlage auseinanderlaufen kann.
  //
  // ``dialog`` ist das Menü, aus dem gespeichert wird (oder ``null``): dort
  // liegt der Schleier, dort stehen Eingabefehler (400). Alles andere geht ins
  // Fehlermenü - außer zwei Antworten, nach denen das Menü fragt:
  //   ``warnung``  - die Bestätigung der Liste würde verfallen (zeigeWarnung);
  //   ``konflikt`` - der Eintrag wurde inzwischen geändert: ``beiKonflikt``
  //                  bekommt den neuen Stand und legt ihn neben die Eingabe.
  // ``weiter``: macht aus der Antwort die Adresse, zu der es nach dem
  // Speichern geht - ohne lädt die Seite neu.
  async function sende(pfad, koerper, dialog, beiKonflikt, weiter) {
    if (dialog && dialog.dataset.verfallOk) koerper = Object.assign({ verfall_ok: true }, koerper);
    const stand = mtime();
    if (stand === null && pfad !== "/api/buchplanung/abgleich") {
      meldeImMenue(dialog, "Für dieses Schuljahr ist noch nichts gespeichert. Bitte zuerst " +
                           "die Planungsdatei anlegen.");
      return;
    }
    meldeImMenue(dialog, "");
    const schleier = verschleiere(dialog, dialog ? "Wird gespeichert…" : "Wird aus IServ aktualisiert…");
    let antwort;
    let daten;
    try {
      antwort = await fetch(pfad, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(Object.assign({ schuljahr: schuljahr, mtime: stand }, koerper)),
      });
      daten = await antwort.json().catch(() => ({}));
    } catch (fehler) {
      schleier.weg();
      zeigeFehler("Der Server ist nicht erreichbar: " + fehler);
      return;
    }
    if (antwort.status === 409 && "konflikt" in daten && beiKonflikt) {
      schleier.weg();
      beiKonflikt(daten.konflikt);
      return;
    }
    if (antwort.status === 409) {
      schleier.weg();
      zeigeFehler("Die Datei wurde inzwischen geändert. Die Seite wird neu geladen.",
                  () => window.location.reload());
      return;
    }
    if (!antwort.ok) {
      schleier.weg();
      const text = daten.fehler || "Das Speichern ist fehlgeschlagen.";
      if (antwort.status === 400 && dialog) meldeImMenue(dialog, text);
      else zeigeFehler(text);
      return;
    }
    if (daten.warnung && dialog) {
      schleier.weg();
      zeigeWarnung(dialog, daten.warnung);
      return;
    }
    wurzel.dataset.mtime = daten.mtime;
    schleier.text(dialog ? "Gespeichert" : "Aus IServ übernommen");
    setTimeout(() => {
      if (weiter) window.location.href = weiter(daten);
      else window.location.reload();
    }, 600);
  }

  function heute() {
    const jetzt = new Date();
    return jetzt.getFullYear() + "-" + String(jetzt.getMonth() + 1).padStart(2, "0") + "-" +
      String(jetzt.getDate()).padStart(2, "0");
  }

  // ── Werte aus einer Gruppe von Feldern einsammeln ─────────────────────────

  function felder(bereich) {
    const werte = {};
    for (const feld of bereich.querySelectorAll("[data-planung-feld]")) {
      werte[feld.dataset.planungFeld] = feld.type === "checkbox" ? feld.checked : feld.value.trim();
    }
    return werte;
  }

  // ── Das Planungsmenü ──────────────────────────────────────────────────────

  function oeffne(zeile) {
    if (!menue) return;
    const vorlage = document.querySelector(
      '.planung-vorlage[data-isbn="' + CSS.escape(zeile.dataset.isbn) + '"]' +
      '[data-fach="' + CSS.escape(zeile.dataset.fach) + '"]');
    if (!vorlage) return;
    zeigeMenue(vorlage);
    menue.dataset.isbn = zeile.dataset.isbn;
    menue.dataset.fach = zeile.dataset.fach;
    // Der Eintrag, wie das Menü ihn jetzt zeigt - er geht beim Speichern mit.
    menue.dataset.vorher = vorlage.dataset.vorher || "null";
    delete menue.dataset.neu;
    // Das Buchmenü der Verlags-Ansicht speichert woandershin (``speichere``).
    if ("verlag" in vorlage.dataset) menue.dataset.verlag = "";
    else delete menue.dataset.verlag;
    menue.showModal();
    // Erst jetzt messen: in einem geschlossenen <dialog> hat nichts eine Höhe.
    messeBemerkungen(menue);
  }

  function zeigeMenue(vorlage) {
    menue.replaceChildren(vorlage.content.cloneNode(true));
    const titel = menue.querySelector(".modal-title");
    if (titel) titel.id = "planungsmenue-titel";
  }

  // Das Buchmenü der Änderungsliste. Steht der Dialog schon offen (Sprung zum
  // Partner), wird nur sein Inhalt getauscht - showModal() auf einen offenen
  // Dialog wirft.
  function oeffneAntrag(knopf) {
    const vorlage = document.getElementById(knopf.dataset.vorlage);
    if (!menue || !vorlage) return;
    zeigeMenue(vorlage);
    if (!menue.open) menue.showModal();
  }

  // „Buchreihe hinzufügen“: dasselbe Menü, ohne Buch. Die ISBN kommt beim
  // Speichern aus dem Feld, nicht aus der Zeile; eine erste leere
  // Jahrgangszeile steht schon da, denn ohne Jahrgang gibt es nichts zu speichern.
  function oeffneNeu(knopf) {
    const vorlage = document.getElementById("planung-neu-vorlage");
    if (!menue || !vorlage) return;
    zeigeMenue(vorlage);
    delete menue.dataset.isbn;
    delete menue.dataset.vorher;
    menue.dataset.fach = knopf.dataset.fach;
    menue.dataset.neu = "1";
    menue.showModal();
    const koerper = menue.querySelector("[data-planung-zeilen]");
    if (koerper && leerzeile) koerper.appendChild(leerzeile.content.cloneNode(true));
    messeBemerkungen(menue);
    menue.querySelector('[data-buchreihe-feld="isbn"]').focus();
  }

  // Eine neue Zeile übernimmt „leihbar“ von der letzten der Tabelle - meist
  // ist ein Buch in allen Jahrgängen gleich.
  function fuegeJahrgangAn(knopf) {
    const koerper = knopf.closest(".planung-block").querySelector("[data-planung-zeilen]");
    if (!koerper || !leerzeile) return;
    const vorige = [...koerper.querySelectorAll("[data-planung-zeile]")].pop();
    koerper.appendChild(leerzeile.content.cloneNode(true));
    const zeile = koerper.lastElementChild;
    if (vorige) {
      zeile.querySelector('[data-planung-feld="leihbar"]').checked =
        vorige.querySelector('[data-planung-feld="leihbar"]').checked;
    }
    messeBemerkungen(zeile);
    zeile.querySelector('[data-planung-feld="jahrgang"]').focus();
  }

  // ── „Leihbar“ je Zeile (Regel oben: leihbarSchritt) ───────────────────────

  function vorjahrText() {
    if (wurzel.dataset.vorjahr) return wurzel.dataset.vorjahr;
    const jahr = parseInt(wurzel.dataset.planungsjahr, 10);
    return Number.isFinite(jahr) ? (jahr - 1) + "/" + jahr : "";
  }

  function feldIn(zeile, name) {
    return zeile.querySelector('[data-planung-feld="' + name + '"]');
  }

  function schalteLeihbar(feld) {
    const zeile = feld.closest("[data-planung-zeile]");
    const koerper = zeile.closest("[data-planung-zeilen]");
    const alle = [...koerper.querySelectorAll("[data-planung-zeile]")];
    const daten = alle.map((tr) => {
      const werte = felder(tr);
      return {
        jahrgang: Number(werte.jahrgang), eingefuehrt_ab: werte.eingefuehrt_ab || "",
        ausgemustert_nach: werte.ausgemustert_nach || "",
        // Das angeklickte Häkchen steht schon um; gefragt ist der Stand davor.
        leihbar: tr === zeile ? !feld.checked : Boolean(werte.leihbar),
        alt: "alt" in tr.dataset,
      };
    });
    const schritt = leihbarSchritt(daten, alle.indexOf(zeile), wurzel.dataset.planungsjahr);
    const ausmusterung = feldIn(zeile, "ausgemustert_nach");

    if (schritt.art === "teilen" && leerzeile) {
      const gewuenscht = feld.checked;
      const bisher = ausmusterung.value;
      // Die Bemerkung gehört zur Ausmusterung und zieht mit ihr in die neue Zeile.
      const bemerkung = feldIn(zeile, "bemerkung_ausmusterung");
      const bisherBemerkung = bemerkung.value;
      bemerkung.value = "";
      feld.checked = !gewuenscht;
      feld.disabled = true;
      feld.title = "ausgemustert - nicht mehr umschaltbar";
      ausmusterung.value = vorjahrText();
      const neue = leerzeile.content.firstElementChild.cloneNode(true);
      feldIn(neue, "jahrgang").value = daten[alle.indexOf(zeile)].jahrgang;
      feldIn(neue, "leihbar").checked = gewuenscht;
      feldIn(neue, "eingefuehrt_ab").value = wurzel.dataset.planungsjahr || "";
      feldIn(neue, "ausgemustert_nach").value = bisher;
      feldIn(neue, "bemerkung_ausmusterung").value = bisherBemerkung;
      zeile.after(neue);
      messeBemerkungen(zeile);
      messeBemerkungen(neue);
    } else if (schritt.art === "zurueck") {
      const vorgaenger = alle[schritt.vorgaenger];
      feldIn(vorgaenger, "ausgemustert_nach").value = ausmusterung.value;
      feldIn(vorgaenger, "bemerkung_ausmusterung").value =
        feldIn(zeile, "bemerkung_ausmusterung").value;
      messeBemerkungen(vorgaenger);
      const haekchen = feldIn(vorgaenger, "leihbar");
      haekchen.disabled = false;
      haekchen.removeAttribute("title");
      zeile.remove();
    }
  }

  document.addEventListener("change", (ereignis) => {
    const feld = ereignis.target;
    if (menue && menue.contains(feld) && feld.dataset && feld.dataset.planungFeld === "leihbar") {
      schalteLeihbar(feld);
    }
  });

  // ── Die Bemerkung: eine Zeile hoch, beim Tippen so hoch wie ihr Text ──────
  //
  // Eingeklappt ist sie eine Zeile hoch und zeigt eine Vorschau: den Text ohne
  // Umbrüche, mit "…", wenn er nicht in die Zeile passt (das CSS legt sie über
  // das Feld). Beim Anklicken wächst sie nach unten, damit man den ganzen Text
  // liest; beim Verlassen klappt sie wieder ein. Ohne das "…" wäre eine lange
  // Bemerkung von einer kurzen nicht zu unterscheiden.
  // `scrollHeight` ist Inhalt samt Innenabstand, aber ohne Rand; `offsetHeight
  // - clientHeight` ist genau dieser Rand. Ohne ihn bliebe das Feld zwei Pixel
  // zu kurz, und die letzte Zeile ließe sich um zwei Pixel scrollen.
  function passeHoeheAn(feld) {
    feld.style.height = "auto";
    const rand = feld.offsetHeight - feld.clientHeight;
    feld.style.height = feld.scrollHeight + rand + "px";
  }

  function klappeEin(feld) {
    feld.style.height = "";
    const rahmen = feld.closest(".planung-bemerkung-rahmen");
    if (!rahmen) return;
    let vorschau = rahmen.querySelector(".planung-bemerkung-vorschau");
    if (!vorschau) {
      vorschau = document.createElement("span");
      vorschau.className = "planung-bemerkung-vorschau";
      vorschau.setAttribute("aria-hidden", "true");
      rahmen.appendChild(vorschau);
      rahmen.classList.add("mit-vorschau");
    }
    // Nur die Anzeige: gespeichert wird der Wert des Feldes, samt Umbrüchen.
    vorschau.textContent = feld.value.replace(/\s+/g, " ").trim();
  }

  function messeBemerkungen(bereich) {
    for (const feld of bereich.querySelectorAll(".planung-bemerkung")) klappeEin(feld);
  }

  // Gesperrte Felder liest felder() als leeren Text - genau richtig: ein
  // Kaufbuch wird nicht ausgemustert, und der Server weist es ohnehin ab.
  //
  // Neben dem Körper der Anfrage kommt die Eingabe als Schnappschuss zurück -
  // in derselben Form wie ``vorher`` (``eintrag_stand``), für den Abgleich,
  // falls jemand anderes den Eintrag inzwischen geändert hat. Eine Zeile ist
  // darin über die Zeile der Datei geschlüsselt, aus der sie kam
  // (``data-bisher-jahrgang``/``-ab``); eine neue bekommt einen eigenen Schlüssel.
  function sammle() {
    const zeilen = [];
    const eingabeZeilen = {};
    let nummer = 0;
    for (const zeile of menue.querySelectorAll("[data-planung-zeile]")) {
      const werte = felder(zeile);
      const jahrgang = Number(werte.jahrgang);
      // Eine Leerzeile, in die niemand etwas eingetragen hat, wird still
      // verworfen - "+ Jahrgang" einmal zu oft gedrückt ist kein Fehler.
      if (!werte.jahrgang) {
        if (werte.eingefuehrt_ab || werte.ausgemustert_nach || werte.bemerkung_einfuehrung
            || werte.bemerkung_ausmusterung) {
          meldeImMenue(menue, "Bitte zu jeder Zeile den Jahrgang eintragen.");
          return undefined;
        }
        continue;
      }
      const bekannt = "bisherAb" in zeile.dataset;
      const eintrag = {
        jahrgang: jahrgang,
        leihbar: Boolean(werte.leihbar),
        eingefuehrt_ab: werte.eingefuehrt_ab || "",
        ausgemustert_nach: werte.ausgemustert_nach || "",
        bemerkung_einfuehrung: werte.bemerkung_einfuehrung || "",
        bemerkung_ausmusterung: werte.bemerkung_ausmusterung || "",
      };
      zeilen.push(Object.assign({
        // Welche Zeile das war: ihre Einführung beim Öffnen. Eine neue Zeile
        // hat keine (``neu``) - ein Jahrgang kann mehrere Zeilen haben.
        bisher_ab: bekannt ? zeile.dataset.bisherAb : null,
        neu: !bekannt,
      }, eintrag));
      const schluessel = bekannt ? zeile.dataset.bisherJahrgang + "|" + zeile.dataset.bisherAb
        : "neu:" + (nummer += 1);
      eingabeZeilen[schluessel] = eintrag;
    }
    // Den Rücklage-Block gibt es nur bei leihbaren Büchern; fehlt er, wird
    // auch nichts über Rücklagen behauptet (``ruecklage: null``).
    const anzahlfeld = menue.querySelector(".planung-ruecklage");
    const block = anzahlfeld ? anzahlfeld.closest(".planung-block") : null;
    const werte = block ? felder(block) : {};
    const reihe = buchreihe();
    if (reihe === undefined) return undefined;
    const ruecklage = block === null ? null : {
      anzahl: werte.anzahl === "" ? null : Number(werte.anzahl),
      bemerkung: werte.bemerkung || "",
    };
    // Die ISBN gehört nicht zur Buchreihe, die verglichen wird: beim
    // Hinzufügen ist sie die Wahl des Buchs, sonst wird sie nachgetragen
    // („ISBN folgt“) oder korrigiert (``nachgetragen``). Unverändert ändert
    // sie auf dem Server nichts.
    const isbn = reihe.isbn || "";
    delete reihe.isbn;
    return {
      zeilen: zeilen, buchreihe: reihe, ruecklage: ruecklage, isbn: isbn,
      nachgetragen: menue.dataset.neu ? "" : isbn,
      eingabe: { buchreihe: reihe, zeilen: eingabeZeilen, ruecklage: ruecklage },
    };
  }

  function speichere() {
    const gesammelt = sammle();
    if (gesammelt === undefined) return;
    if (menue.dataset.neu) {
      if (!gesammelt.zeilen.length) {
        meldeImMenue(menue, "Bitte mindestens einen Jahrgang eintragen.");
        return;
      }
      // Ohne mtime: das Menü ändert keinen bestehenden Eintrag, also stört
      // es nicht, was andere inzwischen an anderen Büchern gespeichert haben.
      sende("/api/buchplanung/buch/neu", {
        isbn: gesammelt.isbn, fach: menue.dataset.fach, mtime: null,
        zeilen: gesammelt.zeilen, buchreihe: gesammelt.buchreihe,
      }, menue);
      return;
    }
    const vorher = JSON.parse(menue.dataset.vorher || "null");
    if ("verlag" in menue.dataset) {
      // Ohne Abgleich „Unterschiede“: hat jemand Buchreihe oder Verfügbarkeit
      // inzwischen geändert, lädt die Seite neu (409 in ``sende``).
      const reihe = Object.assign({}, gesammelt.buchreihe,
                                  gesammelt.nachgetragen ? { isbn: gesammelt.nachgetragen } : {});
      sende("/api/buchplanung/buchreihe", {
        isbn: menue.dataset.isbn, buchreihe: reihe, verfuegbarkeit: verfuegbarkeit(),
        vorher: vorher,
      }, menue);
      return;
    }
    const pfad = "/api/buchplanung/buch";
    const grundlage = { isbn: menue.dataset.isbn, fach: menue.dataset.fach };
    sende(pfad, buchkoerper(gesammelt.eingabe, vorher, grundlage, gesammelt.zeilen,
                            gesammelt.nachgetragen), menue,
          (aktuell) => zeigeUnterschiede({
            pfad: pfad, vorher: vorher, aktuell: aktuell, eingabe: gesammelt.eingabe,
            koerper: (stand, basis) => buchkoerper(stand, basis, grundlage, null,
                                                   gesammelt.nachgetragen),
          }));
  }

  // Aus einem Stand (der Eingabe oder dem zusammengeführten) eine Anfrage. Die
  // Zeilen tragen als ``bisher_ab`` die Einführung, mit der sie in ``basis``
  // (dem Stand der Datei) stehen; was es dort nicht gibt, ist neu. ``zeilen``
  // gibt die Zeilen schon fertig vor - so, wie das Menü sie gesammelt hat.
  function buchkoerper(stand, basis, grundlage, zeilen, nachgetragen) {
    const buchreihe = Object.assign({}, stand.buchreihe, nachgetragen ? { isbn: nachgetragen } : {});
    if (zeilen) {
      return Object.assign({
        zeilen: zeilen, buchreihe: buchreihe, ruecklage: stand.ruecklage || null, vorher: basis,
      }, grundlage);
    }
    const bekannt = (basis && basis.zeilen) || {};
    const zusammengefuehrt = Object.entries(stand.zeilen || {}).map(([schluessel, zeile]) => ({
      jahrgang: zeile.jahrgang, leihbar: Boolean(zeile.leihbar),
      eingefuehrt_ab: zeile.eingefuehrt_ab || "", ausgemustert_nach: zeile.ausgemustert_nach || "",
      bemerkung_einfuehrung: zeile.bemerkung_einfuehrung || "",
      bemerkung_ausmusterung: zeile.bemerkung_ausmusterung || "",
      bisher_ab: schluessel in bekannt ? bekannt[schluessel].eingefuehrt_ab : null,
      neu: !(schluessel in bekannt),
    }));
    return Object.assign({
      zeilen: zusammengefuehrt, buchreihe: buchreihe, ruecklage: stand.ruecklage || null,
      vorher: basis,
    }, grundlage);
  }

  // ── Das Menü „Unterschiede“ ───────────────────────────────────────────────
  //
  // Hat jemand anderes den Eintrag inzwischen geändert, legt es den neuen
  // Stand (links) und die Eingabe (rechts) nebeneinander - nur dort, wo beide
  // ihn verschieden geändert haben; alles andere wird still zusammengeführt
  // (``dreiwege`` oben). „Übernehmen und speichern“ schickt das Ergebnis mit
  // dem neuen Stand als ``vorher``. Ändert ihn derweil wieder jemand, beginnt
  // es von vorn - mit dem eben Gewählten als Eingabe.
  const unterschiede = document.getElementById("unterschiede-menue");
  let abgleich = null;

  function zeigeUnterschiede(fall) {
    if (!unterschiede) {
      zeigeFehler("Dieser Eintrag wurde inzwischen geändert. Die Seite wird neu geladen.",
                  () => window.location.reload());
      return;
    }
    const zusammen = zeitstrahl(fall.vorher, fall.aktuell, fall.eingabe);
    const konflikte = zusammen.konflikte;
    abgleich = Object.assign({ zusammen: zusammen, wahl: {} }, fall);
    const fragen = konflikte.length || zusammen.strahlen.some((s) => s.zeigen);
    unterschiede.querySelector("[data-unterschiede-text]").textContent = fragen
      ? "Während dieses Menü offen war, wurde der Eintrag geändert. Bitte anhaken, " +
        "was bleiben soll; alles andere wird zusammengeführt."
      : "Während dieses Menü offen war, wurde der Eintrag geändert. Die Änderungen " +
        "widersprechen sich nicht und werden zusammengeführt.";
    const koerper = unterschiede.querySelector("[data-unterschiede]");
    koerper.replaceChildren();
    konflikte.forEach((konflikt, i) => {
      const text = beschreibe(konflikt);
      const zeile = document.createElement("tr");
      const feld = document.createElement("td");
      feld.textContent = text.feld;
      zeile.appendChild(feld);
      for (const seite of ["neu", "deins"]) {
        const zelle = document.createElement("td");
        const label = document.createElement("label");
        const haken = document.createElement("input");
        haken.type = "checkbox";
        haken.dataset.konflikt = i;
        haken.dataset.seite = seite;
        haken.checked = seite === "deins";
        const wert = document.createElement("span");
        wert.textContent = text[seite];
        label.append(haken, wert);
        zelle.appendChild(label);
        zeile.appendChild(zelle);
      }
      koerper.appendChild(zeile);
    });
    unterschiede.querySelector("table").hidden = !konflikte.length;
    zeichneZeitstrahlen();
    meldeImMenue(unterschiede, "");
    if (!unterschiede.open) unterschiede.showModal();
  }

  // Je Haken der Tabelle: "neu" oder "deins".
  function tabellenwahl() {
    return abgleich.zusammen.konflikte.map((_, i) => {
      const neu = unterschiede.querySelector('[data-konflikt="' + i + '"][data-seite="neu"]');
      return neu && neu.checked ? "neu" : "deins";
    });
  }

  function element(tag, klasse, text) {
    const knoten = document.createElement(tag);
    if (klasse) knoten.className = klasse;
    if (text !== undefined) knoten.textContent = text;
    return knoten;
  }
  const reihe = (von, bis) => (von + 1) + " / " + (bis + 2);

  // Die Zeitstrahlen der strittigen Jahrgänge (``zeitstrahlBild``), nach jeder
  // Wahl neu - die Mitte zeigt, was gespeichert würde. Überschneidet sie sich,
  // lässt sich nicht speichern; der Server prüft es trotzdem.
  function zeichneZeitstrahlen() {
    const ziel = unterschiede.querySelector("[data-zeitstrahl]");
    const stand = mitZeitstrahl(abgleich.zusammen, tabellenwahl(), abgleich.wahl);
    const bilder = abgleich.zusammen.strahlen.filter((s) => s.zeigen)
      .map((s) => zeitstrahlBild(s, stand, abgleich.wahl)).filter(Boolean);
    ziel.replaceChildren();
    ziel.hidden = !bilder.length;
    if (bilder.length) ziel.appendChild(zeitstrahlLegende());
    for (const bild of bilder) ziel.appendChild(zeichneZeitstrahl(bild));
    const speichern = unterschiede.querySelector('[data-planung="unterschiede-speichern"]');
    if (speichern) speichern.disabled = bilder.some((b) => b.fehler);
  }

  function zeitstrahlLegende() {
    const legende = element("p", "zeitstrahl-legende");
    for (const [klasse, text] of [["ist-leihbar", "leihbar"], ["ist-kaufbuch", "nicht leihbar"],
      ["ist-leer", "kein Buch"]]) {
      const eintrag = element("span");
      const muster = element("span", "zeitstrahl-muster " + klasse);
      muster.setAttribute("aria-hidden", "true");
      eintrag.append(muster, text);
      legende.appendChild(eintrag);
    }
    return legende;
  }

  function zeichneZeitstrahl(bild) {
    const teil = element("section", "zeitstrahl");
    teil.appendChild(element("h4", "zeitstrahl-titel", "Jahrgang " + bild.jahrgang));
    const kopf = element("div", "zeitstrahl-kopf");
    for (const text of ["Neuer Stand", "Auswahl", "Deine Eingabe"]) kopf.appendChild(element("div", null, text));
    const raster = element("div", "zeitstrahl-raster");
    raster.style.gridTemplateRows = "repeat(" + bild.zeilen.length + ", minmax(28px, auto))";
    bild.zeilen.forEach((_, i) => {
      if (i === 0) return;
      const linie = element("div", "zeitstrahl-linie");
      linie.style.gridRow = reihe(i, i);
      raster.appendChild(linie);
    });
    raster.appendChild(element("div", "zeitstrahl-mitte"));
    for (const i of bild.leer) {
      const leerKasten = element("div", "zeitstrahl-leer");
      leerKasten.style.gridRow = reihe(i, i);
      raster.appendChild(leerKasten);
    }
    for (const kasten of bild.kaesten) raster.appendChild(zeichneKasten(kasten));
    for (const marke of bild.marken) {
      const sj = element("div", "zeitstrahl-sj" + (marke.ruhig ? " ruhig" : "")
        + (marke.halb ? " halb-" + marke.halb : ""), marke.sj);
      sj.title = marke.titel;
      sj.style.gridRow = reihe(marke.zeile, marke.zeile);
      raster.appendChild(sj);
    }
    teil.append(kopf, raster);
    if (bild.fehler) {
      const fehler = element("p", "zeitstrahl-fehler", bild.fehler);
      fehler.setAttribute("role", "alert");
      teil.appendChild(fehler);
    }
    return teil;
  }

  // Ein Kasten: Häkchen außen, daneben „ab …“ / „bis …“, innen leihbar oder nicht.
  function zeichneKasten(kasten) {
    const klassen = ["zeitstrahl-kasten", "seite-" + kasten.seite,
      kasten.leihbar ? "ist-leihbar" : "ist-kaufbuch"];
    if (kasten.offenOben) klassen.push("offen-oben");
    if (kasten.offenUnten) klassen.push("offen-unten");
    if (kasten.halb) klassen.push("halb-" + kasten.halb);
    if (kasten.ueberschneidung) klassen.push("ueberschneidung");
    const knoten = element("div", klassen.join(" "));
    knoten.style.gridRow = reihe(kasten.von, kasten.bis);
    if (kasten.seite === "mitte") return knoten;
    const daten = element("div", "zeitstrahl-daten");
    for (const eintrag of kasten.eintraege) {
      if (!eintrag.wahl) {
        daten.appendChild(element("div", "zeitstrahl-fest", eintrag.text));
        continue;
      }
      const label = element("label", "zeitstrahl-wahl");
      const haken = document.createElement("input");
      haken.type = "checkbox";
      haken.dataset.zeitwahl = eintrag.wahl;
      haken.dataset.seite = kasten.seite;
      haken.checked = eintrag.gewaehlt;
      label.append(haken, element("span", null, eintrag.text));
      daten.appendChild(label);
    }
    knoten.append(daten, element("div", "zeitstrahl-art", kasten.leihbar ? "leihbar" : "nicht leihbar"));
    return knoten;
  }

  if (unterschiede) {
    // Je Unterschied genau ein Haken: der andere geht aus, und abwählen lässt
    // sich nur, indem man die andere Seite wählt.
    unterschiede.addEventListener("change", (ereignis) => {
      const haken = ereignis.target;
      if (!haken.dataset || !abgleich) return;
      // Im Zeitstrahl hat jeder Punkt sein eigenes Häkchen: gesetzt gilt er.
      // Ob die Kette dann aufgeht, sagt der neu gezeichnete Zeitstrahl; der
      // Fokus bleibt auf dem eben gesetzten Haken.
      if (haken.dataset.zeitwahl !== undefined) {
        const id = haken.dataset.zeitwahl;
        abgleich.wahl[id] = haken.checked;
        zeichneZeitstrahlen();
        const wieder = unterschiede.querySelector('[data-zeitwahl="' + id + '"]');
        if (wieder) wieder.focus();
        return;
      }
      if (haken.dataset.konflikt === undefined) return;
      if (!haken.checked) {
        haken.checked = true;
        return;
      }
      for (const anderer of unterschiede.querySelectorAll(
        '[data-konflikt="' + haken.dataset.konflikt + '"]')) {
        if (anderer !== haken) anderer.checked = false;
      }
      zeichneZeitstrahlen();
    });
  }

  function speichereUnterschiede() {
    if (!abgleich) return;
    const stand = mitZeitstrahl(abgleich.zusammen, tabellenwahl(), abgleich.wahl);
    const fall = abgleich;
    sende(fall.pfad, fall.koerper(stand, fall.aktuell), unterschiede, (aktuell) =>
      zeigeUnterschiede(Object.assign({}, fall, {
        vorher: fall.aktuell, aktuell: aktuell, eingabe: stand,
      })));
  }

  // Der Block „Buchreihe“: ISBN, Titel, Verlag und Preise so, wie sie dastehen.
  // Ob etwas davon eine Korrektur ist, entscheidet der Server; er kennt die
  // IServ-Werte aus der Datei. Hier wird nur geprüft, was IServ im selben Dialog als Pflichtfeld
  // führt. ``undefined`` heißt: nicht speichern, die Meldung steht schon da.
  // Der Block „Verfügbarkeit beim Verlag“: Schuljahre, so wie getippt - ob
  // sie taugen, prüft der Server.
  function verfuegbarkeit() {
    const werte = { ab: "", nach: "" };
    for (const feld of menue.querySelectorAll("[data-verfuegbarkeit-feld]")) {
      werte[feld.dataset.verfuegbarkeitFeld] = feld.value.trim();
    }
    return werte;
  }

  function buchreihe() {
    const bereich = menue.querySelector("[data-buchreihe]");
    if (!bereich) return null;
    const werte = {};
    for (const feld of bereich.querySelectorAll("[data-buchreihe-feld]")) {
      // Ein Zahlenfeld mit unlesbarer Eingabe meldet sich als leer - und leer
      // hieße beim Preis "wie in IServ". Das darf nicht still passieren.
      if (feld.validity && feld.validity.badInput) {
        meldeImMenue(menue, "Bitte einen gültigen Betrag eintragen (" +
                            feld.getAttribute("aria-label") + ").");
        feld.focus();
        return undefined;
      }
      // Ein gesperrtes Feld geht nicht mit. Ob die ISBN gültig ist, prüft
      // der Server.
      if (feld.disabled) continue;
      werte[feld.dataset.buchreiheFeld] = feld.value.trim();
    }
    // Die ISBN ist kein Pflichtfeld: ohne steht ein Buch unter „ISBN folgt“.
    // Nur wo schon eine stand, wäre leer ein Versehen - der Server ließe sie
    // dann still, wie sie war.
    const isbnFeld = bereich.querySelector('[data-buchreihe-feld="isbn"]');
    const pflicht = [["titel", "den Titel"], ["verlag", "den Verlag"]];
    if (isbnFeld && isbnFeld.defaultValue) pflicht.unshift(["isbn", "die ISBN"]);
    for (const [name, text] of pflicht) {
      if (!werte[name]) {
        meldeImMenue(menue, "Bitte " + text + " eintragen.");
        return undefined;
      }
    }
    const preis = (text) => (text === "" ? null : Number(text));
    return {
      isbn: werte.isbn, titel: werte.titel, verlag: werte.verlag,
      neupreis: preis(werte.neupreis), leihgebuehr: preis(werte.leihgebuehr),
      bemerkung: werte.bemerkung || "",
    };
  }

  // ── Vorschläge beim Tippen: Verlag, und beim Hinzufügen ISBN und Titel ────
  //
  // Wie das Typeahead in IServ: unter dem Feld stehen die Treffer, der
  // getippte Teil fett. Ein Klick (oder ↑/↓ und Enter) übernimmt einen; was es
  // noch nicht gibt, wird einfach eingetippt. Kein <datalist>: Chrome sucht
  // dort nach "enthält" statt "beginnt mit", und die Liste lässt sich nicht wie
  // IServ gestalten.
  //
  // Welche Liste ein Feld vorschlägt, sagt sein ``data-vorschlag``:
  //   verlag - die bekannten Verlage, die mit der Eingabe anfangen;
  //   isbn   - die Bücher anderer Fächer, deren ISBN so anfängt
  //            (Bindestriche zählen nicht);
  //   titel  - die Bücher anderer Fächer, deren Titel die Eingabe enthält.
  // Ein Buch zu übernehmen füllt ISBN, Titel, Verlag und Preise auf einmal.
  function liesJson(id) {
    const quelle = document.getElementById(id);
    try {
      return quelle ? JSON.parse(quelle.textContent) : [];
    } catch {
      return [];
    }
  }
  const verlage = liesJson("planung-verlage");
  const buecher = liesJson("planung-buecher");

  function istVorschlagsfeld(ziel) {
    return ziel instanceof HTMLInputElement && Boolean(ziel.dataset.vorschlag);
  }

  function vorschlagsliste(feld) {
    return feld.parentElement.querySelector(".tt-menu");
  }

  function schliesseVorschlaege(feld) {
    const liste = vorschlagsliste(feld);
    if (liste) liste.remove();
    feld.setAttribute("aria-expanded", "false");
  }

  const klein = (text) => text.toLocaleLowerCase("de");
  const ziffern = (text) => text.replace(/[^0-9Xx]/g, "").toUpperCase();

  // Die Treffer eines Felds: je Treffer der Text, die fett gesetzte Stelle
  // darin, eine graue Zeile dazu und, bei einem Buch, seine Nummer in ``buecher``.
  function treffer(feld) {
    const art = feld.dataset.vorschlag;
    const eingabe = feld.value.trim();
    if (art === "verlag") {
      if (!eingabe) return [];
      return verlage
        .filter((name) => klein(name).startsWith(klein(eingabe)))
        .map((name) => ({ text: name, ab: 0, bis: eingabe.length }));
    }
    const liste = [];
    buecher.forEach((buch, nummer) => {
      const zusatz = [buch.faecher.join(", ")];
      if (art === "isbn") {
        const gesucht = ziffern(eingabe);
        if (buch.platzhalter || !gesucht || !ziffern(buch.isbn).startsWith(gesucht)) return;
        liste.push({ text: buch.isbn_anzeige, ab: 0, bis: 0,
                     zusatz: [buch.titel].concat(zusatz), buch: nummer });
      } else if (art === "titel") {
        if (eingabe.length < 2) return;
        const ab = klein(buch.titel).indexOf(klein(eingabe));
        if (ab < 0) return;
        liste.push({ text: buch.titel, ab: ab, bis: ab + eingabe.length,
                     zusatz: [buch.isbn_anzeige].concat(zusatz), buch: nummer });
      }
    });
    return liste;
  }

  function zeigeVorschlaege(feld) {
    // Alle Treffer: die Liste ist höchstens 240 px hoch und rollt (.tt-menu in app.css).
    const gefunden = treffer(feld);
    schliesseVorschlaege(feld);
    if (!gefunden.length) return;
    const liste = document.createElement("div");
    liste.className = "tt-menu";
    liste.setAttribute("role", "listbox");
    for (const eins of gefunden) {
      const eintrag = document.createElement("div");
      eintrag.className = "tt-suggestion";
      eintrag.setAttribute("role", "option");
      eintrag.dataset.wert = eins.text;
      if (eins.buch !== undefined) eintrag.dataset.buch = eins.buch;
      const fett = document.createElement("strong");
      fett.textContent = eins.text.slice(eins.ab, eins.bis);
      eintrag.append(eins.text.slice(0, eins.ab), fett, eins.text.slice(eins.bis));
      if (eins.zusatz) {
        const grau = document.createElement("small");
        grau.className = "tt-zusatz";
        grau.textContent = eins.zusatz.filter(Boolean).join(" · ");
        eintrag.append(" ", grau);
      }
      liste.appendChild(eintrag);
    }
    feld.parentElement.appendChild(liste);
    feld.setAttribute("aria-expanded", "true");
  }

  function uebernimm(feld, eintrag) {
    schliesseVorschlaege(feld);
    if (eintrag.dataset.buch === undefined) {
      feld.value = eintrag.dataset.wert;
      feld.focus();
      return;
    }
    const buch = buecher[Number(eintrag.dataset.buch)];
    const bereich = feld.closest("[data-buchreihe]");
    const setze = (name, wert) => {
      const ziel = bereich.querySelector('[data-buchreihe-feld="' + name + '"]');
      if (ziel) ziel.value = wert;
    };
    const preis = (wert) => (wert === null || wert === undefined ? "" : Number(wert).toFixed(2));
    // Ein Buch unter „ISBN folgt“ wird über seinen Platzhalter gewählt - sonst
    // legte das Speichern ein zweites an.
    setze("isbn", buch.platzhalter ? buch.isbn : buch.isbn_anzeige);
    setze("titel", buch.titel);
    setze("verlag", buch.verlag);
    setze("neupreis", preis(buch.neupreis));
    setze("leihgebuehr", preis(buch.leihgebuehr));
    setze("bemerkung", buch.bemerkung || "");
    messeBemerkungen(bereich);
    // „Leihbar“ steht je Jahrgang: die Zeilen übernehmen, was das Buch sonst ist.
    for (const leihbar of menue.querySelectorAll('[data-planung-zeile] [data-planung-feld="leihbar"]')) {
      leihbar.checked = Boolean(buch.leihbar);
    }
    // Weiter geht es mit den Jahrgängen - die Buchreihe ist vollständig.
    const jahrgang = menue.querySelector('[data-planung-zeile] [data-planung-feld="jahrgang"]');
    (jahrgang || feld).focus();
  }

  document.addEventListener("input", (ereignis) => {
    if (istVorschlagsfeld(ereignis.target)) zeigeVorschlaege(ereignis.target);
  });

  // mousedown statt click: sonst verliert das Feld zuerst den Fokus, die
  // Liste schließt sich (focusout unten), und der Klick ginge ins Leere.
  document.addEventListener("mousedown", (ereignis) => {
    const eintrag = ereignis.target.closest && ereignis.target.closest(".tt-suggestion");
    if (!eintrag) return;
    ereignis.preventDefault();
    const feld = eintrag.closest(".typeahead").querySelector("[data-vorschlag]");
    uebernimm(feld, eintrag);
  });

  document.addEventListener("focusout", (ereignis) => {
    if (istVorschlagsfeld(ereignis.target)) schliesseVorschlaege(ereignis.target);
  });

  document.addEventListener("keydown", (ereignis) => {
    const feld = ereignis.target;
    if (!istVorschlagsfeld(feld)) return;
    const liste = vorschlagsliste(feld);
    if (!liste) {
      if (ereignis.key === "ArrowDown") zeigeVorschlaege(feld);
      return;
    }
    const eintraege = [...liste.querySelectorAll(".tt-suggestion")];
    const jetzt = eintraege.findIndex((e) => e.classList.contains("tt-cursor"));
    if (ereignis.key === "ArrowDown" || ereignis.key === "ArrowUp") {
      ereignis.preventDefault();
      const schritt = ereignis.key === "ArrowDown" ? 1 : -1;
      const naechster = (jetzt + schritt + eintraege.length) % eintraege.length;
      eintraege.forEach((e, i) => e.classList.toggle("tt-cursor", i === naechster));
      eintraege[naechster].scrollIntoView({ block: "nearest" });
    } else if (ereignis.key === "Enter" && jetzt >= 0) {
      ereignis.preventDefault();
      uebernimm(feld, eintraege[jetzt]);
    } else if (ereignis.key === "Escape") {
      // Nur die Liste schließen, nicht das ganze Menü.
      ereignis.preventDefault();
      ereignis.stopPropagation();
      schliesseVorschlaege(feld);
    }
  });

  // ── Die Knöpfe ────────────────────────────────────────────────────────────

  document.addEventListener("click", (ereignis) => {
    const knopf = ereignis.target.closest("[data-planung]");
    if (!knopf) return;
    const art = knopf.dataset.planung;

    if (art === "aufklappen") {
      // Die ganze Zeile ist der Knopf. Was in ihr selbst bedienbar ist -
      // das Häkchen "Leihbar", ein Link -, behält seinen eigenen Klick.
      if (ereignis.target.closest("a, button, input, select, label")) return;
      oeffne(knopf);
      return;
    }
    if (art === "buch-neu") { oeffneNeu(knopf); return; }
    if (art === "antrag-menue") { oeffneAntrag(knopf); return; }
    if (art === "jahrgang-anfuegen") { fuegeJahrgangAn(knopf); return; }
    if (art === "jahrgang-entfernen") { knopf.closest("[data-planung-zeile]").remove(); return; }
    if (art === "abbrechen") { knopf.closest("dialog").close(); return; }
    if (art === "meldung-schliessen") { knopf.closest("dialog").close(); return; }
    if (art === "speichern") { speichere(); return; }

    if (art === "anlegen") { legeAn(knopf.closest("dialog")); return; }

    if (art === "abgleich") {
      sende("/api/buchplanung/abgleich", {}, null);
      return;
    }

    // „Liste bestätigen“ und „Bestätigung zurückziehen“ im Kopf einer Fachliste.
    if (art === "menue-oeffnen") {
      const dialog = document.getElementById(knopf.dataset.menue);
      if (dialog) oeffneMenue(dialog);
      return;
    }
    if (art === "bestaetigen" || art === "zurueckziehen") {
      const dialog = knopf.closest("dialog");
      const werte = art === "bestaetigen" ? felder(dialog) : { kuerzel: "", datum: "" };
      if (art === "bestaetigen" && !werte.kuerzel) {
        meldeImMenue(dialog, "Bitte das Kürzel der Fachkonferenzleitung eintragen.");
        return;
      }
      if (art === "bestaetigen" && !werte.datum) {
        meldeImMenue(dialog, "Bitte das Datum der Bestätigung eintragen.");
        return;
      }
      const vorher = JSON.parse(dialog.dataset.vorher || "null");
      const pfad = "/api/buchplanung/fach";
      const fachkoerper = (stand, basis) => ({
        fach: dialog.dataset.fach, kuerzel: stand.fach.kuerzel || "",
        datum: stand.fach.datum || null, vorher: basis,
      });
      const eingabe = { fach: { kuerzel: werte.kuerzel, datum: werte.datum || null } };
      sende(pfad, fachkoerper(eingabe, vorher), dialog, (aktuell) => zeigeUnterschiede({
        pfad: pfad, vorher: vorher, aktuell: aktuell, eingabe: eingabe, koerper: fachkoerper,
      }));
      return;
    }
    if (art === "unterschiede-speichern") { speichereUnterschiede(); return; }
    if (art === "zeile-neu") { neueZeile(knopf); return; }
    if (art === "jahrgaenge-bearbeiten") {
      schalteJahrgangsbearbeitung(knopf.closest("dialog"), true);
      return;
    }
    if (art === "jahrgaenge-fertig") {
      beendeJahrgangsbearbeitung(knopf.closest("dialog"));
      return;
    }
    if (art === "jahrgaenge-abbrechen") {
      meldeImMenue(knopf.closest("dialog"), "");
      brecheJahrgangsbearbeitungAb(knopf.closest("dialog"));
      return;
    }
    if (art === "jahrgangsspalte-hinzufuegen") {
      fuegeJahrgangHinzu(knopf.closest("dialog"));
      return;
    }
    if (art === "jahrgangsspalte-entfernen") { entferneJahrgang(knopf); return; }
    if (art === "zeile-entfernen") { knopf.closest("tr").remove(); return; }
    if (art === "aus-iserv") { belegeAusIservVor(knopf.closest("dialog")); return; }
    if (art === "faecher-speichern") { speichereFaecher(knopf.closest("dialog")); return; }
    if (art === "fachangaben-speichern") { speichereFachangaben(knopf.closest("dialog")); return; }

    if (art === "antrag") {
      const zeile = knopf.closest("[data-antrag]");
      const begruendung = zeile.querySelector('[data-antrag-feld="begruendung"]');
      // Ohne data-ergebnis (der Knopf „Speichern“ an der Begründung) bleibt
      // die Entscheidung, wie sie ist: null statt "".
      const ergebnis = "ergebnis" in knopf.dataset ? knopf.dataset.ergebnis : null;
      sende("/api/buchplanung/antrag", {
        isbn: zeile.dataset.isbn, fach: zeile.dataset.fach,
        jahrgang: Number(zeile.dataset.jahrgang), art: zeile.dataset.antrag,
        // Welche Zeile des Jahrgangs - nach einem Wechsel von „leihbar“ hat er zwei.
        eingefuehrt_ab: zeile.dataset.eingefuehrtAb === undefined ? null
          : zeile.dataset.eingefuehrtAb,
        ergebnis: ergebnis,
        begruendung: begruendung ? begruendung.value.trim() : null,
      }, knopf.closest("dialog"));
    }
  });

  // ── Fächer bearbeiten, Fach bearbeiten ────────────────────────────────────
  //
  // Die Menüs stehen in templates/_faechermenue.html. Eine Fachzeile trägt
  // ``data-faecher-zeile``, eine Regel ``data-regel-zeile``, jedes Feld
  // ``data-feld``; die Status je Jahrgang sind Auswahllisten. Was gilt, prüft
  // der Server; hier wird nur eingesammelt.

  // Beim Öffnen merken, wie das Menü aussah: Abbrechen stellt es wieder her,
  // damit ein halb ausgefülltes Menü beim nächsten Öffnen nicht so dasteht.
  for (const id of ["faecher-menue", "fachangaben-menue"]) {
    const dialog = document.getElementById(id);
    if (!dialog) continue;
    let ursprung = dialog.querySelector(".modal-body").cloneNode(true);
    dialog.addEventListener("close", () => {
      const neu = ursprung.cloneNode(true);
      dialog.querySelector(".modal-body").replaceWith(neu);
      ursprung = neu.cloneNode(true);
      const info = dialog.querySelector("[data-faecher-info]");
      if (info) info.hidden = true;
      if (dialog.dataset.druck !== undefined) {
        delete dialog.dataset.druck;
        dialog.querySelector('.modal-footer [data-planung="abbrechen"]').textContent = "Abbrechen";
      }
      // Ein Fach ohne Kürzel oder Leitung: ohne Speichern zurück zur Übersicht.
      if (dialog.hasAttribute("data-sperre")) window.location.href = dialog.dataset.zurueck;
    });
  }

  function oeffneMenue(dialog) {
    meldeImMenue(dialog, "");
    const datum = dialog.querySelector('[data-planung-feld="datum"]');
    if (datum) datum.value = heute();
    dialog.showModal();
    // Erst jetzt messen: in einem geschlossenen <dialog> hat nichts eine Höhe.
    if (dialog.classList.contains("faecher-modal")) richteFaecherEin(dialog);
    // Das erste sichtbare Feld - ein verstecktes (etwa im Kopf einer
    // Jahrgangsspalte) nähme den Fokus nicht an.
    const erstes = Array.from(dialog.querySelectorAll("input"))
      .find((feld) => feld.type !== "hidden" && feld.offsetParent !== null);
    if (erstes) erstes.focus();
  }

  // Drucken auf der Fach-Übersicht, solange Fächern Kürzel oder Leitung
  // fehlen: erst „Fächer bearbeiten“, mit den Fächern im Hinweis; „Abbrechen“
  // heißt dann „Drucken abbrechen“ (druckmenue.js schickt das Ereignis).
  function oeffneVorDemDruck(faecher) {
    const dialog = document.getElementById("faecher-menue");
    if (!dialog) return;
    dialog.dataset.druck = JSON.stringify(faecher);
    const hinweis = dialog.querySelector("[data-druck-hinweis]");
    hinweis.querySelector("[data-druck-faecher]").textContent = faecher.join(", ");
    hinweis.hidden = false;
    dialog.querySelector('.modal-footer [data-planung="abbrechen"]').textContent = "Drucken abbrechen";
    oeffneMenue(dialog);
  }
  document.addEventListener("sba:faecher-vor-dem-druck", (ereignis) => {
    oeffneVorDemDruck(ereignis.detail.faecher);
  });

  function neueZeile(knopf) {
    const dialog = knopf.closest("dialog");
    const vorlage = dialog.querySelector("#" + CSS.escape(knopf.dataset.vorlage));
    const ziel = dialog.querySelector(knopf.dataset.ziel);
    if (!vorlage || !ziel) return null;
    ziel.appendChild(vorlage.content.cloneNode(true));
    const zeile = ziel.lastElementChild;
    richteFaecherEin(dialog);
    const erstes = zeile.querySelector('input:not([readonly]):not([type="hidden"])');
    if (erstes) erstes.focus();
    return zeile;
  }

  // Jede Spalte so breit wie ihr längster Eintrag; die Überschrift hält die
  // Spalte mindestens so breit wie sich selbst (app.css: nowrap, width 1px).
  // Gemessen wird der Text in der Schrift des Feldes - ``size`` zählte
  // Durchschnittszeichen, und „Gesundheit/Ernährung“ wäre abgeschnitten.
  const messer = typeof document.createElement("canvas").getContext === "function"
    ? document.createElement("canvas").getContext("2d") : null;
  function textbreite(feld, text) {
    const stil = getComputedStyle(feld);
    if (!messer) return text.length * parseFloat(stil.fontSize || "13") * 0.6;
    messer.font = [stil.fontStyle, stil.fontWeight, stil.fontSize, stil.fontFamily].join(" ");
    return messer.measureText(text).width;
  }
  function passeSpaltenAn(tabelle) {
    const spalten = new Map();
    for (const zeile of tabelle.tBodies[0] ? tabelle.tBodies[0].rows : []) {
      Array.from(zeile.cells).forEach((zelle, nummer) => {
        const feld = zelle.querySelector('input[type="text"], input[type="number"]');
        if (!feld) return;
        if (!spalten.has(nummer)) spalten.set(nummer, []);
        spalten.get(nummer).push(feld);
      });
    }
    for (const felder of spalten.values()) {
      const stil = getComputedStyle(felder[0]);
      const rand = ["paddingLeft", "paddingRight", "borderLeftWidth", "borderRightWidth"]
        .reduce((summe, name) => summe + (parseFloat(stil[name]) || 0), 0);
      // Ein Zahlenfeld hat rechts seine Pfeile.
      const zusatz = felder[0].type === "number" ? 22 : 2;
      const breite = Math.max(...felder.map((f) => textbreite(f, f.value || f.placeholder || "")));
      for (const feld of felder) feld.style.minWidth = Math.ceil(breite + rand + zusatz) + "px";
    }
  }
  // Die Bemerkungen sind die des Buchmenüs (``.planung-bemerkung``): sie
  // klappen beim Anklicken auf; hier bekommen sie nur ihre Vorschau.
  function richteFaecherEin(dialog) {
    // Wie hoch die erste Kopfzeile ist: so tief hält das CSS die zweite fest.
    const kopf = dialog.querySelector("[data-jahrgaenge-kopf]");
    if (kopf && kopf.offsetHeight) {
      kopf.closest("table").style.setProperty("--kopfhoehe", kopf.offsetHeight + "px");
    }
    richteStatusEin(dialog);
    dialog.querySelectorAll(".faecher-tabelle").forEach(passeSpaltenAn);
    messeBemerkungen(dialog);
  }

  // Der Status zeigt geschlossen nur die Abkürzung, aufgeklappt „WP – Wahlpflicht“
  // - in derselben Schrift wie die übrigen Felder. Damit die Striche bündig
  // beginnen, wird jede Abkürzung auf die Breite der längsten aufgefüllt:
  // geschützte, schmale und Haar-Leerzeichen, gemessen in dieser Schrift. Das
  // Feld ist genau so breit; was dahinter steht, schneidet es ab. Auch die
  // Auswahllisten der Vorlagen (neue Zeile, neue Spalte) bekommen die Texte.
  const LUECKEN = ["\u00a0", "\u2009", "\u200a"];
  function auffuellung(fehlt, breiten) {
    let beste = "";
    let abstand = fehlt;
    for (let a = 0; a <= 12; a += 1) {
      for (let b = 0; b <= 4; b += 1) {
        for (let c = 0; c <= 4; c += 1) {
          const rest = Math.abs(fehlt - a * breiten[0] - b * breiten[1] - c * breiten[2]);
          if (rest < abstand - 0.01) {
            abstand = rest;
            beste = LUECKEN[0].repeat(a) + LUECKEN[1].repeat(b) + LUECKEN[2].repeat(c);
          }
        }
      }
    }
    return beste;
  }
  function richteStatusEin(dialog) {
    const muster = dialog.querySelector(".faecher-status");
    if (!muster) return;
    const optionen = Array.from(muster.options).filter((o) => o.dataset.kurz !== undefined);
    const breite = (text) => textbreite(muster, text);
    const ziel = Math.max(...optionen.map((o) => breite(o.dataset.kurz)));
    const breiten = LUECKEN.map(breite);
    const texte = new Map(optionen.map((o) => [o.value, o.dataset.kurz +
      auffuellung(ziel - breite(o.dataset.kurz), breiten) + "\u00a0– " + o.dataset.lang]));
    const auswahllisten = [...dialog.querySelectorAll(".faecher-status"),
      ...Array.from(dialog.querySelectorAll("template"),
        (vorlage) => [...vorlage.content.querySelectorAll(".faecher-status")]).flat()];
    for (const auswahl of auswahllisten) {
      for (const option of auswahl.options) {
        if (texte.has(option.value) && option.dataset.kurz !== undefined) {
          option.textContent = texte.get(option.value);
        }
      }
      auswahl.style.width = Math.ceil(ziel) + 1 + "px";
    }
  }
  document.addEventListener("input", (ereignis) => {
    const feld = ereignis.target;
    if (!feld.closest || !feld.closest(".faecher-modal")) return;
    if (feld.classList.contains("jahrgang-eingabe")) feld.classList.remove("fehlerhaft");
    const tabelle = feld.closest(".faecher-tabelle");
    if (tabelle && feld.tagName === "INPUT") passeSpaltenAn(tabelle);
  });

  // ── Die Tabelle „Fächer“ sortieren ────────────────────────────────────────
  //
  // Wie die übrigen Tabellen (sortieren.js, Klickverlauf): erster Klick auf
  // eine Überschrift aufsteigend, jeder weitere kehrt um; bei gleichem Wert
  // bleibt die vorige Reihenfolge (die Sortierung ist stabil), ein leerer
  // Wert steht in beiden Richtungen am Ende. Sortiert wird nach dem, was in
  // den Feldern steht (``data-faecher-sort`` nennt das ``data-feld``). Wie die
  // Fächer auf dem Blatt stehen, ändert das nicht - dort nach Fach.
  const faecherVergleich = new Intl.Collator("de", { numeric: true, sensitivity: "accent" }).compare;
  function sortiereFaecher(kopf) {
    const tabelle = kopf.closest("table");
    const koerper = tabelle.tBodies[0];
    const feld = kopf.dataset.faecherSort;
    const absteigend = kopf.getAttribute("aria-sort") === "ascending";
    for (const andere of tabelle.querySelectorAll("th[data-faecher-sort]")) {
      andere.removeAttribute("aria-sort");
    }
    kopf.setAttribute("aria-sort", absteigend ? "descending" : "ascending");
    const wert = (zeile) => {
      const eingabe = zeile.querySelector('[data-feld="' + feld + '"]');
      return eingabe ? eingabe.value.trim() : "";
    };
    const zeilen = Array.from(koerper.rows);
    zeilen.sort((a, b) => {
      const links = wert(a);
      const rechts = wert(b);
      if (!links || !rechts) return Number(!links) - Number(!rechts);
      const ergebnis = faecherVergleich(links, rechts);
      return absteigend ? -ergebnis : ergebnis;
    });
    for (const zeile of zeilen) koerper.appendChild(zeile);
  }
  document.addEventListener("click", (ereignis) => {
    const kopf = ereignis.target.closest && ereignis.target.closest("th[data-faecher-sort]");
    if (kopf) sortiereFaecher(kopf);
  });

  // ── Die Jahrgangsspalten von „Fächer bearbeiten“ ──────────────────────────
  //
  // Welche Jahrgänge es gibt, sagen die Köpfe (``data-jahrgang-kopf``): ihre
  // Felder tragen die Zahl. „Bearbeiten“ macht sie zu Feldern mit „×“ davor
  // und hängt rechts eine Spalte „+“ an; ein Klick darauf macht sie zu einer
  // Jahrgangsspalte, in deren Kopf eine Zahl muss, und dahinter steht wieder
  // „+“. „Fertig“ behält, was sich geändert hat, „Abbrechen“ stellt die
  // Tabelle wieder her, wie sie vor „Bearbeiten“ war. Jede Zeile hat je Kopf
  // eine Auswahl, in derselben Reihenfolge - auch die Vorlage für neue Zeilen.
  // Gespeichert wird erst mit „Speichern“.

  function jahrgangskoepfe(dialog) {
    return Array.from(dialog.querySelectorAll("[data-jahrgang-kopf]"));
  }

  // Die Zeilen der Fächertabelle samt der Vorlage für neue.
  function fachzeilen(dialog) {
    const vorlage = dialog.querySelector("#faecher-neue-zeile");
    return [...dialog.querySelectorAll("tbody[data-faecher] > tr"),
      ...(vorlage ? vorlage.content.querySelectorAll("tr") : [])];
  }

  function bearbeitetJahrgaenge(dialog) {
    const tabelle = dialog.querySelector(".faecher-faecher");
    return Boolean(tabelle && tabelle.classList.contains("jahrgaenge-bearbeiten"));
  }

  function setzeSpaltenzahl(dialog) {
    const kopf = dialog.querySelector("[data-jahrgaenge-kopf]");
    const plus = dialog.querySelector(".faecher-faecher .faecher-plus") ? 1 : 0;
    if (kopf) kopf.colSpan = Math.max(jahrgangskoepfe(dialog).length + plus, 1);
  }

  // Hängt an Kopf und jede Zeile hinter die letzte Jahrgangsspalte an, was
  // die Vorlage für eine Spalte hat (Kopf und Zelle).
  function haengeSpalteAn(dialog, vorlage) {
    const teile = vorlage.content;
    const kopfzeile = dialog.querySelector(".faecher-faecher thead tr + tr");
    const koepfe = kopfzeile.querySelectorAll("th");
    const kopf = teile.querySelector("th").cloneNode(true);
    if (koepfe.length) koepfe[koepfe.length - 1].after(kopf);
    else kopfzeile.prepend(kopf);
    for (const zeile of fachzeilen(dialog)) {
      const zellen = zeile.querySelectorAll("td.faecher-jahrgang, td.faecher-plus-zelle");
      const zelle = teile.querySelector("td").cloneNode(true);
      if (zellen.length) zellen[zellen.length - 1].after(zelle);
      else zeile.cells[3].after(zelle);
    }
    return kopf;
  }

  function entfernePlusspalte(dialog) {
    const kopf = dialog.querySelector(".faecher-faecher .faecher-plus");
    if (kopf) kopf.remove();
    for (const zeile of fachzeilen(dialog)) {
      const zelle = zeile.querySelector("td.faecher-plus-zelle");
      if (zelle) zelle.remove();
    }
  }

  // Wie die Spalten vor „Bearbeiten“ aussahen - für „Abbrechen“.
  const vorDemBearbeiten = new WeakMap();

  function schalteJahrgangsbearbeitung(dialog, an) {
    if (bearbeitetJahrgaenge(dialog) === an) return;
    const tabelle = dialog.querySelector(".faecher-faecher");
    const vorlage = dialog.querySelector("#faecher-neue-zeile");
    if (an) {
      vorDemBearbeiten.set(dialog, {
        tabelle: tabelle.cloneNode(true),
        vorlage: vorlage ? vorlage.content.cloneNode(true) : null,
      });
      tabelle.classList.add("jahrgaenge-bearbeiten");
      haengeSpalteAn(dialog, dialog.querySelector("#faecher-plus-spalte"));
    } else {
      tabelle.classList.remove("jahrgaenge-bearbeiten");
      entfernePlusspalte(dialog);
      vorDemBearbeiten.delete(dialog);
    }
    setzeSpaltenzahl(dialog);
    passeSpaltenAn(tabelle);
  }

  function brecheJahrgangsbearbeitungAb(dialog) {
    const vorher = vorDemBearbeiten.get(dialog);
    if (!vorher) return;
    dialog.querySelector(".faecher-faecher").replaceWith(vorher.tabelle);
    const vorlage = dialog.querySelector("#faecher-neue-zeile");
    if (vorlage && vorher.vorlage) vorlage.content.replaceChildren(vorher.vorlage);
    vorDemBearbeiten.delete(dialog);
    richteFaecherEin(dialog);
  }

  // Ein Klick auf „+“: daraus wird eine Jahrgangsspalte, und dahinter steht
  // wieder „+“.
  function fuegeJahrgangHinzu(dialog) {
    entfernePlusspalte(dialog);
    const kopf = haengeSpalteAn(dialog, dialog.querySelector("#faecher-neuer-jahrgang"));
    haengeSpalteAn(dialog, dialog.querySelector("#faecher-plus-spalte"));
    setzeSpaltenzahl(dialog);
    richteStatusEin(dialog);
    passeSpaltenAn(dialog.querySelector(".faecher-faecher"));
    kopf.querySelector(".jahrgang-eingabe").focus();
  }

  function entferneJahrgang(knopf) {
    const dialog = knopf.closest("dialog");
    const kopf = knopf.closest("[data-jahrgang-kopf]");
    const nummer = jahrgangskoepfe(dialog).indexOf(kopf);
    kopf.remove();
    for (const zeile of fachzeilen(dialog)) {
      const zelle = zeile.querySelectorAll("td.faecher-jahrgang")[nummer];
      if (zelle) zelle.remove();
    }
    setzeSpaltenzahl(dialog);
  }

  // Die Jahrgänge der Spalten, wie die Köpfe sie nennen - oder eine Meldung.
  // Geprüft wird wie auf dem Server (``fehler_der_jahrgaenge``): eine Zahl,
  // möglich sind 1 bis 13, jede nur einmal. Schon „Fertig“ prüft, nicht erst
  // „Speichern“; ein falsches Feld wird markiert und bekommt den Fokus, und
  // der Bearbeiten-Modus bleibt offen.
  const MOEGLICHE_JAHRGAENGE = { von: 1, bis: 13 };
  function jahrgaengeDerKoepfe(dialog) {
    const felder = Array.from(
      dialog.querySelectorAll("[data-jahrgang-kopf] .jahrgang-eingabe"));
    felder.forEach((feld) => feld.classList.remove("fehlerhaft"));
    const texte = felder.map((feld) => feld.value.trim());
    const zahlen = texte.map(Number);
    const falsch = (nummer, meldung) => {
      felder[nummer].classList.add("fehlerhaft");
      schalteJahrgangsbearbeitung(dialog, true);
      felder[nummer].focus();
      return meldung;
    };
    for (const [nummer, text] of texte.entries()) {
      if (!text) return falsch(nummer, "Bitte für jede Jahrgangsspalte eine Zahl eintragen.");
      if (!/^\d{1,2}$/.test(text)) {
        return falsch(nummer, "„" + text + "“ ist kein Jahrgang. Bitte eine Zahl eintragen.");
      }
      const zahl = zahlen[nummer];
      if (zahl < MOEGLICHE_JAHRGAENGE.von || zahl > MOEGLICHE_JAHRGAENGE.bis) {
        return falsch(nummer, "Jahrgang " + zahl + " gibt es nicht; möglich sind " +
          MOEGLICHE_JAHRGAENGE.von + "–" + MOEGLICHE_JAHRGAENGE.bis + ".");
      }
      if (zahlen.indexOf(zahl) !== nummer) {
        return falsch(nummer, "Jahrgang " + zahl + " steht zweimal da.");
      }
    }
    return zahlen;
  }

  // „Fertig“: nur mit stimmigen Jahrgängen.
  function beendeJahrgangsbearbeitung(dialog) {
    const jahrgaenge = jahrgaengeDerKoepfe(dialog);
    if (typeof jahrgaenge === "string") {
      meldeImMenue(dialog, jahrgaenge);
      return;
    }
    meldeImMenue(dialog, "");
    schalteJahrgangsbearbeitung(dialog, false);
  }

  // Die Angaben einer Fachzeile - ohne die Felder der Regeln darin (``Fach
  // bearbeiten`` hat Fach und Regeln in einem Körper). ``jahrgaenge`` gehört
  // zu den Auswahllisten in ihrer Reihenfolge; ohne nennt jede ihren eigenen
  // (``data-jahrgang``).
  function fachangabe(zeile, jahrgaenge) {
    const werte = {};
    for (const feld of zeile.querySelectorAll("[data-feld]")) {
      if (feld.closest("[data-regel-zeile]") || feld.dataset.feld === "status") continue;
      werte[feld.dataset.feld] = feld.value.trim();
    }
    werte.status = {};
    zeile.querySelectorAll('[data-feld="status"]').forEach((auswahl, nummer) => {
      const jahrgang = jahrgaenge ? jahrgaenge[nummer] : auswahl.dataset.jahrgang;
      if (auswahl.value && jahrgang !== undefined) werte.status[jahrgang] = auswahl.value;
    });
    return werte;
  }

  const zahl = (text) => (text === "" ? null : Number(text));

  function wahlregeln(dialog) {
    const regeln = [];
    for (const zeile of dialog.querySelectorAll("[data-regel-zeile]")) {
      const werte = {};
      for (const feld of zeile.querySelectorAll("[data-feld]")) {
        werte[feld.dataset.feld] = feld.value.trim();
      }
      // Eine Zeile, in die nichts eingetragen ist, zählt nicht.
      if (!Object.values(werte).some(Boolean)) continue;
      regeln.push(Object.assign(werte, {
        mindestens: zahl(werte.mindestens), hoechstens: zahl(werte.hoechstens),
      }));
    }
    return regeln;
  }

  function speichereFaecher(dialog) {
    const jahrgaenge = jahrgaengeDerKoepfe(dialog);
    if (typeof jahrgaenge === "string") {
      meldeImMenue(dialog, jahrgaenge);
      return;
    }
    const faecher = [];
    for (const zeile of dialog.querySelectorAll("tbody [data-faecher-zeile]")) {
      const angabe = fachangabe(zeile, jahrgaenge);
      if (!hatEintrag(angabe)) continue;
      // Unter welchem Namen das Fach beim Öffnen dastand: so erkennt der
      // Server eine Umbenennung (leer bei einer neuen Zeile).
      angabe.bisher = zeile.dataset.bisher || "";
      faecher.push(angabe);
    }
    // Vor dem Drucken müssen die genannten Fächer danach vollständig sein;
    // dann lädt die Seite mit ``drucken`` und öffnet das Druckmenü (druckmenue.js).
    const druck = dialog.dataset.druck ? JSON.parse(dialog.dataset.druck) : null;
    sende("/api/buchplanung/faecher", {
      faecher: faecher, regeln: wahlregeln(dialog), jahrgaenge: jahrgaenge,
      vorhandene: JSON.parse(dialog.dataset.vorhandene || "[]"),
      pflicht: druck || [],
    }, dialog, undefined, druck ? () => {
      const adresse = new URL(window.location.href);
      adresse.searchParams.set("drucken", "1");
      return adresse.toString();
    } : undefined);
  }

  // Steht in einer Fachzeile irgendetwas? Ohne zählt sie nicht.
  function hatEintrag(angabe) {
    return Object.values(angabe).some((wert) =>
      typeof wert === "object" ? Object.keys(wert).length > 0 : Boolean(wert));
  }

  function speichereFachangaben(dialog) {
    sende("/api/buchplanung/fach/angaben", {
      fach: dialog.dataset.fach,
      angabe: fachangabe(dialog.querySelector("[data-faecher-zeile]")),
      regeln: wahlregeln(dialog),
      vorhandene: JSON.parse(dialog.dataset.vorhandene || "[]"),
    }, dialog);
  }

  // „Aus IServ vorbelegen“: nur leere Auswahllisten, und ein Fach, das das
  // Menü noch nicht hat, kommt als neue Zeile dazu. Der Vorschlag ist je Fach
  // {Jahrgang: Status}; welche Auswahl welcher Jahrgang ist, sagen die Köpfe
  // (``Fächer bearbeiten``) oder die Auswahl selbst (``Fach bearbeiten``).
  // Gespeichert ist damit noch nichts.
  function belegeAusIservVor(dialog) {
    const vorschlag = JSON.parse(dialog.dataset.vorschlag || "null");
    if (!vorschlag) return;
    const koepfe = jahrgangskoepfe(dialog).map((kopf) =>
      kopf.querySelector(".jahrgang-eingabe").value.trim());
    let felderGesetzt = 0;
    let neu = 0;
    const fuelle = (zeile, status) => {
      zeile.querySelectorAll('[data-feld="status"]').forEach((auswahl, nummer) => {
        const jahrgang = koepfe.length ? koepfe[nummer] : auswahl.dataset.jahrgang;
        if (!auswahl.value && status[jahrgang]) {
          auswahl.value = status[jahrgang];
          felderGesetzt += 1;
        }
      });
    };
    if (dialog.dataset.fach !== undefined) {
      fuelle(dialog.querySelector("[data-faecher-zeile]"), vorschlag);
    } else {
      const zeilen = new Map();
      for (const zeile of dialog.querySelectorAll("tbody [data-faecher-zeile]")) {
        const name = zeile.querySelector('[data-feld="fach"]').value.trim();
        if (name) zeilen.set(name.toLocaleLowerCase("de"), zeile);
      }
      const knopf = dialog.querySelector('[data-vorlage="faecher-neue-zeile"]');
      for (const [fach, status] of Object.entries(vorschlag)) {
        let zeile = zeilen.get(fach.toLocaleLowerCase("de"));
        if (!zeile) {
          zeile = neueZeile(knopf);
          zeile.querySelector('[data-feld="fach"]').value = fach;
          neu += 1;
        }
        fuelle(zeile, status);
      }
    }
    richteFaecherEin(dialog);
    const info = dialog.querySelector("[data-faecher-info]");
    if (info) {
      info.textContent = (felderGesetzt || neu)
        ? "Aus IServ vorbelegt: " + felderGesetzt + (felderGesetzt === 1 ? " Feld" : " Felder") +
          (neu ? ", " + neu + (neu === 1 ? " neues Fach" : " neue Fächer") : "") +
          ". Bitte prüfen und speichern."
        : "Aus IServ gibt es nichts vorzubelegen: die Felder sind schon ausgefüllt.";
      info.hidden = false;
    }
  }

  // Die Bemerkung wächst beim Bearbeiten und klappt danach wieder ein.
  // "focusin"/"focusout" statt focus/blur: die steigen auf und kommen deshalb
  // auch an Feldern an, die erst später im Dialog stehen.
  document.addEventListener("focusin", (ereignis) => {
    if (ereignis.target.classList.contains("planung-bemerkung")) passeHoeheAn(ereignis.target);
  });
  document.addEventListener("focusout", (ereignis) => {
    if (ereignis.target.classList.contains("planung-bemerkung")) klappeEin(ereignis.target);
  });
  document.addEventListener("input", (ereignis) => {
    if (ereignis.target.classList.contains("planung-bemerkung")) passeHoeheAn(ereignis.target);
  });

  // Bemerkungen, die gleich auf der Seite stehen (die Begründungen der
  // Änderungsliste), bekommen ihre Vorschau schon beim Laden. Die in den
  // Menü-Vorlagen sind inert und werden hier nicht gefunden.
  messeBemerkungen(document);

  // Die Zeile ist ein Knopf (role="button"), also öffnet sie auch mit der
  // Tastatur. Die Leertaste würde sonst die Seite scrollen.
  document.addEventListener("keydown", (ereignis) => {
    if (ereignis.key !== "Enter" && ereignis.key !== " ") return;
    const zeile = ereignis.target.closest('[data-planung="aufklappen"]');
    if (!zeile || zeile !== ereignis.target) return;
    ereignis.preventDefault();
    oeffne(zeile);
  });

  // Fehlen einem Fach Kürzel oder Leitung, zeigt seine Seite nur „Fach
  // bearbeiten“: das Menü geht mit der Seite auf und schließt nur mit
  // Speichern oder zurück zur Übersicht. Erst hier am Ende, weil das Messen
  // der Spalten (``textbreite``) weiter oben Angelegtes braucht.
  const gesperrtesFach = document.querySelector("#fachangaben-menue[data-sperre]");
  if (gesperrtesFach) oeffneMenue(gesperrtesFach);
})();

// Das Häkchen „IServ-Vergleich“ in der Farblegende der Fach-Ansicht schaltet
// die Markierungen nach IServ ein (``body.iserv-vergleich``, static/app.css).
// Nach dem Start des Programms ist es aus; gesetzt gilt es für alle Fächer und
// über das Neuladen hinweg (etwa nach dem Speichern im Planungsmenü), bis das
// Programm neu startet. Gespeichert wird dafür das Kennzeichen des Programmstarts
// (``data-programmstart``, app/api/gemeinsam.py): passt es nicht mehr, ist es aus.
(function () {
  if (typeof document === "undefined") return;
  const schalter = document.getElementById("iserv-vergleich");
  if (!schalter) return;
  const SCHLUESSEL = "iserv-vergleich";
  const start = schalter.dataset.programmstart;
  function setze(an) {
    schalter.checked = an;
    document.body.classList.toggle("iserv-vergleich", an);
  }
  let an;
  // Ohne Speicher (Privatmodus mit gesperrtem Speicher) gilt es nur für diese Seite.
  try { an = window.localStorage.getItem(SCHLUESSEL) === start; } catch { an = false; }
  setze(an);
  schalter.addEventListener("change", () => {
    setze(schalter.checked);
    try {
      if (schalter.checked) window.localStorage.setItem(SCHLUESSEL, start);
      else window.localStorage.removeItem(SCHLUESSEL);
    } catch { /* siehe oben */ }
  });
})();
