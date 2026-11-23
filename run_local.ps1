$ErrorActionPreference = 'Stop'

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$pythonExe = Join-Path $projectRoot '.venv_local\Scripts\python.exe'
$streamlitExe = Join-Path $projectRoot '.venv_local\Scripts\streamlit.exe'

if (-not (Test-Path (Join-Path $projectRoot '.env'))) {
    throw 'Missing .env. Copy .env.example to .env and set your local PostgreSQL credentials.'
}
if (-not (Test-Path $pythonExe) -or -not (Test-Path $streamlitExe)) {
    throw 'Missing .venv_local. Create it and install requirements.txt before starting the app.'
}

Set-Location $projectRoot
$env:STREAMLIT_BROWSER_GATHER_USAGE_STATS = 'false'
& $streamlitExe run frontend/app.py --server.headless true --browser.gatherUsageStats false --server.address localhost --server.port 5173
