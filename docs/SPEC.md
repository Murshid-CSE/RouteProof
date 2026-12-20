# RouteProof software requirements specification

## Version 2.0 scope supplement

The original specification below describes the supported 1.x baseline. Version 2.0 adds requirements for shared-fault differential analysis, transparent approval rules, verified correction previews, simultaneous faults, a topology editor, Cisco configuration import, IPv6, simplified steady-state OSPF and service prerequisites. The precise requirements, acceptance cases and limits for these features appear in [change gate semantics](CHANGE_GATE.md), [network model extensions](NETWORK_EXTENSIONS.md) and [version 2 engineering notes](V2_RELEASE.md). Existing snapshot and database contracts are preserved with optional input fields.

## 1. Purpose and actors

A student or authorized lab operator supplies a proposed configuration and wants to know which explicitly defined communications could fail or become exposed. A reviewer must be able to reproduce each decision, inspect the assumptions and rehearse a previous configuration. This is a local, single-operator teaching tool. The interface has no user accounts. The system boundary ends at the local database, browser and files.

A **snapshot** is an immutable project revision through the API. A **simulation** is a saved experiment on a copy. A **check** specifies intent. A **rule** changes forwarding. A **regression** is a previously passing unchanged intent that now fails. A **recovery** is its inverse. A **reroute** changes the cable sequence or port attachments in a still-passing check. The localized impact of a scenario is the set of changed check outcomes and paths, with each affected service identified by its check.

## 2. Required behavior and acceptance

| ID | Requirement | Observable acceptance and evidence |
|---|---|---|
| F01 | Seed a fictional campus once on empty storage. Let users create projects or import JSON. | Reload preserves records. The first baseline has 11 devices, 11 links and 7 passing checks. See API and browser tests. |
| F02 | Reject malformed input, ambiguous IDs and undefined attachments at the boundary. Allow diagnosable forwarding faults. | Invalid interface or repeated IP returns a validation error. A syntactically valid unreachable gateway yields a failed check. |
| F03 | Build an undirected active multigraph. Compute traversal order, minimum cost, islands, bridges and articulation devices. | Parallel cables are distinguished. Removing either alone preserves transit connectivity. Graph tests compare NetworkX outputs. |
| F04 | Resolve IPv4 forwarding independently of physical distances. | A /32 overrides a /24 regardless of metric. A VLAN error can fail with one physical component. See routing and forwarding tests. |
| F05 | Enforce ordered rules and evaluate both permitted and prohibited traffic. | Explicit isolation requires a deny verdict. Permitted requests require a service and a working reply. Removing the campus rule exposes two records paths. |
| F06 | Support router, switch, cable, static route, VLAN, subnet and DNS faults. | Every kind has eligible targets in the demo. Invalid targets return 422. The base JSON remains intact. |
| F07 | Record a simulation and report together. | Failure while inserting a report leaves no partial simulation. A reload retrieves the original result. |
| F08 | Save child snapshots, compare two versions, preview and explicitly save a restoration. | Same-project history can branch. A preview performs no write. Reusing a changed check ID counts as removal and addition. |
| F09 | Provide interactive topology, device inspection, trace direction, graph analysis, report history, import and export. | The diagram reflects the selected path and failed devices. Mobile and desktop can run a fault. See browser suite and README screenshots. |
| F10 | Expose documented JSON HTTP endpoints, bounded pagination, logging and health. | See [API contract](API.md), integration tests and generated /openapi.json. |
| F11 | Offer an offline CLI, ranked single-fault matrix and reproducible performance experiments. | A campus run produces 64 independent scenarios. Each performance script writes measured Markdown and checks expected output. |
| F12 | Keep lab models offline. | The analyzer takes typed objects and never invokes network clients. Dependency downloads, local HTTP, optional documentation assets and SQL connections are separate from analysis. |

## 3. Input contract

Use UTF-8 JSON. See [minimal routed fixture](../tests/fixtures/routed.json), [campus](../examples/campus.json) and [Pydantic definitions](../routeproof/models.py). Unknown properties are rejected. The public API returns normalized defaults. IDs use 1–48 letters from the ASCII alphabet, digits, underscore, hyphen or internal dots. Names are case-sensitive. Each device, link and check ID must be unique in its collection.

| Object | Required fields | Defaults and invariants |
|---|---|---|
| Topology | devices, links, checks | rules defaults to empty. 1–4,096 devices, at most 8,192 links, 1,024 checks and 4,096 rules. |
| Device | id, label, kind, interfaces | kind is router, switch or endpoint. up defaults true. Optional numeric x and y are display coordinates. If any are missing the map uses a grid. Static routes and services default empty. |
| Interface | name | IPv4 ip with CIDR mask on routers and endpoints. No IP on switch ports. vlan defaults 1 and ranges from 1 to 4,094. up defaults true. Interface names unique per device, IPs unique across the topology. 1–2,048 ports per device, exactly one on each endpoint. |
| Link | id, a, b | Each end is device:port. A port belongs to at most one link. Different ports can make parallel links. Self-links are invalid. up defaults true and cost defaults 1, a positive integer up to 65,535. |
| Route | prefix, port, via | Aligned network prefix, egress port name and IPv4 next-hop address. metric defaults 1, ranges from 1 to 65,535. Maximum 4,096 per device. Switches cannot route. |
| Rule | at, action | at identifies a router or endpoint. Optional source and destination CIDRs default to 0.0.0.0/0. Optional service defaults to all. First matching permit or deny wins at each transmitting L3 node. Default permit. |
| Check | id, label, source, destination, service, expect | Different endpoint IDs. Service names are logical identifiers such as dns and https. Only endpoints can offer services. expect is permit or deny. |

