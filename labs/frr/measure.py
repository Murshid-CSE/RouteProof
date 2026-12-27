"""Measure Linux forwarding and FRR state across a controlled link change."""

import argparse
import json
import time
from datetime import UTC, datetime
from pathlib import Path

from .export import ROUTERS, WIRES, prediction, read, wiring
from .lab import Lab, parallel

ROOT = Path(__file__).resolve().parent


def require(value, detail):
    if not value:
        raise ValueError(detail)


def peer_states(lab, name):
    if lab.protocol == "ospf":
        data = json.loads(lab.cli(name, "show ip ospf neighbor json"))
        return {
            peer["address"]: peer["state"].split("/")[0]
            for group in data.get("neighbors", {}).values()
            for peer in group
        }
    data = json.loads(lab.cli(name, "show bgp ipv4 unicast summary json"))
    return {addr: p["state"] for addr, p in data.get("peers", {}).items()}


def installed(lab, node, prefix):
    entries = json.loads(lab.cli(node, f"show ip route {prefix} json")).get(prefix, [])
    routes = [
        r
        for r in entries
        if r.get("installed") and r.get("selected") and r["protocol"] == lab.protocol
    ]
    require(
        len(routes) == 1,
        f"{node} has no unique installed {lab.protocol} route to {prefix}",
    )
    route = routes[0]
    via = [n["ip"] for n in route["nexthops"] if n.get("fib") and n.get("active")]
    require(len(via) == 1, f"Expected a single active next hop at {node}")
    return {
        "prefix": prefix,
        "protocol": route["protocol"],
        "via": via[0],
        "metric": route["metric"],
        "distance": route["distance"],
    }


def candidates(lab, prefix):
    info = json.loads(lab.cli("r1", f"show bgp ipv4 unicast {prefix} json"))
    return [
        {
            "via": p["nexthops"][0]["ip"],
            "as_path": p["aspath"]["string"],
            "local_preference": p.get("locPrf", 100),
            "best": bool(p.get("bestpath", {}).get("overall")),
        }
        for p in info.get("paths", [])
        if p.get("valid")
    ]


def expectations(topology, protocol, case):
    addresses, _ = wiring(topology)
    down = case == "withdrawn"
    peers = {r: [] for r in ROUTERS}
    for name, (a, b) in WIRES.items():
        if name in {"Lab", "Resolver"} or (down and name == "North-1"):
            continue
        for local, remote in ((a, b), (b, a)):
            peers[local.split(":")[0]].append(str(addresses[remote].ip))
    if protocol == "ospf":
        result = prediction(topology, down)
    else:
        north = str(addresses["r2:west"].ip)
        south = str(addresses["r3:west"].ip)
        short = case == "equal" or down
        paths = [
            {
                "via": south,
                "as_path": "65003 65004",
                "local_preference": 100,
                "best": short,
            }
        ]
        if not down:
            paths.append(
                {
                    "via": north,
                    "as_path": "65002 65002 65004",
                    "local_preference": 100 if short else 200,
                    "best": not short,
                }
            )
        result = {"routes": {"r1": {"via": south if short else north}}, "paths": paths}
    return {**result, "neighbors": peers}


def validate_snapshot(protocol, expected, observed):
    state = "Full" if protocol == "ospf" else "Established"
    for node, desired in expected["neighbors"].items():
        actual = {ip for ip, s in observed["neighbors"][node].items() if s == state}
        require(
            actual == set(desired),
            f"{node} active peers {actual} differ from {desired}",
        )
    for node, desired in expected["routes"].items():
        route = observed["routes"][node]
        require(route["protocol"] == protocol, f"Wrong protocol at {node}")
        for field, value in desired.items():
            require(
                route[field] == value, f"{node} {field} differs from prediction {value}"
            )
    if protocol == "bgp":

        def ordered(rows):
            return sorted(rows, key=lambda p: p["via"])

        require(
            ordered(observed["paths"]) == ordered(expected["paths"]),
            f"Unexpected BGP candidates {observed['paths']}",
        )


