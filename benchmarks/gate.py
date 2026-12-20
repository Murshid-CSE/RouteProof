"""Measure the differential validator on controlled synthetic configurations."""

import gc
import platform
import tracemalloc
from pathlib import Path
from statistics import median
from time import perf_counter

from benchmarks.validation import build
from routeproof.models import Topology
from routeproof.resilience import resilience_compare


def measure(before, after, depth, expected):
    def run():
        return resilience_compare(before, after, max_faults=depth, max_corrections=0)

    reference = run()
    assert set(reference["scenarios"][0]["regressions"]) == expected
    elapsed = []
    for _ in range(3):
        started = perf_counter()
        run()
        elapsed.append(1000 * (perf_counter() - started))
    gc.collect()
    tracemalloc.start()
    run()
    peak = tracemalloc.get_traced_memory()[1] / 1024
    tracemalloc.stop()
    return f"| {len(before.devices)} | {len(before.checks)} | {depth} | {len(reference['scenarios'])} | {median(elapsed):.2f} | {peak:.1f} | {len(expected)} |"


def main():
    rows = []
    for size in (10, 25, 50):
        raw, expected = build(size)
        before = Topology.model_validate_json(raw)
        after = before.model_copy(deep=True)
        next(device for device in after.devices if device.id == "dns").services.clear()
        restored = {f"pc{i}" for i, status in enumerate(expected) if status}
        rows.append(measure(before, after, 1, restored))
    root = Path(__file__).resolve().parents[1]
    before = Topology.model_validate_json((root / "examples/campus.json").read_bytes())
    after = Topology.model_validate_json(
        (root / "examples/backup-route-removed.json").read_bytes()
    )
    for depth in (1, 2):
        rows.append(measure(before, after, depth, set()))
    report = (
        f"""# Change gate benchmark

Run `python -m benchmarks.gate`. Measured on {platform.system()} {platform.machine()}, Python {platform.python_version()}.

| Devices | Checks per topology | Fault depth | Shared scenarios | Median ms | Peak KiB | Expected normal regressions matched |
|---:|---:|---:|---:|---:|---:|---:|
"""
        + "\n".join(rows)
        + """

The first three rows use growing synthetic LANs with the five independent groups from the forwarding benchmark. The proposal disables the resolver service. The normal-state regression IDs must exactly match the previously functioning client group. The final two rows use the campus fixture with a missing backup return route and no normal-state regression. The engine checks each scenario against both validated models. The time measurements include gate analysis and report construction with correction search disabled. One warmup precedes three timed runs. Peak traced Python allocation is measured in a separate pass. HTTP, storage, rendering, operating-system memory and correction trials are excluded. These observations characterize this synthetic workload only.
"""
    )
    Path(__file__).with_name("gate-results.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
