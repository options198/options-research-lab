# Astronaut mobile prototype

This is a mobile-first, installable-app prototype for Astronaut Options Intelligence. It is intentionally self-contained so it can be reviewed from a phone or Chromebook without a build system.

## Current scope

- Mission Control
- Opportunities
- Contract Intelligence
- Astronaut AI conversation shell
- Market Memory and theorem ledger
- Research-only data states
- Responsive mobile navigation

The visible data is labelled `DEMO DATA`. The app does not place orders and does not claim live quotes. The Monday integration point is the API boundary that will replace demo objects with the authenticated Moomoo/OpenD collector and the historical options database.

## Product rule

Every opportunity must expose its evidence, entry, invalidation, target, contract assumptions, cost-adjusted expected value and data freshness. A missing field should produce `WAIT`, `PASS` or `NEEDS DATA`, never a fabricated number.


## Brand pass

The mobile surface uses the Astronaut Labs editorial language: black and silver, hairline rules, restrained status color and a single accountable decision as the primary screen hierarchy.