def snapshot(lab, addresses):
    targets = {
        "r1": str(addresses["srv:nic"].network),
        "r4": str(addresses["pc:nic"].network),
    }
    routes = parallel(lambda n: installed(lab, n, targets[n]), list(targets))
    peers = parallel(lambda n: peer_states(lab, n), ROUTERS)
    result = {"routes": routes, "neighbors": peers}
    if lab.protocol == "bgp":
        result["paths"] = candidates(lab, targets["r1"])
    return result


def measure(lab, topology, case, action, trial):
    addresses, _ = wiring(topology)
    desired = expectations(topology, lab.protocol, case)
    server = str(addresses["srv:nic"].ip)
    client = str(addresses["pc:nic"].ip)
    probes = []
    start = time.monotonic()
    action()
    streak = 0
    last = "Waiting for the kernel route and an ICMP reply"

    def probe(node):
        if node == "pc":
            reply = lab.run(
                "pc", "ping", "-n", "-c", "1", "-W", "0.4", server, check=False
            )
            return "1 received" in reply
        raw = lab.run(
            node,
            "ip",
            "-j",
            "-4",
            "route",
            "get",
            server if node == "r1" else client,
            check=False,
        )
        rows = json.loads(raw or "[]")
        return rows[0].get("gateway") if rows else None

    while time.monotonic() - start < 60:
        sample = parallel(probe, ["pc", "r1", "r4"])
        sample["ms"] = round(1000 * (time.monotonic() - start))
        probes.append(sample)
        correct = (
            sample["pc"]
            and sample["r4"]
            and all(sample[n] == route["via"] for n, route in desired["routes"].items())
        )
        streak = streak + 1 if correct else 0
        if streak >= 3:
            try:
                actual = snapshot(lab, addresses)
                validate_snapshot(lab.protocol, desired, actual)
                require(
                    all(sample[n] == actual["routes"][n]["via"] for n in ("r1", "r4")),
                    "Kernel and FRR disagree",
                )
            except ValueError as exc:
                last = str(exc)
            else:
                print(
                    lab.protocol,
                    trial,
                    case,
                    sample["r1"],
                    sample["ms"],
                    "ms",
                    flush=True,
                )
                return {
                    "trial": trial,
                    "case": case,
                    "stable_ms": sample["ms"],
                    "samples": probes,
                    "observed": actual,
                }
        time.sleep(0.15)
    raise RuntimeError(f"{case} did not stabilize. {last}. Last probes {probes[-3:]}")


def sequence(protocol, count):
    yield 0, "baseline"
    if protocol == "bgp":
        yield 0, "equal"
        yield 0, "preferred"
    for trial in range(1, count + 1):
        yield trial, "withdrawn"
        yield trial, "restored"


def run(protocol, count, destination):
    topology = read()
    lab = Lab(topology, protocol)
    actions = {
        "baseline": lambda: None,
        "withdrawn": lambda: lab.set_link("down"),
        "restored": lambda: lab.set_link("up"),
        "equal": lambda: lab.preference(100),
        "preferred": lambda: lab.preference(200),
    }
    report = {
        "started_utc": datetime.now(UTC).isoformat(),
        "protocol": protocol,
        "trials": count,
        "stages": [],
    }
    with lab.active():
        report["frr"] = lab.run("r1", "dpkg-query", "-W", "frr").split()[-1]
        for trial, case in sequence(protocol, count):
            report["stages"].append(measure(lab, topology, case, actions[case], trial))
    destination.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("protocol", choices=("ospf", "bgp"))
    parser.add_argument("--trials", type=int, choices=range(1, 6), default=3)
    args = parser.parse_args()
    out = (
        ROOT
        / "runs"
        / (
            args.protocol
            + "-"
            + datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
            + ".json"
        )
    )
    out.parent.mkdir(exist_ok=True)
    run(args.protocol, args.trials, out)
    print(out.name)
