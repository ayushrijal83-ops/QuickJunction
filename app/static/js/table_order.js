/* QR guest pages, enhancement only: change a quantity without reloading the
 * menu, so the guest keeps their place in it. The form is sent exactly as the
 * browser would send it; the page that comes back is the normal one, and only
 * the parts named in data-cart-form are taken from it. Without this file, or
 * if anything is unexpected, the ordinary page load does the same job.
 *
 * One request at a time, in order. Taps made meanwhile wait their turn and
 * then act on the refreshed control, so none is lost; "Send order" waits too,
 * so what is sent is what the guest sees.
 */
(function () {
  "use strict";
  if (!window.fetch || !window.DOMParser) { return; }
  var TIMEOUT_MS = 10000;
  var busy = false;
  var waiting = [];        // taps: { item, step }
  var sendWaiting = false; // "Send order" pressed while a tap was on its way

  function say(text) {
    var live = document.getElementById("global-status");
    if (live) { live.textContent = text; }
  }

  function forget() { waiting = []; sendWaiting = false; }

  function offline() {
    forget();
    var old = document.getElementById("guest-offline");
    if (old) { old.remove(); }
    var note = document.createElement("div");
    note.id = "guest-offline";
    note.className = "alert alert-warning m-0 rounded-0 text-center";
    note.setAttribute("role", "alert");
    note.textContent = "No connection to the restaurant. Check the Wi-Fi and tap again.";
    document.body.insertBefore(note, document.body.firstChild);
  }

  // Never reload(): the page may be the answer to "Send order", and
  // reloading that would send the order again.
  function openPage(form) {
    forget();
    window.location.replace(form.getAttribute("data-cart-page"));
  }

  // The current button for a dish: the one tapped may have been replaced.
  function control(item, step) {
    var input = document.querySelector('[data-cart-form] input[name="menu_item_id"][value="' + item + '"]');
    return input && input.form.querySelector(step ? '[data-step="' + step + '"]:not([disabled])' : "button:not([disabled])");
  }

  function next() {
    while (waiting.length) {
      var tap = waiting.shift();
      var button = control(tap.item, tap.step);
      if (button) { send(button.form, button); return; }
    }
    if (sendWaiting) {
      sendWaiting = false;
      var order = document.querySelector("[data-cart-send] button:not([disabled])");
      if (order) { order.click(); }
    }
  }

  function send(form, button) {
    busy = true;
    button.setAttribute("aria-busy", "true");
    var body = new URLSearchParams(new FormData(form));
    body.set(button.name, button.value);
    var step = button.getAttribute("data-step");
    var item = body.get("menu_item_id");
    var options = { method: "POST", body: body, credentials: "same-origin" };
    var timer = null;
    if (window.AbortController) {
      var abort = new AbortController();
      options.signal = abort.signal;
      timer = setTimeout(function () { abort.abort(); }, TIMEOUT_MS);
    }

    fetch(form.action, options)
      .then(function (response) { return response.ok ? response.text() : null; })
      .then(function (html) {
        var page = html === null ? null : new DOMParser().parseFromString(html, "text/html");
        var pairs = page && form.getAttribute("data-cart-form").split(",").map(function (selector) {
          return [document.querySelector(selector), page.querySelector(selector)];
        });
        // An error, a dish sold out meanwhile, an emptied order, an ended visit: show the real page.
        if (!pairs || pairs.some(function (pair) { return !pair[0] || !pair[1]; })) {
          openPage(form);
          return;
        }
        pairs.forEach(function (pair) { pair[0].replaceWith(document.importNode(pair[1], true)); });
        var banner = document.getElementById("guest-offline");
        if (banner) { banner.remove(); }
        var toast = page.querySelector(".qj-toasts");
        document.querySelectorAll(".qj-toasts").forEach(function (old) { old.remove(); });
        if (toast) {
          forget();        // the server refused: let the guest read why before anything else happens
          document.body.appendChild(document.importNode(toast, true));
          document.dispatchEvent(new Event("qj:toasts"));
        }

        // Keep keyboard and screen-reader users where they were.
        var focus = control(item, step) || control(item, null);
        if (focus) { focus.focus({ preventScroll: true }); }
        var count = document.querySelector("#guest-order-tab .qj-count");
        say(toast ? "" : "Your order: " + (count ? count.textContent.trim() : "empty"));
      })
      .catch(offline)
      .then(function () {
        clearTimeout(timer);
        busy = false;
        button.removeAttribute("aria-busy");
        next();
      });
  }

  // Capture phase: a held-back "Send order" must not reach loading.js, which
  // would mark it as on its way.
  window.addEventListener("submit", function (event) {
    var form = event.target, button = event.submitter;
    if (busy && form.hasAttribute("data-cart-send")) {
      event.preventDefault();
      event.stopImmediatePropagation();
      sendWaiting = true;
      return;
    }
    if (!form.hasAttribute("data-cart-form") || !button) { return; }
    event.preventDefault();
    if (busy) {
      waiting.push({ item: form.querySelector('[name="menu_item_id"]').value, step: button.getAttribute("data-step") });
      return;
    }
    send(form, button);
  }, true);
})();
