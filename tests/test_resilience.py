from pathlib import Path

import pytest

from routeproof.engine import evaluate
from routeproof.gate import main
from routeproof.models import Failure, Topology
from routeproof.resilience import (
    apply_failures,
    impaired,
    resilience_compare,
    shared_scenarios,
)


@pytest.fixture
def campus():
    return Topology.model_validate_json(Path("examples/campus.json").read_bytes())


@pytest.fixture
def proposal():
    return Topology.model_validate_json(
        Path("examples/backup-route-removed.json").read_bytes()
    )


def test_hidden_redundancy_regression_and_verified_correction(campus, proposal):
    original = campus.model_dump(mode="json")
    proposed = proposal.model_dump(mode="json")
    result = resilience_compare(campus, proposal, max_faults=2)
    assert result["decision"] == "BLOCK"
    assert len(result["scenarios"]) == 160
    assert result["scenarios"][0]["before"]["passed"] == 7
    assert result["scenarios"][0]["after"]["passed"] == 7
    primary = next(
        row
        for row in result["scenarios"]
        if len(row["faults"]) == 1 and row["faults"][0]["target"] == "Primary"
    )
    assert primary["before"] == {"passed": 7, "total": 7, "components": 1}
    assert primary["after"] == {"passed": 3, "total": 7, "components": 1}
    assert primary["regressions"] == [
        "lab-a-dns",
        "lab-a-exam",
        "lab-b-dns",
        "lab-b-exam",
    ]
    assert all("Return path failed." in row["reason"] for row in primary["issues"])
    paired = next(
        row
        for row in result["scenarios"]
        if {f["target"] for f in row["faults"]} == {"Primary", "Backup"}
    )
    assert paired["regressions"] == []
    assert paired["before"]["passed"] == paired["after"]["passed"] == 2
    fix = result["corrections"][0]
    assert "10.42.10.0/24 via 10.42.91.1" in fix["label"]
    assert fix["remaining_regressions"] == 0
    corrected = Topology.model_validate(fix["topology"])
    retest = resilience_compare(campus, corrected, max_faults=2, max_corrections=0)
    assert retest["decision"] == "WARNING"  # Known faults in both versions.
    assert all(not row["regressions"] for row in retest["scenarios"])
    assert original == campus.model_dump(mode="json")
    assert proposed == proposal.model_dump(mode="json")


def test_gate_blocks_removal_of_required_isolation_check(campus):
    after = campus.model_copy(deep=True)
    after.checks = [c for c in after.checks if c.id != "lab-a-records"]
    report = resilience_compare(campus, after)
    assert report["decision"] == "BLOCK"
    assert report["scenarios"][0]["removed"] == ["lab-a-records"]
    assert report["corrections"]
    assert report["corrections"][0]["remaining_regressions"] == 0


def test_gate_never_proposes_deleting_failed_candidate_check(campus):
    after = campus.model_copy(deep=True)
    extra = after.checks[0].model_copy(
        update={"id": "new-service", "service": "mail"},
    )
    after.checks.append(extra)
    report = resilience_compare(campus, after)
    assert report["decision"] == "BLOCK"
    assert report["scenarios"][0]["added"] == ["new-service"]
    assert report["corrections"] == []


def test_gate_does_not_block_existing_failure_by_fault_alone(campus):
    report = resilience_compare(campus, campus)
    assert report["decision"] == "WARNING"
    assert all(not row["regressions"] for row in report["scenarios"])
    assert report["corrections"] == []
    after = campus.model_copy(deep=True)
    after.rules.clear()
    exposure = resilience_compare(campus, after, max_corrections=0)
    assert exposure["decision"] == "BLOCK"
    assert exposure["scenarios"][0]["regressions"] == ["lab-a-records", "lab-b-records"]


def test_empty_requirements_are_a_block(campus):
    after = campus.model_copy(deep=True)
    after.checks.clear()
    result = resilience_compare(after, after, max_corrections=0)
    assert result["decision"] == "BLOCK"
    assert any("no declared requirements" in reason for reason in result["reasons"])


def test_interactive_budget_rejects_before_evaluation(campus, monkeypatch):
    def should_not_run(*args, **kwargs):
        pytest.fail("An over-budget gate must be rejected before evaluation")

    monkeypatch.setattr("routeproof.resilience.evaluate", should_not_run)
    with pytest.raises(ValueError, match="exchange budget"):
        resilience_compare(campus, campus, max_exchange_budget=1)


