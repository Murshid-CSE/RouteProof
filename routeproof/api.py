"""Local HTTP API and built React dashboard."""

import json
import logging
import os
import re
from collections.abc import Iterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Generic, Literal, TypeVar

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__
from .audit import rehearse, scenarios
from .db import Base, Project, Report, Simulation, Snapshot, make_engine
from .engine import compare, evaluate, simulate
from .http import JSONWrites
from .models import Check, Failure, Model, Topology

ROOT = Path(__file__).resolve().parents[1]
log = logging.getLogger("uvicorn.error")
Key = Annotated[int, Field(gt=0, le=2147483647)]
T = TypeVar("T")


class ProjectInput(Model):
    name: str = Field(min_length=1, max_length=100, pattern=r"^[^\x00]+$")
    topology: Topology


class SnapshotInput(ProjectInput):
    parent_id: Key


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int


class RecordView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: datetime

    @field_validator("created_at")
    @classmethod
    def utc_time(cls, stamp: datetime) -> datetime:
        # SQLite returns the stored UTC timestamp without a timezone.
        return stamp.astimezone(UTC) if stamp.tzinfo else stamp.replace(tzinfo=UTC)


class ProjectView(RecordView):
    name: str
    latest_id: int


class Graph(BaseModel):
    model_config = ConfigDict(extra="allow")
    components: list[list[str]]
    bridges: list[list[str]]
    articulations: list[str]
    bfs: list[str]
    dfs: list[str]
    distances: dict[str, int]


class DependencyTrace(BaseModel):
    destination: str
    service: str
    forward: list[str]
    reverse: list[str]
    forward_links: list[str]
    reverse_links: list[str]
    forward_reason: str
    reverse_reason: str | None = None
    reason: str
    passed: bool


class Result(Check):
    model_config = ConfigDict(extra="allow")
    passed: bool
    reason: str
    fix: str
    forward: list[str]
    reverse: list[str]
    forward_links: list[str]
    reverse_links: list[str]
    steps: list[str]
    forward_reason: str | None = None
    reverse_reason: str | None = None
    dependency_paths: list[DependencyTrace] = Field(default_factory=list)


class Analysis(BaseModel):
    model_config = ConfigDict(extra="allow")
    graph: Graph
    checks: list[Result]


class Comparison(BaseModel):
    model_config = ConfigDict(extra="allow")
    engine_version: str | None = None
    before: Analysis
    after: Analysis
    diff: list[str]
    regressions: list[str]
    recoveries: list[str]
    rerouted: list[str]
    added: list[str]
    removed: list[str]


class Preview(BaseModel):
    topology: Topology
    report: Comparison


class SnapshotSummary(RecordView):
    project_id: int
    name: str
    parent_id: int | None


class SnapshotView(SnapshotSummary):
    topology: Topology
    analysis: Analysis


class RunSummary(RecordView):
    snapshot_id: int
    failure: Failure


class RunView(RunSummary, Preview):
    pass


class Error(BaseModel):
    detail: str


class FaultSummary(BaseModel):
    failure: Failure
    components: int
    regressions: list[str]
    rerouted: list[str]


class Rehearsal(BaseModel):
    engine_version: str
    passed: int
    checks: int
    scenarios: list[FaultSummary]


class Capabilities(BaseModel):
    public_demo: bool


class GateInput(Model):
    before: Topology
    after: Topology
    max_faults: Literal[1, 2] = 1


class GateFault(BaseModel):
    kind: Literal["router", "switch", "link", "interface", "dns"]
    target: str = Field(min_length=1, max_length=97)
    attachments: list[Annotated[str, Field(min_length=1, max_length=97)]] | None = (
        Field(None, max_length=2)
    )


class GateScenarioInput(Model):
    before: Topology
    after: Topology
    faults: list[GateFault] = Field(max_length=2)


class GateSummary(BaseModel):
    passed: int
    total: int
    components: int


class GateScenario(BaseModel):
    faults: list[GateFault]
    before: GateSummary
    after: GateSummary
    regressions: list[str]
    recoveries: list[str]
    rerouted: list[str]
    added: list[str]
    removed: list[str]
    blocking: list[str]
    issues: list[Result]


