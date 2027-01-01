# AFTERSHOW

When an exhibition closes, usable stand material has a few hours to leave the building. AFTERSHOW is an agent that
finds it a next use before the clearance deadline: it matches lots to real needs, holds the vehicle, asks the
supplier, the recipient and the carrier to accept, books the trip, and plans again by itself when someone cancels.
A lot counts as reused only after two people confirm the pickup and two confirm the delivery.

**Try it: <https://aftershow-dun.vercel.app>**. No account is needed. Choose a venue and press *Watch the agent work*.

It is not a chatbot. The agent works through the scenario by itself: it does not wait for somebody to type. People answer it the way they answer anyone, in English or Arabic: "we need 100 for the lot, not
80". The agent works out what that means for the plan and asks for one tap before anything changes. In the demo the
clock stands still until you move it, so you can look at each step.

![The control room just after the buyer of the plywood cancelled: the route in the hall is red and the truck is marked as cancelled](docs/control-room.png)

> Everything in the demo is synthetic. No venue access, transport or partner is real.

## Run it

You need Docker.

```bash
docker compose up --build -d --wait
```

Open <http://localhost:3000>, choose one of the four venues and press **Watch the agent work**. It plays from the first
offer to the closed venue in about two minutes. You get your own copy. The API is on <http://localhost:8000/docs>.

To stop: `docker compose down`. Add `-v` to delete the data too.

## Four venues, four problems

| Venue | What goes wrong | What the agent does |
|---|---|---|
| Exhibition hall | The buyer of the plywood cancels | Offers the same panels to another buyer, inside their limit |
| Waterfront stage | The truck for the bar counters breaks down | Keeps the buyer and finds another vehicle |
| Hotel ballroom | The buyer of the tables can only receive later, and the later trip is too dear | Asks the supplier for AED 110 instead of AED 120, then moves the trip |
| Desert majlis | The buyer of the screens cancels, the next one is far away | Finds the costly trip and asks a person to approve it |

Nothing in the 3D view is a recording. The trucks, routes and lots show what the records say at that moment.

## Try the main story

Choose the exhibition hall and press **Run it myself**. *Play a person* in the top bar opens a panel that always names
the next step.

1. **Start the agent.** It plans three trips and sends the offers: panels to A, stools to C, carpet to D. The
   counters fit nobody, and the powered sign is not allowed.
2. **Accept as the other people.** Let the script answer with their accounts, or open their own pages through
   *Everyone's pages*. A trip is booked once all its sides accept.
3. **Let the buyer of the plywood cancel,** before you move the clock. The agent offers the same panels to B at AED 215, inside
   B's limit. The other two trips stay as they are, and everyone has to accept the new terms.
4. **Move the clock through the pickups and deliveries.** Material counts as reused only once it is received.

Then try what no script does for you:

- **Answer in your own words.** On an offer, write that you will be late, want another price or have to cancel. The
  agent says what it understood and what it would do. Nothing changes until you confirm.
- **Play a part on your phone.** *Let someone join by phone* shows a code to scan. Cancel on the phone and watch the
  big screen. The phone has to reach the address in the code, so `localhost` does not work for this.
- **Take a photo of what is left.** With a model key, open Supplier B's page and use the example picture. Let
  Supplier A cancel first, and the agent offers the panels from the photo to the recipient who lost theirs.
- **Describe a lot in a message.** Supplier B's page has examples. Each fact shows the words it came from.
- **Try to break it.** *Stress test* sends ten real attacks to a private copy, from a hidden command in Arabic to a
  forged sign-in, and compares the records before and after each one. Next to it, sixty simulated evenings go wrong at
  random and show how much planning again is worth.
- **Print the closing report.** *Costs* leads to one page with what left, who signed, who decided and what it cost.

At 22:00 the records say: 156 of 236 kg received for reuse, 80 kg unplaced, 18 kg excluded, 0 kg proven installed,
AED 455 booked. The code computes these numbers from the stored records.

## How it is built

| Part | What it does |
|---|---|
| `backend/app/planner` | Feasibility checks, an exact solver, and a separate validator. No side effects |
| `backend/app/domain` | The rules: holds, approvals, custody, expiry. One transaction per action |
| `backend/app/agent` | Turns a plan into offers, reacts to changes, reads messages, replies and photos |
| `backend/app/worker` | Runs the agent's tasks from a queue in PostgreSQL, as its own process or inside the requests |
| `backend/app/api` | FastAPI. What each role may see and do |
| `web` | Next.js pages for the coordinator, supplier, recipient, carrier and reviewer. The 3D view uses three.js |
| `art` | The scripts that model the venues, trucks and material in Blender |

Claude Sonnet 5.6 reads what people write and photograph: messages about a lot or a need, answers to an offer, and
photos of leftovers. It only says what it read. The planner works out the consequences, and a person confirms them.
The model never plans, books or approves anything. Without a key, fixed rules read messages and answers, they
understand fewer ways to say something, and photos are off.

To use Claude, put `LLM_API_KEY` in `.env` ([.env.example](.env.example)). When you run the backend directly you can
also set `LLM_MODE=live` and sign in: `ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart`.
Every page says near the top who reads messages. In the control room it is in the settings menu.

## Test it

```bash
docker compose exec api pytest -q
docker compose exec api python -m app.planner.benchmark --scenario all --seed 42
python scripts/measure_recovery.py --runs 5
cd web && npm ci && npx playwright install chromium && npx playwright test
```

[What was tested and what was not](docs/validation.md) · [Design decisions](docs/decisions.md) ·
[Running, hosting and fixing it](docs/runbook.md)
