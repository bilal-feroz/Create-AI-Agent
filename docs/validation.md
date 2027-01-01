# What was tested

Results from 1 January 2027. Everything here ran on synthetic data. It shows that the software follows its rules.
It does not show that venues, suppliers or recipients would use it, or how much material a real event would save.

## Results

| Check | Result |
|---|---|
| Backend tests on a real PostgreSQL 16 | 272 passed |
| Browser tests, production build, separate session per person, phones at 360 px | 9 passed |
| Migrations up, down, up again, and compared with the models | No difference |
| Clean checkout on Linux: tests, builds, and the whole app in Docker | See the CI run of each commit |

## Recovery time

`python scripts/measure_recovery.py --runs 30`

Recipient A cancels a booked trip, and the agent has to find another recipient for the same panels.

| From the cancellation to | Median | Slowest |
|---|---|---|
| The new offer is sent | 0.65 s | 0.72 s |
| The new trip is booked | 1.20 s | 1.27 s |

All 30 runs recovered, each in its own demo, one after the other on one laptop. The people in it are scripts that accept
at once. With real people, the time until they answer is added, and it will be far longer than the software needs.

## Planner benchmark

`python -m app.planner.benchmark --scenario all --seed 42`

| Case | Greedy | Exact | Broken rules |
|---|---|---|---|
| Demo scenario, first plan | 156 kg, AED 430 | 156 kg, AED 430 | 0 |
| After Recipient A cancels, panels only | 96 kg, AED 215 | 96 kg, AED 215 | 0 |
| Contention case | 20 kg, AED 50 | 100 kg, AED 160 | 0 |
| 20 random cases | | More mass in 7, same in 13, less in 0 | 0 |

The contention case was built so that a greedy choice goes wrong. The gap is a property of that case, not an estimate
of real gains. "Greedy" is a simple baseline, not a competitor or a model of how people work.

## Acceptance tests

| ID | Covered by | State |
|---|---|---|
| AT01 Drafts with source spans | `test_extraction`, `test_api`, browser | Pass. The live model was only tested with a stand-in |
| AT02 Invalid facts refused | `test_feasibility`, `test_api` | Pass |
| AT03 First plan | `test_planner_canonical`, `test_canonical_flow` | Pass |
| AT04 Exact against greedy and brute force | `test_solver` | Pass |
| AT05 Holds, messages, expiry, parallel use | `test_offers`, `test_concurrency` | Pass |
| AT06 All sides must accept | `test_offers` | Pass |
| AT07 Everything rechecked before booking | `test_offers` | Pass |
| AT08 Cancellation and recovery | `test_replanning`, `test_canonical_flow`, browser | Pass |
| AT09 Repeats and crashed workers | `test_worker`, `test_replanning`, `test_concurrency` | Pass |
| AT10 Cancelling after pickup | `test_custody` | Pass |
| AT11 Nobody left is reported, not invented | `test_replanning`, `test_worker` | Pass |
| AT12 Expiry, late pickups, late deliveries | `test_custody`, `test_offers` | Pass |
| AT13 Injected text, other companies' records | `test_extraction`, `test_api`, `test_metrics`, browser | Pass |
| AT14 Wrong person, code, lot or count | `test_custody`, browser | Pass |
| AT15 Final numbers | `test_metrics`, `test_canonical_flow`, browser | Pass: 156 of 236 kg (66.1%), 80 unplaced, 18 excluded, 0 installed, AED 455 |
| AT16 Model failure falls back to the form | `test_extraction`, `test_live_model` | Pass, with a stand-in for the model |
| AT17 Pages for each role, phone and desktop | Browser | Pass for the flows tested. No test with a screen reader or on a real phone |
| AT18 Clean setup | CI | Runs on every push |
| AT19 Budget and pause | `test_concurrency`, `test_replanning`, browser | Pass |
| AT20 Nothing shown as sent or booked that was not | `test_offers`, `test_api`, browser | Pass. There are no outside connectors |

## Bugs the tests found

- After the budget was cut below what was already booked, the validator refused every plan, even an empty one, so the
  agent could not replan. Now a plan is only refused for its budget if it adds a trip.
- On an empty database, several visitors opening the demo at the same moment got an error. The clean machine in CI
  showed it. Fixed, with a test that runs six at once.

Looking at the finished pages found two more, both fixed with a test: after a cancellation the agent explained an
unplaced lot with the cancelled need instead of the measured size difference, and the trips on the timeline could
change places.

A review on 1 January 2027 found more, all fixed with tests:

- "Ready 6:45pm" was read as 06:45 in the morning.
- With a model switched on, a message that was sent twice would have been paid for twice.
- When 200 demos were open, a new one deleted the oldest even if somebody was using it. Old copies were only deleted
  when somebody opened a new demo, not after a day as the start page said.
- The demo controls led past the moment when the cancellation can still be recovered.

## Not tested

- Reading messages with a real model. No key was used, so its accuracy, speed and cost are unknown. The command in the
  [runbook](runbook.md#check-the-model) measures all three.
- Load beyond one operation with parallel writers.
- Safari and Firefox.
- A hosted deployment. [render.yaml](../render.yaml) was compared with the published format, not deployed.
- Sign-in for real users, which does not exist yet.
- Anything with a real venue, vehicle or person.
