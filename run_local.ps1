$ErrorActionPreference = 'Stop'

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path

$venvDir = Join-Path $projectRoot '.venv_local'
if (-not (Test-Path $venvDir)) {
    $venvDir = Join-Path $projectRoot '.venv'
}

$pythonExe = Join-Path $venvDir 'Scripts\python.exe'

if (-not (Test-Path (Join-Path $projectRoot '.env'))) {
    if (Test-Path (Join-Path $projectRoot '.env.example')) {
        Copy-Item (Join-Path $projectRoot '.env.example') (Join-Path $projectRoot '.env')
    } else {
        throw 'Missing .env. Please create a .env file.'
    }
}
if (-not (Test-Path $pythonExe)) {
    throw "Missing Python virtual environment. Could not find $pythonExe. Create .venv or .venv_local and install requirements.txt."
}

Set-Location $projectRoot
$env:STREAMLIT_BROWSER_GATHER_USAGE_STATS = 'false'
& $pythonExe -m streamlit run frontend/app.py --server.headless true --browser.gatherUsageStats false --server.address localhost --server.port 5173

