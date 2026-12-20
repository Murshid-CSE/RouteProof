"""Run with python -m benchmarks.measure from the repository root."""

import gc
import platform
import tracemalloc
from pathlib import Path
from statistics import median
from time import perf_counter_ns

import networkx as nx

from routeproof.graph import bfs, components, cuts, dfs, dijkstra

SIZES = (100, 500, 2000, 5000)
REPEATS = 7


def campus(size: int) -> nx.Graph:
    """Ten devices per site, with the last site cut off from the backbone."""
    network = nx.Graph()

    def connect(a: int, b: int):
        network.add_edge(str(a), str(b), weight=1 + (3 * a + b) % 9)

    for base in range(0, size, 10):
        if 0 < base < size - 10:
            connect(base - 10, base)
        for switch in range(3):
            connect(base + switch, base + (switch + 1) % 3)
        for host in range(3, 10):
            connect(base + host, base + host % 3)
    return network


def cases(network: nx.Graph):
    # Preserve the same neighbor order for the traversal comparisons.
    graph = {
        u: [(v, attrs["weight"]) for v, attrs in network[u].items()] for u in network
    }
    return [
        (
            "BFS",
            lambda: bfs(graph, "0"),
            lambda: ["0"] + [v for _, v in nx.bfs_edges(network, "0")],
        ),
        (
            "DFS",
            lambda: dfs(graph, "0"),
            lambda: list(nx.dfs_preorder_nodes(network, "0")),
        ),
        (
            "Dijkstra",
            lambda: dijkstra(graph, "0"),
            lambda: nx.single_source_dijkstra_path_length(network, "0"),
        ),
        (
            "Components",
            lambda: components(graph),
            lambda: sorted(sorted(c) for c in nx.connected_components(network)),
        ),
        (
            "Bridges + articulations",
            lambda: cuts(graph),
            lambda: (
                sorted(sorted(edge) for edge in nx.bridges(network)),
                sorted(nx.articulation_points(network)),
            ),
        ),
    ]


def profile(function) -> tuple[float, float]:
    samples = []
    for _ in range(REPEATS):
        start = perf_counter_ns()
        function()
        samples.append(perf_counter_ns() - start)
    gc.collect()
    tracemalloc.start()
    try:
        function()
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return median(samples) / 1_000_000, peak / 1024


def measure() -> str:
    rows = []
    for size in SIZES:
        network = campus(size)
        for label, local, reference in cases(network):
            # Materialize once to check agreement and warm both implementations.
            if local() != reference():
                raise ValueError(f"{label} mismatch at {size} devices")
            local_ms, local_kib = profile(local)
            ref_ms, ref_kib = profile(reference)
            rows.append(
                f"| {size} | {network.number_of_edges()} | {label} | "
                f"{local_ms:.3f} | {ref_ms:.3f} | {local_kib:.1f} | {ref_kib:.1f} |"
            )

    header = f"""# Physical graph benchmark

Run `python -m benchmarks.measure` in the repository root to replace this file.

Measured on {platform.system()} {platform.release()} ({platform.machine()}) with
{platform.python_implementation()} {platform.python_version()} and NetworkX {nx.__version__}.
All {len(rows)} paired outputs matched. This checks traversal order, weighted distances,
component membership, bridges and articulation points on the inputs below.
These are algorithm measurements. The largest case bypasses the API's
4,096-device limit by constructing adjacency lists directly. The measurements
do not predict packet delivery, full validation time or real campus performance.

Each synthetic site has three switches in a triangle and seven hosts distributed
across them. Sites form a chain with the last site disconnected. Link costs are
deterministic integers from 1 through 9. Single-source runs start at device 0.

Each time is the median of {REPEATS} calls after one warm-up. Each peak is one separate
`tracemalloc` run after garbage collection, measuring new traced Python allocations
including output construction. Both inputs are built before measurement. The
table excludes graph construction, resident input storage, API and database work.
Each implementation uses its native representation with the same neighbor order.
Both materialize output and sort component and cut lists. RouteProof finds both
cut types in one traversal, while the reference uses two public functions.
Small timing differences may vary with system load.

| Devices | Cables | Operation | RouteProof ms | NetworkX ms | RouteProof KiB | NetworkX KiB |
|---:|---:|:---|---:|---:|---:|---:|
"""
    return header + "\n".join(rows) + "\n"


if __name__ == "__main__":
    output = measure()
    Path(__file__).with_name("results.md").write_text(output, encoding="utf-8")
    print(output)
