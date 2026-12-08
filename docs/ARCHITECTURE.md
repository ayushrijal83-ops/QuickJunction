# Architecture — Milestone 09

> **Historical design document (INT-005, reviewed 2026-11-20).** This describes
> the architecture **as of Milestone 09**. It is deliberately not rewritten: the
> record of what was designed, and why, is its value.
>
> Two statements in it are no longer true of the system as a whole, and are
> corrected here rather than in place:
>
> * **"No LLM, no external API"** (the recommendation-engine section) described
>   the recommendation design, which is still true of *that* feature — it is
>   deterministic and uses no model. But the application does now contain a
>   **local Qwen model** (`app/services/local_llm.py`, offline, no key) for
>   explanations, and since DC8 a **cloud Gemini integration**
>   (`app/services/ai_provider.py`) for the Owner/Admin business assistant. See
>   `docs/AI.md` and the AI section of `docs/SECURITY.md`.
> * **The structural work since M09 is not described here**: the payment ledger
>   (M7.5.x) as the sole authoritative financial writer; the local
>   organization/branch/installation identity (O1); organization membership and
>   branch assignments (O2/O3); and membership-based authorization — the
>   permission catalogue, the role policy and the single `app/services/access.py`
>   entry point that routes and services both authorize through (AUTH-006–019).
>
> For the current architecture, read `docs/STATUS.md` for the shape and
> `docs/MASTER_REQUIREMENTS_AND_DELIVERY_REGISTER.md` for what each part is
> required to do.


Status: foundation (M01), auth/authorization/CSRF/audit core (M02), the
menu data layer and menu-management surface (M03), cart, checkout, order
placement, and order history (M04), staff order management and the status
workflow (M05), customer preferences and the deterministic recommendation
engine (M06), plus local Qwen inference for recommendation *explanations*
(M07), a rebalanced dataset and V2 adapter (M07.1), and a Bootstrap UI with
verified MySQL operation (M08). No payment gateway exists yet.

**The LLM is not the source of truth.** It explains; the deterministic
engine decides. See "Local LLM" below and `docs/AI.md`.

## Shape

```
run.py / WSGI server
      │
      ▼
create_app(config_name)              app/__init__.py
      │
      ├── get_config() + validate()   config.py
      ├── configure_logging()         app/utils/logging.py
      ├── db.init_app() ─────────────┐
      ├── migrate.init_app()          │ app/extensions.py
      ├── csrf.init_app() ───────────┘
      ├── register_error_handlers()   app/utils/errors.py
      └── register_blueprints()       app/routes/
                                      │
                                      ▼
                                   MySQL
```

## Layers and the rule each one obeys

| Layer | Module | Rule |
| ----- | ------ | ---- |
| Configuration | `config.py` | Reads the environment. Imports nothing from `app`. Validates before the app is built. |
| Extensions | `app/extensions.py` | Unbound singletons (`db`, `migrate`). Imports nothing from `app`. |
| Factory | `app/__init__.py` | Wires everything. The only module that knows the assembly order. |
| Routes | `app/routes/` | Blueprints (+ `forms.py` WTForms definitions, `app/templates/` Jinja2 pages). Parse and validate the request, call a service, shape the response. No business rules, no queries. |
| Services | `app/services/` | Business rules and transactions. May use models and utilities. Never touches `flask.request`. |
| Models | `app/models/` | SQLAlchemy tables and relationships. No HTTP, no business rules. |
| Utilities | `app/utils/` | Logging, error handling, shared helpers. Bottom of the dependency order — imports nothing from routes or services. |

Dependencies point in one direction: `routes → services → models → extensions`.
Nothing points back up. This is what keeps the later AI and recommendation
modules callable from a CLI or a background job, not just from a request.

## Application factory

`create_app(config_name)` builds an isolated app per call. That is what lets
the test suite run development, testing and production configurations in the
same process, and what keeps global state out of the codebase.

