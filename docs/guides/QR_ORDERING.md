# QR table ordering and the guest's own bill

Guests scan a QR code on their table with an ordinary phone camera, see the
menu, order, and follow their own bill on the phone. No app, no account, no
internet: everything runs on the restaurant's TAVORA server over its Wi-Fi.

## How it fits together

```
printed QR  --->  http://<server>/t/<table token>   (identifies the table only)
                     |  new guest session: random secret in the phone's cookie,
                     v  only its SHA-256 stored (table_sessions)
                  /t/menu  ->  /t/order (review)  ->  POST /t/order
                                                       |
                       orders.checkout(): same prices, stock, tax snapshot,
                       audit row and kitchen queue as every other order
                                                       v
            staff order list ("QR order") + kitchen board (New, "QR" badge)
                                                       |
            staff take payment / refund / discount (payment ledger, unchanged)
                                                       v
                  /t/bill (live, refreshes every 30 s)  ->  /t/bill.pdf (when completed)
```

- **No parallel system.** A QR order is an ordinary dine-in order on the
  scanned table, owned by the guest session instead of an account
  (`orders.table_session_id`; `orders.user_id` is empty). Payments, refunds,
  corrections and discounts are made by staff exactly as before.
- **Code:** `app/services/table_qr.py`, `app/routes/table_order.py` (guest),
  `app/routes/tables.py` (admin), migration `a9c4e2f7b1d3`.

## Admin: table QR codes

Tables board > **Table QR codes** (`/admin/tables/qr`). Needs the
*tables.manage* permission (Owner, Admin, Branch Manager).

| Task | How |
|---|---|
| New table | Gets a QR code automatically when created. Renaming keeps it. |
| Preview / print one | **View & print** (on-screen card, *Print (PDF)*), or **PNG** / **PDF** downloads |
| Print all | **Print all (PDF)**: one A4 card per active table: logo, restaurant name, table, a 12 cm QR code, "Scan to view the menu & order" |
| Tables made before QR existed | Upgrading gives every table a code; **Create missing codes** fills any gap |
| A code was photographed / misused | **New code**: the old printout stops working immediately; reprint that table. Guests already seated are unaffected. |
| Stop orders from one table | **Switch off** (and **Switch on** again). An *out of service* table refuses scans too. |

Every change is in the audit log (*table updated*, with what was done to
the QR code). Tables are never deleted: an out-of-service table keeps all
its orders and bills.

### Printing

Print the PDF at 100% (no "fit to page" shrinking below ~8 cm), black on
white, on matte paper or behind a non-glossy stand. Test-scan every card
with an Android phone and an iPhone before putting it out.

## Guest-ordering settings

On the same page, Owner/Admin only (*settings.pricing.manage*):

| Setting | Default | Effect |
|---|---|---|
| Guests can order by scanning | **off** | Off: every scan shows "this table code isn't working, please ask staff". |
| Guests can see bill amounts | on | Off: the guest sees their orders and status, no money. |
| Guests can download the completed bill (PDF) | on | |
| Guests can share one bill | **off** | On: a guest can show others at the table a link that joins their session (same orders, one bill). |

QR orders arrive on the kitchen board as **New**, like every other order,
for the kitchen to confirm. (Auto-confirming them is decision D-QR-02.)

## Where QR codes point (and what happens if the address changes)

The QR code holds `TAVORA_QR_BASE_URL` + `/t/<token>`. Set it in `.env`
**before printing**, then restart the service:

- `TAVORA_QR_BASE_URL=http://192.168.1.20`: the server's LAN address. Give
  the server a fixed address (DHCP reservation in the router) first.
- Unset: `http://<server pc name>.local`, which survives a change of IP but
  needs phones that resolve `.local` names (iPhones do; Android 12+ mostly
  does; test yours).

If the address or PC name changes, the printed codes point to the old place:
either set the old address back (router reservation) or change the setting
and reprint. Restarting TAVORA or the PC never changes the codes.

Guest pages are served over **plain HTTP** on the restaurant network,
because guests' phones do not have the restaurant's certificate installed
(staff pages stay HTTPS). See decision D-QR-01 and "Security" below.

## The guest's experience

1. Join the restaurant Wi-Fi, scan the table code.
2. *You're ordering from Table 05.* Read the menu in English or Nepali,
   search or browse by category, tap **Add** and **+ / −** (the page keeps its
   place; without JavaScript the same buttons reload it), then **Review
   order**: dishes, quantities, prices, tax and estimated total.
3. Add a note for the kitchen, **Send order to the kitchen**. A double tap
   or a retry after the Wi-Fi drops never creates a second order. If the order
   is refused (a dish just sold out, the table is being cleaned), the cart and
   the note are kept and the page says which dish.
4. **My bill**: every order with its bill number, items, discounts, tax,
   grand total, amount paid, refunds, balance and status (unpaid / partly
   paid / paid). It refreshes every 30 seconds and shows "Connection lost,
   reconnecting" if the Wi-Fi drops.
