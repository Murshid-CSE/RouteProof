"""Check a saved FRR run against today's RouteProof input, without Docker."""

import argparse
import json
from pathlib import Path
from statistics import median

from .export import read, wiring
from .measure import ROOT, expectations, require, sequence, validate_snapshot


def verify(report):
    protocol = report["protocol"]
    require(protocol in ("ospf", "bgp"), "Unknown protocol")
    trials = report["trials"]
    require(1 <= trials <= 5, "Bad trial count")
    topology = read()
    addresses, _ = wiring(topology)
    cases = list(sequence(protocol, trials))
    stages = report["stages"]
    require(
        [(s["trial"], s["case"]) for s in stages] == cases,
        "Stage missing or out of order",
    )
    timings = {"withdrawn": [], "restored": []}
    for stage in stages:
        name, state = stage["case"], stage["observed"]
        expected = expectations(topology, protocol, name)
        validate_snapshot(protocol, expected, state)
        samples = stage["samples"]
        require(len(samples) >= 3, "Missing forwarding samples")
        times = [s["ms"] for s in samples]
        require(
            times[0] > 0
            and times == sorted(set(times))
            and times[-1] == stage["stable_ms"],
            "Inconsistent timing log",
        )
        for node, port in [("r1", "srv:nic"), ("r4", "pc:nic")]:
            route = state["routes"][node]
            require(
                route["protocol"] == protocol
                and route["prefix"] == str(addresses[port].network),
                "Wrong remote LAN or protocol",
            )
            require(samples[-1][node] == route["via"], "Linux and FRR disagree")
        for sample in samples[-3:]:
            require(
                sample["pc"] is True
                and sample["r4"]
                and all(
                    sample[n] == route["via"] for n, route in expected["routes"].items()
                ),
                "Forwarding did not stabilize",
            )
        if name in timings:
            timings[name].append(times[-1])
    return {case: median(values) for case, values in timings.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "reports",
        nargs="*",
        type=Path,
        default=[ROOT / "evidence" / f"{p}.json" for p in ("ospf", "bgp")],
    )
    for file in parser.parse_args().reports:
        data = json.loads(file.read_text())
        results = verify(data)
        print(
            f"PASS {data['protocol']} | {len(data['stages'])} stages | median observed "
            f"withdrawal {results['withdrawn']} ms | restoration {results['restored']} ms"
        )
