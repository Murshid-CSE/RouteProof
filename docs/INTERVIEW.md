# RouteProof interview practice

Answer each question aloud before reading the explanation. For a technical round,
draw the relevant ports, choose a specific source and destination, then walk the
interviewer through the decision that changes the outcome. The examples use
synthetic addresses. These first 100 questions cover the original architecture and fundamentals. Continue with the [version 2 interview questions](INTERVIEW_V2.md) for the change gate, IPv6, OSPF, configuration import and the audit fixes.

## Product and architecture

1. **What problem does RouteProof solve for the placement team?**

   It checks whether proposed changes break named requirements before a lab exercise. A coordinator can compare a baseline with a failed switch and see which lab can still reach its exam service, where a request stopped and which setting to check.

2. **What is the smallest unit of evidence for a claim that the network works?**

   A check names a source endpoint, destination endpoint, service and expected action. A passing result is evidence for that combination under the supplied topology. A single passing lab gives no guarantee for other departments.

3. **Why use a structured topology instead of parsing vendor configurations?**

   JSON makes configuration choices visible and lets the same validated object drive the UI, graph and forwarding engine. Version 2 imports a documented Cisco-style subset into this model. Unsupported commands produce errors. Vendor-specific behavior outside the model requires independent validation.

4. **What separates the physical graph from the forwarding model?**

   `graph.py` connects devices through live cables. `forwarding.py` starts with the packet destination, chooses an outgoing interface and checks whether it can reach the required neighbor. The same connected component can contain several isolated VLANs.

5. **Why model intent separately from an ACL?**

   A rule describes configured behavior. A check describes required behavior. Removing a deny rule while keeping the prohibition check exposes a regression that a test derived from the new rules could miss.

6. **How does the simulator stay independent of a real campus?**

   Its inputs are topology objects and requested faults. IP addresses serve as lookup keys. Even a DNS check uses the simulated service inventory and a modeled reply path, so no resolver query or device credentials are required.

7. **What is the critical boundary between valid input and a healthy network?**

   The schema rejects ambiguity, such as two ports owning one IP. It allows analyzable mistakes, such as an unreachable gateway. Rejecting every broken network at import would prevent the program from explaining failures.

8. **Which part of the project would you demonstrate to distinguish it from a graph visualizer?**

   Keep the cables up and remove a necessary return route. Show that the physical component count stays constant, the request arrives and the reply fails. The explanation comes from two forwarding traces.

9. **Why keep a scenario separate from a saved configuration version?**

   A scenario records the effects of an experiment against a baseline. A snapshot represents a chosen version of the configuration. Trying several failures against one baseline should not force each subsequent experiment to inherit the previous failure.

10. **Which claims should you avoid making in a placement interview?**

    Avoid claiming universal reachability, production router equivalence or a new routing algorithm. A defensible contribution is a reproducible workflow that combines topology analysis, explicit service checks and version comparisons in one teaching project.

## IPv4 and route selection

11. **What does `10.3.4.65/26` tell the forwarding engine?**

    The mask is `255.255.255.192`. The interface address is `10.3.4.65` and the connected network covers `10.3.4.64` through `10.3.4.127`. Python's `IPv4Interface` retains both the host address and its network.

12. **When does an endpoint try to resolve the destination itself?**

    A selected connected entry has no configured next hop, so the neighbor lookup uses the final destination IP. With a static gateway entry the neighbor lookup uses the gateway IP while the original packet destination stays fixed.

13. **Which entry wins for `10.1.2.3` given `10.0.0.0/8` at metric 1 and `10.1.0.0/16` at metric 100?**

    The matching /16 wins. `routing.select` orders by negative prefix length, protocol preference (connected, static, OSPF-style), metric, then insertion order. The lower metric matters among equally specific matches from the same route source.

14. **How does the model handle an exact tie?**

    Python's `min` returns the first matching entry with the best key. Reordering two equal routes can change the selected port. There is no simulated load sharing across equal paths.

15. **What makes `0.0.0.0/0` useful and potentially misleading?**

    It matches every IPv4 address, so an endpoint can use one gateway for off-subnet traffic. The gateway still needs a valid onward route. Two routers pointing their defaults at each other can form a loop.

