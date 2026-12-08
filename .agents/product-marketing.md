# TAVORA — Product Marketing Foundation

> **Status: PROPOSED — not yet approved.** Draft for `.agents/product-marketing.md`. Not written to the repository.
> **Last audited:** 2026-11-17, against `main` at `fa4249c`.
> **Public stance:** early access / pilot interest. TAVORA is under development and is **not approved for production use**.

## How to read this document

Every statement carries one of these labels:

| Label | Meaning |
| --- | --- |
| **[COMMITTED]** | The code or document is in git history (on `origin/main` unless noted). Says nothing about whether it works. |
| **[CI-VERIFIED]** | A named CI run passed on the commit that contains it. Tests on SQLite and MySQL 8.0 in GitHub Actions. |
| **[PROD-VERIFIED]** | Verified on a real restaurant installation. **None exists today.** |
| **[DOC-ONLY]** | Stated in project documentation but not re-checked against code or tests in this audit. |
| **[HYPOTHESIS]** | A marketing bet to test with customers. Not a fact. |
| **[ASSUMPTION]** | A planning choice made by the project owner or by this draft. Not validated. |
| **[NOT SUPPORTED]** | A claim the repository does not back. Do not publish. |

"Verified" in this document always means one of the first three labels, named precisely. It never means "a feature exists."

---

## 1. Status gate

- TAVORA v0.9.0 is an **audited prototype baseline**. `docs/STATUS.md` and `docs/PRODUCTION_READINESS.md` both state it is **not approved for production**. The readiness gate reads "NOT READY FOR PRODUCTION."
- **No pilot installation exists.** The O2 operations item is blocked by D1 (no Linux production environment).
- **Open production items** (examples): no Nginx, HTTPS, systemd or Gunicorn packaging; backups not scheduled and with no off-machine copy; no disaster-recovery runbook; no measured capacity (every capacity figure is UNKNOWN); the Redis rate limiter is not deployed; the live database-privilege drill has not run.
- **Rule for all external copy:** do not claim production readiness, uptime, security certification, capacity or a deployment date. Describe the product as under development and invite interest.

---

## 2. Product description

TAVORA is a restaurant-management web application for a single restaurant. Each installation runs its own MySQL 8 database.

**Customer side**
- Menu browsing with English and नेपाली menu content
- Session cart, checkout with server-side pricing, order history, customer cancellation
- Fixed-slot reservations
- Personal dietary, cuisine and spice preferences with ranked suggestions

**Staff side**
- Order queue with a validated status workflow
- Staff order entry for dine-in and takeaway
- Table board and kitchen board
- Sold-out control
- Counter payments and refunds (refunds are admin-only)
- Discounts up to a configured cap

**Admin side**
- Menu, categories, ingredients and recipes
- Tax rate and staff discount cap
- Restaurant profile (name, address, contact, default menu language)
- Staff invitations and account management
- Inventory with a stock ledger
- Sales reports and an audit log view

**Evidence**
- Customer, staff and admin flows are covered by tests on SQLite and MySQL 8.0 **[CI-VERIFIED]** at O3.4 (CI run `43855550400`, MySQL: 3046 passed, 0 failed).
- Not yet run on a real restaurant installation **[PROD-VERIFIED: none]**.

---

## 3. Market and audience

| Item | Status |
| --- | --- |
| Initial market: **Nepal** | [ASSUMPTION] owner decision, 2026-11-17 |
| Assumed currency: **NPR** | [ASSUMPTION]. The code formats money as `Rs. 1,23,456.78` (lakh grouping) **[COMMITTED]**. |
| Initial audience: **independent, single-location restaurants** | [ASSUMPTION] owner decision |
| Proposed geographic focus: **Kathmandu Valley** | [ASSUMPTION]. Not a confirmed market decision. |
| Who the buyer is | [HYPOTHESIS] the owner or manager who sets up the system |
| Who uses it daily | Counter staff, kitchen staff, and customers on their own device |

