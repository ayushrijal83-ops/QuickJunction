# TAVORA -- configure (or upgrade, or repair) an installation.
#
# TAVORA-Setup.exe runs this elevated after copying the files. It is safe to
# run again at any time: every step checks first and only acts on what is
# missing. Restaurant data is never deleted here.
#
#   powershell -ExecutionPolicy Bypass -File installer\install.ps1
#   ... -SkipBackup    upgrade without the pre-upgrade backup (not advised)
#
# Steps: runtime check -> stop service -> .env -> MySQL -> pre-upgrade backup
# -> database + accounts + migrations (scripts\db_setup.py) -> backup key ->
# file permissions -> firewall -> service -> backup task -> first-run wizard.
# Passwords are typed into hidden prompts and passed only to the one child
# process that needs them; none is written to a log or this console.

param([switch]$SkipBackup)

# Continue, not Stop: on PowerShell 5.1 a native tool writing to stderr under
# redirection would otherwise abort the install. Native steps check $LASTEXITCODE;
# cmdlets that must not fail say -ErrorAction Stop.
$ErrorActionPreference = 'Continue'
$App = Split-Path -Parent $PSScriptRoot
Set-Location $App
$Py = Join-Path $App 'runtime\python\python.exe'
$Svc = Join-Path $App 'TavoraService.exe'
$EnvFile = Join-Path $App '.env'
$Data = Join-Path $env:ProgramData 'TAVORA'
$LogDir = Join-Path $App 'logs'
New-Item -ItemType Directory -Force $LogDir, (Join-Path $App 'instance') -ErrorAction Stop | Out-Null
$InstallLog = Join-Path $LogDir 'install.log'

function Log($m) { Add-Content -Path $InstallLog -Value "$(Get-Date -Format s) $m" }
function Step($m) { Write-Host "`n==> $m" -ForegroundColor Cyan; Log $m }
function Die($m) {
    Write-Host "ERROR: $m" -ForegroundColor Red; Log "ERROR $m"
    Write-Host "Details: $InstallLog. Nothing that was already installed has been removed."
    Read-Host 'Press Enter to close'; exit 1
}
function Read-Secret($prompt) {
    $s = Read-Host $prompt -AsSecureString
    [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s))
}
function Refresh-Path {
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
}

# ---------------------------------------------------------------- runtime
Step 'Checking the bundled Python runtime'
if (-not (Test-Path $Py)) { Die "Bundled runtime missing: $Py. Re-run TAVORA-Setup.exe." }
& $Py -c "import flask, waitress, cheroot, pymysql" 2>$null
if ($LASTEXITCODE -ne 0) { Die 'The bundled runtime is incomplete. Re-run TAVORA-Setup.exe (choose Repair).' }

$Upgrade = [bool](Get-Service TAVORA -ErrorAction SilentlyContinue)
if ($Upgrade) {
    Step 'Existing installation found: stopping the TAVORA service for the upgrade'
    & $Svc stop 2>&1 | Out-Null
}

# ---------------------------------------------------------------- .env
Step 'Checking configuration (.env)'
if (-not (Test-Path $EnvFile)) {
    $secret = (& $Py -c 'import secrets;print(secrets.token_urlsafe(64))').Trim()
    $lines = @(
        '# TAVORA configuration. Secrets live here only; keep this file private.',
        'APP_ENV=production',
        "SECRET_KEY=$secret",
        'LOG_LEVEL=INFO',
        'FLASK_RUN_PORT=5000',
        'TAVORA_SINGLE_PROCESS=1',
        "QJ_BACKUP_DIR=$Data\backups",
        "QJ_BACKUP_ENCRYPTION_KEY_FILE=$Data\keys\tavora-backup.key",
        'QJ_BACKUP_RETENTION_COUNT=14'
    )
    [IO.File]::WriteAllLines($EnvFile, $lines, (New-Object Text.UTF8Encoding $false))
    Log 'created .env'
} else { Log '.env kept' }
# An .env from an older install may predate these settings; add only what is missing.
# TAVORA_SINGLE_PROCESS: this PC runs one server process, so no Redis is needed
# (config.py). The server sets it itself; migrations, first-run and the flask
# commands in the guides read it from here.
$envText = [IO.File]::ReadAllText($EnvFile)
foreach ($kv in @("TAVORA_SINGLE_PROCESS=1", "QJ_BACKUP_DIR=$Data\backups", "QJ_BACKUP_ENCRYPTION_KEY_FILE=$Data\keys\tavora-backup.key")) {
    if ($envText -notmatch "(?m)^$($kv.Split('=')[0])=") { [IO.File]::AppendAllText($EnvFile, "`r`n$kv`r`n"); Log "added $($kv.Split('=')[0])" }
}

