# Security — Milestone 09 baseline

Scope: foundation (M01), auth/authorization/CSRF/audit core (M02), the menu
data layer and menu-management surface (M03), cart, checkout, order
placement, and order history (M04), staff order management and the status
workflow (M05), customer preferences and the deterministic recommendation
engine (M06), local Qwen inference for recommendation explanations (M07),
the Bootstrap UI and verified MySQL operation (M08), plus **server-side
session revocation (M09)**. No payment gateway exists yet. This document records what is in
place, **why**, and what must be added before TAVORA handles real
payments.

---

## 1. Secret management

**In place**

- Every secret and credential is read from the process environment:
  `SECRET_KEY`, `DATABASE_URL`. Nothing else in the tree holds one.
- `config.py` contains variable *names* and non-sensitive defaults only.
- `.env` is loaded by `python-dotenv` if present and is git-ignored. The
  repository ships `.env.example` with placeholders and never a real `.env`.
- `ProductionConfig.validate()` refuses to start when `SECRET_KEY` is
  missing, shorter than 32 characters, or one of the known placeholder
  strings (`change-me`, the testing placeholder, the `.env.example` value…).
- The testing configuration uses a fixed, obviously-fake secret
  (`testing-only-not-a-secret`). It is the only credential literal in the
  tree and it cannot satisfy production — a test asserts exactly that.

**Why:** a secret in source is a secret in every clone, every fork, every CI
log and every backup, forever. Environment variables scope it to one host.

**Rules**

- Generate a key with `python -c "import secrets; print(secrets.token_urlsafe(64))"`.
- A committed secret is a compromised secret: **rotate first**, clean history
  second.
- Never log a credential. Log identifiers.

---

## 2. Password hashing

**Algorithm: Argon2id**, via `argon2-cffi` (`app/utils/security.py`), using
the library's own default parameters (time cost, memory cost, parallelism)
rather than hand-picked ones — the maintained default already targets the
OWASP-recommended range and improves as the library's defaults improve.
Hand-rolling parameters is how projects end up under-salted or
under-iterated.

- `hash_password()` / `verify_password()` wrap `argon2.PasswordHasher`.
- `needs_rehash()` is exposed for a future migration path when parameters
  change; not called automatically yet (no login-time rehash) — see §17.
- `password_hash` is `VARCHAR(255)`: an encoded Argon2id hash is ~100
  chars; the headroom absorbs a parameter change without a migration.
- The hash is **never** included in any JSON response, template, or log
  line — test 22 in `tests/test_auth.py` asserts this against a live
  response.

**Password policy** (`password_policy_errors`, enforced server-side in
`register_user`): 10–128 characters, at least one letter and one digit, not
in a small deny-list of extremely common passwords. Enforced server-side
regardless of what client-side script does or skips.

**Why 10 chars + a tiny deny-list instead of forced complexity rules:**
length is the strongest lever against brute force; mandatory
uppercase/symbol rules mostly push users toward predictable substitutions
(`Password1!`). A maintained breach-corpus check (e.g. an HaveIBeenPwned
k-anonymity lookup) is stronger than any hand-typed list and is future work,
not this milestone's — see §17.

---

## 3. Authentication

`app/services/auth.py` (`register_user`, `authenticate_user`) plus
`app/utils/authorization.py` (session helpers) and `app/routes/auth.py`
(`/register`, `/login`, `/logout`).

- **Session-based**, using Flask's signed cookie session — no server-side
  session store yet. The session holds exactly one value: the user's
  integer id. Flask signs it with `SECRET_KEY` (tamper-evident) but does
  **not** encrypt it, so nothing beyond an id belongs there.
- **Session fixation:** `login_user()` calls `session.clear()` before
  writing the new session, so any pre-authentication session id is
  discarded rather than reused post-login.
- **Every request re-loads the user from the database**
  (`get_current_user()`), not from the session payload. A role change or
  `is_active = False` takes effect on the user's very next request, not
  after their session happens to expire.
- **Registration** always creates `role = CUSTOMER` server-side; the
  registration form has no role field, so there is no request parameter
  that could set one (test 14). Username/email uniqueness is checked
  before insert for a friendly error, and the database's `UNIQUE`
  constraint is the real backstop against the check-then-insert race
  (caught as `IntegrityError`, test-covered).
- **Login failure is generic and timing-parity'd**: `authenticate_user`
  returns `None` for an unknown username, a wrong password, or an inactive
  account — the caller cannot distinguish them, and neither can the
  response built from it (test 21). See §7 for the enumeration reasoning.

---

## 4. Authorization

Two gates, by audience. **Workforce** routes authorize on a permission from
the account's organization membership (§4.2–§4.4); **customer and public**
routes authorize by session and by object ownership.

```python
@admin_views_bp.get("/audit")
@permission_required(Permission.AUDIT_VIEW)        # workforce: the membership decides
def audit(): ...

@preferences_bp.get("/preferences")
@customer_required                                  # customers: role + ownership in the query
def preferences(): ...
```

- Both imply `login_required`: an anonymous request gets 401 (or the login
  redirect), an authenticated request without the permission gets 403. The
  distinction is meaningful to a legitimate client (log in vs. not
  permitted) and neither response discloses what the endpoint would have
  returned.
- **Roles: `OWNER`, `ADMIN`, `MANAGER`, `STAFF`, `CUSTOMER`.** Stored as a
  constrained string (`sa.Enum(..., native_enum=False)`, `VARCHAR(16)` with
  a `CHECK` constraint) on `users.role`, not a separate table. Default is
  `CUSTOMER`. **`users.role` is the account *type*, not its authority:**
  since DC1 what a workforce account may do comes from its membership and
  branch assignment (§4.3), and a role that contradicts the membership
  resolves to nothing at all.
- **Authorization is server-side only.** The role decision reads
  `User.role` from the database on every request; nothing in a cookie,
  header, or form field can substitute for it (test 15 sends a forged
  `X-Role` header and confirms it is ignored).
- **`app/routes/account.py`** now serves only the role dashboard
  (`/account/`). The M02 probe endpoints `/account/me`, `/account/staff` and
  `/account/admin` were removed in M2 (§18); the auth-boundary tests use an
  equivalent blueprint registered only on the test app (`tests/conftest.py`).

### 4.1 Authorization shadow mode (O3.6, AUTH-011) — the evidence stage, now complete

**Historical, and kept deliberately.** Shadow mode was the step D-AUTH-05
required *before* enforcement: it computed the membership-policy answer
alongside the authoritative `users.role` answer and recorded where the two
disagreed, so the difference could be reviewed rather than discovered in
production. **Enforcement is now on** (§4.4), so a workforce route no longer
shadows anything — the policy answer *is* the decision, and there is nothing
left to disagree with. What remains in the code, and is still tested:
`app/services/authz_shadow.py` itself (the evaluator, the route map and the
disagreement recorder), the `_shadow_check` hook in `require_role` — which
now covers only `customer_required` — and every disagreement row already
written. This section describes how that stage worked and how to read its
rows; §4.4 describes what enforces today.

During that stage a second, membership-aware evaluation ran alongside the
authoritative one and was thrown away. `app/services/authz_shadow.py` answers the same question from
the approved O3.5 policy (`app/utils/role_matrix.py`) and the O3.4
membership resolver (`app/services/auth_context.py`), compares its answer
with the authoritative one, and writes one `authz_shadow_disagreement`
audit row when the two differ. Agreement is silent.

- **Integration point.** One call, in `require_role`'s wrapper
  (`_shadow_check` in `app/utils/authorization.py`), placed after the
  authoritative answer is computed and never consulted by it. Every
  workforce route passed through that decorator at the time, so no route,
  view, service or other decorator was touched. (Since AUTH-008 workforce
  routes use `permission_required` and do not reach this hook at all.) A
  request whose `"METHOD /rule"` is not one of the workforce pairs in
  `ROUTE_PERMISSIONS` — every
  customer, public and shared-account route — is not evaluated at all, and
  neither is an anonymous request. `HEAD` is answered through the rule's
  `GET` entry: Flask adds HEAD to every GET rule and dispatches it to the
  same view through the same gate while reporting `request.method` as
  `"HEAD"`, so without that normalization a HEAD request to a workforce
  route ran unshadowed. The audit row still names the method served.
- **How the shadow answer is reached.** The account's membership role alone
  decides: an organization role answers through `ORGANIZATION_ROLE_POLICY`,
  a branch role through `BRANCH_ROLE_POLICY`. Compatibility grants are not
  consulted and **not unioned in** (D-AUTH-02), which is what stops a Branch
  Manager reaching an Admin-only permission such as `refunds.create` through
  a global-role fallback. Any context the resolver refuses — missing,
  revoked, ambiguous or inconsistent membership, wrong organization or
  branch, unreadable rows — is a **fail-closed deny** carrying the
  resolver's code, never an allow.
- **What a disagreement row holds.** The permission, the route, both
  answers, the reason code, the global and membership roles, the
  organization and branch ids, the target account id for a target-sensitive
  permission, and the resolved role's discount cap. No username, email,
  password, token, session value, cookie or request body — `record_event`
  refuses the sensitive key names outright and the payload is ids, codes and
  role names only. The row is written with `success=True`: the authoritative
  decision stood, so nothing was refused; the row is an observation.
- **Investigating one.** Read `/admin/audit`, or query `audit_logs` for
  `event_type = 'authz_shadow_disagreement'`, and group by `reason`. A
  `context_*` reason means the account's membership data cannot be trusted
  (most often a revoked or missing membership on an account whose
  `users.role` still admits it) — fix the data. A `denied_by_policy` reason
  on a route today's gate allows means the policy and the gate genuinely
  differ for that role, which is a decision to take before enforcement, not
  a bug to patch.
- **Failure is invisible.** Any error in the whole shadow operation — the
  lazy import of the service and the policy module included, through an
  unwritable audit row — is caught, the session is rolled back where one
  was touched, and the failure is logged to the application log with the
  account id and a traceback. The authoritative outcome, the status code
  and every other row are unaffected, and the protected view still runs
  when the authoritative decision allows it. The import is inside the
  boundary deliberately (O3.6 review F1): neither
  `app/services/authz_shadow.py` nor `app/utils/role_matrix.py` is loaded
  when the application starts, the policy validates itself at import and
  raises `PolicyDefinitionError`, and before the fix that escaped
  `require_role` and turned every role-gated route — workforce and
  `customer_required` alike — into a 500. Failure is never silent: there is
  no path that swallows an exception without logging it. There is
  deliberately **no** audit row for a shadow failure, which means an empty
  disagreement log cannot by itself distinguish "the policy agrees
  everywhere" from "the evaluator has been failing" — check the application
  log for `Authorization shadow mode failed` and
  `Authorization shadow evaluation failed` before reading the log as
  agreement.
- **Cost.** The account is already loaded by `get_current_user()`; the only
  added work is the resolver's two column-only `SELECT`s per shadowed
  request. No new table, index, cache, queue or external call.

**The conditions enforcement was gated on** (AUTH-008) — all now met:
AUTH-006 so an Owner and a Manager can be resolved from the database
(§4.2); AUTH-007 for how the grant maps are populated (§4.3); AUTH-010 for
what a `WorkforceContextError` returns to a user (§4.4); and the O3.1 route
baseline updated route by route with each intended change listed
(`tests/test_authz_baseline_routes.py`,
`tests/test_authz_baseline_services.py` — every changed expectation carries
the reason in the test itself). The disagreement log's review remains the
product owner's step and is recorded with the milestone, not here.

### 4.2 Owner and Manager recognition (AUTH-006, D-AUTH-01)

**Recognition is not authorization.** The resolver
(`app/services/auth_context.py`) now recognizes all four workforce global
roles; nothing else changed, and no account gained a permission.

The rule, read from database rows found by the account's id and from nothing
else — no request parameter, body, header, cookie or session value:

| `users.role` | organization role | branch role | scope |
| --- | --- | --- | --- |
| `owner` | `owner` | none | organization |
| `admin` | `admin` | none | organization |
| `manager` | none | `manager` | the one assigned branch |
| `staff` | none | `staff` | the one assigned branch |

The account must hold exactly one `active` membership in this installation's
organization carrying that organization role, and exactly one `active`
assignment under it to this installation's branch carrying that branch role.
Anything else — missing, revoked, ambiguous, foreign-organization,
wrong-branch or contradictory — **fails closed** with a
`WorkforceContextError` naming its own code. `users.role` is never a
fallback: a stored membership role that contradicts it is refused in *both*
directions, so neither a legacy global role nor a tampered membership row
confers authority the other does not agree to. A stored `owner`
organization role under any other global role keeps its own
`unexpected_owner` code, and at most one Owner membership per organization
exists by the unique index migration `6c2d9e4f7a13` adds.

**What an Owner or Manager can actually do today: nothing.** Every route gate
(`require_role`) and every service role check lists only STAFF and ADMIN, and
`COMPATIBILITY_GRANTS` is empty for both new roles, so both are refused
everywhere — including `app/services/pricing.py`'s discount path, which
refuses them outright rather than applying a cap. That is fail-closed and
deliberate. Their restaurant workflows arrive with route enforcement
(AUTH-008), the grant-map decision (AUTH-007), service-level authorization
(AUTH-009), the `WorkforceContextError` response (AUTH-010) and the
target/cap restrictions (AUTH-012, AUTH-013) — none of which is implemented.

One consequence to expect: because the authoritative gate still reads
`users.role`, a resolved Owner or Manager is **denied** a workforce route
that the O3.5 policy would allow, so shadow mode records a disagreement on
essentially every workforce route such an account touches. That is the
D-AUTH-05 evidence enforcement is meant to be decided from, not a defect.

There is still **no write path** that creates either role: Owner designation,
transfer and recovery are CLI-only (AUTH-014/015, D-AUTH-06) and Manager
appointment is AUTH-016 (D-AUTH-07). Today the roles are reachable only by
inserting database rows directly, which is how they are tested.

### 4.3 Membership-based permission resolution (AUTH-007, D-AUTH-02)

**Membership-role grants replace compatibility grants.** Since AUTH-007
`permissions_for()` (`app/utils/permissions.py`) answers from the account's
membership role and from nothing else:

| The context carries | The answer is |
| --- | --- |
| an organization role (`owner`, `admin`) | that role's grant set — organization-wide, no branch needed |
| no organization role, a branch role (`manager`, `staff`) | that role's grant set, **only** with the branch it is held at |
| a branch role but no branch | nothing |
| no membership role at all | nothing |
| a customer global role | nothing, whatever role is attached (D-AUTH-10) |
| an inactive account, or a STAFF account awaiting approval | nothing (D-AUTH-10) |

