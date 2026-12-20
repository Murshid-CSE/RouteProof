"""HTTP, migration and storage tests. Each case gets an isolated database."""

import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import event, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from alembic import command
from routeproof.api import app
from routeproof.db import Report, Simulation, database_url, make_engine

ROOT = Path(__file__).resolve().parents[1]
DNS = {"kind": "dns", "target": "dns"}
LOCAL_URL = "http://127.0.0.1"


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    """Always override DATABASE_URL so tests never migrate the user's lab."""
    postgres = os.environ.get("TEST_DATABASE_URL")
    if not postgres:
        monkeypatch.setenv(
            "DATABASE_URL", f"sqlite:///{(tmp_path / 'lab.db').as_posix()}"
        )
        yield
        return

    monkeypatch.setenv("DATABASE_URL", postgres)
    url = make_url(database_url())
    assert url.get_backend_name() == "postgresql", (
        "TEST_DATABASE_URL requires PostgreSQL"
    )
    admin = make_engine()
    namespace = "rp_test_" + uuid4().hex
    with admin.begin() as conn:
        conn.execute(CreateSchema(namespace))
    try:
        # Restrict both migrations and HTTP sessions to the fresh test schema.
        local = url.update_query_dict({"options": "-csearch_path=" + namespace})
        monkeypatch.setenv("DATABASE_URL", local.render_as_string(hide_password=False))
        probe = make_engine()
        try:
            with probe.connect() as conn:
                assert conn.scalar(select(func.current_schema())) == namespace
        finally:
            probe.dispose()
        yield
    finally:
        with admin.begin() as conn:
            conn.execute(DropSchema(namespace, cascade=True))
        admin.dispose()


@pytest.fixture
def migrated(isolated_db):
    config = Config(str(ROOT / "alembic.ini"))
    command.upgrade(config, "head")
    return config


@pytest.fixture
def client(migrated):
    with TestClient(app, base_url=LOCAL_URL) as http:
        yield http


@pytest.fixture
def baseline(client):
    projects = client.get("/api/projects").json()
    assert projects["total"] == 1
    project = projects["items"][0]
    assert project["name"] == "Meridian Campus"
    return client.get(f"/api/snapshots/{project['latest_id']}").json()


def test_schema_upgrade_and_downgrade(migrated):
    command.check(migrated)
    command.downgrade(migrated, "base")
    command.upgrade(migrated, "head")
    command.check(migrated)


def test_seed_once_and_restore_saved_report(migrated):
    with TestClient(app, base_url=LOCAL_URL) as first:
        assert first.get("/api/health").json() == {"status": "ok"}
        project = first.get("/api/projects").json()["items"][0]
        saved = first.post(f"/api/snapshots/{project['latest_id']}/simulate", json=DNS)
        assert saved.status_code == 201
        run = saved.json()
        assert set(run["report"]["regressions"]) == {"lab-a-dns", "lab-b-dns"}
        assert run["report"]["diff"]
    with TestClient(app, base_url=LOCAL_URL) as second:
        assert second.get("/api/projects").json() == {"items": [project], "total": 1}
        assert second.get(f"/api/simulations/{run['id']}").json() == run


def test_openapi_describes_endpoints(client):
    schema = client.get("/openapi.json").json()
    assert "Topology" in schema["components"]["schemas"]
    assert "Failure" in schema["components"]["schemas"]
    post = schema["paths"]["/api/snapshots/{snapshot_id}/simulate"]["post"]
    assert {"201", "404", "422"} <= post["responses"].keys()


def test_compare_rollback_and_branch_history(client, baseline):
    first = baseline["id"]
    root = f"/api/projects/{baseline['project_id']}/snapshots"
    candidate = client.post(f"/api/snapshots/{first}/simulate", json=DNS).json()
    assert client.get(f"/api/snapshots/{first}").json() == baseline
    assert client.get(root).json()["total"] == 1
    changed = {"name": "No DNS", "parent_id": first, "topology": candidate["topology"]}
    response = client.post(root, json=changed)
    assert response.status_code == 201
    second = response.json()["id"]
    report = client.get(f"/api/compare?before={first}&after={second}").json()
    assert report == candidate["report"]
    assert report["before"] == baseline["analysis"]
    preview = client.get(f"/api/snapshots/{second}/rollback?target={first}").json()
    assert set(preview["report"]["recoveries"]) == set(report["regressions"])
    assert preview["topology"] == baseline["topology"]
    assert client.get(root).json()["total"] == 2
    branch = client.post(
        root, json={**changed, "name": "Branch", "topology": preview["topology"]}
    )
    assert branch.json()["parent_id"] == first
    history = client.get(root + "?limit=1&offset=1").json()
    assert history["total"] == 3 and history["items"][0]["id"] == second
    project = client.get("/api/projects").json()["items"][0]
    assert project["latest_id"] == branch.json()["id"]
    assert client.get(f"/api/snapshots/{second}").json() == response.json()