16. **What is the difference between a /32 route and a /32 interface in this model?**

    A /32 route selects one exact destination, possibly through a gateway on a wider connected network. A /32 interface's own network contains just its address. A different gateway cannot satisfy the model's on-link test on that interface.

17. **Can a static entry override a connected route?**

    Yes, if it matches a more specific prefix. For equal prefixes RouteProof explicitly prefers connected entries over static routes, then modeled OSPF routes. Metrics break ties within a protocol. That preference is a simplification of route installation on actual platforms.

18. **What happens if a gateway equals the sender's interface IP?**

    The address belongs to the connected subnet, yet it would send the packet back to the same interface. The trace rejects the self-referential next hop before searching the segment.

19. **Why can changing /24 to /16 break an application even when the new subnet is larger?**

    A host at `10.1.1.5` may now treat `10.1.2.8` as directly attached. It tries to resolve that distant host on its own VLAN. With the original /24 it could have selected the default router instead.

20. **What would speed up route lookup on a large table?**

    The current scan costs O(R) for R entries and uses constant extra selection space. An IPv4 binary trie can remember the last matching prefix while walking at most 32 address bits. Each prefix must retain metric and tie ordering, and the index needs updates when ports fail.

## Interfaces, VLANs and failures

21. **Why does a cable refer to two ports rather than two device IDs?**

    The same pair of routers may have multiple links, each with its own addressing, cost and status. Port references such as `r1:wan` distinguish those links and let a route select an exact egress.

22. **Why reject two cables attached to one port?**

    The cable index maps each physical port to one peer. Multiple peers would silently overwrite each other in that representation. Model fan-out with distinct switch ports.

23. **Does a disabled interface remove the device from the physical graph?**

    Only its incident cable becomes ineligible. An active device with no remaining links appears as a singleton component. Taking the whole device down excludes it from the active graph.

24. **How do you distinguish a missing route from one withdrawn after a failure?**

    If selection on the active table fails, the trace can inspect the configured entries. A matching configured route whose carrier is down points to a failed link, interface or peer. An absent matching entry calls for a prefix or gateway review.

25. **When does a higher-metric backup take over?**

    Suppose two static routes cover the same prefix through different ports. Losing the primary port's direct carrier removes its row from the active table, so the backup can win. A distant failure beyond a live peer may leave the primary selected.

26. **What approximation of ARP does the code make?**

    The owner index locates the exact interface holding the requested next-hop IP. A search then checks whether the sender can reach that interface across its VLAN. The simulation omits ARP caches, timers and actual Ethernet broadcasts.

27. **How does a frame traverse a modeled switch?**

    The segment search crosses a live cable whose peer has the expected VLAN. At a switch it explores other up ports in that VLAN. Routers and endpoints cannot silently bridge the segment.

28. **Can two endpoints on different VLANs communicate?**

    Yes, when a router can receive traffic in one segment and select an egress attached to the other. A lab endpoint on VLAN 10 can use its gateway to reach a server on VLAN 30 if both direction checks succeed.

29. **What can a redundant switching path tell you about spanning tree behavior?**

    It shows an available same-VLAN path in the model. RouteProof does not elect a root bridge, block ports or simulate convergence. A real switch network could use a different path or briefly interrupt forwarding.

30. **How does a routing loop differ from a switching cycle in the implementation?**

    The segment search marks already explored switches to avoid revisiting a cycle. The IP trace stops with a loop diagnosis when the same forwarding node recurs for a fixed destination. That shortcut relies on deterministic routing within a snapshot.

## Service checks and access policy

31. **Which route decisions does `lab-a-exam` exercise in the campus example?**

    Lab A at `10.42.10.11/24` chooses the default gateway `10.42.10.1` for `10.42.30.11`. The lab switch reaches Edge R1 on VLAN 10. Edge picks its metric 5 route via `10.42.90.2`. Core R2 then sees the server network as directly connected.

32. **What conditions make this permit check pass?**

    The request must reach the exam endpoint, the endpoint must list `https` and the reply must get back to Lab A. Any declared service prerequisites must also pass from the original client. The result describes modeled availability. It does not measure TLS certificates, application latency or exam login.

33. **Why compute the reply independently instead of reversing the request list?**

    Each router consults its own destination-specific table and policy. Core may prefer the standby connection for the lab subnet even while Edge prefers the primary for the server subnet. That asymmetry can be perfectly valid.

