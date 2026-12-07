# Starts the FinAI API (port 8000) and web app (port 5173) in two windows.
# Live voice (the Talk button on the Assistant page) runs inside the API; it needs backend\requirements-voice.txt.
# Run from this folder after the first-time setup in README.md.
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$pgBin = 'C:\Program Files\PostgreSQL\16\bin'
if ((Test-Path $pgBin) -and ($env:Path -notlike "*$pgBin*")) { $env:Path = "$pgBin;$env:Path" }

# Voice chat needs Pipecat in the backend venv; say so instead of failing quietly.
$py = "$root\backend\.venv\Scripts\python.exe"
if (Test-Path $py) {
    & $py -c "import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('pipecat') else 1)"
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'Voice chat is off. To turn it on: cd backend; .\.venv\Scripts\pip install -r requirements-voice.txt' -ForegroundColor Yellow
    }
}

Start-Process powershell -ArgumentList '-NoExit', '-Command', "`$host.UI.RawUI.WindowTitle='FinAI API :8000'; `$env:Path='$env:Path'; Set-Location '$root\backend'; .\.venv\Scripts\python.exe -m uvicorn finai.main:app --port 8000"
Start-Process powershell -ArgumentList '-NoExit', '-Command', "`$host.UI.RawUI.WindowTitle='FinAI web :5173'; Set-Location '$root\web'; npm.cmd run dev"
Start-Sleep -Seconds 6
Start-Process 'http://localhost:5173'
