"""Kill the API and the agent process again and again in the middle of an evening, and check that nothing is lost.

Starts its own API and worker on a free port, against the database in DATABASE_URL. Stop other workers first,
because they would do the work of the one that was killed.
While a step is being sent both are killed without a warning, at a random moment, and started again. Like the web
app, the sender repeats a request that got no answer, with the same key.

    cd backend && uv run python ../scripts/check_restart.py --evenings 3

With AGENT_RUNS=requests there is no worker, and the kill hits the API while the agent works inside a request.
"""

import argparse
import http.client
import os
import random
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import uuid
from contextlib import contextmanager
from pathlib import Path

from measure_recovery import Demo, count

BACKEND = Path(__file__).resolve().parent.parent / "backend"
DROP_OUT = "Our event was postponed. Please cancel the delivery, we don't need it any more."


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Server:
    def __init__(self):
        self.port, self.kills, self.running = free_port(), 0, []
        self.api = f"http://127.0.0.1:{self.port}"

    def start(self) -> None:
        # A task that a killed worker had started is free again after the lease. 30 seconds is the default.
        env = {**os.environ, "WORKER_LEASE_SECONDS": "5", "DEMOS_PER_VISITOR": "1000", "LOG_LEVEL": "ERROR"}
        api = ["-m", "uvicorn", "app.main:app", "--port", str(self.port), "--log-level", "critical"]
        worker = [["-m", "app.worker"]] if env.get("AGENT_RUNS") != "requests" else []
        for args in (api, *worker):
            self.running.append(subprocess.Popen([sys.executable, *args], cwd=BACKEND, env=env))

    def crash(self) -> None:
        for process in self.running:
            process.kill()
            process.wait()
        self.running = []
        self.kills += 1

    @contextmanager
    def crashing(self):
        """Somewhere in this block, or just after it, the server dies and comes back."""

        def crash():
            time.sleep(random.uniform(0, 0.4))
            self.crash()
            self.start()

        thread = threading.Thread(target=crash)
        thread.start()
        yield
        thread.join()


class PatientDemo(Demo):
    """Acts like a browser: while the server is away it sends the same request again."""

    def call(self, path: str, body: dict | None = None, who: str | None = None, key: str | None = None):
        key, until = key or uuid.uuid4().hex, time.monotonic() + 60
        while time.monotonic() < until:
            try:
                return super().call(path, body, who, key)
            except urllib.error.HTTPError:
                raise
            except (OSError, http.client.HTTPException):
                time.sleep(0.2)
        raise SystemExit("The server did not come back")


def expect(ok: bool, what: str) -> None:
    if not ok:
        raise SystemExit(f"Lost after a restart: {what}")


def one_evening(server: Server) -> None:
    demo = PatientDemo(server.api)
    boss = next(p["handle"] for p in demo.people if p["role"] == "coordinator")

    with server.crashing():
        demo.call(f"/operations/{demo.id}/activate", {}, boss)
    state = demo.wait_for(lambda s: count(s, "PENDING_ACCEPTANCES") == 3)
    with server.crashing():
        demo.accept(state)
    state = demo.wait_for(lambda s: count(s, "COMMITTED") == 3)

    booked = next(o for o in state["offers"] if o["lot"] == "P")
    buyer = demo.party(state, booked, "recipient")
    mine = f"/operations/{demo.id}/messages"
    note = next(m for m in demo.call(mine, who=buyer) if m["offer"] == booked["code"])
    with server.crashing():
        demo.call(f"/messages/{note['id']}/reply", {"text": DROP_OUT}, buyer)
    messages = demo.call(mine, who=buyer)
    expect(sum(m["body"] == DROP_OUT for m in messages) == 1, "the message someone wrote, once")
    suggested = [m["proposal"] for m in messages if m["proposal"]]
    expect(len(suggested) == 1 and suggested[0]["can_confirm"], "the suggestion that waits for a tap")

    with server.crashing():
        demo.call(f"/proposals/{suggested[0]['id']}/confirm", {}, buyer)
    state = demo.wait_for(lambda s: count(s, "PENDING_ACCEPTANCES") == 1)
    with server.crashing():
        demo.accept(state)
    state = demo.wait_for(lambda s: count(s, "COMMITTED") == 3 and not s["system"]["tasks_waiting"])

    of_p = [o["state"] for o in state["offers"] if o["lot"] == "P"]
    expect(sorted(of_p) == ["CANCELLED_PRE_PICKUP", "COMMITTED"], f"exactly one new booking, found {of_p}")
    expect(len(state["shipments"]) == 4, f"exactly four trips, found {len(state['shipments'])}")
    expect(state["system"]["tasks_failed"] == 0, "a task")
    numbers, after = [], 0
    while page := demo.call(f"/operations/{demo.id}/events?after={after}", who=boss):
        numbers += [e["seq"] for e in page]
        after = numbers[-1]
    expect(numbers == list(range(1, state["operation"]["event_seq"] + 1)), "a line of the history")


def main() -> None:
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("--evenings", type=int, default=3)
    evenings = options.parse_args().evenings
    server, started = Server(), time.monotonic()
    try:
        server.start()
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", server.port), 1).close()
                break
            except OSError:
                time.sleep(0.2)
        for _ in range(evenings):
            one_evening(server)
    finally:
        server.crash()
    took = time.monotonic() - started
    print(
        f"{evenings} evenings with {server.kills - 1} crashes: nothing lost and nothing booked twice, {took:.0f} s"
    )


if __name__ == "__main__":
    main()
