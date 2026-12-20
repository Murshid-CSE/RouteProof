"""Build a single-fault impact matrix without changing database history."""

import argparse
from pathlib import Path

from . import __version__
from .engine import attachments, evaluate, path_signature, simulate
from .models import Failure, Topology


def scenarios(base):
    ports = {
        f"{d.id}:{p.name}" for d in base.devices if d.up for p in d.interfaces if p.up
    }
    unused_vlan = len({p.vlan for d in base.devices for p in d.interfaces}) < 4094
    for link in base.links:
        if link.up and link.a in ports and link.b in ports:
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
                if unused_vlan:
                    yield Failure(kind="vlan", target=f"{d.id}:{p.name}")
                if p.ip:
                    yield Failure(kind="subnet", target=f"{d.id}:{p.name}")


def rehearse(base, failures):
    """Evaluate individual faults and keep a compact summary per experiment."""
    initial = evaluate(base)
    original = {c["id"]: c for c in initial["checks"] if c["passed"]}
    cables = attachments(base)
    rows = []
    for failure in failures:
        analysis = evaluate(simulate(base, failure))
        regressions = []
        rerouted = []
        for row in analysis["checks"]:
            old = original.get(row["id"])
            if not old:
                continue
            if not row["passed"]:
                regressions.append(row["id"])
            elif path_signature(row, cables) != path_signature(old, cables):
                rerouted.append(row["id"])
        rows.append(
            {
                "failure": failure,
                "components": len(analysis["graph"]["components"]),
                "regressions": regressions,
                "rerouted": rerouted,
            }
        )
    rows.sort(key=lambda row: -len(row["regressions"]))
    return {
        "engine_version": __version__,
        "passed": len(original),
        "checks": len(base.checks),
        "scenarios": rows,
    }


def matrix(base):
    report = rehearse(base, scenarios(base))
    rows = report["scenarios"]
    yield "# Single-fault rehearsal"
    yield ""
    yield f"Baseline passed {report['passed']} of {report['checks']} checks. Each of {len(rows)} scenarios starts from the same snapshot. Only previously passing checks can regress or reroute. A deny check can regress because isolation is unverified."
    yield ""
    yield "| Fault | Target | Physical components | Regressions | Rerouted | Failed check IDs |"
    yield "|---|---|---:|---:|---:|---|"
    for row in rows:
        failure, broken = row["failure"], row["regressions"]
        yield f"| {failure.kind} | `{failure.target}` | {row['components']} | {len(broken)} | {len(row['rerouted'])} | {', '.join(broken) or '—'} |"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    topology = Topology.model_validate_json(args.snapshot.read_bytes())
    with args.output.open("x", encoding="utf8") as file:
        file.write("\n".join(matrix(topology)) + "\n")