**Why not yet a multi-branch or chain audience:** one installation holds one branch. Multi-branch, HQ, sync and licensing do not exist **[NOT SUPPORTED]** as features.

---

## 4. Customer problems (what we believe, and what the product does)

| Problem operators may have | What the product does | Evidence |
| --- | --- | --- |
| Customers or staff submit wrong or tampered prices | Client prices, subtotals and totals are ignored; every price is recalculated from the live menu at checkout | **[CI-VERIFIED]** `tests/test_orders.py` tests 13–17 (client price, subtotal and total manipulation ignored) |
| Orders and kitchen tickets are re-keyed by hand | Staff order entry and the kitchen board share one order record and one status workflow | **[CI-VERIFIED]** staff-order and kitchen test modules |
| Stock goes negative while orders are served | Stock is locked at completion; completion is refused on shortage | **[CI-VERIFIED]** M7.4 test and MySQL race test |
| Suggestions that break dietary needs | Dietary restriction is a hard filter applied before any ranking | **[CI-VERIFIED]** recommendation tests |
| No record of who changed money or staff accounts | Audit rows are committed in the same transaction as the change | **[DOC-ONLY]** `docs/SECURITY.md` §18.4; partially covered by tests |

**[HYPOTHESIS]** These problems matter to operators in Kathmandu. Validate them in discovery interviews before using any of them in public copy.

---

## 5. Differentiators — evidence level and status

The lead hypothesis is H2. Its evidence is strong, but **no competitor or customer research has been done**, so it is not yet a market differentiator.

| Capability | Evidence level | Can we claim it as a differentiator? |
| --- | --- | --- |
| **Server-priced checkout** (lead hypothesis H2) | CI-VERIFIED | **Not yet.** It is a verified behaviour. Calling it *unique* needs competitor research (§9a). |
| Deterministic, explainable suggestions with a dietary hard filter | CI-VERIFIED | Not yet. It is a feature. Whether customers value it is untested. |
| Bilingual menu content (English / नेपाली) | CI-VERIFIED for menu content; page chrome is English-only | Not yet. Demand is untested. |
| MySQL concurrency-tested money and stock paths | CI-VERIFIED (CI only, not a real installation) | Not yet. Useful as internal evidence, not a headline. |
| **Local, offline operation** (H1) | **[HYPOTHESIS]**. Code has no CDN and no external AI call, and the docs say the app never contacts the internet. This has **not** been tested on a real local network with internet disconnected for a full service. | **No.** Unproven until a field test passes (§12). |

### Secondary hypotheses (to validate)

- **H1 — Local, no-internet operation.** *Unproven.* Validate with: a realistic local-network deployment on target-like hardware; a full service with the internet unplugged; the restaurant's own staff completing an order and a payment.
- **H3 — Explainable suggestions.** Test whether customers prefer a short, transparent reason over an opaque list.
- **H4 — Bilingual operation.** Test whether Nepali-first menus are a buying reason for operators or a nice-to-have.

---

## 6. Lead positioning (hypothesis H2)

**Hypothesis:** Restaurant operators want their order and payment totals to be set by the system, not by whatever a browser or device sends.

- **Evidence level:** the behaviour is CI-VERIFIED. The buying interest is **[HYPOTHESIS]**.
- **Test:** ask operators whether they have had price or total disputes, lost money to counter errors, or refund arguments, and what they do about them.
- **Not yet claimable:** "the only restaurant system that…" or any uniqueness claim.

---

## 7. Public positioning

**Early access and pilot interest.** TAVORA is under development and not approved for production use. We are speaking with restaurant owners for discovery interviews and conditional pilot interest.

**Do not promise:** installation, production readiness, a deployment date, pricing, uptime, or outcomes.

---

## 8. Value proposition (draft — pending H2 and interviews)

> For independent restaurants that want their own order, kitchen and payment records on their own machine, TAVORA is a restaurant management system where the server, not the device, sets every price and total. It is under development and we are looking for pilot interest.

**[HYPOTHESIS]** This sentence must be re-checked after discovery interviews.

---

## 9. Competitor landscape and research