class RestoredChecks(BaseModel):
    faults: list[GateFault]
    checks: list[str]


class Correction(BaseModel):
    label: str
    path: str
    restored: list[RestoredChecks]
    remaining_regressions: int
    topology: Topology


class CheckCounts(BaseModel):
    before: int
    after: int


class GateReport(BaseModel):
    engine_version: str
    decision: Literal["PASS", "WARNING", "BLOCK"]
    reasons: list[str]
    max_faults: Literal[1, 2]
    checks: CheckCounts
    scenarios: list[GateScenario]
    corrections: list[Correction]
    correction_trials: int
    correction_limit: int


class MultiFaultInput(Model):
    topology: Topology
    failures: list[Failure] = Field(max_length=8)


class CiscoInput(Model):
    topology: Topology
    device: str = Field(min_length=1, max_length=48)
    config: str = Field(min_length=1, max_length=64000)
    port_map: dict[str, str] | None = Field(None, max_length=64)


class Example(BaseModel):
    id: str
    label: str


EXAMPLES = {
    "campus": "Meridian Campus · Baseline",
    "backup-route-removed": "Meridian Campus · Backup route removed",
    "ipv6": "IPv6 forwarding lab",
    "ospf": "Single-area OSPF lab",
    "service-dependency": "Service dependencies lab",
}


def example_topology(key: str) -> Topology:
    if key not in EXAMPLES:
        raise HTTPException(404, "Unknown example topology.")
    return Topology.model_validate_json(
        (ROOT / "examples" / f"{key}.json").read_bytes()
    )


def interactive_limit(topology: Topology) -> None:
    """Keep public CPU and memory consumption bounded for arbitrary lab input."""
    from .resilience import potential_exchanges

    rows = sum(len(d.interfaces) + len(d.routes) for d in topology.devices)
    if (
        len(topology.devices) > 64
        or rows > 256
        or len(topology.rules) > 128
        or len(topology.checks) > 64
        or len(getattr(topology, "dependencies", ())) > 64
        or potential_exchanges(topology) > 512
    ):
        raise HTTPException(
            422, "This topology exceeds interactive analysis limits. Use the CLI."
        )


def bounded_report(report: dict | BaseModel):
    """Return a readable error before exceeding the hosted response size."""
    payload = (
        report.model_dump(mode="json") if isinstance(report, BaseModel) else report
    )
    if len(json.dumps(payload, ensure_ascii=False).encode("utf-8")) > 3_500_000:
        raise HTTPException(
            422,
            "The analysis exceeds the browser response limit. Use the CLI for the full evidence.",
        )
    return report


