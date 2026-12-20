# Setup, local deployment and troubleshooting

Use a trusted development computer. The operator owns the database. The analyzer takes only offline lab models. The Compose app binds IPv4 loopback and accepts requests addressed to localhost or 127.0.0.1. There is no access control for sharing this service over a network.

## Docker Desktop on Windows or WSL2

Use Linux containers. In Windows, open Docker Desktop and wait for its engine. If running commands inside Ubuntu, enable integration with that distribution. Extract the project to a local folder and open the directory that contains compose.yaml. Use PowerShell or the Ubuntu terminal. Internet access is needed to fetch any missing images and packages during the first build.

```text
docker compose up --build -d --wait
```

Visit [the app](http://127.0.0.1:8000), [health](http://127.0.0.1:8000/api/health), [API documentation](http://127.0.0.1:8000/docs) and [OpenAPI](http://127.0.0.1:8000/openapi.json). Swagger UI uses external documentation assets. The compiled dashboard uses local assets. The initial migration runs on startup, then the app seeds an empty store. Swagger and the dashboard share the same local API.

```text
docker compose ps
docker compose logs --tail 100 app db
docker compose exec app python -m alembic current
docker compose exec app python -m routeproof examples/campus.json --fail link Primary
docker compose down
```

The final command stops the app and database. The named PostgreSQL volume survives. To restart without a source change use `docker compose up -d --wait`. After edits use the build command again. Avoid removing volumes if you need your history.

### Configuration

Compose works with built-in demo defaults. To customize, copy .env.example to .env in the repository root before first launch. Change APP_PORT if 8000 is in use. A POSTGRES_PASSWORD override must be URL-safe because Compose interpolates it into a connection URL. The initialization value is used when the volume is created. Editing the file later does not rotate an existing database password. PostgreSQL has no published host port in the supplied configuration. The app uses db:5432 over the internal Compose network.

| Variable | Used by | Purpose |
|---|---|---|
| APP_PORT | Compose | Host port, defaults to 8000 |
| POSTGRES_PASSWORD | Compose | Local lab credential for initial database and app connection |
| DATABASE_URL | Python API and Alembic | SQLAlchemy URL. Defaults to sqlite:///./routeproof.db outside Compose |
| TEST_DATABASE_URL | Pytest | Optional dedicated PostgreSQL test database with schema creation rights |
| RP_PYTHON | Playwright | Python executable to start the isolated test server. Defaults to python on PATH |
| RP_SCREENSHOTS | Browser tests | Any nonempty value refreshes the three README screenshots |

## Without Docker

Use Python 3.11 and Node 24 with npm for the tested development setup. In a fresh folder run `python demo.py` on Windows or `python3 demo.py` in Ubuntu. The launcher prepares .venv, installs development dependencies, rebuilds web assets, selects a separate local SQLite database, migrates it and starts the server on port 8000. Stop Compose first if it owns that port. The launcher installs dependencies on each run. On Ubuntu the matching Python venv package must be installed.

For development, choose one operating system per checkout. Windows and Linux virtual environments and native Node dependencies are different. In Ubuntu prefer a checkout under the Linux home directory. For Windows use PowerShell. You can avoid activation scripts with the explicit interpreter paths below.

| Task | PowerShell | Ubuntu |
|---|---|---|
| Create venv | `python -m venv .venv` | `python3 -m venv .venv` |
| Use it | `.venv\Scripts\Activate.ps1` | `source .venv/bin/activate` |
| Explicit interpreter | `.venv\Scripts\python.exe` | `.venv/bin/python` |

Run from the repository root with the selected environment active. Leave DATABASE_URL unset for SQLite. For your own local PostgreSQL, provision a dedicated database and set the URL in the shell used by both migration and server. See [database options](API.md).

```text
python -m pip install -r requirements-dev.txt -c requirements.lock
npm ci --prefix web
npm run build --prefix web
python -m alembic upgrade head
python -m uvicorn routeproof.api:app --reload
```

After the first build the last command is sufficient for backend work. For frontend edits start `npm run dev --prefix web` in a second terminal and open the local address Vite prints. Its /api proxy expects the backend on 127.0.0.1:8000. Avoid serving a stale production bundle while debugging CSS.

## Backup and recovery

Export the currently selected topology from **Versions → Export JSON**. Use **JSON report** for an individual experiment. An export contains neither every project nor a database backup. For complete PostgreSQL history, use a custom-format dump inside the database container and copy the file to the host. Choose a unique filename and keep it outside Git.

```text
docker compose exec -T db pg_dump -U routeproof -d routeproof -Fc -f /tmp/routeproof-lab.dump
docker compose cp db:/tmp/routeproof-lab.dump ../routeproof-lab.dump
```

To rehearse recovery on the same local instance, restore into an unused database name. Leave the existing database in place.

```text
docker compose cp ../routeproof-lab.dump db:/tmp/routeproof-restore.dump
docker compose exec -T db createdb -U routeproof rehearsal_restore
docker compose exec -T db pg_restore --exit-on-error --no-owner -U routeproof -d rehearsal_restore /tmp/routeproof-restore.dump
docker compose exec -T db psql -U routeproof -d rehearsal_restore -c "SELECT count(*) FROM snapshots"
```

For SQLite, stop the local server before copying routeproof.db. Before changing schema, test the migration and backup recovery in an isolated database. A network rollback preview reads snapshot JSON. Alembic downgrade changes storage structures and the initial downgrade drops the domain tables.

## Troubleshooting

| Symptom | Check and action |
|---|---|
| Docker pipe missing | Start Docker Desktop, select Linux containers and run `docker info`. In WSL check distribution integration. |
| Port unavailable or Windows access error | Stop a previous local instance or choose an unused APP_PORT such as 8088 in .env. Recreate the Compose services and use that port. |
| PowerShell prevents activation or npm.ps1 | Use the explicit interpreter from the table and npm.cmd or npx.cmd. No machine-wide policy change is needed. |
| npm cannot install a native package | Use Node 24 and run npm ci in the target OS. For browser tests run npm ci at the repository root as well as inside web. |
| Connection refused from app container | Check db health and app logs. Inside Compose the hostname is db. An existing volume may require its original password. |
| Missing table or HTTP 503 | Check DATABASE_URL in the same shell, run `python -m alembic current`, then `python -m alembic upgrade head` on the intended lab database. |
| /api/health works and / returns 404 | Build web first and restart FastAPI. It mounts the bundle at startup. |
| 422 on import | Read detail, check case, unique addresses, device:port references, valid IPv4 CIDRs and supported keys. Start from the three-device fixture. |
| Saved model seems outdated | Seeding only runs on an empty database. Import campus.json into a new project or snapshot. SQLite and Compose have separate histories. |
| Physical graph connected, service fails | Open the check trace. Verify active egress, next-hop subnet, matching VLAN, ACL order, hosted service and independent reply. |
| Backup failed to take over | Check whether the preferred egress still has carrier. A remote or VLAN fault leaves that route selected. |
| Playwright cannot start | Free port 18766, build web, set RP_PYTHON to your venv interpreter and install the matching Chromium shell. |
| CLI prints escaped characters | JSON escapes are valid. Pipe the output through ConvertFrom-Json or a JSON viewer. |

## Public portfolio demo on Render

RouteProof can also run on Vercel. The Vercel build uses the root `pyproject.toml`, `vercel.json` and FastAPI entrypoint. The React assets are built by Vite and exposed to the CDN. Each Python function instance seeds its own temporary SQLite database with the same three public snapshots, so it needs no external database or persistent volume. The existing local and Render deployments continue to use their own database settings. Function cold starts remain possible on Vercel.

Create a Docker web service for the repository. Use the root Dockerfile, the Free plan and the HTTP health check `/api/health`. Render serves the bundled dashboard and FastAPI under one HTTPS address. The image listens on the assigned `PORT` and allows the service's exact Render hostname.

Set `ROUTEPROOF_PUBLIC_DEMO=1` and `DATABASE_URL=sqlite:////tmp/routeproof-demo.db`. A fresh 2.0 instance seeds the synthetic Meridian Campus baseline and three sample versions in this dedicated database. Simulation previews and fault rehearsal evaluate the real Python engine. Comparing versions and previewing a rollback work with the supplied snapshots. Report history lives in each browser tab, and visitors can download reports before leaving. Project creation, snapshot creation and persistent simulation writes are disabled in the hosted demo.

The free instance can sleep after idle periods. A cold start may take about a minute. The demo can recreate its fixture database after a restart. Keep the local PostgreSQL setup for durable or private work. [Render free service limits](https://render.com/docs/free)

GitHub Actions checks the regular lab and the public demo. Render deploys separately from those checks. This configuration uses the Render-generated domain. A shared installation for real data would need authentication and per-project authorization.
## Vercel origin and public Cloudflare endpoint

The recommended public link is [RouteProof on Cloudflare](https://routeproof.murshidbinsiraj.workers.dev), with A and AAAA DNS records for IPv4 and IPv6 clients. It forwards HTTPS traffic to Vercel and can automatically serve requests from Render during a Vercel outage. No sign-in is required. The origin is deployed at [routeproof-lake.vercel.app](https://routeproof-lake.vercel.app) from the `main` branch of [Murshid-CSE/RouteProof](https://github.com/Murshid-CSE/RouteProof). The Vercel project uses FastAPI through `pyproject.toml`, Python 3.12 via `.python-version`, and the build hook `build_vercel.py` to compile Vite assets into `public/`. The `vercel.json` function configuration gives the API a 30-second execution budget. Pushing a tested commit triggers a new deployment on the existing connected Vercel project.

The runtime enables public mode automatically when `VERCEL=1`. A fresh process seeds a temporary SQLite database; previews are independent of shared persistent storage. After a deployment, verify the root page, `/api/health`, `/openapi.json`, and the gate with a new anonymous session. Render serves the same public-mode application with its own temporary SQLite fixtures.

### Cloudflare Worker

The free Worker is named `routeproof`. The deployed source is [edge/cloudflare-worker.js](../edge/cloudflare-worker.js). It sends each request to Vercel first. A connection failure, origin timeout, HTTP 408 or 5xx triggers a retry on Render. Hashed static assets can also retry on a primary 404. Health and preview API responses require JSON where a successful response has a body. The Worker strips credentials and cookies, and it replays only explicitly allowed stateless JSON previews of at most 2 MiB. Each new request tries Vercel first, so traffic returns automatically after recovery.

Run `curl -i https://routeproof.murshidbinsiraj.workers.dev/api/health` to inspect the active route. The `X-RouteProof-Origin` header is `vercel`, `render`, or `unavailable`. To restore the Worker, select **Workers & Pages → routeproof → Edit code**, paste the repository source into `worker.js` and deploy. Keep Cloudflare Access disabled for public visitors. Run `node --test edge/cloudflare-worker.test.mjs` to reproduce the routing tests.

Render Free can go to sleep after 15 minutes without traffic. During a failover the first request can take around a minute to wake Render, plus the primary timeout. Cloudflare returns a retryable 503 if both origins fail. Draft testing with an unreachable primary is safe inside the editor's preview. Restore the real primary URL before deploying.

The Render service tracks the public Git repository and uses manual deployment. When publishing an application release, deploy the same revision to Render, then run the [availability workflow](https://github.com/Murshid-CSE/RouteProof/actions/workflows/availability.yml) with **Also run the full smoke test directly against Render** selected. Visitors may need to reload if a page from one release is still open after the origins diverge.

### Outage alerts

GitHub Actions checks the public health URL every 15 minutes without keeping Render awake while Vercel is healthy. The workflow confirms a degraded result with a second probe, then opens one GitHub issue assigned to the repository owner and closes it after the public URL returns to Vercel. GitHub controls inbox and email delivery through the owner's notification settings. Delayed schedules can delay an alert, and inactive public repositories can have their schedules paused after 60 days.

## Long-term portfolio availability

The intended service lifetime is at least two years on the existing free hosting setup. The GitHub repository is the source of truth. The public deployment and the [daily public demo health workflow](https://github.com/Murshid-CSE/RouteProof/actions/workflows/live-monitor.yml) run in the cloud independently of the laptop. The smoke check verifies both DNS address families, checks IPv4 transport from the GitHub runner, retrieves the dashboard and its JavaScript bundle anonymously, checks API health, runs the real 160-scenario change gate and verified correction, and tests the DNS dependency simulation. It fails visibly if the expected response or modeled result differs. The workflow does not require secrets or write shared records.

Run it manually from GitHub Actions when reviewing the service. If a check fails, inspect the failed step, [Cloudflare dashboard](https://dash.cloudflare.com/), [Cloudflare status](https://www.cloudflarestatus.com/), [Vercel dashboard](https://vercel.com), and [Vercel status](https://www.vercel-status.com/). Re-run after transient outages. If a new release has a regression, use the previous known-good Vercel deployment until a tested fix is ready. The [Render backup](https://routeproof-murshid.onrender.com) may require waking up. Inspect the active origin header and the corresponding provider status before redeploying.

Review workflow status and Cloudflare and Vercel usage at least monthly. GitHub can automatically disable scheduled workflows in inactive public repositories after 60 days. Re-enable the health workflow if that happens. Free Vercel service depends on the account, plan limits, platform changes and provider availability, so the availability target is operational rather than a contractual uptime guarantee. See [GitHub scheduled workflow behavior](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows) and [Vercel Hobby limits](https://vercel.com/docs/plans/hobby).

### Recover a local development checkout

```sh
git clone https://github.com/Murshid-CSE/RouteProof.git
cd RouteProof
docker compose up --build -d --wait
```

The public website works without any local application process, checkout or database. A fresh checkout can recreate the synthetic lab when needed. A separately retained Docker data volume may contain previous local projects; the public GitHub repository contains source, tests, configuration fixtures and documentation rather than local database contents.

## Version 2.0.1 interactive analysis troubleshooting

If the change gate returns an exchange-budget, scenario-count, time-budget or response-size error, switch to single failures, reduce the number of requirements/dependencies, or use `python -m routeproof.gate` from a local checkout. The browser intentionally bounds repeated work. The CLI evidence and its exit codes are described in [CHANGE_GATE.md](CHANGE_GATE.md). For a stopped or failed preview, no shared topology history needs repair.
