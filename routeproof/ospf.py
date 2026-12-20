"""Deterministic, single-area OSPF-style steady-state routing model.

Only enabled routers connected by a matching, active, numbered point-to-point
IPv4 or IPv6 segment become neighbors. This model is not an OSPF implementation:
it exchanges no packets, has no LSAs, DR election, timers, areas or L2 discovery.
"""

from collections import defaultdict
from heapq import heappop, heappush
from ipaddress import ip_address

from .routing import Entry


def neighbors(network):
    """Build a separate adjacency graph for each address family."""
    graphs = {4: defaultdict(list), 6: defaultdict(list)}
    for key, (peer, link) in network.cables.items():
        node = key.split(":")[0]
        remote = peer.split(":")[0]
        local_port, remote_port = network.ports[key], network.ports[peer]
        if not (network.devices[node].ospf and network.devices[remote].ospf):
            continue
        if network.carrier(key):
            continue
        if (
            local_port.ip.network != remote_port.ip.network
            or local_port.vlan != remote_port.vlan
        ):
            continue
        graphs[local_port.ip.version][node].append(
            (remote, link.cost, local_port.name, str(remote_port.ip.ip))
        )
    return graphs


def shortest_paths(graph, source):
    """Return each reachable router's cost and deterministic first hop."""
    best = {source: (0, "", "")}
    queue = [(0, "", "", source)]
    while queue:
        cost, port, hop, node = heappop(queue)
        if (cost, port, hop) != best[node]:
            continue
        for remote, weight, local_port, remote_address in graph.get(node, ()):
            candidate = (cost + weight, port or local_port, hop or remote_address)
            if remote not in best or candidate < best[remote]:
                best[remote] = candidate
                heappush(queue, (*candidate, remote))
    best.pop(source)
    return best


def learned_routes(network):
    """Install a route to each connected prefix advertised by a reachable router."""
    graphs = neighbors(network)
    connected = defaultdict(list)
    for device in network.devices.values():
        if not device.ospf:
            continue
        connected[device.id] = [
            r.prefix for r in network.tables[device.id] if r.protocol == "connected"
        ]

    learned = defaultdict(list)
    for source in sorted(connected):
        for family, graph in graphs.items():
            paths = shortest_paths(graph, source)
            for remote, (cost, port, hop) in sorted(paths.items()):
                for prefix in connected[remote]:
                    if prefix.version == family:
                        # A modeled stub advertisement adds one unit of cost.
                        learned[source].append(
                            Entry(prefix, port, ip_address(hop), cost + 1, "ospf")
                        )
    return learned