def add_project(db: Session, name: str, topology: Topology) -> ProjectView:
    project = Project(name=name)
    db.add(project)
    db.flush()
    baseline = Snapshot(
        project_id=project.id,
        name="Baseline",
        topology=topology.model_dump(mode="json"),
    )
    db.add(baseline)
    db.flush()
    return ProjectView(
        id=project.id, created_at=project.created_at, name=name, latest_id=baseline.id
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    # A Vercel invocation must not depend on a persistent shared filesystem.
    # A fresh database is safe here because the public fixture is read-only.
    temporary_db = (
        TemporaryDirectory(prefix="routeproof-demo-")
        if app.state.serverless_demo
        else None
    )
    engine = make_engine(
        f"sqlite:///{Path(temporary_db.name, 'campus.db').as_posix()}"
        if temporary_db
        else None
    )
    app.state.engine = engine
    try:
        if temporary_db:
            Base.metadata.create_all(engine)
        with Session(engine) as db:
            if db.scalar(select(Project.id).limit(1)) is None:
                sample = Topology.model_validate_json(
                    (ROOT / "examples/campus.json").read_bytes()
                )
                try:
                    project = add_project(db, "Meridian Campus", sample)
                    if app.state.public_demo:
                        for name, fault in (
                            (
                                "Primary cable outage",
                                Failure(kind="link", target="Primary"),
                            ),
                            (
                                "Transit VLAN mismatch",
                                Failure(kind="vlan", target="core:primary"),
                            ),
                        ):
                            db.add(
                                Snapshot(
                                    project_id=project.id,
                                    parent_id=project.latest_id,
                                    name=name,
                                    topology=simulate(sample, fault).model_dump(
                                        mode="json"
                                    ),
                                )
                            )
                        db.add(
                            Snapshot(
                                project_id=project.id,
                                parent_id=project.latest_id,
                                name="Backup route removed",
                                topology=example_topology(
                                    "backup-route-removed"
                                ).model_dump(mode="json"),
                            )
                        )
                    db.commit()
                    log.info("Created Meridian Campus baseline")
                except IntegrityError:
                    # Concurrent workers may have observed the same empty database.
                    db.rollback()
                    if not db.scalar(
                        select(Project.id).where(Project.name == "Meridian Campus")
                    ):
                        raise
        yield
    finally:
        engine.dispose()
        if temporary_db:
            temporary_db.cleanup()


app = FastAPI(
    title="RouteProof",
    version=__version__,
    description="Validate synthetic network changes, forwarding, intent and resilience.",
    lifespan=lifespan,
)
app.add_middleware(JSONWrites)
app.state.serverless_demo = os.getenv("VERCEL") == "1"
app.state.public_demo = (
    app.state.serverless_demo or os.getenv("ROUTEPROOF_PUBLIC_DEMO") == "1"
)
allowed_hosts = ["localhost", "127.0.0.1"]
render_host = os.getenv("RENDER_EXTERNAL_HOSTNAME", "")
if app.state.public_demo and re.fullmatch(r"[a-z0-9-]+\.onrender\.com", render_host):
    allowed_hosts.append(render_host)
if app.state.serverless_demo:
    for hostname in (
        os.getenv("VERCEL_URL", ""),
        os.getenv("VERCEL_PROJECT_PRODUCTION_URL", ""),
    ):
        if re.fullmatch(r"[a-z0-9-]+\.vercel\.app", hostname):
            allowed_hosts.append(hostname)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)
api = APIRouter(
    prefix="/api",
    responses={
        404: {"model": Error, "description": "Record missing"},
        409: {"model": Error, "description": "Project name or ownership conflict"},
        422: {"model": Error, "description": "Invalid input or failure target"},
        503: {"model": Error, "description": "Database unavailable"},
    },
)
WRITE_ERRORS = {
    413: {"model": Error, "description": "Request exceeds 2 MiB"},
    415: {"model": Error, "description": "Only application/json writes are accepted"},
}
PERSIST_ERRORS = {
    **WRITE_ERRORS,
    403: {"model": Error, "description": "Public demo cannot save shared records"},
}


@app.exception_handler(RequestValidationError)
async def validation_error(_request: Request, exc: RequestValidationError):
    messages = []
    for error in exc.errors()[:5]:
        path = ".".join(map(str, error["loc"]))
        messages.append(f"{path} — {error['msg']}")
    return JSONResponse(status_code=422, content={"detail": " | ".join(messages)})


@app.exception_handler(SQLAlchemyError)
async def database_error(_request: Request, exc: SQLAlchemyError):
    log.error("Database operation failed (%s)", type(exc).__name__)
    return JSONResponse(status_code=503, content={"detail": "Database unavailable."})


def session(request: Request) -> Iterator[Session]:
    # Closing an uncommitted session rolls back the whole request.
    with Session(request.app.state.engine, expire_on_commit=False) as db:
        yield db


Database = Annotated[Session, Depends(session)]


class Pagination:
    def __init__(
        self,
        limit: Annotated[int, Query(ge=1, le=100)] = 50,
        offset: Annotated[int, Query(ge=0, le=2147483647)] = 0,
    ):
        self.limit = limit
        self.offset = offset

    def read(self, db, query):
        count = select(func.count()).select_from(query.order_by(None).subquery())
        return {
            "total": db.scalar(count),
            "items": db.execute(query.limit(self.limit).offset(self.offset))
            .mappings()
            .all(),
        }


