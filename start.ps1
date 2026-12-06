# Starts the FinAI API (port 8000) and web app (port 5173) in two windows.
# Run from this folder after the first-time setup in README.md.
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$pgBin = 'C:\Program Files\PostgreSQL\16\bin'
if ((Test-Path $pgBin) -and ($env:Path -notlike "*$pgBin*")) { $env:Path = "$pgBin;$env:Path" }

Start-Process powershell -ArgumentList '-NoExit', '-Command', "`$env:Path='$env:Path'; Set-Location '$root\backend'; .\.venv\Scripts\Activate.ps1; uvicorn finai.main:app --port 8000"
Start-Process powershell -ArgumentList '-NoExit', '-Command', "Set-Location '$root\web'; npm run dev"
Start-Sleep -Seconds 6
Start-Process 'http://localhost:5173'