def test_project_boundaries_and_conflicts(client, baseline):
    body = {"name": "  New Lab  ", "topology": baseline["topology"]}
    created = client.post("/api/projects", json=body)
    assert created.status_code == 201
    project = created.json()
    assert project["name"] == "New Lab"
    assert (
        client.post("/api/projects", json={**body, "name": "New Lab"}).status_code
        == 409
    )
    assert client.get("/api/projects?limit=1").json() == {
        "items": [project],
        "total": 2,
    }
    first = baseline["id"]
    other = project["latest_id"]
    root = f"/api/projects/{project['id']}"
    rejected = client.post(root + "/snapshots", json={**body, "parent_id": first})
    assert rejected.status_code == 409
    assert client.get(root + "/snapshots").json()["total"] == 1
    assert client.get(f"/api/compare?before={first}&after={other}").status_code == 409
    assert (
        client.get(f"/api/snapshots/{first}/rollback?target={other}").status_code == 409
    )
    assert client.post(f"/api/snapshots/{first}/simulate", json=DNS).status_code == 201
    assert client.get(root + "/simulations").json() == {"total": 0, "items": []}


def test_paginate_simulations(client, baseline):
    path = f"/api/snapshots/{baseline['id']}/simulate"
    runs = [client.post(path, json=DNS).json() for _ in range(2)]
    root = f"/api/projects/{baseline['project_id']}/simulations"
    page = client.get(root + "?limit=1").json()
    assert page["total"] == 2 and page["items"][0]["id"] == runs[-1]["id"]
    assert "topology" not in page["items"][0]
    assert client.get(root + "?offset=2").json() == {"items": [], "total": 2}


def test_report_write_error_rolls_back_simulation(client, baseline):
    def fail_insert(*_args):
        raise SQLAlchemyError("forced report storage error")

    event.listen(Report, "before_insert", fail_insert)
    try:
        response = client.post(f"/api/snapshots/{baseline['id']}/simulate", json=DNS)
    finally:
        event.remove(Report, "before_insert", fail_insert)
    assert response.status_code == 503
    assert "forced" not in response.text
    with Session(app.state.engine) as db:
        for table in (Simulation, Report):
            assert db.scalar(select(func.count()).select_from(table)) == 0


def test_validation_errors_and_missing_resources(client, baseline):
    for url in (
        "/api/projects?limit=101",
        "/api/projects?offset=-1",
        "/api/snapshots/0",
    ):
        assert client.get(url).status_code == 422
    for url in (
        "/api/snapshots/999",
        "/api/projects/999/snapshots",
        "/api/simulations/999",
    ):
        assert client.get(url).status_code == 404
    bad = baseline["topology"]
    bad["links"][0]["a"] = "typo:missing"
    rejected = client.post("/api/projects", json={"name": "Invalid", "topology": bad})
    assert rejected.status_code == 422
    assert "link" in rejected.json()["detail"].lower()
    simulate = f"/api/snapshots/{baseline['id']}/simulate"
    for failure in (
        {"kind": "router", "target": "missing"},
        {"kind": "unknown", "target": "dns"},
    ):
        response = client.post(simulate, json=failure)
        assert response.status_code == 422 and response.json()["detail"]
    assert (
        client.get(f"/api/projects/{baseline['project_id']}/simulations").json()[
            "total"
        ]
        == 0
    )


