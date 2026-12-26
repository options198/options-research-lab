# Ameiva R24 — ticker research workstation

Search for a US-listed stock or ETF (including an untracked ticker). The local service retrieves completed, regular-session OHLCV bars through the existing yfinance dependency, with 1D/5D/1M/3M/1Y views, candle/volume display, crosshair values, a 20-bar average, zoom and earlier/later navigation. Vendor availability and exchange real-time status are unverified. No fabricated or repaired bars. During an open session 1D shows the latest session with completed vendor bars; outside it, the most recently returned completed session. A daily bar must have reached the actual exchange-calendar close. All dates and time ranges are visible.

Quantitative context includes trailing close returns, SMA, realized volatility, ATR, volume, SPY matched-session-relative return, opposing technical evidence and exploratory regime-conditioned 1- and 5-session historical return distributions. The sample uses unadjusted closes and is not a calibrated forecast; corporate actions, missing sessions, selection and execution effects are not independently audited. No option payout or win rate is inferred from a stock pattern.

The catalyst review distinguishes consensus evidence, reported actuals and reaction. Where a matching canonical decision packet contains a discrepancy engine result, the original packet's descriptive surprise is visible. It never promotes cached or synthetic data into alerts. Canonical contract cards preserve original model outputs, premium-risk and stress-EV metrics, with data vintage/identity and rejection reasons. Existing live research alert gates are unchanged.

Ask Ameiva includes the selected ticker's on-demand data in deterministic research context; a hosted model can only be used after explicit local opt-in, existing environment configuration and rights clearance. It is not required for charting. The options source configuration from R23 is unchanged. Moomoo discovery is still limited to configured symbols; a stock chart is not evidence of a timestamped option quote.

## Windows acceptance checks
- Stop the old terminal normally, extract R24, launch from the extracted folder (START_AMEIVA.bat). Retain your R23 evidence and configuration; this update does not migrate local journals.
- Search SPY, NVDA, then a stock outside the scanner. Change timeframes, zoom, pan, and hover. Confirm the 15-second desk polling does not reset chart controls.
- Ask why an opposing case could invalidate a move. Verify the selected ticker and actual daily data are included. Compare with your broker; no real-time entitlement is claimed.
- During the next regular session, inspect options feed status, exact timestamps and canonical evidence. After-hours bid/ask availability does not authenticate exchange time. Keep PASS when missing.
- No broker orders or paid model calls are made by installing or opening R24.
