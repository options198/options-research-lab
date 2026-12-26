[CmdletBinding()]
param([switch]$AtLogon,[switch]$RemoveLogon)
$ErrorActionPreference = 'Stop'
$taskName = 'Astronaut Moomoo Archive'
Set-Location -LiteralPath $PSScriptRoot
if ($RemoveLogon) {
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
    return
}
if ($AtLogon) {
    $user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
    $action = New-ScheduledTaskAction -Execute "$PSHOME\powershell.exe" -Argument ('-NoProfile -File "' + $PSCommandPath + '"') -WorkingDirectory $PSScriptRoot
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
    $settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 2)
    $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null
    Start-ScheduledTask -TaskName $taskName
    Write-Host 'Desktop startup requested. Verify subscriptions and prints in Market Memory.'
    return
}
if (Get-NetTCPConnection -State Listen -LocalPort 8787 -ErrorAction SilentlyContinue) {
    Write-Warning 'Desk port already in use. No second reader started. Check the running version.'
    return
}
$env:ASTRONAUT_DESKTOP_ONLY = '1'
$env:ASTRONAUT_ARCHIVE = '1'
$env:ASTRONAUT_CONTINUOUS = '1'
$env:ASTRONAUT_READ_POSITIONS = '0'
$env:ASTRONAUT_REMOTE = '0'
Remove-Item Env:ASTRONAUT_PHONE_IP -ErrorAction SilentlyContinue
py -3.13 -B -m py_compile astronaut_archive.py astronaut_positioning.py
if ($LASTEXITCODE -ne 0) { throw 'Archive module validation failed.' }
py -3.13 -B -u start_opend.py
if ($LASTEXITCODE -ne 0) { throw 'Astronaut desktop stopped.' }
