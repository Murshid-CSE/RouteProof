"""Offline CI coverage for the live routing labs. No Docker engine needed."""

import json

import pytest

from labs.frr.export import PORTS, export, generate, prediction, read
from labs.frr.measure import ROOT
from labs.frr.verify import verify


def saved(protocol):
    return json.loads((ROOT / "evidence" / f"{protocol}.json").read_text())


@pytest.mark.parametrize("protocol", ["ospf", "bgp"])
def test_clab_export_wires_every_interface_once(tmp_path, protocol):
    out = tmp_path / protocol
    export(read(), protocol, out)
    spec = json.loads((out / "topology.clab.yml").read_text())["topology"]
    assert set(spec["nodes"]) == set(PORTS)
    attached = [p for link in spec["links"] for p in link["endpoints"]]
    ports = set()
    for node, definition in spec["nodes"].items():
        assert definition["network-mode"] == "none" and not definition["privileged"]
        assert definition["binds"] == [f"./{node}:/opt/node:ro"]
        plan = json.loads((out / node / "interfaces.json").read_text())
        ports.update(f"{node}:{iface}" for iface in plan["ports"])
        path = out / node / "frr.conf"
        if "gateway" in plan:
            assert not path.exists() and "SYS_ADMIN" not in definition["cap-add"]
        else:
            assert f"router {protocol}" in path.read_text()
    assert len(attached) == 12 and set(attached) == ports and len(ports) == 12
    reference = ROOT / "configs" / protocol
    for path in out.rglob("*"):
        if path.is_file():
            assert path.read_text() == (reference / path.relative_to(out)).read_text()
    with pytest.raises(FileExistsError):
        export(read(), protocol, out)


def test_cost_change_propagates_to_both_routers_and_simulator():
    t = read()
    assert prediction(t, False)["routes"]["r1"] == {"metric": 5, "via": "10.0.12.2"}
    next(link for link in t.links if link.id == "North-1").cost = 20
    plan = generate(t, "ospf")
    for router in ["r1", "r2"]:
        assert "ip ospf cost 20\n" in plan[router][1]
    assert prediction(t, False)["routes"]["r1"] == {"metric": 11, "via": "10.0.13.2"}


def test_vlan_mismatch_cannot_silently_become_a_working_cable():
    t = read()
    next(d for d in t.devices if d.id == "r2").interfaces[0].vlan = 42
    with pytest.raises(ValueError, match="VLAN"):
        generate(t, "ospf")


def test_policy_and_prepend_are_independent_of_ospf():
    bgp = generate(read(), "bgp")
    assert "neighbor 10.0.12.2 route-map NORTH in" in bgp["r1"][1]
    assert "set local-preference 200" in bgp["r1"][1]
    assert "set as-path prepend 65002" in bgp["r2"][1]
    assert "neighbor 10.0.12.1 route-map PAD out" in bgp["r2"][1]
    assert "network 198.51.100.0/24" in bgp["r4"][1]
    assert all("ospf" not in config for _, config in bgp.values())


@pytest.mark.parametrize("protocol", ["ospf", "bgp"])
def test_saved_linux_run_matches_the_fixture(protocol):
    data = saved(protocol)
    assert data["trials"] == 3 and data["protocol"] == protocol
    summary = verify(data)
    assert all(value > 0 for value in summary.values())


def test_rejects_incorrect_return_cost():
    data = saved("ospf")
    data["stages"][1]["observed"]["routes"]["r4"]["metric"] = 5
    with pytest.raises(ValueError, match="metric"):
        verify(data)


def test_rejects_failed_ping_despite_matching_route():
    data = saved("ospf")
    data["stages"][1]["samples"][-2]["pc"] = False
    with pytest.raises(ValueError, match="stabilize"):
        verify(data)


def test_rejects_missing_peer():
    data = saved("ospf")
    data["stages"][-1]["observed"]["neighbors"]["r2"].clear()
    with pytest.raises(ValueError, match="active peers"):
        verify(data)


def test_rejects_invented_bgp_path():
    data = saved("bgp")
    data["stages"][0]["observed"]["paths"][0]["as_path"] = "65004"
    with pytest.raises(ValueError, match="BGP candidates"):
        verify(data)


def test_rejects_missing_restore():
    data = saved("bgp")
    data["stages"].pop()
    with pytest.raises(ValueError, match="out of order"):
        verify(data)


def test_rejects_invented_timing():
    data = saved("ospf")
    data["stages"][1]["stable_ms"] = 0
    with pytest.raises(ValueError, match="timing"):
        verify(data)
