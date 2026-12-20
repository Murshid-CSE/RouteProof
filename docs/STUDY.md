# RouteProof study guide

For version 2.0 change gate, fault comparisons, correction search, Cisco importer, IPv6, OSPF and service dependency code, begin with [version 2.0 engineering notes](V2_RELEASE.md), [change gate semantics](CHANGE_GATE.md), and [network model extensions](NETWORK_EXTENSIONS.md). Use the new interview exercises in the release notes alongside the original study guide below.

Start with a trace you can predict. Then study the graph, persistence and browser. Before reading a test, write down the result you expect and why. Use the [specification](SPEC.md) as a reference when the behavior surprises you.

## Lesson 1 — Follow one packet

Open [the three-device fixture](../tests/fixtures/routed.json). Draw pc → r → srv and mark the subnet boundary at r. pc has 192.0.2.10/24. The /24 mask is 255.255.255.0. Bitwise AND of its address with that mask yields 192.0.2.0. The server address 198.51.100.53 is outside that network. The PC must use 192.0.2.1. This is the local gateway, while the packet's destination stays 198.51.100.53.

Run these commands inside the development environment.

```text
python -m routeproof tests/fixtures/routed.json
python -m routeproof tests/fixtures/routed.json --fail route srv:0
python -m pytest -q tests/test_forwarding.py
```

The router's right interface is directly connected to 198.51.100.0/24. The server advertises the logical dns service. Its explicit route toward 192.0.2.0/24 makes a reply possible. Delete that route and the request still arrives. The reply stops on srv. Trace the exact place where Network.check starts the second call to Network.trace.

Use VS Code **Open Folder** on the project itself, select the .venv interpreter and install the Python debugger if needed. Put breakpoints inside select in routing.py and immediately after the segment call in forwarding.py. Start **Trace a VLAN failure** from Run and Debug. Watch current, destination, row, hop and target. The debugger sees both baseline and candidate. A useful conditional breakpoint is `current == "edge" and service == "https"`. The API profile needs the SQLite migration first and uses port 8001, independent of the Compose app.

## Lesson 2 — Read the model and engine

| File | Responsibility and decision |
|---|---|
| [examples/campus.json](../examples/campus.json) | A declarative fixture. Cables reference named ports so parallel links can be distinguished. Coordinates only affect display. |
| [routeproof/models.py](../routeproof/models.py) | Pydantic turns text into typed IPv4Interface, IPv4Network and IPv4Address values. Local validators check port and role constraints. The final validator checks relationships across lists. A bad reference is rejected early. A wrong route can be studied. |
| [routeproof/routing.py](../routeproof/routing.py) | Frozen Entry values represent table rows. select filters by membership and minimizes the tuple of negative prefix length and metric. Python min keeps the first equal key. A linear scan is easy to review at lab scale. A trie could reduce lookup work for large tables. |
| [routeproof/forwarding.py](../routeproof/forwarding.py) | Network indexes devices, ports, cables, IP owners and rules once per evaluation. carrier answers a local physical question. table derives active routes. segment finds the exact neighbor. trace repeats route and neighbor lookup. check interprets the service and intent. Trace records evidence as it goes. |
| [routeproof/graph.py](../routeproof/graph.py) | Active device adjacency lists power structural analysis. A repeated neighbor represents another physical cable. |
| [routeproof/engine.py](../routeproof/engine.py) | evaluate combines the two independent analyses. simulate deep-copies before mutation. compare joins results by stable intent and uses difflib for normalized configuration evidence. List order matters, so reordering can produce a large diff. |
| [routeproof/audit.py](../routeproof/audit.py) | Enumerates operations, always starts from the given snapshot, counts regressions among previously passing checks and sorts by count. The API serves the summary. The CLI writes the same measurements to a new Markdown file. |
| [routeproof/__main__.py](../routeproof/__main__.py) | argparse reads a file plus an optional comparison file or fault, then emits JSON. It bypasses HTTP and SQL. Errors are developer-facing exceptions. |
| [routeproof/__init__.py](../routeproof/__init__.py) | Defines the application package without starting a server as a side effect. |

**Mask exercise.** /30 leaves two host bits, so the four values end in .0 through .3 for each transit network here. .1 and .2 are peers. A /32 includes only its own address, so the original gateway normally falls outside it. Overly broad masks can cause the opposite problem. The sender thinks a remote host is local and tries to resolve it on the wrong segment.

