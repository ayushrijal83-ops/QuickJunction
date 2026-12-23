# TAVORA -- installer acceptance on a throwaway machine (docs/guides/PILOT_CHECKLIST.md, section 1).
#
# Run only by .github/workflows/installer.yml, on a fresh Windows machine that
# GitHub destroys afterwards. It removes any MySQL it finds, kills processes
# and uninstalls TAVORA, so it refuses to run anywhere else. NEVER run it on a
# PC you care about, not even to see it refuse.
#
# Not covered here, and still to be done by hand on a real PC: a reboot, a
# phone on the same Wi-Fi, and the installer's own windows (this run is silent;
# only the configurator's console is answered, by console_driver.py).

$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted') {
    throw 'This script wipes MySQL and TAVORA. It runs only on a machine hosted by GitHub Actions.'
}

$Root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$Setup = Join-Path $Root 'dist\TAVORA-Setup.exe'
$App = 'C:\Program Files\TAVORA'
$Data = Join-Path $env:ProgramData 'TAVORA'
$Svc = Join-Path $App 'TavoraService.exe'
# Throwaway values. The root password has every character that quoting can break.
$env:TAVORA_CI_ROOT_PASSWORD = 'r00t''s "odd" pa\ss1'
$env:TAVORA_CI_OWNER = 'ciowner'
$env:TAVORA_CI_OWNER_PASSWORD = 'Harbour-lantern-4821'
$env:TAVORA_CI_RESTAURANT = 'Clean Machine Cafe'
$script:Failed = @()

