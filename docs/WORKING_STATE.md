# Working state

**Last updated:** 2026-12-11
**Read this first; update it at the end of every session.**

## Where things stand

The restaurant app (RMS v1) is feature-complete for its approved scope.
The current work makes it installable in a restaurant, links each branch to
HQ, and grows the AI assistant.

### Git

| Repo | Branch | Pushed? |
|---|---|---|
| QuickJunction | `main` | Yes, everything up to `75eb2b3` (pushed 2026-12-08). CI run 48098058627 was started for it |
| TavoraHQ | `main` | No remote yet: `8f1d6c2`, `b2bd02a` |

**CI (checked 2026-12-11):** run 48098157992 on `fc24cb6`: SQLite, Redis and
pip-audit green; MySQL hit the 45-min job timeout at 87% with **no failures**
(the suite roughly doubled: SQLite 7 -> 14 min, MySQL 22 -> ~50 min). The MySQL
timeout in `.github/workflows/ci.yml` is now 75 min (uncommitted). Once pushed,
confirm `test-mysql` goes green, including migration `d5f1a8c3e297`.

## Done in the 2026-12-08 session

1. **Committed the backlog.** About 3 weeks of uncommitted DC1–DC17 work,
   the UI redesign and the TAVORA rebrand went in as `f5c1d7e` and were pushed.
2. **Restaurant install** (`3585789`)
   - `tavora_server.py`: runs the app with waitress on 127.0.0.1, opens the browser, starts the HQ heartbeat.
   - `setup.ps1` with `APP_ENV=production` in `.env`:
     - no demo data; offers `create-admin`;
     - installs the Cloudflare Tunnel service when `CLOUDFLARE_TUNNEL_TOKEN` is set;
     - adds Desktop and Startup shortcuts.
   - Other devices (staff phones, POS tablet, kitchen screen) connect over HTTPS through the Cloudflare Tunnel (decided with the user).
   - `ProductionConfig` allows no Redis only when `TAVORA_SINGLE_PROCESS=1`, which the launcher sets.
3. **HQ v1** (TavoraHQ repo)
   - Dashboard behind HTTP Basic auth: branches online/offline, version, database revision, last contact.
   - Branches send a heartbeat every 60 s (`app/services/hq_heartbeat.py`) with identity and version only.
   - CLI: `add-branch`, `rotate-token`, `revoke-branch`, `hash-password`.
4. **AI assistant** (`35ad590` + HQ `b2bd02a`)
   - HQ holds the only Gemini key. A branch with `HQ_URL`/`HQ_TOKEN` set and no `GEMINI_API_KEY` sends its requests to HQ (`POST /api/v1/ai/generate`).
   - HQ applies a per-branch monthly limit (`set-ai-limit`; 0 = off) and records usage counts only.
   - Saved chat per account: `ai_chat_messages`, migration `d5f1a8c3e297` (new head); capped at 40 messages; "New chat" deletes it.
   - Period picker (today, 7/30/90 days, this month) with previous-period comparison and payments by method.
   - Suggested starter questions; redirect after asking (POST-redirect-GET).
   - Branch Managers can use the assistant: `ai.use` is now branch-scoped, Manager holds 15 permissions and is denied 12. The pins were updated.
5. **CI fix** (`ffb5cbd`): the upgrade-safety collision tests now run only against a SQLite source database.

**Tests:** RMS full suite green locally after these changes; HQ 23/23; an
end-to-end run (branch → HQ → stubbed Google) passed.

## Next steps (in order)

0. **Ask the user first:**
   - Start the installable-app plan below with step A (Windows service) and step B (first-run setup page)?
   - Is the restaurants' internet reliable? This decides whether to build step F, offline network access.

1. **Commit and push the CI timeout change, then confirm `test-mysql` is green.** If it fails, fix it first. If the suite keeps growing, consider splitting the MySQL job.
2. **Real Gemini call:** none has been made. Set `GEMINI_API_KEY` and `GEMINI_MODEL` in HQ's `.env`. The RMS default `gemini-2.0-flash` may be retired; choose a current model.
3. **Deploy HQ:**
   - a server behind HTTPS (Cloudflare Tunnel to port 8000);
   - create a GitHub remote for TavoraHQ (ask first).
