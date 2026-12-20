"""Public entry points for API, benchmarks and the command-line demo."""

import json
from difflib import unified_diff
from ipaddress import IPv4Interface

from . import __version__
from .forwarding import Network
from .graph import analyze
from .models import Failure, Topology


def evaluate(topology: Topology) -> dict:
    network = Network(topology)
    return {
        "graph": analyze(topology),
        "checks": [network.check(c) for c in topology.checks],
    }


def simulate(topology: Topology, failure: Failure) -> Topology:
    changed = topology.model_copy(deep=True)
    kind, target = failure.kind, failure.target
    if kind == "link":
        for link in changed.links:
            if link.id == target and link.up:
                link.up = False
                return changed
    for device in changed.devices:
        if device.id == target:
            if kind == device.kind and device.up:
                device.up = False
                return changed
            if kind == "dns" and "dns" in device.services:
                device.services.remove("dns")
                return changed
        if kind == "route":
            for index in range(len(device.routes)):
                if target == f"{device.id}:{index}":
                    device.routes.pop(index)
                    return changed
        for p in device.interfaces:
            if f"{device.id}:{p.name}" != target:
                continue
            if kind == "subnet" and p.ip:
                mask = 32 if p.ip.network.prefixlen != 32 else 0
                p.ip = IPv4Interface(f"{p.ip.ip}/{mask}")
                return changed
            if kind == "vlan":
                used = {i.vlan for d in changed.devices for i in d.interfaces}
                for vlan in range(4094, 0, -1):
                    if vlan not in used:
                        p.vlan = vlan
                        return changed
                raise ValueError("No unused VLAN for isolation")
    raise ValueError(
        f"Unknown, incompatible or already failed target {target} for {kind}"
    )


def lines(topology):
    return json.dumps(
        topology.model_dump(mode="json"), indent=2, sort_keys=True, ensure_ascii=False
    ).splitlines()


def attachments(topology: Topology) -> dict:
    """A link ID can be reused after rewiring. Endpoint order is immaterial."""
    return {link.id: tuple(sorted((link.a, link.b))) for link in topology.links}


def path_signature(row, cables):
    return tuple(
        tuple((link, cables[link]) for link in row[field])
        for field in ("forward_links", "reverse_links")
    )


def compare(before: Topology, after: Topology) -> dict:
    left, right = evaluate(before), evaluate(after)
    left_cables, right_cables = attachments(before), attachments(after)
    first = {row["id"]: row for row in left["checks"]}
    last = {row["id"]: row for row in right["checks"]}
    # Reusing an ID for a different intent must not hide a removed requirement.
    stable = {
        key
        for key in first.keys() & last.keys()
        if all(
            first[key][field] == last[key][field]
            for field in ("source", "destination", "service", "expect")
        )
    }

    def flipped(key, initially):
        return first[key]["passed"] == initially and last[key]["passed"] != initially

    return {
        "engine_version": __version__,
        "before": left,
        "after": right,
        "diff": list(
            unified_diff(lines(before), lines(after), "before", "after", lineterm="")
        ),
        "regressions": sorted(k for k in stable if flipped(k, True)),
        "recoveries": sorted(k for k in stable if flipped(k, False)),
        "added": sorted(last.keys() - stable),
        "removed": sorted(first.keys() - stable),
        "rerouted": sorted(
            k
            for k in stable
            if first[k]["passed"]
            and last[k]["passed"]
            and path_signature(first[k], left_cables)
            != path_signature(last[k], right_cables)
        ),
    }
