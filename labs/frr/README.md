# Where does traffic go when the preferred link disappears?

The [RouteProof diamond](../../examples/ospf.json) predicts a cost of **5 through R2** and **11 through R3** after the northern link fails. Four Linux routers running FRRouting made the same choices in both directions across three failures and three repairs. A separate eBGP experiment used the same cables to show how policy changes the preferred path.

[OSPF observations](evidence/ospf.json) · [BGP observations](evidence/bgp.json) · [OSPF configurations](configs/ospf) · [BGP configurations](configs/bgp) · [Offline verifier](verify.py)

```mermaid
flowchart LR
    PC["PC · 192.0.2.10"] --- R1["R1 · AS 65001"]
    R1 ---|"North-1 · 2"| R2["R2 · AS 65002"]
    R2 ---|"North-2 · 2"| R4["R4 · AS 65004"]
    R1 ---|"South-1 · 5"| R3["R3 · AS 65003"]
    R3 ---|"South-2 · 5"| R4
    R4 --- S["Server · 198.51.100.53"]
```

The numbers beside links are OSPF costs. The private AS numbers belong to the separate BGP experiment. An ICMP echo from the PC to the server checks bidirectional IPv4 connectivity. The fixture names the server as a resolver, but this probe does not check a DNS service.

## Reproduce the result

Use Python 3.11 or newer in a RouteProof environment. From the repository root, check the saved results before starting any containers.

```sh
python -m pip install -r requirements-dev.txt -c requirements.lock
python -m labs.frr.verify
python -m pytest -q tests/test_frr_labs.py
```

For a new live run, use a dedicated local Linux Docker engine that supports named endpoint interfaces. The saved run used Engine 29.1.3 on Docker Desktop and FRRouting 8.4.4 on Ubuntu 24.04. The build needs internet access. The six nodes use synthetic addresses, dedicated bridges and no published ports. Run only the supplied image in an isolated lab. Each container gets NET_ADMIN. On the four routers, the Ubuntu FRR daemons also require SYS_ADMIN. The runner mounts no host folders, credentials or Docker socket.

```sh
docker build -t routeproof-frr:lab labs/frr
python -m labs.frr.measure ospf
python -m labs.frr.measure bgp
```

Each command saves a new timestamped JSON file under `labs/frr/runs/`. Pass its path to `python -m labs.frr.verify` to replay the checks. Use `--trials 1` with a measurement command for a quick run. The runner removes the six containers and six networks on normal exit and on handled errors. After a forced shutdown, check `docker ps -a` and `docker network ls` against the printed run prefix before removing any leftovers.

## OSPF result

| State | R1 next hop toward server | R4 next hop toward PC | Predicted cost | Installed cost |
|---|---|---|---:|---:|
| Healthy | 10.0.12.2 | 10.0.24.1 | 5 | 5 |
| North-1 down | 10.0.13.2 | 10.0.34.1 | 11 | 11 |
| Restored | 10.0.12.2 | 10.0.24.1 | 5 | 5 |

R1 and R4 advertise their endpoint LANs as passive interfaces with a cost of one. The transit links use point-to-point OSPFv2 in area 0. The preferred path costs 2 + 2 + 1. The alternative costs 5 + 5 + 1. The exporter reads transit costs from the fixture. The [RouteProof model](../../routeproof/ospf.py) computes each prediction independently of the measured routes.

**Why wait for more than a neighbor?** During development, R1 reported full adjacencies before its routing table contained the remote LAN. The runner checks the installed route, Linux next hop and an actual reply before accepting a state. In the final run, the first OSPF baseline required 17 probe rounds. Thirteen startup probes missed. The recorded transition probes all received replies. Short gaps between probes can still go undetected.

## BGP result

The two candidates at R1 are `65002 65002 65004` through R2 and `65003 65004` through R3. [R2](configs/bgp/r2/frr.conf) prepends its own AS once. [R1](configs/bgp/r1/frr.conf) sets inbound local preference on the northern neighbor.

| Test | North preference | South preference | Selected at R1 |
|---|---:|---:|---|
| Baseline | 200 | 100 | R2 despite the extra AS |
| Equal preference | 100 | 100 | R3 with the shorter path |
| Reinstate policy | 200 | 100 | R2 |
| Withdraw North-1 | Unavailable | 100 | R3 |
| Recover North-1 | 200 | 100 | R2 |

