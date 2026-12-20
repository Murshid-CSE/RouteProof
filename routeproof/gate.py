"""Validate a proposed topology from CI or the local command line."""

import argparse
import json
import sys
from pathlib import Path

from .models import Topology
from .resilience import resilience_compare


def markdown(report):
    """Compact human-readable CI summary. JSON retains full trace evidence."""
    normal = report["scenarios"][0]
    lines = [
        f"# RouteProof change gate - {report['decision']}",
        "",
        (
            f"Normal state - {normal['before']['passed']}/{normal['before']['total']} "
            f"to {normal['after']['passed']}/{normal['after']['total']} passed."
        ),
        f"Shared scenarios - {len(report['scenarios'])}, including normal operation.",
        "",
    ]
    lines.extend(f"- {reason}" for reason in report["reasons"])
    regressions = [row for row in report["scenarios"] if row["regressions"]]
    if regressions:
        lines.extend(
            [
                "",
                "| Scenario | Baseline | Candidate | Newly failed checks |",
                "| --- | ---: | ---: | --- |",
            ]
        )
        for row in regressions[:20]:
            scenario = (
                ", ".join(
                    f"{fault['kind']} {fault['target']}" for fault in row["faults"]
                )
                or "Normal"
            )
            lines.append(
                f"| {scenario} | {row['before']['passed']}/{row['before']['total']} "
                f"| {row['after']['passed']}/{row['after']['total']} "
                f"| {', '.join(row['regressions'])} |"
            )
        if len(regressions) > 20:
            lines.extend(["", "Additional scenarios are available in the JSON report."])
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path, help="Accepted baseline topology JSON")
    parser.add_argument("after", type=Path, help="Proposed topology JSON")
    parser.add_argument("--max-faults", type=int, choices=(1, 2), default=1)
    parser.add_argument("--max-scenarios", type=int, default=256)
    parser.add_argument("--max-corrections", type=int, default=12)
    parser.add_argument("--output", type=Path, help="Write full JSON evidence")
    parser.add_argument(
        "--summary", action="store_true", help="Print a Markdown summary"
    )
    parser.add_argument("--strict", action="store_true", help="Fail on warnings too")
    args = parser.parse_args(argv)
    try:
        before = Topology.model_validate_json(args.before.read_bytes())
        after = Topology.model_validate_json(args.after.read_bytes())
        report = resilience_compare(
            before,
            after,
            max_faults=args.max_faults,
            max_scenarios=args.max_scenarios,
            max_corrections=args.max_corrections,
        )
        evidence = json.dumps(report, indent=2, ensure_ascii=True) + "\n"
        if args.output:
            args.output.write_text(evidence, encoding="utf-8")
    except (ValueError, OSError) as exc:
        print(f"RouteProof input error: {exc}", file=sys.stderr)
        return 2
    if args.summary:
        print(markdown(report), end="")
    elif not args.output:
        print(evidence, end="")
    else:
        print(f"RouteProof decision: {report['decision']} ({args.output})")
    return int(
        report["decision"] == "BLOCK"
        or (args.strict and report["decision"] == "WARNING")
    )


if __name__ == "__main__":
    raise SystemExit(main())
