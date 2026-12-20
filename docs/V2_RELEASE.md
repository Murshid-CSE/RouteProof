# RouteProof 2.0 engineering notes

## Changes

RouteProof 2.0 adds differential fault analysis, a deterministic change gate, correction trials, CI configuration validation, packet trace playback, topology drafting, Cisco IOS subset import, IPv6, a single-area link-state model, client-side service prerequisites and browser-based PDF export. A local or hosted visitor can run a proposal without editing existing records.

| Module | Responsibility |
|---|---|
| `routeproof/resilience.py` | Shared component identities, bounded fault combinations, intent comparison, change decisions and correction verification. |
| `routeproof/gate.py` | Offline interface and CI exit codes. |
| `routeproof/ospf.py` | Active adjacency derivation and deterministic first-hop SPF. |
| `routeproof/routing.py` | Family-aware longest-prefix and source-protocol preference. |
| `routeproof/importer.py` | Strict Cisco-style configuration subset with explicit interface mapping and scoped access rules. |
| `routeproof/forwarding.py` | Request, reply, ACL scope, VLAN, logical service and dependency evaluation. |
| `routeproof/api.py` | Typed stateless preview routes, bundled lab examples, interactive limits and existing history APIs. |
| `web/src/Gate.tsx` | Change decision, paired scenario evidence and correction previews. |
| `web/src/Workbench.tsx` | Draft editing and import. |
| `web/src/Network.tsx` | Cytoscape topology and traced request/reply visualization. |
| `.github/workflows/network-validation.yml` | Configuration validation in GitHub Actions. |
| `labs/kernel_validation.py` | Independent synthetic packet delivery check using Docker-contained Linux networking. |

## Observed hidden redundancy failure

The baseline and proposal in `examples/campus.json` and `examples/backup-route-removed.json` both pass seven checks in normal operation. The candidate's Core R2 has no backup route to the lab subnet. The shared primary-link outage makes both lab DNS and exam checks fail on the candidate, and the baseline delivers all seven requirements. The physical component count remains one on both sides. The engine returns BLOCK. With dual physical faults enabled it evaluates 160 cases and finds 36 new failure occurrences across 11 cases. Restoring the missing route clears them all. The corrected topology still receives WARNING because the campus has pre-existing fault exposure.

## Independent Linux network lab

Run from the repository root with Docker Desktop in Linux container mode and the `postgres:17-alpine` image available.

```sh
python -m labs.kernel_validation
```

This script builds a four-node, two-transit-path lab using dedicated Docker bridges, IP masquerading disabled, no published ports and no daemon gateway routes in the containers. The addresses belong to the script's synthetic private subnets. It creates disposable lab containers and removes the named resources on exit. The two routers forward real ICMP packets inside this lab. It withdraws the primary static routes and disables both primary interfaces explicitly, aligning the experiment with the model's direct-carrier withdrawal assumption. A separate default route exists only on each end host through its corresponding lab router.

The observed Windows Docker Desktop run produced the following table.

| Scenario | RouteProof prediction | Linux ICMP result |
|---|---|---|
| Baseline | Delivered | Delivered |
| Missing backup return route | Delivered | Delivered |
| Primary outage | Delivered | Delivered |
| Primary outage plus missing return route | Failed | Failed |
| Restored backup return route | Delivered | Delivered |

All five modeled delivery outcomes matched the observed ICMP results. This checks selected IPv4 static-forwarding and return-path behavior. The test does not establish real device protocol accuracy, DNS behavior, or packet timing. An earlier trial used Docker internal bridge isolation and failed even in the baseline. The dedicated bridges without masquerading and explicit default-route removal enabled the intended packet-forwarding lab.

The installed Cisco Packet Tracer 7.3 process exited on launch during this release. The [Packet Tracer exercises](PACKET_TRACER.md) remain reproducible worksheets with predicted outputs. Independent Packet Tracer observations are still pending. The Linux lab records a separate packet-level comparison.

## Verification and limits

| Release check | Observed local result |
|---|---|
| Python test suite | 68 passed |
| PostgreSQL 17 migration and API rerun | 14 passed |
| Chromium local workspace | 11 passed, public-only test skipped |
| Chromium public mode | 6 passed across the public suite and a separate drag/edit test |
| TypeScript and Vite | Production build passed on Windows and Linux Docker |
| Ruff | All checks passed |
| Docker Compose | App and database healthy, HTTP root 200, API health OK |
| Independent kernel lab | 5/5 packet outcomes matched |
| Graph reference benchmarks | 20/20 paired outputs matched NetworkX |
| Forwarding benchmark | 1,000/1,000 constructed expectations matched |

PostgreSQL repeats API tests already included in the Python count. Chromium used an isolated SQLite lab. The local browser tests verify a PDF binary generated through Chromium print rendering, while ordinary visitors use the browser's Save as PDF action.

- [Automated tests and measured forwarding workload](EVIDENCE.md) and [change gate benchmark](../benchmarks/gate-results.md) document reproducible results.
- [Network extension tests](../tests/test_network_extensions.py) include independently constructed NetworkX SPF cost comparisons and IPv6 rerouting.
- [Resilience tests](../tests/test_resilience.py) cover shared fault identity, compound faults, CLI decisions and repair verification.
- [API tests](../tests/test_api.py) exercise stateless previews, public-demo write protection, configuration import and stored history.
- [Change gate scope](CHANGE_GATE.md) and [network extension scope](NETWORK_EXTENSIONS.md) document modeling assumptions. The gate assesses the declared requirements under a finite set of failures. Corrections are limited to independent structural reversions.
- The hosted version is a local-data-style synthetic sandbox, with public write endpoints disabled. Local Compose retains the original persistent PostgreSQL project and snapshot history.

## Interview exercises

1. Explain why LPM runs before static or learned-route preference. Show the exact request and reply routes after loss of the primary cable.
2. Give an example where graph connectivity and the gate verdict differ. Use an interface VLAN error and missing return route as two different failure mechanisms.
3. Trace a gate fault identity with the same cable ID attached to different ports across revisions. Explain why attachment identity is essential to a fair comparison.
4. Show the bound on a two-fault sweep and derive the number of unordered pairs from the component inventory. Distinguish exhaustive comparison within the modeled pair set from full network verification.
5. Explain the difference between a tested correction and an arbitrary suggestion. Create a two-edit proposal that needs a coordinated repair and determine whether the independent reversion search can clear all regressions.
6. Modify the OSPF diamond's northern cost and predict the chosen path. Then compare with a direct static route and explain precedence.
7. Remove the IPv6 endpoint default route and use longest-prefix matching to diagnose the trace.
8. Import a known IOS interface and scoped ACL into the lab. Demonstrate how an unrecognized configuration command produces an input error.
9. Add a DNS prerequisite to a portal service and explain why a resolver failure changes the logical application check even when the HTTPS request and reply travel successfully.
10. Run `python -m routeproof.gate examples/campus.json examples/backup-route-removed.json --max-faults 2 --summary` and explain how its exit code integrates with a required GitHub check.

For practice questions about the pre-existing graph, API, persistence and deployment architecture, use the [study guide](STUDY.md) and [interview question set](INTERVIEW.md).
