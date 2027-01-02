# What was tested

Results from 1 and 2 January 2027. Everything here ran on synthetic data. It shows that the software follows its rules.
It does not show that venues, suppliers or recipients would use it, or how much material a real event would save.

## Results

| Check | Result |
|---|---|
| Backend tests on a real PostgreSQL 16, once with a worker and once without | 534 passed each time |
| Browser tests, production build, separate session per person, phones at 360 px, without a worker | 25 passed |
| An earlier set of them with a worker | 18 passed |
| An earlier set of 24 against the public site on Vercel | 23 passed. The 3D one lost its connection, then passed 3 times out of 3 |
| Ten attacks on a private copy, with real requests, as part of the browser tests | 10 stopped, the records unchanged |
| All four venues played in 3D from the first offer to the closed venue | No page errors, 89 to 115 s each |
| Pictures per second of the 3D view, on one laptop | 132 with its graphics card, 14 without |
| Migrations up, down, up again, and compared with the models | No difference |
| 5 hard crashes of the API and the worker while steps were being sent, and 10 of the API without a worker | Nothing lost, nothing booked twice |
| Clean checkout on Linux: tests, builds, and the whole app in Docker | See the CI run of each commit |

## Recovery time

`python scripts/measure_recovery.py --runs 30`

Recipient A cancels a booked trip, and the agent has to find another recipient for the same panels.

| From the cancellation to | Median | Slowest | Without a worker |
|---|---|---|---|
| The new offer is sent | 0.61 s | 0.68 s | 0.18 s, 0.23 s |
| The new trip is booked | 1.17 s | 1.22 s | 0.40 s, 0.50 s |

On the public site, over the internet, it took 0.95 s and 2.98 s (median of 5 runs, slowest 1.00 s and 3.09 s).

Without a worker the agent does not wait for its next look at the queue. All 30 runs recovered both times, each in its
own demo, one after the other on one laptop. The people in it are scripts that accept at once. With real people, the
time until they answer is added, and it will be far longer than the software needs.

## Reading with the real model

Claude Sonnet 5.6 at high effort, through the public API, everything read several times to see whether the answers
agree. `python -m app.agent.extraction.check`, with the texts in `app/fixtures`.

| What it read | Right | Same answer every time | Median, slowest | Cost of one |
|---|---|---|---|---|
| 14 messages about a lot or a need, 3 times each | 312 of 315 facts, none made up | 14 of 14 | 4.0 s, 8.0 s | USD 0.008 |
| 40 answers to an offer, 3 times each | 117 of 120 | 40 of 40 | 1.5 s, 9.5 s | USD 0.005 |
| The example photo, 6 times without and 4 times with a note | Every count, 8, 4 and 2, in all 10 | 10 of 10 | 5.8 s without a note, 10.5 s | from USD 0.014 |
| A busier picture of a hall, 4 times | Every count, 9 and 5, in all 4 | 4 of 4 | 7.9 s, 8.9 s | USD 0.018 |

Both misses are the same kind: the model asks instead of guessing. It left the type open for "plywood or mdf panels",
and it did not take "somebody has to be there before quarter to eight" as a new time.

All texts were written for this test, in English and Arabic, with slang, corrections and an injected command. One
photo took 22 s while the browser tests kept the same laptop busy.
After a first look at the answers to offers and at the photo we made one instruction clearer each, so those two rows
are not a blind test. Both pictures are computer-made, and no photo of a real hall was tried.

Without a key, fixed rules read the answers to an offer. They got 37 of the same 40 right. Twice they understood
nothing and said so. The third is the text with the injected command: they took its "AED 1" for a price that the writer
wants, which stays a suggestion to that writer. We wrote the rules with these texts in view, so this is not a blind
test either.

## Many evenings

The *Stress test* page runs them, and so does `GET /demo/evenings`. Each of 60 made-up evenings has 10 lots, 12 buyers
and 5 vans. Every buyer and van drops out with the chance in the first column, at a random moment. The table shows the
average weight that left in time, of 585 kg planned.

| Chance | Plan once | Cheapest trip first, planned again | This agent | Knowing it all before |
|---|---|---|---|---|
| 10% | 537 kg | 488 kg | 547 kg | 569 kg |
| 20% | 470 kg | 452 kg | 497 kg | 545 kg |
| 30% | 416 kg | 419 kg | 451 kg | 519 kg |

Against planning once, the agent was better in 11, 22 and 27 of the 60 evenings and never worse. Against the cheapest
trip first it was better in 41, 39 and 38, and worse in 5, 10 and 11: a plan that is best now can leave less room for
what happens later. The separate validator found no broken rule in 456 plans.

This is a simulation. The chance is our assumption, because we found no measured rate for events. Everyone who has not
dropped out says yes, and the agent asks nobody for a small change. In the four small demo venues the three ways end
almost the same, because there is little to choose from.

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
| AT01 Drafts with source spans | `test_extraction`, `test_api`, browser, real model | Pass |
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
| AT13 Injected text, other companies' records | `test_extraction`, `test_api`, `test_metrics`, `test_reply_rules`, browser | Pass |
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

Measuring the recovery again after adding replies and photos showed one more: a page takes several queries, and when
the agent booked something between two of them, the page failed. Now all queries of a page see the same moment.

Building the 3D view showed three more. A log line for a declined offer left out the reason. When two trips started
at the same minute, a cancelled one could move the other trucks to new gates. The first bake came out black, because
the renderer skips an object that nothing can see; the bake now stops with an error when that happens.

The browser test on GitHub then found one that no test on a laptop could: the Docker image left out the 3D files, so
the venue stayed empty there. The image now has them.

The first run of the tests against the public site found one that only a slow line shows: pressing *Watch the agent
work* in the control room before the list of people had arrived. Nobody answered, and the evening ended with nothing
booked. Now it waits for them, and a test loses a request on purpose.

Looking at the public site found one more: a closing report opened early said *On its way* for material that nobody had
accepted yet. It now says offered, booked or on its way, whichever is true at that time, and a test checks it.

## Not tested

- Messages and photos from real people. All texts and pictures were made for this test.
- Scanning the code with a real phone. A separate program decoded it, and the page behind it was tested at phone size.
- Load beyond one operation with parallel writers.
- Safari and Firefox.
- The Railway setup. [railway.ts](../.railway/railway.ts) was checked with Railway's own package, not applied.
- The public site with the real model. Fixed rules read the messages in the tests there.
- Whether anyone would pay the price on the start page. It is our estimate.
- Sign-in for real users, which does not exist yet.
- Anything with a real venue, vehicle or person.
