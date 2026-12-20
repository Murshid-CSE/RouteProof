"""Synthetic access LAN with one resolver and independent expected outcomes."""

import gc
import json
import platform
import tracemalloc
from pathlib import Path
from statistics import median
from time import perf_counter

from routeproof.engine import evaluate
from routeproof.models import Topology


def build(size):
    clients = []
    ports = [{"name": "srv"}]
    links = [{"id": "srv", "a": "sw:srv", "b": "dns:nic"}]
    rules, checks, expected = [], [], []
    for i in range(size):
        name = f"pc{i}"
        case = i % 5
        addr = f"10.1.{i // 250}.{i % 250 + 2}"
        ports.append({"name": name})
        clients.append(
            {
                "id": name,
                "label": name,
                "kind": "endpoint",
                "interfaces": [
                    {
                        "name": "nic",
                        "ip": addr + ("/32" if case == 4 else "/16"),
                        "vlan": 2 if case == 1 else 1,
                    }
                ],
            }
        )
        links.append(
            {"id": name, "a": f"{name}:nic", "b": f"sw:{name}", "up": case != 2}
        )
        if case == 3:
            rules.append({"at": name, "action": "deny"})
        checks.append(
            {
                "id": name,
                "label": name,
                "source": name,
                "destination": "dns",
                "service": "dns",
                "expect": "permit",
            }
        )
        # Fixed oracle by construction. Only group zero can exchange replies.
        expected.append(case == 0)
    server = {
        "id": "dns",
        "label": "DNS",
        "kind": "endpoint",
        "services": ["dns"],
        "interfaces": [{"name": "nic", "ip": "10.1.255.1/16"}],
    }
    switch = {"id": "sw", "label": "LAN", "kind": "switch", "interfaces": ports}
    return json.dumps(
        {
            "devices": [server, switch, *clients],
            "links": links,
            "checks": checks,
            "rules": rules,
        }
    ), expected


def validate(raw):
    return evaluate(Topology.model_validate_json(raw))


def measure(n):
    raw, expected = build(n)
    result = validate(raw)
    samples = []
    for _ in range(5):
        start = perf_counter()
        validate(raw)
        samples.append(1000 * (perf_counter() - start))
    gc.collect()
    tracemalloc.start()
    validate(raw)
    peak = tracemalloc.get_traced_memory()[1] / 1024
    tracemalloc.stop()
    group = next(set(g) for g in result["graph"]["components"] if "dns" in g)
    physical = [r["source"] in group for r in result["checks"]]
    actual = [r["passed"] for r in result["checks"]]

    def correct(series):
        return sum(a == b for a, b in zip(series, expected, strict=True))

    assert actual == expected
    return f"| {n + 2} | {n} | {median(samples):.2f} | {peak:.1f} | {correct(actual)}/{n} | {correct(physical)}/{n} |"


if __name__ == "__main__":
    rows = [measure(n) for n in (10, 50, 100, 250, 500, 1000)]
    report = (
        f"""# Forwarding benchmark

Run `python -m benchmarks.validation` from the project root. Measured on {platform.system()} {platform.machine()}, Python {platform.python_version()}.

| Devices | Permit checks | Median ms | Peak KiB | Engine correct | Cable-only guess correct |
|---:|---:|---:|---:|---:|---:|
"""
        + "\n".join(rows)
        + """

Each synthetic LAN has a single switch, one DNS endpoint and N clients. Five equal groups have correct settings, a mismatched VLAN, a failed link, a local deny rule or a /32 without a route. Only the first group should exchange DNS messages. The physical baseline predicts success when client and DNS share a connected component. It misses VLAN, policy and mask faults. This controlled distribution determines its accuracy. A constant failure predictor would get 80%, while failing every healthy client.

Each row includes JSON parsing, validation, graph analysis and all traced checks. One warmup precedes five timed runs. Peak Python allocation uses a separate tracemalloc pass, excluding interpreter, input generation, native buffers, SQL, HTTP and rendering. Timings vary with hardware and load. Each successful exchange scans a shared switch, so growing both ports and checks can lead to quadratic work. These results describe this fixture only. They provide no estimate of real equipment accuracy.
"""
    )
    Path(__file__).with_name("validation.md").write_text(report, encoding="utf8")
    print(report)
