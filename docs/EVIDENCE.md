# Verification record and résumé evidence

This table records the initial release. See the [1.1 release audit](RELEASE_AUDIT.md) for the latest suite and fixes. Pytest used Python 3.11.9 on Windows. Browser tests used Chromium through Playwright and the production web bundle. Docker Desktop ran the Linux application and PostgreSQL 17 containers on the same computer.

| Check | Observed result | What it covers |
|---|---|---|
| Python suite with SQLite | 32 passed in 8.24 s | Route selection, graph references, known forwarding, faults, reports, HTTP, migration, audit and generated labels |
| PostgreSQL rerun | 8 passed in 11.14 s | Same eight integration cases, each in a separate schema on a disposable database |
| Ruff | All checks passed | Python sources, migrations, tests, benchmarks and launcher |
| Web production build | Passed | tsc --noEmit and Vite. Built on Windows and in the Linux image |
| Browser suite | 6 passed in 22.2 s | Primary failover, stored DNS report download, mobile switch failure, device and graph inspection, version and rollback workflow, import with zero checks |
| Docker Compose | Both services healthy | Build, migration, seeding, GET / returned 200, /api/health returned ok, OpenAPI title RouteProof |
| PostgreSQL demo reports read back through HTTP | Primary 0 regressions and 5 reroutes, Core VLAN 5 regressions, DNS 2 regressions | Three persisted simulations against the same seeded snapshot |

Counts overlap. The PostgreSQL rerun is a second database execution of tests already present in the suite. Browser tests use a separate temporary SQLite database. The remote GitHub workflow and Packet Tracer observations are independent of these local checks.

## Reproduce the tests

Use the [development setup](OPERATIONS.md) first. Activate the venv so that python resolves to its interpreter. The browser suite starts its own local server on port 18766. During browser installation you can set PLAYWRIGHT_SKIP_BROWSER_GC=1 to keep previously cached browser versions.

```text
python -m pytest -q
ruff check demo.py routeproof tests e2e benchmarks alembic
npm ci --prefix web
npm run build --prefix web
npm ci
npx playwright install chromium --only-shell
npm test
```

To refresh screenshots set RP_SCREENSHOTS to 1 in your shell before running the browser suite. The resulting PNGs live in [images](images/). On a clean Ubuntu machine Playwright may require system browser dependencies. The workflow uses the --with-deps option there.

To exercise PostgreSQL independently, use a free local port and a disposable database. Run the first command, wait for readiness with the second, then set TEST_DATABASE_URL in your current shell.

```text
docker run --rm -d --name routeproof-pg-check -p 127.0.0.1:15432:5432 -e POSTGRES_USER=routeproof -e POSTGRES_PASSWORD=lab_tests -e POSTGRES_DB=routeproof_test postgres:17-alpine
docker exec routeproof-pg-check pg_isready -U routeproof -d routeproof_test
```

In PowerShell use `$env:TEST_DATABASE_URL = 'postgresql+psycopg://routeproof:lab_tests@127.0.0.1:15432/routeproof_test'`. In Ubuntu use `export TEST_DATABASE_URL='postgresql+psycopg://routeproof:lab_tests@127.0.0.1:15432/routeproof_test'`.

```text
python -m pytest -q tests/test_api.py
docker stop routeproof-pg-check
```

Clear the test variable after the rerun or open a new shell. Use a test role with permission to create schemas. The fixture drops only the random schema it created.

## Experiments

```text
python -m benchmarks.measure
python -m benchmarks.validation
python -m routeproof.audit examples/campus.json rehearsal-local.md
```

Benchmark scripts replace their respective Markdown reports. The audit takes a new output filename. Keep the original evidence for comparison.

- [Physical graph measurements](../benchmarks/results.md) cover 20 paired operations and sizes up to 5,000 vertices. NetworkX is a reference for structural results. The largest case uses adjacency lists directly and exceeds the API input limit. At that size the hand-written DFS was slower than NetworkX. Separate [graph tests](../tests/test_graph.py) cover NetworkX's graph atlas and parallel links.
- [Validation measurements](../benchmarks/validation.md) cover six constructed networks. A 1,002-device case with 1,000 policy checks took 733.75 ms median including parsing and model evaluation, with 5,822.7 KiB peak traced allocations on a separate pass. The engine matched all 1,000 labels. Component membership alone matched 400. This five-group mix was deliberately chosen to show the effect of VLAN, link, ACL and mask faults.
- [Single-fault rehearsal](REHEARSAL.md) applies 64 mutations to the campus baseline independently. Counts measure modeled checks, never the number of people affected.

## Résumé drafts

Use only claims you can explain, reproduce and adapt yourself. Include tools or AI assistance when the application asks. These bullets make no assertion of production use.

- Built a local network change validator using Python, FastAPI, PostgreSQL and React, with bidirectional IPv4 traces, VLAN checks and seven failure types.
- Implemented physical graph analysis and checked it against NetworkX across 1,253 atlas graphs, including separate regressions for parallel links and long paths.
- Modeled an exam network with seven service and isolation requirements, then generated a ranked report for 64 independent faults.
- Benchmarked validation on 1,002 synthetic devices and 1,000 labeled checks, recording 734 ms median evaluation time on the test machine.

Pick two bullets for a one-page résumé. Be prepared to explain that the benchmark excludes database and browser latency and that the fixture cannot establish real-world accuracy.
