from ipaddress import IPv6Address, IPv6Network
from pathlib import Path

import networkx as nx
import pytest
from pydantic import ValidationError

from routeproof.engine import compare, evaluate, simulate
from routeproof.forwarding import Network
from routeproof.importer import import_configuration
from routeproof.models import Dependency, Failure, Route, Rule, Topology
from routeproof.ospf import neighbors, shortest_paths
from routeproof.routing import Entry, select

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def read(name):
    return Topology.model_validate_json((EXAMPLES / name).read_bytes())


def fail(topology, kind, target):
    return simulate(topology, Failure(kind=kind, target=target))


def result(topology):
    return evaluate(topology)["checks"][0]


def test_dependency_only_reroute_is_reported_with_separate_trace():
    base = read("service-dependency.json")
    edge = next(device for device in base.devices if device.id == "edge")
    edge.routes.append(
        Route(prefix="10.42.30.12/32", via="10.42.90.2", port="primary", metric=5)
    )
    changed = base.model_copy(deep=True)
    routes = next(device for device in changed.devices if device.id == "edge").routes
    routes[-1] = Route(
        prefix="10.42.30.12/32", via="10.42.91.2", port="standby", metric=5
    )
    report = compare(base, changed)
    previous = next(
        row for row in report["before"]["checks"] if row["id"] == "lab-a-exam"
    )
    candidate = next(
        row for row in report["after"]["checks"] if row["id"] == "lab-a-exam"
    )
    assert previous["forward_links"] == candidate["forward_links"]
    assert "Primary" in previous["dependency_paths"][0]["forward_links"]
    assert "Backup" in candidate["dependency_paths"][0]["forward_links"]
    assert "lab-a-exam" in report["rerouted"]
    assert candidate["forward_reason"] == candidate["reverse_reason"] == ""


def test_direction_outcomes_distinguish_delivery_from_service_failure():
    changed = fail(read("service-dependency.json"), "dns", "dns")
    row = next(row for row in evaluate(changed)["checks"] if row["id"] == "lab-a-exam")
    assert not row["passed"] and row["forward_reason"] == row["reverse_reason"] == ""
    dependency = row["dependency_paths"][0]
    assert not dependency["passed"] and dependency["forward_reason"] == ""
    assert (
        dependency["reverse_reason"] is None and "unavailable" in dependency["reason"]
    )


def test_metadata_only_import_cannot_clear_configured_routes():
    base = read("campus.json")
    with pytest.raises(ValueError, match="No supported"):
        import_configuration(base, "core", "! pasted header\nhostname Core\nend\n")
    assert len(next(d for d in base.devices if d.id == "core").routes) == 4


def test_ipv6_forwarding_failure_policy_and_prefix():
    base = read("ipv6.json")
    assert result(base)["forward"] == ["pc", "r", "srv"]
    assert result(base)["reverse"] == ["srv", "r", "pc"]
    assert result(base)["passed"]
    assert not result(fail(base, "subnet", "pc:nic"))["passed"]
    assert not result(fail(base, "interface", "r:right"))["passed"]
    address = IPv6Address("2001:db8:20::53")
    routes = [
        Entry(IPv6Network("::/0"), "fallback", metric=1),
        Entry(IPv6Network("2001:db8:20::/64"), "local", metric=500),
        Entry(IPv6Network("2001:db8:20::53/128"), "specific", metric=5000),
    ]
    assert select(routes, address).port == "specific"
    base.rules.append(
        Rule(
            at="r",
            source="2001:db8:10::/64",
            destination="2001:db8:20::/64",
            action="deny",
        )
    )
    assert not result(base)["passed"]
    base.checks[0].expect = "deny"
    assert result(base)["passed"]
    with pytest.raises(ValidationError):
        Rule(at="r", source="2001:db8:10::/64", action="deny")


def test_mixed_family_flow_is_unavailable_and_route_family_is_validated():
    data = read("ipv6.json").model_dump(mode="json")
    pc = data["devices"][0]
    pc["interfaces"][0]["ip"] = "192.0.2.10/24"
    pc["routes"] = []
    assert "family differs" in result(Topology.model_validate(data))["reason"]
    with pytest.raises(ValidationError):
        Route(prefix="::/0", port="nic", via="192.0.2.1")
    pc["routes"] = [{"prefix": "::/0", "port": "nic", "via": "2001:db8:10::1"}]
    with pytest.raises(ValidationError):
        Topology.model_validate(data)