def test_rehearsal_ranks_faults_and_writes_no_history(client, baseline):
    root = f"/api/snapshots/{baseline['id']}"
    report = client.get(root + "/rehearsal").json()
    assert report["passed"] == report["checks"] == 7
    rows = report["scenarios"]
    assert len(rows) == 64
    assert len(rows[0]["regressions"]) == 7
    primary = next(
        row for row in rows if row["failure"] == {"kind": "link", "target": "Primary"}
    )
    assert primary["regressions"] == [] and len(primary["rerouted"]) == 5
    assert (
        client.get(f"/api/projects/{baseline['project_id']}/simulations").json()[
            "total"
        ]
        == 0
    )

    saved = client.post(root + "/simulate", json=DNS).json()
    path = f"/api/simulations/{saved['id']}"
    assert saved["report"]["engine_version"] == report["engine_version"]
    with Session(app.state.engine) as db:
        legacy = db.get(Report, saved["id"])
        payload = {
            k: v for k, v in legacy.result.items() if k != "engine_version"
        }
        for side in ("before", "after"):
            for row in payload[side]["checks"]:
                for field in ("forward_reason", "reverse_reason", "dependency_paths"):
                    row.pop(field, None)
        legacy.result = payload
        db.commit()
    old = client.get(path).json()["report"]
    assert old["engine_version"] is None
    assert old["after"]["checks"][0]["forward_reason"] is None
    assert old["after"]["checks"][0]["dependency_paths"] == []


def test_oversized_or_non_json_writes_are_rejected(client, baseline):
    from routeproof.http import MAX_JSON_BYTES

    path = f"/api/snapshots/{baseline['id']}/simulate"
    assert (
        client.get("/api/health", headers={"Host": "example.invalid"}).status_code
        == 400
    )
    rejected = client.post(
        path,
        content=b"x" * (MAX_JSON_BYTES + 1),
        headers={"Content-Type": "application/json"},
    )
    assert rejected.status_code == 413
    assert client.post(path, content='{"kind":"dns","target":"dns"}').status_code == 415
    assert client.post(path, json=DNS).status_code == 201


def test_public_demo_allows_previews_without_shared_writes(migrated, monkeypatch):
    monkeypatch.setitem(app.state._state, "public_demo", True)
    with TestClient(app, base_url=LOCAL_URL) as http:
        assert http.get("/api/capabilities").json() == {"public_demo": True}
        project = http.get("/api/projects").json()["items"][0]
        root = f"/api/projects/{project['id']}"
        versions = http.get(root + "/snapshots").json()["items"]
        assert {v["name"] for v in versions} == {
            "Baseline",
            "Primary cable outage",
            "Transit VLAN mismatch",
            "Backup route removed",
        }
        base_id = next(v["id"] for v in versions if v["parent_id"] is None)
        baseline = http.get(f"/api/snapshots/{base_id}").json()
        assert all(check["passed"] for check in baseline["analysis"]["checks"])
        path = f"/api/snapshots/{base_id}"
        trial = http.post(path + "/simulate-preview", json=DNS)
        assert trial.status_code == 200
        assert len(trial.json()["report"]["regressions"]) == 2
        assert http.post(path + "/simulate", json=DNS).status_code == 403
        body = {"name": "Keep separate", "topology": baseline["topology"]}
        assert http.post("/api/projects", json=body).status_code == 403
        assert (
            http.post(
                root + "/snapshots", json={**body, "parent_id": base_id}
            ).status_code
            == 403
        )
        assert http.get(root + "/simulations").json()["total"] == 0
        assert http.get("/api/projects").json()["total"] == 1
        assert http.get(root + "/snapshots").json()["total"] == 4


def test_serverless_demo_seeds_each_instance_without_a_database(monkeypatch):
    monkeypatch.setitem(app.state._state, "public_demo", True)
    monkeypatch.setitem(app.state._state, "serverless_demo", True)
    # The Vercel demo must not require a configured database or migrations.
    monkeypatch.setenv("DATABASE_URL", "invalid://")
    for _ in range(2):
        with TestClient(app, base_url=LOCAL_URL) as http:
            assert http.get("/api/health").json() == {"status": "ok"}
            project = http.get("/api/projects").json()["items"][0]
            assert project["id"] == 1
            assert http.get("/api/projects/1/snapshots").json()["total"] == 4
            trial = http.post("/api/snapshots/1/simulate-preview", json=DNS)
            assert trial.status_code == 200
            assert len(trial.json()["report"]["regressions"]) == 2
            assert http.post("/api/snapshots/1/simulate", json=DNS).status_code == 403


