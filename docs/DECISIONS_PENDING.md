# Decisions awaiting the product owner

**Prepared 2026-11-20.** Every unresolved decision from §J of
`docs/MASTER_REQUIREMENTS_AND_DELIVERY_REGISTER.md` that holds up approved
scope, with the exact question, the choices, a recommendation and what each
choice costs architecturally.

**Nothing here has been chosen on your behalf.** Where something was built
under an assumption because a decision was missing, that is stated and the
assumption is named — those entries need *confirming*, which is cheaper than
deciding from scratch.

## Update, 2026-12-19 — pilot-completion mission

No decision was answered on the owner's behalf. What changed:

- **D-AI-04:** the default model `gemini-2.0-flash` was **shut down by Google
  on 2026-06-01**, so the assistant could not have worked. The default is
  now `gemini-3.6-flash` (stable on 2026-12-19, Google's named replacement);
  still a default, not a decision. HQ's `.env.example` names it too.
- **D-CFG-04:** the mission brief asked for a guided first-run setup. Built
  as a **server-console wizard** (`flask first-run`, started by the
  installer), not a web page, so Admin/Owner creation stays CLI-only as
  designed. Confirm or ask for a web wizard.
- **New: Group 4 — legal and operations** (below): D-LEGAL-01..04,
  D-OPS-01..02 and, with QR table ordering, D-QR-01..04. **D-LEGAL-01 may be a second pilot blocker.**

## How to use this

The decisions divide into three groups by what they actually hold up, which
is not the same as how interesting they are:

| Group | Count | What happens if you do nothing |
| --- | --- | --- |
| **1 — Blocks the pilot** | 1 | A restaurant could trade on a receipt that is missing a legally required field. |
| **2 — Confirms what is already built** | 6 | Working code stays formally unapproved; a later change becomes a rewrite rather than a tweak. |
| **3 — New scope, nothing is blocked** | 20 | Those features stay absent. The application works without them. **D-INV-02** is the exception to "nothing is blocked": leaving it unanswered risks a failed SQLite→MySQL upgrade rather than a missing feature. |
| **4 — Legal and operations (added 2026-12-19)** | 10 | **D-LEGAL-01** may block the pilot: if IRD enlistment is required, TAVORA's bill cannot be used as a tax invoice until it is. The others shape receipts, retention and the installer. |

Group 1 is the only one with a deadline. **Groups 2 and 3 do not block a
pilot** — the application is complete and self-consistent without them.

**Update, 2026-11-20.** D-POS-02 was partly answered: the bill number and
the printer paper width are decided and implemented. Its third part — which
tax identification or other legally required fields a Nepali receipt must
carry — is deliberately left unresolved by the owner and **still blocks the
pilot**. Group 1 therefore still has one entry.

**Update, 2026-11-22 — a counting and structure correction. No decision
was answered, added, removed, reworded or moved between groups.**

Two defects in this register's own bookkeeping, found while compiling
`docs/RMS_FINAL_REMAINING_WORK.md`, and fixed:

1. **The `# Group 2` heading did not exist.** Its six decisions sat
   between the Group 1 and Group 3 headings with nothing separating them,
   so a reader scanning the headings saw **seven** decisions under
   "Blocks the pilot". Only **D-POS-02** has ever blocked it. The heading
   is now present; nothing under it changed.
2. **The Group 3 count in the table above said 14; the document contains
   20.** Counted mechanically (`grep -c "^## D-"` within each group): 1 +
   6 + 20 = **27 decision sections**, which is what the summary table at
   the foot has always listed. The figure of 21 came from 1 + 6 + 14 and
   was propagated into `docs/STATUS.md` and
   `docs/RMS_FINAL_COMPLETION_REPORT.md`; both are corrected to 27 with a
   pointer here.

The 14 appears to predate the seven `D-ORG-*` and `D-CFG-*` entries.
**No entry was deleted to make the arithmetic work** — the count was
wrong, not the content. Every decision keeps its identifier, its group
and its recommendation.

**What this does not change:** Group 1 still holds exactly one decision,
and it is still **D-POS-02's statutory receipt fields**.

**Update, 2026-11-21.** No decision was answered or added, and the counts
are unchanged. Two became cheaper to answer: **D-NFR-01** now has figures
from the **production engine** as well as SQLite (DC16 — the two agree to
within about 1 %), so what is missing is only the target; and the browser
pass (DC15) means the pages the UX decisions describe have now been seen
rendered rather than only read as templates.

---

# Group 1 — Blocks the pilot
## D-POS-02 — Receipt contents, numbering and printing

**Answered in part by the owner on 2026-11-20.** Two of the three questions
are decided and built; the third is deliberately still open, and it is the
one that blocks the pilot.

### Decided and implemented

**1. Invoice numbering — the order id is the bill number.** No separate
invoice sequence, and no gapless numbering at this stage. The receipt prints
`Bill / order #<order id>`, so the number on the paper is the number in the
database and the two cannot drift. Nothing allocates a number, so a reprint
still writes nothing and still prints the same number.

*Consequence, recorded rather than argued:* if a gapless statutory series
turns out to be required, retrofitting it after real bills have been printed
means deciding retrospectively what number those bills carried. That cost
was explained before the decision and the decision stands.

**2. Printer paper width — both 58 mm and 80 mm are supported.** The width
is a property of the till's hardware, so it is stored per installation on
the restaurant profile (`restaurant_profile.receipt_paper_width`, migration
`c3a9e5d17f64`, default `80mm` — exactly the layout the bill already had, so
no existing installation changes). An administrator sets it at
`/admin/settings/restaurant`; `?paper=58mm` / `?paper=80mm` on the receipt
previews the other roll without saving anything.

Both layouts print **the same information** — no figure, line, note or
ledger entry is dropped to make the narrow roll fit — and the page box is
sized to the roll's *printable* width rather than the paper width, because a
thermal head cannot reach the edge of the roll and the right-hand column is
every money value on the bill. Asserted in
`tests/test_receipt_paper_width.py` (47 tests) and
`tests/test_receipt_paper_width_migration.py` (12).

### Still unresolved — this is what blocks the pilot

**3. Tax identification and other legally required receipt fields.** The
owner has **not** established which statutory fields apply. Accordingly:

* **no claim is made that the current receipt is legally compliant**, and
  the receipt template says so in its own comment;
* nothing was invented — PAN, VAT and every other identifier are treated as
  *unknown*, not as *not required*;
* no profile field was added for a tax identifier, because adding one would
  imply a decision nobody has made.

**What this needs:** confirmation from an appropriate Nepal tax authority or
a qualified accountant, **before the first real restaurant pilot**. That is
not something this project can determine by inspection, and a bill already
handed to a customer cannot be corrected afterwards.

**Why D-POS-02 stays open.** The decision is recorded as *partially*
answered: numbering and paper width are closed, the statutory fields are
not. **D-POS-02 remains the pilot blocker** and must not be marked complete
until part 3 is verified. If the answer is "a prescribed field list", the
work is a migration adding profile fields plus template changes — cheap. If
it is "a gapless series", see the consequence noted above.
"yes" costs nothing. A "no" is a change whose size is given.

---

# Group 2 — Confirms what is already built; nothing is blocked

**This heading was missing until 2026-11-22.** The six decisions below
have always been Group 2 in this document's own prose, its summary table
and `docs/RMS_FINAL_REMAINING_WORK.md` — but with no heading to separate
them they sat visually *inside* Group 1, which made the register read as
though **seven** decisions block the pilot. Only D-POS-02 ever did.

Nothing below changed status, position or wording; a heading was added.

## D-POS-03 — Open-order editing rules

**Question.** Which statuses allow editing, how the kitchen sees changes,
how re-pricing interacts with discounts and payments already taken, and
what happens to stock?

**Built as:** PENDING/CONFIRMED/PREPARING only; refused once
`amount_settled > 0` ("refund first") or a discount exists ("remove the
discount first"); re-priced from the order's **own snapshotted tax rate**,
never today's; the last line cannot be removed (emptying an order is a
cancellation, which has its own reason and audit); stock untouched because
INV-004 deducts once at completion from whatever lines exist then; the
kitchen ticket flagged "Items changed".

**Choices.** Confirm; or allow editing a part-paid order; or allow editing
a discounted order; or allow editing at READY.

**Recommendation. Confirm.** The two refusals exist because editing a bill
somebody has already part-paid against, or that was discounted against a
different subtotal, changes a figure a human already agreed to.

**Consequences.** Allowing either would mean deciding what happens to the
existing payment or discount — re-authorise? partially void? — which is
real finance design, not a flag.

## D-AI-01 — What restaurant data may be sent to Gemini

**Question.** Aggregates only, or may any customer data leave the premises?

**Built as:** aggregates only — period totals, per-dish quantities, table
turnover counts, stock quantities. **No personal data of any kind**: no
name, username, email, phone, order history or reservation, and no
identifier that could be used to look a person up. Nothing is sent in the
background; a context is built only when an Owner or Admin asks. The page
carries a plain-language "What is sent to Google" disclosure, and a test
asserts no seeded account's email appears in the real outbound body.

**Choices.** Confirm aggregates-only; narrow it further (name specific
figures to withhold); or permit some customer data.

**Recommendation. Confirm.** Widening this is the hardest thing on this
list to reverse: once personal data has been sent to a third party, it has
been sent.

**Consequences.** Narrowing is easy — `build_context()` is the single place
it is enforced. Widening needs a lawful basis, a privacy notice customers
actually see, and a retention position from Google, none of which exist.

## D-AI-02 — How the Gemini key is stored

**Question.** Environment variable or admin UI, and protection at rest?

**Built as:** `GEMINI_API_KEY` from the **environment only** — never the
database, never editable in the admin UI, so it cannot be read back out of
a page, an export or a backup. Sent in a header, never a URL. Redacted from
every error message and log line.

**Choices.** Confirm environment-only; or add an admin UI field (encrypted
at rest).

**Recommendation. Confirm environment-only.** A key an administrator can
paste into a web form is a key that reaches a database, a backup and
whoever can read either.

**Consequences.** An admin UI needs an encryption key to protect it — which
is itself a secret that has to live in the environment, so the problem
moves rather than disappears.

## D-AI-04 — Which Gemini model, and local usage limits

**Question.** Which model, and what per-installation limits?

**Built as:** `gemini-3.6-flash` by default since 2026-12-19 (`gemini-2.0-flash` was shut down 2026-06-01), overridable by
`GEMINI_MODEL`; a **hard** monthly request allowance that pauses the
assistant at 100%; `AI_MONTHLY_REQUEST_ALLOWANCE` defaults to **zero**, so
an installation that has not been given a budget cannot spend.

**Choices.** Confirm; name a different model; change the allowance default
or make it a time-based rather than request-based limit.

**Recommendation. Confirm, and set the allowance per installation.** The
zero default is deliberate: an unset budget on a metered service should
mean "nothing", not "unlimited".

**Consequences.** Model choice is one config value. Changing the *shape* of
the limit (tokens or money rather than requests) would mean a cost model,
which is D-AI-03.

## D-KIT-02 — Form of the kitchen new-order alert

**Question.** Visual only, or audible, or hardware?

**Built as:** a server-rendered banner with the count and the oldest wait,
plus the count in the page title so it is visible when the board is not the
foreground window. A brief flash when the count *rises* between refreshes.
**No sound and no hardware assumption** — a silent failed `audio.play()`
would be a worse promise than none.

**Choices.** Confirm visual-only; add a sound; add hardware (a bell, a
light, a printer).

**Recommendation. Decide this at the pilot, on the actual kitchen.** Whether
a sound carries over extraction fans is not answerable from here.

**Consequences.** A sound is small: an audio asset, a volume control, and a
decision about what happens when the browser blocks autoplay (it will,
until someone interacts with the page). Hardware is a different project.

## D-FIN-04 — Who may record corrections and adjustments

**Question.** Who, with what reasons and what limits?

**Built as:** `payments.record` (so Staff upward); a **mandatory reason**;
bounded three ways against live rows — a payment's effective amount never
goes below zero, and the order's settled total stays between zero and the
order total.

**Choices.** Confirm; restrict corrections to Admin/Owner; add a value
threshold above which a correction needs a second person.

**Recommendation. Restrict corrections to `refunds.create`** (Admin and
Owner, not Staff). A correction silently changes what a payment is treated
as having been, which is closer to a refund than to taking cash. This is
the one group-2 entry where I would **not** confirm as built.

**Consequences.** A one-line permission change plus test updates. A
value-threshold rule would need an approval workflow, which does not exist
anywhere in the application yet.

---

# Group 3 — New scope; nothing is currently blocked

## D-NFR-01 — Capacity targets

**Question.** Beyond ≥ 1,000 registered customers: concurrent customers,
concurrent orders, throughput, response-time targets, resource limits, and
the reference hardware.

**Why it matters.** This is **the decision that blocks any
production-readiness claim.** NFR-001 has been measured at 1,000 customers
and 10,000 orders — since DC16 **on MySQL 8.0.46 as well as SQLite**, with
the two engines agreeing to within about 1 % — but with no targets there is
nothing to compare the figures against, so the requirement cannot be marked
met. **The measurement is no longer what is missing; the target is.**

**Choices.** (a) Define full SLOs. (b) Define a minimum viable set — one
response-time target for the staff queue and the kitchen board, plus the
reference hardware. (c) Declare the registered-customer figure sufficient
and record explicitly that no concurrency target exists.

**Recommendation. Option (b).** For a single restaurant, the numbers that
matter are "a cook's board updates within N seconds" and "a till responds
within N ms on the hardware we bought". Full SLOs are an enterprise
artefact this does not need.

**Consequences.** Option (c) is honest but means never claiming
production-readiness on capacity. Option (b) makes the existing probe
(`scripts/capacity_probe.py`) a pass/fail gate immediately — and since
DC16 that probe runs against MySQL, so the gate would apply to the engine
the restaurant actually runs on rather than to a stand-in.

## D-INV-01 — Ingredient costs and stock valuation

**Question.** Are ingredient costs and stock valuation in scope, and by
which costing method?

**Choices.** Out of scope (quantities only, as now); or in scope with a
costing method — latest purchase price, weighted average, or FIFO.

**Recommendation. Weighted average, if in scope at all.** It needs only a
cost on each purchase movement, which the schema can carry, and it does not
require lot tracking.

**Consequences.** FIFO needs per-lot tracking of stock — a materially
bigger schema and a different deduction algorithm. Latest-price is cheapest
but values old stock at today's price, which misstates a kitchen that buys
in bulk. Until this is decided the inventory report shows **quantities
only**, and a test asserts no currency appears in it so it cannot be
half-built.

## D-INV-02 — Is "Rice" the same ingredient as "rice"?

**Raised 2026-11-21 by the first MySQL verification run (known issue #51).**
Not a defect: a question the schema currently answers differently depending
on which engine it is running on.

**The question.** `ingredients.name` is declared `unique=True`. SQLite
compares strings byte by byte, so `'Rice'` and `'rice'` are two different
ingredients there. MySQL's default collation (`utf8mb4_0900_ai_ci`, and
`utf8mb4_unicode_ci` in production) is case- and accent-insensitive, so on
the production engine they are **the same name** and the second insert is
rejected.

**Why it matters beyond tidiness.** A development or pilot installation
running on SQLite can accumulate both `'Rice'` and `'rice'` (or `'Tomato'`
and `'tomato'`). That database **cannot then be migrated to MySQL**: the
unique index rejects it, part-way through an upgrade. Nothing warns about
this today.

**Choices.**

1. **Case-insensitive, deliberately** — one ingredient called "rice",
   however it is typed. Normalise on write (store a folded form, or compare
   folded) so both engines agree. Matches what a kitchen means by a name,
   and is almost certainly what the owner expects.
2. **Case-sensitive, deliberately** — `'Rice'` and `'rice'` are distinct.
   Requires a binary collation on the column in MySQL to make the
   production engine behave like SQLite.
3. **Leave it** — accept that the two engines disagree, and accept that
   some SQLite databases cannot be migrated.

**Recommendation: option 1.** Two ingredients differing only in capital
letters is a data-entry mistake, not a distinction a restaurant wants to
keep, and it is the behaviour MySQL already has. Usernames were settled the
same way and have their own collation test
(`tests/test_mysql_username_collation.py`); ingredient names never were.

**Consequences.** Option 1 is a normalisation plus a migration that must
first detect existing case-duplicates and ask what to do with them — which
is cheap now and gets more expensive once a restaurant has typed in a real
ingredient list. Option 2 is a collation change on one column. Option 3
costs nothing today and risks a failed upgrade later. Affected: one column,
`app/services/inventory.py`'s name handling, and the inventory tests.

---

## D-FIN-02 — Visit/table bills and split bills

**Question.** Do bills exist per visit or per table, and can they be split?

**Status.** Explicitly **not approved**; the approved design is per-order
(D-FIN-01).

**Recommendation. Leave out.** If the restaurant asks during the pilot,
treat it as a new milestone, not a change.

**Consequences.** Large. A visit or tab is a new aggregate above the order,
and every financial projection, receipt and report currently keys on one
order. Splitting also needs a rule for how a split bill's payments
reconcile against the ledger, which is the most sensitive code here.

## D-FIN-03 / CUST-016 — Customer-initiated payment

**Question.** May customers pay through the application?

**Recommendation. No, for this release.** It needs a payment gateway, which
is listed as not existing, plus PCI considerations.

**Consequences.** Everything else is ready for it: the ledger already
accepts partial payments from any authorised writer.

## D-FIN-05 / FIN-007 — Customer-level outstanding balance

**Question.** Does a customer-level balance or credit exist?

**Recommendation. Not for this release**, and if ever, **derived** from
per-order ledger state and never stored independently.

**Consequences.** A stored customer balance is a second source of truth
about money, which is exactly what the payment ledger was built to avoid.
Also largely moot until D-POS-01 attaches customers to POS orders.

## D-POS-01 / POS-007 — Customer lookup at the POS

**Question.** Should staff-entered orders be attributable to a registered
customer, and how is the customer found?

**Recommendation. Defer**, unless the restaurant wants per-customer history
for walk-in trade.

**Consequences.** Lookup by name or phone at the till is a privacy surface:
it lets any staff member search the customer list. It would want to be
narrow (exact phone match, not a browsable list) and audited.

## D-CUST-01 / CUST-002 — Self-service password reset

**Question.** Through what channel, given no email or SMS exists and the
core must work offline?

**Recommendation. Leave as administrator-initiated** (which works today
through one-time codes), unless you are willing to add an email dependency.

**Consequences.** Any self-service channel means an outbound dependency,
which contradicts "core operations never depend on the internet". A reset
channel is also an account-takeover surface and needs rate limiting —
Redis, which is not deployed.

## D-CUST-02 / CUST-006, UX-009 — Nepali interface and per-account language

**Question.** Must the interface itself be translated, and is language a
per-account preference?

**Recommendation. Answer the translation half first.** Menu content is
already translatable and a session switcher works; the open question is the
chrome.

**Consequences.** These are separable but shouldn't be decided
independently: a stored preference that changes menu text while leaving
every button in English is a worse experience than the current session
switcher, so "per-account preference" only makes sense alongside "translate
the chrome". Translating the chrome means extracting every string in ~70
templates and finding a translator.

## D-KIT-01 / KITCHEN-006 — Item-level preparation status

**Question.** Order-level or item-level preparation status?

**Recommendation. Keep order-level** unless the kitchen has separate
stations that genuinely finish items independently.

**Consequences.** Item-level changes the data model and the board, and
raises "when is the *order* ready?" — all items, or the last station? It
also interacts with POS-005: an item added after some items are already
prepared needs a defined state.

## D-UX-01 / CUST-018, ADMIN-016 — Notification channels

**Question.** In-app only or external, given the core must work offline?

**Recommendation. In-app only**, and treat the existing 30-second refresh
as the delivery mechanism.

**Consequences.** External notifications need a provider and therefore
internet, contradicting the offline constraint. In-app notifications need a
read/unread store — modest, but it is a new table.

## D-AI-03 / AI-008 — AI cost estimates in USD and NPR

**Question.** Where do the model price table and the USD→NPR rate come
from, and how are they updated on an installation that may be offline?

### Reconciliation note — a mismatch in the request, not the documents

A review was requested of "the existing approved AI cost-tracking decision
for USD/NPR estimates". **There is no such approved decision.** Every
authoritative source agrees, and they do not contradict one another:

| Source | Says |
| --- | --- |
| MRDR AI-008 | `NOT DECIDED`, blocked on D-AI-03 |
| MRDR §J, D-AI-03 | open; product-owner decision required |
| `docs/DEVELOPMENT_MEGA_PROMPT.md` (two rows) | `NOT DECIDED` |
| `docs/PROJECT_COMPLETION_EXECUTION.md` | deliberately not built |

What **is** approved is in the register's §D.8: *"metering in scope"*. That
is **AI-007 — usage metering — which is delivered**: every request is
recorded locally with provider, model, token counts, outcome and actor, and
the token counts come from the provider's own response and are **never
estimated**. The likely source of the mismatch is that metering (approved,
built) and cost in money (undecided, not built) are easy to conflate.

So there is nothing to reconcile *between* documents. The gap is between
the premise and the register, and I have not resolved it by inventing an
approval.

**Choices.** (a) Leave out — show tokens, never money. (b) A manually
maintained price table and rate in configuration, with the page stating
when it was last updated and that figures are estimates. (c) Fetch rates
from an external service.

**Recommendation. Option (b), if cost visibility is wanted at all.** It
suits an installation that may be offline and keeps the figures honestly
labelled as estimates.

**Consequences.** Option (c) adds a second external dependency for a
cosmetic figure. Option (b)'s real risk is a stale rate presented as fact,
which is why the page would have to show the rate's date. Today a test
asserts **no currency appears** in the AI usage panel, so this cannot be
half-implemented by accident.

## D-ORG-01 / ORG-005 — Branch id on operational tables

**Question.** Do operational tables gain a branch id in this campaign,
given one branch per installation today?

**Recommendation. No**, while branch-to-HQ synchronisation is deferred.

**Consequences.** Adding it later is a migration over orders, payments,
inventory and reservations plus every query — real work, but *mechanical*.
Adding it now costs that work immediately for a column nothing reads, and
the correct shape depends on D-ORG-02, which is itself open. Deciding this
*before* D-ORG-02 risks choosing twice.

## D-ORG-02 / ORG-006 — Shared customer identity (technical parts)

**The product direction is approved.** Open: the schema boundary between
organization-owned and branch-local customer data; the organization-scoped
customer identifier and its relation to the O1 `public_id`/`hq_id` pattern;
which synchronisation assumptions the local foundation may make; how branch
visibility is enforced.

**Recommendation. Defer until a second branch is actually planned**, and
when it is decided, make the identifier an opaque organization-scoped
`public_id` following the O1 pattern.

**Consequences.** This is the hardest thing in the application to migrate
afterwards — every account, order, reservation and preference hangs off
customer identity. But a *guessed* boundary is worse than none: it would
have to be unpicked, and unpicking an identity scheme means reconciling
rows that were created under two different rules.

## D-ORG-03 / ORG-007 — Shared menu templates (technical parts)

**The product direction is approved.** Open: which fields a template owns;
branch override behaviour and **how an override survives a template
update**; how templates reach an installation without synchronisation.

**Recommendation. Defer**, and when decided, make **local override always
win** with the template acting as a default only applied to fields a branch
has never touched.

**Consequences.** The override-survival rule is the crux: the approved
direction requires that sharing never overwrite a branch's local decisions,
which cannot be implemented without knowing which side wins on conflict.
Either guess fails *invisibly* until a branch sells the wrong dish at the
wrong price — which is why nothing was built.

## D-CFG-01 / UX-003 — Configurable currency

**Recommendation. Fixed to NPR.** A single restaurant in Nepal has one
currency.

**Consequences.** Making it configurable without multi-currency *support*
(rates, per-order currency) buys only a different symbol while implying
more. Doing it properly touches every stored amount.

## D-CFG-02 / UX-005 — Menu display settings

**Recommendation. Leave out** until the restaurant asks for something
specific during the pilot.

**Consequences.** None; it is additive. The risk is building a settings
page nobody asked for.

## D-CFG-03 / UX-010 — Which operational settings become admin-editable

**Recommendation. Let the pilot drive it.** Tax rate, discount cap and
booking times are already editable — the ones that came up in practice.

**Consequences.** Each setting moved from a constant to the database is a
migration, a form, validation, an audit event and the question of what
happens to existing rows. Worth doing one at a time, on request.

## D-CFG-04 / UX-011 — Guided first-run onboarding

**Recommendation. Scripts only for this release**, with
`docs/DEPLOYMENT_AND_PILOT.md` §5 as the procedure.

**Consequences.** A wizard is hard to withdraw once installations have been
through it, and it duplicates logic that must keep working headlessly for
scripted installs. If the pilot shows the scripted path is too hard, build
it then — informed by what actually went wrong.

## D-SCOPE-01 — `OrderSource.DELIVERY` and `ONLINE` vs `TAKEAWAY`

**Question.** `DELIVERY` is defined but used nowhere and delivery is
excluded; `ONLINE` is the customer checkout default with no distinct
meaning from `TAKEAWAY`. Keep, remove, or define?

*(The register marks this as not needing a product-owner decision, but it
is unresolved and shows up in reports, so it is listed here.)*

**Recommendation. Keep `DELIVERY` unused but document it as reserved**, and
define `ONLINE` as "ordered by the customer through the application" versus
`TAKEAWAY` as "entered by staff for collection" — which is what the code
already does.

**Consequences.** Removing `DELIVERY` is a CHECK-constraint migration for
no benefit. Leaving it undefined means the operations report's by-source
breakdown has a category nobody can explain.

---

# Group 4 — Legal and operations (added 2026-12-19)

**Evidence status.** Verified from official sources: the Inland Revenue
Department publishes an *Electronic Invoice Procedure, 2074* (amended; IRD
content 5490) and an urgent notice on issuing invoices electronically (IRD
content 8070). **Not verified from official text:** what they require of a
restaurant. Vendor websites claim that VAT invoices printed by software are
valid only from IRD-enlisted billing software, that some businesses must
connect to IRD's CBMS, and that cloud billing must be hosted in Nepal. Treat
those as questions for an accountant or the IRD, not as facts.

## D-LEGAL-01 — Does TAVORA need IRD enlistment before issuing receipts?

**Question.** Under the Electronic Invoice Procedure, 2074 (as amended), may a
VAT- or PAN-registered restaurant issue computer-printed bills from TAVORA,
or must the software first be enlisted with the IRD (and, if applicable,
report to CBMS)? **Possibly a pilot blocker**: if enlistment is required, a
restaurant cannot legally use TAVORA's bill as its tax invoice until it is.

**Who answers:** an accountant or the IRD. **Engineering cost after the
answer:** enlistment is an application process plus whatever technical
conditions it sets (audit trail, numbering, CBMS sync); unknown until read.
TAVORA already runs on the restaurant's own server in Nepal.

## D-LEGAL-02 — Receipt fields (the open part of D-POS-02)

Seller PAN/VAT number, buyer PAN for B2B, fiscal year, invoice number and
date in BS, VAT shown separately at 13%, "Tax Invoice" vs "Abbreviated Tax
Invoice" wording, Nepali-language requirements. **Nothing is printed until
confirmed**; adding fields to `app/templates/staff/receipt.html` is small.

## D-LEGAL-03 — Record retention

How many years orders, payments, refunds and audit rows must be kept, and in
what form. Today: kept indefinitely in MySQL; audit rows follow
`flask audit retention`. Backups default to the last 14 nights.

## D-LEGAL-04 — Receipt numbering

Today the bill number is the order id (owner decision 2026-11-20): unique and
increasing, but cancelled orders leave gaps and it does not restart per
fiscal year. Confirm that this satisfies the procedure, or specify the
required series.

## D-OPS-01 — Bundling MySQL in the installer

`TAVORA-Setup.exe` does not contain MySQL: it installs it with `winget`
(internet needed once) or uses an existing server. Bundling MySQL Community
(GPL) inside a commercial installer needs a licensing decision (GPL terms or
an Oracle commercial licence), or a switch to MariaDB. **Recommendation:**
keep winget/existing for the pilot.

## D-OPS-02 — LAN HTTPS via a local certificate authority

Built (2026-12-19) because devices must work with the internet down: each
device installs the restaurant's CA certificate once. Alternative: plain
HTTP on the LAN (no device setup, but passwords cross the Wi-Fi in clear).
**Recommendation:** confirm the local CA.

## D-QR-01 — Guest QR pages over plain HTTP on the restaurant Wi-Fi

**Built (2026-12-19):** guests' phones do not have the restaurant's CA
installed (D-OPS-02), so `/t/...` is served over HTTP on port 80 of the LAN;
staff pages stay HTTPS. Exposure: someone on the same Wi-Fi with capture tools
could read a guest's order traffic or copy their session cookie (that guest's
orders and bill only). **Choices:** accept on a WPA2/WPA3 guest Wi-Fi
(recommended for the pilot); or buy a domain and keep a publicly trusted
certificate renewed (needs internet for renewal and local DNS); or require
guests to install the CA (unrealistic).

