# Updating, rolling back and uninstalling

## Update

1. Choose a quiet time; tell staff devices will pause for a few minutes.
2. Run the new `TAVORA-Setup.exe` on the server.
3. The setup stops the service, replaces program files, and the configurator
   **backs up the database before migrating** (it stops if that backup
   fails), applies migrations with the one-time migration account, restarts
   the service and checks `/health`.

Never replaced by an update: `.env`, `instance\` (certificates, logo, backup
status), `logs\`, the database, the backups and the key.

## Roll back

Migrations change the database, so rolling back is "previous program +
the backup taken just before the update":

1. `TavoraService.exe stop`.
2. Run the **previous** `TAVORA-Setup.exe` (keep the last one you installed).
   When the configurator asks for the root password, close the window
   instead: the older version must not run its migration step against the
   newer schema.
3. Restore the pre-update backup (the newest file in the backup folder from
   before the update) into the emptied database, as in
   `BACKUP_AND_RECOVERY.md` § "Disaster", steps 3–5.

Anything recorded between the update and the rollback is lost, so decide
quickly and note any sales taken in that window.

## Uninstall

Settings > Apps > *TAVORA Restaurant Management* > Uninstall. It removes the
program, the Windows service, the firewall rule and the backup task.

**It keeps all restaurant data:** the MySQL database and server, `.env`,
`instance\`, `logs\`, and `%ProgramData%\TAVORA` (backups and key).
Reinstalling picks them up again.

## Removing all data (deliberate, irreversible)

Only when the restaurant stops using TAVORA on this PC:

1. Take a final backup and copy it **and the key** somewhere safe; check you
   can read both.
2. Uninstall TAVORA as above.
3. Drop the database: `mysql -u root -p -e "DROP DATABASE quick_junction; DROP USER 'qj_user'@'127.0.0.1', 'qj_user'@'localhost', 'qj_migrator'@'127.0.0.1', 'qj_migrator'@'localhost';"`
4. Delete `C:\Program Files\TAVORA` and `%ProgramData%\TAVORA`.
5. Optionally uninstall MySQL Server from Settings > Apps.
6. Remove the TAVORA certificate from each device.

Record what was removed and when; financial records may have a legal
retention period (open question D-LEGAL-03 in `docs/DECISIONS_PENDING.md`).
