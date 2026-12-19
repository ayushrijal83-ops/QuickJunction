# Troubleshooting

Logs are in `C:\Program Files\TAVORA\logs\`: `app.log` (application),
`security.log` (sign-ins, denials), `backup.log`, `install.log`, and
`service\` (the server's console output). They never contain passwords.

| Symptom | Likely cause | Fix |
|---|---|---|
| Nothing opens at `http://localhost:5000` | Service stopped or crashed | `services.msc` > *TAVORA Restaurant Server* > Start. If it stops again, read `logs\service\*.err.log` and `logs\app.log`. |
| Service starts then stops; log says database | MySQL not running, or `.env` `DATABASE_URL` wrong | `services.msc` > *MySQL80* > Start. Then run *Repair or reconfigure TAVORA*. |
| Log says `SECRET_KEY is weak` / `Production requires the MySQL DATABASE_URL` | `.env` edited by hand | Restore the line, or delete `.env` and run *Repair* (a new key signs everyone out). |
| Devices cannot connect; the server PC works | Firewall, network marked Public, or port 443 taken | `netsh advfirewall firewall show rule name="TAVORA (LAN)"`; set the network to Private; check `logs\app.log` for "LAN access could not start" and set `TAVORA_HTTPS_PORT=8443` in `.env`, update the firewall rule, restart. |
| Device shows a certificate warning | CA not installed on it, or the server PC was replaced | Install the CA again (`LAN_AND_OFFLINE.md`). After a server replacement also clear the browser's data for the server address (HSTS remembers the old certificate). |
| Device found the server yesterday, not today | The server's address changed | Give the server a fixed address (DHCP reservation). The certificate updates itself; devices just need the new address. |
| "Connection lost, reconnecting" stays on | Device Wi-Fi down, or server down | Check the device's Wi-Fi; check the service on the server. |
| Red *Backups* banner | Backup task failed or not running | Read `logs\backup.log`. Common: USB/NAS off-site folder missing (plug it in), key file missing (restore it from the USB copy), disk full. Run a backup by hand to confirm. |
| AI assistant says unavailable | Off, not linked to HQ, HQ/Google/internet down, or monthly limit reached | The reason is shown on the page. Nothing else is affected. |
| HQ shows the branch offline | Internet down, or HQ token revoked | Restaurant is unaffected. Check `logs\app.log` for "HQ heartbeat failed". |
| "You do not have access" | The account's role lacks that permission | Expected; see the role table in `STAFF_GUIDE.md`. |
| Account says it needs approval or is inactive | Pending staff approval or deactivated | An Admin approves under Admin > Staff or reactivates under Accounts. |
| Forgot the Owner password | — | On the server: `flask create-admin` for a new admin, then `flask owner recover <new admin> --operator ... --reason ...` (`ADMIN_GUIDE.md`). |
| Forgot the MySQL root password | — | Follow MySQL's "reset the root password" procedure; TAVORA's own accounts are unaffected. |

Run the configurator again at any time: Start > TAVORA > *Repair or
reconfigure TAVORA*. It only adds what is missing and never deletes data.
