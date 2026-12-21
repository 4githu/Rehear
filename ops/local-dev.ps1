param(
    [Parameter(Mandatory = $true, Position = 0)]
    [ValidateSet('api', 'web')]
    [string]$Service,
    [ValidateRange(1, 65535)]
    [int]$ApiPort = 8093,
    [ValidateRange(1, 65535)]
    [int]$WebPort = 5173
)

$ErrorActionPreference = 'Stop'
$checkout = Split-Path -Parent $PSScriptRoot
$runtime = Join-Path (Join-Path $env:LOCALAPPDATA 'RehearDev') (Split-Path -Leaf $checkout)
New-Item -ItemType Directory -Force -Path $runtime | Out-Null

if ($Service -eq 'api') {
    Set-Location (Join-Path $checkout 'backend')
    $python = Join-Path (Get-Location).Path '.venv/Scripts/python.exe'
    if (-not (Test-Path -LiteralPath $python)) {
        throw 'Create backend/.venv and install backend/requirements.txt first.'
    }

    $env:REHEAR_DATA_ROOT = $runtime
    $env:REHEAR_ODI_DB_PATH = Join-Path $runtime 'odi.db'
    if (-not (Test-Path -LiteralPath $env:REHEAR_ODI_DB_PATH)) {
        & $python -c 'from odi.db.odidb import init_db; init_db()'
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }

    $apiArgs = @('-m', 'uvicorn', 'main:app', '--host', '127.0.0.1', '--port', "$ApiPort", '--workers', '1')
    $settings = Join-Path $runtime 'backend.env'
    if (Test-Path -LiteralPath $settings) { $apiArgs += @('--env-file', $settings) }
    & $python @apiArgs
    exit $LASTEXITCODE
}

Set-Location (Join-Path $checkout 'frontend')
if (-not (Test-Path -LiteralPath 'node_modules/vite/bin/vite.js')) {
    throw 'Run npm.cmd --prefix frontend ci from the worktree root first.'
}
if (-not (Test-Path -LiteralPath '.env')) {
    @'
PUBLIC_FIREBASE_API_KEY=
PUBLIC_FIREBASE_APP_ID=
PUBLIC_FIREBASE_AUTH_DOMAIN=
PUBLIC_FIREBASE_DATABASE_URL=
PUBLIC_FIREBASE_MESSAGING_SENDER_ID=
PUBLIC_FIREBASE_PROJECT_ID=
PUBLIC_FIREBASE_STORAGE_BUCKET=
'@ | Set-Content -LiteralPath '.env' -Encoding Ascii
}

$env:HOST = '127.0.0.1'
$env:PORT = "$WebPort"
$env:ORIGIN = "http://localhost:$WebPort"
$env:API_UPSTREAM_URL = "http://127.0.0.1:$ApiPort"
$env:VITE_SUSHIFASTURL = ''
$env:DATABASE_URL = Join-Path $runtime 'frontend.db'
npm.cmd run dev
exit $LASTEXITCODE
