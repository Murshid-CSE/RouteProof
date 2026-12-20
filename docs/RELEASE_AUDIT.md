# RouteProof 1.1 release audit

The audit reviewed the original requirements against the model, API, storage, dashboard, tests and placement materials. The release keeps static IPv4, access VLANs, independent return paths and logical service checks as its documented model. The pack remains a local lab application.

## Findings and fixes

| Area | Finding | Resolution and evidence |
|---|---|---|
| Forwarding diagnostics | A switch search could report an unrelated branch's VLAN or cable error as the cause of a failed next hop. | Report the confirmed target port or VLAN error, or say there is no switching path between the two ports. The regression builds two VLAN islands and a separate broken branch. |
| Configuration comparison | Reusing the same cable ID on different ports could hide a change in the forwarding path. | Compare both the ordered cable IDs and their actual port attachments, with endpoint ordering ignored. The regression checks both rewiring and an order-only edit. |
| Rehearsal | The faculty demo required a separate CLI to survey all campus faults. | Run the same ranked rehearsal from the dashboard. Filter by fault type, download the matrix and open an individual trace. The preview creates no history. The API limits interactive work for larger fixtures. |
| Evidence provenance | A downloaded report did not identify the engine version. The UI could also show the newer label for a removed intent with a reused ID. | New reports include the version and use the original labels for removed checks. Older reports remain readable with an unspecified engine version. |
| Snapshot save and trace context | A successful save depended on a second request to refresh the workspace. The return-path selection carried into unrelated scenarios. | Use the snapshot returned by the save and reset path controls when changing scenarios. |
| API input and local access | A write could buffer the request before validation with no byte cap, and the application accepted any host name. | Require JSON, cap writes at 2 MiB and accept loopback host names. The API tests check 400, 413 and 415 responses and that a valid request still works. |
| Release and documentation | GitHub Actions dependencies used mutable tags. The generated contract and demo needed updating with the new features. | Pin official action releases by commit, disable checkout credential persistence, refresh OpenAPI, the demo, technical documentation and screenshots. |

## Verification

| Check | Local result |
|---|---|
| Python functional and integration suite | 36 passed with SQLite |
| PostgreSQL 17 | Same 10 integration cases passed in isolated schemas |
| Chromium | 7 scenarios passed against the built app, including mobile, fault rehearsal, JSON import and export, and rollback preview |
| Graph comparison | Existing NetworkX atlas tests still pass for 1,253 graphs |
| Build and lint | TypeScript, Vite and Ruff passed |
| Runtime | Docker Compose built and the app and PostgreSQL reached healthy status |
| Dependency advisories | pip-audit returned no known vulnerabilities for the pinned Python list. Both npm audits returned zero advisories for the npm lockfiles |

The PostgreSQL cases repeat tests already included in the Python count. Browser runs use a separate SQLite database. The [benchmark tables](../benchmarks/results.md) and [forwarding measurements](../benchmarks/validation.md) identify their synthetic fixtures and measurement scope. Advisory results reflect the databases queried during the audit.

## Publication and demo notes

- The [five-minute demo](DEMO.md), [100 interview questions](INTERVIEW.md) and [practical examination](PRACTICAL.md) cover the model's decisions and tradeoffs. Show the cable failure and VLAN mismatch back to back to explain how an active graph and a selected route can disagree.
- The local audit exercised the workflow's build and test commands. See [GitHub Actions](https://github.com/Murshid-CSE/RouteProof/actions/workflows/ci.yml) for hosted runs.
- The Cisco Packet Tracer 7.3 executable did not expose a usable local window when launched for this audit. The [Packet Tracer worksheets](PACKET_TRACER.md) distinguish predictions from independent observations. No independent Packet Tracer result has been recorded.
- The repository owner can choose a license before a public release. [GitHub repository licensing guide](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository)
