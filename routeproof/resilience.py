"""Compare two configurations under a shared, finite set of outages."""

import json
from collections.abc import Iterable
from copy import deepcopy
from dataclasses import dataclass
from difflib import SequenceMatcher
from itertools import combinations, islice
from time import monotonic

from pydantic import ValidationError

from . import __version__
from .engine import attachments, evaluate, path_signature, simulate
from .models import Failure, Topology


def apply_failures(topology: Topology, failures: Iterable[Failure]) -> Topology:
    """Apply explicit failures atomically to a copy using original route indices.

    Different operations are deterministic even if the supplied order changes.
    An invalid or duplicate request raises before anything is returned.
    """
    faults = list(failures)
    if not faults:
        raise ValueError("Select at least one failure.")
    if len({(f.kind, f.target) for f in faults}) != len(faults):
        raise ValueError("Duplicate failure target.")
    # Validate every selection against the original state. This also checks
    # route index syntax before the integer conversion below.
    for failure in faults:
        simulate(topology, failure)

    def order(failure):
        if failure.kind == "route":
            device, index = failure.target.rsplit(":", 1)
            return (0, device, -int(index))
        return (1, failure.kind + ":" + failure.target, 0)

    changed = topology
    for failure in sorted(faults, key=order):
        changed = simulate(changed, failure)
    return Topology.model_validate(changed.model_dump(mode="json"))


@dataclass(frozen=True, order=True)
class Fault:
    """A named component and, for cables, its unordered physical attachment."""

    kind: str
    target: str
    attachments: tuple[str, ...] = ()

    def json(self):
        row = {"kind": self.kind, "target": self.target}
        if self.attachments:
            row["attachments"] = list(self.attachments)
        return row


def inventory(topology: Topology) -> set[Fault]:
    """Find active components. Include a fault if it exists on either side."""
    alive = {
        f"{device.id}:{port.name}"
        for device in topology.devices
        if device.up
        for port in device.interfaces
        if port.up
    }
    faults = {Fault("interface", port) for port in alive}
    for device in topology.devices:
        if not device.up:
            continue
        if device.kind in ("router", "switch"):
            faults.add(Fault(device.kind, device.id))
        if "dns" in device.services:
            faults.add(Fault("dns", device.id))
    for link in topology.links:
        if link.up and link.a in alive and link.b in alive:
            faults.add(Fault("link", link.id, tuple(sorted((link.a, link.b)))))
    return faults


def shared_scenarios(before, after, max_faults=1, max_scenarios=256):
    """Baseline, all individual faults, and optionally all physical pairs.

    Fault identity is independent of array order. A removed component is
    already absent in the candidate, so its outage has no additional effect.
    A rewired cable with the same ID has a different physical identity.
    """
    if max_faults not in (1, 2) or max_scenarios < 1:
        raise ValueError("max_faults must be 1 or 2 and max_scenarios positive.")
    single = sorted(inventory(before) | inventory(after))
    physical = [f for f in single if f.kind in ("link", "router", "switch")]

    def cases():
        yield ()
        yield from ((fault,) for fault in single)
        if max_faults == 2:
            yield from combinations(physical, 2)

    result = list(islice(cases(), max_scenarios + 1))
    if len(result) > max_scenarios:
        raise ValueError(
            f"More than {max_scenarios} scenarios. Select single faults, reduce "
            "the topology size, or raise the scenario budget in the CLI."
        )
    return result


def impaired(topology: Topology, faults: tuple[Fault, ...]) -> Topology:
    """Create the scenario snapshot. Faults on absent/down items are no-ops."""
    if not faults:
        return topology
    changed = topology.model_copy(deep=True)
    active = set(faults)
    for link in changed.links:
        if Fault("link", link.id, tuple(sorted((link.a, link.b)))) in active:
            link.up = False
    for device in changed.devices:
        if Fault(device.kind, device.id) in active:
            device.up = False
        if Fault("dns", device.id) in active and "dns" in device.services:
            device.services.remove("dns")
        for port in device.interfaces:
            if Fault("interface", f"{device.id}:{port.name}") in active:
                port.up = False
    return changed


def intent(row):
    return tuple(row[field] for field in ("source", "destination", "service", "expect"))


def summarize(analysis):
    return {
        "passed": sum(row["passed"] for row in analysis["checks"]),
        "total": len(analysis["checks"]),
        "components": len(analysis["graph"]["components"]),
    }


