# R23 data-feed readiness (private research only)

R22 runs without provider credentials. Do not turn on a quote adapter until the user has confirmed existing API market-data access and permission to retain the data.

## Moomoo route
- Install/login to official OpenD and finish API agreements. Desktop app quote access is not necessarily API access.
- Confirm US option API entitlement and local research storage rights. No account deposit or purchase is required by this software.
- Close the old Ameiva launcher normally. In a PowerShell window opened in the extracted R23 directory, set:
  ```powershell
  $env:AMEIVA_MOOMOO_EXISTING_RIGHTS = "1"
  $env:AMEIVA_MOOMOO_AUTO_DISCOVERY = "1"
  $env:AMEIVA_MOOMOO_SYMBOLS = "SPY,QQQ"
  Remove-Item Env:AMEIVA_MOOMOO_CODES -ErrorAction SilentlyContinue
  .\START_AMEIVA.bat
  ```
- Bootstrap adds the official moomoo-api SDK only with that explicit opt-in; isolated dependency install has not been tested against an actual Windows OpenD session.
- During the regular US equity session, autodiscovery reads the actual option chain for at most two configured underlyings, picks nearest strikes on both sides of the nearest expiration with both sides present, and passes provider-returned codes to the existing read-only recorder. At most 16 codes. Fresh regular-session stock observations are required. This is data collection, not recommended contracts.
- Moomoo capture preserves provider-receipt and locally received timestamps. It does not convert them into exchange quote timestamps or infer standard deliverables, entitlement, independence, or execution eligibility.

## Alpaca route
Existing R22 provider supports opt-in OPRA snapshots and streaming with valid local credentials and existing data/recording rights. Free indicative is not equivalent to OPRA. No API key should be pasted into chat or committed. No subscription purchases or orders are performed by this software.

## Coverage audit
A minute-level supervisor records immutable hash-named JSON in `%USERPROFILE%\ameiva_feed_audit`. Empty/missing/stale observations are recorded, including option metadata rejection counts, stream status, provider worker state. The records are coverage evidence, not per-tick decisions or complete alert capture. Actual canonical research still requires valid evidence components and independent forecast validation.