**Policy exercise.** Source and destination match CIDR membership. An omitted service matches any logical service. Move a broad permit ahead of the Edge deny, then run the records checks. They fail because the first match wins. A rule at an endpoint applies when that endpoint transmits. Replies swap addresses. A reverse deny can break a permitted exchange even when its forward request succeeds.

## Lesson 3 — Explain the algorithms on a whiteboard

Let V denote active devices, E active cables, P ports, R the largest route table, A the longest local rule list and H transmitting IP hops in one direction. Adjacency operations below ignore the extra cost of ordering returned lists for predictable presentation.

| Algorithm | State and invariant | Time | Extra space |
|---|---|---|---|
| BFS | FIFO deque and seen set. Mark on enqueue so each node enters once. First visit follows a minimum number of edges. | O(V+E) | O(V) |
| DFS | Stack with neighbors pushed in reverse order. Continue down one branch before taking another. Duplicate pending nodes are skipped when popped. | O(V+E) | O(V+E) worst case |
| Components | Start BFS at each unseen vertex. The groups partition all active vertices including isolated ones. | O(V+E) traversal | O(V) |
| Dijkstra | Heap of tentative costs. Relax a neighbor on improvement, skip stale heap entries. Nonnegative costs ensure a minimum fresh pop is final. | O((V+E) log(V+E)) with lazy heap | O(V+E) |
| Bridges and articulation points | Iterative DFS with discovery times, low values and parent iterators. Propagate child values on completion. | O(V+E) traversal | O(V) plus output |
| Prefix lookup | Check each route covering the IP. Specificity precedes metric and input order. | O(R) | O(1) beyond the table |
| VLAN segment | Queue of outgoing ports, visited switches and predecessor map. Track cable IDs along the recovered path. | O(P+E) upper bound | O(P+V) |

Component and cut lists also cost up to O(V log V) to sort. A direction can cost O(H × (R + A + P + E)) after indexing. Count the independently routed reply, all checks and the second evaluation for comparisons. String traces and normalized JSON diffs require additional time and memory. The benchmark's Python allocation peak excludes most native memory.

**Low-link derivation.** On entry set discovery[u] = low[u] to the next number. A back edge can lower low[u] to a previously seen ancestor's discovery time. When a child v completes, take the minimum with low[v]. If low[v] is greater than discovery[u], the child subtree cannot return to u or higher without the tree cable, so that cable is a bridge. If low[v] equals discovery[u], the subtree can return to u but may still depend on u to reach its ancestors. That explains the greater-than-or-equal articulation condition for a non-root. A DFS root is an articulation only with at least two tree children. Skip just one reverse cable to the parent. A second cable is a valid back edge.

**Try by hand.** Draw A—B—C—A, then C—D. Removing C disconnects D. C—D is a bridge. Add another C—D cable and neither cable is individually a bridge. C still separates D. Compare this to the campus transit pair. A bridge can identify a vulnerability in the cable graph. A non-bridge can still carry a required route that fails after a policy edit.

## Lesson 4 — Track state through storage and HTTP

Read [the architecture](ARCHITECTURE.md) and [API examples](API.md) next to these files.

| File | What to inspect |
|---|---|
| [routeproof/db.py](../routeproof/db.py) | SQLAlchemy maps four tables. A request uses a Session to track writes. The composite reference prevents cross-project parents. The report's primary key is its simulation ID. SQLite enables foreign keys explicitly. |
| [alembic.ini](../alembic.ini) and [alembic/env.py](../alembic/env.py) | Locate the migrations and obtain the application URL and metadata. Alembic tracks which revision has run. |
| [0001_history.py](../alembic/versions/0001_history.py) and [revision template](../alembic/script.py.mako) | The revision creates tables in dependency order. Future revisions use the template. Review autogenerated operations before upgrading. Downgrade of the first migration destroys its domain tables. |
| [routeproof/api.py](../routeproof/api.py) | The lifespan initializes the engine and seeds an empty database. Dependencies supply one session and validated pagination. Response models describe OpenAPI. flush obtains IDs before commit. The final commit makes related rows durable together. Closing a failed session rolls back. |
| [routeproof/http.py](../routeproof/http.py) | Validates the media type and counts bytes across API POST chunks before allowing JSON decoding. |

Trace a POST with Swagger or the PowerShell example. Identify the request validation step, row lookup, model evaluation, database commit and response serialization. The simulation ID refers to one experiment. The snapshot ID refers to its input. Two simulations can use one snapshot. GET history returns summaries to keep response size down. The client fetches the selected detail when needed.

## Lesson 5 — Understand the browser

