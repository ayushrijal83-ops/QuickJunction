# UI redesign — progress log

> **Former product name:** Quick Junction was the former product name. The product was subsequently rebranded as TAVORA. This is a historical record and is kept as written; "Quick Junction" below refers to the product as it was then named.


**Started and carried out 2026-11-21.** Working tree only: nothing staged,
committed, pushed or deployed, and no production data touched. The
inventory of every template is `docs/UI_REDESIGN_TEMPLATE_INVENTORY.md`;
the evidence summary is `docs/UI_REDESIGN_FINAL_REPORT.md`.

---

## 1. Design decisions, and why

### The one that shaped everything: extend, do not replace

`app.css` (1,666 lines) and `site.css` (635 lines) already held a token
system, a component layer and — importantly — **contracts that 9 test
modules assert against by path and by content**. Rewriting them would have
produced a prettier diff and a worse outcome: a day of chasing broken
assertions that were protecting real behaviour.

So the redesign is a **third stylesheet**, `app/static/css/qj-ui.css`,
loaded **last** in all three shells. It is the authority for tokens and
components; the two older sheets keep their layout underneath. A guard test
asserts the load order, because that order is the whole mechanism.

This also made the 29 templates that use `.qj-page-header` free: the class
adopts the new page-head design in CSS, so they were redesigned without
being edited.

### Premium minimalism as the base, three treatments as accents

The brief names four styles. Used indiscriminately they fight each other,
so each has a defined job and **a surface may carry at most one**:

| Treatment | Where it is applied | Why there |
| --- | --- | --- |
| **Minimalism** | Everything not listed below | It is the readable default for dense operational data |
| **Glass** | Operations topbar, customer top nav, modals, dropdowns, toasts | Things that float over content. Blur reads as depth exactly where there *is* depth |
| **Clay** | Primary and submit buttons, the POS "create order" key, empty-state icons | High-intent targets. Clay makes a control look pressable, which is what a thumb is looking for |
| **Neumorphic** | Segmented controls — the sign-in portal switcher and the three report range filters | Small clusters where "which one is selected" is the only question. An inset key answers it without colour |

Glass is never put behind body copy, a data table or a form, and every
glass surface carries an **opaque colour floor** so text stays legible when
`backdrop-filter` is unsupported. `prefers-contrast: more` turns the blur
off entirely.

### A second accent colour

The old palette was one warm note (terracotta) plus a gold. Everything
semantic — links, focus, information — competed with the brand. The
redesign adds **deep teal** as the accent: focus rings, information states
and the selected-row rail. It is the colour the eye is not already using
for "this is the restaurant's brand".

### The customer site gained a light theme

M6.1 built the customer shell dark-only, on purpose, and said so. The
owner's direction requires both themes everywhere, so the shell now:

* still **opens dark**, keeping the approved Obsidian + Champagne identity
  as the first impression;
* carries the full light token set — warm ivory paper, champagne darkened
  to `#7a5a18` so it holds AA on it;
* has the switcher in its navigation and `theme.js` in its head, so a
  returning visitor never sees a flash of the theme they did not choose.

`tests/test_m6_design.py` was updated to the new contract. It is a
**stronger** assertion than the one it replaces, not a weaker one: the old
test said "dark, and no switcher"; the new one says "opens dark, carries
the pre-paint script, declares its default, and offers the switcher", plus
a second test that the light theme actually resolves to tokens.

---

## 2. What was built

### `app/static/css/qj-ui.css` — the design system

18 sections, ~1,900 lines:

1–3 **Tokens.** Spacing (10 steps), radius (7), type scale (11 sizes, 4
line heights, 4 weights), component sizing, layout, motion (4 durations,
3 easings), blur. Then four complete palettes: operations light,
operations dark, customer dark, customer light. Bootstrap's own variables
are pointed at the tokens in every one, so vendor components and utility
classes inherit the redesign instead of fighting it.

4 **Base and typography.** A heading scale, an eyebrow, a lead, a label,
and **data typography** — tabular figures and no mid-value wrapping for
every money value, count and time, which is what makes a column of
currency scannable.

5 **Surfaces.** Flat, five elevation steps, glass, clay, neumorphic.

6 **Buttons.** All sixteen variants the brief names, four sizes, and the
shared states on the base class with each variant stating its own hover.
Bootstrap's `.btn-*` names are mapped onto the same variants, which is how
71 templates changed appearance without being rewritten.

