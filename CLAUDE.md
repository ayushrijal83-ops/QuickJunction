# TAVORA (formerly Quick Junction) — instructions for AI sessions

**Start here every session:** read `docs/WORKING_STATE.md`. It says what was
done last, what is in progress, and what comes next. Continue from its
"Next steps" unless the user asks for something else.

**End every session:** update `docs/WORKING_STATE.md` (date, what changed,
commits, test results, open items, next steps). Keep it short and current;
move finished detail out rather than letting it grow.

## Environment

- Windows. Use `.venv_new\Scripts\python` (the old `.venv` is corrupted).
- Run tests: `.venv_new\Scripts\python -m pytest -q -p no:cacheprovider`
  (full suite ~25 min; run the affected files first).
- No local Redis or MySQL here: real MySQL evidence comes only from the CI
  `test-mysql` job.
- In Bash heredocs backslashes get mangled: write scripts with a file, not `python - <<EOF`.

## Two repositories

- `D:\Projects\QuickJunction` — the restaurant app (TAVORA RMS), one install per branch.
- `D:\Projects\TavoraHQ` — HQ: branch dashboard and AI relay. Separate repo, no remote yet.

## Rules that are easy to break

- A restaurant must keep trading with no internet. Nothing HQ- or AI-related
  may sit in an order, payment, kitchen or login path.
- Branches call HQ; HQ never calls a branch. HQ never stores AI prompt or answer text.
- Many tests pin exact counts (permissions per role, route inventory, table
  list, migration head, CI guard counts). A deliberate change updates those pins
  and says why in a comment.
- Product decisions live in `docs/DECISIONS_PENDING.md`. Don't invent answers
  (for example, legally required receipt fields, D-POS-02).
- Commit only when asked, ending messages with the Co-Authored-By line. Don't push without asking.
