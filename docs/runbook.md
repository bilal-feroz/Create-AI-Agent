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
| "Agent process down" | `docker compose restart worker`. Waiting tasks are picked up again, none is lost |
| A `TASK_FAILED` case | The agent gave up after its retries. The case has the request id. Search the logs for it |
| "The server is not answering" | `docker compose logs api`. The page recovers by itself |
| Nothing moves in the demo | The scenario clock only moves from *Demo controls* |
| "Too many" or "many demos were opened" | One address reached its limit for an hour. See *Limits* below |
| "Automatic reading is unavailable" | The model did not answer. The form still works. The API log says why |

## Reset the demo

Use *Reset this scenario* on `/demo` as the coordinator, or make a shared copy from the command line:

```bash
docker compose exec api python -m app.fixtures.seed --scenario canonical --demo-only
```

Both only touch operations marked as synthetic. The worker deletes private copies a day after they were opened. When
200 are open at once, a new one replaces the copy that was left alone longest, if nobody used it for an hour.

## Check the model

```bash
docker compose exec api python -m app.agent.extraction.check
```

It reads the four example messages with the real model and prints how many facts match, how long it took and what it
cost. It needs a key and costs a little money each time.

## Limits

| Setting | Meaning |
|---|---|
| `LLM_READINGS_PER_DAY` | Messages the model reads for everyone together in 24 hours. Then fixed rules take over |
| `LLM_READINGS_PER_VISITOR` | Messages the model reads for one address in an hour |
| `DEMOS_PER_VISITOR` | Demos one address may open in an hour. People on one office network share an address |

An address can be forged, so set a spending limit for the key at the provider too.

## Back up and restore

```bash
docker compose exec db pg_dump -U aftershow -Fc -f /tmp/aftershow.dump aftershow
docker compose cp db:/tmp/aftershow.dump aftershow.dump

docker compose cp aftershow.dump db:/tmp/aftershow.dump
docker compose exec db pg_restore -U aftershow -d aftershow --clean --if-exists /tmp/aftershow.dump
```

Take a backup before an update that adds a migration. To undo one: `docker compose exec api alembic downgrade -1`.

## Before you put it on the internet

### On Render

[render.yaml](../render.yaml) describes the database, the API, the worker and the web app. It follows Render's
published format, but nobody has deployed it yet. All four parts cost money.

1. In the Render dashboard choose *New*, then *Blueprint*, and pick the repository.
2. Paste the model key when it asks for `LLM_API_KEY`, or leave it empty for fixed rules.
3. When all parts are live, open the address of `aftershow` with `/api/readyz` at the end. It should say `ok`.
4. Play the main story once. With a key, also add a lot from an example and see that the model's name is on it.

Only the web app is public. Render makes the session secret, and a push to `main` goes live when its checks pass.

### On your own server

1. Set your own `SESSION_SECRET`. The default one is public.
2. Set `ALLOWED_ORIGINS` to the public address. The API then refuses to start with the default secret.
3. Put a proxy with HTTPS in front of port 3000. Keep port 8000 and the database private.
4. Let the proxy replace `X-Forwarded-For` with the visitor's address. The limits for each visitor use it.

`APP_MODE=pilot` turns off the demo sign-in, reset and clock. It needs a real sign-in first, which is not built.

## Settings

Every setting is explained in [.env.example](../.env.example).
