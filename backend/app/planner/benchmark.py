"""Compare the exact solver with the greedy baseline on the same inputs.

    python -m app.planner.benchmark --scenario all --seed 42

Every number is computed when this runs. The contention case is built to stress lookahead,
so its gap is not an estimate of real-world gains.
"""

import argparse
import json
import statistics
from dataclasses import replace
from pathlib import Path

from app.fixtures.canonical import at
from app.fixtures.snapshots import canonical_snapshot, contention_snapshot, random_snapshot
from app.planner.candidates import feasible_edges, generate, reject_counts
from app.planner.greedy import solve_greedy
from app.planner.solver import solve_exact
from app.planner.types import LockedUse, PlanResult, Snapshot
from app.planner.validate import violations

SCENARIOS = ("canonical", "contention", "cancellation", "random")


def describe(snapshot: Snapshot, result: PlanResult) -> dict:
    return {
        "solver": result.solver,
        "status": result.status,
        "allocations": [
            {"lot": e.lot_code, "demand": e.demand_code, "slot": e.slot_code, "landed_fils": e.landed_fils}
            for e in result.edges
        ],
        "objective": result.objective.as_dict(),
        "constraint_violations": violations(snapshot, result.edges),
        "runtime_ms": round(result.runtime_ms, 3),
        "explored": result.explored,
    }


def compare(name: str, snapshot: Snapshot) -> dict:
    candidates = generate(snapshot)
    edges = feasible_edges(candidates)
    return {
        "scenario": name,
        "input_sha256": snapshot.digest(),
        "candidate_trips": len(edges),
        "refusals": reject_counts(candidates),
        "exact": describe(snapshot, solve_exact(snapshot, edges)),
        "greedy": describe(snapshot, solve_greedy(snapshot, edges)),
    }


def cancel_first_recipient(snapshot: Snapshot, plan: PlanResult) -> Snapshot:
    """Recipient A pulls out at 18:35. Everything else in the plan stays committed."""
    kept = [e for e in plan.edges if e.demand_code != "A"]
    filled = {e.demand_id for e in kept}
    return replace(
        snapshot,
        version=snapshot.version + 1,
        now=at("18:35"),
        demands=tuple(
            replace(d, remaining=0 if d.id in filled else d.remaining, verified=d.code != "A")
            for d in snapshot.demands
        ),
        locked=tuple(
            LockedUse(
                e.lot_id, e.slot_id, e.vehicle, e.block_start, e.block_end,
                e.gate, e.pickup_start, e.pickup_end, e.landed_fils,
            )
            for e in kept
        ),
    )  # fmt: skip


def run_cancellation() -> dict:
    before = canonical_snapshot()
    plan = solve_exact(before, feasible_edges(generate(before)))
    after = cancel_first_recipient(before, plan)
    report = compare("cancellation", after)
    kept_mass = sum(e.mass_g for e in plan.edges if e.demand_code != "A")
    report["kept_commitments_g"] = kept_mass
    report["total_mass_g"] = {
        "static_no_replan": kept_mass,
        "greedy_replan": kept_mass + report["greedy"]["objective"]["mass_g"],
        "exact_replan": kept_mass + report["exact"]["objective"]["mass_g"],
    }
    return report


def run_random(seed: int, count: int = 20) -> dict:
    cases = [compare(f"random-{seed + i}", random_snapshot(seed + i)) for i in range(count)]
    gaps = [c["exact"]["objective"]["mass_g"] - c["greedy"]["objective"]["mass_g"] for c in cases]
    return {
        "scenario": "random",
        "seeds": [seed, seed + count - 1],
        "cases": cases,
        "summary": {
            "cases": count,
            "with_any_feasible_trip": sum(c["candidate_trips"] > 0 for c in cases),
            "exact_moves_more_mass": sum(g > 0 for g in gaps),
            "same_mass": sum(g == 0 for g in gaps),
            "exact_moves_less_mass": sum(g < 0 for g in gaps),
            "not_proven_optimal": sum(c["exact"]["status"] != "OPTIMAL" for c in cases),
            "constraint_violations": sum(
                len(c[s]["constraint_violations"]) for c in cases for s in ("exact", "greedy")
            ),
            "median_runtime_ms": {
                s: round(statistics.median(c[s]["runtime_ms"] for c in cases), 3) for s in ("exact", "greedy")
            },
        },
    }


def run(scenario: str, seed: int) -> list[dict]:
    build = {
        "canonical": lambda: compare("canonical", canonical_snapshot()),
        "contention": lambda: compare("contention", contention_snapshot()),
        "cancellation": run_cancellation,
        "random": lambda: run_random(seed),
    }
    return [build[name]() for name in (SCENARIOS if scenario == "all" else (scenario,))]


def as_text(reports: list[dict], seed: int) -> str:
    lines = [f"AFTERSHOW planner benchmark (synthetic inputs, seed {seed})", ""]
    for r in reports:
        lines.append(r["scenario"].upper())
        if r["scenario"] == "random":
            lines += [f"  {k}: {v}" for k, v in r["summary"].items()]
        else:
            lines.append(f"  input {r['input_sha256'][:12]}  feasible trips {r['candidate_trips']}")
            for solver in ("greedy", "exact"):
                d = r[solver]
                o = d["objective"]
                trips = ", ".join(f"{a['lot']}->{a['demand']} via {a['slot']}" for a in d["allocations"])
                lines.append(
                    f"  {solver:<6} {o['mass_g'] / 1000:>6.1f} kg  {o['demands_filled']} needs filled  "
                    f"AED {o['cost_fils'] / 100:>7.2f}  {len(d['constraint_violations'])} violations  "
                    f"{d['runtime_ms']:.2f} ms  [{trips}]"
                )
            lines.append(f"  refusals {r['refusals']}")
            for k, v in r.get("total_mass_g", {}).items():
                lines.append(f"  {k}: {v / 1000:.1f} kg in total")
        lines.append("")
    lines.append("Greedy is a simple first-fit baseline, not a competitor or a model of how people work.")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", choices=("all", *SCENARIOS), default="all")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=Path, default=Path("benchmark-output"))
    args = parser.parse_args()
    reports = run(args.scenario, args.seed)
    text = as_text(reports, args.seed)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "benchmark.json").write_text(
        json.dumps({"seed": args.seed, "reports": reports}, indent=2), encoding="utf-8"
    )
    (args.out / "benchmark.txt").write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