34. **How could you create an isolated reply-path failure in the sample?**

    Remove both routes to `10.42.10.0/24` from Core in a candidate version. Edge can still reach the exam portal, but Core cannot return traffic to either lab. The faculty subnet has separate routes.

35. **Why does the sample allow faculty to access Records while denying both labs?**

    The sample deny at Edge matches source `10.42.10.0/24`, destination `10.42.30.13/32` and service `https`. Faculty use a different source network. Their explicit permit check still needs successful delivery and a reply.

36. **What happens if a broad permit is placed above that deny?**

    Rules at a node use first-match order and default to permit when no rule matches. An earlier matching permit ends rule processing at that node. With the rest of the campus baseline unchanged, prohibited lab requests can now reach Records.

37. **Why would unplugging the lab cable fail an isolation check?**

    A failed cable prevents the request from reaching the intended deny rule. A prohibition passes only on an explicit forward-path denial, so blocking by accidental outage leaves isolation unverified. Restoring the cable can expose a missing policy.

38. **Can you place an incoming deny rule on the destination server?**

    The schema permits endpoint rules, but the trace evaluates rules on the sending endpoint and forwarding routers before each hop. On reaching the destination the request trace ends. An endpoint rule there can affect a reply. Model a request block on the source or a transit router.

39. **Does a successful request automatically authorize its reply?**

    No. The reverse trace swaps addresses, retains the service label and evaluates the rules encountered again. A deny on traffic from the exam subnet to the lab subnet can break the reply even when the forward policy permits the request.

40. **Why can DNS fail while the exam service check still passes?**

    The lab DNS and HTTPS checks are separate. The exam check targets a known endpoint and never resolves a hostname. For an exam that requires name resolution, readiness should require both checks. A future extension could record service dependencies explicitly.

## Data structures and graph algorithms

41. **Why store an adjacency list instead of an adjacency matrix?**

    With V devices and E live cables the lists use O(V + E) space and preserve parallel links directly. A matrix would need O(V²) cells even when each device has only a few cables, plus extra handling for multiple cables in one cell.

42. **Why mark a node as seen when enqueuing it in BFS?**

    If two neighbors reach the same switch, only the first one should enqueue it. With a `deque` each queue operation is constant time. Traversing a connected component costs O(V + E) over its vertices and edges.

43. **Can a BFS or DFS list be displayed as the actual packet path?**

    No. From a switch with two hosts, BFS can list the hosts consecutively even though there is no cable between them. A path requires predecessor information or an explicit forwarding trace.

44. **How does the iterative DFS preserve the expected child order?**

    It pushes adjacent nodes in reverse input order so the stack pops the first neighbor first. It checks visited status on pop, which permits duplicate pending entries but prevents re-expanding a vertex. A long chain avoids Python's recursion limit.

45. **Why can the graph report more devices than the Dijkstra distance map?**

    Single-source calculations start from the first active device. Unreachable devices have no finite distance and no map entry. The components algorithm restarts traversal in each remaining island, revealing those devices.

46. **How does Dijkstra handle discovering a cheaper path later?**

    The code pushes the improved distance onto a min-heap and skips stale entries when popped. With nonnegative costs the smallest current distance can be finalized safely. The lazy heap allows O(E) pending entries and O((V + E) log(V + E)) time.

47. **Would lowering the cost of the campus backup cable to one force IP failover?**

    On the static campus, no. A cable cost changes the physical distance calculation. Edge still prefers metric 5 over metric 50 on equal prefixes. On the OSPF-enabled example, link costs also determine the modeled SPF routes, so changing cost can change forwarding there.

48. **What does the low-link value of a DFS vertex mean?**

    It records the earliest discovery index reachable by descending its DFS subtree and using at most one back edge. When a child finishes, its low value propagates to its parent. This lets one traversal identify both kinds of cut.

49. **Why is a bridge test strict while one articulation test includes equality?**

    For tree edge `p → u`, `low[u] > discovery[p]` means the subtree cannot reach even p by another edge. If the values are equal the subtree can get back to p but cannot escape above it. A non-root p can therefore be a cut vertex even though this edge is not a bridge. A root needs two or more DFS children.

