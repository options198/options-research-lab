# Windows PowerShell 5.1 or later. Run in an existing Astronaut installation.
[CmdletBinding()]
param(
    [ValidatePattern('^[0-9a-fA-F]{40}$')][string]$Revision,
    [switch]$StatusOnly
)
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
$originalPath = $env:Path
$originalLLM = $env:AMEIVA_ENABLE_LLM
try {
    $env:Path += ";$env:ProgramFiles\Git\cmd;$env:ProgramFiles\GitHub CLI"
    $env:AMEIVA_ENABLE_LLM = '0'
    $head = git rev-parse --verify HEAD
    if ($LASTEXITCODE -ne 0) { throw 'Existing Git checkout required.' }
    if (-not $Revision) { $Revision = $head }
    $Revision = $Revision.ToLowerInvariant()
    if ($StatusOnly -and $Revision -ne $head) { throw 'Check the currently installed revision only.' }
    if (-not $StatusOnly -and (Test-Path -LiteralPath "$HOME\astronaut_autonomous.stop")) {
        throw 'Existing supervisor stop request preserved.'
    }
    if ($Revision -ne $head) {
        $url = git remote get-url origin
        if ($LASTEXITCODE -ne 0 -or $url -notmatch '^(https://github\.com/|git@github\.com:)options198/options-research-lab(\.git)?/?$') {
            throw 'Update requires the canonical Astronaut origin.'
        }
        git fetch --no-tags origin $Revision
        if ($LASTEXITCODE -ne 0) { throw 'Could not fetch requested revision.' }
    }
    # Load the exact Git object. Keep Python source out of PowerShell quoting.
    $driver = @'
import json, subprocess, sys
from pathlib import Path
target, mode = sys.argv[1:]
def git(*args):
    return subprocess.check_output(['git', *args])
root = Path.cwd().resolve()
if Path(git('rev-parse', '--show-toplevel').decode().strip()).resolve() != root:
    raise SystemExit('Expected repository root.')
if git('status', '--porcelain', '--untracked-files=no').strip():
    raise SystemExit('Local tracked edits preserved. Launch cancelled.')
if git('rev-parse', '--verify', target + '^{commit}').decode().strip() != target:
    raise SystemExit('Expected an exact commit.')
sys.path.insert(0, str(root))
launch = {'__name__':'pinned_launcher'}
exec(compile(git('show', target + ':launch_astronaut.py'), 'launch_astronaut.py', 'exec'), launch)
if mode == 'status':
    import astronaut_boot
    url = astronaut_boot.ready()
    if not url:
        raise SystemExit('Owned backend not confirmed.')
    feed = launch['request'](url + '/api/feed-check', timeout=20)
    print(url, 'PASS / research only', target)
    print(json.dumps(launch['snapshot'](feed), indent=2))
else:
    print('Astronaut research revision', target, flush=True)
    sys.exit(launch['main'](target))
'@
    $mode = if ($StatusOnly) { 'status' } else { 'start' }
    $driver | py -3.13 -B -u - $Revision $mode
    if ($LASTEXITCODE -ne 0) { throw "Astronaut verification incomplete (exit $LASTEXITCODE). See diagnostics above." }
}
finally {
    $env:Path = $originalPath
    $env:AMEIVA_ENABLE_LLM = $originalLLM
    Pop-Location
}
