# RouteProof API and database

Start the local application with the [setup guide](../README.md). The default base URL is `http://127.0.0.1:8000/api`. Compose can change the host port with `APP_PORT`. The API has no authentication or separate user accounts. Keep it on a trusted local machine and use synthetic or authorized lab data.

Open [Swagger UI](http://127.0.0.1:8000/docs) to try requests or [OpenAPI JSON](http://127.0.0.1:8000/openapi.json) to see the complete machine-readable contract. The default Swagger page loads browser assets from a CDN. The API, JSON schema and built React app run locally.

## First five requests

Run these in PowerShell after starting the server. They use the first page of projects and the latest saved snapshot of Meridian Campus. On a fresh database the simulation should show `lab-a-dns` and `lab-b-dns` under regressions.

```powershell
$api = 'http://127.0.0.1:8000/api'
Invoke-RestMethod "$api/health"
$projects = Invoke-RestMethod "$api/projects?limit=100"
$campus = $projects.items | Where-Object name -EQ 'Meridian Campus'
$base = Invoke-RestMethod "$api/snapshots/$($campus.latest_id)"
$run = Invoke-RestMethod -Method Post -Uri "$api/snapshots/$($base.id)/simulate" -ContentType 'application/json' -Body '{"kind":"dns","target":"dns"}'
$run.report.regressions
$saved = Invoke-RestMethod "$api/simulations/$($run.id)"
$saved.report.after.checks | Format-Table id, passed, reason
```

## Save, compare and preview a rollback

This example runs in Python 3.11+ from the repository root on Windows or WSL. It creates a separate project from the packaged fixture so repeated demos leave the seeded baseline intact. Each invocation writes one new project, two snapshots, a simulation and a report.

```python
import json
from pathlib import Path
from urllib.request import Request, urlopen
from uuid import uuid4

def api(path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = Request("http://127.0.0.1:8000/api" + path, data=data,
                  headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=15) as response:
        return json.load(response)

campus = json.loads(Path("examples/campus.json").read_text(encoding="utf-8"))
project = api("/projects", {"name": f"Rehearsal {uuid4()}", "topology": campus})
base = project["latest_id"]
run = api(f"/snapshots/{base}/simulate", {"kind": "dns", "target": "dns"})
history = f"/projects/{project['id']}/snapshots"
candidate = api(history, {"name": "Resolver stopped", "parent_id": base,
                          "topology": run["topology"]})
new = candidate["id"]
report = api(f"/compare?before={base}&after={new}")
print(report["regressions"])
rollback = api(f"/snapshots/{new}/rollback?target={base}")
print(rollback["report"]["recoveries"])
print(api(history)["total"])  # still two versions
```

To save the restored configuration explicitly, post `{"name": "Restored", "parent_id": new, "topology": rollback["topology"]}` to `history` using that same Python helper. A preview alone makes no writes. All changes stay inside the local model.

## Resource reference

Requests and responses use JSON. Supply `Content-Type: application/json` for POST. A successful GET returns 200. A successful POST returns 201. The path keys `p`, `s` and `r` below represent positive integer project, snapshot and simulation IDs. They come from separate tables. A device ID such as `edge` is a string within a topology.

| Method and path under /api | Input | Response |
| --- | --- | --- |
| GET `/health` | None | `{"status":"ok"}` after a query on the projects table |
| GET `/projects` | Pagination | Project page with `id`, `name`, `created_at`, `latest_id` |
| POST `/projects` | `name`, `topology` | A project whose `latest_id` points at its new Baseline |
| GET `/projects/{p}/snapshots` | Pagination | Page of `id`, `name`, `project_id`, `parent_id`, `created_at` |
| POST `/projects/{p}/snapshots` | `name`, `topology`, `parent_id` | Snapshot detail with current analysis |
| GET `/snapshots/{s}` | None | Snapshot metadata plus `topology` and `analysis` |
| GET `/compare?before=1&after=2` | Two snapshot IDs | Comparison in the specified direction |
| GET `/snapshots/{s}/rollback?target=1` | Target snapshot ID | Target `topology` and comparison `report` from s to target |
| POST `/snapshots/{s}/simulate` | `kind`, `target` | Stored run detail including the changed topology and report |
| GET `/projects/{p}/simulations` | Pagination | Page of `id`, `snapshot_id`, `failure`, `created_at` |
| GET `/simulations/{r}` | None | Run metadata plus `topology` and `report` as saved |
| GET `/examples` | None | Array of bundled example IDs and labels |
| GET `/examples/{id}` | Known example ID | Topology JSON |
| POST `/topology/evaluate` | Topology JSON | Analysis |
| POST `/topology/simulate` | `topology`, `failures` (0–8) | Preview for an unsaved configuration and compound scenario |
| POST `/topology/import-cisco` | `topology`, `device`, `config`, optional `port_map` | Validated imported topology and comparison |
| POST `/change-gate` | `before`, `after`, `max_faults` (1 or 2) | Decision, normal and fault comparisons, verified correction previews |
| POST `/change-gate/scenario` | `before`, `after`, `faults` from a gate row | Replay the exact comparative fault case |

Every list returns `{"items":[...],"total":N}` with descending IDs. Query parameters are `limit` from 1 to 100 (default 50) and `offset` from 0 (default 0). For example, `/api/projects?limit=10&offset=10` starts at the eleventh row. The total includes rows outside the page. New inserts can move page boundaries between requests. Timestamps are UTC. Project names are unique, case sensitive and trimmed. Snapshot names can repeat. Both are limited to 100 characters.

The input [topology example](../examples/campus.json) and [Pydantic definitions](../routeproof/models.py) cover device types, IPv4 CIDRs, routes, VLANs, links, rules and checks. The server stores the validated model including defaults. Field order, whitespace and comments from an editor do not survive as source text. JSON itself does not allow comments.

## Public demo mode

`GET /api/capabilities` returns `public_demo` so the client can show the appropriate controls. `POST /api/snapshots/{snapshot_id}/simulate-preview` takes the same failure input as a saved simulation and returns its topology and report without persisting a run. The hosted demo supports this endpoint along with read operations. Attempts to create a project, create a snapshot or save a simulation return 403.

Version 2.0 stateless endpoints also run in the public demo. Custom JSON, Cisco imports, compound fault previews and change gate requests do not write shared records. The change gate matches a cable by its ID and port attachments. To inspect a scenario, send its complete `faults` array to `/change-gate/scenario` with the same original topology pair. An empty array replays the normal state.

```python
base = api("/examples/campus")
candidate = api("/examples/backup-route-removed")
gate = api("/change-gate", {"before": base, "after": candidate, "max_faults": 2})
print(gate["decision"], len(gate["scenarios"]))  # BLOCK, 160
repair = gate["corrections"][0]["topology"]
recheck = api("/change-gate", {"before": base, "after": repair, "max_faults": 2})
print(recheck["decision"])  # WARNING (pre-existing fault exposure)
```

Interactive inputs allow up to 64 devices, 256 interface and static-route rows, 128 rules, 64 checks, 64 dependencies and 512 potential application/prerequisite exchanges per topology. The gate additionally limits input to 32 devices and 24 checks per side, 256 shared scenarios and an estimated 150,000 exchanges including possible correction trials. It checks a 20-second work deadline between evaluations to stay within the deployed function budget. Analysis responses are limited to 3.5 MB. The offline CLI supports larger scenario budgets. See [change gate semantics](CHANGE_GATE.md) and [network model extensions](NETWORK_EXTENSIONS.md).

## Fault targets

Each simulation call applies one fault to a fresh copy of the selected snapshot. For a compound scenario, save the returned topology as a new snapshot and run the next fault on it. Targets are case sensitive.

GET `/api/snapshots/{snapshot_id}/rehearsal` ranks eligible individual faults by regression count and returns the baseline pass count, the engine version and a list of scenarios. Each scenario contains the fault, remaining physical component count, regressed check IDs and rerouted check IDs. It creates no history. The interactive endpoint supports up to 128 scenarios, 256 interface-plus-static-route entries, 128 rules and 64 checks. The CLI can run larger rehearsals.

| kind | Example target | Meaning |
| --- | --- | --- |
| `router` | `edge` | Set the router down |
| `switch` | `access` | Set the switch down |
| `interface` | `edge:primary` | Disable a specific interface |
| `link` | `Primary` | Disable a cable by link ID |
| `route` | `edge:0` | Remove the first static route on edge. The index starts at zero in that snapshot |
| `vlan` | `access:p1` | Move that interface to an unused VLAN |
| `subnet` | `lab-a:eth0` | Change the mask to /32, or /0 if already /32 |
| `dns` | `dns` | Remove the dns service from that endpoint |

An HTTP success means the simulation completed. The impact may be severe, absent, or only a change of path. Read the report to decide.

## Interpret an impact report

`before` and `after` each contain the active physical `graph` and an array of communication `checks`. A check adds `passed`, `reason`, `fix`, `steps`, ordered device IDs in `forward` and `reverse`, and cable IDs in `forward_links` and `reverse_links`. An empty reverse trace can mean the request failed, the requested service was absent, or the check expected a deny. Inspect the expectation and reason together.

The comparison lists IDs of checks in these categories.

| Field | Interpretation |
| --- | --- |
| `regressions` | Passed before and failed afterwards |
| `recoveries` | Failed before and passed afterwards |
| `rerouted` | Passed both times with a changed request or reply cable sequence or different ports attached to a reused cable ID |
| `added`, `removed` | Intent present on only one side |
| `diff` | Unified diff lines from the normalized topology JSON |

Changing a check's source, destination, service or expectation under the same ID counts as removing and adding intent. A label change alone preserves identity. An empty regression list can coexist with preexisting failures or removed checks. Inspect the full `after.checks` and `removed` before concluding that a change meets requirements.

New comparison payloads carry `engine_version`. Stored reports from the initial release can have a null version. Reading a saved report preserves its original traces and outcomes.

Version 2.0.1 adds `forward_reason` and `reverse_reason` to check results (an empty string indicates successful delivery, null indicates absent or legacy evidence) and `dependency_paths` for separate prerequisite exchanges. Each gate scenario also returns `blocking`, its deduplicated violation identities. Removing a safeguard is counted in normal operation. Dual replay accepts only link, router or switch faults, matching the gate's stated coverage.

## Errors and retries

Every API write expects `Content-Type: application/json` and at most 2 MiB of body data. The server returns 415 for another media type and 413 for an oversized request.

An API error such as `{"detail":"Snapshot 999 does not exist."}` contains a readable detail string. Validation reports up to five field paths and messages.

| Status | Typical reason | Next action |
| --- | --- | --- |
| 404 | Unknown stored ID | Refresh the list and choose an existing record |
| 409 | Duplicate project name or snapshots in different projects | Rename the new project or choose versions from one project |
| 422 | Invalid topology, malformed payload, incompatible target or pagination outside bounds | Correct the named field or choose a compatible target |
| 503 | Database operation failed | Inspect application logs, migration state and database health |

Repeated snapshot and simulation POSTs produce separate rows. If a client times out, inspect the history before retrying. Logs record operation IDs for successful writes and the exception class for database failures. Uvicorn also provides request logs. A database failure during startup prevents the application from becoming ready.

## Database schema

[SQLAlchemy mappings](../routeproof/db.py) and [initial Alembic migration](../alembic/versions/0001_history.py) define four domain tables. Alembic also maintains its own version table.

```mermaid
erDiagram
    PROJECTS ||--|{ SNAPSHOTS : contains
    SNAPSHOTS o|--o{ SNAPSHOTS : parent
    SNAPSHOTS ||--o{ SIMULATIONS : tests
    SIMULATIONS ||--|| REPORTS : produces
    PROJECTS {
        int id PK
        varchar name UK
        timestamp created_at
    }
    SNAPSHOTS {
        int id PK
        int project_id FK
        int parent_id FK "nullable on baseline"
        varchar name
        json topology
        timestamp created_at
    }
    SIMULATIONS {
        int id PK
        int snapshot_id FK
        json failure
        json topology
        timestamp created_at
    }
    REPORTS {
        int simulation_id PK, FK
        json result
    }
```

A project and its baseline commit together. The composite key `(project_id, parent_id)` references the unique pair `(project_id, id)` to keep branches inside one project. The parent must already exist at creation. Multiple children can share a parent. `latest_id` is the highest snapshot ID in that project across all branches. This is an ordering convention for the UI, with no merge or active-branch selection.

`simulations.snapshot_id` is indexed. A report uses the simulation ID as both primary key and foreign key. This permits at most one report per run. The application commits them together, ensuring each successful run has a report. A test forces the report insert to fail and verifies that the simulation disappears with it.

JSON stores a complete model per revision or run. This keeps history straightforward to load and compare. The tradeoffs are duplicated data, growing report storage and a need for explicit JSON migrations if future contracts change. There is no retention job. The API exposes append and read operations only. Anyone with direct database write access can still alter records.

The server recalculates snapshot analyses and comparisons with the current engine. Simulation detail reads the saved report without recomputing. Keep the code revision alongside exported evidence when comparing across versions.

## Migration and integration commands

Run these in a Python environment containing the development dependencies, from the repository root.

```text
python -m alembic upgrade head
python -m alembic current
python -m alembic check
python -m pytest -q tests/test_api.py
```

The application and Alembic both read `DATABASE_URL` and default to `sqlite:///./routeproof.db`. PostgreSQL accepts either `postgresql+psycopg://` or `postgresql://` with credentials, host, port and database. The SQLite connection hook enables foreign keys. Always run migrations before Uvicorn starts. Back up existing data before a schema change. Downgrading this first revision drops all four domain tables.

By default the API tests replace the application database URL with a temporary SQLite file for each test. For PostgreSQL, set `TEST_DATABASE_URL` to a dedicated test database with permission to create schemas. The suite creates a unique schema for each test, verifies its search path and drops that schema on cleanup. It tests upgrade, downgrade and re-upgrade inside this disposable scope.
