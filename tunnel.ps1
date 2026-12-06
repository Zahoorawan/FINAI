# Gives the local FinAI API a public HTTPS address for Meta's WhatsApp webhook, free and without an
# account: a Cloudflare "quick tunnel" (https://<random>.trycloudflare.com -> http://localhost:8000).
# Start the API first (.\start.ps1). Keep this window open while you use WhatsApp; Ctrl+C stops it.
# The address changes every time the tunnel starts, so paste the new one into Meta each time.
$ErrorActionPreference = 'Stop'

function Find-Cloudflared {
    $cmd = Get-Command cloudflared -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    foreach ($p in @("${env:ProgramFiles(x86)}\cloudflared\cloudflared.exe", "$env:ProgramFiles\cloudflared\cloudflared.exe",
                     "$env:LOCALAPPDATA\Microsoft\WinGet\Links\cloudflared.exe")) {
        if (Test-Path $p) { return $p }
    }
    return $null
}

$cf = Find-Cloudflared
if (-not $cf) {
    Write-Host 'cloudflared is not installed; installing it with winget (Cloudflare.cloudflared)...' -ForegroundColor Yellow
    winget install --id Cloudflare.cloudflared --exact
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
    $cf = Find-Cloudflared
    if (-not $cf) { throw 'cloudflared was not found after installing. Open a new PowerShell window and run .\tunnel.ps1 again.' }
}

try { Invoke-RestMethod http://localhost:8000/api/health -TimeoutSec 3 | Out-Null }
catch { Write-Host 'The FinAI API is not answering on http://localhost:8000. Start it first (.\start.ps1).' -ForegroundColor Yellow }

$log = Join-Path $env:TEMP 'finai-tunnel.log'
Remove-Item $log -ErrorAction SilentlyContinue
$proc = Start-Process $cf -ArgumentList 'tunnel', '--no-autoupdate', '--url', 'http://localhost:8000' -NoNewWindow -PassThru -RedirectStandardError $log

$url = $null
for ($i = 0; $i -lt 60 -and -not $url; $i++) {
    Start-Sleep -Seconds 1
    if (Test-Path $log) {
        $m = Select-String -Path $log -Pattern 'https://[a-z0-9-]+\.trycloudflare\.com' | Select-Object -First 1
        if ($m) { $url = $m.Matches[0].Value }
    }
    if ($proc.HasExited) { break }
}
if (-not $url) {
    Write-Host "The tunnel did not start. Its log is in $log" -ForegroundColor Red
    if (-not $proc.HasExited) { Stop-Process -Id $proc.Id }
    exit 1
}

Write-Host ''
Write-Host 'Public address ready. In your Meta app: WhatsApp > Configuration > Webhook > Edit, paste:' -ForegroundColor Green
Write-Host ''
Write-Host "  Callback URL:  $url/api/whatsapp/webhook"
Write-Host '  Verify token:  the value of FINAI_WA_VERIFY_TOKEN in backend\.env'
Write-Host ''
Write-Host 'Then press "Verify and save", and under Webhook fields subscribe to "messages".'
Write-Host 'Keep this window open. Ctrl+C stops the tunnel.'
try { Wait-Process -Id $proc.Id }
finally { if (-not $proc.HasExited) { Stop-Process -Id $proc.Id } }