def test_change_gate_and_correction_previews_are_available_publicly(
    migrated, monkeypatch
):
    monkeypatch.setitem(app.state._state, "public_demo", True)
    with TestClient(app, base_url=LOCAL_URL) as http:
        base = http.get("/api/examples/campus").json()
        candidate = http.get("/api/examples/backup-route-removed").json()
        response = http.post(
            "/api/change-gate", json={"before": base, "after": candidate}
        )
        assert response.status_code == 200, response.text
        gate = response.json()
        assert gate["decision"] == "BLOCK"
        nominal = next(row for row in gate["scenarios"] if not row["faults"])
        assert nominal["before"]["passed"] == nominal["after"]["passed"] == 7
        primary = next(
            row
            for row in gate["scenarios"]
            if len(row["faults"]) == 1 and row["faults"][0]["target"] == "Primary"
        )
        assert primary["after"]["passed"] == 3
        assert set(primary["regressions"]) == {
            "lab-a-exam",
            "lab-a-dns",
            "lab-b-exam",
            "lab-b-dns",
        }
        assert gate["corrections"]
        replay = http.post(
            "/api/change-gate/scenario",
            json={"before": base, "after": candidate, "faults": primary["faults"]},
        )
        assert replay.status_code == 200
        assert replay.json()["report"]["regressions"] == primary["regressions"]
        unknown = http.post(
            "/api/change-gate/scenario",
            json={
                "before": base,
                "after": candidate,
                "faults": [{"kind": "link", "target": "Primary"}],
            },
        )
        assert unknown.status_code == 422
        interface = next(
            row["faults"][0]
            for row in gate["scenarios"]
            if row["faults"] and row["faults"][0]["kind"] == "interface"
        )
        invalid_pair = http.post(
            "/api/change-gate/scenario",
            json={
                "before": base,
                "after": candidate,
                "faults": [primary["faults"][0], interface],
            },
        )
        assert invalid_pair.status_code == 422
        assert "Paired gate scenarios" in invalid_pair.json()["detail"]
        corrected = http.post(
            "/api/change-gate",
            json={"before": base, "after": gate["corrections"][0]["topology"]},
        )
        assert corrected.status_code == 200
        # Existing single points of failure still merit a warning.
        assert corrected.json()["decision"] == "WARNING"
        assert not any(row["regressions"] for row in corrected.json()["scenarios"])
        assert http.get("/api/projects/1/snapshots").json()["total"] == 4
        assert http.get("/api/projects/1/simulations").json()["total"] == 0


def test_v2_examples_and_unsaved_preview_endpoints(client):
    examples = client.get("/api/examples").json()
    assert len(examples) == 5
    for example in examples:
        data = client.get(f"/api/examples/{example['id']}")
        assert data.status_code == 200
        assert (
            client.post("/api/topology/evaluate", json=data.json()).status_code == 200
        )
    assert client.get("/api/examples/unknown").status_code == 404
    base = client.get("/api/examples/campus").json()
    failures = [
        {"kind": "link", "target": "Primary"},
        {"kind": "link", "target": "Backup"},
    ]
    response = client.post(
        "/api/topology/simulate", json={"topology": base, "failures": failures}
    )
    assert response.status_code == 200, response.text
    assert len(response.json()["report"]["regressions"]) == 5
    rejected = client.post(
        "/api/topology/simulate", json={"topology": base, "failures": [failures[0]] * 2}
    )
    assert rejected.status_code == 422
    config = (ROOT / "examples/core-ios.txt").read_text(encoding="utf-8")
    imported = client.post(
        "/api/topology/import-cisco",
        json={
            "topology": base,
            "device": "core",
            "config": config,
            "port_map": {
                "GigabitEthernet0/0": "lan30",
                "GigabitEthernet0/1": "primary",
                "GigabitEthernet0/2": "standby",
            },
        },
    )
    assert imported.status_code == 200, imported.text
    assert not imported.json()["report"]["regressions"]
    rejected = client.post(
        "/api/topology/import-cisco",
        json={"topology": base, "device": "core", "config": "unrecognized command"},
    )
    assert rejected.status_code == 422
    assert client.get("/api/projects/1/snapshots").json()["total"] == 1
