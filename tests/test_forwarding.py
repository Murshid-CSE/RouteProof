from pathlib import Path

import pytest
from pydantic import ValidationError

from routeproof.engine import compare, evaluate, simulate
from routeproof.models import Failure, Route, Rule, Topology

ROOT = Path(__file__).resolve().parents[1]


def read(path="tests/fixtures/routed.json"):
    return Topology.model_validate_json((ROOT / path).read_bytes())


def result(topology):
    return evaluate(topology)["checks"][0]


def fail(t, kind, target):
    return simulate(t, Failure(kind=kind, target=target))


def test_independent_three_device_fixture():
    row = result(read())
    assert row["passed"]
    assert row["forward"] == ["pc", "r", "srv"]
    assert row["reverse"] == ["srv", "r", "pc"]
    assert row["reverse_links"] == ["B", "A"]


@pytest.mark.parametrize(
    "kind,target,reason",
    [
        ("router", "r", "Device r is down"),
        ("link", "B", "Link B is down"),
        ("route", "srv:0", "Return path failed"),
        ("vlan", "pc:nic", "VLAN mismatch"),
        ("subnet", "pc:nic", "Invalid next hop"),
        ("dns", "srv", "DNS is unavailable"),
    ],
)
def test_fault_does_not_mutate_baseline(kind, target, reason):
    base = read()
    broken = fail(base, kind, target)
    row = result(broken)
    assert not row["passed"] and reason in row["reason"] and row["fix"]
    assert base == read()
    assert compare(base, broken)["regressions"] == ["q"]
    assert compare(broken, base)["recoveries"] == ["q"]


def test_rules_first_match_and_direction():
    t = read()
    t.rules = [Rule(at="r", source="198.51.100.0/24", action="deny")]
    assert "Return path failed" in result(t)["reason"]
    t.rules.insert(0, Rule(at="r", action="permit"))
    assert result(t)["passed"]
    t.checks[0].expect = "deny"
    assert not result(t)["passed"]
    t.rules.insert(0, Rule(at="r", action="deny", service="dns"))
    assert result(t)["passed"]
    # If the router is offline, isolation is inconclusive.
    assert not result(fail(t, "router", "r"))["passed"]


def test_more_specific_route_can_create_loop_despite_connectivity():
    t = read()
    t.devices[1].routes.append(
        Route(prefix="198.51.100.53/32", port="left", via="192.0.2.10")
    )
    assert "loop" in result(t)["reason"]
    assert len(evaluate(t)["graph"]["components"]) == 1


def test_interface_down_and_unknown_gateway():
    t = read()
    t.devices[0].interfaces[0].up = False
    assert "Interface" in result(t)["reason"]
    t = read()
    t.devices[0].routes = [Route(prefix="0.0.0.0/0", port="nic", via="192.0.2.42")]
    assert "No interface owns" in result(t)["reason"]


def test_bad_references_are_rejected():
    t = read()
    with pytest.raises(ValueError):
        fail(t, "switch", "r")
    data = t.model_dump()
    data["links"][0]["a"] = "srv:nic"
    with pytest.raises(ValidationError):
        Topology.model_validate(data)
    data = t.model_dump()
    data["devices"][0]["interfaces"][0]["ip"] = "192.0.2.1/28"
    with pytest.raises(ValidationError):
        Topology.model_validate(data)


def test_policy_change_cannot_masquerade_as_recovery():
    base = read()
    candidate = read()
    candidate.checks[0].expect = "deny"
    diff = compare(base, candidate)
    assert diff["added"] == diff["removed"] == ["q"]
    assert diff["regressions"] == diff["recoveries"] == []


def test_parallel_transit_backup_and_two_failures():
    base = read("examples/campus.json")
    assert all(r["passed"] for r in evaluate(base)["checks"])
    down = fail(base, "link", "Primary")
    report = compare(base, down)
    assert len(report["rerouted"]) == 5 and not report["regressions"]
    assert "Backup" in result(down)["forward_links"]
    assert "Backup" in result(down)["reverse_links"]
    assert len(compare(base, fail(down, "link", "Backup"))["regressions"]) == 5
    # VLAN isolation keeps physical carrier up, so no failover.
    isolated = fail(base, "vlan", "core:primary")
    assert not result(isolated)["passed"]
    assert len(evaluate(isolated)["graph"]["components"]) == 1