# ---------------------------------------------------------------- MySQL
function Find-Mysql($exe) {
    $c = Get-Command $exe -ErrorAction SilentlyContinue
    if ($c) { return $c.Source }
    (Get-ChildItem "$env:ProgramFiles\MySQL\MySQL Server *\bin\$exe.exe" -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending | Select-Object -First 1).FullName
}
function Get-MysqlService { Get-Service -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^MySQL\d*$' } | Select-Object -First 1 }

Step 'Checking MySQL 8'
$Mysql = Find-Mysql 'mysql'
if (-not $Mysql) {
    Write-Host 'MySQL is not installed. Installing MySQL 8 with winget (needs internet once).'
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        Die 'winget is unavailable. Install MySQL Server 8 (docs/guides/INSTALLATION.md, "MySQL"), then run this again.'
    }
    winget install --id Oracle.MySQL -e --source winget --scope machine --accept-package-agreements --accept-source-agreements
    Refresh-Path
    $Mysql = Find-Mysql 'mysql'
    if (-not $Mysql) { Die 'MySQL did not install. See docs/guides/INSTALLATION.md, "MySQL".' }
}
$MysqlService = Get-MysqlService
$NewServer = $false
if (-not $MysqlService) {
    $Mysqld = Find-Mysql 'mysqld'
    $base = Split-Path -Parent (Split-Path -Parent $Mysqld)
    $ini = Join-Path $Data 'mysql\my.ini'
    New-Item -ItemType Directory -Force (Split-Path $ini) | Out-Null
    # Local only: nothing outside this PC may reach the database.
    @('[mysqld]', "basedir=$($base -replace '\\','/')", "datadir=$(($Data -replace '\\','/'))/mysql/data",
      'bind-address=127.0.0.1', 'port=3306', 'mysqlx=OFF',
      'character-set-server=utf8mb4', 'collation-server=utf8mb4_unicode_ci') |
        Set-Content -Path $ini -Encoding ascii
    Write-Host 'Initialising the MySQL data folder...'
    & $Mysqld "--defaults-file=$ini" --initialize-insecure
    if ($LASTEXITCODE -ne 0) { Die 'MySQL initialisation failed.' }
    & $Mysqld --install MySQL80 "--defaults-file=$ini"
    $MysqlService = Get-MysqlService
    if (-not $MysqlService) { Die 'Could not register the MySQL service.' }
    $NewServer = $true
}
try {
    if ($MysqlService.Status -ne 'Running') { Start-Service $MysqlService.Name -ErrorAction Stop }
    Set-Service $MysqlService.Name -StartupType Automatic -ErrorAction Stop
} catch { Die "Could not start the MySQL service '$($MysqlService.Name)'." }