**Status: NOT RESEARCHED.** No competitor names, prices, features or claims are stated in this document.

### 9a. Competitor research questions
1. Which restaurant management and POS systems do independent restaurants in Kathmandu Valley currently use, and how are they bought (one-time, subscription, per device)?
2. Which of them enforce prices and totals on the server, and how would a buyer check that?
3. Which work fully offline or on a local network, and what do they require (hardware, internet, vendor lock-in)?
4. Do they support Nepali menus and NPR formatting?
5. What do their users complain about most (downtime, support, data export, hardware)?
6. What security or AI claims do they make, and what evidence do they publish?

### 9b. Operator interview questions (discovery)
1. Walk me through a busy evening, from the order to the kitchen to the payment.
2. What happens today when the internet or power goes down?
3. Have you had a price, bill or refund dispute with a customer or a member of staff? How was it settled?
4. Who can give discounts or refunds today, and how do you control that?
5. What do you pay for your current system, and what would make you switch?
6. Who on your team would need to learn a new system, and how much training would they accept?
7. How do you track stock, and where does it go wrong?
8. How important is the menu being in Nepali for your customers?
9. Would you keep your data on your own premises, or with a provider? Why?
10. What would you need to see before agreeing to a pilot?
11. Who approves software purchases in your business?

### 9c. Customer questions (optional, later)
1. What slows you down most when ordering at a busy restaurant?
2. Have you received a suggestion that was wrong for your diet? What did you do?
3. Would a short reason for a suggestion help you, or do you prefer just the list?

---

## 10. Messaging pillars (draft)

Each pillar states what is verified and what is not. Pillars may be used only at the evidence level shown.

1. **The server sets the money.** Prices and totals are recalculated at checkout; client values are ignored. *[CI-VERIFIED]*
2. **One order, from counter to kitchen to payment.** Staff, kitchen and customer see the same order status. *[CI-VERIFIED]*
3. **Stock that does not go negative at completion.** *[CI-VERIFIED]*
4. **Suggestions that respect diet.** Dietary restrictions are a hard filter before ranking. *[CI-VERIFIED]*
5. **Built to run on your own premises.** *[HYPOTHESIS — H1 unproven; do not state as fact]*
6. **Bilingual menus.** *[HYPOTHESIS — H4; menu content verified, interface partly English]*

---

## 11. Evidence requirements before a claim goes public

| Claim | Minimum evidence before public use |
| --- | --- |
| A feature exists | A passing test or a documented manual walkthrough on the current version |
| Server-side pricing | CI-VERIFIED already; a pilot reconciliation would add PROD-VERIFIED |
| Works without internet | Field test: local network, internet disconnected for a full service, real staff |
| Security | An external review or penetration test (none exists). Until then, describe controls, not outcomes. |
| Performance or capacity | A load test on target hardware (none exists) |
| Operator time or money saved | A pilot before/after measurement using the operator's own numbers |
| Testimonial, logo or name | Written permission from the named person or business |
| Pricing | An owner decision, validated with customers. **Not published.** |
| Competitor comparison | Completed research in §9a with sources |

---

## 12. Current limitations

- Not approved for production. No pilot installation.
- No deployment configuration packaged (Gunicorn documented, not packaged; no reverse proxy, HTTPS or service unit).
- Backups exist as scripts; not scheduled, not alerted, no off-machine copy, no tested recovery runbook on a real installation.
- Capacity (users, orders per minute) is **unknown**. No load test has been run.
- The rate limiter needs a Redis server that is not deployed.
- **Payments are recorded, not processed.** Cash, card and wallet are logged by staff. There is no card gateway and no card data is stored.
- One payment per order. No split bills, tips, receipts, order notes, delivery address, notifications or customer email.
- No adding items to an open order.
- Staff queue, customer history, and admin payment and audit views are capped at 200 rows and not paginated.
- Only menu content is bilingual; page chrome, cart, checkout and order history are English.
- Multi-branch, HQ, cloud sync, licensing and an organization portal do not exist. Identity fields for them exist but are never set.
- Organization and branch permissions are not enforced (see §13).
- MySQL 8.0 reached end of life in April 2026 according to `docs/STATUS.md`; MySQL 8.4 is not tested.

