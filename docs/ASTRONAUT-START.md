# Astronaut research workspace

## Build entry points

Keep the repository root on the Python import path. Legacy Ameiva and Noesis modules are active dependencies. Preserve filenames when importing into another platform.

| Area | Entry |
| --- | --- |
| Windows monitor | start_opend.py |
| Local dashboard and process supervision | astronaut_opend.py |
| OpenD feed, credentials check and subscription discovery | opend_coverage.py |
| Overnight coordinator and checkpoints | astronaut_overnight.py |
| Daily history and model computation | astronaut_research_cache.py, astronaut_quant_r38.py |
| Qwen queue, local inference and evidence checks | astronaut_live_brain.py, astronaut_brief_r33.py, ameiva_ollama_r26.py |
| Separate legacy terminal | noesis_workspace.py |

## Windows run

Use an existing installation with Python 3.13, moomoo, exchange_calendars, NumPy, SciPy, yfinance and local Ollama with qwen3:4b-instruct. From the extracted root run `py -3.13 -B start_opend.py`. Use one instance. Keep the laptop awake, powered and online. OpenD must be signed in for live coverage.

The offline test suite runs before startup. Historical work uses completed daily models. Missing models trigger a separate daily cache refresh. Allow 30 minutes after the closing bell for the source to finalize. Check the target session and review count in the dashboard. Receipts are stored under ~/AstronautData/overnight by exchange date. Missing evidence remains pending. A checkpoint is a local record, not independent authentication.

The XNYS calendar switches collection at the open. OpenD discovery, login, subscription quotas and fresh market observations determine live coverage. Intraday scenarios require 12 contiguous completed five-minute candles. No automated execution.

## Other platforms

Use the private source archive in a private project. No local credentials, option subscriptions, model weights or personal runtime caches are supplied by the archive. Windows discovery uses PowerShell and loopback. A hosted builder needs a separate authorized data adapter and inference service. Do not expose OpenD or Ollama ports publicly. Test offline from the root with `python -m unittest -b test_astronaut_opend test_opend_coverage test_live_brain`. These tests simulate provider and inference responses.