Order is deliberate: **configuration is resolved and validated before any
extension is attached**, so a missing `SECRET_KEY` or `DATABASE_URL` fails at
startup, not at the first request.

## Configuration

Three classes in `config.py`, selected by `APP_ENV` or by the argument to
`create_app`:

| | `development` | `testing` | `production` |
| --- | --- | --- | --- |
| `DEBUG` | `True` | `False` | `False` (enforced) |
| `TESTING` | `False` | `True` | `False` (enforced) |
| Database | `DATABASE_URL` (MySQL) | in-memory SQLite | `DATABASE_URL`, MySQL required |
| `SESSION_COOKIE_SECURE` | `False` (plain-HTTP localhost) | `False` | `True` |
| Secret | from env | fixed placeholder | from env, ≥32 chars, non-placeholder |
| File logging | on | off | on |

`ProductionConfig.validate()` extends the base check and refuses to start on
a weak secret or a SQLite URI.

## Database

Flask-SQLAlchemy owns the engine; `SQLALCHEMY_DATABASE_URI` comes from
`DATABASE_URL`. Engine options set `pool_pre_ping` and a 280-second
`pool_recycle`, because MySQL closes idle connections and a recycled pool is
cheaper than a connection error in a request.

Alembic (`migrations/`) reads its URL from the live app config at runtime —
`migrations/alembic.ini` contains no credentials by design.

**Seven tables now**: `users`, `audit_logs` (M02); `categories`,
`menu_items`, `ingredients`, `menu_item_ingredients`, `customer_preferences`
(M03). Full entity/constraint/index documentation lives in
`docs/DATABASE.md`; `docs/SECURITY.md` covers the security reasoning.
`app/models/__init__.py` imports every model module so it lands in
`db.metadata` and appears in autogenerated migrations — a model that is
never imported here is silently missing from every migration.

Migration mechanics (`flask db upgrade` from empty → schema, `flask db
downgrade` → empty, re-`upgrade`) were verified against a scratch SQLite
database in both M02 and M03, because no local MySQL server has been
reachable at the time. **MySQL verification was completed in M08** against
MySQL 8.0.46 (constraints enforced, decimal money, foreign keys, indexes) —
see `docs/PROJECT_PROGRESS.md` for the observed results.

## Authentication and authorization

Session-based, not token-based: the session cookie holds two integers — the
user id and a session version — signed by `SECRET_KEY`.
`app/utils/authorization.py` re-loads the `User` row from the database on
every request rather than trusting anything cached in the session or sent by
the client, so a role change or deactivation takes effect on the user's next
request. Full reasoning in `docs/SECURITY.md` §3–4.

**Session revocation (M09).** Because the cookie is stateless, `session.clear()`
on logout could only clear the browser's own copy — a copy captured beforehand
kept authenticating (found in the M08 audit). `users.session_version` is the
server-side state that closes this: `login_user` stamps the session with it,
every request compares the two, and `logout_user` increments it, so all
sessions issued before a logout stop validating. It is a counter, not a token,
so nothing secret is stored in the cookie. See `docs/SECURITY.md` §6.

```
app/routes/auth.py      register / login / logout — parses the request,
                         calls the service, flashes a message, redirects
                         │
app/services/auth.py    register_user / authenticate_user — business
                         rules, no flask.request, no flask.session
                         │
app/utils/security.py   password hashing (Argon2id) and policy
app/utils/authorization.py   login_user / logout_user / login_required /
                              require_role — session ↔ User boundary
app/services/audit.py   record_event — the only writer of AuditLog rows,
                         also mirrors to the quickjunction.security logger
```

`app/routes/account.py` serves the role dashboard (`/account/`). The M02
probe endpoints (`/account/me`, `/account/staff`, `/account/admin`) were
removed in M2; tests use a test-only equivalent (`tests/conftest.py`).

## Menu data layer and menu management