def scenario_result(faults, left, right, left_cables, right_cables):
    first = {row["id"]: row for row in left["checks"]}
    last = {row["id"]: row for row in right["checks"]}
    stable = {
        key
        for key in first.keys() & last.keys()
        if intent(first[key]) == intent(last[key])
    }
    regressions = [k for k in stable if first[k]["passed"] and not last[k]["passed"]]
    recoveries = [k for k in stable if not first[k]["passed"] and last[k]["passed"]]
    return {
        "faults": [fault.json() for fault in faults],
        "before": summarize(left),
        "after": summarize(right),
        "regressions": sorted(regressions),
        "recoveries": sorted(recoveries),
        "added": sorted(last.keys() - stable),
        "removed": sorted(first.keys() - stable),
        "rerouted": sorted(
            k
            for k in stable
            if first[k]["passed"]
            and last[k]["passed"]
            and path_signature(first[k], left_cables)
            != path_signature(last[k], right_cables)
        ),
        "issues": [row for row in right["checks"] if not row["passed"]],
    }


def dependency_identities(topology):
    return {d.application + d.prerequisite for d in topology.dependencies}


def dependency_label(identity):
    destination, service, prerequisite, required_service = identity
    return f"{destination}/{service} requires {prerequisite}/{required_service}"


def potential_exchanges(topology):
    """Count a conservative upper bound on main and prerequisite exchanges."""
    edges = {}
    for dependency in topology.dependencies:
        edges.setdefault(dependency.application, []).append(dependency.prerequisite)
    count = len(topology.checks)
    for check in topology.checks:
        if check.expect == "deny":
            continue
        pending = list(edges.get((check.destination, check.service), []))
        seen = set()
        while pending:
            item = pending.pop()
            if item in seen:
                continue
            seen.add(item)
            pending.extend(edges.get(item, []))
        count += len(seen)
    return count


def blocking_checks(row, index, removed_dependencies=()):
    # Removed intent is a normal-state gate violation. Fault rows only count
    # regressions of intents that the two configurations still share.
    blocked = set(row["regressions"])
    if index == 0:
        blocked.update(row["removed"])
        blocked.update(c["id"] for c in row["issues"])
        blocked.update(
            f"dependency: {dependency_label(identity)}"
            for identity in removed_dependencies
        )
    return blocked


@dataclass
class Change:
    """One candidate replacement at a structural JSON path."""

    path: tuple
    label: str
    key: str | slice
    value: object

    def location(self):
        part = self.key
        if isinstance(part, slice):
            part = f"[{part.start}:{part.stop}]"
        return location((*self.path, part))

    def apply(self, data):
        corrected = deepcopy(data)
        parent = corrected
        for key in self.path:
            parent = parent[key]
        parent[self.key] = deepcopy(self.value)
        return Topology.model_validate(corrected)


def location(path):
    return "/".join(map(str, path)) or "topology"


def description(value):
    if isinstance(value, dict):
        if "prefix" in value and "via" in value:
            return f"route {value['prefix']} via {value['via']} on {value['port']}"
        if "id" in value:
            return str(value["id"])
        if "name" in value:
            return str(value["name"])
        if "at" in value and "action" in value:
            return f"{value['at']} {value['action']} rule"
    return str(value)


