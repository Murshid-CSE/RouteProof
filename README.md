# RouteProof

**A network change can pass every check and still break failover.** On the simulated Meridian Campus, a missing backup route leaves all seven checks green. Cut the primary cable and only three pass. Requests reach the servers, but Core R2 has no route back to the labs.

[**Try the live lab**](https://routeproof.murshidbinsiraj.workers.dev/) · [Architecture](docs/ARCHITECTURE.md) · [Test evidence](docs/EVIDENCE.md) · [Run locally](#run-locally)

The React interface calls FastAPI. The offline CLI runs the same Python engine directly. Both paths test two configurations under identical failures and trace each request and reply separately.

## Reproduce the failure

In **Change gate**, compare **Meridian Campus** with **Backup route removed**. Run the gate and inspect the primary cable outage. No sign-in required.

| Scenario | Original | Proposed | After restoring the route |
| --- | ---: | ---: | ---: |
| Both links up | 7/7 | 7/7 | 7/7 |
| Primary cable down | 7/7 | **3/7** | **7/7** |

Run the same comparison from the repository root in a Python 3.11 virtual environment.

```sh
python -m pip install -r requirements.lock
python -m routeproof.gate examples/campus.json examples/backup-route-removed.json --max-faults 2 --output gate-report.json --summary
```

**Expected result** — `BLOCK` (exit 1). Across 160 scenarios, the change introduces 36 check failures in 11 scenarios. Restoring the return route fixes those regressions. The repaired configuration still earns `WARNING` because other failures were already possible in the original network.

**Trade-off** — Modeling forwarding decisions makes the comparison repeatable and shows exactly where a reply stops. The model omits packet timing and routing convergence. [Inspect the failure and repair](docs/CHANGE_GATE.md) · [Model limits](docs/NETWORK_EXTENSIONS.md)

## Explore the lab

[![RouteProof CI](https://github.com/Murshid-CSE/RouteProof/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Murshid-CSE/RouteProof/actions/workflows/ci.yml)
[![Network change validation](https://github.com/Murshid-CSE/RouteProof/actions/workflows/network-validation.yml/badge.svg?branch=main)](https://github.com/Murshid-CSE/RouteProof/actions/workflows/network-validation.yml)
[![Public demo health](https://github.com/Murshid-CSE/RouteProof/actions/workflows/live-monitor.yml/badge.svg?branch=main)](https://github.com/Murshid-CSE/RouteProof/actions/workflows/live-monitor.yml)

[Direct Vercel link](https://routeproof-lake.vercel.app) · [Render backup](https://routeproof-murshid.onrender.com) · [Release audit](docs/FINAL_AUDIT.md)

- **Configuration review and GitOps** — inspect differential scenarios, export evidence, preview verified corrections, and run the same gate in CI.
- **Interactive lab** — edit devices, interfaces, links and ordered access rules, explore independent request/reply and prerequisite traces, run combined faults, and import a documented Cisco IOS subset.
- **Additional network models** — run the standalone IPv6, steady-state OSPF and service dependency examples.
- **[Live OSPF and BGP labs](labs/frr/README.md)** — compare predicted costs with four FRRouting routers, withdraw a link and inspect the return path. All three OSPF trials moved from cost 5 to 11 and back. The [BGP trace](labs/frr/evidence/bgp.json) shows how local preference changed the chosen AS path.

[Change gate and CI instructions](docs/CHANGE_GATE.md) · [Networking extensions and limits](docs/NETWORK_EXTENSIONS.md) · [Version 2.0 verification](docs/V2_RELEASE.md)

![RouteProof 2.0 change gate evidence showing 7/7 normal checks, a 7/7 to 3/7 primary link-loss regression, and a verified correction](docs/images/v2-gate.png)

[Dark mobile dashboard preview](docs/images/v2-mobile.png)

[Run locally](#run-locally) · [Five-minute demo](docs/DEMO.md) · [Architecture](docs/ARCHITECTURE.md) · [API](docs/API.md) · [Test evidence](docs/EVIDENCE.md) · [Documentation index](docs/README.md)

![RouteProof showing the Meridian Campus topology, an active path from Lab A to the exam portal and seven passing checks](docs/images/topology.png)

## Run locally

From the directory containing compose.yaml, start Docker Desktop in Linux container mode and run the following in PowerShell or Ubuntu under WSL2.

```sh
docker compose up --build -d --wait
```

Open [RouteProof](http://127.0.0.1:8000). The app creates the PostgreSQL schema and loads Meridian Campus automatically on an empty database. The first build downloads images and dependencies. Stop with `docker compose down`. The named volume keeps your projects and reports.

**Without Docker**, install Python 3.11 and Node 24, then run `python demo.py` on Windows or `python3 demo.py` in Ubuntu. This path uses its own local SQLite database and the same port. [Setup, configuration, backups and troubleshooting](docs/OPERATIONS.md) covers both options.

## Try the same path under three failures

Start at **Meridian Campus → Baseline**. Click a policy check to see its trace. Select **Simulate failure**, choose the type and target, then **Run simulation**. Use **Back to snapshot** between runs.

| Fault | Outcome on the supplied baseline | Explanation |
|---|---|---|
| Link failure · Primary | 7/7 pass, 5 reroute | Loss of carrier withdraws preferred static routes. Both directions use Backup. |
| VLAN isolation · Core R2 · primary | 2/7 pass, 5 regress | Carrier remains up. The preferred route still wins, but the router cannot reach its neighbor on that VLAN. Physical analysis still shows one component. |
| DNS service unavailable · DNS server | 5/7 pass, 2 regress | Requests reach the server. The logical resolver service is absent. DNS has its own required checks. |

Open **Reports** to reopen simulations. Select **Save as snapshot** to build a combined scenario. **Versions** supports JSON import, export, comparison and rollback previews. Saving a preview appends a revision. To test an accidental exposure, save a new snapshot with its rules array cleared. Both lab-to-records isolation checks should fail.

Select **Rehearse faults** to rank all 64 individual campus faults by failed requirements. Export the matrix as JSON or open a scenario to save its full trace. The matrix preview leaves simulation history intact.

[View the DNS impact report](docs/images/impact.png) · [Fault rehearsal](docs/images/rehearsal.png) · [Mobile layout](docs/images/mobile.png) · [Rehearsal table](docs/REHEARSAL.md)

## How it works

```mermaid
flowchart LR
    UI[React + Cytoscape.js] --> API[FastAPI]
    API --> DB[(PostgreSQL)]
    API --> Model[Pydantic topology]
    CLI[Offline CLI] --> Model
    Model --> Graph[Physical connectivity]
    Model --> IP[Forward and return traces]
    Graph --> Report[Impact report]
    IP --> Report
    Report --> API
```

The physical graph reports BFS, DFS, weighted shortest paths, components, bridges and articulation devices. The forwarding engine independently checks active interfaces, longest prefix and metric, exact next-hop attachment, VLAN membership, ordered rules, service availability and the return route. Each trace preserves device IDs and cable IDs. A prohibited request passes its isolation check only when an explicit rule denies it. An unrelated outage leaves the isolation requirement unverified.

Use the supplied [campus JSON](examples/campus.json) or [minimal routed example](tests/fixtures/routed.json). [JSON Schema](examples/topology.schema.json) describes the input shape. Pydantic also checks references and relationships. The local [interactive API](http://127.0.0.1:8000/docs) and [saved OpenAPI document](docs/openapi.json) describe the HTTP contract.

### CLI and verification

With the [development environment](docs/OPERATIONS.md) active, run the following from the project root.

```sh
python -m routeproof examples/campus.json --fail vlan core:primary
python -m routeproof.audit examples/campus.json rehearsal.md
python -m routeproof.gate examples/campus.json examples/backup-route-removed.json --max-faults 2 --summary
python -m pytest -q
python -m benchmarks.measure
python -m benchmarks.validation
```

The sweep creates a new output file. Benchmarks replace their measured Markdown tables. For a two-file comparison use `python -m routeproof before.json --compare after.json`. The CLI runs without HTTP or a database.

See the [release audit](docs/RELEASE_AUDIT.md) for verification results, publication decisions and remaining limits. [Test and benchmark commands](docs/EVIDENCE.md) are reproducible locally.

| Measurement | Recorded scope |
|---|---|
| [Graph reference](benchmarks/results.md) | 20/20 paired benchmark outputs matched NetworkX. The test suite separately checks the 1,253-graph atlas. |
| [Forwarding benchmark](benchmarks/validation.md) | 1,002 devices, 1,000 checks. All 1,000 constructed labels matched. Includes parsing, graph analysis and validation. |
| [Change gate benchmark](benchmarks/gate-results.md) | Single-fault and paired physical-fault comparisons, with measured elapsed time and peak Python allocations. |

The benchmark distribution is synthetic. Timings exclude HTTP, storage and rendering. No inference about real campus performance or accuracy follows from those results.

## Scope and reading order

RouteProof is a teaching and validation model for synthetic or explicitly authorized lab data. IPv4 and IPv6 static routing, access VLANs, logical services, scoped access rules and a simplified single-area link-state model are supported. The model excludes trunks, NAT, packet timing, protocol exchanges and convergence transients, and captures only a documented subset of device configuration syntax. The diagram explains modeled decisions. The live demo performs stateless previews. Local operation supports persistent history and editable lab projects. Independent lab exercises and their evidence are documented separately.

| Goal | Start here |
|---|---|
| Explain prior art and project contributions | [Research and alternatives](docs/RESEARCH.md) |
| Understand requirements, JSON and modeling limits | [Software requirements specification](docs/SPEC.md) |
| Follow a request from the browser to storage | [Architecture diagrams](docs/ARCHITECTURE.md) and [API examples and database schema](docs/API.md) |
| Rebuild selected cases in a simulator | [Packet Tracer exercises](docs/PACKET_TRACER.md) |
| Browse the full documentation | [Guides, walkthroughs and study material](docs/README.md) |
| Run or troubleshoot the lab | [Local deployment guide](docs/OPERATIONS.md) |