| File | What to inspect |
|---|---|
| [web/index.html](../web/index.html) and [mark.svg](../web/public/mark.svg) | Browser entry and project mark. Vite rewrites module assets during the build. |
| [main.tsx](../web/src/main.tsx) | Owns workspace, pending operation, selected check, scenario, tab and dialog state. A preview has its own topology. Back to snapshot clears that state. Saving creates another revision. |
| [model.ts](../web/src/model.ts) | TypeScript interfaces document normalized payloads. The target builder filters eligible devices, ports and routes. Runtime validation remains on the server. |
| [api.ts](../web/src/api.ts) | Relative fetch URLs, error handling, paging and browser JSON downloads. The simple UI loads all metadata pages. Very large histories would benefit from an incremental list. |
| [Network.tsx](../web/src/Network.tsx) | Cytoscape owns coordinates and cable rendering. Focusable HTML buttons follow rendered positions, pan and zoom. A ResizeObserver fits the map. Cleanup destroys the instance. Direction chooses the corresponding cable list. |
| [Inspect.tsx](../web/src/Inspect.tsx) | Native modal, selected device and its routes, graph metrics, policy trace and report panels. Failed intents sort first without modifying stored order. |
| [Forms.tsx](../web/src/Forms.tsx) | The fault picker creates a typed request. The editor reads local text, parses JSON, then relies on server validation. |
| [History.tsx](../web/src/History.tsx) | Compare selectors, version list, preview and report history. Review the direction of the two snapshot IDs before explaining a recovery. |
| [styles.css](../web/src/styles.css) | Spacing, typography, focus styles, path and status colors, dialogs and narrow layouts. |
| web/package.json, package-lock.json, tsconfig.json and vite.config.ts | Declare runtime and development dependencies, lock resolved packages, type-check code and proxy /api in development. |

## Lesson 6 — Dependencies and release path

- Python 3.11 provides ipaddress, heapq, collections, difflib, dataclasses, JSON and CLI utilities. Pydantic validates data. FastAPI uses Starlette for HTTP infrastructure. Uvicorn serves the ASGI application. SQLAlchemy provides transactions, Psycopg speaks PostgreSQL, Alembic versions its schema and Mako renders migration templates. NetworkX is the independent graph reference.
- Pytest discovers tests and supplies fixtures. The Starlette test client uses httpx2. Ruff formats and checks Python. requirements.txt declares runtime ranges, requirements-dev.txt adds quality tools and requirements.lock constrains the tested versions. Transitive packages are installed by pip. Regenerate constraints in a clean environment and rerun both database modes before accepting upgrades.
- React and React DOM render components, TypeScript and React type packages validate call sites, Cytoscape.js draws the graph, Lucide supplies interface icons, and Fontsource packages Inter locally. Vite and its React plugin build assets. Prettier formats browser sources. The root npm manifest and lockfile isolate Playwright from UI dependencies.
- [demo.py](../demo.py) creates a development environment, builds the browser, migrates SQLite and starts Uvicorn. [Dockerfile](../Dockerfile) builds in two stages. [.dockerignore](../.dockerignore) limits the build context. [compose.yaml](../compose.yaml) supplies a local database with a named volume and health checks. [.env.example](../.env.example) documents the Compose variables. [.gitignore](../.gitignore) excludes secrets, local data, builds and caches.
- [CI](../.github/workflows/ci.yml) installs locked dependencies, checks code, runs Pytest, repeats storage tests on PostgreSQL, builds the UI, runs Chromium and checks Compose. [.vscode/launch.json](../.vscode/launch.json) offers two local debugger entry points.

## Lesson 7 — Trust and extend the result

Read test_routing for route priority, test_graph for independent comparisons, test_forwarding for packet cases, test_audit for the fault matrix, test_benchmark for generated labels and test_api for history and transaction behavior. These live in [tests](../tests). [Playwright configuration](../playwright.config.ts) starts [an isolated API](../e2e/server.py) with a temporary SQLite database. [Browser scenarios](../e2e/workspace.spec.ts) exercise the built UI. [measure.py](../benchmarks/measure.py) compares graph algorithms. [validation.py](../benchmarks/validation.py) measures validation against independent labels.

For a new fault, write a minimal counterexample first. Update Failure, simulate, scenarios, the UI's Kind and targets, and the API examples. Add a regression that checks the original snapshot is untouched, then re-run the API and browser suites. For a new verdict field, update the Python response model, TypeScript type, report view and reading of older saved reports. A required field may require a data migration. Finish by explaining one case where the model could disagree with a real router.
