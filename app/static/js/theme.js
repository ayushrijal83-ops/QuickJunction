/* Applies the saved (or system) colour theme before first paint, so nobody
 * ever sees a flash of the wrong one. Loaded synchronously in <head> in all
 * three shells; everything else is in app.js.
 *
 * The per-shell default arrives on this script tag as data-default-theme:
 * the customer site opens dark (the Obsidian identity), the operations
 * console opens light. A saved choice always wins over both, and the system
 * preference is consulted only when nothing is saved and no default is
 * given. Without JavaScript the page keeps the attribute the server wrote,
 * which is the same default.
 */
(function () {
  "use strict";
  var valid = function (t) { return t === "light" || t === "dark"; };

  var saved = null;
  try {
    saved = localStorage.getItem("qj-theme");
  } catch (e) { /* storage blocked (private window, blocked site data) */ }

  var theme = saved;
  if (!valid(theme)) {
    var script = document.currentScript;
    var fallback = script && script.getAttribute("data-default-theme");
    if (valid(fallback)) {
      theme = fallback;
    } else {
      theme = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches
        ? "dark" : "light";
    }
  }
  document.documentElement.setAttribute("data-bs-theme", theme);
})();