## D-QR-02 — Do QR orders need staff confirmation?

**Built:** QR orders arrive as *New* on the kitchen board, like every other
order, and the kitchen confirms them (no setting). **Choice:** keep, or add
an "enter the kitchen as Confirmed" option.

## D-QR-03 — Separate or shared bills per table

**Built:** separate by default; the owner can allow a guest to share their
session (and bill) by link. Confirm the default.

## D-QR-04 — Guest session lifetime and online payment

**Built:** sessions last 8 hours, but ordering ends earlier,
once the guest's orders are completed and paid and the table is Available
(2026-12-23; the bill stays readable for the 8 hours); guests pay staff (no online payment exists
in TAVORA, so none was invented). Confirm 8 hours; decide whether online
payment (eSewa, Khalti, cards) is ever wanted: that is new scope with a
payment provider and its own security review.

---

# Summary

| Decision | Blocks | Recommendation |
| --- | --- | --- |
| **D-POS-02** | **the pilot** | **partly answered 2026-11-20** — numbering and paper width decided and built; **the statutory receipt fields are still open and still block the pilot** |
| D-POS-03 | confirmation | confirm as built |
| D-AI-01 | confirmation | confirm aggregates-only |
| D-AI-02 | confirmation | confirm environment-only |
| D-AI-04 | confirmation | confirm; set the allowance |
| D-KIT-02 | confirmation | decide at the pilot |
| D-FIN-04 | confirmation | **restrict corrections to Admin/Owner** (do not confirm as built) |
| D-NFR-01 | the readiness claim | define a minimum viable set |
| D-INV-01 | INV-007 | out of scope, or weighted average |
| **D-INV-02** | **a SQLite→MySQL migration, and duplicate ingredients** | **case-insensitive names** (raised by the MySQL run, known issue #51) |
| D-FIN-02 | FIN-006 | leave out |
| D-FIN-03 | CUST-016 | no, this release |
| D-FIN-05 | FIN-007 | no; derived if ever |
| D-POS-01 | POS-007 | defer |
| D-CUST-01 | CUST-002 | keep administrator-initiated |
| D-CUST-02 | CUST-006, UX-009 | answer translation first |
| D-KIT-01 | KITCHEN-006 | keep order-level |
| D-UX-01 | CUST-018, ADMIN-016 | in-app only |
| D-AI-03 | AI-008 | leave out, or a manual table |
| D-ORG-01 | ORG-005 | no, while HQ sync is deferred |
| D-ORG-02 | ORG-006 | defer; opaque org-scoped id |
| D-ORG-03 | ORG-007 | defer; local override always wins |
| D-CFG-01 | UX-003 | fixed to NPR |
| D-CFG-02 | UX-005 | leave out |
| D-CFG-03 | UX-010 | let the pilot drive it |
| D-CFG-04 | UX-011 | scripts only |
| D-SCOPE-01 | report clarity | keep, documented as reserved |
| **D-LEGAL-01** | **possibly the pilot** | ask an accountant / the IRD whether enlistment is required |
| D-LEGAL-02 | the pilot (= D-POS-02) | answer with D-LEGAL-01 |
| D-LEGAL-03 | retention policy | ask the accountant |
| D-LEGAL-04 | numbering | confirm order id as bill number, or specify |
| D-OPS-01 | installer size/licence | keep winget for the pilot |
| D-OPS-02 | device setup | confirm local CA |
| D-QR-01 | guest privacy on Wi-Fi | accept HTTP on a password-protected Wi-Fi for the pilot |
| D-QR-02 | kitchen flow | keep kitchen confirmation |
| D-QR-03 | bills per table | keep separate by default |
| D-QR-04 | session length, payments | 8 h; no online payment in the pilot |

**If you answer only one thing, answer D-POS-02.** Everything else can
follow the pilot; a receipt cannot.