50. **What error would arise from skipping every edge to the DFS parent?**

    Both primary and standby cables can connect the same two routers. Only one is the tree edge. The second is a valid return to the parent and prevents a false bridge result. `skipped_reverse` records whether one reverse occurrence has already been ignored.

## Python implementation and change analysis

51. **Why type the lookup input as an `Iterable[Entry]`?**

    Selection only needs one pass, so callers can provide a tuple, list or generator. The filtered generator feeds `min` without allocating a list of matching routes. An empty match returns `None`.

52. **Why is `Entry` frozen while `Trace` is mutable?**

    Route entries represent lookup inputs whose fields should stay fixed during analysis. A trace accumulates steps and links as the engine walks a path. The two data classes express these different lifetimes.

53. **Why use `field(default_factory=list)` on trace fields?**

    Each request and reply needs independent lists. A factory creates a fresh list for each instance. Sharing a mutable list could mix two checks and present an impossible path to the user.

54. **What is the value of indexing a topology in `Network.__init__`?**

    Device ID, port, IP owner and peer lookups become dictionary operations with average O(1) access. Many checks can share one set of indexes. Building a new network after a fault prevents stale carrier or route decisions.

55. **Why key ACL lists by device instead of evaluating every rule at every hop?**

    Grouping limits each hop to its local rules while retaining the original order and rule numbers for explanations. Worst-case work is still proportional to the number of applicable rules on that node.

56. **Why does the simulator make a deep copy?**

    Changing a nested port's VLAN or removing an item from a route list would also affect the baseline after a shallow copy. `model_copy(deep=True)` isolates these nested objects at a cost proportional to the copied topology.

57. **How does a VLAN fault avoid accidentally joining another network?**

    The simulator collects all assigned VLAN IDs and selects an unused value in the supported range. If all are occupied the request fails explicitly. Picking a fixed number could connect the port to an existing segment.

58. **How does the missing-route scenario identify a route with a duplicate prefix?**

    The target combines the device ID with a zero-based list index. In the supplied campus, `edge:0` selects the primary server route. Reordering routes changes the index, so always interpret it against the specific baseline snapshot.

59. **Why show both a text diff and a behavioral comparison?**

    A unified diff identifies configuration edits. Comparing the check results shows their consequences. A coordinate change produces a textual change, while removing a preferred route can change the path without breaking the service.

60. **How does comparison avoid mistaking a changed requirement for a recovery?**

    A stable check needs the same ID, source, destination, service and expected action. If an author changes a failed permit to a deny under the same ID, comparison treats the old requirement as removed and the replacement as added.

## Testing and measurement

61. **What makes a regression different from an existing failure?**

    A regression requires a stable check to pass before and fail after. A check failing in both snapshots remains an unresolved issue, even if the regressions array is empty. Inspect the full after-state before approving a change.

62. **What assertion catches a missed reroute between parallel links?**

    Fail `Primary` and confirm that a still-passing exam check now includes `Backup` in its link trace and appears under rerouted checks. The list of device IDs can remain identical, so comparing only that list would miss the change.

63. **How would you build a forwarding test independent of the campus topology?**

    Put two hosts on the same /24 with matching VLANs, a direct link and a service on the destination. Handwrite the expected request and reply. Change only one VLAN and require resolution to fail while the physical graph remains connected.

64. **How do the graph tests use NetworkX as a reference?**

    They iterate through the 1,253 simple undirected graphs in the graph atlas, assign deterministic weights and preserve neighbor order. Assertions compare component sets, cut elements and, for nonempty graphs, single-source traversals and weighted distances.

65. **What important cases are outside that atlas comparison?**

    Simple graphs exclude parallel cables, and the atlas stops at seven vertices. Separate tests cover parallel links, a 3,000-vertex chain and outage filtering. NetworkX equivalence also leaves IP forwarding correctness untested.

66. **How would you validate a result in Packet Tracer without making circular assumptions?**

    Construct the same synthetic subnets, gateways and static routes manually. Predict the path on paper, then inspect routes and observe the modeled traffic before and after shutting a router link. Compare the selected path and delivery separately. A ping alone cannot establish HTTPS availability.

