# RouteProof

**[Try the live RouteProof demo](https://routeproof-murshid.onrender.com)**

**Network Change Impact Prediction and Validation Platform**

[![RouteProof CI](https://github.com/Murshid-CSE/RouteProof/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Murshid-CSE/RouteProof/actions/workflows/ci.yml)

Can both labs reach the exam portal after a network change? Can faculty still access records while student traffic stays blocked? RouteProof evaluates those requirements on a fictional campus, shows where a request or reply stops, and saves the evidence for comparison.

[Run locally](#run-locally) · [Five-minute demo](docs/DEMO.md) · [Architecture](docs/ARCHITECTURE.md) · [API](docs/API.md) · [Test evidence](docs/EVIDENCE.md) · [Study guide](docs/STUDY.md)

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
python -m pytest -q
python -m benchmarks.measure
python -m benchmarks.validation
```

The sweep creates a new output file. Benchmarks replace their measured Markdown tables. For a two-file comparison use `python -m routeproof before.json --compare after.json`. The CLI runs without HTTP or a database.

See the [release audit](docs/RELEASE_AUDIT.md) for verification results, publication decisions and remaining limits. [Test and benchmark commands](docs/EVIDENCE.md) are reproducible locally.

| Measurement | Recorded scope |
|---|---|
| [Graph reference](benchmarks/results.md) | 20/20 paired benchmark outputs matched NetworkX. The test suite separately checks the 1,253-graph atlas. |
| [Forwarding benchmark](benchmarks/validation.md) | 1,002 devices, 1,000 checks. Median 733.75 ms including JSON parsing, graph analysis and validation. All 1,000 constructed labels matched. |

The benchmark distribution is synthetic. Timings exclude HTTP, storage and rendering. No inference about real campus performance or accuracy follows from those results.

## Scope and reading order

RouteProof is a local IPv4 teaching model for synthetic or explicitly authorized lab data. It sends no modeled traffic and deploys no configuration. It does not emulate dynamic routing, trunks, NAT, packet timing or full firewall and application semantics. The diagram explains modeled decisions. Independent exercises are provided for a second simulator.

| Goal | Start here |
|---|---|
| Explain prior art and project contributions | [Research and alternatives](docs/RESEARCH.md) |
| Understand requirements, JSON and modeling limits | [Software requirements specification](docs/SPEC.md) |
| Follow a request from the browser to storage | [Architecture diagrams](docs/ARCHITECTURE.md) and [API examples and database schema](docs/API.md) |
| Rebuild selected cases in a simulator | [Packet Tracer exercises](docs/PACKET_TRACER.md) |
| Prepare for an interview | [File-by-file study guide](docs/STUDY.md), [100 questions and answers](docs/INTERVIEW.md) and [practical examination](docs/PRACTICAL.md) |
| Present the project | [Five-minute script](docs/DEMO.md) and [evidence-based résumé bullets](docs/EVIDENCE.md#résumé-drafts) |
| Run or troubleshoot the lab | [Local deployment guide](docs/OPERATIONS.md) |
