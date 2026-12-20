"""Import a narrow, explicit subset of IOS-style lab configuration text."""

from dataclasses import dataclass
from ipaddress import (
    IPv4Address,
    IPv4Interface,
    IPv4Network,
    ip_address,
    ip_interface,
    ip_network,
)

from .models import Device, Route, Rule, Topology

MAX_CONFIG_LENGTH = 65536
MAX_CONFIG_LINES = 2000
PORT_SERVICES = {
    ("tcp", "22"): "ssh",
    ("tcp", "80"): "http",
    ("tcp", "443"): "https",
    ("tcp", "53"): "dns",
    ("udp", "53"): "dns",
    ("tcp", "ssh"): "ssh",
    ("tcp", "www"): "http",
    ("tcp", "http"): "http",
    ("tcp", "https"): "https",
    ("tcp", "domain"): "dns",
    ("udp", "domain"): "dns",
}


def ipv4_netmask(address, mask, interface=False):
    """IOS takes a netmask, so reject an otherwise legal wildcard host mask."""
    dotted = IPv4Address(mask)
    parsed = (
        IPv4Interface(f"{address}/{dotted}")
        if interface
        else IPv4Network(f"{address}/{dotted}")
    )
    if parsed.netmask != dotted:
        raise ValueError("Expected a contiguous IPv4 netmask")
    return parsed


def acl_address(tokens):
    if tokens[0] == "any":
        return IPv4Network("0.0.0.0/0"), tokens[1:]
    if tokens[0] == "host" and len(tokens) >= 2:
        return IPv4Network(f"{IPv4Address(tokens[1])}/32"), tokens[2:]
    if len(tokens) < 2:
        raise ValueError("Expected any, host IP, or IP wildcard")
    wildcard = IPv4Address(tokens[1])
    mask = IPv4Address(int(wildcard) ^ 0xFFFFFFFF)
    try:
        network = IPv4Network(f"{tokens[0]}/{mask}", strict=False)
    except ValueError as exc:
        raise ValueError("Non-contiguous or invalid ACL wildcard/address") from exc
    if network.netmask != mask:
        raise ValueError("Non-contiguous ACL wildcards are unsupported")
    return network, tokens[2:]


def acl_entry(tokens):
    if len(tokens) < 4 or tokens[0] not in {"permit", "deny"}:
        raise ValueError("Expected an extended ACL permit or deny entry")
    action, protocol, *rest = tokens
    source, rest = acl_address(rest)
    if not rest:
        raise ValueError("ACL destination is missing")
    destination, rest = acl_address(rest)
    service = None
    if protocol in {"tcp", "udp"} and len(rest) == 2 and rest[0] == "eq":
        service = PORT_SERVICES.get((protocol, rest[1]))
        if service is None:
            raise ValueError(f"Unsupported {protocol} destination port {rest[1]}")
    elif protocol == "icmp" and not rest:
        service = "icmp"
    elif protocol != "ip" or rest:
        raise ValueError(
            "Use ip, icmp, or tcp/udp with a supported destination eq port"
        )
    return {
        "source": source,
        "destination": destination,
        "service": service,
        "action": action,
    }


@dataclass(frozen=True)
class RouteCommand:
    family: int
    args: list[str]
    line: int


