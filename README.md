# AFTERSHOW

When an exhibition closes, usable stand material has a few hours to leave the building. AFTERSHOW is an agent that
finds it a next use before the clearance deadline: it matches lots to real needs, holds the vehicle, asks the
supplier, the recipient and the carrier to accept, books the trip, and plans again by itself when someone cancels.
A lot counts as reused only after two people confirm the pickup and two confirm the delivery.

It is not a chatbot. The agent is a separate program that works through the evening by itself: it does not wait for
somebody to type. In the demo the clock stands still until you move it, so you can look at each step.

![The control room after a recipient cancelled and the agent found another one](docs/control-room.png)

> Everything in the demo is synthetic. No venue access, transport or partner is real.

## Run it

You need Docker.

```bash
docker compose up --build -d --wait
```

Open <http://localhost:3000> and press **Open a demo**. You get your own copy of the scenario. The API is on
<http://localhost:8000/docs>.

To stop: `docker compose down`. Add `-v` to delete the data too.

## Try the main story

*Demo controls* in the control room always names the next step.

1. **Start the agent.** It plans three trips and sends the offers: panels to A, stools to C, carpet to D. The
   counters fit nobody, and the powered sign is not allowed.
2. **Accept as the other people.** Let the script answer with their accounts, or open their own pages through
   *Everyone's pages, and start over*. A trip is booked once all its sides accept.
3. **Make Recipient A cancel,** before you move the clock. The agent offers the same panels to B at AED 215, inside
   B's limit. The other two trips stay as they are, and everyone has to accept the new terms.
4. **Move the clock through the pickups and deliveries.** Material counts as reused only once it is received.
5. **Write a message yourself.** Open Supplier B's page, add a lot from an example in English or Arabic, and see
   which words each fact came from.

At 22:00 the records say: 156 of 236 kg received for reuse, 80 kg unplaced, 18 kg excluded, 0 kg proven installed,
AED 455 booked. The code computes these numbers from the stored records.

## How it is built

| Part | What it does |
|---|---|
| `backend/app/planner` | Feasibility checks, an exact solver, and a separate validator. No side effects |
| `backend/app/domain` | The rules: holds, approvals, custody, expiry. One transaction per action |
| `backend/app/agent` | Turns a plan into offers, reacts to changes, reads messages |
| `backend/app/worker` | Runs the agent's tasks from a queue in PostgreSQL, and survives restarts |
| `backend/app/api` | FastAPI. What each role may see and do |
| `web` | Next.js pages for the coordinator, supplier, recipient, carrier and reviewer |

A language model is optional. It reads the messages you add for a lot or a need, in English or Arabic, and drafts
facts from them. A person confirms every fact, and the model never plans, books or approves anything. Without a key,
fixed rules read those messages. Fixed rules always read the messages that come with the scenario, and replies.

To use Claude, put `LLM_API_KEY` in `.env` ([.env.example](.env.example)). When you run the backend directly you can
also set `LLM_MODE=live` and sign in: `ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart`.
The bar at the top of every page says who reads new messages.

## Test it

```bash
docker compose exec api pytest -q
docker compose exec api python -m app.planner.benchmark --scenario all --seed 42
python scripts/measure_recovery.py --runs 5
cd web && npm ci && npx playwright install chromium && npx playwright test
```

[What was tested and what was not](docs/validation.md) · [Design decisions](docs/decisions.md) ·
[Running, hosting and fixing it](docs/runbook.md)