def test_switch_outage_and_dns_are_distinct():
    base = read("examples/campus.json")
    assert len(evaluate(fail(base, "switch", "access"))["graph"]["components"]) == 3
    report = compare(base, fail(base, "dns", "dns"))
    assert report["regressions"] == ["lab-a-dns", "lab-b-dns"]
    assert report["before"]["graph"] == report["after"]["graph"]


def test_missing_acl_exposes_records():
    base = read("examples/campus.json")
    edited = base.model_copy(deep=True)
    edited.rules = []
    assert compare(base, edited)["regressions"] == ["lab-a-records", "lab-b-records"]


def test_reused_cable_id_reports_rewire_but_ignores_attachment_order():
    base = read("examples/campus.json")
    data = base.model_dump(mode="json")
    first_link = data["links"][0]
    first_link["a"], first_link["b"] = first_link["b"], first_link["a"]
    assert compare(base, Topology.model_validate(data))["rerouted"] == []
    # Swap the two access port assignments while preserving both link IDs.
    data["links"][0]["a"], data["links"][1]["b"] = (
        data["links"][1]["b"],
        data["links"][0]["a"],
    )
    report = compare(base, Topology.model_validate(data))
    assert not report["regressions"]
    assert "lab-a-exam" in report["rerouted"]
    assert (
        report["after"]["checks"][0]["forward_links"]
        == report["before"]["checks"][0]["forward_links"]
    )


def test_unrelated_vlan_error_does_not_explain_failed_resolution():
    data = read("examples/campus.json").model_dump(mode="json")
    # Lab A cannot cross the lab/staff boundary to reach this address on
    # VLAN 10. Lab B's separate branch also has an unrelated mismatch.
    by_id = {d["id"]: d for d in data["devices"]}
    by_id["staff"]["interfaces"][0].update(ip="10.42.10.20/24", vlan=10)
    by_id["admin"]["interfaces"][0]["vlan"] = 10
    by_id["lab-b"]["interfaces"][0]["vlan"] = 21
    data["checks"] = [
        {
            "id": "separate",
            "label": "Separate VLAN 10 islands",
            "source": "lab-a",
            "destination": "staff",
            "service": "https",
            "expect": "permit",
        }
    ]
    row = result(Topology.model_validate(data))
    assert "No switching path on VLAN 10" in row["reason"]
    assert "Lab-B" not in row["reason"]


def test_asymmetric_reply_after_removing_only_cores_primary_route():
    t = fail(read("examples/campus.json"), "route", "core:0")
    row = result(t)
    assert row["passed"]
    assert "Primary" in row["forward_links"]
    assert "Backup" in row["reverse_links"]


def test_switch_cycle_stays_in_vlan_and_preserves_exact_attachment():
    data = read().model_dump(mode="json")
    data["devices"] = [data["devices"][0], data["devices"][2]]
    data["devices"][1]["interfaces"][0].update(ip="192.0.2.53/24", vlan=10)
    data["devices"][1]["routes"] = []
    for name in ("a", "b", "c"):
        data["devices"].append(
            {
                "id": name,
                "kind": "switch",
                "label": name,
                "interfaces": [
                    {"name": port, "vlan": 10} for port in ("in", "out", "host")
                ],
            }
        )
    pairs = [
        ("pc:nic", "a:host"),
        ("a:out", "b:in"),
        ("b:out", "c:in"),
        ("c:out", "a:in"),
        ("c:host", "srv:nic"),
    ]
    data["links"] = [{"id": str(i), "a": a, "b": b} for i, (a, b) in enumerate(pairs)]
    topology = Topology.model_validate(data)
    assert result(topology)["forward"] == ["pc", "a", "c", "srv"]
    detour = fail(topology, "link", "3")
    assert result(detour)["forward"] == ["pc", "a", "b", "c", "srv"]
    assert not result(fail(topology, "vlan", "c:host"))["passed"]
