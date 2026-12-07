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
$token = Read-Secret 'Paste your WhatsApp access token, then press Enter'
$secret = Read-Secret 'Paste your App secret, then press Enter'

$lines = @()
if (Test-Path $envFile) { $lines = @([IO.File]::ReadAllLines($envFile)) }
$want = [ordered]@{ FINAI_WA_ACCESS_TOKEN = $token; FINAI_WA_APP_SECRET = $secret }
$seen = @{}
for ($i = 0; $i -lt $lines.Count; $i++) {
    $key = ($lines[$i] -split '=', 2)[0].Trim()
    if ($want.Contains($key)) { $lines[$i] = "$key=$($want[$key])"; $seen[$key] = $true }
}
foreach ($key in $want.Keys) { if (-not $seen[$key]) { $lines += "$key=$($want[$key])" } }
[IO.File]::WriteAllLines($envFile, [string[]]$lines, (New-Object Text.UTF8Encoding $false))
$token = $null; $secret = $null

Write-Host ''
Write-Host 'Saved. You can close this window.' -ForegroundColor Green