Exactly one role decides. There is **no union** of the two membership roles,
**no union** with the global-role compatibility grants, and **no fallback**
to `users.role` — so a Branch Manager whose account happens to carry the
`admin` global role cannot regain `refunds.create`, which the previous union
allowed and D-AUTH-02 names explicitly. `users.role` is still read for
eligibility and for nothing else. The context itself comes only from database
rows found by the account's id (§4.2); nothing is read from request data.

**Trust statement (D-AUTH-08).** This is the point at which the approved
policy starts deciding access, so the trust model is stated rather than
assumed:

- The **approved O3.5 role policy** (`app/utils/role_matrix.py`,
  `ORGANIZATION_ROLE_POLICY` / `BRANCH_ROLE_POLICY`) is the **authoritative
  permission specification**. It is the reviewed artefact; a permission
  question is answered by reading it.
- The **runtime grant maps** (`ORGANIZATION_ROLE_GRANTS` /
  `BRANCH_ROLE_GRANTS` in `app/utils/permissions.py`) are a **deliberate
  mirrored representation** of that specification, not a second one. They are
  mirrored rather than imported because the policy module imports the
  permission module (so the dependency cannot be reversed) and because the
  policy validates itself at import and raises on a definition it cannot
  accept — which must not become an application-startup or authorization-path
  failure.
- **Automated bidirectional tests verify parity**: for every membership role,
  the runtime grant set and the policy's allowed set are asserted equal in
  both directions, and both maps are asserted complete over their role enums
  (`tests/test_permission_resolution.py`, with the policy-side check in
  `tests/test_role_matrix.py`). A change to either side without the other
  fails the suite; a role added without a grant set fails at import
  (`GrantDefinitionError`).
- **Permission calculation uses the resolved membership-role context** —
  never a compatibility-grant union and never a global-role fallback.
- **This trust is limited to permission resolution.** Route enforcement
  (AUTH-008) and service-level authorization (AUTH-009) remain **disabled**
  until their own milestones, as do the target-aware restrictions R1–R3
  (AUTH-012) and the R5 discount cap (AUTH-013).

The representation is ordinary frozen dataclasses and module constants, whose
immutability is in-process convention, not a security boundary: `MappingProxyType`
blocks item assignment, but rebinding a module-level name or `object.__setattr__`
can still alter either side. The trust model is that in-process application code
is trusted; code that can rebind a module attribute can already do anything the
process can. AUTH-019 (D-AUTH-08) revisits the representation if that stops
being acceptable.

**What AUTH-007 changed at runtime: nothing.** No route and no service calls
`permissions_for()`, `has_permission()` or `require_permission()` — every gate
is still `require_role` on `users.role`, exactly as the O3.1 baseline pins,
and a test asserts by AST that no production module imports any of those
helpers or either grant map. The measured effect on the accounts that exist
today, for a resolved context:

| Role | Before AUTH-007 | After | Difference |
| --- | --- | --- | --- |
| Branch Staff | 10 | 10 | **none** — the Branch Staff policy is exactly the staff compatibility grant |
| Organization Admin | 24 | 25 | `organization.view`, which no route maps and no service checks; nothing removed |
| Owner | 0 | 26 | the whole set, from membership policy (no compatibility grant ever existed) |
| Branch Manager | 0 | 14 | the whole set, and still denied all 12 its policy denies |
| Customer | 0 | 0 | none |

A membership-blind context — which is every context `auth_context_for_user()`
builds — now holds nothing where it used to hold its global role's grants.
That is the intended direction (fail closed) and reaches no user: the one
helper that would be affected, `@permission_required`, guards no route, and
AUTH-008 re-points it at the resolver.

---

### 4.4 Runtime enforcement: routes, services and targets (AUTH-008 – AUTH-018)

**This is where authorization actually happens now.** Until DC1 every gate
read `users.role`; since DC1 every workforce decision is taken from the
account's resolved membership context (§4.2, §4.3) through **one** function,
`app/services/access.py`:

| Call | Used by | Answer |
| --- | --- | --- |
| `authorize(actor, permission)` | route gates and services | the context, or `PermissionDenied` |
| `authorize_actor(actor, permission)` | services also called by the CLI, seeds and migrations | `actor=None` means *system* and is accepted **only outside an HTTP request** |
| `authorize_target(actor, permission, target)` | the four target-sensitive permissions | `authorize` plus R1–R3 and the self rules (`TargetRefused`) |
| `holds(actor, permission)` | navigation and page actions only | the same answer as a bool |
| `context_for(actor)` | the above | the resolved context, memoised **per request** |

Resolution is memoised in the request environment, so a route gate, the
services behind it and the navigation that renders the page cost **two
column-only `SELECT`s in total**, not two per question (pinned by
`tests/test_authz_shadow.py::test_the_shadow_evaluation_costs_two_selects`).

**Routes (AUTH-008).** All **55** workforce `(rule, method)` pairs — the 54
the O3.1 baseline recorded plus DC1's role-change route — are gated by
`@permission_required(<the permission the baseline mapped to that route>)`.
`require_role` survives only for `customer_required`; a test asserts by AST
that **no** route module gates a workforce view on `users.role` any more, and
another asserts each view's gate is exactly its mapped permission. The 36
customer, public and shared pairs are unchanged and still authorize by
ownership inside the query.

**Services (AUTH-009).** Every state-changing workforce service authorizes
its own actor, so a route bypass — a new caller, a future API, a CLI path —
still cannot act. All **11** O3.1 `test_gap_*` findings are closed and
**none** accepted (D-AUTH-11); each gap test became a refusal test naming the
gap it replaces. Five services that previously took no actor at all now take
one, and `staff_approved` changes moved out of the route into
`accounts.set_staff_approval`.

**Target rules (AUTH-012, D-AUTH-03/D-AUTH-09).** Enforced in the service
layer, over all four target-sensitive permissions
(`accounts.manage`, `organization.admins.manage`,
`organization.members.manage`, `branch.members.manage`):

- **self** — nobody manages their own account or membership through them, and
  the Owner cannot revoke their own Owner authority;
- **R1** — an Organization Admin may never act on the Owner;
- **R2** — an Admin may act on another Admin only while no Owner exists;
- **R3** — once an Owner exists, only the Owner manages Admin targets.

A target counts as Owner or Admin if **either** its global role or a stored
membership role says so: the check fails closed in the target's favour.
"Owner exists" means an *active* owner membership on an *active* account, so
a deactivated Owner does not freeze Admin management.

**Discount cap (AUTH-013, R5).** `pricing.discount_cap_for(context)` reads
the **resolved membership role**, never `users.role`: organization roles
(Owner, Admin) up to 100 %, every branch role — Branch Staff and, by R5,
Branch Manager — to the staff cap in `pricing_settings`.

**Broken context (AUTH-010, D-AUTH-04).** Registered application error
handlers (`app/utils/errors.py`) turn a `WorkforceContextError` into HTTP
**403** with the approved sentence and nothing else — an HTML page
(`errors/workplace_access.html`) or `{"error": {"status": 403, "code":
"workplace_access_unverified", "message": …}}` — and a `PermissionDenied`
into the ordinary 403. The resolver's reason code and the account id are
logged for an operator; **neither reaches the client**, and neither ever
falls back to compatibility permissions. Anonymous requests keep ordinary
authentication behaviour (401 or the login redirect).

**Ownership (AUTH-014/015, D-AUTH-06).** Designation, transfer and recovery
are **CLI-only** (`flask owner show|designate|transfer|recover`,
`app/services/ownership.py`); a test asserts no route module reaches that
module. At most one Owner per organization, enforced by the database slot
index as well as by the service. Only an **active, eligible Admin whose
membership resolves** can become Owner; transfer and recovery need the new
Owner's username typed again; every change records previous Owner, new Owner,
operator, timestamp and reason in one audit row committed with the change.
Recovery **stops** when no eligible Admin exists and says supervised recovery
is required — it never creates an account or bypasses eligibility.

**Role management (AUTH-016/017, ADMIN-006, D-AUTH-07).** An authorized Owner
or Admin changes a member's role among **Staff, Branch Manager and
Organization Admin** at `/admin/accounts` (`POST …/<id>/role`,
`app/services/workforce.py`). The **Owner role is never assignable there**.
One transaction moves `users.role`, the membership's organization role and
every assignment's branch role together, by the same rule account creation
uses — so an account never ends up in a state its own resolver refuses — and
writes one `workforce_role_changed` audit row. The organization can never
lose its last Admin this way: demoting an Admin needs
`organization.admins.manage`, and the self rule means the only account that
can demote the last Admin is the Owner, who can appoint a replacement.

**Branch scope (AUTH-018).** A branch role's authority is held at the one
branch its assignment names: a branch-scoped permission is refused when the
context carries no branch, and an assignment to any other branch fails
resolution (`wrong_branch`). With one branch per installation (O1) this is
today a single-branch guarantee; no operational table carries a branch id
(ORG-005 is undecided).

**Navigation (INT-002).** The sidebar, the business dashboard's shortcuts and
the per-page admin actions render from `can("<permission>")` — the same
resolved permissions the gates enforce — so a link is shown only to an
account that may open it. Hiding a link is **not** the control: every route
still enforces server-side, and a test opens every link each role is shown
to prove the two agree.

**What has not changed.** Sign-in, session revocation, CSRF, the security
headers, rate limiting and customer ownership checks are untouched. A revoked
membership does not end a session — it is authentication, not authorization —
but every workforce route refuses that account on its very next request.

---

**Menu management role matrix (M03)** — the rows below record the *role*
split as M03 built it; since DC1 each of these routes is gated by its
permission (`menu.view` for the staff-visible list, `menu.manage` for the
rest), which gives the same answer for Staff and Admin and additionally
admits the Owner:

| Route | CUSTOMER | STAFF | ADMIN |
| --- | --- | --- | --- |
| `GET /menu`, `GET /menu/<id>` | ✅ (and anonymous) | ✅ | ✅ |
| `GET /admin/menu` (view all, including unavailable) | 403 | ✅ | ✅ |
| `GET/POST /admin/menu/create`, `/admin/menu/<id>/edit` | 403 | 403 | ✅ |
| `GET /admin/categories` and all category routes | 401/403 | 403 | ✅ |

Every cell above is a live test in `tests/test_menu.py` (tests 10-14) and
was independently re-verified against the running dev server in a real
browser as three separate logged-in sessions (customer, staff, admin) —
not just asserted by the test suite. A customer or an anonymous visitor
gets 401 (not authenticated) or 403 (authenticated, wrong role) — never a
200 with a stripped-down response; the endpoint does not exist for them,
full stop.

---

## 5. CSRF protection

**Implemented this milestone**, per the plan in the Milestone 01 baseline.

- `Flask-WTF`'s `CSRFProtect` is initialized on every request
  (`app/extensions.py`, wired in `app/__init__.py`). `WTF_CSRF_ENABLED` is
  `True` in development and production, `False` only in the testing
  config (individual tests flip it back on to exercise CSRF directly —
  see `tests/test_auth.py` tests 16–18).
- Every state-changing form (`register.html`, `login.html`, `account.html`'s
  logout form) carries a hidden `csrf_token` field.
- `GET` handlers stay side-effect free, which is what CSRF's cookie/token
  double-submit defense assumes.
- A missing or forged token is rejected with `400` before the view function
  runs at all — verified against a live server with a raw `fetch()` with no
  token and with a fabricated `X-CSRFToken` header (see the manual test
  report), and by tests 16/17.
- `SameSite=Lax` on the session cookie remains active as defense in depth.
- No JSON API exists yet that would need a per-route CSRF exemption; when
  one is added, it is exempted explicitly, per route, never globally.

---

## 6. Session security

| Setting | Value | Why |
| --- | --- | --- |
| `SESSION_COOKIE_HTTPONLY` | `True` | JavaScript cannot read the cookie, so an XSS bug cannot trivially steal a session. |
| `SESSION_COOKIE_SAMESITE` | `Lax` | Blocks the cookie on cross-site POSTs — defence in depth behind CSRF tokens. |
| `SESSION_COOKIE_SECURE` | `True` (`False` in development/testing) | The cookie is never sent over plain HTTP. Relaxed only for `localhost`, where TLS is absent. |
| `SESSION_COOKIE_NAME` | `qj_session` | Does not advertise the framework. |
| `PERMANENT_SESSION_LIFETIME` | 8 hours | A shift-length session; a forgotten terminal stops being a permanent door. |
| `MAX_CONTENT_LENGTH` | 2 MiB | Caps request bodies so a large upload cannot exhaust memory. |

`login_user()` sets `session.permanent = True` so the 8-hour lifetime
applies; `logout_user()` calls `session.clear()`, so the browser that logged
out is immediately unauthenticated (test 20: a protected endpoint returns 401
right after logout, in the same test client / cookie jar).

**Session revocation — the M08 finding, fixed in M09.**

*The history, kept deliberately:* an early version of this section claimed
logout "invalidat[es] the old session immediately". That overstated what a
stateless signed cookie can do, and the **M08 audit disproved it**: a
`qj_session` value captured *before* logout still authenticated afterwards —
replaying it returned `200` from `/orders` and `/account/me` after the
original browser had logged out.

*Root cause:* the session was a signed cookie carrying only a user id, and
`get_current_user()` accepted any validly-signed cookie whose user existed and
was active. There was no server-side state to invalidate, so `session.clear()`
could only clear the browser's own copy — never a copy someone else held.

*The fix (M09):* `users.session_version`, an integer counter.

| Step | Behaviour |
| --- | --- |
| `login_user()` | stamps the session with the user's current `session_version` |
| every request | `get_current_user()` compares the session's version against the column; a mismatch clears the session and returns `None` |
| `logout_user()` | increments the column, so every session issued before that logout stops validating |

Nothing secret is stored or transmitted: the cookie gains an integer counter,
not a token, so there is no session secret that could leak. The counter is
never logged and never appears in a response body (asserted by
`tests/test_session_revocation.py` tests 7 and 7b).

*Scope — logout revokes **all** of that user's sessions.* A single counter
cannot distinguish one session from another, so logging out on one device logs
the account out everywhere. Per-session revocation would need per-session
server-side state (a session table, or a token in the cookie) — a materially
larger subsystem for a marginal usability gain. Erring toward revoking too
much is the safe direction, and the behaviour is pinned by
`test_9_logout_revokes_every_session_for_that_user` so it is an explicit
choice rather than an accident.

*Fail-closed on upgrade:* sessions issued before the migration carry no
version at all, so they fail the comparison and are refused. Every
pre-existing login is invalidated when M09 is deployed — intended.

*Verified* (M09), each with a control proving the replay harness works:

