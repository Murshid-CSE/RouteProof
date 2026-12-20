"""Build a single-fault impact matrix without changing database history."""

import argparse
from pathlib import Path

from .engine import evaluate, simulate
from .models import Failure, Topology


def scenarios(base):
    for link in base.links:
        if link.up:
            yield Failure(kind="link", target=link.id)
    for d in base.devices:
        if not d.up:
            continue
        if d.kind in ("router", "switch"):
            yield Failure(kind=d.kind, target=d.id)
        if "dns" in d.services:
            yield Failure(kind="dns", target=d.id)
        for i in range(len(d.routes)):
            yield Failure(kind="route", target=f"{d.id}:{i}")
        for p in d.interfaces:
            if p.up:
                yield Failure(kind="vlan", target=f"{d.id}:{p.name}")
                if p.ip:
                    yield Failure(kind="subnet", target=f"{d.id}:{p.name}")


def matrix(base):
    initial = evaluate(base)
    original = {c["id"]: c for c in initial["checks"] if c["passed"]}
    rows = []
    for failure in scenarios(base):
        analysis = evaluate(simulate(base, failure))
        regressions = []
        changed = 0
        for row in analysis["checks"]:
            old = original.get(row["id"])
            if not old:
                continue
            if not row["passed"]:
                regressions.append(row["id"])
            elif any(row[k] != old[k] for k in ("forward_links", "reverse_links")):
                changed += 1
        rows.append(
            (failure, len(analysis["graph"]["components"]), regressions, changed)
        )
    rows.sort(key=lambda row: -len(row[2]))
    yield "# Single-fault rehearsal"
    yield ""
    yield f"Baseline passed {len(original)} of {len(base.checks)} checks. Each of {len(rows)} scenarios starts from the same snapshot. Only previously passing checks can regress or reroute. A deny check can regress because isolation is unverified."
    yield ""
    yield "| Fault | Target | Physical components | Regressions | Rerouted | Failed check IDs |"
    yield "|---|---|---:|---:|---:|---|"
    for failure, groups, broken, changed in rows:
        yield f"| {failure.kind} | `{failure.target}` | {groups} | {len(broken)} | {changed} | {', '.join(broken) or '—'} |"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    topology = Topology.model_validate_json(args.snapshot.read_bytes())
    with args.output.open("x", encoding="utf8") as file:
        file.write("\n".join(matrix(topology)) + "\n")
