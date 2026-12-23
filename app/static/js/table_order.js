/* QR guest pages, enhancement only: change a quantity without reloading the
 * menu, so the guest keeps their place in it. The form is sent exactly as the
 * browser would send it; the page that comes back is the normal one, and only
 * the parts named in data-cart-form are taken from it. Without this file, or
 * if anything is unexpected, the ordinary page load does the same job.
 */
(function () {
  "use strict";
  if (!window.fetch || !window.DOMParser) { return; }
  var busy = false;

  function say(text) {
    var live = document.getElementById("global-status");
    if (live) { live.textContent = text; }
  }

  function offline() {
    var old = document.getElementById("guest-offline");
    if (old) { old.remove(); }
    var note = document.createElement("div");
    note.id = "guest-offline";
    note.className = "alert alert-warning m-0 rounded-0 text-center";
    note.setAttribute("role", "alert");
    note.textContent = "No connection to the restaurant. Check the Wi-Fi and tap again.";
    document.body.insertBefore(note, document.body.firstChild);
  }

  document.addEventListener("submit", function (event) {
    var form = event.target, button = event.submitter;
    if (!form.hasAttribute("data-cart-form") || !button) { return; }
    event.preventDefault();
    if (busy) { return; }
    busy = true;
    button.setAttribute("aria-busy", "true");
    var body = new URLSearchParams(new FormData(form));
    body.set(button.name, button.value);
    var step = button.getAttribute("data-step");
    var item = body.get("menu_item_id");

    fetch(form.action, { method: "POST", body: body, credentials: "same-origin" })
      .then(function (response) {
        if (!response.ok) { window.location.reload(); return null; }
        return response.text();
      })
      .then(function (html) {
        if (html === null) { return; }
        var page = new DOMParser().parseFromString(html, "text/html");
        var pairs = form.getAttribute("data-cart-form").split(",").map(function (selector) {
          return [document.querySelector(selector), page.querySelector(selector)];
        });
        // A dish sold out meanwhile, an emptied order, an ended visit: show the real page.
        if (pairs.some(function (pair) { return !pair[0] || !pair[1]; })) {
          window.location.reload();
          return;
        }
        pairs.forEach(function (pair) { pair[0].replaceWith(document.importNode(pair[1], true)); });
        var banner = document.getElementById("guest-offline");
        if (banner) { banner.remove(); }
        var toast = page.querySelector(".qj-toasts");
        document.querySelectorAll(".qj-toasts").forEach(function (old) { old.remove(); });
        if (toast) { document.body.appendChild(document.importNode(toast, true)); }

        // Keep keyboard and screen-reader users where they were.
        var input = document.querySelector('[data-cart-form] input[name="menu_item_id"][value="' + item + '"]');
        if (input) {
          var next = input.form.querySelector('[data-step="' + step + '"]:not([disabled])') ||
                     input.form.querySelector("button:not([disabled])");
          if (next) { next.focus({ preventScroll: true }); }
        }
        var count = document.querySelector("#guest-order-tab .qj-count");
        say(toast ? "" : "Your order: " + (count ? count.textContent.trim() : "empty"));
      })
      .catch(offline)
      .then(function () {
        busy = false;
        button.removeAttribute("aria-busy");
      });
  });
})();
