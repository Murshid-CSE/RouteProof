# RouteProof placement portfolio kit

[Live public demo](https://routeproof-lake.vercel.app) · [Source repository](https://github.com/Murshid-CSE/RouteProof) · [CI evidence](https://github.com/Murshid-CSE/RouteProof/actions)

## Résumé project entry

**RouteProof — Network Change Impact Prediction and Validation Platform**

Python, FastAPI, PostgreSQL, SQLAlchemy, React, TypeScript, Cytoscape.js, NetworkX, Docker, Pytest, GitHub Actions, Vercel

Choose two or three bullets that fit the target role and that you can defend using the source and evidence.

- Developed a network change validation platform that evaluates bidirectional IPv4/IPv6 forwarding, VLAN segmentation, ordered ACLs and service prerequisites across proposed network configurations.
- Implemented a differential resilience gate that evaluates 160 matched campus scenarios, detects hidden return-path failures, and retests configuration corrections through a reproducible CLI and GitHub Actions workflow.
- Built an interactive React/Cytoscape dashboard with packet-path playback, visual topology editing, Cisco-style configuration import, impact reports and rollback previews backed by FastAPI and PostgreSQL.
- Cross-validated physical graph algorithms with NetworkX and matched 1,000/1,000 constructed forwarding labels on a 1,002-device synthetic benchmark. Verified 5/5 selected static-routing outcomes with actual Linux ICMP exchanges.

Use the first two bullets for networking and security roles. For backend or software engineering roles, combine the second and third with the test and benchmark evidence. Use the [technical evidence](EVIDENCE.md), [final audit](FINAL_AUDIT.md) and [independent lab](V2_RELEASE.md#independent-linux-network-lab) to explain every metric. Claim only work that you personally understand and can reproduce. If asked about tools or AI assistance, describe your actual role transparently.

## 45-second introduction

> RouteProof helps evaluate a proposed network change before applying it in a lab. It uses a structured topology and checks actual modeled packet forwarding, including longest-prefix matching, VLANs, ACLs, the return path and declared service dependencies. In our fictional campus, removing one backup route leaves all seven checks healthy normally but breaks four checks when the primary cable fails. The change gate tests that proposal under 160 matched scenarios, explains why replies fail, and retests a corrective configuration. The same Python engine is accessible through an interactive dashboard, REST API and GitHub Actions workflow. I can demonstrate and explain the exact failing route.

## Two-minute live demonstration

1. Open the public link, click **Reset demo** and point out the seven baseline requirements and fictional topology.
2. Open **Change gate**, select **Selected dual failures**, and click **Validate change**. Show 7/7 normal checks before and after, 160 shared scenarios and the BLOCK decision.
3. Inspect the Primary link row. Point out 7/7 versus 3/7 with one physical component. Open the proposed trace. Play the request, then switch to the reply. Explain the missing Core return route.
4. Return to the gate and click **Retest correction**. Show that new regressions disappear and why the result is WARNING due to existing single points of failure.
5. Open the GitHub Actions page and explain that the configuration gate uses the same engine and produces a JSON evidence artifact.

For a longer technical presentation, follow the [five-minute demo](DEMO.md). If the host is unavailable, run `docker compose up --build -d --wait` on your laptop and open `http://127.0.0.1:8000`.

## Company-oriented discussion

| Role focus | Demonstrate | Be ready to explain |
|---|---|---|
| Networking and telecom | Primary/Backup failure, IPv6 and OSPF fixture | LPM, next-hop resolution, link-state costs, asymmetric routing, failure domains |
| Network security | ACL ordering and scoped rules, missing safeguard blocking | First match, default permit vs imported implicit deny, isolation evidence, model scope |
| Software and backend | API and database diagrams, CI gate, test fixtures | request validation, transactions, immutability, error responses, concurrency and resource budgets |
| Platform and reliability | Vercel public mode, PostgreSQL Compose lab, reproducible CLI | stateless vs persistent design, preflight decisions, fault combinations, monitoring and deployment limitations |
| Algorithms | Graph reference tests and forwarding benchmark | BFS, DFS, Dijkstra, bridges and articulation points, LPM, complexity and synthetic labels |

## Seven-session preparation plan

| Session | Practice | Completion evidence |
|---|---|---|
| 1 · Network fundamentals | Manually trace Lab A to the portal and back. Draw subnet and VLAN boundaries. | Explain the exact gateway and chosen routes without reading notes. |
| 2 · Graph algorithms | Read `graph.py` and `tests/test_graph.py`. Derive bridge and articulation behavior with parallel links. | Implement BFS and Dijkstra on a whiteboard and explain complexity. |
| 3 · Forwarding and ACLs | Exercise `tests/fixtures/routed.json`, interface failures, missing routes and DNS. | Predict request/reply paths and deny versus unverified outcomes. |
| 4 · Resilience | Compare campus configurations using CLI and UI. Explain 39 singles plus 120 pairs and normal operation. | Show the exact failed return route and retested correction without help. |
| 5 · Extensions | Run IPv6, OSPF, dependency and Cisco import examples. Modify one input in each. | Explain and demonstrate one valid and one rejected or failing case. |
| 6 · Backend and QA | Follow a request through API, Pydantic, engine and history. Run Pytest and a benchmark. | Write a new regression, explain 422/403/409 and discuss test limitations. |
| 7 · Mock interview | Complete the practical exam, then record the 45-second pitch and two-minute demo. | Aim for at least 80/100 in the practical exam and defend the top résumé claims. |

## Interview resources

- [100 fundamental interview questions](INTERVIEW.md)
- [35 version 2 interview questions and answers](INTERVIEW_V2.md)
- [120-minute practical examination](PRACTICAL.md)
- [Study guide and architecture](STUDY.md)
- [Network model and configuration semantics](NETWORK_EXTENSIONS.md)
- [Change gate decision policy](CHANGE_GATE.md)

## Claims to keep precise

RouteProof is a finite, synthetic lab model. The 1,000/1,000 result is agreement with constructed expected forwarding labels, and the 5/5 ICMP experiment concerns selected static-routing behavior. The OSPF extension models steady-state SPF without protocol exchanges or convergence timing. Cisco import is a supported subset. Packet Tracer exercises have predictions and worksheets; independent Packet Tracer observations still require a working installation. The hosted demo evaluates isolated previews while local Compose supports durable history.