```
app/routes/menu.py         GET /menu, GET /menu/<id> -- public, no login.
                            Every query goes through the two "public" service
                            functions below, which filter unconditionally;
                            there is no code path that reads a price or an
                            availability override from the request.
                            │
app/routes/admin_menu.py   /admin/categories/*, /admin/menu/* -- role-gated
                            (STAFF may view /admin/menu; everything that
                            writes is ADMIN only, enforced by require_role
                            on every route, not by hiding a link)
                            │
app/services/menu.py       create_category / update_category /
                            create_menu_item / update_menu_item /
                            sync_menu_item_ingredients / list_public_* /
                            get_public_menu_item -- validates (including
                            re-validating every enum against its allow-list,
                            since a raw POST can skip the <select>), mutates,
                            returns. No flask.request, no flask.session.
app/models/enums.py         SpiceLevel, DietaryType, Cuisine + enum_column(),
                             the shared CHECK-constraint column factory
```

Category and menu-item admin routes both follow the same shape as auth's
register/login: a WTForms form (`app/routes/forms.py`'s `CategoryForm`,
`MenuItemForm`) validates and re-renders with inline errors on failure; on
success the service call's return value drives which `AuditEvent` fires
(`app/routes/admin_menu.py`'s `_audit` helper), comparing the pre-call
snapshot (`was_active` / `was_available`, captured by the route before
calling the service) against the post-call state to decide between the
generic `*_updated` event and the more specific `*_deactivated` /
`*_availability_changed` one.

Ingredients have no standalone CRUD route: the menu-item form takes a
comma-separated ingredient list, and `sync_menu_item_ingredients()`
normalizes, find-or-creates, and links each name. This was a scope
decision, not an oversight — see the final Milestone 03 report.

## Cart, checkout, and order history (M04)

```
app/utils/cart.py          get_cart() / save_cart() / clear_cart() -- the
                            ONLY module that touches flask.session for the
                            cart. Stores a plain {menu_item_id: quantity}
                            dict in the signed session cookie -- no price,
                            no name, no total ever lives there.
                            │
app/routes/cart.py         GET /cart, POST /cart/add|update|remove|clear --
                            CSRF-protected (FlaskForm), reads/writes the
                            session via app/utils/cart.py, delegates all
                            validation to the service below.
                            │
app/services/cart.py       add_item / update_item / remove_item /
                            build_cart_view -- quantity bounds (1-20 per
                            item, 30 distinct items) and item availability,
                            re-checked against MenuItem on every call. Pure
                            functions: cart in, cart out, no flask import.
```

```
app/routes/orders.py       GET/POST /checkout, GET /orders, GET /orders/<id>
                            -- @login_required on every route. checkout_submit
                            calls the service, clears the session cart on
                            success, records the audit event, redirects to
                            the new order's detail page.
                            │
app/services/orders.py     checkout(user_id, cart) -- the financial trust
                            boundary (see docs/SECURITY.md). Re-resolves
                            every cart line against MenuItem, recomputes
                            every price server-side, and writes Order +
                            OrderItem in one transaction: commit or full
                            rollback, never a partial order.
                            list_orders_for_user / get_order_for_user --
                            both filter by user_id in the query itself, the
                            IDOR-safe way to answer "is this the caller's
                            order."
app/models/order.py        Order, OrderItem, OrderStatus
```

The cart never holds a price. `app/services/cart.py::build_cart_view`
resolves every line against the live `MenuItem` table (same
"active-category + available-item" filter as the public menu) on every
`GET /cart`, so a price change or a deactivation between "add to cart" and
"view cart" shows up immediately -- not just at checkout.

Checkout order of operations (`app/services/orders.py::checkout`): parse
the session cart -> reload every menu item from the database -> verify each
is still available -> verify each quantity is in bounds -> recompute every
unit price and line total -> sum subtotal/total -> write `Order` and its
`OrderItem` rows -> commit. Any failure at any step raises `CheckoutError`
before anything is written, or rolls back a partially-flushed transaction --
see docs/SECURITY.md for the full trust-boundary writeup.

`OrderStatus` already includes the full restaurant lifecycle (`pending`,
`confirmed`, `preparing`, `ready`, `completed`, `cancelled`). M04 only ever
wrote `pending`; M05 added the status-change endpoint on top of that
already-correct column, with no schema change to `orders` -- see below.

## Staff order management (M05)

```
app/routes/staff_orders.py   GET  /staff/orders            queue
                             GET  /staff/orders/<id>       detail
                             POST /staff/orders/<id>/status  transition
                              -- every route @require_role(STAFF, ADMIN),
                                 the same decorator the admin menu routes
                                 use. ADMIN shares this interface rather
                                 than getting a second one.
                              │
app/services/orders.py       ALLOWED_STATUS_TRANSITIONS / is_valid_transition
                              / allowed_next_statuses / list_orders_for_staff
                              / get_order_for_staff / update_order_status
                              / coerce_status
```

The status workflow is one dict, an explicit allow-list:

```
PENDING   -> CONFIRMED | CANCELLED
CONFIRMED -> PREPARING | CANCELLED
PREPARING -> READY     | CANCELLED
READY     -> COMPLETED
COMPLETED -> (terminal)
CANCELLED -> (terminal)
```

Anything absent from that table is rejected, which covers every backwards
step (`COMPLETED -> PREPARING`), every skip (`PENDING -> COMPLETED`), and a
same-status no-op. Cancellation is deliberately minimal: it is reachable
from the three pre-`READY` states and does nothing beyond setting the
status -- no refund, restock, or notification logic exists, and none was
built.

`allowed_next_statuses()` drives which buttons the detail template renders,
but that is presentation only: `update_order_status()` re-validates the
transition against the order's *real* current status on every POST, so a
stale page, a hand-crafted form, or a replayed request cannot produce a
transition the table forbids.

**Two distinct authorization models now coexist, on purpose.** Customer
order routes filter by `user_id` inside the query
(`get_order_for_user`) because ownership *is* the authorization. Staff
routes deliberately do not filter -- `get_order_for_staff` fetches any
order by primary key, because seeing every order is the job. The role
check in the decorator is what separates them, and it reads the role from
the freshly-loaded `User` row, never from the request.

A status change never touches money: it writes one column. Historical
prices stay in the `OrderItem` snapshots written at checkout and are never
recalculated from the current menu.

## Preferences and the recommendation engine (M06)

> **The recommendation engine is deterministic and does not use the Local
> Qwen model yet.** No LLM, no external API (OpenAI/Gemini/Anthropic/
> Ollama), no network access, no embeddings service, no vector database, no
> GPU. Everything below is TF-IDF and cosine similarity computed
> in-process. The same inputs always produce the same ranking.

```
app/routes/preferences.py     GET/POST /preferences    customer's own taste
                              GET      /recommendations ranked menu
                               -- both @login_required; the customer id comes
                                  from get_current_user(), never from a form
                                  field, query parameter, or header
                               │
app/services/preferences.py   get_preferences / update_preferences --
                               one row per customer, located BY user_id.
                               Re-validates every value against its enum.
                               │
app/services/recommendations.py  the engine (below)
```

### Feature representation

Each candidate menu item becomes one text document
(`build_item_document`): name, description, category name, cuisine,
`spice_<level>`, `diet_<type>`, and its ingredient names, lowercased.

Deliberately **excluded**: the price (TF-IDF is a bag-of-words model — it
would treat "349" as a token whose *magnitude* is meaningless, and price is
not a taste attribute) and the database id (carries no taste signal). The
structured attributes are prefixed (`spice_hot`, `diet_vegan`) so they form
their own tokens rather than colliding with words in the description.

The customer's preferences become a query document in the *same*
vocabulary (`build_preference_document`) — which is only possible because
`CustomerPreference` reuses `MenuItem`'s `Cuisine`/`SpiceLevel`/
`DietaryType` enums rather than defining parallel ones. That reuse, set up
back in M03, is what removes any need for a translation layer here.

### Scoring

1. **Candidate set** — available items in active categories (the same
   filter the public menu uses).
2. **Dietary hard filter** — applied *before* scoring, so nothing
   downstream can reintroduce a restricted item.
3. **TF-IDF** — `TfidfVectorizer` fits the candidate documents.
4. **Query vector** — the preference document, plus the history document
   scaled by `HISTORY_WEIGHT = 0.5` when history exists.
5. **Cosine similarity** against every candidate; sort descending, ties
   broken on item name so output is stable.

A raw cosine score is not an intuitive number for a customer, so
`Recommendation.match_label` maps it to Strong / Good / Fair / Suggested.

### Order history

Implemented. Only **`COMPLETED`** orders count — a pending or cancelled
order is not evidence anyone enjoyed anything. History is weighted at half
of stated preference, because what a customer *says* they want outranks
what they happened to order before.

History is filtered by the same dietary rule before it is used, so a
customer who has since gone vegetarian is not nudged back toward meat by
their own past orders. Even if that second filter were removed, the
candidate filter in step 2 would still make it impossible to *return* a
restricted item.

### Dietary safety rule

`_DIETARY_COMPATIBILITY` maps a stated preference to the menu dietary types
that may be shown:

| Customer states | May be shown |
| --- | --- |
| `vegan` | vegan |
| `vegetarian` | vegan, vegetarian |
| `eggetarian` | vegan, vegetarian, eggetarian |
| `non_vegetarian` | everything |
| *(nothing stated)* | everything |

`vegetarian` excludes `eggetarian` deliberately: in the cuisine this menu
targets, "vegetarian" conventionally excludes egg, and the stricter reading
is the safe one to be wrong about.

### Limitations

- Cold start: a customer with no preferences and no completed orders gets
  the available menu in name order at score 0.0, labelled "Suggested" —
  not a match claim the engine cannot support.
- TF-IDF is bag-of-words: it has no notion of "hot is closer to medium
  than to none". Spice matches exactly or not at all.
- The corpus is re-vectorised per request. Fine at this menu's scale
  (tens to low hundreds of items); it would need caching well before it
  became a real catalogue.
- Ingredients contribute only if an admin entered them.

### LLM boundary — implemented in M07

The Local Qwen model sits *beside* this engine, not inside it, exactly as
planned. See "Local LLM" below.

## Local LLM (M07)

```
app/services/recommendations.py     decides WHAT (authoritative)
            │  validated MenuItem rows
            ▼
app/routes/preferences.py::explain  builds ExplanationRequest from those rows
            │  facts only: name, cuisine, dietary, spice, match label
            ▼
app/services/local_llm.py           Qwen3-0.6B-Base, local, offline
            │
            ▼
        one or two sentences of prose  (or None)
```

`ExplanationRequest` is a frozen dataclass carrying **no price, no id, and
no availability flag**. The model is structurally incapable of restating a
price because it is never given one, and incapable of naming an unavailable
item because such items never survive the engine's candidate filter.

**Data flow is one-way.** `local_llm` imports no model, holds no database
session, and returns a string. There is no code path from model output back
into the database.

**Failure is a normal outcome.** Every entry point returns `None` instead of
raising — missing weights, missing dependency, slow CPU, corrupt adapter all
degrade to "AI explanation temporarily unavailable" while the deterministic
facts remain on the page. `/recommendations` does not call the model at all,
so the main page is unaffected either way.

**Offline by construction.** `HF_HUB_OFFLINE` / `TRANSFORMERS_OFFLINE` are
set before `transformers` is imported, and both the model and the adapter
load with `local_files_only=True`. There is no API key, endpoint, or HTTP
client anywhere in the module — asserted by `tests/test_llm.py::test_13`.

**Configuration, never request input.** `LLM_MODEL_PATH`,
`LLM_ADAPTER_PATH`, `LLM_MAX_NEW_TOKENS` and `LLM_ENABLED` come from
`config.py` / the environment. No function in the module accepts a path
argument, so there is nothing for a browser to influence.

Loading is lazy and process-wide (a module-level singleton behind a lock):
the 1.2 GB model is read once on first explanation, not per request, and
never at all in the test suite (`TestingConfig.LLM_ENABLED = False`).

Training is offline and never runs in the web process —
`training/train_lora.py` writes a LoRA adapter that the application loads
read-only. Dataset provenance is in `data/README.md`; measured timings,
what was actually trained, and the honest limitations are in `docs/AI.md`.

## Presentation: shells and the customer design system (M6.1)

`app/templates/base.html` picks one of three shells per request. Display
only; every route still checks the role itself.

| Shell | Who | Stylesheets | Theme |
| --- | --- | --- | --- |
| `site` | guests and customers | `app.css` + `site.css`, `body.qj-site` | fixed dark (Obsidian + Champagne), no toggle |
| `neutral` | `/login/staff`, `/login/admin`, `/account/setup` | `app.css` | operations light/dark (`theme.js` + toggle) |
| operations | signed-in staff and admin (sidebar) | `app.css` | operations light/dark (`theme.js` + toggle) |

**CSS architecture.** Plain CSS, no build step.

- `app.css` holds the shared components (cards, forms, food cards, status
  badges, empty states) and the operations styles. Components are written
  against semantic `--qj-*` tokens; their defaults are the operations
  palette.
- `site.css` is customer-only and loaded only in the `site` branch, with
  every rule scoped to `.qj-site`. It does four things:
  1. declares the locked palette as primitives (`--qj-obsidian`,
     `--qj-champagne`, `--qj-ivory`, `--qj-stone`, `--qj-terracotta` and so
     on);
  2. maps the semantic tokens onto them (`--qj-bg`, `--qj-surface`,
     `--qj-ink`, `--qj-muted`, `--qj-brand`, `--qj-on-brand`,
     `--qj-accent`, `--qj-line`, ...);
  3. adds spacing, type, radius, motion and touch-target scales;
  4. re-declares Bootstrap's `--bs-*` variables. Those are resolved on
     `:root` in `app.css`, so they would otherwise keep the operations
     values.

  Shared components restyle through the tokens. `site.css` only names a
  component where tokens are not enough: the customer nav, language
  switcher, bottom bar, footer, hero, food card and dish page.
- Both files are linked through the `asset()` template global
  (`app/utils/imagery.py`), which appends the file's modification time as
  `?v=`, so a changed stylesheet is never served stale from a browser cache.

**Customer shell.**
- The nav is mobile-first: brand, language switcher, cart and menu toggle
  stay in the bar at every width; only the page links and the account
  controls collapse below 992px.
- Below 576px a fixed bottom bar (Menu / Cart / Book / Account) sits inside
  the safe-area insets. The body reserves its height, so it never covers
  content.
- `partials/_site.html::hero()` is the single photo hero (`full`, `band`,
  `card`), with escaped text arguments. Its overlay is the only gradient in
  `site.css`; there is no backdrop blur.

**Language.** `<html lang="en">` on every page, because the interface is
English. `localized()` returns each string's language (`Text.lang`,
`Text.description_lang`), and templates mark translated menu text
`lang="ne"`. `site.css` turns off letter-spacing and uppercase for
`:lang(ne)` and gives Nepali body text a line height of at least 1.6.

