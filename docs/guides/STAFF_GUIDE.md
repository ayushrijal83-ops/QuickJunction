# Staff guide: POS, kitchen, payments, tables, stock

Open TAVORA on your device (home-screen icon, or `https://<server address>`)
and sign in with your own account. Never share accounts: every payment,
refund and change is recorded under the account that made it.

What you can do depends on your role:

| | Staff | Branch Manager | Admin | Owner |
|---|---|---|---|---|
| Take and update orders, kitchen, tables, reservations | ✓ | ✓ | ✓ | ✓ |
| Record payments and payment corrections | ✓ | ✓ | ✓ | ✓ |
| Apply discounts | up to the staff cap | up to the staff cap | up to the admin maximum | up to the admin maximum |
| Mark menu items available / sold out; record stock movements | ✓ | ✓ | ✓ | ✓ |
| Stock adjustments, see payments and reports, manage tables, AI assistant | | ✓ | ✓ | ✓ |
| **Refunds**, menu and price changes, settings, accounts, audit log | | | ✓ | ✓ |

The server enforces this: a button you cannot use is either hidden or
answers "You do not have access".

## Taking an order (POS)

1. **Orders > New order** (`/staff/orders/new`): choose the table (or
   takeaway), add items, add notes for the kitchen, submit.
2. The order appears on the **kitchen screen** as *New*.
3. Open an order to add or remove items, change quantities, add notes or a
   discount, while it is still open.

Order statuses: **New → Confirmed → Preparing → Ready → Served → Completed**,
or **Cancelled**. An order that has money recorded against it cannot be
cancelled until that money is refunded.

## Kitchen screen

`/staff/kitchen` on the kitchen display. New orders are announced at the top
with how long the oldest has waited. Tap **Confirm**, **Start preparing**,
**Mark ready**. The screen refreshes every 30 seconds by itself; if the Wi-Fi
or server drops it shows *Connection lost, reconnecting* and recovers on its
own when the connection returns.

## Payments

On the order: **Record payment**, choose the method and the amount. Several
payments (split bills, part cash part card) are allowed until the order is
settled. The order shows what is paid and what is still due.

- **Correction** (staff and above): fixes a payment recorded wrongly (wrong
  amount or method). It is a new, linked ledger entry, never an edit; the
  original stays visible.
- **Refund** (Admin and Owner only): on the payment, **Refund**, enter the
  amount (up to what is left on that payment) and a **reason** (required).

Every payment, correction and refund is written to the audit log in the
same transaction; there is no way to record money without it being audited.

## Receipts

On the order, **Receipt** opens the printable bill sized for the till's paper
(58 mm or 80 mm, set in Settings > Restaurant). Print it with the browser's
print dialog (Ctrl+P) to the receipt printer. The bill number is the order
number.

**Legal fields:** which tax/PAN fields a Nepali receipt must show is still an
open decision (D-POS-02). Until it is answered, do not assume the receipt is
a valid tax invoice.

## Tables and reservations

**Tables** shows every table's state (free, occupied, reserved, needs
cleaning); tap to change it. **Reservations** lists bookings; confirm, seat,
complete or cancel them.

## Menu and stock

- **Menu** (staff): mark an item sold out or available again.
- **Inventory**: record stock received, used or wasted. Low-stock items are
  flagged on the dashboard. Adjustments (stock-take corrections) need a
  Manager or above.

## If something goes wrong

- *Connection lost*: check the device's Wi-Fi; live pages reconnect by
  themselves, others need a reload.
- A certificate warning on a device: it was never set up, or the server PC
  was replaced; see `LAN_AND_OFFLINE.md` "Connecting a device".
- Anything else: tell the manager; they can check `TROUBLESHOOTING.md`.
