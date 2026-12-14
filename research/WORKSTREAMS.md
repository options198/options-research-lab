# Shared development protocol

Canonical repository: options198/options-research-lab (private). Main is the integrated research baseline, not live trading software. Original Chain-R1 source tree c4bd0bc96694fa70bbae33dc3fce646a0735dc7b, original commit c61ebcf422f531976d3870b756b322322948885e, imported as f6cd2ee8e82ec9bdad937ff8b3a1914b2c8c2771. Prior history remains in portable local bundle; this is a snapshot import.

Each workstream starts by reading main, open issues, and recent PRs. Claim one scoped milestone in an issue, use a distinct research/<department>/<milestone> branch, record base commit and data fingerprint, add regression tests and evidence, and open a PR. Never overwrite another branch or merge unreviewed work. No licensed raw market data, secrets, or local databases in Git. Do not claim unseen files or scheduled task outputs are integrated. Preserve frozen results. All model decisions are research-only; execution and promotion gates closed. No purchases, public deployment or broker orders. If connector access is missing, report the blocker and produce a patch instead.

Engineering owns model code and tests; Data owns source manifests, provenance and timestamps; Alpha owns frozen evaluations and independent risk review; Product owns evidence schema, interface and integration backlog. Shared database remains pending provisioning. Use GitHub issues/PRs for coordination, not as a raw market-data store.

Priority: independent licensed historical data, merge separately produced feature gates after source review, probability calibration and extreme forecast controls, volatility surface/pricing, shadow data adapter, external journal checkpoints. CI passing is necessary but not proof of alpha.
