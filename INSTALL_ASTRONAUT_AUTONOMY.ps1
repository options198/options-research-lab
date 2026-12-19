# Installs only a current-user, interactive logon task. No admin, passwords, orders or new data fees.
[CmdletBinding()]
param(
  [switch]$UseExistingMoomooRights,
  [switch]$EnableLocalModel,
  [switch]$StartNow,
  [switch]$Stop,
  [switch]$Remove
)
$ErrorActionPreference = 'Stop'
$Name = 'Astronaut Options Intelligence Research'
$Root = $PSScriptRoot
$StopFile = Join-Path $env:USERPROFILE 'astronaut_autonomous.stop'
if ($Stop -or $Remove) {
  New-Item -ItemType File -Path $StopFile -Force | Out-Null
  Write-Host 'Graceful stop requested. Watchdog checks the marker before and during each child run.'
  if ($Stop -and !$Remove) { exit 0 }
}
if ($Remove) {
  $existing = Get-ScheduledTask -TaskName $Name -ErrorAction SilentlyContinue
  if ($existing) { Unregister-ScheduledTask -TaskName $Name -Confirm:$false }
  Write-Host 'Autostart removed. If the current research process is still running, close its own task normally. Market files were not deleted.'
  exit 0
}
foreach ($File in @('setup_ameiva.py','astronaut_autonomous.py','noesis_workspace.py','requirements.txt')) {
  if (!(Test-Path -LiteralPath (Join-Path $Root $File) -PathType Leaf)) { throw "Missing $File. Extract the entire integration release to a permanent folder." }
}
$Py = (Get-Command py.exe -ErrorAction Stop).Source
$Version = $null
foreach ($Candidate in @('-3.13','-3.12','-3.11')) {
  & $Py $Candidate -c "import struct,sys; sys.exit(0 if sys.version_info[:2] in ((3,11),(3,12),(3,13)) and struct.calcsize('P')==8 else 1)" 2>$null
  if ($LASTEXITCODE -eq 0) { $Version = $Candidate; break }
}
if (!$Version) { throw 'Install supported 64-bit CPython 3.13 and the Windows Python Launcher.' }
$Who = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$Setup = Join-Path $Root 'setup_ameiva.py'
$Args = "$Version -u `"$Setup`" --autonomous"
if ($UseExistingMoomooRights) { $Args += ' --existing-moomoo-rights' }
if ($EnableLocalModel) { $Args += ' --local-model' }
$Action = New-ScheduledTaskAction -Execute $Py -Argument $Args -WorkingDirectory $Root
$Trigger = New-ScheduledTaskTrigger -AtLogOn -User $Who
$Principal = New-ScheduledTaskPrincipal -UserId $Who -LogonType Interactive -RunLevel Limited
$Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 5) -ExecutionTimeLimit ([TimeSpan]::Zero)
$Existing = Get-ScheduledTask -TaskName $Name -ErrorAction SilentlyContinue
if ($Existing -and $Existing.State -eq 'Running') { throw 'The current Astronaut task is running. Stop it normally before changing its configuration.' }
Register-ScheduledTask -TaskName $Name -Action $Action -Trigger $Trigger -Principal $Principal -Settings $Settings -Description 'Private research; local-only; no order submission. Requires signed-in Windows session.' -Force | Out-Null
$Installed = Get-ScheduledTask -TaskName $Name
Write-Host "Registered: $($Installed.TaskName) / $($Installed.State)"
Write-Host "Moomoo existing-rights enabled: $UseExistingMoomooRights; Ollama enabled: $EnableLocalModel"
Write-Host "Status file: $env:USERPROFILE\astronaut_autonomous_status.json"
Write-Host "Desk: http://127.0.0.1:8766/ (actual port recorded in status file)"
Write-Host 'OpenD must be signed in separately. This installer does not grant quote rights, bypass login, expose a public port or submit orders.'
if ($StartNow) { Remove-Item -LiteralPath $StopFile -ErrorAction SilentlyContinue; Start-ScheduledTask -TaskName $Name; Write-Host 'Task start requested; verify the status file and /api/data-readiness.' }
