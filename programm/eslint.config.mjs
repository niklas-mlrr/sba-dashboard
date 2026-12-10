// ESLint für die Skripte in app/static/ (npm run lint, CI-Schritt "ESLint").
//
// Die Skripte sind klassische <script>-Dateien ohne Bundler: jede läuft im
// globalen Gültigkeitsbereich der Seite, und drei von ihnen (buchplanung.js,
// mittelspalte.js, sortieren.js) exportieren ihre reinen Funktionen zusätzlich
// über "module.exports", damit die node-Tests sie laden können
// (tests/test_*_js.py). Daher sourceType "script" und neben den
// Browser-Globals nur "module" als bekannter Name.
import js from "@eslint/js";
import globals from "globals";

export default [
  { ignores: ["app/static/vendor/"] },
  js.configs.recommended,
  {
    files: ["app/static/**/*.js"],
    languageOptions: {
      ecmaVersion: 2022,
      sourceType: "script",
      globals: { ...globals.browser, module: "readonly" },
    },
  },
];
