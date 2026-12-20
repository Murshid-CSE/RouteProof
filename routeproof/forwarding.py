"""Trace explicit service intents across an IPv4, access-VLAN network."""

from collections import defaultdict, deque
from dataclasses import dataclass, field
from ipaddress import IPv4Address

from .models import Check, Topology
from .routing import Entry, select


@dataclass
class Trace:
    nodes: list[str] = field(default_factory=list)
    links: list[str] = field(default_factory=list)
    steps: list[str] = field(default_factory=list)
    reason: str = ""
    fix: str = ""
    denied: bool = False

    def stop(self, reason, fix, denied=False):
        self.reason, self.fix, self.denied = reason, fix, denied
        self.steps.append(reason)
        return self


class Network:
    """Index a single snapshot. Never modify input while answering queries."""

    def __init__(self, topology: Topology):
        self.devices = {d.id: d for d in topology.devices}
        self.ports = {
            f"{d.id}:{p.name}": p for d in topology.devices for p in d.interfaces
        }
        self.owners = {p.ip.ip: k for k, p in self.ports.items() if p.ip}
        self.cables = {}
        for link in topology.links:
            self.cables[link.a] = (link.b, link)
            self.cables[link.b] = (link.a, link)
        self.rules = defaultdict(list)
        for i, rule in enumerate(topology.rules, 1):
            self.rules[rule.at].append((i, rule))
        self.tables = {d.id: self.table(d) for d in topology.devices}

    def unavailable(self, key):
        node = key.split(":")[0]
        if not self.devices[node].up:
            return f"Device {node} is down"
        if not self.ports[key].up:
            return f"Interface {key} is down"
        return ""

    def carrier(self, key):
        if key not in self.cables:
            return f"No cable on {key}"
        peer, link = self.cables[key]
        if not link.up:
            return f"Link {link.id} is down"
        return self.unavailable(key) or self.unavailable(peer)

    def table(self, device):
        # A direct carrier loss withdraws a route. A distant fault or
        # unsuccessful ARP does not magically activate a floating static.
        rows = [Entry(p.ip.network, p.name) for p in device.interfaces if p.ip]
        rows += [Entry(r.prefix, r.port, r.via, r.metric) for r in device.routes]
        return [r for r in rows if not self.carrier(f"{device.id}:{r.port}")]

    def segment(self, start: str, target: str):
        """Resolve an exact neighbor port across live switches on one VLAN."""
        vlan = self.ports[start].vlan
        queue = deque([start])
        seen = set()
        parent = {start: None}
        issue = ""
        while queue:
            out = queue.popleft()
            error = self.carrier(out)
            if error:
                issue = issue or error
                continue
            peer, link = self.cables[out]
            if self.ports[peer].vlan != vlan:
                issue = (
                    f"VLAN mismatch on {link.id} ({vlan} vs {self.ports[peer].vlan})"
                )
                continue
            if peer == target:
                # Recover the specific cable as well as the device at each hop.
                path = []
                while out:
                    peer, link = self.cables[out]
                    path.append((peer.split(":")[0], link.id))
                    out = parent[out]
                return list(reversed(path)), ""
            node = peer.split(":")[0]
            device = self.devices[node]
            if device.kind == "switch" and node not in seen:
                seen.add(node)
                for p in device.interfaces:
                    key = f"{node}:{p.name}"
                    if key != peer and p.up and p.vlan == vlan:
                        parent[key] = out
                        queue.append(key)
        if vlan != self.ports[target].vlan:
            issue = f"VLAN mismatch between {start} and {target}"
        return [], self.carrier(target) or issue or f"No switching path on VLAN {vlan}"

    def trace(self, src: str, dst: str, service: str) -> Trace:
        result = Trace(nodes=[src])
        source = self.devices[src].interfaces[0].ip.ip
        destination = self.devices[dst].interfaces[0].ip.ip
        current = src
        visited = set()
        while current != dst:
            if current in visited:
                return result.stop(
                    f"Routing loop at {current}", "Check next hops for a cycle."
                )
            visited.add(current)
            node = self.devices[current]
            if not node.up:
                return result.stop(
                    f"Device {current} is down", "Restore the failed device."
                )
            if node.kind == "endpoint" and current != src:
                return result.stop(
                    f"{current} cannot forward transit traffic",
                    "Use a router as gateway.",
                )
            for index, rule in self.rules[current]:
                if (
                    source in rule.source
                    and destination in rule.destination
                    and rule.service in (None, service)
                ):
                    match = f"{current} ACL #{index} {rule.action} for {source} → {destination} ({service})"
                    if rule.action == "deny":
                        return result.stop(
                            match, "Review the matching rule and its order.", True
                        )
                    result.steps.append(match)
                    break
            row = select(self.tables[current], destination)
            if row is None:
                # Explain a withdrawn best route separately from a missing route.
                configured = [Entry(p.ip.network, p.name) for p in node.interfaces]
                configured += [
                    Entry(r.prefix, r.port, r.via, r.metric) for r in node.routes
                ]
                withdrawn = select(configured, destination)
                if withdrawn:
                    error = self.carrier(f"{current}:{withdrawn.port}")
                    return result.stop(
                        f"{current} lost {withdrawn.prefix}. {error}",
                        "Restore the port, cable or peer, or add an alternate route.",
                    )
                return result.stop(
                    f"No route at {current} for {destination}",
                    "Check the mask and add a matching route with an on-link next hop.",
                )
            hop: IPv4Address = row.via or destination
            key = f"{current}:{row.port}"
            port = self.ports[key]
            result.steps.append(
                f"{current} matched {row.prefix} (metric {row.metric}) via {hop} on {row.port}, VLAN {port.vlan}"
            )
            if hop not in port.ip.network or hop == port.ip.ip:
                return result.stop(
                    f"Invalid next hop {hop} for {key} ({port.ip})",
                    "Correct the interface mask or gateway.",
                )
            target = self.owners.get(hop)
            if not target:
                return result.stop(
                    f"No interface owns {hop}", "Check the configured gateway address."
                )
            path, error = self.segment(key, target)
            if error:
                return result.stop(
                    f"{current} cannot resolve {hop}. {error}",
                    f"Check the mask, access VLAN and active links from {key} to {target}.",
                )
            for current, link in path:
                result.nodes.append(current)
                result.links.append(link)
        result.steps.append(f"Delivered to {dst} ({destination})")
        return result

    def check(self, c: Check):
        forward = self.trace(c.source, c.destination, c.service)
        reverse = Trace()
        steps = ["Request", *forward.steps]
        reason, fix = forward.reason, forward.fix
        passed = False
        if c.expect == "deny":
            # A dead server or a broken return route cannot establish isolation.
            passed = forward.denied
            if not reason:
                reason = "Prohibited request reached the destination"
                fix = "Add a matching deny rule before any broader permit."
            elif not passed:
                reason = f"Isolation unverified. {reason}"
        elif not reason:
            if c.service not in self.devices[c.destination].services:
                host = self.devices[c.destination].label
                reason = f"{host} is reachable but {c.service.upper()} is unavailable"
                fix = f"Add {c.service} to the services on {host} and repeat the check."
                steps.append(reason)
            else:
                reverse = self.trace(c.destination, c.source, c.service)
                steps.extend(["Reply", *reverse.steps])
                if reverse.reason:
                    reason, fix = "Return path failed. " + reverse.reason, reverse.fix
                else:
                    passed, reason = True, "Request and reply delivered"
        return dict(
            **c.model_dump(),
            passed=passed,
            reason=reason,
            fix="" if passed else fix,
            forward=forward.nodes,
            reverse=reverse.nodes,
            steps=steps,
            forward_links=forward.links,
            reverse_links=reverse.links,
        )