### Claims not supported (do not publish)

- "Production-ready," "enterprise-grade," "bank-level," "PCI compliant," or any regulatory compliance.
- Uptime, SLAs, or any number of concurrent users or orders.
- Online card payments, a payment gateway, or card processing.
- Multi-location, cloud, sync or HQ features.
- "Works offline" as a verified fact (H1 is unproven).
- Any customer count, testimonial, logo, pilot result or saving.
- Any price.
- Any comparison with a named competitor.
- Integrations with printers, tax systems or hardware not documented in the repo.

---

## 13. O3.5 status (reconciled)

| Item | Verified state |
| --- | --- |
| Commit `fa4249c` "feat: define workforce permission policy" | **[COMMITTED]** on local `main`, and `origin/main` points to it. Working tree clean. |
| Content | New `app/utils/role_matrix.py` (428 lines), `tests/test_role_matrix.py` (898 lines), and doc updates. |
| CI | **CI run `44011403083` was in progress at the time of this audit. Not yet CI-VERIFIED.** |
| Enforcement | **None.** `role_matrix.py` is imported by its own test module only. No application code imports it (checked by grep). |
| Runtime grants | `ORGANIZATION_ROLE_GRANTS` and `BRANCH_ROLE_GRANTS` remain empty; `permissions_for()` reads only the compatibility grants, which mirror the existing global roles. |
| Access changes | None. Authorization still depends on `users.role`, `is_active` and `staff_approved`. |
| Stale text | `docs/STATUS.md` still says O3.5 is "not yet committed" and "not yet CI-verified." This is a documentation inconsistency; fixing it is a separate engineering task (per owner decision). |

**Do not describe O3 as production-ready or as enforcing organization permissions.** O3.5 is a policy definition with tests, not a control in use.

---

## 14. Brand voice (proposed)

- Plain and direct. Short sentences.
- States what the product does and what it does not do yet.
- Says "under development" and "early access," not "launch" or "now available."
- Avoids hype: "revolutionary," "seamless," "AI-powered," "trusted by."
- Prefers "on your own premises" over "in the cloud" only when that is verified; until H1 is tested, avoid either term as a fact.
- Written so it translates cleanly into Nepali.

**Voice test:** a sentence is safe to publish only if it would still be true if the first pilot failed.

---

## 15. AI — internal product capability (not a public headline)

- A locally run language model, Qwen3-0.6B-Base with a LoRA adapter (v4), explains a recommendation that the deterministic engine has already made. **[CI-VERIFIED]** for the guarded behaviour, which is tested with the model disabled.
- It cannot select items, set prices, judge diet or write to the database.
- **Off by default** (`LLM_ENABLED=false`). Requires ~1.3 GB of model files copied in separately. Not present in the repository.
- Explanations take several seconds on CPU and are not measured on target hardware.
- The optional AI dependency stack has 13 known advisories, accepted for the disabled-by-default feature.
- **Not for public marketing** until the owner decides otherwise.

---

## 16. Marketing learnings and changelog

- **2026-11-17 (v1):** initial foundation from a repository audit.
- **2026-11-17 (v2):** owner decisions applied: Nepal and NPR as assumptions; Kathmandu Valley as proposed focus; early-access positioning; H2 as lead hypothesis; no pricing; AI internal only; discovery interviews and conditional pilot interest allowed; no promises of installation or dates. Evidence levels added to every claim. O3.5 reconciled against git and code. H1 downgraded to unproven. H2 not called a unique differentiator. Stale README and STATUS text left for a separate task.

### Open items for the owner
1. Confirm Nepal and NPR as the working assumption, or name another market.
2. Confirm that discovery interviews can begin with named operators (no names are recorded here).
3. Decide the interview script's order of priority (§9b).
4. Decide whether the O3.5 CI run needs to finish before the status text is corrected.
5. Decide when to schedule the separate engineering documentation task.
