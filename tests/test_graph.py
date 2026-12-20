from types import SimpleNamespace

import networkx as nx

from routeproof.graph import analyze, bfs, build_graph, components, cuts, dfs, dijkstra


def test_physical_bfs_with_outage():
    network = SimpleNamespace(
        devices=[
            SimpleNamespace(
                id=name, up=True, interfaces=[SimpleNamespace(name="eth0", up=True)]
            )
            for name in ("a", "b")
        ],
        links=[SimpleNamespace(a="a:eth0", b="b:eth0", up=True, cost=7)],
    )
    assert bfs(build_graph(network), "a") == ["a", "b"]
    network.links[0].up = False
    assert build_graph(network) == {"a": [], "b": []}
    assert bfs(build_graph(network), "a") == ["a"]
    network.links[0].up = True
    network.devices[0].interfaces[0].up = False
    assert analyze(network)["components"] == [["a"], ["b"]]
    network.devices[0].up = False
    assert analyze(network)["bfs"] == ["b"]
    network.devices[1].up = False
    assert analyze(network) == {
        "components": [],
        "bridges": [],
        "articulations": [],
        "bfs": [],
        "dfs": [],
        "distances": {},
    }


def test_two_parallel_links_are_not_bridges():
    graph = {
        "a": [("b", 10), ("b", 1)],
        "b": [("a", 10), ("a", 1), ("c", 4)],
        "c": [("b", 4)],
    }
    assert cuts(graph) == ([["b", "c"]], ["b"])
    assert dijkstra(graph, "a") == {"a": 0, "b": 1, "c": 5}


def test_path_longer_than_python_recursion_limit():
    count = 3000
    graph = {str(i): [] for i in range(count)}
    for i in range(1, count):
        graph[str(i - 1)].append((str(i), 1))
        graph[str(i)].append((str(i - 1), 1))
    bridges, articulations = cuts(graph)
    assert len(bridges) == count - 1
    assert len(articulations) == count - 2
    assert dfs(graph, "0") == list(graph)


def test_networkx_graph_atlas():
    """All 1,253 non-isomorphic simple undirected graphs of up to seven nodes."""
    for reference in nx.graph_atlas_g():
        graph = {str(node): [] for node in reference}
        for u, v in reference.edges:
            reference[u][v]["weight"] = 1 + (u + v) % 5
        for u in reference:
            for v, data in reference[u].items():
                graph[str(u)].append((str(v), data["weight"]))
        assert components(graph) == sorted(
            sorted(map(str, group)) for group in nx.connected_components(reference)
        ), reference.name
        bridges, articulations = cuts(graph)
        assert bridges == sorted(sorted(map(str, e)) for e in nx.bridges(reference)), (
            reference.name
        )
        assert articulations == sorted(map(str, nx.articulation_points(reference))), (
            reference.name
        )
        if graph:
            src = next(iter(reference))
            expected_bfs = [src] + [v for _, v in nx.bfs_edges(reference, src)]
            assert bfs(graph, str(src)) == list(map(str, expected_bfs)), reference.name
            assert dfs(graph, str(src)) == [
                str(v) for v in nx.dfs_preorder_nodes(reference, src)
            ], reference.name
            assert dijkstra(graph, str(src)) == {
                str(k): cost
                for k, cost in nx.single_source_dijkstra_path_length(
                    reference, src
                ).items()
            }, reference.name