class IOSImport:
    def __init__(self, device: Device, port_map: dict[str, str] | None):
        self.device = device
        self.ports = {port.name: port for port in device.interfaces}
        self.port_map = port_map or {}
        if any(name not in self.ports for name in self.port_map.values()):
            raise ValueError("Port mapping references an unknown topology interface")
        if len(set(self.port_map.values())) != len(self.port_map):
            raise ValueError("Port mapping must be one-to-one")
        self.context = ("global", "")
        self.acls = {}
        self.bindings = {}
        self.routes: list[RouteCommand] = []
        self.declared_ports = set()
        self.configured_addresses = set()
        self.has_config = False

    def port(self, name):
        target = self.port_map.get(name, name.replace("/", "_"))
        if target not in self.ports:
            raise ValueError(f"Unknown interface {name}; supply a port mapping")
        return self.ports[target]

    def router_only(self):
        if self.device.kind != "router":
            raise ValueError("This command requires a router")

    def switch_only(self):
        if self.device.kind != "switch":
            raise ValueError("This command requires an access switch")

    def line(self, tokens, number):
        command = tokens[0]
        if (
            tokens in (["exit"], ["end"], ["enable"], ["configure", "terminal"])
            or command == "hostname"
            and len(tokens) == 2
        ):
            self.context = ("global", "")
        elif command == "interface" and len(tokens) == 2:
            port = self.port(tokens[1])
            if port.name in self.declared_ports:
                raise ValueError(f"Duplicate interface section {port.name}")
            self.declared_ports.add(port.name)
            self.has_config = True
            self.context = ("interface", port.name)
        elif tokens[:2] in (["ip", "route"], ["ipv6", "route"]):
            self.router_only()
            family = 4 if command == "ip" else 6
            self.routes.append(RouteCommand(family, tokens[2:], number))
            self.has_config = True
            self.context = ("global", "")
        elif tokens[:3] == ["ip", "access-list", "extended"] and len(tokens) == 4:
            self.router_only()
            name = tokens[3]
            if name in self.acls:
                raise ValueError(f"Duplicate ACL section {name}")
            self.acls[name] = []
            self.has_config = True
            self.context = ("acl", name)
        elif command == "vlan" and len(tokens) == 2:
            self.switch_only()
            vlan = int(tokens[1])
            if not 1 <= vlan <= 4094:
                raise ValueError("VLAN must be in the range 1–4094")
            self.context = ("vlan", tokens[1])
            self.has_config = True
        elif tokens == ["ipv6", "unicast-routing"]:
            self.router_only()
            self.context = ("global", "")
        elif self.context[0] == "interface":
            self.interface_line(self.ports[self.context[1]], tokens)
        elif self.context[0] == "acl":
            if command != "remark":
                self.acls[self.context[1]].append(acl_entry(tokens))
        elif self.context[0] == "vlan" and command == "name" and len(tokens) > 1:
            pass  # The model has VLAN IDs, no VLAN display-name registry.
        else:
            raise ValueError(f"Unsupported command: {' '.join(tokens)}")

    def interface_line(self, port, tokens):
        if tokens == ["shutdown"]:
            port.up = False
        elif tokens == ["no", "shutdown"]:
            port.up = True
        elif tokens[0] == "description" and len(tokens) > 1:
            pass
        elif tokens[:2] == ["ip", "address"] and len(tokens) == 4:
            self.router_only()
            self.set_address(port, ipv4_netmask(tokens[2], tokens[3], interface=True))
        elif tokens[:2] == ["ipv6", "address"] and len(tokens) == 3:
            self.router_only()
            ip = ip_interface(tokens[2])
            if ip.version != 6 or "/" not in tokens[2]:
                raise ValueError("Use an IPv6 address and CIDR prefix length")
            self.set_address(port, ip)
        elif tokens == ["switchport", "mode", "access"]:
            self.switch_only()
        elif tokens[:3] == ["switchport", "access", "vlan"] and len(tokens) == 4:
            self.switch_only()
            vlan = int(tokens[3])
            if not 1 <= vlan <= 4094:
                raise ValueError("VLAN must be in the range 1–4094")
            port.vlan = vlan
        elif tokens[:2] == ["ip", "access-group"] and len(tokens) == 4:
            self.router_only()
            acl, direction = tokens[2:]
            if direction not in {"in", "out"}:
                raise ValueError("An ACL attachment needs the in or out direction")
            key = port.name, direction
            if key in self.bindings:
                raise ValueError(f"Duplicate ACL binding for {port.name} {direction}")
            self.bindings[key] = acl
        else:
            raise ValueError(f"Unsupported interface command: {' '.join(tokens)}")

    def set_address(self, port, ip):
        if port.name in self.configured_addresses:
            raise ValueError("The model supports only one address per interface")
        self.configured_addresses.add(port.name)
        port.ip = ip

    def static_route(self, command):
        args = command.args
        if command.family == 4 and len(args) >= 3:
            prefix = ipv4_netmask(args[0], args[1])
            rest = args[2:]
        elif command.family == 6 and len(args) >= 2:
            if "/" not in args[0]:
                raise ValueError(
                    "IPv6 route prefixes must include a CIDR prefix length"
                )
            prefix = ip_network(args[0])
            rest = args[1:]
        else:
            raise ValueError("Static route requires a prefix and a next-hop address")
        if prefix.version != command.family:
            raise ValueError("Route prefix has the wrong IP family")
        try:
            hop = ip_address(rest[0])
            port = None
            rest = rest[1:]
        except ValueError:
            port = self.port(rest[0])
            if len(rest) < 2:
                raise ValueError("Specify the interface and next-hop address") from None
            hop = ip_address(rest[1])
            rest = rest[2:]
        if hop.version != command.family:
            raise ValueError("Next-hop address has the wrong IP family")
        if port is None:
            matching = [
                p
                for p in self.ports.values()
                if p.ip.version == hop.version and hop in p.ip.network
            ]
            if len(matching) != 1:
                raise ValueError(
                    "Next hop needs exactly one on-link interface or an explicit interface"
                )
            port = matching[0]
        metric = int(rest[0]) if rest else 1
        if len(rest) > 1 or not 1 <= metric <= 254:
            raise ValueError("Use a single static route distance in the range 1–254")
        return Route(prefix=prefix, via=hop, port=port.name, metric=metric)

    def finish(self):
        if not self.has_config:
            raise ValueError(
                "No supported interface, route, ACL or VLAN configuration was found."
            )
        routes = []
        for command in self.routes:
            try:
                routes.append(self.static_route(command))
            except ValueError as exc:
                raise ValueError(f"Line {command.line}: {exc}") from exc
        self.device.routes = routes

        rules = []
        for (port, direction), acl in self.bindings.items():
            if acl not in self.acls:
                raise ValueError(f"Unknown ACL {acl} attached on {port} {direction}")
            scope = {"at": self.device.id, "port": port, "direction": direction}
            rules.extend(Rule(**scope, **entry) for entry in self.acls[acl])
            # The native RouteProof model has explicit allow-by-default device
            # chains. An attached IOS ACL has an implicit final IPv4 deny.
            rules.append(Rule(**scope, action="deny"))
        return rules