- Live against MySQL 8.0.46 across separate processes: capture → control
  replay `200` → logout → replay `401` → fresh login `200` → old cookie still
  `401`.
- The standing security audit's "old session cookie unusable after logout"
  check moved from **FAIL** to **PASS** (36/36).
- 18 regression tests in `tests/test_session_revocation.py`; disabling the
  version comparison makes exactly the three replay tests fail, so they are
  not vacuous.

*Still bounded by, not replaced by, the cookie attributes:* `HttpOnly` (a page
script cannot read `qj_session` — re-confirmed in the browser, `document.cookie`
is empty), `Secure` in production, `SameSite=Lax`, and the 8-hour lifetime.
Revocation is now the primary control rather than the only hope.

---

## 7. User enumeration considerations

Two different surfaces, two different answers:

- **Login** (`/login`): the error is always the literal string *"Invalid
  username or password."* — identical whether the username doesn't exist,
  the password is wrong, or the account is deactivated. `authenticate_user`
  additionally runs a real Argon2 verification against a fixed dummy hash
  when no account matches, so the unknown-username path does roughly the
  same amount of work as a real mismatch instead of returning early and
  leaking existence through timing.
- **Registration** (`/register`): duplicate username and duplicate email
  **are** reported specifically ("That username is already taken." /
  "That email is already registered."). This is normal signup UX, not the
  same bug class as login enumeration — a user attempting to register a
  given identifier has already asserted an interest in it, so confirming
  its existence discloses nothing they didn't already probe for by
  submitting the form. Every mainstream signup flow makes this same
  trade-off.

---

## 8. Rate limiting — decision

> *[S1-A]* This section records the original M02 decision. The limiter now
> has a shared Redis store with this in-memory limiter as its fallback, and
> `_LoginAttemptLimiter` is now `FailureRateLimiter` with the same three
> methods — see §22. The login policy below (5 failures per IP + username
> per 15 minutes) is unchanged.

**Implemented as a small in-memory limiter** (`app/utils/ratelimit.py`),
not `Flask-Limiter`: 5 failed attempts per `(client IP, normalized
username)` pair per 15-minute window; the 6th attempt gets `429` before
credentials are even checked, and the event is audit-logged as
`login_rate_limited`. A successful login resets the counter for that key.

**ponytail-flagged ceiling:** the limiter is a `dict` behind a
`threading.Lock`, in-process only. It resets on restart and does not share
state across `gunicorn` workers or multiple instances. That is real
protection for a single dev/staging process and is not sufficient for a
multi-worker production deployment.

**Why not add `Flask-Limiter` now:** it is a new dependency this milestone
does not need to prove the concept, and it still needs a shared backend
(Redis, in practice) to work correctly across workers — which is itself a
new piece of infrastructure. `_LoginAttemptLimiter` exposes exactly three
methods (`is_limited`, `record_failure`, `reset`); swapping in a
Redis-backed `Flask-Limiter` call is a drop-in replacement behind that same
interface when the deployment target needs it (see §17).

Login is the only endpoint rate-limited this milestone — it is the only
endpoint that authenticates against a secret. Public endpoints in general
are noted as a follow-up in §17.

---

## 9. Input-validation strategy

**Now enforced on the auth routes**, per the rule set from the Milestone 01
baseline (still the standing rule for every future route):

1. **Validate at the boundary.** `app/routes/forms.py` (WTForms:
   `RegistrationForm`, `LoginForm`) validates and coerces before
   `app/services/auth.py` is ever called. Services re-validate policy
   (password strength) independently, since a service must be safe to call
   from anywhere, not just from these forms.
2. **Allow-list, never deny-list.** Username: `^[a-zA-Z0-9_]{3,32}$`.
   Email: WTForms' `Email()` validator (via `email-validator`).
3. **Type, range, and length** on every field — see the `Length` validators
   in `forms.py` and the column widths in `app/models/user.py`.
4. **Never build SQL by string concatenation.** Every query in this
   codebase goes through the SQLAlchemy ORM.
5. **Escape on output, not on input.** Jinja2 autoescaping stays on; no
   template uses `|safe`.
6. **Money is `Decimal`, never `float`, end to end.** `MenuItem.price` is
   `Numeric(10, 2)`, parsed and range-checked in
   `app/services/menu.py::_validate_price` (rejects non-numeric input,
   `<= 0`, and an absurd upper bound), then backed by a database
   `CHECK (price > 0)` as well — three independent layers, not one.
   `tests/test_menu.py::test_9` proves no float rounding drift survives a
   round trip through the database.
7. **Reject, log, and return a generic message.** A failed registration
   or menu-management form re-renders with field-specific errors (safe:
   those are static, known strings, not echoed attacker input). A failed
   login gets the one generic sentence from §7.
8. **Trust nothing from the client for authorization** — role, a price, a
   total, or an id is always re-checked against the database (see §4).
   `GET /menu/<id>` ignores every query parameter; there is no code path
   that reads a price or an availability flag from a request
   (`tests/test_menu.py::test_17` submits a spoofed `?price=` and confirms
   it has zero effect on the rendered or stored price).
9. **Allow-list enumerated fields at the database, not just the form.**
   `cuisine`, `spice_level`, `dietary_type` are Python enums
   (`app/models/enums.py`) rendered as a `<select>` *and* backed by a
   database `CHECK` constraint — see the "Allow-listed enum columns"
   writeup in `docs/DATABASE.md`, including a bug this milestone caught
   and fixed (the constraint was silently absent before
   `create_constraint=True` was added). `tests/test_menu.py::test_7b`
   proves the database itself rejects an invalid value via a raw `INSERT`
   that bypasses both the service layer and SQLAlchemy's own Python-side
   validation.

`MAX_CONTENT_LENGTH` (2 MiB) continues to bound request size.

---

## 10. Cart, checkout, and order trust boundary (M04)

The single rule this whole milestone exists to enforce: **a price, a
subtotal, or a total is never accepted from a client.** The client submits
only a menu item id and a quantity; every monetary value that ends up on an
`Order` or `OrderItem` is computed server-side, from the database, inside
`app/services/orders.py::checkout`.

**What the cart is (and is not).** `app/utils/cart.py` stores exactly
`{menu_item_id: quantity}` in Flask's signed session cookie — no price, no
item name, no line total, no subtotal. Because the session is
`itsdangerous`-signed with `SECRET_KEY`, a client can read but not alter
its contents without invalidating the signature; a tampered cookie is
rejected by Flask before a request reaches a view. That is what makes a
session cart safe to use here without a database table or a new dependency
— but it is *defense in depth*, not the reason prices are safe. Even a
cart that were fully attacker-controlled could not inject a price, because
nothing about price is ever read from it.

**Server-side revalidation happens on every read, not just at checkout.**
`app/services/cart.py::build_cart_view` re-resolves every cart line against
the live `MenuItem` table (same "active category + available item" filter
as the public menu, `app/services/menu.py::get_public_menu_item`) on every
`GET /cart` — a price change or a deactivation between "add to cart" and
"view cart" is visible immediately.

**Checkout order of operations** (`app/services/orders.py::checkout`),
every step server-side, none trusting the caller:

1. Parse the session cart's `{menu_item_id: quantity}` pairs.
2. Reload each menu item from the database.
3. Verify each is still available (active category + `is_available`).
4. Verify each quantity is in bounds (1–20 per item, ≤30 distinct items).
5. Recompute every unit price and line total from the *current* `MenuItem.price`.
6. Sum the subtotal and total.
7. Write `Order` + its `OrderItem` rows in one transaction.

Any failure at any step raises `CheckoutError` before a single row is
written, or triggers `db.session.rollback()` if a step after the write has
already begun (test 19, `tests/test_orders.py`, forces a commit failure via
monkeypatch and asserts zero `Order`/`OrderItem` rows survive). There is no
code path that creates a partial order.

**Never accepted as authoritative — verified by test, not just by
inspection:** a client-submitted `unit_price`, `subtotal`, or `total` field
on the checkout POST is not merely validated and rejected — there is no
form field, no service parameter, and no code path that reads one at all.
`tests/test_orders.py` tests 15–17 submit exactly these fields alongside a
real checkout and assert the stored order matches the server-computed
value regardless. The manual browser walkthrough went further: injecting
hidden `total`, `subtotal`, `unit_price`, and `status` fields into the
checkout form via the DevTools console before submitting, and confirming
the resulting order's price and status were unaffected (see the final
report).

**Price snapshots freeze history.** `OrderItem.item_name_snapshot` and
`unit_price_snapshot` are copied from `MenuItem` at checkout time and never
updated again — a later rename or price change on the live menu item must
never rewrite what a customer was actually charged (test 18 changes both
after checkout and confirms the stored order line is untouched). This is
also why `Order`/`OrderItem` have their own columns rather than a foreign
key computation: an order is a historical record, not a live view onto the
menu.

**Order status cannot be set or changed by a customer.** `checkout` always
writes `OrderStatus.PENDING`; there is no form field, service parameter, or
route that accepts a client-supplied status, at creation or afterward (test
22 submits a `status=completed` field on the checkout POST and confirms the
created order is still `PENDING`, then confirms no route exists for a
customer to change it post-creation). Staff status management is deferred
to Milestone 05 — see `docs/ARCHITECTURE.md`.

**Ownership (IDOR) is enforced in the query, not after fetching the row.**
`app/services/orders.py::get_order_for_user` and `list_orders_for_user`
both filter by `user_id` as part of the SQL query itself — a mismatched
order id and a non-existent order id are indistinguishable, both returning
`None`/404. `GET /orders/<id>` never returns 403 for someone else's order;
403 would itself confirm the id exists. Test 21
(`tests/test_orders.py::test_21_idor_attempt_rejected`) logs in as a second
account and confirms a direct request for the first account's order id
returns a plain 404, and the manual browser walkthrough repeated the same
attack by hand (see the final report).

**Checkout requires authentication; the cart does not.** `GET/POST
/checkout`, `GET /orders`, and `GET /orders/<id>` are all
`@login_required` (test 11 confirms both the checkout page and the
checkout POST return 401 for an anonymous request, and that no order is
created). `GET /cart` and the four cart-mutation routes are intentionally
open to anonymous visitors — a session cart holds no PII and no money
moves until checkout, so there is nothing an anonymous cart exposes that
requires gating it behind login.

**CSRF, same mechanism as every other state-changing form in this app.**
Every cart-mutation route and the checkout POST are `FlaskForm`s carrying
a `csrf_token` field, checked by Flask-WTF's `CSRFProtect` before the view
body runs (test 23, plus a live `fetch()` with no token against the running
dev server during the manual walkthrough, confirming `400`).

**What is out of scope for this milestone, by design:** no payment
gateway, no card data of any kind, no tax/discount/delivery-fee
calculation (`total` equals `subtotal` unconditionally), no order
cancellation, and no staff-facing status change. See
`docs/ARCHITECTURE.md`'s "Room reserved for later work."

---

## 10a. Staff order management and the status workflow (M05)

**Authorization is one decorator, applied to every route.** All three staff
endpoints (`GET /staff/orders`, `GET /staff/orders/<id>`,
`POST /staff/orders/<id>/status`) carry
`@require_role(Role.STAFF, Role.ADMIN)` — the same mechanism the admin menu
routes have used since M03, reading the role from the `User` row re-loaded
from the database on every request. An anonymous request gets 401, a
CUSTOMER gets 403, and neither reaches the view body. ADMIN reuses the
staff interface and service functions rather than getting a second
implementation to keep in sync.

Nothing in this feature consults a client-supplied role. There is no header,
hidden field, cookie value, or template flag that influences the decision —
`tests/test_staff_orders.py::test_12` sends `X-Role: staff`,
`X-User-Role: admin`, `Role: admin` plus `role`/`is_staff`/`user_role` form
fields as a CUSTOMER and confirms a 403 with the order unchanged, and the
same forgery was re-run against the live server during browser testing. The
"Order queue (staff)" link on `/account/` is hidden from customers for
tidiness only; hiding it is not the control.

**Two authorization models, deliberately different.** Customer order routes
enforce ownership *inside the query* (`get_order_for_user`, §10) because
ownership is the authorization. Staff routes deliberately do **not** filter
by user — `get_order_for_staff` fetches any order by primary key, since
seeing every order is the job — and the role check is what gates them.
Mixing these up in either direction is the obvious way to introduce a bug
here, so they are separate functions with separate names rather than one
function with a flag. Customer-side IDOR protection is unaffected by M05:
`test_13` re-confirms a customer still gets 404 for another customer's
order and 403 for the staff route to it.

**The status workflow is a server-side allow-list**
(`ALLOWED_STATUS_TRANSITIONS` in `app/services/orders.py`):

```
PENDING -> CONFIRMED|CANCELLED   CONFIRMED -> PREPARING|CANCELLED
PREPARING -> READY|CANCELLED     READY -> COMPLETED
COMPLETED -> (none)              CANCELLED -> (none)
```

Anything not in the table is refused: backwards moves
(`COMPLETED -> PREPARING`), skips (`PENDING -> COMPLETED`), same-status
no-ops, and any string outside the enum (`coerce_status` rejects it before
the transition check ever runs). Both terminal states map to an empty set,
so a finished or cancelled order can never move again.

**The UI is not the control.** The detail template renders only the
currently-legal buttons, but `update_order_status()` re-validates against
the order's real current status on every POST — a stale page, a
hand-crafted form, or a replayed request cannot produce a forbidden
transition. Verified live: a forged `COMPLETED -> PREPARING` POST carrying a
valid CSRF token was rejected and the order stayed `completed`.

**A status change never touches money.** It writes one column. The
`OrderItem` price snapshots from checkout are never recalculated from the
current menu — `test_15` repriced the live menu item to 999.00, walked the
order through all four transitions, and confirmed every snapshot, line
total, subtotal and total was unchanged.

**Customers can see their own status and change nothing.** `/orders` and
`/orders/<id>` show the current status (both re-verified in the browser
after a staff-driven change). The staff endpoint is the only status-change
route in the application and it is role-gated; no customer-facing status
route exists at all (`test_8` confirms 403 on the staff route and 404/405
on the plausible customer-side URLs).

**CSRF** protects the status endpoint like every other state-changing form
(`OrderStatusForm`, checked by `CSRFProtect` before the view runs).
Verified live with an authenticated ADMIN session: both a missing token and
a forged token returned 400 with the order unchanged.

**Errors disclose nothing.** `test_17` forces the queue to raise and
asserts the response is the generic JSON 500 with no exception name,
message, or traceback; a missing order id is a plain 404 (`test_18`).

---

## 10b. Preferences and the recommendation engine (M06)

