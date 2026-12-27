"""Export the numbered IPv4 diamond in examples/ospf.json as a Containerlab lab."""

import argparse
import json
from itertools import combinations
from pathlib import Path

from routeproof.engine import evaluate
from routeproof.models import Failure, Topology
from routeproof.resilience import apply_failures

SOURCE = Path(__file__).resolve().parents[2] / "examples/ospf.json"
IMAGE = "routeproof-frr:lab"
ROUTERS = ("r1", "r2", "r3", "r4")
IDS = {r: f"10.255.0.{i}" for i, r in enumerate(ROUTERS, 1)}
ASNS = {r: 65000 + i for i, r in enumerate(ROUTERS, 1)}
# Only this named fixture is supported. Preserve its semantic interface names.
PORTS = {
    "pc": ["nic"],
    "r1": ["lan", "north", "south"],
    "r2": ["west", "east"],
    "r3": ["west", "east"],
    "r4": ["north", "south", "lan"],
    "srv": ["nic"],
}
INTERFACES = {
    f"{r}:{name}": f"eth{i}"
    for r, names in PORTS.items()
    for i, name in enumerate(names, 1)
}
WIRES = {
    "Lab": ("pc:nic", "r1:lan"),
    "North-1": ("r1:north", "r2:west"),
    "North-2": ("r2:east", "r4:north"),
    "South-1": ("r1:south", "r3:west"),
    "South-2": ("r3:east", "r4:south"),
    "Resolver": ("r4:lan", "srv:nic"),
}


def read():
    return Topology.model_validate_json(SOURCE.read_bytes())


def wiring(t):
    addresses = {f"{d.id}:{p.name}": p.ip for d in t.devices for p in d.interfaces}
    if (
        set(addresses) != set(INTERFACES)
        or t.rules
        or t.dependencies
        or any(
            not d.up
            or d.ospf != (d.id in ROUTERS)
            or d.kind != ("router" if d.id in ROUTERS else "endpoint")
            or any(not p.up or not p.ip or p.ip.version != 4 for p in d.interfaces)
            or (d.id in ROUTERS and d.routes)
            for d in t.devices
        )
    ):
        raise ValueError(
            "Expected the active four-router IPv4 diamond with no extra policies"
        )
    if {link.id: {link.a, link.b} for link in t.links} != {
        k: set(v) for k, v in WIRES.items()
    }:
        raise ValueError("Unsupported link layout")
    vlans = {f"{d.id}:{p.name}": p.vlan for d in t.devices for p in d.interfaces}
    peers = {}
    for link in t.links:
        a, b = link.a, link.b
        if (
            not link.up
            or addresses[a].network != addresses[b].network
            or addresses[a].ip == addresses[b].ip
            or vlans[a] != vlans[b]
        ):
            raise ValueError(f"Check link state, addresses and VLANs on {link.id}")
        peers[a], peers[b] = (b, link), (a, link)
    networks = [addresses[link.a].network for link in t.links]
    if any(a.overlaps(b) for a, b in combinations(networks, 2)):
        raise ValueError("Each point-to-point link needs a non-overlapping subnet")
    if any(
        addr.network.prefixlen < 31
        and addr.ip in {addr.network.broadcast_address, addr.network.network_address}
        for addr in addresses.values()
    ):
        raise ValueError("Expected a usable IPv4 address on every port")
    return addresses, peers


def ospf(router, peers):
    lines = []
    for name in PORTS[router]:
        key = f"{router}:{name}"
        _, link = peers[key]
        lines += [
            f"interface {INTERFACES[key]}",
            " ip ospf area 0.0.0.0",
            f" ip ospf cost {1 if name == 'lan' else link.cost}",
        ]
        if name != "lan":
            lines += [
                " ip ospf network point-to-point",
                " ip ospf hello-interval 1",
                " ip ospf dead-interval 4",
            ]
        lines.append("exit")
    lines += ["router ospf", f" ospf router-id {IDS[router]}"]
    if "lan" in PORTS[router]:
        lines.append(f" passive-interface {INTERFACES[router + ':lan']}")
    return lines + ["exit"]


