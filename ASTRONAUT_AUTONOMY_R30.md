# Astronaut R30: autonomous local research candidate

This extends the consolidated R29 branch, not a separate product. No orders, paid
data activation, live model promotion, public network listener, or account writes.
The local host must remain awake, networked, and signed in. The research supervisor
does not and must not bypass OpenD authentication, MFA, market-data rights, or
license restrictions.

## Install once on the Windows host
Use a reviewed exact-head release of this branch, extracted to a permanent local
folder (not ZIP Preview, not a temporary Downloads subfolder that will be deleted).
Close any previous Ameiva terminal normally. Install supported 64-bit Python 3.13
with the Windows launcher if it is absent; the existing dependency bootstrap
retains the hash-isolated virtual environment. Start official Moomoo OpenD and sign
in, check account quote-data rights and authorized local capture. Optional local
intelligence requires Ollama running and the already installed qwen3:4b-instruct.
No credentials need to be pasted into a script, repository, or chat.

In PowerShell opened in the extracted root, after checking the script, run:
```powershell
.\INSTALL_ASTRONAUT_AUTONOMY.ps1 -UseExistingMoomooRights -EnableLocalModel -StartNow
```
Omit switches for services you do not already have or have not authorized. If
PowerShell blocks the file because it was downloaded, inspect it, verify the
release hashes and unblock that single reviewed script (do not change
machine-wide execution policy).
For SEC issuer collection only, set a genuine identifying SEC user-agent in the
Windows user's environment before starting the task. The launcher enables SEC
collection for configured CIKs only when that variable exists; it disables all
OPRA/hosted model purchase paths. SEC source coverage is not a macro calendar.

The installer registers **Astronaut Options Intelligence Research**, current user,
interactive logon, least privilege, no stored password. The watchdog launches the
existing server without a browser; it will only restart its own child PID.
It uses a singleton lock, finite health deadlines, bounded exponential restart
backoff, rotating local process logs, and an atomic status file. It does not stop
an older installation or a different application. Scheduled Task settings retry
bootstrap failures up to three times; Windows sleep, shutdown, forced termination,
local endpoint/rights outages and logon authentication still need real host
acceptance. No automatic installer updates or code pulls take place.

## Confirm the app is actually working
After starting, wait for the status JSON to exist and show a recent RUNNING
heartbeat. This is process liveness, not market-data confirmation:
```powershell
Get-Content "$env:USERPROFILE\astronaut_autonomous_status.json"
$s = Get-Content "$env:USERPROFILE\astronaut_autonomous_status.json" | ConvertFrom-Json
Invoke-RestMethod "http://127.0.0.1:$($s.port)/api/data-readiness" | ConvertTo-Json -Depth 12
Start-Process "http://127.0.0.1:$($s.port)/"
```
Inspect `astronaut_terminal.log` if the process cannot start. The desk's Next
Session > Live system readiness panel displays the per-component status.
The official Treasury daily worker polls the documented monthly XML endpoint,
records retrieved input hashes, local knowledge time and effective dates, never
invents publication timestamps or calls these data intraday. When the worker
fails or receipt ages out, the readiness panel does not expose the old curve
as current. It is an observational supplement, not an option pricing input yet.

## Acceptance gates
1. Existing rights + actual login and market subscription, fresh provider event
   times for equities and options, compare to second authorized source.
2. Calendar-aware regular close and gap-free intraday volume, VWAP reconciliation.
3. Synchronized breadth with known coverage, historical adjusted returns and RV.
4. Actual Treasury receipt and check date/yield against Treasury source; official
   daily is not intraday.
5. Complete bid/ask/size, timestamps, contract metadata; verified rate/dividend
   inputs and independent American-model IV/Greeks reconciliation.
6. Verified SEC + macro agency + issuer calendar (no fabricated expectations).
7. Read-only explicitly scoped account positions, not inferred positions.
8. Immutable prospective outcomes; calibration and net costs, not fabricated
   historical performance. Continue PASS.

A runtime process can be healthy when every feed is unavailable. The readiness
API therefore reports PARTIAL, not READY, until real missing dependencies are
solved. The process watchdog and data readiness are separate checks.

## Stop or remove
Use Task Scheduler to inspect the task. To request a graceful stop of the owned child, run
`INSTALL_ASTRONAUT_AUTONOMY.ps1 -Stop`. The stop marker persists until reinstall/start
with `-StartNow`. To remove future automatic startup run
`INSTALL_ASTRONAUT_AUTONOMY.ps1 -Remove`. This does not delete journals or
unconditionally terminate processes. Verify the STOPPED_BY_REQUEST status and localhost port; do not kill unrelated
processes or infer a stale watchdog file is live. After removing
the task, old status files are historical, not proof of liveness.

## Verification
Python unit tests exercise watchdog recovery with injected children/clocks, lock
release, official-style XML parsing, immutable receipts, rejection of bad/future
data, failed-job/stale handling and research-only readiness. HTTP regression
checks pulse PID and eleven components. PowerShell task registration, OpenD
entitlement, live retrieval and Windows sleep/restart have not been executed from
the Linux research environment. Branch remains draft until independent review and
real acceptance evidence.