67. **Why measure memory and time in different passes?**

    Allocation tracing changes execution cost. The graph benchmark times repeated calls without tracing, then uses a separate `tracemalloc` pass to measure peak new Python allocations. That peak excludes prebuilt graph storage and does not represent total process memory.

68. **Why use a median and a warm-up in the benchmark?**

    An initial comparison materializes both outputs before timing. The median of seven subsequent calls reduces the effect of an occasional scheduling delay. It does not establish a latency percentile under concurrent requests.

69. **What conclusion can you defend from the recorded 5,000-device graph measurement?**

    On the recorded machine the graph implementations agreed across all measured operations, and RouteProof's DFS took longer than the reference at that size. The generator feeds adjacency lists directly. This size exceeds the API's 4,096-device limit, so it cannot establish API capacity.

70. **How should validation accuracy be reported for this project?**

    Count the correctly predicted outcomes against independently specified cases, identify the denominator and break errors down by type. Calling a prohibited flow safe when the only obstacle is a dead link deserves separate attention. Agreement with a finite suite cannot establish accuracy on unseen production networks.

## SQL, transactions and history

71. **How would you draw the database relationships?**

    A project owns snapshots. Each snapshot can have one parent and many children within the same project. One snapshot can produce many simulations. A report uses its simulation's ID as both a foreign key and its primary key.

72. **How does the database stop one project from adopting another project's snapshot?**

    The parent constraint pairs `project_id` and `parent_id` and references the unique pair `project_id` and `id`. An existing snapshot ID alone cannot satisfy that reference when the project differs.

73. **Why store whole topologies in JSON inside a relational database?**

    The engine consumes complete versioned documents, while project relationships and history queries benefit from relational keys. JSON keeps reconstruction simple but duplicates unchanged content. Frequent questions about individual interfaces across versions might justify normalized projections.

74. **Is the history truly immutable?**

    The API appends new snapshots and provides read operations for previous ones. A database account with write privileges could still alter rows directly. Stronger guarantees would require restricted database privileges or another enforcement mechanism.

75. **What does SQLAlchemy `flush()` accomplish before `commit()`?**

    A flush sends pending changes to the database within the current transaction and makes generated IDs available. A new simulation can supply its ID to a report before either record is committed. Both writes can still roll back.

76. **Does a primary key on `reports.simulation_id` guarantee every run has a report?**

    It enforces at most one report per simulation. The application transaction creates both rows together. The API tests inject a report insert failure and check that the database retains neither row.

77. **Why can an old snapshot analysis differ from a saved report after an upgrade?**

    Reading a snapshot evaluates its topology with the current engine. Reading a simulation retrieves its stored comparison. Recording the engine version alongside future reports would make differences easier to attribute.

78. **What does the latest snapshot mean when there are branches?**

    The project listing selects the highest snapshot ID for that project. Two children of the same parent can coexist. The higher ID does not prove approval or deployment, and ID allocation order may differ from commit order under concurrency.

79. **What risk does the SQLite fallback introduce?**

    SQLite can differ from PostgreSQL in constraint defaults, timestamp representation and concurrency. The engine enables foreign keys on SQLite connections, and API tests can run against isolated PostgreSQL schemas through `TEST_DATABASE_URL`.

80. **What is Alembic testing beyond ordinary CRUD operations?**

    The migration test upgrades a fresh isolated database, compares its schema with ORM metadata, downgrades and upgrades again. This detects missing schema changes. A separate populated-data test would be needed to demonstrate preservation across a future data migration.

## API and browser integration

81. **Why use GET for rollback preview and POST for a simulation?**

    A preview reads two existing versions and returns the target and comparison without appending history. A simulation creates a stored resource and returns HTTP 201. Retrying the POST can create another run.

82. **What would you add for safe retries of a simulation after a timeout?**

    Introduce a client-generated idempotency key with a uniqueness constraint scoped to the snapshot. Persist the key with the request and result in the same transaction. Return the stored run for identical retries and reject reuse with different inputs.

83. **How does the API distinguish invalid input, conflicts and missing data?**

    A nonexistent positive snapshot ID yields 404. A snapshot in another project during comparison yields 409. An unsupported failure target or invalid field yields 422. These distinctions let the UI suggest a relevant correction.

