from pathlib import Path

from routeproof.audit import matrix, scenarios
from routeproof.models import Topology


def test_audit_hits_every_fault_type_and_detects_redundancy():
    t = Topology.model_validate_json(Path("examples/campus.json").read_bytes())
    cases = list(scenarios(t))
    assert len({c.kind for c in cases}) == 7
    rows = list(matrix(t))
    assert len(rows) == len(cases) + 6
    assert any("| link | `Primary` | 1 | 0 | 5 |" in line for line in rows)
    assert any("| vlan | `core:primary` | 1 | 5 | 0 |" in line for line in rows)