def test_interactive_deadline_aborts_without_partial_decision(campus, monkeypatch):
    ticks = iter([0.0, 21.0])
    monkeypatch.setattr("routeproof.resilience.monotonic", lambda: next(ticks))
    with pytest.raises(ValueError, match="time budget"):
        resilience_compare(campus, campus, max_seconds=20)


def test_removing_service_dependency_blocks_and_can_be_corrected():
    before = Topology.model_validate_json(
        Path("examples/service-dependency.json").read_bytes()
    )
    after = before.model_copy(deep=True)
    after.dependencies.clear()
    result = resilience_compare(before, after)
    assert result["decision"] == "BLOCK"
    assert any("Required dependency removed" in reason for reason in result["reasons"])
    assert len([row for row in result["scenarios"] if row["blocking"]]) == 1
    assert result["scenarios"][0]["blocking"] == [
        "dependency: exam/https requires dns/dns"
    ]
    assert result["corrections"]
    corrected = Topology.model_validate(result["corrections"][0]["topology"])
    assert corrected.dependencies == before.dependencies
    assert resilience_compare(before, corrected)["decision"] == "WARNING"


def test_gate_can_pass_every_declared_scenario():
    # An isolation intent with a source-level deny remains enforced through
    # the modeled router, link, interface and DNS outages.
    data = Topology.model_validate_json(
        Path("tests/fixtures/routed.json").read_bytes()
    ).model_dump(mode="json")
    data["checks"][0]["expect"] = "deny"
    data["rules"] = [{"at": "pc", "action": "deny"}]
    base = Topology.model_validate(data)
    assert resilience_compare(base, base, max_faults=2)["decision"] == "PASS"


def test_rewired_cable_id_is_distinct_scenario(campus):
    after = campus.model_copy(deep=True)
    primary = next(link for link in after.links if link.id == "Primary")
    standby = next(link for link in after.links if link.id == "Backup")
    primary.id, standby.id = standby.id, primary.id
    cases = shared_scenarios(campus, after)
    alternatives = [
        case for case in cases if len(case) == 1 and case[0].target == "Primary"
    ]
    assert len(alternatives) == 2
    for case in alternatives:
        matching = tuple(sorted((standby.a, standby.b))) == case[0].attachments
        changed = impaired(after, case)
        target = next(link for link in changed.links if link.id == "Primary")
        assert target.up is not matching
    with pytest.raises(ValueError, match="More than"):
        shared_scenarios(campus, campus, max_faults=2, max_scenarios=50)


def test_explicit_multi_failure_removes_original_route_indices(campus):
    core = next(device for device in campus.devices if device.id == "core")
    faults = [
        Failure(kind="route", target="core:0"),
        Failure(kind="route", target="core:2"),
        Failure(kind="link", target="Primary"),
    ]
    one = apply_failures(campus, faults)
    two = apply_failures(campus, reversed(faults))
    assert one == two
    assert next(d for d in one.devices if d.id == "core").routes == [
        core.routes[1],
        core.routes[3],
    ]
    assert len(core.routes) == 4
    assert evaluate(one) == evaluate(two)
    with pytest.raises(ValueError, match="Duplicate"):
        apply_failures(campus, [faults[0], faults[0]])
    with pytest.raises(ValueError, match="target"):
        apply_failures(campus, [faults[0], Failure(kind="route", target="core:99")])


def test_cli_exit_codes_and_report(tmp_path, campus, proposal, capsys):
    baseline = tmp_path / "baseline.json"
    candidate = tmp_path / "candidate.json"
    output = tmp_path / "evidence.json"
    baseline.write_text(campus.model_dump_json(), encoding="utf-8")
    candidate.write_text(proposal.model_dump_json(), encoding="utf-8")
    assert (
        main([str(baseline), str(candidate), "--output", str(output), "--summary"]) == 1
    )
    assert "BLOCK" in capsys.readouterr().out
    assert '"decision": "BLOCK"' in output.read_text(encoding="utf-8")
    assert main([str(baseline), str(baseline), "--output", str(output)]) == 0
    assert (
        main([str(baseline), str(baseline), "--strict", "--output", str(output)]) == 1
    )
    assert main([str(baseline), str(tmp_path / "missing.json")]) == 2