def bgp(router, addresses, peers):
    # A longer northern AS path lets R1 demonstrate preference before path length.
    lines = ["route-map ALLOW permit 10", "exit"]
    if router == "r1":
        lines += ["route-map NORTH permit 10", " set local-preference 200", "exit"]
    if router == "r2":
        lines += ["route-map PAD permit 10", " set as-path prepend 65002", "exit"]
    lines += [f"router bgp {ASNS[router]}", f" bgp router-id {IDS[router]}"]
    family = [" address-family ipv4 unicast"]
    for name in PORTS[router]:
        key = f"{router}:{name}"
        peer, _ = peers[key]
        other = peer.split(":")[0]
        if name == "lan":
            family.append(f"  network {addresses[key].network}")
            continue
        ip = addresses[peer].ip
        lines += [
            f" neighbor {ip} remote-as {ASNS[other]}",
            f" neighbor {ip} timers 1 3",
            f" neighbor {ip} timers connect 1",
        ]
        inbound = "NORTH" if (router, other) == ("r1", "r2") else "ALLOW"
        outbound = "PAD" if (router, other) == ("r2", "r1") else "ALLOW"
        family += [
            f"  neighbor {ip} route-map {inbound} in",
            f"  neighbor {ip} route-map {outbound} out",
        ]
    return lines + family + [" exit-address-family", "exit"]


def generate(t, protocol):
    if protocol not in ("ospf", "bgp"):
        raise ValueError("Use ospf or bgp")
    addresses, peers = wiring(t)
    configs = {}
    for d in t.devices:
        ports = {INTERFACES[f"{d.id}:{p.name}"]: str(p.ip) for p in d.interfaces}
        plan = {"ports": ports, "protocol": protocol}
        config = ""
        if d.id in ROUTERS:
            commands = (
                ospf(d.id, peers) if protocol == "ospf" else bgp(d.id, addresses, peers)
            )
            config = "\n".join([f"hostname {d.id}", *commands, "end", ""])
        else:
            peer, _ = peers[d.id + ":nic"]
            if (
                len(d.routes) != 1
                or str(d.routes[0].prefix) != "0.0.0.0/0"
                or d.routes[0].via != addresses[peer].ip
            ):
                raise ValueError(
                    "Endpoint requires one default route to its attached router"
                )
            plan["gateway"] = str(d.routes[0].via)
        configs[d.id] = (plan, config)
    return configs


def prediction(t, failed):
    if failed:
        t = apply_failures(t, [Failure(kind="link", target="North-1")])
    result = evaluate(t)
    (check,) = result["checks"]
    if not check["passed"]:
        raise ValueError("The topology check failed")
    networks = {
        d.id: str(d.interfaces[0].ip.network) for d in t.devices if d.kind == "endpoint"
    }
    routes = {}
    for node, target in [("r1", "srv"), ("r4", "pc")]:
        options = [
            r for r in result["routing_tables"][node] if r["prefix"] == networks[target]
        ]
        route = min(options, key=lambda row: row["metric"])
        routes[node] = {"via": route["via"], "metric": route["metric"]}
    return {"routes": routes, "forward": check["forward"], "reverse": check["reverse"]}


def export(t, protocol, folder):
    configs = generate(t, protocol)
    folder.mkdir(parents=True, exist_ok=False)
    nodes = {}
    for name, (plan, config) in configs.items():
        node = folder / name
        node.mkdir()
        (node / "interfaces.json").write_text(json.dumps(plan, indent=2) + "\n")
        if config:
            (node / "frr.conf").write_text(config)
        nodes[name] = {
            "kind": "linux",
            "image": IMAGE,
            "network-mode": "none",
            "privileged": False,
            "cap-add": ["NET_ADMIN"] + (["SYS_ADMIN"] if name in ROUTERS else []),
            "sysctls": {"net.ipv4.ip_forward": "1" if name in ROUTERS else "0"},
            "binds": [f"./{name}:/opt/node:ro"],
            "exec": ["python3 /opt/boot.py /opt/node"],
        }
    links = [
        {"endpoints": [f"{key.split(':')[0]}:{INTERFACES[key]}" for key in pair]}
        for pair in WIRES.values()
    ]
    spec = {
        "name": f"routeproof-{protocol}",
        "topology": {"nodes": nodes, "links": links},
    }
    # JSON is valid YAML, so this exporter needs no third-party YAML library.
    (folder / "topology.clab.yml").write_text(json.dumps(spec, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("protocol", choices=["ospf", "bgp"])
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    export(read(), args.protocol, args.destination)