4. **Pilot install:** run `setup.bat` with `APP_ENV=production` on a real PC. The shortcut and tunnel steps of `setup.ps1` have never been executed.
5. **Update the docs:**
   - record the Manager AI access and the saved-chat decision in `docs/DECISIONS_PENDING.md` (D-AI-01, D-AI-04);
   - update `docs/STATUS.md` with the HQ link.

## Plan: a real installable application (proposed 2026-12-08, not started)

**Goal:** the owner installs TAVORA once. It runs by itself, opens in a
browser for every role, and is managed from HQ. Recommended order:
**A → B → C → D**, then E, then G one feature at a time. Estimates are guesses.

| Step | What | How | Effort |
|---|---|---|---|
| A | Windows service instead of a shortcut | Wrap `tavora_server.py` with WinSW; start on boot; restart on crash. The Desktop icon only opens Edge in app mode (`msedge --app=http://localhost:5000`). Drop the Startup-folder shortcut. | ~1 day |
| B | First-run setup page in the browser | Asks for restaurant name, owner account, receipt paper width, HQ link (HQ_URL/HQ_TOKEN) and tunnel token. Reachable only from 127.0.0.1 and only while no Owner/Admin exists, which keeps today's rule that owner creation is never possible remotely. Replaces the console prompts in `setup.ps1`. | ~2 days |
| C | One installer, `TAVORA-Setup.exe` | Inno Setup. Bundle a private copy of Python plus prebuilt packages (not PyInstaller: scikit-learn and antivirus trouble). Install MySQL silently with its own installer. Include an uninstaller. Python 3.10/3.11 only (numpy 1.24.3 pin). | ~3–4 days |
| D | Phones and tablets as apps | Web-app manifest and icons, so "Add to Home screen" gives a full-screen TAVORA icon. | ~1 day |
| E | Updates and backups through HQ | HQ publishes the latest version; the branch shows a banner; one click backs up, updates and migrates. A nightly scheduled backup reports "last backup OK" to HQ in the heartbeat. | ~3–4 days |
| F | Optional: devices working with the internet down | Also serve HTTPS on the restaurant network with a local certificate authority installed once on each device. Only if the user says the internet is unreliable. | ~2 days |
| G | Manage everything from HQ | Branches send data up; changes come down as requests the branch applies. HQ never controls a branch directly or writes money (`docs/HQ_HANDOFF.md`). Order: (1) sales summaries, per branch and combined; (2) push menu and prices; (3) create staff accounts from HQ; (4) turn branches on or off, which must never stop trading mid-service. Each needs a decision first: D-ORG-01/02/03 in `docs/DECISIONS_PENDING.md`. | ~2–5 days each |

## Open items and risks

- **D-POS-02**, the legally required receipt fields, is still the one pilot blocker. Only the user can answer it (IRD or an accountant).
- **D-INV-02**: whether "Rice" and "rice" are the same ingredient. Unanswered, and it must be decided before any SQLite→MySQL move.
- **No offline access for other devices.** When the internet is down the tunnel is down, so only the counter PC can reach TAVORA.
- **Old branch names.** Existing installs report as "Quick Junction" to HQ until the rename data migration, which needs owner approval.
- **HQ schema.** HQ uses `db.create_all()`, with no migrations. Add Flask-Migrate before the first schema change on a deployed HQ.
- **Saved chats are stored text.** The original design kept no prompt or answer text; saved chats now keep it locally, visible only to their owner.
- **Authorization.** O3 enforcement (AUTH-008) is still in shadow mode and waiting for a review of real traffic.

## Where the detail is

- Pilot readiness, by group: `docs/RMS_FINAL_REMAINING_WORK.md`
- HQ design rules: `docs/HQ_HANDOFF.md`
- Open decisions: `docs/DECISIONS_PENDING.md`
- Known issues: `docs/STATUS.md`
- HQ setup: `D:\Projects\TavoraHQ\README.md`
