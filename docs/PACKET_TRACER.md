# Independent checks in Cisco Packet Tracer

The installed Packet Tracer 7.3 process exited on launch during version 2.0 verification. The independent [Linux ICMP lab results](V2_RELEASE.md#independent-linux-network-lab) cover selected static-routing outcomes. The Packet Tracer observation fields below remain unfilled until that simulator can run.

Use two blank, isolated Packet Tracer workspaces. Every address and service here belongs to a fictional lab. Enter the network commands inside Packet Tracer. RouteProof reads the JSON model locally and never connects to Packet Tracer or a campus network.

The tables below contain predictions. The RouteProof cases have been exercised in Python. The Packet Tracer observations are left for a separate lab run. Save a copy of each working baseline before changing it. Record the Packet Tracer version, device models, screenshots and any discrepancies in the worksheet at the end.

## How to compare

1. Sketch the expected request and reply paths from the address table.
2. Build the lab and collect observations before opening the corresponding RouteProof report. This reduces the temptation to explain away a disagreement.
3. On a virtual PC, open **Desktop → Command Prompt**. Use Realtime for setup. In Simulation mode filter for ARP, ICMP and DNS, then use Capture/Forward to inspect requests and replies. Wait for the switch links to settle and repeat an initial ping after ARP completes.
4. In RouteProof, import the indicated JSON as a project or use the supplied Meridian Campus baseline. Run one fault per clean baseline. The [API reference](API.md) gives the simulation body format. Record the affected check's `reason`, `forward_links`, `reverse_links` and `steps`.
5. Compare packet delivery, route choice and service availability separately. A successful ping tests ICMP reachability. A DNS check also requires a functioning resolver.

Cisco's [Simulation mode exercise](https://contenthub.netacad.com/legacy/CCNA/ITN/5.02/hu/course/files/3.3.3.3%20Packet%20Tracer%20-%20Explore%20a%20Network%20Instructions.pdf#page=2) illustrates event inspection. Its [DNS lab](https://contenthub.netacad.com/legacy/CCNA/ITN/5.02/hu/course/files/10.2.2.8%20Packet%20Tracer%20-%20DNS%20and%20DHCP%20Instructions.pdf#page=3) uses `nslookup` on a simulated PC.

## Lab 1 · Can a server receive a request but fail to reply?

Use [routed.json](../tests/fixtures/routed.json). Drag a PC, a 2911 router and a Server into a new workspace. Connect PC FastEthernet0 to router GigabitEthernet0/0 and Server FastEthernet0 to router GigabitEthernet0/1. Use copper crossover for direct host-to-router links, or select automatic cabling and check the port numbers. The two cables represent isolated Ethernet segments. No VLAN tags are configured on these hosts.

| Device | IPv4 address | Mask | Gateway | DNS |
| --- | --- | --- | --- | --- |
| PC | 192.0.2.10 | 255.255.255.0 | 192.0.2.1 | 198.51.100.53 |
| Server | 198.51.100.53 | 255.255.255.0 | 198.51.100.1 | Leave blank |

Enter addresses under **Desktop → IP Configuration**. The simulated server's default gateway supplies the same return hop as the fixture's single static route for this client. Other destinations are outside this comparison.

Decline the initial setup dialog if it appears. Enter this on the router.

```text
enable
configure terminal
hostname R
interface GigabitEthernet0/0
 ip address 192.0.2.1 255.255.255.0
 no shutdown
exit
interface GigabitEthernet0/1
 ip address 198.51.100.1 255.255.255.0
 no shutdown
end
show ip interface brief
show ip route
```

Both connected networks should appear. On Server, choose **Services → DNS**, turn it on and add two A records, `desk.lab.test` and `reply.lab.test`, pointing to `198.51.100.53`. Use the second name during the fault to avoid reusing a cached answer. Save the file as `desk-base.pkt`.

### Trial 1 · Baseline

On PC run `ping 192.0.2.1`, `ping 198.51.100.53` and `nslookup desk.lab.test`. Expect replies and the configured address. In RouteProof inspect check `q`. Its request crosses cables A then B and its reply crosses B then A.

### Trial 2 · Lost return route

Clear the Server default gateway or set it to 0.0.0.0. Keep the IP, mask and resolver running. In Simulation mode run `nslookup reply.lab.test` from PC. Inspect whether the query arrives at Server and whether a usable response reaches PC. From the router, a ping to the server uses the directly connected network and can still succeed.

Run `{"kind":"route","target":"srv:0"}` in RouteProof. It removes the server's static return route. Expect `q` to fail with a missing reply route at srv while the physical graph remains connected. A server that got the request still needs a route to 192.0.2.10. Restore its gateway and repeat the lookup.

### Trial 3 · Service outage

Reopen `desk-base.pkt`. Turn DNS off on Server without changing its addressing. Try `ping 198.51.100.53` and `nslookup reply.lab.test`. Compare the expected successful ping and failed fresh lookup to `{"kind":"dns","target":"srv"}`. RouteProof reports the service unavailable after delivery and skips the reply trace. It uses the presence of a service name, without simulating DNS records, caching, timeouts or response codes. Turn DNS back on and retry.

## Lab 2 · Which failures deserve a backup route?

Build the lab and server portion of [campus.json](../examples/campus.json). Use two 2911 routers, two 2960 switches, two PCs and two Servers. The [2911 has three Ethernet interfaces](https://www.cisco.com/c/en_in/products/collateral/routers/2900-series-integrated-services-routers-isr/data_sheet_c78_553896.html). Substitute equivalent interface names if the simulated model differs. This subset omits Faculty, the Staff switch, Records and the associated policy. Compare only the lab DNS and exam flows.

| Cable | First port | Second port |
| --- | --- | --- |
| Lab-A | PC A Fa0 | Access Fa0/1 |
| Lab-B | PC B Fa0 | Access Fa0/2 |
| Labs-uplink | Access Fa0/3 | Edge G0/0 |
| Primary | Edge G0/1 | Core G0/1 |
| Backup | Edge G0/2 | Core G0/2 |
| Server-uplink | Core G0/0 | Rack Fa0/1 |
| Portal | Rack Fa0/2 | Exam Fa0 |
| Resolver | Rack Fa0/3 | DNS Fa0 |

Use crossover for router-to-router cables and straight-through for switch connections. Match ports explicitly so the two transit paths remain distinguishable. The isolated /30 Ethernet links stand in for the two transit segments with VLAN IDs 90 and 91.

| Host | Address with /24 mask | Gateway | DNS server |
| --- | --- | --- | --- |
| PC A | 10.42.10.11 | 10.42.10.1 | 10.42.30.12 |
| PC B | 10.42.10.12 | 10.42.10.1 | 10.42.30.12 |
| Exam | 10.42.30.11 | 10.42.30.1 | Leave blank |
| DNS | 10.42.30.12 | 10.42.30.1 | Leave blank |

On DNS, turn on the DNS service and add A records `exam.lab.test` and `spare.lab.test` for 10.42.30.11. Enable HTTPS under **Services → HTTP** on Exam where available. If the simulator lacks HTTPS, record only the DNS and IP results. RouteProof's HTTPS check models service availability and path delivery. It makes no prediction about a browser's TLS behavior.

### Configure the LAN switches

On Access enter the following. On Rack repeat the block with `Rack` as hostname and VLAN 30 in both places where 10 appears. All three ports on each switch are access ports. Cisco's [2960 configuration guide](https://www.cisco.com/c/en/us/td/docs/switches/lan/catalyst2960/software/release/15-0_1_se/configuration/guide/scg2960/swvlan.pdf#page=10) explains the port mode and membership commands.

```text
enable
configure terminal
hostname Access
vlan 10
exit
interface range FastEthernet0/1 - 3
 switchport mode access
 switchport access vlan 10
end
show vlan brief
```

### Configure Edge

```text
enable
configure terminal
hostname Edge
interface GigabitEthernet0/0
 ip address 10.42.10.1 255.255.255.0
 no shutdown
exit
interface GigabitEthernet0/1
 ip address 10.42.90.1 255.255.255.252
 no shutdown
exit
interface GigabitEthernet0/2
 ip address 10.42.91.1 255.255.255.252
 no shutdown
exit
ip route 10.42.30.0 255.255.255.0 10.42.90.2 5
ip route 10.42.30.0 255.255.255.0 10.42.91.2 50
end
show ip interface brief
show ip route
```

### Configure Core

```text
enable
configure terminal
hostname Core
interface GigabitEthernet0/0
 ip address 10.42.30.1 255.255.255.0
 no shutdown
exit
interface GigabitEthernet0/1
 ip address 10.42.90.2 255.255.255.252
 no shutdown
exit
interface GigabitEthernet0/2
 ip address 10.42.91.2 255.255.255.252
 no shutdown
exit
ip route 10.42.10.0 255.255.255.0 10.42.90.1 5
ip route 10.42.10.0 255.255.255.0 10.42.91.1 50
end
show ip interface brief
show ip route
```

The trailing numbers are IOS administrative distances. A larger value makes the backup a [floating static route](https://www.cisco.com/c/en/us/support/docs/dial-access/floating-static-route/118263-technote-nexthop-00.html). RouteProof uses a single lower-is-better `metric` for equal prefixes. This lab aligns their order of preference. The physical graph's cable cost is independent. These routers have no alternate recursive routes to a failed transit subnet.

From both PCs, ping the gateway and 10.42.30.11. Run `nslookup exam.lab.test`. If HTTPS is available open `https://10.42.30.11` from the simulated PC browser. Verify Edge and Core use the 10.42.90.x peers for the remote LAN routes. Save `campus-base.pkt` and reopen it before each remaining trial.

### Trial 4 · Direct carrier failure

From privileged EXEC mode on Edge disable the primary interface.

```text
configure terminal
interface GigabitEthernet0/1
 shutdown
end
show ip interface brief
show ip route
```

Inspect Core too. Verify both sides have lost the primary link. If the simulator leaves one side up, disable G0/1 on that side as well and record this adjustment. After routes settle, expect Edge to use 10.42.91.2 and Core to use 10.42.91.1. Repeat the pings and `nslookup spare.lab.test`. Inspect actual egress ports in Simulation mode. The names of the traversed routers alone cannot identify which cable was used.

Compare with `{"kind":"link","target":"Primary"}`. The full campus model reroutes five checks without regressions. The two lab DNS and two lab portal checks use Backup in both directions. The fifth is the omitted faculty path. As an extension disable G0/2 too and observe loss of cross-campus delivery. Restore both ends with `no shutdown` or reload the baseline.

### Trial 5 · Only the reply changes

From the clean baseline on Core remove just the preferred route to the labs.

```text
configure terminal
no ip route 10.42.10.0 255.255.255.0 10.42.90.1 5
end
show ip route
```

Run `nslookup spare.lab.test` from PC A. The request should cross Primary while the reply crosses Backup. Check both route tables and packet directions. Compare `{"kind":"route","target":"core:0"}` against the original campus snapshot. RouteProof reports four rerouted lab checks. The two distinct routes still deliver both directions. Reinstall the static route by omitting the leading `no` or reopen the baseline.

### Trial 6 · One lab loses its VLAN

On Access move only PC A into an unused access VLAN.

```text
configure terminal
vlan 99
exit
interface FastEthernet0/1
 switchport access vlan 99
end
show vlan brief
show interfaces FastEthernet0/1 switchport
```

Wait for link state to settle. Repeat gateway pings and fresh DNS lookups on both PCs. Expect PC A to lose the gateway while PC B still reaches the resolver. Observe ARP if needed. The cable can remain up.

Compare `{"kind":"vlan","target":"access:p1"}`. The model selects an unused VLAN automatically. Its two lab A service checks fail and the lab A Records deny check becomes unverified because the request never reaches the ACL. The physical graph is still connected. Packet Tracer uses an untagged host on an isolated access port, while RouteProof checks matching VLAN labels across ports. Compare loss of delivery, allowing different diagnostic wording and VLAN numbers. Restore Fa0/1 to VLAN 10.

## Evidence worksheet

Copy this table into a lab journal and attach the relevant routing tables, switch output or event screenshots. Mark any feature unavailable in the installed simulator as untested.

| Trial | RouteProof prediction | Packet Tracer observation | Evidence and explanation |
| --- | --- | --- | --- |
| 1 | q passes through R both ways | | |
| 2 | Request arrives, no reply route | | |
| 3 | Delivery works, DNS unavailable | | |
| 4 | Backup carries request and reply | | |
| 5 | Reply alone changes transit link | | |
| 6 | Lab A loses gateway, Lab B works | | |

If results differ, first match the addresses, subnet masks, enabled ports, gateway settings and selected routes. Check whether the observation concerns startup or steady state. RouteProof omits ARP timing, MAC learning, spanning-tree transitions and routing convergence. An unresolved mismatch is a useful regression case. Save the smallest topology that reproduces it and state the expected direction and service in a new test alongside [test_forwarding.py](../tests/test_forwarding.py).
