"""The JSON contract. Accept broken networks, reject ambiguous references."""

from collections import defaultdict, deque
from ipaddress import (
    IPv4Address,
    IPv4Interface,
    IPv4Network,
    IPv6Address,
    IPv6Interface,
    IPv6Network,
)
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Id = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-][A-Za-z0-9_.-]{0,47}$")]
Label = Annotated[str, Field(min_length=1, max_length=96, pattern=r"^[^\x00]+$")]
Action = Literal["permit", "deny"]
Address = IPv4Address | IPv6Address
Prefix = IPv4Network | IPv6Network
IPInterface = IPv4Interface | IPv6Interface


class Model(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, allow_inf_nan=False
    )


class Interface(Model):
    name: Id
    ip: IPInterface | None = None
    vlan: int = Field(1, ge=1, le=4094)
    up: bool = True

    @model_validator(mode="after")
    def check_address(self):
        if isinstance(self.ip, IPv6Interface) and (
            self.ip.scope_id is not None
            or self.ip.ip.is_link_local
            or self.ip.ip.is_multicast
            or self.ip.ip.is_unspecified
        ):
            raise ValueError(
                "Use a numbered IPv6 unicast interface without a link-local zone"
            )
        return self


class Route(Model):
    prefix: Prefix
    port: Id
    via: Address
    metric: int = Field(1, ge=1, le=65535)

    @model_validator(mode="after")
    def check_family(self):
        if self.prefix.version != self.via.version:
            raise ValueError("Route prefix and next hop must use the same IP family")
        if isinstance(self.via, IPv6Address) and (
            self.via.scope_id is not None
            or self.via.is_link_local
            or self.via.is_multicast
            or self.via.is_unspecified
        ):
            raise ValueError(
                "Use a numbered IPv6 unicast next hop without a link-local zone"
            )
        return self


def unique(items, what):
    values = list(items)
    if len(values) != len(set(values)):
        raise ValueError(f"Duplicate {what}")


class Device(Model):
    id: Id
    label: Label
    kind: Literal["endpoint", "switch", "router"]
    up: bool = True
    interfaces: list[Interface] = Field(min_length=1, max_length=2048)
    routes: list[Route] = Field(default_factory=list, max_length=4096)
    services: list[Id] = Field(default_factory=list)
    ospf: bool = False
    x: float | None = Field(None, ge=-1000000, le=1000000)
    y: float | None = Field(None, ge=-1000000, le=1000000)

    @model_validator(mode="after")
    def check_device(self):
        names = {i.name for i in self.interfaces}
        unique((i.name for i in self.interfaces), f"interface on {self.id}")
        unique(self.services, "service")
        if self.kind == "endpoint" and len(names) != 1:
            raise ValueError("Each endpoint needs one interface")
        for port in self.interfaces:
            if (port.ip is None) != (self.kind == "switch"):
                raise ValueError("Only switch ports must omit IP addresses")
        if self.kind == "switch" and self.routes:
            raise ValueError("Switches do not route")
        if self.kind != "endpoint" and self.services:
            raise ValueError("Only endpoints host services")
        if self.ospf and self.kind != "router":
            raise ValueError("Only routers participate in the OSPF model")
        ports = {p.name: p for p in self.interfaces}
        for route in self.routes:
            if route.port not in ports:
                raise ValueError(f"Unknown route interface on {self.id}")
            if route.prefix.version != ports[route.port].ip.version:
                raise ValueError(
                    f"Route and interface IP family differ on {self.id}:{route.port}"
                )
        return self


class Link(Model):
    id: Id
    a: str = Field(max_length=97)
    b: str = Field(max_length=97)
    up: bool = True
    cost: int = Field(1, ge=1, le=65535)


class Rule(Model):
    at: Id
    source: Prefix = IPv4Network("0.0.0.0/0")
    destination: Prefix = IPv4Network("0.0.0.0/0")
    service: Id | None = None
    action: Action
    port: Id | None = None
    direction: Literal["in", "out"] | None = None

    @model_validator(mode="after")
    def check_scope(self):
        if self.source.version != self.destination.version:
            raise ValueError("Rule source and destination must use the same IP family")
        if (self.port is None) != (self.direction is None):
            raise ValueError("A scoped rule requires both port and direction")
        return self


class Check(Model):
    id: Id
    label: Label
    source: Id
    destination: Id
    service: Id
    expect: Action


class Dependency(Model):
    """A service prerequisite reached from the original client."""

    destination: Id
    service: Id
    requires_destination: Id
    requires_service: Id

    @property
    def application(self):
        return self.destination, self.service

    @property
    def prerequisite(self):
        return self.requires_destination, self.requires_service


def validate_dependencies(dependencies, kinds):
    unique(
        ((d.application, d.prerequisite) for d in dependencies), "service dependency"
    )
    incoming = defaultdict(int)
    edges = defaultdict(list)
    for d in dependencies:
        if any(
            kinds.get(node[0]) != "endpoint" for node in (d.application, d.prerequisite)
        ):
            raise ValueError("Service dependencies require endpoint destinations")
        edges[d.application].append(d.prerequisite)
        incoming.setdefault(d.application, 0)
        incoming[d.prerequisite] += 1
    queue = deque(node for node, count in incoming.items() if count == 0)
    visited = 0
    while queue:
        node = queue.popleft()
        visited += 1
        for target in edges[node]:
            incoming[target] -= 1
            if incoming[target] == 0:
                queue.append(target)
    if visited != len(incoming):
        raise ValueError("Service dependencies must be acyclic")


class Topology(Model):
    devices: list[Device] = Field(min_length=1, max_length=4096)
    links: list[Link] = Field(max_length=8192)
    rules: list[Rule] = Field(default_factory=list, max_length=4096)
    checks: list[Check] = Field(max_length=1024)
    dependencies: list[Dependency] = Field(default_factory=list, max_length=128)

    @model_validator(mode="after")
    def references(self):
        for rows, label in [
            (self.devices, "device"),
            (self.links, "link"),
            (self.checks, "check"),
        ]:
            unique((row.id for row in rows), label)
        kinds = {d.id: d.kind for d in self.devices}
        enabled_routers = [d for d in self.devices if d.ospf]
        if (
            len(enabled_routers) > 64
            or sum(len(d.interfaces) for d in enabled_routers) > 256
        ):
            raise ValueError(
                "The OSPF lab model supports up to 64 routers and 256 participating ports"
            )
        ports = {f"{d.id}:{p.name}": p for d in self.devices for p in d.interfaces}
        unique((p.ip.ip for p in ports.values() if p.ip), "IP address")
        unique(
            (end for link in self.links for end in (link.a, link.b)), "link attachment"
        )
        for link in self.links:
            if (
                link.a not in ports
                or link.b not in ports
                or link.a.split(":")[0] == link.b.split(":")[0]
            ):
                raise ValueError(f"Invalid ends of link {link.id}")
        for rule in self.rules:
            if kinds.get(rule.at) not in {"endpoint", "router"}:
                raise ValueError("Rules require an endpoint or router")
            if rule.port is not None and f"{rule.at}:{rule.port}" not in ports:
                raise ValueError(f"Unknown rule interface on {rule.at}")
        for c in self.checks:
            if c.source == c.destination or any(
                kinds.get(k) != "endpoint" for k in (c.source, c.destination)
            ):
                raise ValueError(f"Check {c.id} needs two distinct endpoints")
        validate_dependencies(self.dependencies, kinds)
        return self


class Failure(Model):
    kind: Literal[
        "router", "switch", "link", "interface", "route", "vlan", "subnet", "dns"
    ]
    target: str = Field(min_length=1, max_length=97)
