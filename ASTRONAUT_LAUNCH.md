# Astronaut · one-command research startup

Use Windows PowerShell 5.1 from the existing Git checkout. The first invocation should fetch and run the reviewed Git object by SHA. After that, from that checkout run `py -3.13 -B -u launch_astronaut.py (git rev-parse HEAD)` to check the installed revision again. Use the same pinned revision for reproducibility.

The launcher starts the existing Ollama server if needed and requires the locally installed qwen3:4b-instruct tag. It runs the existing R46 updater with the existing Python environment, checks the owned loopback backend and journal, then waits for an available inference slot. A short READY generation checks the loaded model digest and never counts as a ticker review. Do not interrupt updates. Once “Watching” appears, Ctrl+C closes monitoring only. The observation window is three hours. No subscription, extra task, new model or trade is requested.

The watch prints current daily data count, coverage of all daily models, matching model-backed reviews, separate fresh dual evidence, unavailable streams, queue errors and frozen learning records. A successful return indicates daily coverage and an AI check only. A nonzero exit can leave a working backend processing data. Check its printed URL and /api/feed-check before restarting.

## Release acceptance map

| Scope | Evidence still required |
|---|---|
| R46 adaptive research | Mature pre-open plans paired with actual later observations |
| R47 data integrity | Current synchronized feed and permission evidence for each contract |
| R48 catalysts | Expectations available before publication, later verified reaction |
| R49 horizons | Scored forecast distributions on unseen session targets |
| R50 volatility | Verified IV paths and defensible independent premium reference |
| R51 hypothesis selection | Day-balanced comparisons against fixed and omitted-signal baselines |
| R52 psychology | Time-aligned sector, market and catalyst evidence |
| R53 contracts | Exact contract entry, exit, spread, slippage and missing-fill records |
| R54 portfolio | Position reconciliation, concentration and stress tests |
| R55 validation | Independent replication and untouched out-of-sample performance after costs |
| R56 terminal | Phone authentication, notification and delivery testing |
| R57 distribution | Clean-install, upgrade, recovery and release acceptance across supported hosts |

The launcher does not declare these gates passed. Keep the desk private and execution disabled.
