# Real-hardware verification procedure

**Status of every item below: NOT PERFORMED.** This document is a procedure,
not evidence. Nothing here has been run on a physical device, printer or
network. The receipt has been rendered to HTML/page geometry at 58 mm and
80 mm and the POS has been measured in a desktop browser at 390 and 768 px;
none of that is a claim about hardware. Fill in the "Result" column during
the pilot-day session and keep the completed copy as the evidence.

Related: `docs/DEPLOYMENT_AND_PILOT.md` (host and service setup),
`docs/BACKUP_AND_RECOVERY_RUNBOOK.md` (recovery),
`docs/DECISIONS_PENDING.md` D-POS-02 (receipt contents).

> **Do not print a customer-facing receipt for real trade until D-POS-02
> part 3 (statutory receipt fields) is answered.** Test prints use demo
> orders only and must be marked "TEST" by hand and discarded.

Record for every row: **Pass / Fail / N/A**, who ran it, the date, and for a
failure the exact symptom (a photo of a misprinted receipt is evidence).

## 0. Equipment actually present

| Item | Make / model | Firmware / OS / browser | Present? |
| --- | --- | --- | --- |
| 58 mm thermal printer | | | |
| 80 mm thermal printer | | | |
| Cashier computer | | | |
| Staff phone(s) / tablet(s) | | | |
| Kitchen display / screen | | | |
| Router / switch / access point | | | |
| Server machine | | | |
| UPS (if any) | | | |

Anything marked "not present" leaves its sections below **pending**, not
passed.

## 1. Receipt printers (run once per printer and per width)

Set the width at `/admin/settings/restaurant` to match the installed roll.
`?paper=58mm` / `?paper=80mm` on the receipt URL previews without saving.

| # | Check | Result |
| --- | --- | --- |
| 1.1 | Print a demo order's receipt from the cashier browser. Paper width setting matches the roll loaded. | |
| 1.2 | **Nothing clipped on the right edge.** The amount column (every money value) is fully visible, including the largest total the demo data can produce. | |
| 1.3 | Longest item name and a Nepali (Devanagari) item name wrap or truncate legibly; no characters replaced by boxes or `?`. | |
| 1.4 | Bill number printed equals the order id shown on the order page. | |
| 1.5 | Reprint the same order: identical bill number, nothing new written (check the audit page shows no new order event). | |
| 1.6 | Paper cuts / feeds cleanly; no blank metre of paper after the footer. | |
| 1.7 | A receipt with a discount, a partial payment and a refund shows every ledger line the on-screen order shows. | |
| 1.8 | Print on the other width (58 vs 80) with the matching setting: same information on both, nothing dropped. | |
| 1.9 | Browser print dialog: margins "None"/"Default" as documented for this printer; record the settings that worked. | |
| 1.10 | Printer is switched off or out of paper mid-print: the order and payment are unaffected (printing is a view, never a write). | |

Record the exact browser print settings and printer driver that worked; they
are installation facts that no repository file can hold.

## 2. Cashier computer and staff devices

| # | Check | Result |
| --- | --- | --- |
| 2.1 | Log in as Staff on the cashier computer; create a dine-in order with a table, review, create. | |
| 2.2 | Dine-in with **no table**: the refusal appears, the quantities remain **and the "Create order" button is still shown** (fixed behaviour); choose a table and submit without pressing Review again. | |
| 2.3 | On a phone, with a finger (not a mouse): every tap target on the POS is hittable; the on-screen keyboard does not hide the submit button. | |
| 2.4 | Double-tap "Create order": exactly **one** order exists afterwards (check the order list). Known issue #4 says checkout has no idempotency key; this row measures how it behaves in practice. Record the result, do not assume it. | |
| 2.5 | Two devices open the same table at once: one succeeds, the other is refused with the table-not-free message. | |
| 2.6 | A cashier logs out on one device: note whether other sessions of the same account are also ended (known issue #26a - expected: yes). | |

## 3. Kitchen display

| # | Check | Result |
| --- | --- | --- |
| 3.1 | Open `/staff/kitchen` on the kitchen screen at its real distance. A new order is readable **from two metres** (item names, quantities, table). | |
| 3.2 | New-order alert is noticed in a noisy, bright kitchen (record the alert form in use; D-KIT-02 is unconfirmed). | |
| 3.3 | Screen does not sleep or dim; record the OS/browser setting that prevents it. | |
| 3.4 | Status change from the kitchen board appears on the cashier's order page. | |
| 3.5 | Light and dark themes both readable under kitchen lighting. | |

## 4. Network and local server

The restaurant's core operations must work with the **internet disconnected**
(AI is the only internet-dependent feature, and it is optional).

| # | Check | Result |
| --- | --- | --- |
| 4.1 | From each device, load the app by the server's LAN address. Record the address and whether it is static / DHCP-reserved. | |
| 4.2 | `GET /health` returns OK; `GET /readyz` reports database ready. | |
| 4.3 | **Unplug the router's WAN cable.** Take, pay, refund and print an order on the LAN. Everything core works. AI features degrade to "unavailable", nothing else breaks. | |
| 4.4 | Wi-Fi roaming: a phone walks from the counter to the kitchen and back; the session survives or fails cleanly to a login page. | |
| 4.5 | Measure real round-trip on the weakest Wi-Fi spot (page load time for the POS). | |
| 4.6 | Clock: server and devices agree on time zone (receipt and audit timestamps are correct for Nepal). | |
| 4.7 | HTTPS vs LAN HTTP: record how the pilot is actually served and what that means for secure cookies (see `docs/DEPLOYMENT_AND_PILOT.md`). | |

## 5. Power interruption and recovery

Run on a **disposable/demo database**, never during real trade.

| # | Check | Result |
| --- | --- | --- |
| 5.1 | With a demo order mid-creation, cut server power (or hard-stop the service). On restart: the service returns without manual repair, and no half-created order exists. | |
| 5.2 | Cut power to the router only: devices reconnect and resume; an order submitted during the outage either completed or was refused cleanly (no silent loss). | |
| 5.3 | After 5.1, run `python scripts/audit_payment_ledger.py` - exit code 0. | |
| 5.4 | After 5.1, run the O-series checks from the recovery runbook section 4.2 (data, not just row counts). | |
| 5.5 | Restore the last backup into a scratch database following `docs/BACKUP_AND_RECOVERY_RUNBOOK.md` section 4.1 and time it; this is the first real RTO data point. | |
| 5.6 | UPS (if any): record how long the server stays up and whether it shuts down cleanly. | |

## 6. Exit criteria

The hardware gate is closed only when sections 1-5 have a Pass for every
device actually going into the restaurant, recorded with date and operator.
A Fail or an unrun row keeps that device **pending**; say so in
`docs/RMS_FINAL_REMAINING_WORK.md` rather than rounding it up.