Paging = Annotated[Pagination, Depends()]


def lookup(db: Session, model: type[T], key: int) -> T:
    row = db.get(model, key)
    if row is None:
        raise HTTPException(404, f"{model.__name__} {key} does not exist.")
    return row


def owned_snapshot(db: Session, key: int, project_id: int) -> Snapshot:
    row = lookup(db, Snapshot, key)
    if row.project_id != project_id:
        raise HTTPException(409, "Select snapshots from the same project.")
    return row


def details(row: Snapshot) -> SnapshotView:
    topology = Topology.model_validate(row.topology)
    return SnapshotView(
        **SnapshotSummary.model_validate(row).model_dump(),
        topology=topology,
        analysis=evaluate(topology),
    )


@api.get("/health", tags=["System"])
def health(db: Database) -> dict[str, str]:
    """Check connectivity to the migrated project table."""
    db.scalar(select(Project.id).limit(1))
    return {"status": "ok"}


@api.get("/capabilities", tags=["System"])
def capabilities(request: Request) -> Capabilities:
    """Tell the dashboard whether reports can be saved on the server."""
    return Capabilities(public_demo=request.app.state.public_demo)


@api.get("/examples", tags=["Examples"])
def examples() -> list[Example]:
    """List bundled synthetic labs suitable for browser previews."""
    return [Example(id=key, label=label) for key, label in EXAMPLES.items()]


@api.get("/examples/{key}", tags=["Examples"])
def load_example(key: str) -> Topology:
    """Read a known bundled fixture. Arbitrary paths are never accepted."""
    return example_topology(key)


@api.post("/topology/evaluate", tags=["Change validation"], responses=WRITE_ERRORS)
def evaluate_topology(body: Topology) -> Analysis:
    """Evaluate an unsaved topology without modifying shared data."""
    interactive_limit(body)
    return bounded_report(Analysis.model_validate(evaluate(body)))