# A freshly initialised server has an empty root password: replace it now.
if ($NewServer) {
    Write-Host 'Choose a password for the MySQL administrator (root). Store it somewhere safe:'
    Write-Host 'updates and repairs ask for it. It is not saved on this computer.'
    do {
        $RootPw = Read-Secret 'New MySQL root password (12+ characters)'
        $again = Read-Secret 'Type it again'
    } while ($RootPw.Length -lt 12 -or $RootPw -ne $again)
    $env:MYSQL_PWD = ''
    $escaped = $RootPw.Replace("\", "\\").Replace("'", "\'")
    # Through stdin, not -e: PowerShell 5.1 drops a double quote inside an argument,
    # which would silently set a different password; and arguments show in the process list.
    $OutputEncoding = New-Object Text.UTF8Encoding $false
    "ALTER USER 'root'@'localhost' IDENTIFIED BY '$escaped';" |
        & $Mysql -h 127.0.0.1 -u root --default-character-set=utf8mb4 2>$null
    if ($LASTEXITCODE -ne 0) { Die 'Could not set the MySQL root password.' }
    Remove-Item Env:MYSQL_PWD -ErrorAction SilentlyContinue
} else {
    $RootPw = Read-Secret 'MySQL administrator (root) password'
}

# ---------------------------------------------------------------- pre-upgrade backup
$envText = [IO.File]::ReadAllText($EnvFile)
if ($Upgrade -and $envText -match '(?m)^DATABASE_URL=') {
    if ($SkipBackup) {
        Write-Host 'Skipping the pre-upgrade backup (-SkipBackup).' -ForegroundColor Yellow; Log 'pre-upgrade backup skipped'
    } else {
        Step 'Backing up the database before upgrading'
        if (-not (Test-Path ($envText | Select-String '(?m)^QJ_BACKUP_ENCRYPTION_KEY_FILE=(.*)$').Matches[0].Groups[1].Value.Trim())) {
            Die 'The backup key file named in .env is missing; restore it before upgrading (docs/guides/BACKUP_AND_RECOVERY.md).'
        }
        & $Py scripts\scheduled_backup.py
        if ($LASTEXITCODE -ne 0) { Die 'Pre-upgrade backup failed, so the upgrade was stopped. See logs\backup.log.' }
    }
}

# ---------------------------------------------------------------- database
Step 'Creating or updating the database, its two accounts, and the schema'
$env:QJ_MYSQL_ADMIN_PASSWORD = $RootPw
$env:QJ_ASSUME_YES = '1'; $env:QJ_LOAD_DEMO = '0'
& $Py scripts\db_setup.py setup
$dbExit = $LASTEXITCODE
Remove-Item Env:QJ_MYSQL_ADMIN_PASSWORD, Env:QJ_ASSUME_YES, Env:QJ_LOAD_DEMO -ErrorAction SilentlyContinue
$RootPw = $null
if ($dbExit -ne 0) { Die 'Database setup failed. The lines above say why (often a wrong root password).' }

# ---------------------------------------------------------------- backup key
Step 'Checking the backup encryption key'
$envText = [IO.File]::ReadAllText($EnvFile)
$KeyFile = ($envText | Select-String '(?m)^QJ_BACKUP_ENCRYPTION_KEY_FILE=(.*)$').Matches[0].Groups[1].Value.Trim()
if (-not (Test-Path $KeyFile)) {
    New-Item -ItemType Directory -Force (Split-Path $KeyFile) | Out-Null
    & $Py scripts\backup_database.py --generate-key $KeyFile
    if ($LASTEXITCODE -ne 0) { Die 'Could not create the backup key.' }
    Write-Host "IMPORTANT: copy $KeyFile to a USB stick kept off-site. Without it no backup can be restored." -ForegroundColor Yellow
}
icacls (Split-Path $KeyFile) /inheritance:r /grant:r 'Administrators:(OI)(CI)F' 'SYSTEM:(OI)(CI)F' | Out-Null

# ---------------------------------------------------------------- permissions
Step 'Setting file permissions (service account: LocalService)'
# Not readable by ordinary Windows users: instance\ holds the private key every
# device trusts (tls\), logs\ holds sign-in names and addresses.
foreach ($d in 'instance', 'logs') {
    icacls (Join-Path $App $d) /inheritance:r /grant:r 'Administrators:(OI)(CI)F' 'SYSTEM:(OI)(CI)F' `
        'NT AUTHORITY\LocalService:(OI)(CI)M' | Out-Null
    if ($LASTEXITCODE -ne 0) { Die "Could not set the permissions of $d." }
}
# .env holds the secret key and database password: admins, SYSTEM, and the service only.
icacls $EnvFile /inheritance:r /grant:r 'Administrators:F' 'SYSTEM:F' 'NT AUTHORITY\LocalService:R' | Out-Null

# ---------------------------------------------------------------- firewall
Step 'Allowing tills, phones and the kitchen screen to connect (Windows Firewall, private networks)'
netsh advfirewall firewall delete rule name='TAVORA (LAN)' 2>&1 | Out-Null
netsh advfirewall firewall add rule name='TAVORA (LAN)' dir=in action=allow protocol=TCP localport=80,443 profile=private,domain | Out-Null
$public = Get-NetConnectionProfile -ErrorAction SilentlyContinue | Where-Object NetworkCategory -eq 'Public'
foreach ($p in $public) {
    Write-Host "The network '$($p.Name)' is marked Public, so other devices cannot connect." -ForegroundColor Yellow
    if ((Read-Host 'Mark it Private? Only do this on the restaurant''s own network. (y/N)') -eq 'y') {
        Set-NetConnectionProfile -InterfaceIndex $p.InterfaceIndex -NetworkCategory Private
    }
}

# ---------------------------------------------------------------- service
Step 'Installing and starting the TAVORA service'
if (-not (Get-Service TAVORA -ErrorAction SilentlyContinue)) {
    & $Svc install
    if ($LASTEXITCODE -ne 0) { Die 'Could not install the TAVORA service.' }
}
# Never run as LocalSystem: a fault in the web app would then own the whole PC.
function Get-ServiceAccount { (Get-CimInstance Win32_Service -Filter "Name='TAVORA'").StartName }
if ((Get-ServiceAccount) -notmatch 'Local ?Service$') {
    sc.exe config TAVORA obj= 'NT AUTHORITY\LocalService' | Out-Null
    Log 'service account set to LocalService'
}
if ((Get-ServiceAccount) -notmatch 'Local ?Service$') { Die "The TAVORA service would run as '$(Get-ServiceAccount)' instead of LocalService." }
& $Svc start 2>&1 | Out-Null
$up = $false
for ($i = 0; $i -lt 30 -and -not $up; $i++) {
    Start-Sleep -Seconds 2
    try { $up = (Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 'http://127.0.0.1:5000/health').StatusCode -eq 200 } catch { }
}
if (-not $up) { Die "TAVORA did not start. Read $LogDir\service\ and $LogDir\app.log." }
if (-not (Get-NetTCPConnection -LocalPort 443 -State Listen -ErrorAction SilentlyContinue)) {
    Write-Host 'Warning: port 443 is not listening, so other devices cannot connect. Another program may hold it;' -ForegroundColor Yellow
    Write-Host 'set TAVORA_HTTPS_PORT in .env (e.g. 8443) and restart the service.' -ForegroundColor Yellow
}

# ---------------------------------------------------------------- scheduled backup
Step 'Scheduling the nightly backup (23:30, task "TAVORA Backup")'
# Cmdlets, not schtasks: PowerShell 5.1 mangles the quotes that a path with a space needs.
# StartWhenAvailable: a PC that was off at 23:30 backs up when it is next on.
try {
    Register-ScheduledTask -TaskName 'TAVORA Backup' -Force -ErrorAction Stop `
        -Action (New-ScheduledTaskAction -Execute "`"$Py`"" -Argument "`"$App\scripts\scheduled_backup.py`"" -WorkingDirectory $App) `
        -Trigger (New-ScheduledTaskTrigger -Daily -At '23:30') `
        -Principal (New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest) `
        -Settings (New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries) | Out-Null
} catch { Die "Could not create the backup task: $_" }

# ---------------------------------------------------------------- first run
Step 'First-run setup'
& $Py -m flask --app run.py first-run
& $Svc restart 2>&1 | Out-Null   # picks up any HQ or backup settings just entered

$addresses = & $Py -c "import tavora_lan;print(' '.join(tavora_lan.lan_addresses()))"
Write-Host "`nTAVORA is installed and running." -ForegroundColor Green
Write-Host "  This PC:        http://localhost:5000"
foreach ($a in ($addresses -split ' ')) { if ($a) { Write-Host "  Other devices:  http://$a  (first time: installs the certificate)" } }
Log 'install complete'
Read-Host 'Press Enter to close'
