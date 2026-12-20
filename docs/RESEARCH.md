# Project scope and precedents

Version 2.0 extends the original student implementation with paired configuration and failure analysis, a policy-driven decision gate, verified independent reversion previews, a scoped Cisco configuration importer, IPv6 and a simplified link-state model. These are engineering contributions within this codebase. Established tools such as Batfish already provide richer network configuration and resilience verification. See [change validation](CHANGE_GATE.md) and [network extensions](NETWORK_EXTENSIONS.md) for current behavior.

The practical question is whether two lab groups can use an exam portal, find the resolver and remain isolated from faculty records during a proposed change. All names and addresses are synthetic. The operator can investigate a failure on a laptop without router images, credentials or network access to the campus.

## Established approaches

| Tool | Documented capability | How it influenced this design |
|---|---|---|
| [Batfish failure analysis](https://batfish.readthedocs.io/en/latest/notebooks/linked/analyzing-the-impact-of-failures-and-letting-loose-a-chaos-monkey.html) and [change validation](https://batfish.readthedocs.io/en/latest/notebooks/linked/introduction-to-forwarding-change-validation.html) | Builds network models from snapshots, simulates failed components and searches for traffic whose forwarding changes. | Compare the same requirements in two versions. RouteProof limits the question to listed endpoint and service pairs, avoiding vendor configuration parsing and exhaustive header analysis. |
| [Forward Networks digital twin](https://www.forwardnetworks.com/lp/what-is-a-digital-twin/) and [Forward Predict](https://www.forwardnetworks.com/blog/lf/forward-predict-know-before-you-act/) | The vendor describes collected network state, path queries and proposed route or policy changes evaluated on a model. | Store a reviewable record separately from the input. RouteProof uses user-supplied JSON only. Vendor statements here describe scope, without independent performance verification. |
| [Cisco Packet Tracer](https://learningnetwork.cisco.com/s/article/packet-tracer-and-alternative-lab-solutions) and [Cisco data sheet](https://www.cisco.com/c/dam/en_us/training-events/netacad/course_catalog/docs/Cisco_PacketTracer_DS.pdf) | Interactive network labs, real-time and simulation modes, protocol visualization and configuration practice. | Rebuild a small case separately and compare observable behavior. RouteProof focuses on repeatable, automated assertions. |

## Contributions in this repository

- A compact, validated JSON language ties access ports to actual cables, static next hops, service names and independent requirements. A three-device fixture is small enough to trace by hand.
- The case study deliberately puts two different faults on the same transit pair. A cable outage activates a floating static route. VLAN mismatch leaves carrier up and stops resolution. The graph can stay connected in both cases.
- Forward and return traces keep link identity through parallel edges. The report flags a surviving path change, a failed requirement and a changed requirement separately.
- The deny verdict requires a matching forward deny decision. An unrelated outage can leave isolation unverified. This distinction is useful when explaining a readiness decision to an examiner.
- A generated 64-case rehearsal and two benchmark suites connect implementation, measurements, debugging and interview practice.

These are implementation and teaching contributions. Prior work already establishes snapshot comparison, graph analysis, failure simulation and network verification. No claim of algorithmic novelty, vendor equivalence or measured production reliability is made.

## Scope decisions

The original static IPv4, access VLAN and logical service model now also handles IPv6, simplified single-area SPF and explicit service prerequisites. The project excludes protocol convergence, NAT, live data collection and unconstrained policy synthesis. See [the specifications](SPEC.md) and [network extensions](NETWORK_EXTENSIONS.md) for exact contracts. The Packet Tracer worksheets and independent Linux ICMP lab provide ways to investigate disagreements.