def test_ospf_recalculates_after_cable_and_vlan_failure():
    base = read("ospf.json")
    row = result(base)
    assert row["passed"]
    assert row["forward_links"] == ["Lab", "North-1", "North-2", "Resolver"]
    assert "OSPF 198.51.100.0/24 (metric 5)" in " ".join(row["steps"])
    learned = [
        route
        for route in evaluate(base)["routing_tables"]["r1"]
        if route["protocol"] == "ospf" and route["prefix"] == "198.51.100.0/24"
    ]
    assert learned == [
        {
            "prefix": "198.51.100.0/24",
            "port": "north",
            "via": "10.0.12.2",
            "metric": 5,
            "protocol": "ospf",
        }
    ]
    for changed in [fail(base, "link", "North-1"), fail(base, "vlan", "r1:north")]:
        row = result(changed)
        assert row["passed"]
        assert row["forward_links"] == ["Lab", "South-1", "South-2", "Resolver"]
        assert "OSPF 198.51.100.0/24 (metric 11)" in " ".join(row["steps"])
        assert compare(base, changed)["rerouted"] == ["q"]
        assert not result(fail(changed, "link", "South-1"))["passed"]


def test_ospf_spf_costs_match_networkx_reference():
    base = read("ospf.json")
    for failed in (None, "North-1", "North-2", "South-1", "South-2"):
        topology = fail(base, "link", failed) if failed else base
        expected = nx.Graph()
        expected.add_nodes_from(("r1", "r2", "r3", "r4"))
        for cable, a, b, weight in [
            ("North-1", "r1", "r2", 2),
            ("North-2", "r2", "r4", 2),
            ("South-1", "r1", "r3", 5),
            ("South-2", "r3", "r4", 5),
        ]:
            if cable != failed:
                expected.add_edge(a, b, weight=weight)
        graph = neighbors(Network(topology))[4]
        for router in expected:
            reference = nx.single_source_dijkstra_path_length(expected, router)
            reference.pop(router)
            actual = {
                remote: path[0]
                for remote, path in shortest_paths(graph, router).items()
            }
            assert actual == reference


def test_ospf_routes_use_ipv6_family_when_lab_addresses_are_ipv6():
    data = read("ospf.json").model_dump(mode="json")
    substitutions = {
        "192.0.2.10": "2001:db8:10::10",
        "192.0.2.1": "2001:db8:10::1",
        "198.51.100.53": "2001:db8:20::53",
        "198.51.100.1": "2001:db8:20::1",
    }
    for device in data["devices"]:
        for port in device["interfaces"]:
            address = port["ip"].split("/")[0]
            if address.startswith("10.0."):
                _, _, segment, host = address.split(".")
                substitutions[address] = f"2001:db8:{segment}::{host}"
            port["ip"] = substitutions[address] + "/64"
        for route in device["routes"]:
            route["prefix"] = "::/0"
            route["via"] = substitutions[route["via"]]
    ipv6 = Topology.model_validate(data)
    assert result(ipv6)["passed"]
    assert "OSPF 2001:db8:20::/64 (metric 5)" in " ".join(result(ipv6)["steps"])
    assert "South-1" in result(fail(ipv6, "link", "North-1"))["forward_links"]


def test_ospf_static_preference_and_disabled_neighbor():
    base = read("ospf.json")
    base.devices[1].routes.append(
        Route(prefix="198.51.100.0/24", via="10.0.13.2", port="south", metric=250)
    )
    row = result(base)
    assert row["passed"]
    assert row["forward_links"] == ["Lab", "South-1", "South-2", "Resolver"]
    assert row["reverse_links"] == ["Resolver", "North-2", "North-1", "Lab"]
    base.devices[1].routes = []
    base.devices[2].ospf = False
    assert "South-1" in result(base)["forward_links"]
    base.devices[3].ospf = False
    assert not result(base)["passed"]


def test_dns_dependency_raises_real_application_impact_and_preserves_isolation():
    base = read("service-dependency.json")
    assert all(row["passed"] for row in evaluate(base)["checks"])
    failed = fail(base, "dns", "dns")
    report = compare(base, failed)
    assert report["regressions"] == [
        "lab-a-dns",
        "lab-a-exam",
        "lab-b-dns",
        "lab-b-exam",
    ]
    row = result(failed)
    assert "Dependency dns (dns) failed" in row["reason"]
    assert row["forward"][-1] == "exam" and row["reverse"][-1] == "lab-a"
    base.dependencies.append(
        Dependency(
            destination="dns",
            service="dns",
            requires_destination="exam",
            requires_service="https",
        )
    )
    with pytest.raises(ValidationError, match="acyclic"):
        Topology.model_validate(base.model_dump(mode="json"))