**Accessibility.**
- `tests/test_m6_design.py` checks the declared token pairs against
  WCAG AA. Ivory on terracotta is 3.2:1, so accent fills use dark text.
- Focus ring: 3px champagne outline.
- Touch targets are at least 44px.
- There are rules for `prefers-reduced-motion`, `forced-colors` and print.

## HTTP surface

```
GET  /health                        ->  200  {"status": "ok"}
GET  /register                       ->  200  registration form (HTML)
POST /register                       ->  302 → /login on success, 200 + field errors otherwise
GET  /login                          ->  200  login form (HTML)
POST /login                           ->  302 → /account/ on success, 200/429 otherwise
POST /logout                          ->  302 → /login (CSRF-protected, login required)
GET  /account/                        ->  200  minimal authenticated landing page (HTML)

GET  /menu                            ->  200  active-category + available-item list (HTML), public
GET  /menu/<id>                       ->  200 or 404, public (404 hides "exists but unavailable")

GET  /admin/categories                ->  200, ADMIN only
GET/POST /admin/categories/create     ->  ADMIN only
GET/POST /admin/categories/<id>/edit  ->  ADMIN only
GET  /admin/menu                      ->  200, STAFF or ADMIN
GET/POST /admin/menu/create           ->  ADMIN only
GET/POST /admin/menu/<id>/edit        ->  ADMIN only

GET  /cart                            ->  200  cart contents + live prices (HTML), public (anonymous cart allowed)
POST /cart/add                        ->  302 → /cart, CSRF-protected
POST /cart/update                     ->  302 → /cart, CSRF-protected
POST /cart/remove                     ->  302 → /cart, CSRF-protected
POST /cart/clear                      ->  302 → /cart, CSRF-protected

GET  /checkout                        ->  200, login required
POST /checkout                        ->  302 → /orders/<id> on success, CSRF-protected, login required
GET  /orders                          ->  200  current user's own orders only, login required
GET  /orders/<id>                     ->  200 or 404 (ownership-checked, IDOR-safe), login required

GET  /staff/orders                    ->  200, STAFF or ADMIN (401 anonymous, 403 customer)
GET  /staff/orders/<id>               ->  200 or 404, STAFF or ADMIN
POST /staff/orders/<id>/status        ->  302, STAFF or ADMIN, CSRF-protected, transition-validated

GET  /preferences                     ->  200  own taste preferences (HTML), login required
POST /preferences                     ->  302 → /recommendations on success, 200 + errors otherwise, CSRF-protected
GET  /recommendations                 ->  200  ranked menu for the session's own user, login required
GET  /recommendations/explain         ->  200  top item + deterministic facts + local-LLM prose (or a notice), login required
```

