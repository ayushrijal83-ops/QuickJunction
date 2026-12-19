# Administrator and owner guide

## Accounts and roles

- **Owner** (one per organization): everything, including handing ownership
  on. Created at first-run; moved only on the server with
  `flask owner transfer|recover` (needs a reason, recorded).
- **Admin**: everything except ownership. Created only on the server:
  `runtime\python\python.exe -m flask --app run.py create-admin`.
- **Branch Manager** and **Staff**: invited from **Admin > Accounts >
  Invite**. The invitee sets their own password with a one-time code (valid
  72 hours). Staff accounts awaiting approval are listed under
  **Admin > Staff**. (Self-registration on the website creates customer
  accounts only.)

The role table is in `STAFF_GUIDE.md`. Permissions are enforced on every
request from the account's organization or branch membership, not from
anything the browser sends.

**Accounts > (person)**: reset password (gives a one-time code), deactivate
or reactivate, change role. Deactivation takes effect on that person's next
click, on every device. Signing out signs an account out everywhere.

## Settings

| Page | What |
|---|---|
| Settings (pricing) | Tax rate and the staff discount cap |
| Settings > Restaurant | Name, contact details, language, **receipt paper width**, logo |
| Settings > Reservations | Opening times and booking rules |
| Tables, Menu, Categories, Inventory | The restaurant's own data |

## Reports and records

**Reports**: sales by day/period, payments by method, operations, inventory.
**Payments**: every ledger entry. **Audit log**: who did what and when
(logins, payments, refunds, account and settings changes). Audit rows have a
retention policy: `flask audit retention`.

## Dashboard warnings

- **Backups** (red): the nightly backup failed or has not run; see
  `BACKUP_AND_RECOVERY.md`.
- Staff accounts pending approval.

## AI business assistant (optional)

**Admin > Assistant** answers questions about the restaurant's figures. It is
off unless `AI_ENABLED=true` and the branch is linked to HQ (`HQ_URL`,
`HQ_TOKEN`), which holds the Gemini key and the monthly limit; a branch
stores no AI key. What is sent: your question and summary figures for the
chosen period (sales totals, payments by method, counts), never passwords,
tokens or payment card data. If HQ, Google or the internet is unavailable the
page says so and nothing else is affected. Owner, Admin and Branch Manager
can use it. Saved chats are visible only to the account that wrote them;
**New chat** deletes the conversation.

Model and limits: set on HQ (`GEMINI_MODEL`, `flask set-ai-limit`); see the
HQ README.

## Linking to TAVORA HQ (optional)

Put `HQ_URL=https://...` and `HQ_TOKEN=...` (issued by HQ's
`flask add-branch`) in `.env` and restart the service. The branch then sends
a heartbeat every minute: its identity, app version, database revision and
backup health. No orders, customers, staff or money leave the restaurant.
HQ never connects to the branch.