def import_configuration(
    topology: Topology, device: str, config: str, port_map: dict[str, str] | None = None
) -> Topology:
    """Preview a selected device's static/ACL configuration without modifying input.

    Ports, links, services, layout and OSPF flags remain as modeled in the
    topology unless an accepted interface command explicitly updates a port.
    Static routes and ACL rules for the selected device are replaced.
    """
    if not config.strip() or len(config) > MAX_CONFIG_LENGTH:
        raise ValueError(f"Configuration must contain 1–{MAX_CONFIG_LENGTH} characters")
    config_lines = config.splitlines()
    if len(config_lines) > MAX_CONFIG_LINES:
        raise ValueError(f"Configuration exceeds {MAX_CONFIG_LINES} lines")
    changed = topology.model_copy(deep=True)
    selected = next((d for d in changed.devices if d.id == device), None)
    if selected is None or selected.kind not in {"router", "switch"}:
        raise ValueError("Select an existing router or switch")
    parser = IOSImport(selected, port_map)
    for number, raw in enumerate(config_lines, 1):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("!"):
            parser.context = ("global", "")
            continue
        try:
            parser.line(line.split(), number)
        except (ValueError, IndexError) as exc:
            raise ValueError(f"Line {number}: {exc}") from exc
    imported = parser.finish()
    changed.rules = [rule for rule in changed.rules if rule.at != device] + imported
    return Topology.model_validate(changed.model_dump(mode="json"))
