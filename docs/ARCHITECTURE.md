# Architecture and design notes

## System boundary

```mermaid
flowchart LR
    U[Student or reviewer] --> B[React + TypeScript]
    B --> C[Cytoscape.js map]
    B -->|JSON requests| A[FastAPI]
    A -->|Static bundle| B
    A --> V[Pydantic models]
    J[JSON files] --> CLI[Offline CLI]
    CLI --> V
    V --> E[Evaluation and comparison]
    E --> G[Physical multigraph]
    E --> F[IPv4 and IPv6 forwarding and ACLs]
    F --> R[Longest prefix lookup]
    F --> O[OSPF-style SPF and service dependencies]
    A --> Gate[Change gate and correction trials]
    Gate --> E
    A --> Import[Cisco subset importer]
    Import --> V
    A --> S[SQLAlchemy session]
    S --> P[(PostgreSQL or local SQLite)]
    M[Alembic] --> P
    T[Pytest fixtures] --> E
    T --> N[NetworkX reference]
```

FastAPI handles validation, history and response shapes. The engine accepts an in-memory topology and returns plain values. It has no database, browser or router dependencies. Replay the same experiment with a CLI, test or HTTP request. A single process is easy to debug in VS Code. Synchronous simulations occupy a worker thread and use Python CPU time. A persistent job queue would be a reasonable extension for larger sweeps.

## One request

```mermaid
sequenceDiagram
    actor Student
    participant UI as Browser
    participant API as FastAPI
    participant DB as SQLAlchemy / DB
    participant Model as Analysis engine
    Student->>UI: Disable Primary
    UI->>API: POST /api/snapshots/{id}/simulate
    API->>DB: Read snapshot
    DB-->>API: Validated JSON input
    API->>Model: Deep copy and disable cable
    Model->>Model: Evaluate original and copy
    Model->>Model: Compare check identities and traces
    Model-->>API: Topology and report
    API->>DB: Insert simulation, flush ID, insert report
    alt Commit succeeds
        DB-->>API: Durable pair
        API-->>UI: 201 with traces and diff
        UI-->>Student: Highlight path and list affected services
    else Database failure
        DB-->>API: Transaction error
        API->>DB: Roll back on session close
        API-->>UI: 503
    end
```

A snapshot GET evaluates current code. A simulation GET replays stored evidence with the recorded engine version when available. A comparison or rollback preview reads two snapshots from the same project. Saving a preview creates a new child. A rehearsal GET evaluates multiple independent faults on one snapshot and returns only summary rows. Version 2 adds stateless draft evaluation, compound simulation, import, and an automated resilience gate which evaluates the same component identities in both snapshots. See the [relational schema and constraints](API.md).

```mermaid
flowchart TD
    Proposal[Accepted and proposed JSON] --> Validate[Pydantic validation]
    Validate --> Suite[Union of component fault identities]
    Suite --> A[Evaluate accepted state under each fault]
    Suite --> B[Evaluate proposed state under each fault]
    A --> Compare[Compare stable intent outcomes]
    B --> Compare
    Compare --> Decision[Deterministic PASS / WARNING / BLOCK]
    Compare --> Repair[Revert candidate changes individually]
    Repair --> Retest[Run shared scenarios again]
    Decision --> Report[Decision and evidence]
    Retest --> Report
```

The UI and the GitOps CLI use the same gate engine. The browser sends complete draft topologies, which allows the public demonstration to use a small temporary seeded database while previews remain isolated from other visitors. The scope of the analysis is controlled by interactive size limits and scenario budgets. CLI runs can use larger scenario budgets.

## Campus design

```mermaid
flowchart LR
    A[CSE Lab A] --- L[Lab switch]
    B[ECE Lab B] --- L
    F[Faculty] --- S[Staff switch]
    L ---|VLAN 10| R1[Edge R1]
    S ---|VLAN 20| R1
    R1 ---|Primary /30| R2[Core R2]
    R1 ---|Backup /30| R2
    R2 ---|VLAN 30| D[Server switch]
    D --- X[Exam portal]
    D --- N[DNS server]
    D --- H[Records]
```

| Segment | Subnet | Addresses |
|---|---|---|
| Labs | 10.42.10.0/24 | .11 and .12 use Edge .1 |
| Faculty | 10.42.20.0/24 | .11 uses Edge .1 |
| Services | 10.42.30.0/24 | .11 HTTPS portal, .12 DNS, .13 HTTPS records use Core .1 |
| Primary | 10.42.90.0/30 | Edge .1, Core .2. Static metric 5 |
| Backup | 10.42.91.0/30 | Edge .1, Core .2. Static metric 50 |

Only transit cables are redundant. Either router remains a single point of failure. A switch is local to its segment. A lab request for records matches the Edge deny rule. Faculty uses a different source network and may reach records.

## Walk a decision

```mermaid
flowchart TD
    Start[Request or reply] --> Loop{Repeated node or down?}
    Loop -->|Yes| Stop[Explain failure]
    Loop -->|No| ACL{First matching rule denies?}
    ACL -->|Yes| Deny[Record explicit deny]
    ACL -->|No| LPM{Matching active route?}
    LPM -->|No| Stop
    LPM -->|Yes| L2{On-link neighbor reachable on VLAN?}
    L2 -->|No| Stop
    L2 -->|Yes| Dest{Destination reached?}
    Dest -->|No| Loop
    Dest -->|Yes| Done[Evaluate intent and service]
```

For Lab A to the portal, the PC's /24 does not cover 10.42.30.11. Its default gateway is 10.42.10.1. The lab switch carries VLAN 10 to Edge. Edge selects 10.42.30.0/24 through 10.42.90.2. Core has the destination directly connected on VLAN 30. The portal has https and uses 10.42.30.1 to reply. Core independently selects its route toward the lab subnet. Deleting Core's first route changes only the return direction. Setting the primary VLAN incorrectly instead leaves the preferred route present but breaks next-hop resolution.

## Why these choices

- **JSON snapshots with relational history.** Change reviews use a complete document. Foreign keys enforce project and simulation ownership. Redundant JSON increases storage but preserves exact scenario inputs. A migration must address stored JSON if the contract changes.
- **One truth for forwarding.** The UI draws the engine's node and cable arrays. Recomputing the path in Cytoscape would silently substitute a graph path and might show the wrong parallel cable.
- **Reference library as oracle.** Students can implement the algorithms, then compare normalized outputs with NetworkX. The production forwarding code uses the standard ipaddress library and explicit lookup semantics.
- **Stable intent identity.** A renamed label is cosmetic. Changing an endpoint or expectation changes the question. A disappeared requirement is visible in the report even if the new configuration passes every remaining check.
- **Two local runtimes.** Compose uses PostgreSQL for the full workflow. SQLite eases debugging. Integration tests exercise both. The image uses a separate Node build stage and a non-root application user.
