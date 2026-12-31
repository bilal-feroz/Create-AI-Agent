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
  failed. `worker_down` means that nothing will be planned or booked until the worker is back.
- The bar at the top of every page shows the same.

| What you see | What to do |
|---|---|
| "Agent process down" | `docker compose restart worker`. Waiting tasks are picked up again, none is lost |
| A `TASK_FAILED` case | The agent gave up after its retries. The case has the request id. Search the logs for it |
| "The server is not answering" | `docker compose logs api`. The page recovers by itself |
| Nothing moves in the demo | The scenario clock only moves from *Demo controls* |

## Reset the demo

Use *Reset this scenario* on `/demo` as the coordinator, or make a shared copy from the command line:

```bash
docker compose exec api python -m app.fixtures.seed --scenario canonical --demo-only
```

Both only touch operations marked as synthetic. Private copies are removed after a day.

## Back up and restore

```bash
docker compose exec db pg_dump -U aftershow -Fc -f /tmp/aftershow.dump aftershow
docker compose cp db:/tmp/aftershow.dump aftershow.dump

docker compose cp aftershow.dump db:/tmp/aftershow.dump
docker compose exec db pg_restore -U aftershow -d aftershow --clean --if-exists /tmp/aftershow.dump
```

Take a backup before an update that adds a migration. To undo one: `docker compose exec api alembic downgrade -1`.

## Before you put it on the internet

1. Set your own `SESSION_SECRET`. The default one is public.
2. Put a proxy with HTTPS in front of port 3000. Keep port 8000 and the database private.
3. Set `ALLOWED_ORIGINS` to the public address.
4. Limit how often one address can call `/api/demo/operations`, because each call creates a scenario.

`APP_MODE=pilot` turns off the demo sign-in, reset and clock. It needs a real sign-in first, which is not built.

## Settings

Every setting is explained in [.env.example](../.env.example).
