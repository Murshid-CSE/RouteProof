"""Run a simulation without a server or database."""

import argparse
import json
from pathlib import Path

from .engine import compare, evaluate, simulate
from .models import Failure, Topology

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("snapshot", type=Path)
scenario = parser.add_mutually_exclusive_group()
scenario.add_argument("--fail", nargs=2, metavar=("KIND", "TARGET"))
scenario.add_argument("--compare", type=Path)
args = parser.parse_args()


def read(path):
    return Topology.model_validate_json(path.read_bytes())


base = read(args.snapshot)
if args.fail:
    candidate = simulate(base, Failure(kind=args.fail[0], target=args.fail[1]))
    result = compare(base, candidate)
elif args.compare:
    result = compare(base, read(args.compare))
else:
    result = evaluate(base)
print(json.dumps(result, indent=2))