The IPv4 parser accepts dotted masks it can normalize as well as prefix lengths. Always specify an explicit mask. Broken next hops, overlapping subnets, mismatched VLANs and missing services are representable. There is no complete unicast address allocation checker. Use ordinary unicast addresses without reserved network or broadcast values.

## 4. Decision semantics

1. Use only up devices, live links and enabled ports for physical topology. Report isolated active devices. BFS, DFS and cost distances start at the first active device. Components and cut analysis cover the whole graph. VLAN and ACL state play no part in these physical metrics.
2. Build connected and static route entries. Withdraw an entry when its local interface has no live cable or directly connected peer. A failure beyond a switch may leave carrier up. No dynamic routing runs.
3. At each transmitting IP node apply ordered rules to the original direction's source IP, destination IP and logical service. Each reply uses swapped addresses and the same service. Delivery at the destination stops the trace before another egress rule.
4. Pick the longest matching prefix, then lowest metric, then input order. Connected entries have metric zero. For connected delivery resolve the destination address. For a static route resolve the given gateway. It must be on the selected interface's subnet, distinct from its own IP and owned by a modeled port.
5. Search active switch paths from the egress cable to that exact neighbor port on a single common VLAN. A router or endpoint ends the segment. Record the actual cable sequence. A missing neighbor, wrong VLAN, inactive path, endpoint used for transit or repeated IP node stops the trace. A failed lookup after route selection does not retry a backup.
6. A permit check passes only if delivery succeeds, the destination lists the service, and the separately routed reply is delivered. A deny check passes only on an explicit forward deny. Forward delivery violates isolation even when the service is down. Other failures leave isolation unverified and count as failed checks. No reverse trace is attempted after a denied, undelivered or unserved request.
7. Ready means all declared checks pass and at least one exists. Empty check sets are unchecked. DNS and HTTPS are independent checks. Losing DNS breaks name-based readiness via its own check. There is no implicit DNS dependency or HTTP transaction.
8. Compare stable check IDs with the same endpoints, service and expectation. Label edits alone preserve identity. New and removed requirements require review even with zero regressions. Configuration diffs compare normalized JSON. Array order is preserved because rule order and tie breaking matter.

## 5. Fault contract

Each simulation mutates a deep copy. For combined faults save one result and use it as the next parent. A single fault can have zero regressions.

| kind | target example | Operation |
|---|---|---|
| router | edge | Mark router down |
| switch | access | Mark switch down |
| link | Primary | Disable one cable |
| route | core:0 | Delete one zero-based static route by device and index |
| vlan | core:primary | Assign the highest unused VLAN to that port. Reject if none is free |
| subnet | lab-a:eth0 | Keep the address and set /32, or /0 when already /32 |
| dns | dns | Remove the dns service from that endpoint |

## 6. Quality, constraints and boundaries

- Reproducibility requires the same snapshot, order and implementation revision. Generated IDs and timestamps are storage metadata. Use committed constraints, lockfiles and the same benchmark settings for comparisons.
- Reliability requires an atomic write per project, snapshot or simulation. API errors explain invalid requests and missing records. A database failure returns a generic error. Logs record operation and ID without dumping snapshots. Storage is append-only through the UI. Disk usage grows over time.
- Usability requires keyboard-operable device buttons, explicit text and icons for outcomes, narrow-screen layouts, meaningful empty states and retry after load failure. The diagram is optimized for small lab models. Dense layouts require zooming. Accessibility has no formal certification.
- Measurements report elapsed time, Python allocation peaks and fixture agreement. There is no guaranteed latency or universal accuracy target. Validation runs synchronously. API writes are limited to 2 MiB of JSON and the rehearsal endpoint bounds model size and scenario count. The CLI sweep repeats analysis per fault.
- No VLAN trunks, MAC learning, broadcast timing, STP, ARP cache, routed subinterfaces, ECMP, recursive next hops, dynamic convergence, NAT, IPv6, packet loss, throughput, stateful firewalls, per-port TCP/UDP filtering, live DNS records or TLS transactions. Switching uses idealized BFS through cycles. Multiple switch paths represent possible reachability. Actual forwarding can differ.
- Diagnostics report the first decisive failure per attempted direction. A partial failed switch search does not prove which physical path a real packet took. All recommendations are manual lab checks. An unchanged verdict does not establish safety for unlisted traffic.
- No authentication, multi-tenant separation, shared editing conflict handling or internet deployment. Operate only with synthetic or explicitly authorized models. The repository contains no device adapters or real college configuration.
