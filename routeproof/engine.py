"""Public entry points for API, benchmarks and the command-line demo."""

import json
from difflib import unified_diff
from ipaddress import ip_interface

from . import __version__
from .forwarding import Network
from .graph import analyze
from .models import Failure, Topology


def evaluate(topology: Topology, *, include_routing_tables: bool = True) -> dict:
    network = Network(topology)
    result = {
        "graph": analyze(topology),
        "checks": [network.check(c) for c in topology.checks],
    }
    if include_routing_tables and any(d.ospf for d in topology.devices):
        result["routing_tables"] = {
            d.id: [
                {
                    "prefix": str(row.prefix),
                    "port": row.port,
                    "via": str(row.via) if row.via else None,
                    "metric": row.metric,
                    "protocol": row.protocol,
                }
                for row in network.tables[d.id]
            ]
            for d in topology.devices
            if d.ospf
        }
    return result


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
            if kind == "interface" and p.up:
                p.up = False
                return changed
            if kind == "subnet" and p.ip:
                maximum = p.ip.max_prefixlen
                mask = maximum if p.ip.network.prefixlen != maximum else 0
                p.ip = ip_interface(f"{p.ip.ip}/{mask}")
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
    def pair(trace):
        return tuple(
            tuple((link, cables[link]) for link in trace[field])
            for field in ("forward_links", "reverse_links")
        )

    prerequisites = tuple(
        sorted(
            (trace["destination"], trace["service"], pair(trace))
            for trace in row.get("dependency_paths", [])
        )
    )
    return pair(row), prerequisites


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