R4 used R3 for its return route throughout this recording. This produced asymmetric forwarding when R1 preferred R2. The ping still succeeded. The test checks BGP against explicit policy expectations, including all valid AS paths at R1. RouteProof’s existing shortest-path engine predicts only the OSPF experiment.

## Time to observe stable forwarding

| Protocol and change | Trial 1 | Trial 2 | Trial 3 | Median |
|---|---:|---:|---:|---:|
| OSPF withdrawal | 1,859 ms | 1,500 ms | 1,484 ms | 1,500 ms |
| OSPF restoration | 11,344 ms | 10,735 ms | 8,297 ms | 10,735 ms |
| BGP withdrawal | 1,344 ms | 1,625 ms | 1,547 ms | 1,547 ms |
| BGP restoration | 2,735 ms | 2,515 ms | 2,891 ms | 2,735 ms |

The controller starts its monotonic clock before changing both ends of North-1. Each sample checks Linux next hops on R1 and R4 and sends one ping from the PC. A valid window ends with three consecutive successful rounds on the expected forward path. OSPF also requires the predicted reverse next hop. The last sample must agree with FRR in both directions. The controller verifies all four routers’ active neighbors and checks costs or candidate paths before accepting that window.

The timestamp is the end of that last sample. Docker command overhead, host load, polling, the three-sample rule and the 150 ms pause between rounds affect each value. The numbers measure this setup’s time to confirm forwarding. They cannot rank protocols, quantify continuous packet loss or predict hardware convergence. The sample covers a single diamond and three cycles per protocol.

## Wiring and export

| Segment | First endpoint | Second endpoint |
|---|---|---|
| Lab | pc eth1 · 192.0.2.10/24 | r1 eth1 · 192.0.2.1/24 |
| North-1 | r1 eth2 · 10.0.12.1/30 | r2 eth1 · 10.0.12.2/30 |
| North-2 | r2 eth2 · 10.0.24.1/30 | r4 eth1 · 10.0.24.2/30 |
| South-1 | r1 eth3 · 10.0.13.1/30 | r3 eth1 · 10.0.13.2/30 |
| South-2 | r3 eth2 · 10.0.34.1/30 | r4 eth2 · 10.0.34.2/30 |
| Resolver | r4 eth3 · 198.51.100.1/24 | srv eth1 · 198.51.100.53/24 |

To regenerate the two Containerlab bundles, choose fresh destination folders. The exporter never overwrites an existing directory.

```sh
python -m labs.frr.export ospf labs/frr/runs/export-ospf
python -m labs.frr.export bgp labs/frr/runs/export-bgp
```

Each bundle contains a JSON-formatted YAML topology, interface plans and four FRR configurations. The saved [OSPF](configs/ospf/topology.clab.yml) and [BGP](configs/bgp/topology.clab.yml) exports passed the [Containerlab schema](https://github.com/srl-labs/containerlab/blob/main/schemas/clab.schema.json). The live trials used Docker bridges. Containerlab deployment itself was outside these measurements.

On a Linux host set up for Containerlab, build the same image and deploy one bundle at a time. Substitute `bgp` for `ospf` in the paths to run the policy topology.

```sh
containerlab deploy -t labs/frr/configs/ospf/topology.clab.yml
docker exec clab-routeproof-ospf-r1 vtysh -c "show ip ospf neighbor"
docker exec clab-routeproof-ospf-r1 vtysh -c "show ip route 198.51.100.0/24"
docker exec clab-routeproof-ospf-pc ping -c 3 198.51.100.53
containerlab destroy -t labs/frr/configs/ospf/topology.clab.yml
```

The exporter supports the named diamond only. It rejects unsupported layouts, down links, VLAN mismatches and extra routing policies. Each numbered network uses its own link. The lab does not emulate tagged switching or the dashboard’s full policy engine.

Further reading is available in the [FRR OSPF manual](https://docs.frrouting.org/en/latest/ospfd.html), [FRR BGP manual](https://docs.frrouting.org/en/latest/bgp.html) and [Containerlab Linux node guide](https://containerlab.dev/manual/kinds/linux/).
