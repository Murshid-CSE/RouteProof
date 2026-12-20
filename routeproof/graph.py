"""Physical links only. A cable path does not establish IP reachability."""

from collections import deque
from heapq import heappop, heappush
from math import inf

# Each occurrence represents one cable, including any parallel cables.
Graph = dict[str, list[tuple[str, int]]]


def build_graph(topology) -> Graph:
    """Include isolated active devices and only links with two live ports."""
    graph = {device.id: [] for device in topology.devices if device.up}
    ports = {
        f"{device.id}:{port.name}": device.id
        for device in topology.devices
        if device.up
        for port in device.interfaces
        if port.up
    }
    for link in topology.links:
        if link.up and link.a in ports and link.b in ports:
            a, b = ports[link.a], ports[link.b]
            graph[a].append((b, link.cost))
            graph[b].append((a, link.cost))
    return graph


def bfs(graph: Graph, source: str) -> list[str]:
    """Visit a component in increasing hop count, breaking ties by input order."""
    seen = {source}
    order = []
    queue = deque([source])
    while queue:
        node = queue.popleft()
        order.append(node)
        for neighbor, _ in graph[node]:
            if neighbor not in seen:
                seen.add(neighbor)
                queue.append(neighbor)
    return order


def dfs(graph: Graph, source: str) -> list[str]:
    """Explore one branch at a time without relying on Python's recursion depth."""
    seen = set()
    order = []
    stack = [source]
    while stack:
        node = stack.pop()
        if node in seen:
            continue
        seen.add(node)
        order.append(node)
        # Push the first cable last so it is processed first.
        stack.extend(v for v, _ in reversed(graph[node]) if v not in seen)
    return order


def dijkstra(graph: Graph, source: str) -> dict[str, int]:
    """Minimum total physical cost from source. Link costs must be positive."""
    distances = {source: 0}
    queue = [(0, source)]
    while queue:
        cost, node = heappop(queue)
        if cost > distances[node]:
            continue  # A cheaper path was added after this entry.
        for neighbor, weight in graph[node]:
            candidate = cost + weight
            if candidate < distances.get(neighbor, inf):
                distances[neighbor] = candidate
                heappush(queue, (candidate, neighbor))
    return distances


def components(graph: Graph) -> list[list[str]]:
    """Restart BFS in each unvisited island, including isolated devices."""
    visited = set()
    groups = []
    for node in graph:
        if node not in visited:
            group = bfs(graph, node)
            visited.update(group)
            groups.append(sorted(group))
    return sorted(groups)


def cuts(graph: Graph) -> tuple[list[list[str]], list[str]]:
    """Find bridges and articulation devices by iterative low-link DFS.

    low[u] is the earliest discovery number reachable from u's DFS subtree
    using tree edges followed by at most one back edge.
    """
    discovery = {}
    low = {}
    parent = {}
    skipped_reverse = set()
    bridges = []
    articulations = set()

    for root in graph:
        if root in discovery:
            continue
        root_children = 0
        discovery[root] = low[root] = len(discovery)
        # Keep each unfinished call's neighbor iterator on the stack.
        stack = [(root, iter(graph[root]))]
        while stack:
            node, neighbors = stack[-1]
            for neighbor, _ in neighbors:
                if neighbor not in discovery:
                    parent[neighbor] = node
                    if node == root:
                        root_children += 1
                    discovery[neighbor] = low[neighbor] = len(discovery)
                    stack.append((neighbor, iter(graph[neighbor])))
                    break  # Resume node after the child has finished.
                if neighbor == parent.get(node) and node not in skipped_reverse:
                    # Skip only the cable we arrived on. A second cable back
                    # to the parent is a real alternate path.
                    skipped_reverse.add(node)
                    continue
                low[node] = min(low[node], discovery[neighbor])
            else:
                stack.pop()
                if node == root:
                    if root_children > 1:
                        articulations.add(root)
                    continue
                p = parent[node]
                low[p] = min(low[p], low[node])
                if low[node] > discovery[p]:
                    bridges.append(sorted((p, node)))
                if p != root and low[node] >= discovery[p]:
                    articulations.add(p)
    return sorted(bridges), sorted(articulations)


def analyze(topology) -> dict:
    """Summarize the active graph, tracing from the first active device."""
    graph = build_graph(topology)
    source = next(iter(graph), None)
    bridges, articulations = cuts(graph)
    return {
        "components": components(graph),
        "bridges": bridges,
        "articulations": articulations,
        "bfs": bfs(graph, source) if graph else [],
        "dfs": dfs(graph, source) if graph else [],
        "distances": dijkstra(graph, source) if graph else {},
    }
