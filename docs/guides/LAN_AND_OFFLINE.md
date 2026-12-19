# Restaurant network (LAN) access and internet outages

TAVORA runs on the server PC and every other device reaches it **directly
over the restaurant's own network**. The internet, Cloudflare and TAVORA HQ
are not involved in taking orders, payments, kitchen tickets or receipts.

## Addresses

| Who | Address |
|---|---|
| The server PC itself | `http://localhost:5000` (desktop icon) |
| Other devices | `https://<server address>` e.g. `https://192.168.1.20` or `https://<pc-name>.local` |
| Device setup (first time per device) | `http://<server address>/` |

The installer prints the server's addresses at the end. **Give the server a
fixed address** (a DHCP reservation in the router) so devices keep finding it.

How it works (`tavora_lan.py`): the server creates its own small certificate
authority (CA) once and issues itself an HTTPS certificate for its name and
LAN addresses, re-issuing it automatically if the address changes. Each
device trusts that CA once; after that the padlock shows with no warning and
passwords never cross the Wi-Fi in clear. The CA's private key never leaves
the server (`instance\tls`).

## Connecting a device (once per device)

1. On the device, open `http://<server address>/` and tap **Download the
   restaurant certificate**.
2. Install it as a trusted certificate:
   - **Android:** Settings > Security > Encryption & credentials > Install a
     certificate > **CA certificate** > choose `tavora-ca.crt`. (Wording
     varies by maker.)
   - **iPhone/iPad:** open the downloaded profile in Settings > *Profile
     Downloaded* > Install; then Settings > General > About > Certificate
     Trust Settings > turn on **TAVORA Local CA**.
   - **Windows till:** double-click `tavora-ca.crt` > Install Certificate >
     Local Machine > *Trusted Root Certification Authorities*.
3. Tap **Open TAVORA**, sign in, and use the browser's *Add to Home screen* /
   *Install app* for a full-screen icon.

## Ports and firewall

| Port | Use | Setting |
|---|---|---|
| 443 | HTTPS for devices | `TAVORA_HTTPS_PORT` |
| 80 | Device setup page and redirect to HTTPS | `TAVORA_LAN_HTTP_PORT` (0 turns it off) |
| 5000 | This PC only (loopback), and the optional Cloudflare Tunnel | `FLASK_RUN_PORT` |

The installer adds the firewall rule *TAVORA (LAN)* for 80 and 443 on
**private** networks. If you change a port, update the rule:
`netsh advfirewall firewall set rule name="TAVORA (LAN)" new localport=80,8443`.
`TAVORA_LAN=0` turns LAN access off entirely (server PC only).

## Remote access (optional)

A Cloudflare Tunnel can still publish `http://localhost:5000` for access from
outside the restaurant. It is **not** needed for anything inside the
restaurant. Behind the tunnel set `TRUSTED_PROXY_COUNT=1`; the LAN listener
ignores forwarded headers, so a device on the Wi-Fi cannot fake its address.

## When something is down

| Outage | What keeps working | What stops | What to do |
|---|---|---|---|
| **Internet** | Everything in the restaurant: ordering, POS, payments, refunds, kitchen, receipts, inventory, reports, staff accounts | HQ dashboard updates, the AI assistant, the Cloudflare remote address | Nothing. HQ catches up on the next heartbeat after the internet returns. |
| **TAVORA HQ** | Everything in the restaurant | HQ dashboard, AI assistant (shows "unavailable") | Nothing at the restaurant. |
| **Gemini / Google** | Everything else | AI answers (the page shows the reason; nothing else is affected) | Nothing. |
| **Wi-Fi blip** | The server, and the server PC | Devices until the Wi-Fi returns | Live pages (kitchen, tables, order list, an open order) show "Connection lost, reconnecting" and recover by themselves. Other pages: reload. |
| **Server PC restarts** | — | All devices for about a minute | The service starts with Windows; live pages reconnect by themselves. |
| **Server PC dead** | — | Everything | Restore on another PC: `BACKUP_AND_RECOVERY.md`. |

## What has been tested, and what has not

Automated (`tests/test_lan_access.py`, run on this machine's real LAN address):
the HTTPS listener answers over the LAN address, verified against the
generated CA; a device without the CA is refused; a forged
`X-Forwarded-For` never reaches the app; the setup page serves the CA and
redirects everything else to HTTPS; the certificate is re-issued for a new
address while the CA stays the same. The HQ heartbeat and AI relay failing
are covered by `tests/test_hq_heartbeat.py` and `tests/test_ai_assistant.py`.

**Not yet verified with real devices:** a phone, tablet, second Windows till
and kitchen screen on a real restaurant router, with the internet unplugged
and plugged back in, and the server restarted. That is
`PILOT_CHECKLIST.md` § "Network and outage drill".
