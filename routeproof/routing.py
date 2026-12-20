"""IP forwarding table lookup, independent of physical shortest paths."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from .models import Address, Prefix


@dataclass(frozen=True)
class Entry:
    prefix: Prefix
    port: str
    via: Address | None = None
    metric: int = 0
    protocol: Literal["connected", "static", "ospf"] = "static"


def select(table: Iterable[Entry], address: Address) -> Entry | None:
    """Prefer specificity, protocol preference, metric, then insertion order."""
    preference = {"connected": 0, "static": 1, "ospf": 2}
    matches = (
        row
        for row in table
        if address.version == row.prefix.version and address in row.prefix
    )
    return min(
        matches,
        key=lambda row: (-row.prefix.prefixlen, preference[row.protocol], row.metric),
        default=None,
    )
