# Hardware compatibility and validation

**Nothing in this file has been tested on physical hardware yet.** What is
implemented is listed with how it was checked; the checklist at the end is
what must be done with real devices before the pilot.

## What TAVORA needs from each device

| Device | Requirement | How TAVORA supports it |
|---|---|---|
| Server PC | Windows 10/11 64-bit, 8 GB RAM, SSD, wired network, stays on | Windows service, MySQL, nightly backup |
| POS till (Windows, touchscreen) | Chrome or Edge, current version | Touch-sized controls; install as an app from the browser |
| Phones / tablets (Android 9+, iOS 15+) | Chrome / Safari | Responsive layouts checked at 390 px (`scripts/responsive_audit.py`); add to home screen |
| Kitchen display | Any screen with a browser on the LAN (mini-PC, smart TV browser, tablet) | `/staff/kitchen`: large type, refreshes every 30 s, reconnects by itself after a network drop |
| Receipt printer | Thermal, 58 mm or 80 mm, with a Windows printer driver | Printed through the browser's print dialog; the bill is laid out for the printable width of the chosen roll |

## Receipt printing: how it works

TAVORA does not drive printers directly (no ESC/POS). The till's browser
prints the receipt page to the printer's Windows driver. Set the paper width
in **Settings > Restaurant** (58 mm: ~48 mm printable; 80 mm: ~72 mm).

Set up a till once:
1. Install the printer's Windows driver; print a Windows test page.
2. In the driver's preferences, set the paper to the roll size and margins
   to minimum/none.
3. Open any order's **Receipt**, Ctrl+P, choose the printer, set *Margins:
   None*, untick *Headers and footers*, print. Chrome remembers the choice.
4. Optional for speed: start Chrome/Edge with `--kiosk-printing` on that
   till so receipts print without the dialog.

**If printing fails** (paper out, printer off): the order and payment are
already saved; nothing is lost. Fix the printer and reprint from the order's
**Receipt** button at any time.

## Kitchen display recovery

Implemented and verified in real headless Chrome (2026-12-19): with the
server stopped, the kitchen page stays on screen with a *Connection lost,
reconnecting* banner and keeps retrying every 5 s; when the server returns it
reloads itself. Without JavaScript it falls back to a plain 30-second refresh.

## Physical validation checklist (to do at the pilot site)

Record device model, OS/browser version, result and date for each line.

**Receipt printer** (each model used)
- [ ] 80 mm roll: a 15-line order with a long item name and a 6-digit total prints with nothing cut off.
- [ ] 58 mm roll: the same order prints legibly.
- [ ] Nepali text (if used on the menu) prints, not boxes.
- [ ] Paper out mid-print: order still saved; reprint works after refilling.
- [ ] Printer off: browser shows the error; reprint works after power-on.
- [ ] Kiosk printing (if used) prints with one tap.

**POS till (touchscreen)**
- [ ] Sign in, new order, add 5 items, payment, receipt using touch only.
- [ ] Buttons usable with a finger; no hover-only controls.
- [ ] On-screen keyboard does not cover the amount field.

**Phones and tablets** (one Android, one iPhone/iPad if used)
- [ ] Certificate installs; `https://<server>` opens with no warning.
- [ ] Add to home screen opens full screen.
- [ ] Take an order; it appears on the kitchen screen within 30 s.

**Kitchen display**
- [ ] Readable from the cook's normal distance.
- [ ] Unplug the server's network for 1 minute: banner appears; plug back: page recovers by itself.
- [ ] Restart the server PC: display recovers by itself after the service starts.
- [ ] Leave it on for a full service (screen sleep disabled).

**Network** (see `LAN_AND_OFFLINE.md` and `PILOT_CHECKLIST.md`)
- [ ] All of the above with the router's internet cable unplugged.

Known limitation: Windows `curl` (Schannel) rejects the local certificate
because it has no revocation list ("revocation status unknown"); use
`curl --ssl-no-revoke` for command-line checks. Browsers are not affected,
but confirm on each browser during this checklist.
