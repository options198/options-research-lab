[CmdletBinding()]
param([switch]$AlwaysOn, [switch]$DesktopOnly, [switch]$SetupTailscale, [switch]$Notify)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:Path += ";$env:ProgramFiles\Tailscale;$env:LOCALAPPDATA\Programs\Ollama"
$env:ASTRONAUT_REMOTE='1'
$env:ASTRONAUT_LOCAL_PORT='11434'
Remove-Item Env:ASTRONAUT_NOTIFY_TOPIC -ErrorAction SilentlyContinue
if ($DesktopOnly) {
    if ($AlwaysOn) {
        $env:ASTRONAUT_CONTINUOUS='1'
        try {
            $path = Join-Path ([Environment]::GetFolderPath('Startup')) 'Astronaut Desktop.lnk'
            $link = (New-Object -ComObject WScript.Shell).CreateShortcut($path)
            $link.TargetPath = Join-Path $PSHOME 'powershell.exe'
            $link.Arguments = '-NoProfile -ExecutionPolicy RemoteSigned -File "' + $PSCommandPath + '" -DesktopOnly -AlwaysOn'
            $link.WorkingDirectory = $PSScriptRoot
            $link.Save()
            Write-Host "Windows sign-in launch enabled. Remove this shortcut to disable: $path"
        } catch { Write-Warning "Sign-in launch unavailable: $_" }
    }
    $env:ASTRONAUT_REMOTE='0' 
    $env:ASTRONAUT_DESKTOP_ONLY='1'
    if (Get-NetTCPConnection -State Listen -LocalPort 8787 -ErrorAction SilentlyContinue) {
        throw 'Desktop port 8787 is busy. Stop the previous Astronaut desk before restarting.'
    }
} else {
if (!(Get-Command tailscale.exe -ErrorAction SilentlyContinue) -and $SetupTailscale) {
    if (Get-Command winget.exe -ErrorAction SilentlyContinue) {
        Write-Host 'Setting up Tailscale for the first time. Existing software is preserved.'
        winget.exe install --id Tailscale.Tailscale --exact --source winget --no-upgrade
    }
}
if (Get-Command tailscale.exe -ErrorAction SilentlyContinue) {
    try {
        $state = tailscale.exe status --json | ConvertFrom-Json
        if ($state.BackendState -ne 'Running') {
            Write-Host 'Complete Tailscale sign-in using your personal account.'
            tailscale.exe up --timeout=120s
        }
    } catch { Write-Warning 'Check Tailscale sign-in. The desktop can still run.' }
} else { Write-Warning 'Tailscale missing. Desktop only.' }

if ($Notify) {
    $dir=Join-Path $HOME 'AstronautData'
    New-Item -ItemType Directory -Path $dir -Force | Out-Null
    $file=Join-Path $dir 'alert-topic.txt'
    if (!(Test-Path $file)) {
        py -3.13 -c "from pathlib import Path;import secrets;(Path.home()/'AstronautData'/'alert-topic.txt').write_text(secrets.token_hex(24))"
    }
    $topic=(Get-Content -LiteralPath $file -Raw).Trim()
    if ($topic -notmatch '^[a-f0-9]{48}$') { throw 'Invalid alert topic' }
    $env:ASTRONAUT_NOTIFY_TOPIC=$topic
    Write-Host "Subscribe privately in ntfy on iPhone, server ntfy.sh, topic $topic"
}
}
function Test-AstronautQwen([int]$Port) {
    $base="http://127.0.0.1:$Port"
    try {
        $list=Invoke-RestMethod "$base/api/tags" -TimeoutSec 6
        if ($list.models.name -notcontains 'qwen3:4b-instruct') {
            Write-Warning "Missing qwen3:4b-instruct. Installed models: $($list.models.name -join ', ')"
            return 'missing'
        }
        $body=@{model='qwen3:4b-instruct';stream=$false;think=$false;keep_alive=-1;messages=@(@{role='user';content='Return just READY.'});options=@{num_ctx=4096;num_predict=32;temperature=0}} | ConvertTo-Json -Depth 6
        $result=Invoke-RestMethod "$base/api/chat" -Method Post -ContentType 'application/json' -Body $body -TimeoutSec 180
        if ($result.done -and $result.model -eq 'qwen3:4b-instruct' -and $result.eval_count -gt 0 -and $result.message.content.Trim() -match '^READY[.!]?$') {return 'ready'}
        return 'unexpected response'
    } catch { Write-Warning $_.Exception.Message; return 'unavailable' }
}
$owned=$null
try {
    $health=Test-AstronautQwen 11434
    if ($health -eq 'unavailable' -and (Get-Command ollama.exe -ErrorAction SilentlyContinue)) {
        if (Get-NetTCPConnection -State Listen -LocalPort 11439 -ErrorAction SilentlyContinue) {
            $health=Test-AstronautQwen 11439
            if ($health -eq 'ready') { $env:ASTRONAUT_LOCAL_PORT='11439' }
        } else {
            $env:OLLAMA_HOST='127.0.0.1:11439'
            $env:OLLAMA_NUM_PARALLEL='1'
            $env:OLLAMA_MAX_LOADED_MODELS='1'
            $env:OLLAMA_NO_CLOUD='1'
            $env:ASTRONAUT_LOCAL_PORT='11439'
            $owned=Start-Process -FilePath (Get-Command ollama.exe).Source -ArgumentList 'serve' -WindowStyle Hidden -PassThru
            Start-Sleep -Seconds 6
            $health=Test-AstronautQwen 11439
        }
    }
    Write-Host "Qwen generation check on $env:ASTRONAUT_LOCAL_PORT = $health"
    if ($health -ne 'ready') { Write-Warning 'Generation unconfirmed. Desk will report the retry state.' }
    & "$PSScriptRoot\Start-AstronautDesk.ps1"
} finally {
    if ($owned -and !$owned.HasExited) { $owned.Kill() }
}
