# Starts the FinAI API and web app (port 5173) in two windows, then opens the browser.
# The API uses port 8000, or the next free port when another program already holds 8000.
# Live voice (the Talk button on the Assistant page) runs inside the API; it needs backend\requirements-voice.txt.
# Run from this folder after the first-time setup in README.md.
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$pgBin = 'C:\Program Files\PostgreSQL\16\bin'
if ((Test-Path $pgBin) -and ($env:Path -notlike "*$pgBin*")) { $env:Path = "$pgBin;$env:Path" }

$py = "$root\backend\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Host 'The backend is not set up yet: follow step 2 of README.md first.' -ForegroundColor Red
    exit 1
}

# Settings: without backend\.env the API has no database login and the assistant is off.
$envFile = "$root\backend\.env"
if (-not (Test-Path $envFile)) {
    Write-Host 'backend\.env is missing. Copy backend\.env.example to backend\.env and fill it in (README step 2).' -ForegroundColor Red
    exit 1
}
if (-not (Select-String -Path $envFile -Pattern '^FINAI_GEMINI_API_KEY=\S' -Quiet)) {
    Write-Host 'The assistant is off: put your Gemini key after FINAI_GEMINI_API_KEY= in backend\.env, then run this again.' -ForegroundColor Yellow
}

# Database in Docker (docker-compose.yml), when Docker is installed. Docker Desktop must be running.
if ((Get-Command docker -ErrorAction SilentlyContinue) -and (Test-Path "$root\docker-compose.yml")) {
    docker info *> $null
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'Starting Docker Desktop for the database...' -ForegroundColor Yellow
        $desktop = 'C:\Program Files\Docker\Docker\Docker Desktop.exe'
        if (Test-Path $desktop) { Start-Process $desktop }
        for ($i = 0; $i -lt 40; $i++) { Start-Sleep -Seconds 3; docker info *> $null; if ($LASTEXITCODE -eq 0) { break } }
    }
    Push-Location $root
    docker compose up -d db
    Pop-Location
}

# Voice chat needs Pipecat in the backend venv; say so instead of failing quietly.
& $py -c "import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('pipecat') else 1)"
if ($LASTEXITCODE -ne 0) {
    Write-Host 'Voice chat is off. To turn it on: cd backend; .\.venv\Scripts\pip install -r requirements-voice.txt' -ForegroundColor Yellow
}

# The API port: 8000 unless another program is listening there.
$port = 8000
while (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue) {
    $owner = (Get-Process -Id (Get-NetTCPConnection -State Listen -LocalPort $port | Select-Object -First 1).OwningProcess -ErrorAction SilentlyContinue).ProcessName
    Write-Host "Port $port is used by another program ($owner); trying $($port + 1)." -ForegroundColor Yellow
    $port++
    if ($port -gt 8020) { Write-Host 'No free port between 8000 and 8020.' -ForegroundColor Red; exit 1 }
}

Start-Process powershell -ArgumentList '-NoExit', '-Command', "`$host.UI.RawUI.WindowTitle='FinAI API :$port'; `$env:Path='$env:Path'; Set-Location '$root\backend'; .\.venv\Scripts\python.exe -m uvicorn finai.main:app --port $port"
Start-Process powershell -ArgumentList '-NoExit', '-Command', "`$host.UI.RawUI.WindowTitle='FinAI web :5173'; `$env:FINAI_API_PORT='$port'; Set-Location '$root\web'; npm.cmd run dev"
Write-Host "FinAI API on http://localhost:$port, web app on http://localhost:5173" -ForegroundColor Green
Start-Sleep -Seconds 8
Start-Process 'http://localhost:5173'
