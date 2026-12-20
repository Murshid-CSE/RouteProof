"""IPv4 forwarding table lookup, independent of physical shortest paths."""

from collections.abc import Iterable
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv4Network


@dataclass(frozen=True)
class Entry:
    prefix: IPv4Network
    port: str
    via: IPv4Address | None = None
    metric: int = 0


def select(table: Iterable[Entry], address: IPv4Address) -> Entry | None:
    """Prefer specificity, then lower metric, then insertion order."""
    matches = (row for row in table if address in row.prefix)
    return min(
        matches, key=lambda row: (-row.prefix.prefixlen, row.metric), default=None
    )