function Check($name, [scriptblock]$test) {
    try { $result = & $test; $ok = [bool]($result | Select-Object -Last 1); $why = '' } catch { $ok = $false; $why = " ($_)" }
    if ($ok) { Write-Host "PASS  $name" -ForegroundColor Green }
    else { Write-Host "FAIL  $name$why" -ForegroundColor Red; $script:Failed += $name }
}
function WaitFor([int]$seconds, [scriptblock]$test) {
    $end = (Get-Date).AddSeconds($seconds)
    do { try { if (& $test) { return $true } } catch { }; Start-Sleep 2 } while ((Get-Date) -lt $end)
    return $false
}
function Healthy { (Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 'http://127.0.0.1:5000/health').StatusCode -eq 200 }
function Server { Get-Process python -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$App\*" } }
function Backups { @(Get-ChildItem "$Data\backups" -File -ErrorAction SilentlyContinue | Where-Object Name -notmatch 'json').Count }
function Sql($query) {
    $exe = (Get-ChildItem "$env:ProgramFiles\MySQL\MySQL Server *\bin\mysql.exe" | Select-Object -First 1).FullName
    $env:MYSQL_PWD = $env:TAVORA_CI_ROOT_PASSWORD
    try { $query | & $exe -h 127.0.0.1 -u root -N -B } finally { Remove-Item Env:MYSQL_PWD }
}
function Run-Setup($flow, $label) {
    Write-Host "`n===== $label =====" -ForegroundColor Cyan
    $run = Start-Process $Setup -PassThru -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', "/LOG=$env:RUNNER_TEMP\setup-$flow.log"
    python (Join-Path $PSScriptRoot 'console_driver.py') $flow 1200
    $ok = $LASTEXITCODE -eq 0
    if (-not $run.WaitForExit(60000)) { $ok = $false; Write-Host 'setup did not exit' }
    Check "$label finished" { $ok }
    if (-not $ok) { throw "$label did not finish; the later checks would mean nothing" }
}

try {
    Write-Host '===== Making this a PC with no MySQL =====' -ForegroundColor Cyan
    Get-Service | Where-Object Name -match 'mysql' | ForEach-Object {
        Write-Host "removing preinstalled service $($_.Name)"; Stop-Service $_.Name -Force; sc.exe delete $_.Name | Out-Null }
    # Uninstalled properly: winget believes the list of installed programs, not the folder.
    Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*',
        'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*' -ErrorAction SilentlyContinue |
        Where-Object { $_.DisplayName -match 'MySQL' -and $_.PSChildName -match '^\{' } | ForEach-Object {
            Write-Host "uninstalling preinstalled $($_.DisplayName)"
            Start-Process msiexec -Wait -ArgumentList "/x $($_.PSChildName) /qn /norestart" }
    if (Test-Path "$env:ProgramFiles\MySQL") { Rename-Item "$env:ProgramFiles\MySQL" 'MySQL-preinstalled' }
    # The runner image also has IIS on port 80, which a restaurant PC does not.
    if (Get-Service W3SVC -ErrorAction SilentlyContinue) { Write-Host 'stopping IIS'; Stop-Service W3SVC -Force; Set-Service W3SVC -StartupType Disabled }
    $env:Path = ($env:Path -split ';' | Where-Object { $_ -notmatch 'mysql' }) -join ';'
    Get-Command mysql -ErrorAction SilentlyContinue | ForEach-Object { Write-Host "note: another mysql is on PATH: $($_.Source)" }
    Get-NetTCPConnection -State Listen -LocalPort 80, 443, 3306, 5000 -ErrorAction SilentlyContinue |
        ForEach-Object { Write-Host "note: port $($_.LocalPort) already used by $((Get-Process -Id $_.OwningProcess).Name)" }

    Run-Setup 'new' 'Install with no MySQL'
    Check 'MySQL was installed and answers with the chosen root password' { Sql 'SELECT VERSION();' }
    Check 'MySQL listens on this PC only' {
        -not (Get-NetTCPConnection -State Listen -LocalPort 3306 | Where-Object LocalAddress -notin '127.0.0.1', '::1') }
    $service = Get-CimInstance Win32_Service -Filter "Name='TAVORA'"
    Check 'service starts with Windows (delayed) as Local Service' {
        Write-Host "      $($service.StartMode) delayed=$($service.DelayedAutoStart) $($service.StartName) $($service.State)"
        $service.StartMode -eq 'Auto' -and $service.DelayedAutoStart -and $service.StartName -match 'Local ?Service' -and $service.State -eq 'Running' }
    Check 'the owner signs in and sees the restaurant name' { python (Join-Path $PSScriptRoot 'check_site.py') | Out-Host; $LASTEXITCODE -eq 0 }
    Check 'other devices are served on the network address, ports 80 and 443' {
        $lan = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notmatch '^(127|169\.254)\.' } | Select-Object -First 1).IPAddress
        (Invoke-WebRequest -UseBasicParsing "http://$lan/device-setup").StatusCode -eq 200 -and
            (Test-NetConnection $lan -Port 443 -WarningAction SilentlyContinue).TcpTestSucceeded }
    Check 'firewall rule: TCP 80 and 443, not on public networks' {
        $rule = Get-NetFirewallRule -DisplayName 'TAVORA (LAN)'
        $ports = ($rule | Get-NetFirewallPortFilter).LocalPort
        "$($rule.Enabled)" -eq 'True' -and "$($rule.Profile)" -notmatch 'Public|Any' -and (($ports | Sort-Object) -join ',') -eq '443,80' }

    Check 'a standard Windows user cannot read .env, the certificate key or the logs' {
        $password = ConvertTo-SecureString 'Standard-user-4821!' -AsPlainText -Force
        New-LocalUser tavoraci -Password $password | Out-Null
        Add-LocalGroupMember -SID 'S-1-5-32-545' -Member tavoraci -ErrorAction SilentlyContinue
        $who = New-Object Management.Automation.PSCredential 'tavoraci', $password
        function As-User($file) {
            (Start-Process cmd.exe -Credential $who -WorkingDirectory 'C:\' -Wait -PassThru -WindowStyle Hidden `
                -ArgumentList "/c type `"$file`" >nul 2>&1").ExitCode }
        # README first: it proves the user could run and read at all.
        $key = (Get-ChildItem "$App\instance\tls" -Filter '*key*' | Select-Object -First 1).FullName
        Write-Host "      key file: $key"
        $key -and (As-User "$App\README.md") -eq 0 -and (As-User "$App\.env") -ne 0 -and
            (As-User $key) -ne 0 -and (As-User "$App\logs\app.log") -ne 0 }

    Check 'a killed server is restarted by Windows' {
        $old = (Server).Id
        Server | Stop-Process -Force
        $watch = [Diagnostics.Stopwatch]::StartNew()
        $back = WaitFor 90 { (Server) -and (Server).Id -ne $old -and (Healthy) }
        Write-Host "      back after $([int]$watch.Elapsed.TotalSeconds) s"; $back }
    Check 'the service stops cleanly within 20 s' {
        $watch = [Diagnostics.Stopwatch]::StartNew()
        & $Svc stop | Out-Null
        $stopped = WaitFor 25 { (Get-Service TAVORA).Status -eq 'Stopped' }
        Write-Host "      stopped after $([int]$watch.Elapsed.TotalSeconds) s"
        $stopped -and $watch.Elapsed.TotalSeconds -le 21 -and ((Get-Content "$App\logs\app.log" -Tail 5) -match 'TAVORA stopped') }
    & $Svc start | Out-Null
    Check 'and starts again' { WaitFor 60 { Healthy } }

    Check 'the nightly backup task runs and records success' {
        $before = Backups
        schtasks /Run /TN 'TAVORA Backup' | Out-Null
        (WaitFor 90 { (Backups) -gt $before }) -and
            (WaitFor 20 { (Get-Content "$App\instance\backup_status.json" -Raw | ConvertFrom-Json).ok }) }

    # A database of another program on the same server must survive everything below.
    Sql "CREATE DATABASE other_app; CREATE TABLE other_app.t (n INT); INSERT INTO other_app.t VALUES (42);"
    $secret = (Select-String -Path "$App\.env" -Pattern '^SECRET_KEY=').Line
    $before = Backups
    Run-Setup 'existing' 'Upgrade (same installer again)'
    Check 'upgrade took a backup first' { (Backups) -gt $before }
    Check 'upgrade kept the settings and the owner' {
        python (Join-Path $PSScriptRoot 'check_site.py') | Out-Host
        $LASTEXITCODE -eq 0 -and (Select-String -Path "$App\.env" -Pattern '^SECRET_KEY=').Line -eq $secret }

    Write-Host "`n===== Uninstall =====" -ForegroundColor Cyan
    $un = Start-Process "$App\unins000.exe" -PassThru -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART'
    Check 'uninstall finished' { $un.WaitForExit(180000) -and (WaitFor 60 { -not (Test-Path "$App\app") }) }
    Check 'service, firewall rule, backup task and program are gone' {
        $task = Get-ScheduledTask -TaskName 'TAVORA Backup' -ErrorAction SilentlyContinue
        -not (Get-Service TAVORA -ErrorAction SilentlyContinue) -and -not $task -and -not (Server) -and
            -not (Get-NetFirewallRule -DisplayName 'TAVORA (LAN)' -ErrorAction SilentlyContinue) -and -not (Test-Path "$App\runtime\python\python.exe") }
    Check 'restaurant data is kept: database, .env, backups, key' {
        [int](Sql 'SELECT COUNT(*) FROM quick_junction.users;') -ge 1 -and (Test-Path "$App\.env") -and (Backups) -ge 2 -and
            (Test-Path "$Data\keys\tavora-backup.key") }

    Run-Setup 'existing' 'Reinstall over the kept data (MySQL already there)'
    Check 'reinstall found the owner and settings' { python (Join-Path $PSScriptRoot 'check_site.py') | Out-Host; $LASTEXITCODE -eq 0 }
    Check 'another program''s database was untouched' { (Sql 'SELECT n FROM other_app.t;') -eq 42 }
} catch {
    Write-Host "STOPPED: $_" -ForegroundColor Red; $script:Failed += "stopped: $_"
} finally {
    if ($script:Failed) {
        foreach ($log in "$App\logs\install.log", "$App\logs\app.log", "$App\logs\backup.log") {
            if (Test-Path $log) { Write-Host "`n--- $log"; Get-Content $log -Tail 40 } }
        Get-ChildItem "$App\logs\service" -ErrorAction SilentlyContinue | ForEach-Object { Write-Host "`n--- $($_.FullName)"; Get-Content $_.FullName -Tail 40 }
        Get-ChildItem "$env:RUNNER_TEMP\setup-*.log" -ErrorAction SilentlyContinue | ForEach-Object { Write-Host "`n--- $($_.Name)"; Get-Content $_.FullName -Tail 15 }
    }
}
if ($script:Failed) { Write-Host "`n$($script:Failed.Count) check(s) FAILED:" -ForegroundColor Red; $script:Failed | ForEach-Object { Write-Host "  - $_" }; exit 1 }
Write-Host "`nInstaller acceptance passed." -ForegroundColor Green
