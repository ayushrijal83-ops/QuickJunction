/* KITCHEN-004, enhancement only.

   The alert itself is server-rendered (app/templates/kitchen/board.html):
   it is on the page before this file runs and stays correct if the file
   never loads, which matters on a kitchen display with no network to spare.
   What this adds is motion -- a brief flash when the number of waiting
   orders has *risen* since the previous 30 s refresh, so a cook who glances
   up sees that something changed rather than re-reading a number.

   The previous count lives in sessionStorage, so it is per display and
   disappears when the browser does. No sound: whether this kitchen has a
   speaker, a bell or neither is D-KIT-02, which is undecided, and a silent
   failed audio play would be worse than no promise at all. */
(function () {
  var KEY = "qj.kitchen.waiting";
  document.addEventListener("DOMContentLoaded", function () {
    var alert = document.querySelector("[data-new-count]");
    var now = alert ? parseInt(alert.getAttribute("data-new-count"), 10) : 0;
    var before = 0;
    try {
      before = parseInt(window.sessionStorage.getItem(KEY) || "0", 10);
    } catch (e) {
      return;                      /* private mode, blocked storage: no flash, no error */
    }
    if (alert && now > before) {
      alert.classList.add("qj-kitchen-alert--new");
      window.setTimeout(function () {
        alert.classList.remove("qj-kitchen-alert--new");
      }, 6000);
    }
    try {
      window.sessionStorage.setItem(KEY, String(isNaN(now) ? 0 : now));
    } catch (e) { /* nothing to do */ }
  });
})();