def configuration_changes(before, after, path=()):
    """Yield small, reversible changes in deterministic order.

    Devices/checks/links are matched by IDs and interfaces by port name.
    Ordered rules/routes use a sequence diff, retaining the original order
    of each reverted span. Cosmetic fields do not affect forwarding.
    """
    if before == after:
        return
    if isinstance(before, dict) and isinstance(after, dict):
        # Model dumps give both objects the same keys. Prioritize forwarding
        # data over metadata and preserve meaningful array order below.
        for key in sorted(before.keys() & after.keys()):
            if key in ("label", "x", "y"):
                continue
            left, right = before[key], after[key]
            if isinstance(left, (dict, list)) and isinstance(right, type(left)):
                yield from configuration_changes(left, right, (*path, key))
            elif left != right:
                label = f"Restore {location((*path, key))} to {description(left)}"
                yield Change(path, label, key, left)
        return
    if not isinstance(before, list) or not isinstance(after, list):
        return
    collection = path[-1] if path else ""
    if collection == "dependencies":

        def identity(value):
            return tuple(
                value[field]
                for field in (
                    "destination",
                    "service",
                    "requires_destination",
                    "requires_service",
                )
            )

        old = {identity(value): value for value in before}
        existing = {identity(value) for value in after}
        for removed in sorted(old.keys() - existing):
            yield Change(
                path,
                f"Restore dependency {dependency_label(removed)}",
                slice(len(after), len(after)),
                [old[removed]],
            )
        return
    identifier = {
        "devices": "id",
        "links": "id",
        "checks": "id",
        "interfaces": "name",
    }.get(collection)
    if identifier:
        old = {value[identifier]: value for value in before}
        positions = {value[identifier]: i for i, value in enumerate(after)}
        for ident, value in old.items():
            if ident in positions:
                index = positions[ident]
                yield from configuration_changes(value, after[index], (*path, index))
            else:
                # Recover the nearest surviving following item's position.
                followers = list(old)[list(old).index(ident) + 1 :]
                start = next(
                    (positions[key] for key in followers if key in positions),
                    len(after),
                )
                yield Change(
                    path,
                    f"Restore {collection} item {ident}",
                    slice(start, start),
                    [value],
                )
        for ident in sorted(positions.keys() - old.keys()):
            index = positions[ident]
            yield Change(
                path,
                f"Remove added {collection} item {ident}",
                slice(index, index + 1),
                [],
            )
        return
    left = [json.dumps(value, sort_keys=True) for value in before]
    right = [json.dumps(value, sort_keys=True) for value in after]
    for tag, i, j, a, b in SequenceMatcher(
        None, left, right, autojunk=False
    ).get_opcodes():
        if tag == "equal":
            continue
        restored = before[i:j]
        candidate = after[a:b]
        items = restored or candidate
        names = ", ".join(description(item) for item in items[:2])
        if len(items) > 2:
            names += f" and {len(items) - 2} more"
        verb = "Restore" if restored else "Remove added"
        yield Change(path, f"{verb} {names}", slice(a, b), restored)


def correction_previews(
    before,
    after,
    cases,
    left_analyses,
    right_analyses,
    rows,
    max_corrections,
    check_deadline,
):
    """Retest independent small reversions against the entire shared suite.

    A preview must restore an actual gate violation, introduce no new
    violation and retain all proposed requirements. A correction that restores
    a deleted dependency can reveal pre-existing failures previously masked by
    the deletion, but other corrections must preserve passing checks.
    """
    before_dependencies = dependency_identities(before)
    after_dependencies = dependency_identities(after)
    removed_dependencies = before_dependencies - after_dependencies
    blocked = [
        blocking_checks(row, i, removed_dependencies) for i, row in enumerate(rows)
    ]
    if not any(blocked) or max_corrections == 0:
        return [], 0
    base = before.model_dump(mode="json")
    data = after.model_dump(mode="json")
    left_cables = attachments(before)
    shared_inventory = inventory(before) | inventory(after)
    previews = []
    tried = 0
    for change in islice(configuration_changes(base, data), max_corrections):
        check_deadline()
        tried += 1
        try:
            corrected = change.apply(data)
        except ValidationError:
            # A single structural change may require additional references.
            continue
        corrected_dependencies = dependency_identities(corrected)
        if not after_dependencies <= corrected_dependencies:
            continue
        restores_dependency = bool(corrected_dependencies - after_dependencies)
        if inventory(corrected) - shared_inventory:
            # A partial rewire or newly active element can introduce a fault
            # identity the shared suite never exercised. Do not label such
            # a patch verified; the author can submit it for a fresh gate run.
            continue
        corrected_cables = attachments(corrected)
        restored = []
        remaining = 0
        safe = True
        # Test blocked scenarios first to reject irrelevant changes cheaply.
        order = sorted(range(len(cases)), key=lambda i: not blocked[i])
        for i in order:
            check_deadline()
            # All blocked scenarios have now been retried. If none improved,
            # there is no correction to verify against the remaining cases.
            if not blocked[i] and not restored:
                safe = False
                break
            right = evaluate(
                impaired(corrected, cases[i]), include_routing_tables=False
            )
            row = scenario_result(
                cases[i],
                left_analyses[i],
                right,
                left_cables,
                corrected_cables,
            )
            current = blocking_checks(
                row, i, before_dependencies - corrected_dependencies
            )
            old_right = right_analyses[i]
            new_intents = {c["id"]: (intent(c), c["passed"]) for c in right["checks"]}
            old_failures = {
                c["id"]: intent(c)
                for c in left_analyses[i]["checks"]
                if not c["passed"]
            }
            preserves = all(
                c["id"] in new_intents
                and new_intents[c["id"]][0] == intent(c)
                and (
                    not c["passed"]
                    or new_intents[c["id"]][1]
                    or (restores_dependency and old_failures.get(c["id"]) == intent(c))
                )
                for c in old_right["checks"]
            )
            if current - blocked[i] or not preserves:
                safe = False
                break
            if blocked[i] - current:
                restored.append(
                    {
                        "faults": row["faults"],
                        "checks": sorted(blocked[i] - current),
                    }
                )
            remaining += len(current)
        if safe and restored:
            previews.append(
                {
                    "label": change.label,
                    "path": change.location(),
                    "restored": restored,
                    "remaining_regressions": remaining,
                    "topology": corrected.model_dump(mode="json"),
                }
            )
    return sorted(previews, key=lambda c: c["remaining_regressions"])[:3], tried


