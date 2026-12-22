"""Find a working existing Astronaut interpreter, test and run without pip."""
import os
from pathlib import Path
import subprocess as sp
import sys


def gateway():
    script = r"""
$ErrorActionPreference = 'Stop'
$running = @(Get-Process | Where-Object { $_.ProcessName -match '(?i)(moomoo|futu).*opend|^opend$' })
if ($running.Count) {
    $running | Select-Object ProcessName,Id | Out-Host
    Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue |
        Where-Object { $running.Id -contains $_.OwningProcess } |
        Select-Object LocalAddress,LocalPort,OwningProcess | Out-Host
    exit 0
}
$w = New-Object -ComObject WScript.Shell
$paths = foreach ($folder in 'Programs','CommonPrograms','DesktopDirectory','CommonDesktopDirectory') {
    $base = [Environment]::GetFolderPath($folder)
    if ($base) {
        Get-ChildItem -LiteralPath $base -Filter '*OpenD*.lnk' -Recurse -ErrorAction SilentlyContinue |
            ForEach-Object { $w.CreateShortcut($_.FullName).TargetPath }
    }
}
$valid = @($paths | Sort-Object -Unique | Where-Object {
    $_ -and $_ -match '(?i)^[a-z]:.*(moomoo|futu).*opend[^\\]*\.exe$' -and
    $_ -notmatch '(?i)unins|setup|install' -and (Test-Path -LiteralPath $_ -PathType Leaf)
} | Where-Object {
    $sig = Get-AuthenticodeSignature -LiteralPath $_
    $sig.Status -eq 'Valid' -and $sig.SignerCertificate.Subject -match '(?i)CN="?(Futu|Moomoo)\b'
})
if ($valid.Count -eq 1) {
    Write-Host "Opening signed OpenD:" $valid[0]
    Start-Process -FilePath $valid[0] -WorkingDirectory (Split-Path $valid[0])
} else { Write-Host 'No unique signed shortcut found. Open your existing OpenD application manually.' }
"""
    try:
        sp.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script], timeout=30, check=True)
    except (OSError, sp.SubprocessError):
        print("Automatic discovery unavailable. Open OpenD manually.")
    print("Sign in inside OpenD if prompted. Detecting API port.",flush=True)

root = Path(__file__).resolve().parent
base = Path(os.environ["LOCALAPPDATA"])/"Ameiva"/"environments"
candidates = sorted(base.glob("py313-*/Scripts/python.exe"), key=lambda p:p.stat().st_mtime, reverse=True)
for py in [*candidates, Path(sys.executable)]:
    try:
        check = sp.run([str(py), "-B", "-c", "import moomoo, astronaut_opend, astronaut_live_brain, ameiva_integrity"], cwd=root, timeout=45)
    except (OSError, sp.TimeoutExpired):
        continue
    if not check.returncode:
        print("Reusing", py, flush=True)
        print("Offline tests only (no broker login)", flush=True)
        sp.run([str(py), "-B", "-m", "unittest", "-b", "test_astronaut_opend", "test_opend_coverage", "test_live_brain", "test_astronaut_desk", "test_astronaut_broker", "test_astronaut_remote"], cwd=root, check=True)
        print("Starting real gateway check", flush=True)
        gateway()
        raise SystemExit(sp.call([str(py), "-B", "-u", "astronaut_opend.py", *(sys.argv[1:] or ["--coverage"])], cwd=root))
raise SystemExit("No working existing Astronaut Python with moomoo, scipy, exchange_calendars and timezone data. Nothing installed.")

