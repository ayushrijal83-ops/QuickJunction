/* POS-010: the receipt page's one behaviour -- a Print button.
   A separate file, not an inline handler: the Content-Security-Policy is
   script-src 'self' (app/utils/headers.py), so an onclick attribute would
   be blocked and the button would silently do nothing. The page prints
   perfectly well without JavaScript too, through the browser's own print
   command; this is a convenience, never the only way. */
document.addEventListener("DOMContentLoaded", function () {
  var button = document.querySelector("[data-print]");
  if (button) {
    button.hidden = false;
    button.addEventListener("click", function () { window.print(); });
  }
});