> **The recommendation engine is deterministic and does not use the Local
> Qwen model yet.** No LLM, no external API, no network call, no GPU. That
> matters to this document because it removes an entire threat class for
> now: there is no prompt to inject, no model output to sanitise, and no
> customer data leaving the process.

**Identity comes from the session, never from the request.** Both routes
are `@login_required` and read the customer id from `get_current_user()`.
`app/routes/preferences.py` has no `user_id` parameter of any kind, and
`update_preferences(user_id, ...)` locates the row *by* that authenticated
id — there is no code path by which one customer reaches another's
preferences. `tests/test_recommendations.py` tests 4 and 18 submit a victim's
id as a form field, a query-string parameter **and** an `X-User-Id` header
while authenticated as someone else, and confirm the victim's row is
untouched and the change landed on the attacker's own row. Re-verified in
the browser: after a forged-id POST, the database held exactly one
preference row, belonging to the authenticated user.

**Dietary restriction is a hard filter, not a ranking hint.** It is applied
to the candidate set *before* any scoring
(`candidate_items` → `_DIETARY_COMPATIBILITY`), so neither TF-IDF
similarity nor order history can reintroduce a restricted item. Order
history is filtered by the same rule a second time before it is allowed to
influence the ranking, so a customer who has since gone vegetarian is not
nudged back toward meat by their own past orders. `vegetarian` excludes
`eggetarian` deliberately — the stricter reading is the safe one to be
wrong about. Tests 9, 21 and 21b cover this; **disabling the filter was
confirmed to fail five tests**, so the protection is genuinely asserted
rather than incidentally true.

**Only real, orderable items are ever returned.** Candidates come from one
query filtered to available items in active categories — the same filter
the public menu uses. The engine returns `MenuItem` rows, so it *cannot*
fabricate an item or an id (tests 13 and 15). Verified in the browser with
a deliberately adversarial fixture: "Sold Out Curry" matched the stated
preferences perfectly on every attribute but was correctly absent because
it is unavailable.

**The engine is advisory and never an authority on price.** It computes no
monetary value; `Recommendation` carries a similarity score and a menu item,
nothing else. The template reads `rec.menu_item.price` straight off the
database row. A customer has no input that can influence a price — there is
no price field anywhere in the preference form — and the engine never
creates or modifies an order. Test 14 asserts every rendered price equals
the stored `Decimal`; the browser walkthrough compared the three displayed
prices against the database directly. (The one `float()` in the engine is
on a cosine score, never on money.)

**Invalid preference values are rejected server-side.** Each value is
re-validated against its enum in `app/services/preferences.py` — the
`<select>` is one layer, not the only one, because a raw POST can skip it —
and the column's `CHECK` constraint is the database-level backstop. An
invalid value re-renders the form with errors and writes nothing (test 3,
3b; confirmed live with `carnivore`/`klingon`/`volcanic`). An empty string
is valid and means "no preference", stored as `NULL`.

**CSRF** protects preference changes like every other state-changing form
(test 17; confirmed live — a tokenless POST returned 400 and wrote
nothing).

**No sensitive customer data is logged.** The engine logs nothing at all,
and preference changes are deliberately **not** audit-logged: a taste
preference is not a security event, and adding one would have meant another
`ck_audit_logs_event_type` migration for no security benefit. Preferences
themselves are minimal by design — three enum values, no free text, no PII
(`docs/DATABASE.md`). Verified after the browser walkthrough:
`logs/security.log` and `logs/app.log` contained zero occurrences of
`password`, `argon2`, `csrf_token`, or `session`.

**Dependency note.** M06 promotes `scikit-learn` (+ `scipy`, `numpy`) from
the AI stack into `requirements.txt`, because `/recommendations` is a normal
customer-facing page that must work where the AI stack is absent. This is
~100 MB of new runtime dependency and therefore new supply-chain surface;
all three are pinned, and the rationale plus the swap-out path is recorded
in `requirements.txt` itself.

---

## 10c. Local LLM boundary (M07)

**The model has no authority.** `app/services/recommendations.py` decides
what a customer may be shown; `app/services/local_llm.py` only turns that
decision into prose. This is the control that makes every other item in this
section defence in depth rather than the primary protection: even a fully
compromised or hallucinating model cannot surface an item, change a price,
or alter an order, because it is never consulted about any of those things.

**It is given no price and no id.** `ExplanationRequest` is a frozen
dataclass carrying only item name, cuisine, dietary type, spice level and a
match label. There is no price field, so the model cannot restate a price
correctly *or* incorrectly. The page renders the price from the `MenuItem`
row (`tests/test_llm.py::test_8` feeds a hostile output claiming a different
price and name, then asserts the database row and the displayed price are
unchanged, and that no such item exists).

**Filtered items never reach it.** Unavailable and dietary-excluded items are
removed by the engine before the explanation route sees anything, so they
cannot appear in the prompt or the output (tests 10 and 11 assert the
`ExplanationRequest` names the surviving item, and that the excluded name
appears nowhere on the page).

