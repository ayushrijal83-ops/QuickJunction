# TAVORA -- build TAVORA-Setup.exe (run on a Windows x64 build PC with internet).
#
#   powershell -ExecutionPolicy Bypass -File installer\build.ps1
#
# Produces dist\TAVORA-Setup.exe. The installer it builds needs no internet
# for TAVORA itself: a private Python 3.11 (the official embeddable build)
# with every dependency already installed is inside it. Only MySQL, when the
# restaurant PC has none, is fetched by winget at install time.
#
# Every download is pinned by SHA-256; a mismatch stops the build.
# Needs Inno Setup 6 (winget install JRSoftware.InnoSetup).

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Build = Join-Path $Root 'build\installer'
$Cache = Join-Path $Build 'cache'
$Payload = Join-Path $Build 'payload'
$Python = Join-Path $Payload 'runtime\python\python.exe'

$Downloads = @(
    @{ Name = 'python-3.11.9-embed-amd64.zip'
       Url = 'https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip'
       Sha256 = '009d6bf7e3b2ddca3d784fa09f90fe54336d5b60f0e0f305c37f400bf83cfd3b' },
    @{ Name = 'pip-26.3.1-py3-none-any.whl'
       Url = 'https://files.pythonhosted.org/packages/81/58/267b69da183283de67d6f1567dca30b7725f556a5a96451a096e426097e4/pip-26.3.1-py3-none-any.whl'
       Sha256 = '5a08f47025d7d2502ca1434017098ba9ad26ab253cbfde8065aa4accc0d22afb' },
    @{ Name = 'WinSW-x64.exe'
       Url = 'https://github.com/winsw/winsw/releases/download/v2.15.0/WinSW-x64.exe'
       Sha256 = '224bc2a25e9a7897cd465fa77e1e042d8fe317e48ab45c6f8ae1f15452f8f99a' }
)

function Step($m) { Write-Host "`n==> $m" -ForegroundColor Cyan }

Step 'Downloading pinned build inputs'
New-Item -ItemType Directory -Force $Cache | Out-Null
foreach ($d in $Downloads) {
    $file = Join-Path $Cache $d.Name
    if (-not (Test-Path $file)) {
        [Net.ServicePointManager]::SecurityProtocol = 'Tls12'
        Invoke-WebRequest -UseBasicParsing $d.Url -OutFile $file
    }
    $actual = (Get-FileHash $file -Algorithm SHA256).Hash.ToLower()
    if ($actual -ne $d.Sha256) { Remove-Item $file; throw "$($d.Name): SHA-256 $actual does not match the pinned $($d.Sha256)" }
}

Step 'Preparing the private Python runtime'
if (Test-Path $Payload) { Remove-Item -Recurse -Force $Payload }
$RuntimeDir = Split-Path $Python
Expand-Archive (Join-Path $Cache 'python-3.11.9-embed-amd64.zip') $RuntimeDir
# The embeddable build reads sys.path only from this file. '..\..' is the
# install folder, so `import app` works from the service and the scripts.
Set-Content -Encoding ascii (Join-Path $RuntimeDir 'python311._pth') @(
    'python311.zip', '.', 'Lib\site-packages', '..\..', 'import site')

Step 'Installing the pinned dependencies into the runtime'
$pip = Join-Path $Cache 'pip-26.3.1-py3-none-any.whl'
& $Python "$pip/pip" install --disable-pip-version-check --no-cache-dir --no-warn-script-location `
    --target (Join-Path $RuntimeDir 'Lib\site-packages') -r (Join-Path $Root 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'pip install failed' }

Step 'Copying the application'
$include = 'app', 'migrations', 'scripts', 'config.py', 'run.py', 'tavora_server.py', 'tavora_lan.py',
           'requirements.txt', '.env.example', 'README.md', 'CHANGELOG.md'
Push-Location $Root
try {
    # Tracked and new files, never git-ignored ones (.env, instance\, logs\, keys).
    foreach ($f in (git ls-files --cached --others --exclude-standard -- $include docs/guides)) {
        if ($f -match '__pycache__') { continue }
        $target = Join-Path $Payload $f
        New-Item -ItemType Directory -Force (Split-Path $target) | Out-Null
        Copy-Item $f $target
    }
    if (git status --porcelain -- $include docs/guides installer) {
        Write-Host 'WARNING: building from uncommitted changes; do not ship this build.' -ForegroundColor Yellow
    }
} finally { Pop-Location }
New-Item -ItemType Directory -Force (Join-Path $Payload 'installer') | Out-Null
Copy-Item (Join-Path $PSScriptRoot 'install.ps1'), (Join-Path $PSScriptRoot 'uninstall.ps1') (Join-Path $Payload 'installer')
Copy-Item (Join-Path $Cache 'WinSW-x64.exe') (Join-Path $Payload 'TavoraService.exe')
Copy-Item (Join-Path $PSScriptRoot 'TavoraService.xml') $Payload

Step 'Smoke test: the payload starts and answers /health'
Push-Location $Payload
try {
    $out = & $Python -c "from app import create_app; c = create_app('testing').test_client(); print(c.get('/health').status_code)"
    if ($out -ne '200') { throw "payload smoke test failed: $out" }
} finally { Pop-Location }

Step 'Compiling TAVORA-Setup.exe'
$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
          "$env:ProgramFiles\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw 'Inno Setup 6 not found: winget install JRSoftware.InnoSetup' }
$version = (Select-String -Path (Join-Path $Root 'app\__init__.py') -Pattern '__version__\s*=\s*"([^"]+)"').Matches[0].Groups[1].Value
$numeric = ($version -split "-")[0] + ".0"
& $iscc "/DAppNumVersion=$numeric" "/DAppVersion=$version" "/DPayload=$Payload" "/O$(Join-Path $Root 'dist')" (Join-Path $PSScriptRoot 'tavora.iss')
if ($LASTEXITCODE -ne 0) { throw 'ISCC failed' }
Write-Host "`nBuilt: $(Join-Path $Root 'dist\TAVORA-Setup.exe')" -ForegroundColor Green
