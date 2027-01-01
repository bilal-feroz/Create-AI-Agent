"""How long the agent needs to recover from a cancellation, measured from outside through the API.

Each run opens its own demo, books all three trips, lets Recipient A cancel, and waits. The people in it answer at
once, so this measures the software and not how fast somebody reads a message.

    python scripts/measure_recovery.py --runs 30

One address may open 30 demos an hour. Start the API with DEMOS_PER_VISITOR=1000 to measure more often.
"""

import argparse
import json
import statistics
import time
import urllib.request

WAIT = 30.0
LOOK_EVERY = 0.02


class Demo:
    def __init__(self, api: str):
        self.api, self.tokens = api, {}
        self.id = self.call("/demo/operations", {})["operation_id"]
        self.people = self.call(f"/demo/operations/{self.id}/personas")

    def call(self, path: str, body: dict | None = None, who: str | None = None, key: str | None = None):
        headers = {"content-type": "application/json"}
        if key:
            headers["idempotency-key"] = key
        if who:
            headers["authorization"] = f"Bearer {self.token(who)}"
        data = None if body is None else json.dumps(body).encode()
        with urllib.request.urlopen(
            urllib.request.Request(self.api + path, data, headers), timeout=WAIT
        ) as answer:
            return json.load(answer)

    def token(self, who: str) -> str:
        if who not in self.tokens:
            login = self.call("/auth/demo-login", {"operation_id": self.id, "handle": who})
            self.tokens[who] = login["token"]
        return self.tokens[who]

    def wait_for(self, ready) -> dict:
        """The first state of the coordinator's page for which ready() is true."""
        boss = next(p["handle"] for p in self.people if p["role"] == "coordinator")
        until = time.perf_counter() + WAIT
        while time.perf_counter() < until:
            state = self.call(f"/operations/{self.id}/snapshot", who=boss)
            if ready(state):
                return state
            time.sleep(LOOK_EVERY)
        raise SystemExit(f"Demo {self.id} did not get there within {WAIT:.0f} seconds")

    def party(self, state: dict, offer: dict, role: str) -> str:
        if role == "carrier":
            return "driver"
        if role == "supplier":
            organization = next(x["supplier"] for x in state["lots"] if x["id"] == offer["lot_id"])
        else:
            organization = next(x["recipient"] for x in state["demands"] if x["code"] == offer["need"])
        return next(p["handle"] for p in self.people if p["role"] == role and p["organization"] == organization)

    def accept(self, state: dict) -> None:
        for offer in state["offers"]:
            if offer["state"] != "PENDING_ACCEPTANCES":
                continue
            for side in offer["approvals"]:
                answer = {"decision": "accept", "terms_hash": offer["terms_hash"]}
                self.call(f"/offers/{offer['id']}/decision", answer, self.party(state, offer, side["role"]))


def count(state: dict, wanted: str) -> int:
    return sum(o["state"] == wanted for o in state["offers"])


def one_run(api: str) -> tuple[float, float]:
    """Seconds from the cancellation to the new offer, and to the new booking."""
    demo = Demo(api)
    boss = next(p["handle"] for p in demo.people if p["role"] == "coordinator")
    demo.call(f"/operations/{demo.id}/activate", {}, boss)
    demo.accept(demo.wait_for(lambda s: count(s, "PENDING_ACCEPTANCES") == 3))
    state = demo.wait_for(lambda s: count(s, "COMMITTED") == 3)
    booked = next(o for o in state["offers"] if o["lot"] == "P")
    buyer = demo.party(state, booked, "recipient")
    demo.token(buyer)

    started = time.perf_counter()
    demo.call(f"/offers/{booked['id']}/cancel", {"reason": "Our event was postponed"}, buyer)
    state = demo.wait_for(lambda s: count(s, "PENDING_ACCEPTANCES") == 1)
    offered = time.perf_counter() - started
    demo.accept(state)
    state = demo.wait_for(lambda s: count(s, "COMMITTED") == 3)
    done = time.perf_counter() - started

    lots = sorted(o["lot"] for o in state["offers"] if o["state"] == "COMMITTED")
    again = next(o for o in state["offers"] if o["lot"] == "P" and o["state"] == "COMMITTED")
    if lots != ["P", "S", "T"] or again["need"] == booked["need"]:
        raise SystemExit(f"Demo {demo.id} recovered in an unexpected way")
    return offered, done


def main() -> None:
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("--api", default="http://127.0.0.1:8000")
    options.add_argument("--runs", type=int, default=30)
    chosen = options.parse_args()
    runs = [one_run(chosen.api) for _ in range(chosen.runs)]
    print(f"{len(runs)} of {chosen.runs} runs recovered")
    for name, values in zip(("New offer sent", "New trip booked"), zip(*runs, strict=True), strict=True):
        print(f"{name}: median {statistics.median(values):.2f} s, slowest {max(values):.2f} s")


if __name__ == "__main__":
    main()
