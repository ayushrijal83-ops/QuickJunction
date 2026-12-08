# Working state

**Last updated:** 2026-12-08
**Read this first; update it at the end of every session.**

## Where things stand

The restaurant app (RMS v1) is feature-complete for its approved scope.
The current work makes it installable in a restaurant, links each branch to
HQ, and grows the AI assistant.

### Git

| Repo | Branch | Pushed? |
|---|---|---|
| QuickJunction | `main` | Up to `f5c1d7e` (pushed). **Not pushed:** `3585789`, `ffb5cbd`, `35ad590`, plus the commit adding this file |
| TavoraHQ | `main` | No remote yet: `8f1d6c2`, `b2bd02a` |

CI on `f5c1d7e` (run 48085205551): SQLite, Redis and pip-audit green; **MySQL
red**, from 5 tests in `tests/test_mysql_upgrade_safety.py`. They are fixed in
`ffb5cbd` but not pushed, so `main` stays red until it is.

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

1. **Ask the user** whether to push the unpushed QuickJunction commits, then watch CI, especially `test-mysql`, which has never run migration `d5f1a8c3e297`.
2. **Real Gemini call:** none has been made. Set `GEMINI_API_KEY` and `GEMINI_MODEL` in HQ's `.env`. The RMS default `gemini-2.0-flash` may be retired; choose a current model.
3. **Deploy HQ:**
   - a server behind HTTPS (Cloudflare Tunnel to port 8000);
   - create a GitHub remote for TavoraHQ (ask first).
4. **Pilot install:** run `setup.bat` with `APP_ENV=production` on a real PC. The shortcut and tunnel steps of `setup.ps1` have never been executed.
5. **Update the docs:**
   - record the Manager AI access and the saved-chat decision in `docs/DECISIONS_PENDING.md` (D-AI-01, D-AI-04);
   - update `docs/STATUS.md` with the HQ link.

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
