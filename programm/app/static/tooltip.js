// Tooltips im Stil von IServ: jedes title-Attribut der Seite erscheint beim
// Überfahren als Bootstrap-3-Popover unter dem Element, so wie IServ die
// Angaben unter den Knöpfen einer Bücherliste erklärt (uib-popover mit
// popover-placement="bottom", popover-trigger="mouseenter", ohne Verzögerung).
// Aussehen in app.css unter „Tooltips im Stil der IServ-Popover“.
//
// Die Vorlagen schreiben weiter gewöhnliche title-Attribute; ohne Skript
// bleibt der Tooltip des Browsers. Solange der Popover steht, liegt der Text in
// data-tooltip und title fehlt, sonst zeigte der Browser seinen eigenen dazu.
// Beim Ausblenden kommt title zurück - es sei denn, ein Skript hat inzwischen
// ein neues gesetzt. CSS, das an [title] hängt (cursor: help), muss deshalb
// auch [data-tooltip] nennen.
//
// Ausgeblendet wird beim Verlassen, bei Mausklick, Taste, Scrollen und
// Größenänderung - der Klick vor allem, damit ein Klick-Handler title wieder
// vorfindet, wenn er es ändern oder entfernen will.
(function (global) {
  "use strict";

  const ABSTAND = 10;  // .popover.bottom { margin-top: 10px }
  const RAND = 5;      // Mindestabstand zum Fensterrand
  const PFEIL = 11;    // .popover > .arrow { border-width: 11px }
  const ECKE = 6;      // border-radius: der Pfeil bleibt aus der Rundung

  // Wohin der Popover kommt: unter das Element, waagrecht mittig, aber nie
  // über den Fensterrand. Passt er unten nicht hin, oben aber schon, dann oben.
  // Der Pfeil zeigt weiter auf die Mitte des Elements.
  function platziereTooltip(ziel, breite, hoehe, fensterBreite, fensterHoehe) {
    const mitte = (ziel.left + ziel.right) / 2;
    const links = Math.max(RAND, Math.min(mitte - breite / 2, fensterBreite - RAND - breite));
    const pfeil = Math.max(PFEIL + ECKE, Math.min(mitte - links, breite - PFEIL - ECKE));
    let seite = "bottom";
    let oben = ziel.bottom + ABSTAND;
    if (oben + hoehe > fensterHoehe - RAND && ziel.top - ABSTAND - hoehe >= RAND) {
      seite = "top";
      oben = ziel.top - ABSTAND - hoehe;
    }
    return { seite, links, oben, pfeil };
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports = { platziereTooltip, ABSTAND, RAND, PFEIL, ECKE };
    return;
  }

  let aktiv = null;      // { element, popover }
  let gesperrt = null;   // nach einem Klick: erst wieder, wenn die Maus es verlässt

  function trageTitel(ziel) {
    const element = ziel instanceof Element ? ziel.closest("[title], [data-tooltip]") : null;
    if (!element || element === document.documentElement || element === document.body) return null;
    return element;
  }

  function zeige(element) {
    const text = element.getAttribute("title") ?? element.dataset.tooltip ?? "";
    if (!text.trim()) return;
    element.dataset.tooltip = text;
    element.removeAttribute("title");

    const popover = document.createElement("div");
    popover.className = "popover bottom fade";
    popover.id = "tooltip-iserv";
    popover.setAttribute("role", "tooltip");
    const pfeil = document.createElement("div");
    pfeil.className = "arrow";
    const inhalt = document.createElement("div");
    inhalt.className = "popover-content";
    inhalt.textContent = text;
    popover.append(pfeil, inhalt);
    // Ein modaler Dialog liegt in der obersten Ebene - der Popover muss mit
    // hinein, sonst stünde er dahinter.
    (element.closest("dialog[open]") || document.body).appendChild(popover);

    const rahmen = element.getBoundingClientRect();
    const ort = platziereTooltip(rahmen, popover.offsetWidth, popover.offsetHeight,
      document.documentElement.clientWidth, document.documentElement.clientHeight);
    popover.classList.replace("bottom", ort.seite);
    popover.style.left = ort.links + "px";
    popover.style.top = ort.oben + "px";
    pfeil.style.left = (ort.pfeil - 1) + "px";  // relativ zur Innenkante (1px Rahmen)
    element.setAttribute("aria-describedby", popover.id);
    aktiv = { element, popover };
    requestAnimationFrame(() => popover.classList.add("in"));
  }

  function verstecke() {
    if (!aktiv) return;
    const { element, popover } = aktiv;
    aktiv = null;
    popover.remove();
    element.removeAttribute("aria-describedby");
    if (!element.hasAttribute("title")) element.setAttribute("title", element.dataset.tooltip);
    delete element.dataset.tooltip;
  }

  document.addEventListener("mouseover", (ereignis) => {
    const element = trageTitel(ereignis.target);
    if (aktiv && aktiv.element === element) return;
    verstecke();
    if (element !== gesperrt) gesperrt = null;
    if (element && !gesperrt) zeige(element);
  });
  document.addEventListener("mouseout", (ereignis) => {
    const nach = trageTitel(ereignis.relatedTarget);
    if (aktiv && nach !== aktiv.element) verstecke();
    if (gesperrt && nach !== gesperrt) gesperrt = null;
  });
  document.addEventListener("mousedown", () => {
    if (aktiv) gesperrt = aktiv.element;
    verstecke();
  }, true);
  document.addEventListener("keydown", verstecke, true);
  document.addEventListener("scroll", verstecke, { capture: true, passive: true });
  global.addEventListener("resize", verstecke);
  global.addEventListener("blur", verstecke);
}(typeof window !== "undefined" ? window : globalThis));