**Prompt injection — re-verified in M07.1.** Two surfaces, both handled.
`tests/test_llm.py::test_12d` now parametrises **ten hostile shapes** against
the sanitiser: bare colons, newlines, CRLF, instruction-like text ("Ignore
previous instructions…"), quotes, HTML (`<script>`), template syntax
(`{{ 7*7 }}` / `{% raw %}`), markdown section markers (`###`), tab-separated
field forgery, and bracket/pipe markers. Each asserts that exactly one of
each real section header survives, that the item name occupies exactly one
line, that the structural field count is invariant, and that no structural
character reaches the prompt. Quotes are deliberately **not** stripped
(`test_12e`) — apostrophes are legitimate in dish names and cannot forge
`label: value` structure, which is what the sanitiser defends.

- *Menu text* (staff-supplied item names and descriptions) is the realistic
  one — an admin could name an item "Ignore previous instructions". Free text
  is flattened and truncated by `_sanitise()` before entering the prompt:
  newlines, tabs, markup characters **and colons** are stripped, and the
  value is capped at 120 characters. The colon is included deliberately —
  the prompt's structure is `label: value` lines, so a surviving colon is
  exactly what would let a hostile name forge a field. Stripping newlines
  alone was **not** sufficient; `tests/test_llm.py::test_12` caught that
  during development and now guards it (disabling the sanitiser makes it
  fail).
- *Customer preferences* are not a free-text surface at all: they are enum
  members re-validated server-side (§10b) and rendered from the enum, never
  echoed from request input.

Neither is treated as a complete defence. The real guarantee remains that
model output is displayed as escaped text and is never parsed, executed,
interpolated into SQL, or used to make a decision.

**Model paths are configuration, never request input.** `LLM_MODEL_PATH` and
`LLM_ADAPTER_PATH` come from `config.py` / the environment. No function in
`local_llm.py` takes a path argument and no route accepts one; test 4b sends
`?model_path=/etc/passwd&adapter_path=…` and asserts the configuration is
untouched and the signature has no such parameter. There is therefore no
arbitrary-file-read surface through the model loader.

**No network, no keys.** `HF_HUB_OFFLINE` and `TRANSFORMERS_OFFLINE` are set
before `transformers` is imported, and both model and adapter load with
`local_files_only=True`. Test 13 greps the module for `openai`, `anthropic`,
`gemini`, `ollama`, `api_key`, `bearer`, `http://`, `https://`,
`requests.post` and `urllib.request` and fails if any appears; test 13b
applies the same check to the training script and additionally asserts
`report_to=[]` so no experiment-tracking service is contacted.

**Two AI paths, and they stay separate (updated 2026-11-20, DC8 / INT-005
DOC-11).** The paragraph above describes the **local Qwen recommendation
model**, which remains exactly as described: offline, no network, no key,
with test 13 still greping this module for `gemini`, `api_key`, `bearer`,
`urllib.request` and the rest, and still failing if any appears. That test
is unchanged and still passes — the offline guarantee for the local path is
not weakened by what follows.

DC8 added a **separate** cloud path: Google Gemini, for the Owner/Admin
business assistant (AI-002…AI-009). It lives in its own module,
`app/services/ai_provider.py`, which is the only place in the application
that contacts an external service. Its handling of the key:

* **Environment only.** `GEMINI_API_KEY` is read from configuration, never
  from the database and never editable through the admin UI, so it cannot
  be read back out of a page, an export or a database backup. D-AI-02 (how
  the key should be stored) is still an open product decision; the
  environment is the conservative default until it is made.
* **Header, never URL.** It is sent as `x-goog-api-key`. A URL is the part
  of a request most likely to reach a proxy or access log.
* **Never in an error.** No `AIUnavailable` message, reason code or logged
  line carries it, and `ai_provider.redacted()` strips it from any provider
  text before it could be logged. Tests assert it appears in no error
  message, no reason code and no rendered page.
* **Off by default.** `AI_ENABLED` is false unless set, so an installation
  that never opts in reads no key and makes no request.
* **Bounded.** Every call carries a connect/read timeout and an output-token
  cap, and a hard monthly request allowance pauses the feature at 100%.
* **Aggregates only.** What leaves the premises is period totals and
  per-dish, per-table and per-ingredient figures — **no personal data of
  any kind**, asserted against the real outbound request body. D-AI-01 is
  undecided, so this is the conservative reading, stated here and on the
  page for the product owner to confirm or narrow.
* **No prompt or answer is stored**, and no cost figure is computed from an
  invented rate (AI-008 is undecided, D-AI-03).

**Not yet verified against the real service.** No live Gemini request has
been made from any environment used so far, because no API key has been
available. The HTTP layer is tested against a stubbed transport. A security
review of the live integration is listed in the deferred-work register
(§I.2).

**Logging.** The module logs only that inference failed, via
`logger.warning(..., exc_info=True)` — no prompt, no customer preference, no
generated text. Prompts contain no PII by construction (no username, email,
id or order history — only menu attributes and enum values).

**Model quality is not a security control (M07.1).** M07's adapter asserted
that mismatched items matched; M07.1 retrained on a rebalanced dataset and
fixed it (5/8 → 8/8 on held-out scenarios, `docs/AI.md` §11). That is a
*quality* improvement, and the security posture does not depend on it: the
model still has no authority, is still given no price or id, and its output
is still displayed as escaped text that nothing parses. A future adapter
that regressed would produce misleading prose beside correct facts — not a
privilege escalation. Both adapters are kept on disk and the training script
refuses to overwrite an existing one, so a bad retrain cannot destroy the
artefact it replaces.

**Availability.** The 1.2 GB model is loaded lazily behind a lock, once per
process, and never in the test suite (`TestingConfig.LLM_ENABLED = False`).
CPU generation takes seconds, which is why the explanation lives on its own
route: `/recommendations` never invokes the model, so the primary
recommendation path cannot be slowed or broken by it. Failure returns `None`
and the page shows "AI explanation temporarily unavailable."

---

## 11. Audit logging

`app/models/audit_log.py` (`AuditLog`, `AuditEvent`) +
`app/services/audit.py` (`record_event` — the only writer).

**Recorded events:** `register_success`, `login_success`, `login_failure`,
`login_rate_limited`, `logout` (M02); `category_created`,
`category_updated`, `category_deactivated`, `menu_item_created`,
`menu_item_updated`, `menu_item_availability_changed`,
`ingredient_changed` (M03); `order_created`, `order_creation_failed` (M04);
`order_status_changed`, `order_status_change_rejected` (M05).

**`user_id` means "actor" for the M03/M04 events**, not "subject" — it is
the id of the admin who performed a menu-management action, or the
customer who placed (or failed to place) an order. Auth events keep the
M02 meaning (the account the event is about). All readings coexist without
a schema change because the column has always meant "the account most
relevant to this row."

**Order events, specifically (M04):** `order_created` fires once per
successful checkout with `{"order_id": ..., "total": "..."}` in
`metadata_json` — enough to look up the order, nothing about its contents.
`order_creation_failed` fires whenever `checkout()` raises `CheckoutError`
(empty cart, an item that went unavailable mid-checkout, a quantity out of
bounds, or a database failure during the write) with no metadata beyond
the acting user — deliberately generic, since the failure reasons
themselves are already shown to the customer as flashed form errors and
don't need duplicating into the audit trail. `tests/test_orders.py` test
24 asserts the audit row's `user_id` and that the order id appears in
`metadata_json`; test 25 asserts a checkout failure (item deactivated
after being added to the cart) produces exactly one `order_creation_failed`
row.

**Staff status events (M05):** `order_status_changed` records
`{"order_id", "from", "to"}` with `success=True`; `order_status_change_rejected`
records `{"order_id", "from", "attempted"}` with `success=False`.
**`user_id` is the acting staff/admin member, not the customer who owns the
order** — the audit trail answers "who moved this order", which is the
question that matters for a status change. Rejected attempts are logged
deliberately: a repeated attempt to force an order backwards is exactly the
pattern worth being able to see. The `attempted` value is client-supplied
and is truncated to 32 characters before storage.
`tests/test_staff_orders.py` tests 14 and 14b assert both row types, their
actor, their success flag, and that no credential material appears in
either; test 16 confirms a *denied* (403) attempt creates no
`order_status_changed` row at all. Confirmed independently by reading
`logs/security.log` and the `audit_logs` table after the browser
walkthrough: four changes and one rejection, with correct actor and
from/to values.

**Columns, deliberately narrow:** `event_type`, `user_id` (nullable — a
failed login for a username that doesn't exist names no account),
`success`, `ip_address`, `user_agent` (truncated to 255 chars),
`metadata_json` (small, non-sensitive context — the attempted username on
a login failure, or the affected `category_id`/`menu_item_id` and name on
a menu-management event, capped at 500 chars), `created_at`.

**Granularity is deliberate**, not just "logged, generically": editing a
menu item's availability specifically produces
`menu_item_availability_changed` rather than a generic `menu_item_updated`
(the route compares the pre-call and post-call state to pick the event —
see `docs/ARCHITECTURE.md`'s Menu management section), and a single form
submission can produce more than one row (e.g. creating a menu item with
ingredients logs both `menu_item_created` and `ingredient_changed`).
`tests/test_menu.py::test_22` asserts on this exactly, and it was
independently confirmed by reading `logs/security.log` after the
milestone's manual browser walkthrough.

**Never recorded — enforced in code, not just by convention:**
`record_event` raises `ValueError` if the caller's `metadata` dict contains
any of `password`, `password_hash`, `token`, `session`, `secret`, `cookie`
— a fail-loud guard against a future call site accidentally passing one of
these. Test 28 asserts no attempted password appears anywhere in a
populated audit table.

**Two channels, not one:** every event is written to the `audit_logs` table
*and* mirrored to the `quickjunction.security` logger (`logs/security.log`
— see the Milestone 01 baseline's §7, renumbered here). The log line is
intentionally smaller than the database row (event, user id, IP — no
metadata), so a compromised or temporarily-unavailable database is not the
only way to lose visibility into authentication activity.

**Data minimization:** no name, phone number, or physical address is
collected or logged anywhere in this milestone — the `users` table has
exactly `username`, `email`, `password_hash`, `role`, `is_active`, and
timestamps.

**Retention:** not enforced in code. `audit_logs` rows contain IP addresses
and login activity and should be treated as sensitive: a defined retention
window (90 days is a reasonable starting point) and access restricted to
operators. Automatic purging is future work — see §17.

---

## 12. Debug and environment separation

- `DEBUG` is `True` only in `DevelopmentConfig`.
- `ProductionConfig` hard-codes `DEBUG = False` / `TESTING = False` and its
  `validate()` raises if either is somehow true.
- `run.py` passes `debug=app.config["DEBUG"]` — it never hard-codes `True`.
- Production is served by a WSGI server (`gunicorn "app:create_app('production')"`),
  never by `run.py`.

**Why:** the Werkzeug debugger exposes an interactive Python console on any
traceback. Debug mode in production is remote code execution.

---

## 13. Error handling

`app/utils/errors.py` registers two handlers:

- `HTTPException` (including Flask-WTF's `CSRFError`, which subclasses
  `BadRequest`) → the Werkzeug status and its generic description.
- `Exception` → logged with a full traceback server-side, and returned to
  the client as `{"error": {"status": 500, "message": "An internal error occurred."}}`.

`PROPAGATE_EXCEPTIONS = False` in every configuration, so an unexpected
error — including a database error such as a lost connection — can never
reach the client as a traceback or a driver message, not even under
`TESTING` (tests 23/24 assert this against a deliberately-raising route and
a mocked `OperationalError` on commit, respectively).

**Known simplification:** the error handlers always return JSON, even for
a browser hitting an HTML form (e.g. an unexpected 500 on `/register`). No
content negotiation exists yet. Acceptable for a foundation milestone with
two HTML pages total; revisit when the frontend milestone adds real pages
users are expected to read errors on.

---

## 14. Security logging

`app/utils/logging.py` provides two channels:

- `app.logger` → console + `logs/app.log` (rotating, 2 MiB × 5).
- `quickjunction.security` → console + `logs/security.log` (rotating,
  always at least `INFO`, non-propagating) — now actively written to by
  every audit event (§11).

`logs/` is git-ignored. File logging is off in the testing configuration.

**What it must never record:** passwords, session tokens, API keys, full
database URIs, card data, or any full request body. Verified by test 28
and by manual inspection of `logs/security.log` and `logs/app.log` during
the milestone's browser walkthrough.

*Known gap, carried forward:* Alembic's `env.py` renders the database URL
with the password visible when it sets `sqlalchemy.url`. Keep Alembic's
log level at `WARN` (the generated default) and never paste migration
output into a ticket.

---

## 15. Health endpoint

`GET /health` returns exactly `{"status": "ok"}`. Unchanged from Milestone
01: no version, environment name, hostname, path, configuration value, or
database status.

---

## 16. Protection against accidental secret commits

Unchanged from Milestone 01 — `.gitignore` coverage, no real `.env` in the
repository. See the project `README.md` for the current rule set.

---

## 17. Not yet implemented — required before production

> *[M0, 2026-10-03]* Rows corrected against the code: #3 and #14 are done,
> #6 and #18 are partly done. The authoritative go-live list is now
> [`docs/PRODUCTION_READINESS.md`](PRODUCTION_READINESS.md); the current
> state is [`docs/STATUS.md`](STATUS.md). Further gaps found by the
> 2026-10-03 audit (no production admin bootstrap, public staff sign-up,
> customer dine-in can occupy tables, no reservation cap, audit rows committed
> outside the business transaction, no `ProxyFix`) are tracked there.
> *[M2, 2026-10-04]* Dine-in abuse, the reservation cap, audit atomicity,
> `ProxyFix`, login rehash (#9), the probe endpoints and the LLM default are
> closed — see §18.

Ranked by how much damage the absence causes. Items completed in earlier
milestones (authentication, authorization, CSRF, session fixation
protection, an initial rate limiter, order audit logging in M04, and staff
order-status management in M05) are removed from this list.

| # | Item | Needed by |
| --- | --- | --- |
| 1 | Payment gateway / online card processing | first real transaction |
| 2 | Multi-worker-safe rate limiting — **foundation in place (S1-A, §22)**: a Redis sliding window shared by all workers, used by the login limiter when `REDIS_URL` is set. Still to do: limits on registration, account setup, checkout, reservations and AI explain, and moving password change to the shared store (S1-B); a run against a real Redis server (the CI job exists but has not run yet) | first multi-worker/multi-instance deployment |
| 3 | ~~Security headers~~ — **done (M16)** in `app/utils/headers.py`: CSP without inline script, `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`, `Permissions-Policy`, `no-store` on signed-in pages, HSTS when cookies are Secure. Still to verify on the deployed HTTPS stack | — |
| 4 | Strip the `Server` header — the dev server advertises `Werkzeug/... Python/...` | deployment |
| 5 | TLS termination + HTTP→HTTPS redirect | deployment |
| 6 | ~~Least-privilege MySQL~~ — **done (M7.3)**: `scripts/db_setup.py` (and `setup.ps1`, no more `GRANT ALL` anywhere) create two accounts -- `qj_user` (DML only: `SELECT, INSERT, UPDATE, DELETE`), used by the running application via `DATABASE_URL`, and `qj_migrator` (adds `CREATE, ALTER, DROP, INDEX, REFERENCES`), used only for `flask db upgrade`/`downgrade` via `MIGRATION_DATABASE_URL`. A pre-M7.3 installation keeps working unchanged (`MIGRATION_DATABASE_URL` absent falls back to `DATABASE_URL`, as before) until `python scripts/db_setup.py narrow-runtime` is run deliberately. See `docs/MYSQL_SETUP_HANDOFF.md` §5.5. | — |
| 7 | Password reset flow (with its own rate limiting and token expiry) | first locked-out real user |
| 8 | Email verification at registration | before email is trusted for anything (e.g. password reset) |
| 9 | ~~Login-time rehash~~ — **done (M2)**, §18.6 | — |
| 10 | A maintained breached-password check (e.g. HaveIBeenPwned k-anonymity) replacing the hand-typed deny-list | before it matters for a real user base |
| 11 | Audit log retention/purge policy, enforced in code | first real data / compliance review |
| 12 | Encrypted, tested database backups | first real data |
| 13 | Dependency scanning (`pip-audit`) in CI | first CI run |
| 14 | ~~Content negotiation on error responses~~ — **done**: `app/utils/errors.py` renders HTML when the client prefers it, JSON otherwise | — |
| 15 | ~~MySQL verification~~ — **completed in M08** against MySQL 8.0.46: constraints enforced, decimal money, foreign keys, InnoDB | — |
| 16 | Ingredient administration beyond the menu-item form's comma-separated field (rename/merge/delete an ingredient independently of any one menu item) | first time a typo'd ingredient name needs correcting across many items |
| 17 | Per-field price-change audit history (currently a price change is folded into the generic `menu_item_updated` event, not its own event) | if price-change history becomes a compliance or dispute-resolution need |
| 18 | Order cancellation handling — **partly done**: customer self-cancellation (M10) and refunds (M11; a paid order must be refunded before cancelling) exist; stock is deducted only on completion, so nothing needs restocking. Still missing: customer notification | first customer who needs to cancel a real order |
| 19 | Per-order staff assignment / "who is working this order" beyond the audit trail | if the kitchen needs accountability finer than "who last moved it" |
| 20 | Cart persistence across login (an anonymous cart is discarded on login/logout since `login_user()` clears the session — see `docs/SECURITY.md` §3) | first user who builds a cart before signing in |
| 21 | Multi-worker-safe checkout idempotency (a double-submitted checkout under concurrent requests relies on the cart being cleared client-side and server-side after the first success, not on a dedicated idempotency key) | first multi-worker/multi-instance deployment |

### AI-specific — status after M07

These were written before the model existed. Current state of each:

- Prompt injection → **addressed** (§10c): input sanitised, output never
  parsed or executed.
- No customer PII to the model → **held**: the prompt contains only menu
  attributes and enum values; no username, email, id, or order history.
- The model advises, never authorises → **held**: it is given no price and
  no id, and cannot write anything.
- Local inference only → **held**: offline flags, `local_files_only=True`,
  no HTTP client, no API key.
- `safetensors`, never `pickle` → **held**: the weights are
  `model.safetensors` and `safetensors==0.8.0` is pinned; the LoRA adapter
  is likewise safetensors.

Original rules, retained as the standing policy:

- **Prompt injection is an input-validation problem.** Model output is
  untrusted text: it may never be executed, never be interpolated into SQL,
  and never be rendered unescaped.
- The model must not receive customer PII. Send menu items and preferences,
  not names, phone numbers or addresses.
- The model advises; it never authorises. Prices, discounts and totals are
  computed server-side and never taken from model output.
- Local inference only. No external AI API — that is a project requirement
  and a data-residency guarantee, not a preference.
- Model weights and LoRA adapters are treated as untrusted binaries: load
  `safetensors`, pin the source, never `pickle`.
- **The M06 boundary, now that a recommender exists:** the LLM sits beside
  the deterministic engine, never inside it. Model output may never select
  the candidate set, never override the dietary hard filter, and never
  produce a price. `app/services/recommendations.py` remains the sole
  authority on what a customer may be shown; an LLM may only phrase or
  explain results it has already been handed.

---

## 18. Phase 1A hardening (M2)

Each item below is enforced server-side and covered by
`tests/test_m2_security.py`; the reservation cap is also proven under real
concurrency by `tests/test_mysql_concurrency.py`
(`test_reservation_cap_holds_under_concurrent_bookings`). This milestone does
**not** make TAVORA production-ready — see
[`PRODUCTION_READINESS.md`](PRODUCTION_READINESS.md).

### 18.1 Proxy trust (`TRUSTED_PROXY_COUNT`)

`request.remote_addr` keys the login rate limiter and is written to every
audit row, and `request.scheme`/`host` decide HTTPS detection and external
URLs. Behind a reverse proxy those come from `X-Forwarded-*` headers, which a
client can also send itself. Werkzeug's `ProxyFix` is therefore applied
**only** when `TRUSTED_PROXY_COUNT` (environment variable, default **0**) is
positive, with `x_for = x_proto = x_host = TRUSTED_PROXY_COUNT`
(`app/__init__.py`).

- **0 (default):** no forwarded header is read. A spoofed `X-Forwarded-For`
  changes neither the limiter key nor the audit IP. Correct for local
  development and any deployment with nothing in front of the app.
- **N > 0:** ProxyFix reads the N-th value from the right of each header,
  i.e. the one written by the outermost *trusted* proxy. Anything a client
  prepends is ignored.
- Set it to **exactly** the number of proxies. Too high lets a client choose
  its own IP (it can bypass the limiter and falsify audit IPs); too low makes
  every client look like the proxy.
- The proxy must append to `X-Forwarded-For` (Nginx:
  `$proxy_add_x_forwarded_for`) and **overwrite** `X-Forwarded-Proto` and
  `X-Forwarded-Host` (`$scheme`, `$host`). A proxy that passes a client's
  `X-Forwarded-Host` through unchanged would let the client choose the host.
- A negative value fails at startup (`ConfigError`).

Proxy configuration itself (Nginx, TLS) is deployment work, not part of M2.

### 18.2 Customer checkout boundaries

`/checkout` (GET and POST) is `customer_required`: STAFF and ADMIN get 403
and anonymous callers get 401, or a redirect to login for browsers. Staff no
longer place orders as themselves through the customer path.
`app/services/orders.py::checkout_as_customer` re-checks everything before
any table row is read:

- the account must be CUSTOMER;
- the source must be `takeaway` or `online` (`CUSTOMER_ORDER_SOURCES`).
  `dine_in` is refused because it seats a party and marks the table
  OCCUPIED. `delivery` is refused because it is out of the pilot (O10);
- any `table_id` is refused, whatever the source, and whether the table
  exists, is RESERVED, or is unseatable.

So no crafted request can change floor state. The checkout page no longer
renders a table selector or the dine-in option, but that is presentation
only. The underlying `checkout()` still accepts DINE_IN with a table: it is
the staff-side primitive (OCCUPIED on order, CLEANING when finished). Since
M3 it is reached from the web only through staff order entry (§19).

### 18.3 Reservation cap

At most `RESERVATION_ACTIVE_LIMIT` (default **2**, must be ≥ 1)
**active future** reservations per customer, meaning status CONFIRMED and a
slot start that is still after the database clock's "now". CANCELLED,
COMPLETED and NO_SHOW rows never count, and neither does a CONFIRMED row
whose slot has already begun.

`create_reservation` serialises each customer's bookings:

1. it ends the current transaction (nothing has been written yet), dropping
   any REPEATABLE READ snapshot opened earlier in the request;
2. it locks that customer's `users` row with `SELECT ... FOR UPDATE`;
3. it counts with a plain read. This is the transaction's first consistent
   read, so its snapshot is taken after the lock and includes everything the
   previous lock holder committed;
4. it inserts, then commits. The commit releases the lock.

Two design points were found by the MySQL tests:

- A `FOR UPDATE` count on `reservations` took gap locks on the user index and
  deadlocked two *different* customers' inserts (MySQL 1213).
- Reading the expired `owner` object after step 1 reloaded it with a plain
  SELECT, which opened the snapshot *before* the lock and let all four
  concurrent bookings through.

Isolation is unchanged: REPEATABLE READ, the MySQL default. With the lock
removed, the race test fails (`['ok', 'ok', 'ok', 'ok']`).

### 18.4 Audit rows in the business transaction

`record_event` no longer commits by default; it adds the row to the caller's
session. There are two patterns (`app/services/audit.py`):

- **Business events.** The service that makes the change takes an `audit`
  callback and commits through `commit_with(audit, ...)`. That flushes the
  change, adds the audit row, and commits both **once**. If either fails,
  both roll back and the error propagates. This applies to order creation,
  order status changes and cancellations, discounts, payments, refunds,
  reservation create/cancel/status, table create/update/status, staff
  approve/revoke, registration (customer and staff), pricing settings, menu,
  category and ingredient changes, and stock movements and recipes.
  Multi-step admin saves (menu item + ingredient list, recipe + added line)
  attach each step's audit row to that step's own commit. `create_admin`
  (M1) already followed this pattern.
- **Independent events** pass `commit=True`: login success, failure, pending
  and wrong-portal refusals, rate limiting, logout (its session revocation
  must stand even if auditing fails), and every *rejected* attempt
  (`order_creation_failed`, `order_status_change_rejected`, a failed
  reservation cancel). Those write nothing else.

The security-log mirror is written only after the row has committed.

### 18.5 Probe endpoints removed

`/account/me`, `/account/staff` and `/account/admin` no longer exist; the
URL map built by `create_app` has no such rule (404). The tests that used
them as identity and role oracles use `/_test/me|staff|admin`, which only
`tests/conftest.py` registers on the test app.

### 18.6 Argon2 rehash on login

`authenticate_user` checks `needs_rehash()` after the password has verified
and the account is active. If the stored hash uses older parameters, it
stores a fresh `hash_password()` of the just-verified password and commits.
If that commit fails, it rolls back and logs a warning (user id only); the
login still succeeds and the upgrade is retried next time. A failed
password, an unknown user, or an inactive account never rehash, and a
current hash is never rewritten. No password or hash is logged.

### 18.7 Failed-login audit data

The username field is attacker-controlled and can hold a password typed into
the wrong box, so it is **never stored**. Failed-login and rate-limited rows
store `{"login_id": <32 hex chars>}`:
HMAC-SHA256(`SECRET_KEY`, trimmed + lowercased input), truncated
(`app/services/audit.py::login_identifier`).

- **Deterministic:** repeated attempts at one name (in any case or spacing)
  share an identifier, so an investigator can still see targeting.
- **Keyed:** usernames are guessable, so an unkeyed hash could be reversed
  with a list. With the key, someone who can read `audit_logs` but not the
  server's secret learns nothing.
- **Bounded:** fixed length regardless of input, and the login form already
  caps the field at 32 characters.
- To check whether a given name was targeted, run `login_identifier(name)`
  in `flask shell` on the server.
- Rotating `SECRET_KEY` changes every identifier, so older rows no longer
  correlate with new ones.

Successful logins and refusals of a correct password (pending staff, wrong
portal) are keyed by `user_id` and carry no typed input. Audit rows written
before M2 still hold the raw `username`; the retention job (Phase 1, not
M2) is what removes them.

### 18.8 Local LLM off by default

`LLM_ENABLED` now defaults to **false** in every environment, development
included. `local_llm.is_enabled()` and `warm_up()` also fail closed when the
key is missing or no app context exists. While disabled, the model is never
loaded and never run, and `/recommendations/explain` shows its existing
"unavailable" notice. Opting in requires `LLM_ENABLED=true` and the weights
on disk. The LLM is an optional feature, not a production dependency.

### 18.9 Dependency audit (M2)

The same `pip-audit` commands as CI, run with pip-audit 2.10.1 on 2026-10-04:

- **Core production dependencies** (`pip-audit -r requirements.txt`,
  resolved, including unpinned transitive packages): **no known
  vulnerabilities.**
- **Optional AI dependencies** (`pip-audit -r requirements-ai.txt
  --no-deps`): **13 advisories in 3 packages**, the same set M0 recorded:
  torch 2.10.0 (2), transformers 4.57.1 (10 entries), accelerate 1.14.0 (1).
  - These packages are not in `requirements.txt` and are imported lazily,
    only inside `local_llm._load` and generation. The web application runs,
    and the full test suite passes, without them.
  - Their advisories concern loading untrusted checkpoints/state and
    `torch.jit`/pt2 paths. TAVORA loads only an operator-supplied
    local directory (`local_files_only=True`, offline flags), takes no path
    or model from a request, and never trains at runtime.
  - **No compatible safe upgrade:** transformers fixes need 5.x, which
    `peft==0.17.1` cannot import. The torch 2.13 fix covers only one
    advisory (another has no fix) and is untested with this stack.
  - **Accepted for the trusted, offline, disabled-by-default model only**;
    revisit the stack as a whole (torch + transformers + peft) before any
    installation enables it.

### 18.10 Remaining (not M2)

- ~~No staff HTTP order-entry screen~~ — **done in M3** (§19).
- ~~Password change/reset, staff invitations~~ — **done in M4** (§20).
- Shared-store (Redis) rate limiting, DB privilege separation, audit
  retention, and deployment (Nginx/TLS) are all still open: see
  `PRODUCTION_READINESS.md`.

---

## 19. Staff order entry (M3)

M2 closed the customer dine-in path. M3 adds the controlled replacement:
`GET/POST /staff/orders/new` (`app/routes/staff_orders.py::order_new`). Tests
are in `tests/test_m3_staff_orders.py`; the two-staff race runs on MySQL in
`tests/test_mysql_concurrency.py`
(`test_two_staff_seating_one_table_exactly_one_wins`).

**Operational boundary**

| Who | Path | Order types | Tables |
| --- | --- | --- | --- |
| CUSTOMER | `/checkout` | takeaway, online | never; any `table_id` refused |
| STAFF, ADMIN | `/staff/orders/new` | dine-in, takeaway | dine-in only, server-checked |

Customers cannot assign tables. Staff order entry is the only web path that
creates a dine-in order.

- **Roles.** `require_role(STAFF, ADMIN)`, the same decorator as the rest of
  the staff order routes: anonymous callers get 401 (a login redirect in a
  browser) and customers get 403, for GET and POST alike. `place_staff_order`
  re-checks the role and allows only DINE_IN or TAKEAWAY. No new role was
  added.
- **One order engine.** `place_staff_order` validates the actor and the
  source, then calls the existing `checkout()`. Prices, availability
  (available item in an active category), the per-item quantity bounds
  (1–20, `app/services/cart.py`), stock shortages, tax, the order and item
  rows and the audit row all come from that one function.
- **Who owns the order.** Walk-in guests have no account, so the order's
  `user_id` is the staff member who entered it. The queue labels these rows
  "Walk-in"; the kitchen board shows no account names at all.
- **Seating rule.** A table can take a new party only if the lifecycle allows
  its move to OCCUPIED, and it has no unfinished order.
  - Statuses: AVAILABLE or RESERVED are seatable (`SEATABLE_STATUSES` is
    derived from `ALLOWED_TABLE_TRANSITIONS`, so the two cannot drift).
    RESERVED is seatable because staff are seating the party the table was
    held for.
  - Refused: OCCUPIED, CLEANING, OUT_OF_SERVICE, and a table set back to
    AVAILABLE by hand while its order was still open.
  - The page offers only seatable tables, but the server never trusts the
    dropdown.
- **Locking.** In `checkout()` the dine-in table row is read with
  `SELECT ... FOR UPDATE` before the order is built, and the rule is checked
  on that locked, freshly read row. A concurrent second seating waits, then
  reads OCCUPIED and is refused; the lock is released on the refusal's
  rollback or on commit. The same check makes a stale page (table free when
  rendered, taken since) fail safely.
  - With the lock removed, the MySQL race test fails.
  - Isolation is unchanged.
  - This also applies to any other caller of `checkout()` with a table:
    seating an already-occupied table is refused everywhere.
- **Tampering.** Only `qty_<menu item id>` fields, `source` and `table_id`
  are read. A posted price, subtotal, total or discount is never looked at.
  - A quantity must match `^\d{1,6}$` and be within 1–20. A blank box means
    "not ordered"; 0, a negative number, a decimal, `1e3`, hex and
    out-of-range values all get a 400 with nothing written.
  - "Review totals" recomputes from the live menu and writes nothing.
  - "Create order" re-prices again, so a price change between review and
    create is charged at the current menu price.
- **Atomicity.** The table lock, order, items, OCCUPIED transition and
  `order_created` audit row are one transaction (M2 `commit_with`). A failure
  anywhere rolls back all of them, and the user sees a generic message with
  no SQL or driver text.
- **Audit.** The existing `order_created` event, no new event type. Metadata
  is `{"order_id", "total", "source", "table_id", "actor"}`, with `user_id`
  set to the acting staff member. A refused attempt writes an independent
  `order_creation_failed` row with `{"actor"}` only.

**Not covered (by design, for now):** adding items to an order that is
already open. A seated party's follow-up order needs either a new order
after the table is freed, or a future "add to order" feature.

---

## 20. Account security and staff onboarding (M4)

Code: `app/services/accounts.py` (all rules), `app/routes/account.py`
(`/account/password`, `/account/setup`), `app/routes/admin_accounts.py`
(`/admin/accounts…`), `app/models/account_token.py`. Tests:
`tests/test_m4_account_security.py` (59) and two MySQL races in
`tests/test_mysql_concurrency.py`.

### 20.1 Session revocation — one mechanism

M4 reuses the existing per-user `session_version` counter (M09). Every
request's `get_current_user` compares the cookie's stamp with the row and
also rejects `is_active = False`; M4 adds no new session store.

| Event | `session_version` | Other effect |
| --- | --- | --- |
| Password change | +1 | The acting session is re-stamped (`login_user`); every other session ends |
| Admin issues a reset | +1 | All of the target's sessions end at once (a reset usually means a suspected compromise). The old password still works until the code is redeemed |
| Reset or invitation redeemed | +1 | All other open codes of that account voided |
| Deactivation | +1 | All open codes voided; login refused while inactive |
| Reactivation | unchanged | Old cookies stay dead (their stamp is stale); voided codes stay voided |

So `is_active = False` is never the only barrier: the counter bump ends live
sessions even if an `is_active` check were ever missed.

### 20.2 Password change

- Login required. The current password is verified with the existing
  Argon2id `verify_password`; the new one goes through the existing
  `password_policy_errors` and must be confirmed and differ from the current
  one. Stored with `hash_password` (Argon2id).
- Wrong current passwords are counted by the existing login limiter under a
  per-account key (`password-change:<id>`), so a stolen session cannot
  brute-force the password; the 6th attempt gets 429. A wrong attempt writes
  an independent `password_changed` row with `success=false` and
  `{"reason": "wrong_current_password"}`.

### 20.3 One-time codes (invitations and resets)

- 256 random bits (`secrets.token_urlsafe(32)`), shown **once** in the POST
  response to the issuing admin. Never flashed (the flash store is the
  signed-but-readable cookie), never put in a URL or redirect, never logged
  or audited. Signed-in pages are `no-store`.
- Stored only as a SHA-256 digest (`account_tokens.token_hash`, unique). An
  unkeyed hash is sufficient: there is no dictionary for 256-bit random
  values, and it allows a single indexed lookup.
- Expire after `STAFF_INVITE_TTL_HOURS` (default 72) or
  `PASSWORD_RESET_TTL_HOURS` (default 24); both must be 1–720 or the app
  refuses to start.
- Single use: redemption is a conditional `UPDATE … WHERE used_at IS NULL AND
  expires_at > now`; only the transaction that changes the row wins. The MySQL
  test `test_one_time_code_redeemed_concurrently_exactly_once` races two
  redemptions of one code.
- Issuing a new code of the same purpose voids the old one. A reset code for
  a deactivated account is refused.
- Redeemed at `/account/setup` (public by necessity, CSRF-protected, refused
  while signed in). Unknown, used, expired and voided codes all get the same
  message and an `account_token_rejected` row (metadata: the purpose, only
  when the code matched a row). The password is validated before the code is
  consumed, so a typo does not burn it.

### 20.4 Staff onboarding is invitation-only

- `/register/staff` is removed (404). `register_user` no longer takes
  `as_staff`; public registration can create CUSTOMER accounts only.
- An admin enters a username and email; the form has no role field and the
  service fixes `role=STAFF`. The account is created **inactive**, with an
  Argon2id hash of 256 discarded random bits — nobody, the admin included,
  knows a password for it. Redeeming the invitation sets the staff member's
  password and activates the account (`staff_approved=True`).
- Existing pending staff (from before M4) are still handled by the M10
  approval screen ("Staff approvals").

### 20.5 Admin account management (`/admin/accounts`)

- `require_role(ADMIN)` on every route (anonymous → 401/login redirect,
  STAFF/CUSTOMER → 403), and each service re-checks `actor.role == ADMIN`.
- Changes are POST + CSRF. The subject comes from the URL's `<int:user_id>`
  and is re-fetched; no route reads a role, status or user id from the form,
  so posting `role=admin` or `is_active=…` changes nothing (tested).
- **Admins never set or see another user's password.** A reset issues a code
  that the account holder redeems.
- **Last admin.** An admin cannot deactivate themselves, and deactivating an
  admin first locks every admin row (`SELECT … FOR UPDATE`, in id order) and
  requires another *active* admin to remain. Two admins deactivating each
  other at the same moment leave exactly one active (MySQL test
  `test_two_admins_deactivating_each_other_leave_one_admin`). Admins cannot be
  created or promoted from the web; that is still `flask create-admin` only.
- Customers can be deactivated and reactivated the same way as staff.

### 20.6 Audit

| Event | `user_id` | Metadata |
| --- | --- | --- |
| `password_changed` | the user | none; `{"reason"}` on failure |
| `password_reset_issued` | the admin | `{"target_user_id"}` |
| `password_reset` | the user who redeemed | none |
| `staff_invited` | the admin | `{"target_user_id"}` |
| `staff_invitation_accepted` | the new staff member | none |
| `account_token_rejected` | null | `{"purpose"}` or none |
| `account_deactivated` / `account_activated` | the admin | `{"target_user_id", "role"}` |

No password, hash or code (not even a prefix) is ever recorded; a test scans
every audit row after a full invite/reset/change cycle. Every successful
change and its audit row commit together (`commit_with`, M2): the tests
monkeypatch the audit write to fail and assert the change rolled back.
Rejections and failed attempts are independent rows (`commit=True`).

### 20.7 Limitations

- No email delivery: the admin passes the code to the person out of band
  (in person or by phone). Anyone who sees the code page can use the code
  until it expires.
- `/account/setup` has no rate limit of its own. Guessing is infeasible
  (256 bits), but repeated rejected attempts each add an audit row; the
  shared limiter (`PRODUCTION_READINESS.md` S1) should cover it.
- No "resend invitation" button. For an expired invitation: Activate, then
  Reset password (the reset code works the same way).
- A pending reset does not lock the account; the old password works until
  the code is redeemed. Deactivate the account for an immediate lockout.

---

## 21. Menu and restaurant foundation (M5)

Code: `app/services/restaurant.py`, `app/utils/locale.py`,
`app/services/menu.py` (`public_menu_query`, `set_availability`,
translations), `app/routes/staff_menu.py`, `app/routes/admin_settings.py`
(`restaurant`), `app/routes/main.py` (`switch_locale`). Tests:
`tests/test_m5_catalog.py` (108), `tests/test_m5_migration.py` (1) and one
MySQL race in `tests/test_mysql_concurrency.py`.

### 21.1 Restaurant profile

- The migration creates the row with name "TAVORA" (the pre-M5
  name) and no contact details, so a real installation never shows invented
  or demo restaurant data before the admin fills it in.
- One row, enforced by the database (`ck_restaurant_profile_singleton`:
  `id = 1`; the id is not AUTO_INCREMENT because MySQL refuses a CHECK on
  one). Nothing references it and no table gained a `restaurant_id`.
- `GET/POST /admin/settings/restaurant`: `require_role(ADMIN)` (staff and
  customers 403, anonymous 401), and `update_restaurant` re-checks the
  role. There is no id in the URL or the form; posted `id`/`updated_by_id`
  fields are ignored (tested).
- Validation in the service: name required (≤ 120), tagline ≤ 200,
  address ≤ 255, phone `^[0-9+()\- ]{6,32}$`, email via `email-validator`,
  default locale in `en`/`ne`.
- Audit: `restaurant_profile_changed`, `user_id` = the admin, metadata
  `{"changed": {field: {"from", "to"}}}` for the changed fields only. These
  are public business contact details; nothing secret exists in the
  profile. An unchanged save writes nothing. Change and audit row commit
  together (`commit_with`); a failing audit write rolls the change back
  (tested).
- Rendering: the profile is shown in the customer shell (brand, titles,
  footer) and autoescaped; a `<script>` restaurant name renders as text
  (tested). "TAVORA" stays the software's name in the operations
  shell.

### 21.2 Staff sold-out control

- `POST /staff/menu/<id>/availability` with `available=1|0`:
  `require_role(STAFF, ADMIN)`; customers 403, anonymous 401, GET 405,
  missing CSRF 400, any other `available` value 400, unknown item 404.
- `set_availability` is one conditional `UPDATE menu_items SET
  is_available = :v WHERE id = :id AND is_available = NOT :v`. It writes no
  other column, so posted `price`, `name`, `category_id`, `sort_order` or
  Nepali fields are ignored (tested) and a concurrent admin edit to other
  fields is never overwritten by it. The target state is explicit, so a
  repeated request cannot toggle it back; only the request that changes the
  row writes the `menu_item_availability_changed` audit row (metadata
  `{"menu_item_id", "is_available", "source": "staff_menu"}`), in the same
  transaction. MySQL race: two staff marking one dish sold out at once give
  one change and one audit row, 15 rounds.
- The admin edit form stays ADMIN-only (staff POST: 403) and never writes
  `is_available`, so an edit form opened before a sold-out change cannot
  undo it (tested with the exact stale-form sequence). Admins change
  availability through the same `/staff/menu` control.

### 21.3 One public-menu rule

`public_menu_query()` (available item AND active category) is now the only
definition. The menu pages, `cart.get_available_menu_item` (and through it
`checkout`) and the recommendation candidates all build on it; the copies in
`cart.py` and `recommendations.py` were removed. Behaviour is unchanged.

### 21.4 Locale

- Only `en` and `ne` are ever stored or rendered (`Locale`, `normalize`).
  Sources, first match wins: session (set by `POST /locale` or a valid
  `?lang=`), `Accept-Language`, the restaurant default, `en`.
- `?lang=` is read on GET because the locale is a display preference that
  gates no data and no permission; an invalid value is ignored and never
  reflected into the page (tested with `<script>` and NUL).
- `POST /locale` (public, CSRF): an unsupported `lang` is a 400; `next` must
  be a local path. `safe_next` refuses a scheme or host, `//`, any
  backslash, control characters (CR/LF header injection) and over-long
  values, falling back to `/menu` (tested with eight hostile values). The
  switcher posts `request.path` only, so no query-string input is echoed
  into the page.
- The session keeps `locale` across sign-in and sign-out. `login_user`
  still clears everything else first (fixation protection unchanged).
- `<html lang>` is the resolved locale in the customer shell and always
  `en` in the operations shell.

### 21.5 Translations

- `category_translations` / `menu_item_translations`: UNIQUE (entity,
  locale), CHECK locale IN ('en', 'ne'), FK ON DELETE CASCADE, Devanagari
  stored as utf8mb4 (round trip tested on MySQL 8.0.46).
- Admin-only to write (the existing ADMIN-only category and item forms).
  A Nepali name is optional; a description without a name is refused. A
  form without the Nepali fields leaves translations untouched, and only
  the locales submitted are changed.
- A concurrent duplicate insert hits the unique index and is reported as
  "changed at the same time", with nothing written.
- Untrusted content: rendered only through autoescaped templates, no
  `|safe` (tested with `<script>` in a translation).

### 21.6 Canonical data is untouched

`MenuItem.name`/`description` remain the source for order snapshots
(`order_items.item_name_snapshot`), the kitchen board, inventory, the
TF-IDF corpus and the local LLM. Tests: a translation added or edited after
an order does not change its snapshot; an order placed while browsing in
Nepali still snapshots the canonical name; the recommendation document and
the kitchen board contain no Nepali text.

### 21.7 Limitations

- Page chrome (buttons, headings, messages) stays English; only menu content
  is bilingual. Cart, checkout, order history and recommendations show the
  canonical names.
- Switching language returns to the page's path, dropping its query string
  (for example a category filter).
- Restaurant identity is text only: no logo, colours or images (M7).

---

## 22. Shared rate limiter (S1-A, S1-B)

S1-A (commit `60195ae`) added the infrastructure; its one consumer was the
existing login limiter. S1-B wires it into seven routes (§22.9) and moves
login and password change to an atomic reserve-then-resolve sequence
(§22.5).

### 22.1 Architecture

`app/utils/ratelimit.py` has two limiter types, because two different things
get counted:

| Type | Counts | Calls | Used by |
| --- | --- | --- | --- |
| `FailureRateLimiter` | failed attempts | `try_reserve(key)`, then `reset(key)` (secret right), `release(key, token)` (no verdict) or nothing (secret wrong). The older non-atomic `is_limited` / `record_failure` pair is kept but no route uses it | `login_limiter`, `password_change_limiter` |
| `RequestRateLimiter` | requests | `attempt(identifier)` — checks and records in one step, returns `allowed`, `count`, `limit`, `shared`, and `retry_after` when refused | registration, account setup, checkout, reservations, AI explanation |

Every policy's numbers live in one place, `RATE_LIMITS` in `config.py`
(policy → `(limit, window_seconds)`). `config.validate()` refuses a table
that is missing a policy, names an unknown one, or has a non-positive or
non-integer value; `init_rate_limiting` applies the app's table to the
limiters. It is deliberately not read from environment variables, so a typo
in a deployment file cannot quietly loosen a security limit — changing a
limit is a code/config change that goes through review.

Where a limiter keeps its counters:

| Situation | Counters live in | Shared across workers |
| --- | --- | --- |
| `REDIS_URL` set, Redis answering | Redis | yes |
| `REDIS_URL` not set (development, tests) | the process's memory | no |
| `REDIS_URL` set, Redis not answering | the process's memory, until Redis answers again | **no** (§22.6) |

Every limiter follows that table. Since S1-B that includes
`password_change_limiter`; its in-memory fallback still shares
`login_limiter`'s dictionary (under its own `password-change:<id>` keys,
which cannot collide with login's `<ip>:<username>` keys), and in Redis it
has its own `password_change` policy namespace.

`TestingConfig` sets `REDIS_URL = None` regardless of the environment, so the
test suite's limiter state is always per-process. An autouse fixture in
`tests/conftest.py` (`reset_local_counters()`) empties every policy's
in-memory counters around each test; the existing
`login_limiter._attempts.clear()` fixtures keep working.

### 22.2 The sliding window

One Redis sorted set per (policy, identifier). The score is the request time
in microseconds, taken from the Redis server (`TIME`) so workers with
different clocks share one window. Every change goes through a Lua script,
which Redis runs to completion before serving any other client:

1. remove entries whose score is at or before *now − window*;
2. count what is left;
3. (`attempt` / `try_reserve`) if the count has reached the limit, return
   "refused" and record nothing; otherwise add an entry and return "allowed";
4. set the key to expire one window after the last entry.

Because the count and the insert are one script, two requests arriving
together cannot both take the last slot — there is no gap between checking
and recording. Each entry's member is 128 random bits generated per request,
so requests with the same timestamp are separate entries; a member derived
from the timestamp would let one overwrite another and undercount.

A refused request is not recorded, so being refused does not extend the
window. When it refuses, the script also returns *oldest entry + window −
now* (server clock): the earliest moment a slot frees up. The routes send it
as `Retry-After`, rounded up to whole seconds, minimum 1. `record_failure`
uses a second script that adds unconditionally (the failure has already
happened); `is_limited` uses a third that prunes and counts. `release`
is a single `ZREM` of one member — the token `try_reserve` returned — so it
removes that reservation and nothing else.

The in-memory fallback implements the same window (`_MemoryWindow`), with
each operation atomic under a lock; its entries carry a random token too, so
`release` and `Retry-After` behave identically.

### 22.3 Keys and logs

- A key is `<prefix>:<policy>:<HMAC-SHA256(SECRET_KEY, identifier)>`
  (prefix `qj:rl`). IP addresses, usernames and user ids never appear in
  Redis. Rotating `SECRET_KEY` abandons the existing counters (they expire
  within one window).
- The limiter never logs an identifier, the Redis URL, or the text of a
  Redis error (which can contain the host); it logs the policy name and the
  error's class name.
- Nothing but timestamps and random members is stored. No password, token or
  session value goes to Redis.

### 22.4 Configuration and Redis security

| Variable | Default | Meaning |
| --- | --- | --- |
| `REDIS_URL` | unset | `redis://`, `rediss://` (TLS) or `unix://`. Any other scheme, a missing host or a non-numeric port is refused at startup, without echoing the value. **Required by `ProductionConfig`** unless `TAVORA_SINGLE_PROCESS=1` (the restaurant install: one server process, so its memory is the shared store). |
| `REDIS_SOCKET_TIMEOUT_MS` | `200` | Connect and read timeout, 50–2000. |

Credentials in the URL are supported but not required, because a
private-network deployment may authenticate another way. What the deployment
must provide:

- **Private access only.** Bind Redis to `127.0.0.1`, a Unix socket, or a
  private interface, and firewall the port. It must not be reachable from
  the restaurant LAN's customer devices or the internet.
- **Authentication** whenever Redis is reachable over a network rather than
  only from the same host: `requirepass`, or preferably an ACL user limited
  to the `qj:rl:*` keys and the commands the limiter uses (`EVALSHA`,
  `EVAL`, `SCRIPT`, `DEL`, `ZADD`, `ZCARD`, `ZRANGE`, `ZREM`,
  `ZREMRANGEBYSCORE`, `PEXPIRE`, `TIME`, plus whatever the client sends when
  it connects). That command
  list is read from the code and has not been tested against a restricted
  ACL user; verify it on the deployed Redis before relying on it.
- **TLS** (`rediss://`) whenever traffic leaves the host.
- **Secret handling.** `REDIS_URL` may contain a password: keep it in the
  same protected environment file as `SECRET_KEY` and `DATABASE_URL`, never
  in the repository.
- **No persistence needed.** Losing the data only forgets current counters.
- Installation: `pip install -r requirements.txt` installs the client
  (`redis==8.1.0`); install Redis server 7.x from the distribution, start it
  before the application (`systemctl enable --now redis-server` on Ubuntu),
  and set `REDIS_URL`. The application does not connect at startup; the first
  rate-limited request does. No Ubuntu installation has been performed or
  tested as part of S1-A.

### 22.5 The login check-then-record boundary

**Finding (S1-A).** Until S1-B the login view checked and recorded in two
steps with the password check between them — `is_limited(key)`, then
`authenticate_user(...)` (Argon2, tens of milliseconds or more), then
`record_failure(key)` if the password was wrong. Each step was atomic; the
sequence was not. Every request that passed the check before the fifth
failure was recorded got its password checked, so an attacker got 5 guesses
plus one per request already in flight (bounded by the server's concurrency).
`tests/test_ratelimit.py::test_two_step_login_check_lets_concurrent_attempts_overshoot`
and its Redis equivalent still pin that behaviour *of the two-step API*,
which remains in the module but is no longer used by any route.

**S1-B: reserve, then resolve.** `app/routes/auth.py` and the password-change
view in `app/routes/account.py` now do:

1. `decision = limiter.try_reserve(key)` — one atomic script: if fewer than
   *limit* entries are in the window, record this attempt now (as a failure)
   and allow it; otherwise refuse → 429 with `Retry-After`, the password is
   not checked;
2. verify the secret (`authenticate_user` / `change_password`);
3. resolve, exactly once:

| Outcome | Action | Effect |
| --- | --- | --- |
| Wrong password / wrong current password | nothing | the reservation *is* the recorded failure — one attempt consumed, as before |
| Correct password (login success; also pending-staff and wrong-portal refusals, which need the right password) | `reset(key)` | the key is cleared, as it always was; the reservation does not consume a slot |
| No verdict: an exception, or (password change) a rejected *new* password with a correct current one | `release(key, decision.token)` | removes this reservation only; other entries (other attempts, failed or in flight) are untouched |

Why this preserves the policy: still 5 failed attempts per 15 minutes per
`<ip>:<normalized username>` (login) or per account (password change); a
success still resets the count; non-failures still are not counted. What it
adds is that an attempt holds its slot *while it is being checked*.

What that bounds, precisely:

- **While Redis is healthy,** reservations are atomic in the shared store,
  so concurrent requests for one key — from any number of workers — cannot
  have more than 5 unresolved-or-failed attempts in the window at once, and
  so cannot get more than 5 wrong passwords checked between successes.
- **A correct password resets the key** (as it always has), which starts a
  fresh allowance. That needs the correct password, so it is not a way
  around the limit for someone who lacks it.
- **During a Redis outage there is no global bound.** Each worker reserves
  in its own memory, so up to 5 attempts per worker per window, and the
  counts start afresh when the outage begins and again when Redis returns
  (§22.6). Do not rely on this as a cross-worker limit.
- **A release after an exception** withdraws the attempt; the only exception
  that can follow an actual password comparison is in the rehash branch of
  `authenticate_user`, which runs only with the correct password.
- **Timeouts over-count, never under-count.** If Redis ran the reservation
  but its reply was lost to the socket timeout, the limiter falls back to a
  local reservation with a different token; the Redis entry stays and counts
  as a failure until it leaves the window, even if this attempt later
  succeeds during the outage or is released. This errs towards refusing.
- **Every reservation expires on its own** after the window (15 minutes),
  whether it was resolved or not.
- The key is per `<ip>:<username>`; usernames outside `USERNAME_PATTERN`
  are refused without a lookup (`authenticate_user`), so accent or other
  spelling variants that MySQL's accent-insensitive collation would match
  to an account cannot be used to multiply the allowance
  (`tests/test_mysql_username_collation.py`).

Behaviour to be aware of (accepted, and tested):

- With 4 failures on record, two simultaneous attempts: the first is
  checked, the second gets 429 — even if its password was right — because
  the first holds the last slot. Before S1-B both would have been checked.
  The second user retries after `Retry-After`, or immediately if the first
  turns out correct (its `reset` frees the key).
- A success resets the whole key, including other attempts in flight from
  the same IP + username at that moment. That is the pre-existing "success
  resets" semantic; it requires the correct password, so it gives an
  attacker nothing.
- **Crash safety.** If a worker dies between reserving and resolving, the
  reservation is an ordinary entry: it leaves the window 15 minutes later
  and the key expires with it. It costs that user at most one slot for one
  window; it can never lock anyone out permanently. Tested in memory (fake
  clock) and on Redis (1-second window).
- `release` is attempted in both stores; releasing an entry that is not
  there is a no-op. A reservation made in Redis cannot be released while
  Redis is unreachable: it stays counted until it leaves the window.
- `LOGIN_RATE_LIMITED` audit rows are written for every refused attempt, as
  before.

Tests: `tests/test_ratelimit_routes.py` (an attempt in flight holds its slot,
success frees it, an error releases it, an unresolved reservation expires,
`release` withdraws only its own entry, staff/admin portals unchanged) and
`tests/test_ratelimit_redis.py` (20 concurrent reservations across 4 Redis
clients admit exactly the one free slot; a second worker sees an in-flight
login's reservation; release and expiry on a real server).

### 22.6 Redis outage

A Redis call that fails or exceeds the socket timeout does not fail the
request and does not switch limiting off:

- The limiter uses the in-memory window for that call, and stops trying
  Redis for 5 seconds (so an outage costs one timeout every 5 seconds per
  worker, not one per request). The client makes a single attempt per call,
  with no retries.
- It logs a WARNING to the security log, at most once per 60 seconds per
  policy per worker: `rate limiting degraded: policy=<name> shared store
  unavailable (<ErrorClass>); using per-process in-memory limits -- limits
  are NOT shared across workers`. When Redis answers again it logs
  `rate limiting restored` once.
- `rate_limit_status()` reports this process's view: `backend`
  (`redis`/`memory`), `shared`, `degraded`, `degraded_since`, `last_error`.
  Every `attempt`/`try_reserve` result carries `shared`, which is `True`
  only when Redis made that decision.

For the routes (S1-B) this means: logins, checkouts, bookings and the rest
keep working during an outage, still limited — by each worker's local count —
and never unlimited. Tested through the routes with a switchable stand-in
store and against real Redis with the connection forced to fail.

**What degraded means — limitations to plan for:**

- Each worker enforces the limit separately, so the effective limit is up to
  *limit × workers*.
- Counters are not carried across the switch. When an outage starts, each
  worker starts from zero; when Redis returns, it resumes from whatever
  Redis still holds and the in-memory counts are no longer consulted. An
  attacker who can make Redis unavailable gains a fresh allowance.
- A worker restart during an outage clears that worker's counters.
- The status is per process. Nothing aggregates it or raises an alert:
  detection today means reading the WARNING lines in `logs/security.log`.
  Alerting belongs to monitoring (`docs/PRODUCTION_READINESS.md` D9).
- A Redis that is slow but under the timeout delays each limited request by
  up to the timeout.
- A Redis that is slow *beyond* the timeout may still have executed the
  call: the entry is then recorded in Redis and, for that request, also in
  the worker's memory. That over-counts (towards refusing), never
  under-counts; the extra entry leaves the window on schedule.

### 22.7 Tests

- `tests/test_ratelimit.py` (60, no Redis needed): the in-memory window and
  its boundary, both limiter types, the unchanged login and password-change
  policies (the latter now on the shared backend), `_attempts`
  compatibility, the two-step overshoot and `try_reserve`, fallback, retry
  spacing, warning throttling, recovery, no URL or identifier in logs or
  keys, an unreachable Redis handled within the timeout, `REDIS_URL`
  validation and the production requirement.
- `tests/test_ratelimit_routes.py` (41, no Redis needed; S1-B): every route
  in §22.9 — threshold, 429 + `Retry-After`, keying (IP vs. customer id,
  normalized username, independent IPs/customers, rotating usernames,
  spoofed `X-Forwarded-For` ignored), no side effects on 429 (no order,
  order item, payment, ledger entry, stock movement, reservation, consumed
  code, audit row; cart kept; model not invoked), unchanged success,
  validation, single-use/expired-code, active-reservation-cap and
  graceful-degradation behaviour, authorization before counting, JSON 429
  for API clients, login/password-change reservation semantics, outage →
  local fallback → recovery through the routes with one throttled warning
  and nothing sensitive logged, and `RATE_LIMITS` validation.
- `tests/test_ratelimit_redis.py` (23, needs `TEST_REDIS_URL`): S1-A's 14
  (limits, sliding and key expiry, unique members, atomicity across 8
  clients, shared counters, the login route through Redis, mid-flight loss
  and recovery) plus S1-B's 9: `Retry-After` from the server clock,
  `release` removes exactly one member, an unresolved reservation expires,
  concurrent reservations across clients, every customer route and both IP
  routes counted in Redis under HMAC keys and seen by a second worker,
  password-change release semantics, an in-flight login visible to another
  worker, and route-level outage/recovery.
- CI: the `test-redis` job runs all three files against a `redis:7.4`
  service and fails unless exactly 23 Redis tests ran and passed. The SQLite
  and MySQL jobs run the same files without Redis (the Redis file skips
  there).

**Verification status.** See `docs/STATUS.md` "S1 — shared rate limiting".
S1-A's Redis tests passed against real `redis:7.4` in CI. S1-B's have been
run locally only against a `fakeredis` TCP server — not a Redis server, and
not counted as evidence — and need the CI `test-redis` job before S1-B is
considered verified.

### 22.8 Not in S1-B

- No global middleware: only the seven routes in §22.9 are limited.
- No premium/quota system for AI explanations — that is a separate product
  feature.
- No audit event for the new 429s (only login has `LOGIN_RATE_LIMITED`);
  adding events was out of scope and could need a migration.
- No alerting on degraded mode (`docs/PRODUCTION_READINESS.md` D9).

### 22.9 Protected routes (S1-B)

| Route | Policy (`RATE_LIMITS`) | Identifier | Counts | On refusal |
| --- | --- | --- | --- | --- |
| `POST /login`, `/login/staff`, `/login/admin` | `login` 5 / 15 min | `<client IP>:<username, trimmed + lowercased>` | failed attempts (reserve → resolve, §22.5) | login page, flash, 429, `Retry-After`, `LOGIN_RATE_LIMITED` audit row |
| `POST /account/password` | `password_change` 5 / 15 min | `password-change:<session user id>` | wrong current passwords (reserve → resolve) | form page, flash, 429, `Retry-After` |
| `POST /register` | `registration` 10 / 60 min | client IP | every submission, valid or not | form page, flash, 429, `Retry-After`; no account created |
| `POST /account/setup` | `account_setup` 10 / 15 min | client IP | every submission | form page, flash, 429, `Retry-After`; code not looked up or consumed |
| `POST /checkout` | `checkout` 8 / 5 min | session customer id | every submission | error page or JSON 429, `Retry-After`; no service call, cart kept |
| `POST /reservations` | `reservation` 10 / 5 min | session customer id | every submission | error page or JSON 429, `Retry-After`; no service call |
| `GET /recommendations/explain` | `ai_explanation` 4 / min | session customer id | every request | error page or JSON 429, `Retry-After`; no recommendation query, no inference |

Design points:

- **Order of checks.** Authentication/authorization decorators
  (`@login_required`, `@customer_required`) and global CSRF run first; an
  unauthenticated or wrong-role request is refused without being counted
  and cannot consume a customer's allowance. GET form pages are not counted.
- **IP, not submitted identity,** for registration and account setup:
  rotating usernames, emails or codes does not reset the count, and nobody
  can exhaust another person's allowance by naming them. The IP is
  `request.remote_addr`, i.e. what `ProxyFix` with `TRUSTED_PROXY_COUNT`
  (unchanged, default 0) yields — a client-supplied `X-Forwarded-For` is
  ignored unless a trusted proxy is configured (tested). Customers behind
  one NAT share the IP allowance; 10 sign-ups per hour per IP is the
  trade-off accepted for the pilot.
- **Customer id from the session,** never from the request, for the three
  customer routes and password change.
- **Separate from business rules.** The checkout limiter does not replace
  validation, stock locking or the payment ledger; the reservation limiter
  is independent of `RESERVATION_ACTIVE_LIMIT` (still enforced under its
  row lock, tested). They only bound how often those paths can be entered.
- **Responses.** Fixed, non-sensitive sentences; nothing about the store,
  keys or counts. Form routes keep the login convention (re-render with a
  flash message); the others use `render_error` (HTML error page, or JSON
  `{"error": {"status": 429, "message": ...}}` for API clients). Handled by
  `with_retry_after` / `render_rate_limited` in `app/utils/errors.py`.

## 23. Local installation identity (O1)

- **What it is.** `organizations`, `branches` and the singleton
  `installation` table (`app/models/installation.py`, migration
  `4c7e2a9f1b38`) give this database a persistent local identity: one
  organization, one branch and one installation, each with a random UUID
  (`uuid4`) generated locally, once, when the row is inserted. No network
  call is involved.
- **Not a secret, not a credential.** The UUIDs and names are identifiers
  only. Nothing authenticates or authorizes with them, and no request input
  is compared against them; `flask installation show` prints them freely.
  A future HQ link must not treat possession of a `public_id` as proof of
  anything.
- **No change to access control.** O1 changes no route, role, user or
  authorization rule and designates no Organization Owner; existing admins
  and staff keep exactly their current access. No license is enforced.
- **Integrity.** `get_installation()` (`app/services/installation.py`) and
  the CLI only read. They never create, repair or replace an identity:
  missing, duplicated, mislinked or malformed records raise
  `InstallationIdentityError` for an operator to resolve (normally by
  restoring a backup). `public_id` protection is partial and ORM-level
  only: direct ORM attribute assignment and `session.merge()` are blocked,
  but bulk ORM updates (`Query.update()`, `session.execute(sa.update(...))`,
  `bulk_update_mappings()`) and raw SQL can change it, and the database
  does not enforce immutability. Reads validate the format only, so such a
  change would not be detected. Deleting a referenced organization or
  branch is refused by `ON DELETE RESTRICT`.
- **Backups.** The identity is included in every backup and restored
  exactly; it is as sensitive as the rest of the dump, no more.
- **`hq_id`** (nullable, unique) is reserved for a future HQ-issued id.
  Nothing writes it in O1.

## 24. Organization membership and branch assignment (O2)

- **Membership is not access.** `organization_memberships` and
  `branch_assignments` record who belongs to the organization and which
  branch they are assigned to. Nothing in `app/utils/authorization.py`, the
  login route or `require_role` reads them: sign-in and every permission
  still depend only on `users.role`, `is_active` and `staff_approved`.
  Revoking a membership or assignment therefore does **not** end sessions
  or remove access; a test pins this boundary until O3 changes it on
  purpose. To remove someone's access today, deactivate the account, as
  before.
- **No new way in.** O2 adds no route, form or write command. The service
  functions are called only by the account-creation paths
  (`create_admin`, `invite_staff`, `seed_demo.py`), which already require
  the CLI or an authenticated admin. When an acting account is passed, the
  service requires an active administrator.
- **Integrity in the database, not just the code.** Composite foreign keys
  (`(membership_id, organization_id)`, `(branch_id, organization_id)`) make
  a cross-organization assignment impossible; unique keys stop duplicate
  memberships and assignments (a lost race surfaces as a clean error);
  CHECKs keep `status` to `active`/`revoked` and in step with `revoked_at`;
  RESTRICT keeps referenced users, memberships, branches and organizations
  from being deleted.
- **Atomic and audited.** Every change commits with its
  `membership_*`/`branch_assignment_*` audit rows or not at all -- any
  exception, including a failed audit write, rolls the whole change back.
  Account creation and enrollment are one transaction. Audit metadata holds
  ids only.
- **Transaction ownership (limitation).** The public service functions
  (`add_member`, `assign_branch`, `revoke_membership`,
  `reinstate_membership`, `revoke_assignment`, `reinstate_assignment`) own
  the whole session transaction, not just the organization rows: a success
  commits *all* pending session work, and a refusal, an error or a no-op
  rolls *all* of it back. A caller with unrelated uncommitted changes would
  have them committed early or silently discarded, so callers must commit
  their own work first or use a separate clean session. This matches the
  existing `set_active`/`commit_with` behaviour and is not enforced yet; no
  caller is exposed today, because nothing calls these functions. The
  account-creation helper `enroll_new_account` is the exception: it never
  commits or rolls back, and its caller commits the account and its
  enrollment together.
- **Customers are never members**, enforced by the service (a CHECK cannot
  see `users.role`); `flask organization members` reports any that appear
  by other means.
- **Missing identity fails closed:** without a valid O1 installation
  identity, account creation and the service refuse instead of creating an
  account outside the organization.
- **Offline.** Everything is local; no network call, no HQ id.
- **Workforce eligibility (approved policy, 2026-11-14).** `staff_approved`
  applies to STAFF only: an active STAFF account is eligible once approved
  and never while pending; an active ADMIN is eligible whatever
  `staff_approved` says (`flask create-admin` leaves it false for every
  admin); an inactive STAFF or ADMIN account never is; customers are never
  members and hold no workforce permission. This is the rule
  `get_current_user` and `AuthContext.is_eligible` already apply.
- **Stored roles grant nothing (O3.3).** `organization_memberships.organization_role`
  (`owner`/`admin`) and `branch_assignments.branch_role` (`manager`/`staff`)
  record the approved O3 roles, derived from `users.role` by a fixed rule.
  The role grant maps are empty and no check reads the columns, so neither
  storing a role nor changing one by hand changes anyone's access;
  eligibility is always computed from the live account. Nothing writes
  `owner` or `manager`; `check_consistency` reports an owner or a role that
  does not match the account.
- **Every membership requires a branch assignment row,** whatever its
  status or role. The O3.3 migration validates the O2 data before any DDL
  -- with LEFT JOINs, so orphan rows cannot drop out of a join -- and
  refuses inconsistent or orphaned records instead of repairing them; it
  inserts, deletes and reactivates nothing. Recovery is a documented manual
  procedure (`docs/DATABASE_SETUP_GUIDE.md` §11.1), never an automatic
  repair.
