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
| 100 | 108 | BFS | 0.036 | 0.155 | 12.3 | 15.4 |
| 100 | 108 | DFS | 0.167 | 0.295 | 11.1 | 14.9 |
| 100 | 108 | Dijkstra | 0.171 | 0.166 | 6.0 | 11.2 |
| 100 | 108 | Components | 0.112 | 0.121 | 12.6 | 15.5 |
| 100 | 108 | Bridges + articulations | 0.337 | 1.962 | 28.6 | 112.3 |
| 500 | 548 | BFS | 0.201 | 0.863 | 44.1 | 47.3 |
| 500 | 548 | DFS | 0.730 | 1.404 | 42.9 | 49.7 |
| 500 | 548 | Dijkstra | 0.588 | 1.566 | 20.3 | 35.2 |
| 500 | 548 | Components | 0.564 | 0.482 | 44.6 | 54.7 |
| 500 | 548 | Bridges + articulations | 2.135 | 15.346 | 124.2 | 497.1 |
| 2000 | 2198 | BFS | 2.069 | 3.190 | 171.4 | 173.9 |
| 2000 | 2198 | DFS | 5.850 | 5.761 | 170.2 | 189.2 |
| 2000 | 2198 | Dijkstra | 3.351 | 7.163 | 104.3 | 157.6 |
| 2000 | 2198 | Components | 2.465 | 3.369 | 176.3 | 217.2 |
| 2000 | 2198 | Bridges + articulations | 10.868 | 68.697 | 517.9 | 1975.1 |
| 5000 | 5498 | BFS | 5.186 | 10.435 | 682.5 | 685.5 |
| 5000 | 5498 | DFS | 23.523 | 14.908 | 681.3 | 749.6 |
| 5000 | 5498 | Dijkstra | 13.038 | 21.426 | 242.8 | 346.6 |
| 5000 | 5498 | Components | 7.519 | 9.759 | 682.9 | 828.4 |
| 5000 | 5498 | Bridges + articulations | 35.903 | 185.173 | 1525.3 | 5165.1 |