84. **Why paginate history summaries instead of returning every topology?**

    Most history lists need only IDs, names, timestamps or fault metadata. Fetching one detail document on selection reduces transfer size. The client can collect summary pages in batches of up to 100.

85. **What is a weakness of offset pagination in this history view?**

    A new run inserted before page two can shift the boundaries and repeat an item. A future API could request records with IDs below the last seen ID, preserving descending order with a cursor.

86. **How does OpenAPI help prevent frontend and backend drift?**

    FastAPI builds a schema from typed endpoints and Pydantic models. Tests can check the documented response codes and payload definitions at `/openapi.json`. Generating TypeScript definitions from it would reduce manual synchronization of `web/src/model.ts`.

87. **How does the React view keep Cytoscape objects from leaking across topology changes?**

    A layout effect creates the graph and observes canvas resizing. Its cleanup disconnects the observer, destroys the old graph and clears the instance reference. A second effect updates highlighted edges when the selected trace changes.

88. **How can a single undirected cable display two different traversal directions?**

    The UI looks up the exact cable ID and compares its stored source with the corresponding node in the selected path. It places the arrow toward the next hop. Switching to a reply uses the reply's own node and cable lists.

89. **What makes the diagram usable without precise pointer control?**

    Devices are focusable HTML buttons with accessible names over the graph canvas. Their positions track graph pan and zoom. Textual path labels provide another way to follow the selected route, and the layout can rotate on narrow screens.

90. **Why can the frontend use relative `/api` URLs both locally and in the built image?**

    During development Vite proxies the path to the local FastAPI application. In the built application FastAPI registers the API endpoints and serves compiled static files from the same origin. The client can therefore use one request helper.

## Operations and troubleshooting

91. **Why build the Docker image in two stages?**

    A Node stage installs frontend dependencies and produces the browser bundle. The Python runtime only needs that bundle, the backend and its dependencies, migrations and sample data. This keeps the Node build tools out of the runtime image.

92. **Why is the database host named `db` in Compose?**

    Compose gives services names on their shared network. From the application container, `localhost` refers to that container itself. The PostgreSQL server is reachable at the database service name on its container port.

93. **What is the difference between PostgreSQL readiness and RouteProof readiness?**

    `pg_isready` indicates whether PostgreSQL accepts connections. RouteProof's health endpoint queries the projects table, which requires an accessible migrated database. Neither check validates the simulated campus.

94. **Why execute migrations before Uvicorn starts?**

    Application startup may seed the baseline and requires the current schema. The container runs Alembic first and starts Uvicorn only on success. A deployment with multiple replicas would benefit from a single migration job coordinated before rollout.

95. **Why does the container bind all interfaces while Compose publishes only on loopback?**

    The server needs to accept connections on the container network interface. The host mapping limits the published service to `127.0.0.1`. The application is designed for a local lab and lacks the identity and authorization controls needed for a shared public service.

96. **Why might a new build still display an older campus example?**

    PostgreSQL's named volume persists between container rebuilds, and the startup seed runs only on an empty project store. Import the updated example as a new project or version to compare it while preserving existing work.

97. **How would you isolate a 503 during simulation?**

    Check the health endpoint, application logs and database logs. If health succeeds but the simulation fails, inspect the migrations and write permissions for simulations and reports. Avoid exposing connection parameters in client errors.

98. **What would you expect from a useful GitHub Actions check on a route-selection change?**

    Run the focused prefix lookup tests, independent forwarding fixtures and campus regressions. Include migration and API checks against an isolated database, then build the browser bundle and exercise a visible simulation. A passing type check alone would miss an inverted metric preference.

99. **Why can the shared-switch forwarding benchmark grow faster than the number of checks?**

    Each successful exchange can scan many ports on the same switch, and the number of checks grows with the port count. Together these factors can produce quadratic work. One optimization would pre-index per-VLAN reachability within an immutable snapshot and retain enough predecessor information to reconstruct traces.

100. **What live debugging task would best demonstrate your understanding of the project?**

     Compare losing the primary cable with isolating `core:primary` in a different VLAN. A cable failure withdraws the preferred route and permits the standby to take over. VLAN isolation leaves physical carrier up, so the preferred route can remain selected while neighbor resolution fails. Show the route step, cable IDs and resulting check statuses for both runs.
