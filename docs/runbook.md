# Running and fixing it

## With Docker

```bash
docker compose up --build -d --wait     # start or update
docker compose ps                       # state of each part
docker compose logs -f api worker       # structured logs, one JSON object per line
docker compose down                     # stop, keep the data
```

Migrations run by themselves before the API starts. Both ports listen on this machine only.

## Without Docker (Windows, macOS, Linux)

You need [uv](https://docs.astral.sh/uv/) and Node 22. The helper script runs a private PostgreSQL in `.localdb/`.

```bash
uv run --with pgserver==0.1.4 --python 3.12 scripts/local_db.py start
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --port 8000
```

In a second terminal: `cd backend`, then `uv run python -m app.worker`.
In a third: `cd web`, then `npm ci` and `npm run dev`.

Stop the database with the same script and `stop`.

## Is it healthy?

- `GET /healthz`: the API process answers.
- `GET /readyz`: the database is reachable and migrated, when the worker was last seen, and how many tasks wait or
  failed. Without a worker it answers 503 and `worker_down`: nothing will be planned or booked until it is back.
- The bar at the top of every page shows the same.

| What you see | What to do |
|---|---|
| "Agent is down" | `docker compose restart worker`. Waiting tasks are picked up again, none is lost |
| A `TASK_FAILED` case | The agent gave up after its retries. The case has the request id. Search the logs for it |
| "The server is not answering" | `docker compose logs api`. The page recovers by itself |
| Nothing moves in the demo | The scenario clock only moves from the Simulation Studio, which *Synthetic demo* in the top bar opens |
| "Too many" or "many demos were opened" | One address reached its limit for an hour. See *Limits* below |
| "Automatic reading is unavailable" | The model did not answer. The form still works. The API log says why |

## Reset the demo

Use *Reset this scenario* at the end of the Simulation Studio, or make a shared copy from the command line:

```bash
docker compose exec api python -m app.fixtures.seed --scenario hall --demo-only
```

Both only touch operations marked as synthetic. The worker deletes private copies a day after they were opened. When
200 are open at once, a new one replaces the copy that was left alone longest, if nobody used it for an hour.

## Check the model

```bash
docker compose exec api python -m app.agent.extraction.check messages 3
docker compose exec api python -m app.agent.extraction.check replies 3
cd backend && uv run python -m app.agent.extraction.check photo ../web/components/example-leftovers.jpg 3
```

Each reads everything three times with the real model. It prints what was read wrong, whether the answers agree with
each other, how long it took and what it cost. It needs a key and costs money: about USD 0.33, 0.54 and 0.05.

## Check that a crash loses nothing

```bash
cd backend && uv run python ../scripts/check_restart.py --evenings 3
```

It starts its own API and worker, kills both without warning after every step, and compares what is left with what
people did. Stop your own worker first, or it would do the work of the one that was killed.

## Let people join by phone

Open the app under an address the phone can reach, then press *Let someone join by phone*. In a local network that is
the address of your computer, for example `http://192.168.1.20:3000`. With Docker, both ports only listen on this
machine: change `127.0.0.1:3000:3000` to `3000:3000` in [compose.yaml](../compose.yaml) for the evening. On the
public internet it works as it is.

## Limits

| Setting | Meaning |
|---|---|
| `LLM_READINGS_PER_DAY` | Messages, replies and photos the model reads for everyone together in 24 hours |
| `LLM_READINGS_PER_VISITOR` | The same for one address in an hour |
| `DEMOS_PER_VISITOR` | Demos one address may open in an hour. People on one office network share an address |

When a limit is reached, fixed rules read the replies, and photos have to wait. An address can be forged, so set a
spending limit for the key at the provider too.

## Back up and restore

```bash
docker compose exec db pg_dump -U aftershow -Fc -f /tmp/aftershow.dump aftershow
docker compose cp db:/tmp/aftershow.dump aftershow.dump

docker compose cp aftershow.dump db:/tmp/aftershow.dump
docker compose exec db pg_restore -U aftershow -d aftershow --clean --if-exists /tmp/aftershow.dump
```

Take a backup before an update that adds a migration. To undo one: `docker compose exec api alembic downgrade -1`.

## Before you put it on the internet

### On Railway

[railway.ts](../.railway/railway.ts) describes the database, the API, the worker and the web app. It was checked with
Railway's own package, but nobody has applied it yet.

On 1 January 2027 a new Railway account got USD 5 of credit for 30 days without a card, and the smallest paid plan cost
USD 5 a month with USD 5 of use in it. On a laptop the three programs took about 310 MB together, so expect USD 4 to 5
a month with the database. When the credit is used up, everything stops, so look at *Usage* after the first day.
Reading with the model is paid to Anthropic on top. Set a spending limit there.

Sign in to Railway with GitHub and let it see this repository. Then:

```bash
npm install --prefix .railway
npx @railway/cli login
npx @railway/cli init --name aftershow
npx @railway/cli config plan
npx @railway/cli config apply
npx @railway/cli domain --service web
```

1. Type the model key into the variables of `api` as `LLM_API_KEY`, on Railway's own page. Without it fixed rules read
   the messages.
2. Open the address of `web` with `/api/readyz` at the end. It should say `ok`.
3. Play the main story once. With a key, also answer an offer in your own words and see that the model's name is on it.

Only the web app is public. Railway makes the session secret, and a push to `main` goes live when its checks pass.

### On your own server

1. Set your own `SESSION_SECRET`. The default one is public.
2. Set `ALLOWED_ORIGINS` to the public address. The API then refuses to start with the default secret.
3. Put a proxy with HTTPS in front of port 3000. Keep port 8000 and the database private.
4. Let the proxy replace `X-Forwarded-For` with the visitor's address. The limits for each visitor use it.

`APP_MODE=pilot` turns off the demo sign-in, reset and clock. It needs a real sign-in first, which is not built.

## Settings

Every setting is explained in [.env.example](../.env.example).
