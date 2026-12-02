/* Paint the saved theme before the first frame (no inline script, so the
   CSP stays strict). app.js re-applies the same values once the manifest
   and config have loaded. */
(function () {
  "use strict";
  var theme = "system";
  var glass = "0";
  var intensity = "soft";
  try {
    theme = localStorage.getItem("ds_theme") || "system";
    if (theme === "glass") theme = "glass-dark";
    if (theme === "graphite") theme = "graphite-dark";
    intensity = localStorage.getItem("ds_glass") || "soft";
    if (theme.indexOf("glass") === 0 || theme.indexOf("aurora") === 0) {
      glass = intensity === "off" ? "0" : "1";
    }
  } catch (e) { /* private mode: keep the defaults */ }
  var root = document.documentElement;
  root.dataset.theme = theme;
  root.dataset.glass = glass;
  root.dataset.glassIntensity = intensity;

  /* Offline shell (PWA). API calls stay network-only in sw.js. */
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("sw.js").catch(() => {});
    });
  }
})();
