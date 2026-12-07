# Puts the two WhatsApp secrets (access token and app secret) into backend\.env without showing them.
# Every other line of .env stays as it was. Nothing is printed or logged.
$ErrorActionPreference = 'Stop'
$envFile = Join-Path $PSScriptRoot 'backend\.env'

function Read-Secret([string]$prompt) {
    while ($true) {
        $secure = Read-Host -Prompt $prompt -AsSecureString
        $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
        try { $value = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr).Trim() }
        finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
        if ($value) { return $value }
        Write-Host 'Nothing was pasted. Please try again (right-click pastes in this window).' -ForegroundColor Yellow
    }
}

Write-Host ''
Write-Host 'FinAI: save your WhatsApp keys' -ForegroundColor Green
Write-Host 'What you paste is hidden on screen. Right-click in this window to paste.'
Write-Host ''
$lines = @()
if (Test-Path $envFile) { $lines = @([IO.File]::ReadAllLines($envFile)) }
function Test-Filled([string]$key) { [bool]($lines | Where-Object { $_ -match "^\s*$key\s*=\s*\S" }) }

# Ask only for what is still missing, so a key already saved (for example with Notepad) is kept.
$want = [ordered]@{}
if (Test-Filled 'FINAI_WA_ACCESS_TOKEN') { Write-Host 'Access token: already saved.' -ForegroundColor Green }
else { $want.FINAI_WA_ACCESS_TOKEN = Read-Secret 'Paste your WhatsApp access token, then press Enter' }
if (Test-Filled 'FINAI_WA_APP_SECRET') { Write-Host 'App secret: already saved.' -ForegroundColor Green }
else { $want.FINAI_WA_APP_SECRET = Read-Secret 'Paste your App secret (App settings > Basic > Show), then press Enter' }
$seen = @{}
for ($i = 0; $i -lt $lines.Count; $i++) {
    $key = ($lines[$i] -split '=', 2)[0].Trim()
    if ($want.Contains($key)) { $lines[$i] = "$key=$($want[$key])"; $seen[$key] = $true }
}
foreach ($key in $want.Keys) { if (-not $seen[$key]) { $lines += "$key=$($want[$key])" } }
[IO.File]::WriteAllLines($envFile, [string[]]$lines, (New-Object Text.UTF8Encoding $false))
$want = $null

Write-Host ''
Write-Host 'Saved. You can close this window.' -ForegroundColor Green
