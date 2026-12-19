# Production deployment and first-pilot checklist

Tick each line on the day, with initials. A line that cannot be ticked is a
reason to delay, not to improvise.

## 0. Decisions that must be answered first

- [ ] **D-LEGAL-01** IRD enlistment of billing software — answered by an accountant/IRD.
- [ ] **D-LEGAL-02 / D-POS-02** required receipt fields — answered and added to the receipt.
- [ ] D-LEGAL-03 retention and D-LEGAL-04 numbering — answered.
- [ ] D-FIN-04 who may record payment corrections — confirmed or changed.
(`docs/DECISIONS_PENDING.md`)

## 1. Installer acceptance (once, on a spare PC or fresh VM, before any restaurant)

- [ ] `TAVORA-Setup.exe` built from a committed tree (no "uncommitted changes" warning).
- [ ] Install on a clean Windows 11 with no MySQL: MySQL installed, root password set, database created.
- [ ] Install on a PC with an existing MySQL 8: existing databases untouched.
- [ ] Service *TAVORA* is Automatic (Delayed), running as *Local Service*; reboot: it starts by itself.
- [ ] Kill `python.exe` in Task Manager: the service restarts it within ~10 s.
- [ ] `TavoraService.exe stop` stops it within 20 s; `logs\app.log` ends with "TAVORA stopped".
- [ ] First-run wizard: owner signs in; restaurant name and paper width shown in Settings.
- [ ] `.env` is not readable by a standard (non-admin) Windows user.
- [ ] Firewall rule exists; a phone on the same Wi-Fi reaches `http://<server>/`.
- [ ] Scheduled task *TAVORA Backup* exists; run it by hand: dashboard has no backup banner.
- [ ] Upgrade: run the same installer again: data kept, a pre-upgrade backup appears, service back up.
- [ ] Uninstall: program, service, firewall rule, task gone; database, `.env`, backups still present.
- [ ] Reinstall: picks up the existing data.

## 2. On site: server

- [ ] Server PC on a UPS; Windows sleep/hibernate off; automatic restarts for updates outside trading hours.
- [ ] Fixed LAN address (DHCP reservation) recorded: ________
- [ ] Installed with `TAVORA-Setup.exe`; installer's printed addresses recorded.
- [ ] MySQL root password stored by the owner (not on the PC).
- [ ] Backup key copied to two USB sticks kept off-site.
- [ ] `QJ_BACKUP_OFFSITE_DIR` set to a USB drive / NAS; first backup copied there.
- [ ] **Restore drill:** latest backup restored into `quick_junction_restore_test`; row counts match; test DB dropped.
- [ ] HQ linked (optional): branch shows Online and backup OK on the HQ dashboard.
- [ ] Windows: BitLocker on (protects `.env`, keys and backups if the PC is stolen); a separate Windows account for daily use if anyone uses the PC.

## 3. Accounts and data

- [ ] Owner can sign in; at least one other Admin exists (recovery).
- [ ] Each staff member has their own account; no shared logins.
- [ ] Menu, prices, tax rate, staff discount cap, tables entered and checked by the owner.
- [ ] Test order taken, paid, receipt printed, then refunded by an Admin; reports show it.
- [ ] No demo accounts (`customer`/`staff`/`admin` with `demo-password-1`) exist.

## 4. Devices

- [ ] Every till, phone, tablet and kitchen screen: CA installed, home-screen icon, signed in.
- [ ] `HARDWARE.md` physical checklist completed and recorded.

## 4b. QR table ordering (if the owner switches it on)

- [ ] `TAVORA_QR_BASE_URL` set to the server's fixed address (or `.local` name tested on the restaurant's phones) before printing.
- [ ] Every table card printed from **Print all (PDF)**; each scanned with one Android and one iPhone camera on the guest Wi-Fi.
- [ ] Guest Wi-Fi is password-protected (D-QR-01).
- [ ] A test guest orders, the kitchen sees *New* with the QR badge, staff take payment, the guest's bill shows Paid, the PDF downloads.
- [ ] Two phones at one table: each sees only its own bill.
- [ ] Regenerate one table's code: the old card says "isn't working".

## 5. Network and outage drill (do it before opening, with staff watching)

- [ ] Normal: order from a phone appears on the kitchen screen; payment on a till; receipt prints.
- [ ] Unplug the router's **internet** cable: repeat the line above. Everything works.
- [ ] Plug it back: still works; HQ shows the branch online again within 2 minutes.
- [ ] Stop HQ / revoke nothing, just block it: restaurant unaffected; AI says unavailable.
- [ ] Restart the server PC: within ~2 minutes devices work again; kitchen screen recovered by itself.
- [ ] Switch a phone's Wi-Fi off for a minute and on: it reconnects.

## 6. First week

- [ ] Daily: dashboard has no backup banner; HQ shows backup OK.
- [ ] Daily: end-of-day sales report checked against cash and card totals.
- [ ] Day 3: restore drill again from the off-site copy.
- [ ] Collect every problem staff hit; file them before changing anything.
