"""The JSON contract. Accept broken networks, reject ambiguous references."""

from ipaddress import IPv4Address, IPv4Interface, IPv4Network
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Id = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-][A-Za-z0-9_.-]{0,47}$")]
Label = Annotated[str, Field(min_length=1, max_length=96, pattern=r"^[^\x00]+$")]
Action = Literal["permit", "deny"]


class Model(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, allow_inf_nan=False
    )


class Interface(Model):
    name: Id
    ip: IPv4Interface | None = None
    vlan: int = Field(1, ge=1, le=4094)
    up: bool = True


class Route(Model):
    prefix: IPv4Network
    port: Id
    via: IPv4Address
    metric: int = Field(1, ge=1, le=65535)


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
        if any(route.port not in names for route in self.routes):
            raise ValueError(f"Unknown route interface on {self.id}")
        return self


class Link(Model):
    id: Id
    a: str = Field(max_length=97)
    b: str = Field(max_length=97)
    up: bool = True
    cost: int = Field(1, ge=1, le=65535)


class Rule(Model):
    at: Id
    source: IPv4Network = IPv4Network("0.0.0.0/0")
    destination: IPv4Network = IPv4Network("0.0.0.0/0")
    service: Id | None = None
    action: Action


class Check(Model):
    id: Id
    label: Label
    source: Id
    destination: Id
    service: Id
    expect: Action


class Topology(Model):
    devices: list[Device] = Field(min_length=1, max_length=4096)
    links: list[Link] = Field(max_length=8192)
    rules: list[Rule] = Field(default_factory=list, max_length=4096)
    checks: list[Check] = Field(max_length=1024)

    @model_validator(mode="after")
    def references(self):
        for rows, label in [
            (self.devices, "device"),
            (self.links, "link"),
            (self.checks, "check"),
        ]:
            unique((row.id for row in rows), label)
        kinds = {d.id: d.kind for d in self.devices}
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
        for c in self.checks:
            if c.source == c.destination or any(
                kinds.get(k) != "endpoint" for k in (c.source, c.destination)
            ):
                raise ValueError(f"Check {c.id} needs two distinct endpoints")
        return self


class Failure(Model):
    kind: Literal["router", "switch", "link", "route", "vlan", "subnet", "dns"]
    target: str = Field(min_length=1, max_length=97)
