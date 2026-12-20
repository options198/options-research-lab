# R37 startup recovery

R36 Windows log confirmed 35 passing preflight tests, installed Qwen, successful
checkout, and a 300-second timeout waiting for astronaut_boot.py. This is not a
verified model-generation or quote failure diagnosis. The underlying cause of
the missing heartbeat is unknown until the owned backend logs are observed.

Changes:
- Resume the existing worker directly, through its existing OS lock. Preserve
  the registered startup task; no new task, paid feed, model or dependency.
- Confirm current revision and exact owned process ID on the lightweight
  /api/pulse endpoint, without waiting for optional module checks, market data
  or Qwen. Background startup and worker registration state remain separate.
- Register workers in a background thread and spread initial starts to reduce
  startup load. Startup failure is visible in the pulse and terminal log.
- The updater stops only its existing owned process family using the stop
  marker, tests the Git object, never deletes historical data, and does not
  abort a still-running backend because a nested launcher timed out. On
  incomplete startup print bounded local log tails for diagnosis.
- Prioritize real ticker analysis over the standalone Qwen probe and macro
  summary. Allow 420s for local inference, limit context footprint, retain a
  local 4B model in memory, and retry structured JSON compatibility only for
  HTTP 400; the same receipt and evidence gates are applied to both responses.
- Complete the first historical data acquisition pass before fetching optional
  ticker headlines. Existing dates and provenance are retained.
- Actual observations and real model replies remain required; PASS and
  no-execution policy are unchanged.

The integration test simulates slow registration while querying the actual
HTTP pulse; no broker or model traffic is generated in that test. Actual
Windows process behavior and Qwen's model output still need runtime validation.
