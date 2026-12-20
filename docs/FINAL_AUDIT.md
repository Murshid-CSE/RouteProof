# RouteProof 2.0.1 final engineering audit

## Scope and findings

The audit re-exercised the released Python engine, network extension models, configuration importer, gate policy, HTTP validation, persistence, visual editor, packet diagram, public demo, dependency lockfiles and placement materials. Fixes remain within the project's synthetic and explicitly authorized laboratory scope.

| Finding | Resolution and verification |
|---|---|
| A failed requirement colored both directions as affected, even if one direction delivered successfully. | Record independent direction outcomes and show only the affected direction during playback. The browser regression checks the successful request and failed reply of the missing-backup proposal. |
| Passing dependency-only cable changes were absent from the path comparison. | Preserve each prerequisite exchange's forward and reverse cable arrays, include them in path signatures and expose a trace-subject selector. A targeted test switches only the resolver's forward route to Backup and checks the application reroute verdict. |
| Metadata-only Cisco imports could erase configured static routes and rules. | Require a supported interface, route, ACL or VLAN section. The error leaves the original topology untouched. |
| Manual simulation omitted the existing interface fault. | Expose enabled interface targets, including the port ID. Browser tests verify primary-interface loss reroutes five exchanges and retains the deny checks. |
| A removed safeguard could appear as a new failure on every gate row, exaggerating the scenario count. | Add deduplicated `blocking` fields. Removed checks and service prerequisites count in the normal row. The matrix defaults to violations and keeps detail selection within the active filter. |
| A report could arrive after selectors or a draft changed. | Disable gate configuration controls while validating and invalidate outdated results when the draft changes. The guided demo uses the designated campus example independently of the selected project. |
| The topology editor discarded unsubmitted JSON on tab navigation, and service input lost trailing commas. | Persist the editor across tabs, validate changed JSON before switching modes and retain raw service text while updating parsed values. A browser regression types two services and confirms draft content after navigating away. |
| Editing ACL order required JSON mode. | Add a visual ordered ACL editor with address prefixes, service, action, device, optional port/direction, move and remove controls. Test changing and moving a rule and validating the resulting draft. |
| Public analysis limits did not account for transitive service exchanges in repeated fault sweeps. | Bound estimated interactive work, the deadline checked between evaluations, and response size as well as topology rows and scenarios. Reject over-budget input or abort an expired sweep without returning a partial decision. Preserve offline CLI support for larger experiments. |
| Scenario replay accepted two nonphysical faults even though the paired gate suite excludes them. | Require exact known single identities or a permitted physical pair. The API regression rejects mixed interface and cable pairs. |
| The last navigation tab could be clipped on a narrow phone. | Use a five-column mobile navigation layout; check the dark public gate at a 390px viewport and refresh screenshots. |
| Interview questions and practical tasks described older behavior. | Refresh original questions, add 35 deep technical 2.0 questions, update the 100-mark exam and create a role-specific placement kit with supported résumé points. |

Older topology snapshots and stored comparison reports remain usable. Direction status is optional for legacy reports, which retain their original evidence. The database schema and migration history required no change.

## Verification record

| Check | Observed result |
|---|---|
| Pytest on Windows with SQLite | 73 passed |
| PostgreSQL 17 integration and migration rerun | 14 passed |
| Playwright local Chromium | 14 passed, public-only case skipped |
| Playwright public Chromium | 8 passed |
| TypeScript, Vite and Ruff | Passed |
| Docker Compose | Built, PostgreSQL and app healthy, API version 2.0.1 |
| Independent Linux ICMP simulation | 5/5 selected packet-delivery outcomes matched |
| Python dependency advisory scan | No known vulnerabilities reported for the pinned requirements |
| npm advisory scans | Zero known vulnerabilities reported in both lockfiles |
| Graph benchmark | 20/20 comparisons matched NetworkX |
| Forwarding benchmark | 1,000/1,000 constructed labels matched at 1,002 devices |
| Differential gate benchmark | 160 campus scenarios with measured runtime and Python allocation peak |

The PostgreSQL cases repeat API tests included in the Python total. Public browser coverage repeats applicable local scenarios in a read-only demo. The advisory results reflect the databases queried during the audit, and do not guarantee security against unknown issues. The benchmarks are synthetic observations on the test machine. See [graph benchmark](../benchmarks/results.md), [forwarding benchmark](../benchmarks/validation.md) and [change gate benchmark](../benchmarks/gate-results.md) for exact measurements and exclusions.

The real packet-level comparison used the isolated [Linux ICMP lab](V2_RELEASE.md#independent-linux-network-lab). Independent Cisco Packet Tracer observations remain pending because the installed 7.3 application exited on launch during previous verification. The included worksheets contain predictions and reproducible steps.

## Placement readiness checklist

- [Portfolio kit and résumé drafts](PLACEMENT.md), [135 interview questions](INTERVIEW.md), [practical exam and marking guide](PRACTICAL.md).
- [Version 2 technical interview answers](INTERVIEW_V2.md), [file-by-file study guide](STUDY.md), [five-minute demonstration](DEMO.md).
- [Architecture diagram](ARCHITECTURE.md), [API and database schema](API.md), [operations guide](OPERATIONS.md), [OpenAPI contract](openapi.json), [topology schema](../examples/topology.schema.json).
- [Live public demonstration](https://routeproof-lake.vercel.app), [GitHub source](https://github.com/Murshid-CSE/RouteProof), [GitHub Actions verification](https://github.com/Murshid-CSE/RouteProof/actions).

The project is appropriate for portfolio and authorized lab use. Its OSPF model is steady-state, its Cisco parser supports a documented subset, and its decisions apply to the declared requirements and modeled failures. The public service has isolated previews without user accounts or durable shared writes. Larger analyses use the CLI. Independent hardware validation and production authorization, isolation, telemetry and full protocol behavior are outside the present scope.
