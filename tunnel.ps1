# Gives the local FinAI API a public HTTPS address for Meta's WhatsApp webhook, free and without an
# account: a Cloudflare "quick tunnel" (https://<random>.trycloudflare.com -> the FinAI API on this computer).
# The API is found on ports 8000-8020 by its own name, so another program on 8000 is never tunnelled by mistake.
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

# Find FinAI's API: start.ps1 moves it off 8000 when another program holds that port.
$port = $null
# 127.0.0.1, not localhost: Windows PowerShell tries IPv6 first and loses about 2 s on every port.
$listening = (Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue).LocalPort
foreach ($p in 8000..8020) {
    if ($listening -notcontains $p) { continue }
    try {
        $spec = Invoke-RestMethod "http://127.0.0.1:$p/openapi.json" -TimeoutSec 5
        if ($spec.info.title -eq 'FinAI API') { $port = $p; break }
    } catch { }
}
if (-not $port) {
    Write-Host 'The FinAI API is not running. Start it first (.\start.ps1), then run this again.' -ForegroundColor Red
    exit 1
}
Write-Host "FinAI API found on port $port." -ForegroundColor Green

$log = Join-Path $env:TEMP 'finai-tunnel.log'
Remove-Item $log -ErrorAction SilentlyContinue
$proc = Start-Process $cf -ArgumentList 'tunnel', '--no-autoupdate', '--url', "http://127.0.0.1:$port" -NoNewWindow -PassThru -RedirectStandardError $log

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