5. When the restaurant has completed every order, **Download bill (PDF)**:
   drawn from the saved orders and ledger entries (item prices, discount and
   tax as charged, payment references), never from today's menu prices.

The guest's session lasts 8 hours on that phone. Scanning again on the same
phone at the same table keeps it; a different table starts a new one.

**When the visit ends.** When everything the guest ordered is completed *and
paid*, and the table is *Available*, in whichever order those happen. The
guest can still read and download the bill, but cannot order to the table any
more, and their next scan starts a new, empty bill. So **mark tables Available
when the party has left**; it is what separates lunch from dinner. A guest who
scans again after that no longer has the old bill on the phone (staff can
reprint it).

Completing an order does not end the visit: the table goes to *Cleaning* by
itself, but a guest who has already ordered there can still order dessert,
which sets it back to *Occupied*. A guest who has not ordered yet has to wait
until staff set the table to *Available*. A bill that is still unpaid stays
open, with every order on it, until it is paid or the 8 hours are over.

**One bill, several orders.** A guest who orders in rounds has one bill but
several order numbers. Staff see them together under *This guest's bill* on
each order page, with the total still due; each order is paid on its own page.

**Shared bills.** Phones sharing a session share one cart. Edits to different
dishes at the same moment are both kept; a tap on a dish someone else has just
changed is refused and shows the new quantity. *Send* sends only the cart that
phone was showing: if it has changed since, the guest is asked to check it
again. If two people press *Send* together the kitchen gets one order.

### What the PDF does not contain yet

No PAN/VAT number and no "tax invoice" wording: which fields a Nepali bill
must carry is open (D-POS-02 / D-LEGAL-02). Menu names in Nepali script
print as "?" in the PDF (Latin-1 fonts only; a Unicode font can be added
once needed).

## Security and privacy

- The table token only identifies a table; it is 192 random bits, not a
  table number. Scanning grants a **new, empty** session: it never shows an
  existing order or bill. The QR code is not a password to anything.
- Every guest page finds its session from the cookie secret alone; no page
  takes a table, order or session id from the URL or form. A guest cannot
  reach another guest's orders, bill or PDF, another table, or any staff
  page (all tested).
- The secret is stored only as SHA-256. Sessions expire after 8 hours.
- Forms carry a token derived from the session secret (CSRF), and the
  cookie is `HttpOnly`, `SameSite=Lax`, path `/t`.
- Rate limits: 30 scans per 5 minutes per device address; 8 orders per 5
  minutes per session.
- Prices, availability, tax and totals are always computed by the server.
  Guests cannot discount, refund, pay or change anything after ordering.
- Plain HTTP means someone on the same Wi-Fi with capture tools could read a
  guest's order traffic or copy their session cookie. Use a password-
  protected (WPA2/WPA3) guest Wi-Fi. Staff traffic is HTTPS regardless.

## No internet

QR codes are drawn and resolved on the server (segno; PDFs with fpdf2). No
external QR service, CDN or cloud call is involved. With the internet down,
scanning, ordering, the kitchen, payments, bills and PDFs all work; HQ and
Gemini outages are irrelevant to them (tested with every non-local
connection failing).

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| "This table code isn't working" | Guest ordering is off, the code was regenerated or switched off, or the table is out of service. Check the Table QR codes page. |
| Phone can't open the page | Phone not on the restaurant Wi-Fi; `TAVORA_QR_BASE_URL` wrong; `.local` name not resolved (set the IP instead); firewall rule for port 80 missing. |
| "Scan the QR code on your table" | Session expired (8 h), cookies blocked, or a different phone. Scan again. |
| Order refused: table not taking orders | Table is reserved, being cleaned or out of service, or its code is switched off. Staff seat the guest or take the order. |
| PDF button missing | Bill not completed yet, or PDFs switched off. |

## Database notes (migration a9c4e2f7b1d3)

Adds `table_sessions`; `restaurant_tables.qr_token/qr_active/qr_updated_at`
(existing tables get tokens during the upgrade); `orders.table_session_id`
and `orders.client_token`; makes `orders.user_id` nullable with
`ck_orders_owner` (account or guest session); four settings on
`restaurant_profile`. Purely additive. Downgrade refuses while any guest
order exists. On SQLite the rebuild runs with foreign keys off, so no
`order_items` row is lost, and as one transaction, so a crash half-way
(tested at the drop and at the rename, both directions) rolls everything back
and a retry completes. MySQL alters the tables in place.

## Verified, and not yet verified

Automated: `tests/test_qr_ordering.py`, a shared-cart and table-turnover race
test on real MySQL in `tests/test_mysql_concurrency.py`, 8 tests in
`tests/test_qr_ordering_migration.py`, 2 more in `tests/test_lan_access.py`
(the HTTP listener routing guest pages, and a guest scanning through the real
listener on this PC's LAN address). **Not yet verified on real phones:**
scanning printed cards with Android and iPhone cameras on a restaurant
router, `.local` resolution on the restaurant's phones, print legibility of
the cards. Add those to the pilot checklist.
