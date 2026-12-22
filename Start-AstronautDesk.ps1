$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:ASTRONAUT_READ_POSITIONS = '1'
$env:AMEIVA_ENABLE_LOCAL_LLM = '1'
$env:AMEIVA_OLLAMA_MODEL = 'qwen3:4b-instruct'
$env:Path += ";$env:LOCALAPPDATA\Programs\Ollama"
Remove-Item Env:ASTRONAUT_PHONE_IP -ErrorAction SilentlyContinue
if ($env:ASTRONAUT_REMOTE -ne "1" -and $env:ASTRONAUT_DESKTOP_ONLY -ne "1") {
try {
    $net = Get-NetConnectionProfile | Where-Object {
        $_.NetworkCategory -eq 'Private' -and $_.IPv4Connectivity -ne 'Disconnected'
    } | Sort-Object @{Expression={if ($_.IPv4Connectivity -eq 'Internet') {0} else {1}}} | Select-Object -First 1
    if ($net) {
        $ip = Get-NetIPAddress -AddressFamily IPv4 -InterfaceIndex $net.InterfaceIndex |
          Where-Object { $_.AddressState -eq 'Preferred' -and $_.IPAddress -match '^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)' } |
          Select-Object -ExpandProperty IPAddress -First 1
        if ($ip) { $env:ASTRONAUT_PHONE_IP = $ip }
    }
} catch { Write-Warning 'Private network discovery failed.' }
if (!$env:ASTRONAUT_PHONE_IP) { Write-Warning 'No private LAN available. Desktop only.' }
}
if (-not ('AstronautPower' -as [type])) {
    Add-Type -TypeDefinition 'using System.Runtime.InteropServices; public class AstronautPower { [DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint flags); }'
}
try {
    [void][AstronautPower]::SetThreadExecutionState(2147483649)
    do {
        py -3.13 -B -u start_opend.py
        if ($env:ASTRONAUT_CONTINUOUS -ne '1' -or $LASTEXITCODE -eq 0) { break }
        Write-Warning "Desktop stopped with exit code $LASTEXITCODE. Retrying in 60 seconds."
        Start-Sleep -Seconds 60
        if (Get-NetTCPConnection -State Listen -LocalPort 8787 -ErrorAction SilentlyContinue) {
            throw 'Another application already owns port 8787.'
        }
    } while ($true)
    if ($LASTEXITCODE -ne 0) { throw "Desk stopped with exit code $LASTEXITCODE" }
} finally {
    [void][AstronautPower]::SetThreadExecutionState(2147483648)
}
