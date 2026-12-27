# RouteProof 2.0 network models

The existing static campus fixture and saved snapshots remain usable. New fields
are optional in JSON. All examples are synthetic, locally evaluated and can be
loaded in the dashboard or validated through the CLI.

Version 2.0.1 displays the prerequisite exchanges independently in the dashboard's Trace subject selector. A reroute of a passing prerequisite counts as a forwarding-path change even when the main request and reply use their original cables. The Cisco importer rejects metadata-only files to avoid silently replacing a device's configured routes with an empty list.

## IPv6 forwarding lab

Open [ipv6.json](../examples/ipv6.json). A workstation on
`2001:db8:10::/64` reaches a resolver on `2001:db8:20::/64` through a router.
These are documentation networks. The endpoint default routes use `::/0`.

Each routed interface has exactly one numbered IPv4 or IPv6 address. A router
may have ports of different families. Prefixes and next hops must match the
egress interface family, and a request requires same-family source and
destination addresses. The IPv6 model accepts numbered unicast interfaces and
next hops without link-local zones, rejecting multicast and unspecified
addresses. Route selection filters by address family, applies
longest-prefix matching, chooses the preferred route protocol and then the
lowest metric within that protocol. Neighbor resolution uses the exact modeled
interface and VLAN.

| Command | Expected result |
|---|---|
| `python -m routeproof examples/ipv6.json` | DNS requirement passes. |
| `python -m routeproof examples/ipv6.json --fail subnet pc:nic` | DNS fails when the workstation loses an on-link gateway. |
| `python -m routeproof examples/ipv6.json --fail interface r:right` | DNS fails when the routed interface loses availability. |

An IPv6 rule specifies both source and destination as IPv6 prefixes, using
`::/0` for a wildcard. IPv4 rules retain their existing `0.0.0.0/0` defaults.
An example scoped filter is:

```json
{
  "at": "r",
  "source": "2001:db8:10::/64",
  "destination": "2001:db8:20::/64",
  "service": "dns",
  "action": "deny",
  "port": "left",
  "direction": "in"
}
```

The model uses configured next-hop ownership as a simple abstraction of
neighbor resolution. It omits dual-stack interfaces, link-local neighbors,
NDP/ARP messages, SLAAC, translation, multicast, router advertisements and
extension headers. It does not perform protocol discovery.

## OSPF-style steady-state lab

The [FRRouting validation lab](../labs/frr/README.md) exports this diamond to
Containerlab and checks the predicted next hops and costs against live Linux
routes. It also includes a separate eBGP policy exercise. Run
`python -m labs.frr.verify` to check the recorded trials without Docker.

Open [ospf.json](../examples/ospf.json). Four routers form a diamond. The two
northern transit links each cost 2, and the two southern transit links each cost
5. Both hosts have static default routes. The routers set `"ospf": true`; no
remote static routes exist in this starting fixture.

```mermaid
flowchart LR
    PC["Lab PC"] --- R1["Edge R1"]
    R1 -- 2 --- R2["North R2"]
    R2 -- 2 --- R4["Core R4"]
    R1 -- 5 --- R3["South R3"]
    R3 -- 5 --- R4
    R4 --- S["Resolver"]
```

The model has a single area and undirected point-to-point link costs. It
creates an adjacency only when two enabled routers have a direct, active cable,
matching interface network and address family, and matching access VLAN.
Advertised prefixes are connected routes whose ports have carrier. A stub
prefix advertisement adds one modeled cost unit. Link costs come from the
existing topology link's `cost` field.

For each participating router and address family, Dijkstra's shortest path
calculation records the cheapest first-hop interface and address. Each learned
route has the advertising router's path cost plus one. A routing decision
chooses longest prefix first, with connected routes preferred over static
routes and static routes over OSPF-style routes for equal prefix length.
Within a source protocol the lower metric wins. Equal costs use deterministic
first-hop ordering for SPF and deterministic input ordering for static routes.
The actual request and reply are then evaluated by the separate forwarding
engine and every normal policy and VLAN check still applies.

| Experiment | Model result |
|---|---|
| Baseline | Lab DNS passes through R2 in each direction, cost 5 to the remote LAN prefix. |
| `--fail link North-1` | R3 becomes the next hop, path cost 11, request and reply pass. |
| `--fail vlan r1:north` | Neighbor adjacency is absent even with carrier, and the alternate route passes. |
| Disable both northern and southern paths | Lab DNS fails because no remote route can be learned. |

Run `python -m routeproof examples/ospf.json --fail link North-1` and inspect the
request trace. OSPF-derived routes are explicitly labeled. An analysis of an
OSPF-enabled snapshot includes `routing_tables` keyed by each participating
router ID. Rows record `prefix`, `port`, `via` (null for connected routes),
`metric` and `protocol` (`connected`, `static` or `ospf`). They are active
route candidates, including learned entries, before the per-packet route
selection step. The model bounds
work to 64 participating routers and 256 participating ports. Its results
describe a recalculated steady state; there are no LSAs, hello or dead timers,
areas, DR/BDR, shared switched-link adjacencies, ECMP, redistribution,
authentication, OSPFv2/v3 protocol packets or convergence time predictions.
The model's static route preference is fixed, so the IOS administrative
distance values imported below provide relative static route priority only.

## Client service prerequisites

[service-dependency.json](../examples/service-dependency.json) extends the
fictional campus with one declarative requirement:

```json
{
  "destination": "exam",
  "service": "https",
  "requires_destination": "dns",
  "requires_service": "dns"
}
```

The application request and its independent reply are checked first. If they
pass, each prerequisite is evaluated from the **original client** to the
prerequisite endpoint, including policy, service availability and the return
route. Transitive prerequisites are checked once, and duplicate edges and
cycles are rejected when the topology is validated. The report explains the
first failed prerequisite while preserving the main application's request and
reply path. Deny checks continue to validate explicit isolation independently.

Run `python -m routeproof examples/service-dependency.json --fail dns dns`.
The baseline fixture loses only the two DNS checks. In the new fixture the two
exam checks also fail because the declared client prerequisite is unavailable.
The three faculty/records requirements continue to pass. This model uses
explicit prerequisites rather than real DNS names, caches, recursive queries
or server-to-server dependency traffic.

## IOS-style configuration import

RouteProof imports local text into a copy of an existing synthetic topology.
It selects an existing router or access switch. Devices and links must already
exist because a configuration text dump alone does not identify the actual
remote cable endpoints. The parser supports these command forms using the
spelling shown:

| Purpose | Accepted forms |
|---|---|
| Context | `hostname NAME`, `interface NAME`, `exit`, `end`, `!` comment |
| Interface state | `shutdown`, `no shutdown` |
| Numbered router port | `ip address ADDRESS NETMASK`, `ipv6 address ADDRESS/PREFIX` |
| Access switch | `vlan NUMBER`, `switchport mode access`, `switchport access vlan NUMBER` |
| Static IPv4 routes | `ip route NETWORK NETMASK [INTERFACE] NEXT_HOP [DISTANCE]` |
| Static IPv6 routes | `ipv6 route PREFIX [INTERFACE] NEXT_HOP [DISTANCE]` |
| Named extended IPv4 ACL | `ip access-list extended NAME`, followed by supported entries |
| Attach an ACL | `ip access-group NAME in` or `ip access-group NAME out` inside a routed interface |

Supported ACL entries use `permit` or `deny`, followed by `ip`, `icmp` or
`tcp`/`udp`. Addresses are `any`, `host ADDRESS`, or `ADDRESS WILDCARD` using
a contiguous wildcard. TCP/UDP entries require a supported logical destination
service using `eq`. The whitelist includes TCP 22/SSH, TCP 80/HTTP, TCP
443/HTTPS and TCP or UDP 53/domain. The modeled protocol and port map to a
logical service label; the model does not track transport-layer flags or
source ports. A native RouteProof rule is globally scoped by default and uses
implicit permit, whereas imported ACL attachment chains have an explicit
implicit-deny equivalent at the end. Each ingress and egress chain is evaluated
in its configured order at that stage of forwarding.

The parser preserves selected interface attributes until a supported command
changes them. It replaces the selected device's entire static route and ACL
collections, including removing omitted entries. Make sure the input is the
complete intended route and attached ACL configuration. Device/link status,
other devices, topology wiring, existing VLANs of routed ports, OSPF
enablement and service dependencies stay as modeled. To infer the output
interface of a static route, exactly one modeled interface must contain the
next-hop address. Otherwise specify the interface explicitly. More than one
address command on an interface is rejected. Ports can use existing topology
names, slash-normalized IOS names (for example `GigabitEthernet0/0` becomes
`GigabitEthernet0_0`), or an explicit mapping.

A small import proof uses the actual [core-ios.txt](../examples/core-ios.txt)
fixture. It deliberately omits the backup static route to the Lab network.

```python
from pathlib import Path
from routeproof.engine import compare, simulate
from routeproof.importer import import_configuration
from routeproof.models import Failure, Topology

base = Topology.model_validate_json(Path("examples/campus.json").read_bytes())
mapping = {
    "GigabitEthernet0/0": "lan30",
    "GigabitEthernet0/1": "primary",
    "GigabitEthernet0/2": "standby",
}
candidate = import_configuration(
    base, "core", Path("examples/core-ios.txt").read_text(), mapping
)
fault = Failure(kind="link", target="Primary")
print(compare(base, candidate)["regressions"])
print(compare(simulate(base, fault), simulate(candidate, fault))["regressions"])
```

The first list is empty. The second identifies four newly failing requirements:
the two laboratory DNS checks and the two examination portal checks. This
demonstrates why normal-operation validation alone misses loss of redundancy.

Unsupported commands, unknown attachments, ambiguous next hops, non-contiguous
wildcards and wrong address families produce errors instead of pretending to
translate them. Interface descriptions, hostname, VLAN display names and
comments are accepted as metadata, without modifying topology labels. The
parser accepts a maximum of 65,536 characters and 2,000 lines. It is a
documented IOS-style teaching subset, with no CLI access, device discovery,
recursive static next-hop resolution, trunks, dynamic protocol configuration,
numbered ACL shorthand, ACL sequence statements, IPv6 IOS ACL syntax,
vendor-specific commands or configuration deployment. IPv6 rules and the
OSPF-style option are configured in RouteProof JSON.

## Tests and independent validation

Run `python -m pytest -q tests/test_network_extensions.py`. The independent
assertions exercise IPv6 request/reply paths and rule families, the OSPF
diamond's primary and alternate links, the intended missing backup route,
interface ACL ordering and implicit deny, access VLANs, invalid input and the
DNS dependency impact. The supplied [Packet Tracer worksheets](PACKET_TRACER.md)
are still a separate opportunity for independent observations.