7–13 **Forms, tables, cards, KPI, badges, navigation, overlays, data
display.** Including the status-badge vocabulary, rebuilt on semantic
tokens — it had been hard-coded twice (a light set and a dark set), which
meant the customer shell, a third theme, had never been considered.

14 **POS and kitchen.** Touch sizing, no hover lift, no entrance
animation; a guard test asserts the POS item carries neither.

15–18 **Motion, accessibility, responsive, print.**

### Templates

* **`base.html`** — loads the design system, `theme.js` in every shell with
  a per-shell default, the switcher in the customer navigation.
* **`partials/_dashboard.html`** — a new `page_head` macro, `action` gained
  named variants, the empty state uses clay.
* **`partials/_forms.html`** — an `actions` macro for form footers; submit
  defaults to the clay button.
* **`staff/order_new.html` — the POS, rebuilt.** From a three-column table
  with a number box per row to a card grid grouped by category with a
  sticky order panel, a segmented order-type control and a touch-sized
  create key. **The server contract is identical**: the same `qty_<id>`
  inputs, `source` radios, `table_id` select and `action=review|create`
  submits. A guard test asserts each one against the template, because
  that identity is what makes this a presentation change.
* **`js/theme.js`** — reads a per-shell default from its own script tag.

---

## 3. Defects found in the browser, and fixed

Every one of these rendered as valid HTML and passed every test. They are
the reason the brief asks for a browser pass rather than a screenshot of a
mockup.

| # | Defect | Cause | Fix |
| --- | --- | --- | --- |
| 1 | Select chevrons **tiled across the whole control** | `app.css` sets `background` as a shorthand, which resets `repeat` and `position`; the new rule only restated `background-image` | Restate repeat, position and size |
| 2 | **Every customer hero lost its scrim**, stranding white text on a photograph | `site.css` consumes `--qj-scrim` as a bare `r, g, b` triplet inside `rgba()`; the new token set redefined it as a complete `rgba()`, making the expression invalid | The overlay colour got its own name, `--qj-overlay`; a test now asserts `--qj-scrim` stays a triplet |
| 3 | The **customer light theme did nothing** | Selectors written as `body.qj-site[data-bs-theme="light"]`, but the attribute is on `<html>` | Select through the root; a test forbids the body-anchored form |
| 4 | Hero headings went **dark ink on a dark veil** the moment the light theme existed | Hero type inherited `--qj-ink` | Hero type is pinned light in both themes — it sits on a photograph, not on the page |
| 5 | A validation toast rendered as a **full-height white panel** | `app.css` anchors `.qj-toasts` to the top; the new rule added a `bottom`, so the container spanned the viewport and stretched its single child | Anchor to the top explicitly, `bottom: auto`, `align-content: start` |
| 6 | The entire **floor-plan section was dead code** | Written as `.qj-table-card`; the markup says `.qj-tablecard` | Renamed, and a sweep script now lists every `qj-` class styled but present in no template |

**Finding 6 is the one worth keeping.** A stylesheet cannot tell you a
selector matches nothing. The sweep that found it compares every class the
design system styles against every template and the other two stylesheets,
and it is recorded in the final report so it can be re-run.

---

## 4. Verification performed

| Check | Result |
| --- | --- |
| Pages rendered in Chrome | Home, menu, cart, register, login, 404, staff queue, POS, kitchen board, floor plan, order detail, reservations, inventory, staff menu, admin dashboard, sales, operations, admin menu, restaurant profile, accounts |
| Themes | Operations light **and** dark; customer dark **and** light. Both switchers exercised, preference persisted across navigation |
| Console | **Zero messages** across the pass |
| Horizontal overflow | Measured on every operations page visited: **none** |
| POS end to end | Quantities set → review → validation refused a dine-in with no table (correct) → table set → review → **order #1 created**, Rs. 1,047.51, dine-in, T03. Appears on the kitchen board and the floor plan |
| `scripts/http_smoke.py` | **55 checks, all passed** against the redesigned app |
| Receipt | Both paper widths still render; the design system is forbidden from touching the printed area by a test |

---

## 5. Not done, and why

**No layout has been verified at 390, 768, 1024, 1440 or 1920 px.** The
responsive CSS is written and the breakpoints are asserted, but the
*rendering* at those widths is unverified. Three routes to a different
viewport were tried in this environment and all three failed:

1. `resize_window` reports success and changes nothing — `innerWidth`
   stays at 1280, which is also the screen width, so 1440 and 1920 are out
   of reach in principle.