def test_transitive_dependency_checks_the_original_clients_permissions():
    base = read("service-dependency.json")
    base.dependencies.append(
        Dependency(
            destination="dns",
            service="dns",
            requires_destination="records",
            requires_service="https",
        )
    )
    changed = Topology.model_validate(base.model_dump(mode="json"))
    report = compare(read("service-dependency.json"), changed)
    assert report["regressions"] == [
        "lab-a-dns",
        "lab-a-exam",
        "lab-b-dns",
        "lab-b-exam",
    ]
    assert "Dependency records (https) failed" in result(changed)["reason"]
    assert "ACL" in result(changed)["reason"]


def test_cisco_import_matches_real_hidden_backup_failure_without_mutating_baseline():
    base = read("campus.json")
    config = (EXAMPLES / "core-ios.txt").read_text()
    mapping = {
        "GigabitEthernet0/0": "lan30",
        "GigabitEthernet0/1": "primary",
        "GigabitEthernet0/2": "standby",
    }
    imported = import_configuration(base, "core", config, mapping)
    assert compare(base, imported)["regressions"] == []
    assert (
        len(
            compare(fail(base, "link", "Primary"), fail(imported, "link", "Primary"))[
                "regressions"
            ]
        )
        == 4
    )
    assert base == read("campus.json")
    with pytest.raises(ValueError, match="supply a port mapping"):
        import_configuration(base, "core", config)


def test_cisco_ios_acl_direction_and_implicit_deny():
    base = read("campus.json")
    config = """hostname Edge
interface lan10
 ip access-group STUDENTS in
!
ip route 10.42.30.0 255.255.255.0 10.42.90.2 5
ip route 10.42.30.0 255.255.255.0 10.42.91.2 50
ip access-list extended STUDENTS
 deny tcp 10.42.10.0 0.0.0.255 host 10.42.30.13 eq 443
 permit tcp any host 10.42.30.11 eq 443
 permit udp any host 10.42.30.12 eq domain
exit
"""
    imported = import_configuration(base, "edge", config)
    assert all(row["passed"] for row in evaluate(imported)["checks"])
    assert imported.rules[-1].port == "lan10"
    assert imported.rules[-1].action == "deny"
    strict = import_configuration(
        base, "edge", config.replace(" permit udp any host 10.42.30.12 eq domain\n", "")
    )
    report = compare(base, strict)
    assert report["regressions"] == ["lab-a-dns", "lab-b-dns"]
    assert "lan10 ACL" in report["after"]["checks"][2]["reason"]


def test_cisco_switch_vlan_and_interface_status():
    imported = import_configuration(
        read("campus.json"),
        "access",
        """vlan 99
 name isolated
interface p1
 switchport mode access
 switchport access vlan 99
 no shutdown
exit
""",
    )
    assert not result(imported)["passed"]
    assert len(evaluate(imported)["graph"]["components"]) == 1
    changed = import_configuration(imported, "access", "interface p1\n shutdown")
    assert len(evaluate(changed)["graph"]["components"]) == 2


@pytest.mark.parametrize(
    "config,match",
    [
        ("router ospf 1", "Unsupported"),
        (
            "interface primary\n ipv6 address 2001:db8::1/64\n ip address 10.42.90.2 255.255.255.252",
            "one address",
        ),
        ("ip route 10.9.0.0 255.255.0.0 10.10.10.10", "exactly one"),
        (
            "ip access-list extended BAD\n deny tcp 10.0.0.0 0.255.0.255 any eq 443",
            "Non-contiguous",
        ),
        ("interface primary\n ip access-group MISSING in", "Unknown ACL"),
        ("interface primary\n switchport mode trunk", "Unsupported"),
        ("ip route 10.9.0.0 0.0.255.255 10.42.90.1", "netmask"),
    ],
)
def test_unsupported_cisco_commands_fail_with_explanation(config, match):
    with pytest.raises(ValueError, match=match):
        import_configuration(read("campus.json"), "core", config)