@api.post("/topology/simulate", tags=["Change validation"], responses=WRITE_ERRORS)
def simulate_topology(body: MultiFaultInput) -> Preview:
    """Apply multiple explicit faults to a single validated topology."""
    from .resilience import apply_failures

    interactive_limit(body.topology)
    try:
        topology = (
            apply_failures(body.topology, body.failures)
            if body.failures
            else body.topology
        )
        return bounded_report(
            Preview(topology=topology, report=compare(body.topology, topology))
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@api.post("/topology/import-cisco", tags=["Change validation"], responses=WRITE_ERRORS)
def import_cisco(body: CiscoInput) -> Preview:
    """Parse a supported Cisco IOS subset into an existing synthetic topology."""
    from .importer import import_configuration

    interactive_limit(body.topology)
    try:
        topology = import_configuration(
            body.topology, body.device, body.config, body.port_map
        )
        interactive_limit(topology)
        return bounded_report(
            Preview(topology=topology, report=compare(body.topology, topology))
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@api.post(
    "/change-gate",
    tags=["Change validation"],
    responses=WRITE_ERRORS,
    response_model_exclude_none=True,
)
def change_gate(body: GateInput) -> GateReport:
    """Compare identical failures and test correction candidates without writes."""
    from .resilience import resilience_compare

    interactive_limit(body.before)
    interactive_limit(body.after)
    if any(
        len(t.devices) > 32 or len(t.checks) > 24 for t in (body.before, body.after)
    ):
        raise HTTPException(
            422,
            "The change gate supports up to 32 devices and 24 checks per topology in the browser. Use the CLI for larger comparisons.",
        )
    try:
        report = resilience_compare(
            body.before,
            body.after,
            max_faults=body.max_faults,
            max_exchange_budget=150_000,
            max_seconds=20,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return GateReport.model_validate(bounded_report(report))


@api.post("/change-gate/scenario", tags=["Change validation"], responses=WRITE_ERRORS)
def replay_gate_scenario(body: GateScenarioInput) -> Preview:
    """Inspect a differential fault scenario by exact component identity."""
    from .resilience import Fault, impaired, inventory

    interactive_limit(body.before)
    interactive_limit(body.after)
    faults = tuple(
        Fault(f.kind, f.target, tuple(sorted(f.attachments or []))) for f in body.faults
    )
    known = inventory(body.before) | inventory(body.after)
    if len(set(faults)) != len(faults) or any(fault not in known for fault in faults):
        raise HTTPException(422, "Unknown or duplicate differential fault identity.")
    if len(faults) == 2 and any(
        f.kind not in {"link", "router", "switch"} for f in faults
    ):
        raise HTTPException(
            422, "Paired gate scenarios contain only link, router or switch outages."
        )
    before, after = impaired(body.before, faults), impaired(body.after, faults)
    return bounded_report(Preview(topology=after, report=compare(before, after)))


def require_writable_lab(request: Request) -> None:
    if request.app.state.public_demo:
        raise HTTPException(403, "The public demo does not save shared records.")


@api.get("/projects", tags=["Projects"])
def projects(db: Database, page: Paging) -> Page[ProjectView]:
    """List projects with the highest snapshot ID in each history."""
    latest = select(func.max(Snapshot.id)).where(Snapshot.project_id == Project.id)
    query = select(
        Project.id,
        Project.name,
        Project.created_at,
        latest.scalar_subquery().label("latest_id"),
    ).order_by(Project.id.desc())
    return page.read(db, query)


@api.post(
    "/projects",
    status_code=201,
    tags=["Projects"],
    responses=PERSIST_ERRORS,
    dependencies=[Depends(require_writable_lab)],
)
def create_project(body: ProjectInput, db: Database) -> ProjectView:
    """Create a project with its initial baseline in one transaction."""
    try:
        project = add_project(db, body.name, body.topology)
        db.commit()
    except IntegrityError as exc:
        raise HTTPException(409, "A project with that name already exists.") from exc
    log.info("Created project %d with baseline %d", project.id, project.latest_id)
    return project


@api.get("/projects/{project_id}/snapshots", tags=["Snapshots"])
def snapshots(project_id: Key, db: Database, page: Paging) -> Page[SnapshotSummary]:
    """List snapshot metadata in descending ID order."""
    lookup(db, Project, project_id)
    query = (
        select(
            Snapshot.id,
            Snapshot.created_at,
            Snapshot.name,
            Snapshot.project_id,
            Snapshot.parent_id,
        )
        .where(Snapshot.project_id == project_id)
        .order_by(Snapshot.id.desc())
    )
    return page.read(db, query)


@api.post(
    "/projects/{project_id}/snapshots",
    status_code=201,
    tags=["Snapshots"],
    responses=PERSIST_ERRORS,
    dependencies=[Depends(require_writable_lab)],
)
def save_snapshot(project_id: Key, body: SnapshotInput, db: Database) -> SnapshotView:
    """Append a snapshot. A previous version can have multiple children."""
    lookup(db, Project, project_id)
    owned_snapshot(db, body.parent_id, project_id)
    row = Snapshot(project_id=project_id, **body.model_dump(mode="json"))
    db.add(row)
    db.flush()
    response = details(row)
    db.commit()
    log.info("Saved snapshot %d under %d", row.id, row.parent_id)
    return response


@api.get("/snapshots/{snapshot_id}", tags=["Snapshots"])
def snapshot(snapshot_id: Key, db: Database) -> SnapshotView:
    """Evaluate a stored topology with the current analysis engine."""
    return details(lookup(db, Snapshot, snapshot_id))


def preview(db: Session, before: int, after: int) -> Preview:
    base = lookup(db, Snapshot, before)
    candidate = owned_snapshot(db, after, base.project_id)
    topology = Topology.model_validate(candidate.topology)
    return Preview(
        topology=topology,
        report=compare(Topology.model_validate(base.topology), topology),
    )


@api.get("/compare", tags=["Snapshots"])
def compare_snapshots(before: Key, after: Key, db: Database) -> Comparison:
    """Compare two saved versions in one project without changing either."""
    return preview(db, before, after).report


@api.get("/snapshots/{snapshot_id}/rollback", tags=["Snapshots"])
def rollback(snapshot_id: Key, target: Key, db: Database) -> Preview:
    """Preview restoring a target version. No history is written."""
    return preview(db, snapshot_id, target)


@api.get("/snapshots/{snapshot_id}/rehearsal", tags=["Simulations"])
def preview_rehearsal(snapshot_id: Key, db: Database) -> Rehearsal:
    """Rank individual faults against the same saved baseline without writes."""
    topology = Topology.model_validate(lookup(db, Snapshot, snapshot_id).topology)
    max_scenarios = 128
    # Preserve the CLI for bigger jobs. Bound both the repeated analysis work
    # and the total topology size, including inactive configurations.
    rows = sum(len(d.interfaces) + len(d.routes) for d in topology.devices)
    if rows > 256 or len(topology.rules) > 128 or len(topology.checks) > 64:
        raise HTTPException(
            422, "This snapshot exceeds the interactive rehearsal limit. Use the CLI."
        )
    failures = list(islice(scenarios(topology), max_scenarios + 1))
    if len(failures) > max_scenarios:
        raise HTTPException(
            422, "This snapshot has more than 128 eligible faults. Use the CLI."
        )
    return Rehearsal.model_validate(rehearse(topology, failures))


def trial(snapshot_id: int, body: Failure, db: Session) -> Preview:
    base = Topology.model_validate(lookup(db, Snapshot, snapshot_id).topology)
    try:
        changed = simulate(base, body)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return Preview(topology=changed, report=compare(base, changed))


@api.post(
    "/snapshots/{snapshot_id}/simulate-preview",
    tags=["Simulations"],
    responses=WRITE_ERRORS,
)
def preview_simulation(snapshot_id: Key, body: Failure, db: Database) -> Preview:
    """Evaluate a fault without saving it to shared history."""
    return trial(snapshot_id, body, db)


@api.post(
    "/snapshots/{snapshot_id}/simulate",
    status_code=201,
    tags=["Simulations"],
    responses=PERSIST_ERRORS,
    dependencies=[Depends(require_writable_lab)],
)
def run_simulation(snapshot_id: Key, body: Failure, db: Database) -> RunView:
    """Apply a fault to a copy. Save its outcome and report atomically."""
    result = trial(snapshot_id, body, db)
    row = Simulation(
        snapshot_id=snapshot_id,
        failure=body.model_dump(mode="json"),
        topology=result.topology.model_dump(mode="json"),
    )
    db.add(row)
    db.flush()
    db.add(Report(simulation_id=row.id, result=result.report.model_dump(mode="json")))
    db.commit()
    log.info("Saved %s simulation %d on snapshot %d", body.kind, row.id, snapshot_id)
    return RunView(
        **RunSummary.model_validate(row).model_dump(),
        topology=result.topology,
        report=result.report,
    )


@api.get("/projects/{project_id}/simulations", tags=["Simulations"])
def simulations(project_id: Key, db: Database, page: Paging) -> Page[RunSummary]:
    """List simulation metadata for every branch of a project."""
    lookup(db, Project, project_id)
    query = (
        select(
            Simulation.id,
            Simulation.created_at,
            Simulation.snapshot_id,
            Simulation.failure,
        )
        .join(Snapshot, Simulation.snapshot_id == Snapshot.id)
        .where(Snapshot.project_id == project_id)
        .order_by(Simulation.id.desc())
    )
    return page.read(db, query)


@api.get("/simulations/{simulation_id}", tags=["Simulations"])
def simulation(simulation_id: Key, db: Database) -> RunView:
    """Read the original saved outcome and report without rerunning the engine."""
    row = lookup(db, Simulation, simulation_id)
    report = lookup(db, Report, simulation_id)
    return RunView(
        **RunSummary.model_validate(row).model_dump(),
        topology=row.topology,
        report=report.result,
    )


app.include_router(api)
dist = ROOT / "web/dist"
if (dist / "index.html").is_file():
    app.mount("/", StaticFiles(directory=dist, html=True), name="dashboard")
