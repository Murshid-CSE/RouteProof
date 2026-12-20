# Physical graph benchmark

Run `python -m benchmarks.measure` in the repository root to replace this file.

Measured on Windows 10 (AMD64) with
CPython 3.11.9 and NetworkX 3.6.1.
All 20 paired outputs matched. This checks traversal order, weighted distances,
component membership, bridges and articulation points on the inputs below.
These are algorithm measurements. The largest case bypasses the API's
4,096-device limit by constructing adjacency lists directly. The measurements
do not predict packet delivery, full validation time or real campus performance.

Each synthetic site has three switches in a triangle and seven hosts distributed
across them. Sites form a chain with the last site disconnected. Link costs are
deterministic integers from 1 through 9. Single-source runs start at device 0.

Each time is the median of 7 calls after one warm-up. Each peak is one separate
`tracemalloc` run after garbage collection, measuring new traced Python allocations
including output construction. Both inputs are built before measurement. The
table excludes graph construction, resident input storage, API and database work.
Each implementation uses its native representation with the same neighbor order.
Both materialize output and sort component and cut lists. RouteProof finds both
cut types in one traversal, while the reference uses two public functions.
Small timing differences may vary with system load.

| Devices | Cables | Operation | RouteProof ms | NetworkX ms | RouteProof KiB | NetworkX KiB |
|---:|---:|:---|---:|---:|---:|---:|
| 100 | 108 | BFS | 0.035 | 0.153 | 12.3 | 15.4 |
| 100 | 108 | DFS | 0.127 | 0.272 | 11.1 | 14.9 |
| 100 | 108 | Dijkstra | 0.175 | 0.367 | 6.0 | 11.2 |
| 100 | 108 | Components | 0.113 | 0.069 | 12.6 | 15.5 |
| 100 | 108 | Bridges + articulations | 0.252 | 1.833 | 28.6 | 112.3 |
| 500 | 548 | BFS | 0.225 | 0.886 | 44.1 | 47.3 |
| 500 | 548 | DFS | 1.178 | 1.319 | 42.9 | 49.7 |
| 500 | 548 | Dijkstra | 0.955 | 1.481 | 20.3 | 35.2 |
| 500 | 548 | Components | 0.551 | 0.712 | 44.6 | 54.7 |
| 500 | 548 | Bridges + articulations | 3.394 | 14.089 | 124.2 | 497.1 |
| 2000 | 2198 | BFS | 1.812 | 3.908 | 171.4 | 173.9 |
| 2000 | 2198 | DFS | 5.683 | 5.368 | 170.2 | 189.2 |
| 2000 | 2198 | Dijkstra | 3.425 | 7.689 | 104.3 | 157.6 |
| 2000 | 2198 | Components | 2.510 | 3.276 | 176.3 | 217.1 |
| 2000 | 2198 | Bridges + articulations | 10.383 | 60.035 | 517.9 | 1975.1 |
| 5000 | 5498 | BFS | 3.806 | 9.102 | 682.5 | 685.5 |
| 5000 | 5498 | DFS | 18.424 | 14.928 | 681.3 | 749.6 |
| 5000 | 5498 | Dijkstra | 12.160 | 20.412 | 242.8 | 346.6 |
| 5000 | 5498 | Components | 6.932 | 10.127 | 682.9 | 828.4 |
| 5000 | 5498 | Bridges + articulations | 31.631 | 153.699 | 1525.3 | 5165.1 |