`/health` still reports process liveness only — no version, no environment,
no database check. `/account/*` JSON endpoints never return `password_hash`
or any other credential (`docs/SECURITY.md`).

Error handlers return JSON for every status, including on every HTML route
in the app so far — a known simplification while the whole app is still
four forms; see `docs/SECURITY.md`.

## Room reserved for later work

These directories exist and are empty on purpose — no placeholder logic that
would have to be deleted later:

- ~~`ai/`~~ — **built in M07**, but as `app/services/local_llm.py` rather
  than a top-level `ai/` package: it is a service like any other, and the
  layering rule (routes → services → models) already had the right home for
  it. `ai/` remains an empty placeholder. One deviation from the sketch
  here: the model is loaded **lazily on first use**, not at process start,
  so an application that never serves an explanation never pays the 1.2 GB
  load — and the test suite never loads it at all.
- ~~`dataset/`~~ — the hand-authored dataset landed in `data/` (`raw/` +
  `processed/`) per the M07 brief; `dataset/` remains an empty placeholder.
- ~~`training/`~~ — **built in M07**: `training/train_lora.py`. Still kept
  out of the runtime dependency path; training never runs in the web
  process.
- `models/` — local weights. Git-ignored; holds `Qwen3-0.6B-Base` and the
  LoRA adapter produced by the training script.
- ~~The recommendation engine~~ — **built in M06**
  (`app/services/recommendations.py`), see the section above. One deviation
  from the plan sketched here: the vectoriser is fitted **per request**, not
  offline and loaded. At this menu's scale that is measurably cheap and
  avoids a build/deploy step plus a staleness problem; it is documented as a
  limitation to revisit if the catalogue grows.
- Payment gateway / online card processing -- explicitly out of scope for
  M04. `Order.status` starts and stays `pending`; no route accepts a
  payment method or a card detail anywhere in this codebase.
- Order cancellation beyond the minimal status transition -- no refund,
  restock, or customer-initiated cancellation exists.

Because services never import `flask.request`, all of the above stay
callable from a script, a scheduled job, or a test.