def resilience_compare(
    before: Topology,
    after: Topology,
    *,
    max_faults: int = 1,
    max_scenarios: int = 256,
    max_corrections: int = 12,
    max_exchange_budget: int | None = None,
    max_seconds: float | None = None,
) -> dict:
    """Preflight a change with an explicit, deterministic decision policy."""
    if max_corrections < 0:
        raise ValueError("max_corrections cannot be negative.")
    deadline = monotonic() + max_seconds if max_seconds is not None else None

    def check_deadline():
        if deadline is not None and monotonic() >= deadline:
            raise ValueError(
                "The comparison exceeded the interactive time budget. Reduce fault coverage or use the CLI."
            )

    def evaluate_case(topology, faults):
        check_deadline()
        return evaluate(impaired(topology, faults), include_routing_tables=False)

    cases = shared_scenarios(before, after, max_faults, max_scenarios)
    if max_exchange_budget is not None:
        before_work = potential_exchanges(before)
        after_work = potential_exchanges(after)
        # A correction can restore a prerequisite formerly unused by proposed
        # checks, so reserve one application exchange plus all dependencies.
        total_dependencies = len(
            dependency_identities(before) | dependency_identities(after)
        )
        correction_work = max(len(before.checks), len(after.checks)) * (
            1 + total_dependencies
        )
        work = len(cases) * (
            before_work + after_work + max_corrections * correction_work
        )
        if work > max_exchange_budget:
            raise ValueError(
                "This comparison exceeds the interactive exchange budget. Reduce fault coverage or use the CLI."
            )
    left_cables, right_cables = attachments(before), attachments(after)
    left = [evaluate_case(before, faults) for faults in cases]
    right = [evaluate_case(after, faults) for faults in cases]
    rows = [
        scenario_result(faults, a, b, left_cables, right_cables)
        for faults, a, b in zip(cases, left, right)
    ]
    normal = rows[0]
    fault_regressions = sum(len(row["regressions"]) for row in rows[1:])
    fault_failures = sum(bool(row["issues"]) for row in rows[1:])
    blocks = []
    warnings = []
    if not after.checks:
        blocks.append("The candidate has no declared requirements.")
    if normal["issues"]:
        blocks.append(
            f"{len(normal['issues'])} requirement(s) fail in normal operation."
        )
    if normal["removed"]:
        blocks.append(
            f"{len(normal['removed'])} existing requirement(s) were removed or changed."
        )
    before_dependencies = dependency_identities(before)
    after_dependencies = dependency_identities(after)
    for index, row in enumerate(rows):
        row["blocking"] = sorted(
            blocking_checks(row, index, before_dependencies - after_dependencies)
        )
    for removed in sorted(before_dependencies - after_dependencies):
        blocks.append(f"Required dependency removed: {dependency_label(removed)}.")
    for added in sorted(after_dependencies - before_dependencies):
        warnings.append(f"New service dependency: {dependency_label(added)}.")
    if fault_regressions:
        affected = sum(bool(row["regressions"]) for row in rows[1:])
        blocks.append(
            f"{fault_regressions} new check failures across {affected} fault scenarios."
        )
    if fault_failures:
        warnings.append(
            f"{fault_failures} fault scenarios have unmet candidate requirements."
        )
    if any(row["rerouted"] for row in rows):
        warnings.append("One or more passing checks use a different forwarding path.")
    if inventory(before) != inventory(after):
        warnings.append(
            "Component inventory changed. The shared suite includes faults from both configurations."
        )
    decision = "BLOCK" if blocks else "WARNING" if warnings else "PASS"
    corrections, tried = correction_previews(
        before, after, cases, left, right, rows, max_corrections, check_deadline
    )
    check_deadline()
    return {
        "engine_version": __version__,
        "decision": decision,
        "reasons": blocks + warnings,
        "max_faults": max_faults,
        "checks": {"before": len(before.checks), "after": len(after.checks)},
        "scenarios": rows,
        "corrections": corrections,
        "correction_trials": tried,
        "correction_limit": max_corrections,
    }