2. A same-origin iframe at 390 px is refused by **the application's own
   anti-framing header**. The brief forbids bypassing it, and bypassing it
   was not attempted.
3. `window.open` with a size is blocked, with and without a real click as
   the user gesture.

**The procedure to close it** needs only a browser window that can be
dragged narrow — no hardware:

```
DATABASE_URL="sqlite:///<scratch>/ui.db" APP_ENV=development \
  python -m flask --app run.py db upgrade
DATABASE_URL=... python scripts/seed_demo.py
DATABASE_URL=... python -m flask --app run.py run --port 5057 --host 127.0.0.1
```

Then open, at 390 / 768 / 1024 / 1440 / 1920 px, in **both** themes: `/`,
`/menu`, `/cart`, `/checkout`, `/staff/orders`, `/staff/orders/new`,
`/staff/kitchen`, `/staff/tables`, `/admin/reports`,
`/admin/reports/operations`, `/staff/orders/1/receipt?paper=58mm`. At each
one check the console, then check for horizontal scrolling, clipped
labels, collapsed tiles and overlapping controls. Prioritise the POS and
the kitchen board.

**Also not done:** no device, no printer, no wall display — unchanged from
the position recorded in `docs/TECHNICAL_RISKS.md` §6.

---

## 6. Closed on 2026-11-22 — §5 is now history, not status

**§5 above is kept exactly as written on 2026-11-21.** It was accurate that
day. Everything it lists as not done has since been done, except where
stated below. The evidence is
`docs/UI_REDESIGN_FINAL_REPORT.md` Appendix A.

### The viewport problem, solved without weakening anything

§5's three dead ends were real and are unchanged: the window still cannot
be resized, `window.open` with a size is still blocked, and the
application's `frame-ancestors 'none'` / `X-Frame-Options: DENY` were
**not touched**.

The way through was the fourth option, which this repository already had a
script for and had never run: `scripts/responsive_audit.py` snapshots the
application's **own rendered HTML** plus the real `app/static` tree into a
throwaway directory, and a plain static server — not the application, so
it sends no anti-framing header — serves it. A new
`scripts/responsive_harness.html` frames those pages at an exact width.
**An iframe of width W gives the framed document a real W-pixel layout
viewport**, which was confirmed rather than assumed (`innerWidth === 390`,
`(max-width: 575.98px)` matching, `(min-width: 992px)` not).

**Result: 49 pages × 5 widths × 2 themes = 490 combinations, 0 layout
defects.** Screenshots were taken at every required width. The manual
procedure in §5 is no longer the only route, but it still works and is
worth doing once on real hardware.

### What the pass found

Thirteen defects, listed in full in Appendix A §A1. The three that matter
most here, because they say something about the redesign rather than about
one page:

1. **A 121-test regression the previous pass could not have seen**, because
   it was introduced by the edit that followed its last green run.
   `{{ form.csrf_token(id=False) }}` replaced `{{ form.csrf_token }}` in 14
   templates to stop duplicate ids — correct intent. But with
   `WTF_CSRF_ENABLED = False`, which is how the whole suite runs, the
   field does not exist: printing Jinja's `Undefined` gives an empty
   string, **calling it raises**. Every one of those routes returned 500.

2. **Finding 4 of §3 had two more instances nobody looked for.** The
   lesson there was "a surface that is dark in both themes must not take
   theme-following ink". The hero was fixed; the menu-card chips
   (1.74:1, invisible) and the dashboard's "View order" button (1.06:1,
   invisible) had exactly the same shape and were missed. Both are fixed.

3. **The measuring instrument lied twice before it told the truth.**
   Switching `data-bs-theme` animates `color`, so a sweep that samples
   immediately reads a half-finished interpolation — which looks exactly
   like a contrast defect. Two "findings" were withdrawn on that basis
   after screenshots disagreed with the numbers. The harness now freezes
   transitions before measuring. Anyone extending this tooling should
   assume a computed style is wrong until it has settled twice.

### Still not done, and honestly so

* **No screen reader.** NVDA, JAWS and VoiceOver are not available in this
  environment. The markup carries the right names, roles and states — that
  is verified on 98 page/theme combinations. Whether the announcements are
  *useful* is not.
* **Alt-text quality, and text over photography** (150 elements) are
  judgement calls a static check cannot make. They are listed by the probe
  rather than passed silently.
* **No device, no printer, no wall display** — unchanged from
  `docs/TECHNICAL_RISKS.md` §6. The POS was measured at 390 and 768 px and
  screenshotted; it has still never been touched by a finger.
