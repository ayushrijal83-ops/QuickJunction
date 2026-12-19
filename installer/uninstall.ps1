# TAVORA -- remove the service, firewall rule and backup task. Run by the
# uninstaller before it deletes the program files.
#
# Restaurant data is NOT touched: the MySQL database, .env, instance\
# (certificates, logo, backup status), logs\, the backups and the backup key
# in %ProgramData%\TAVORA all stay. Removing them is a separate, deliberate
# procedure: docs/guides/UPDATE_AND_UNINSTALL.md, "Removing all data".

$ErrorActionPreference = 'Continue'
$App = Split-Path -Parent $PSScriptRoot
$Svc = Join-Path $App 'TavoraService.exe'
if (Get-Service TAVORA -ErrorAction SilentlyContinue) {
    & $Svc stop 2>&1 | Out-Null
    & $Svc uninstall 2>&1 | Out-Null
}
netsh advfirewall firewall delete rule name='TAVORA (LAN)' 2>&1 | Out-Null
schtasks /Delete /F /TN 'TAVORA Backup' 2>&1 | Out-Null
exit 0
