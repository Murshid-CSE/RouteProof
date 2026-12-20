# RouteProof 2.0 interview practice

Use these questions after the [100 fundamentals](INTERVIEW.md). For each answer, open the corresponding source file and reproduce one result. The examples and benchmarks are synthetic. Be prepared to explain how you reviewed, tested and modified the project and disclose coding assistance when asked.

## Change validation and reliability

**101. What improvement did 2.0 introduce over basic failure simulation?**

It evaluates accepted and proposed configurations against the same set of fault identities. A difference in normal-state results alone cannot expose latent redundancy loss. `resilience_compare` reports regressions, recoveries, changed paths, decision conditions and tested corrections.

**102. Demonstrate the missing-backup problem without the UI.**

Run `python -m routeproof.gate examples/campus.json examples/backup-route-removed.json --max-faults 2 --summary`. Both versions pass 7/7 normally. After the Primary outage, the proposal passes 3/7 while the accepted model still passes 7/7. The CLI exits 1.

**103. Which specific route is missing and why are four checks affected?**

Core R2 lacks `10.42.10.0/24` via `10.42.91.1` on `standby`. Both labs can send DNS and exam requests through the backup, but Core cannot forward replies. The faculty subnet retains its backup route. The lab records denies are enforced upstream at Edge.

**104. Derive the 160-scenario count.**

The campus has 39 distinct individual gate fault identities. Sixteen are physical cables, routers or switches. Depth 1 includes one normal case plus 39 single faults. Depth 2 adds C(16, 2) = 120 unordered physical pairs, giving 160. It does not pair every interface or DNS fault.

**105. Why use attachment identity as well as link ID?**

An ID can be reused when a cable is rewired. An old cable failure and a new attachment failure must be distinct experiments. The gate uses an unordered pair of port references plus link ID. A missing identity is already impaired on that side and becomes a no-op.

**106. What is the difference between a regression and a pre-existing failure?**

A stable intent with `passed=True` on the accepted side and `False` on the proposed side is a regression. A requirement that already fails in the same fault scenario remains a pre-existing failure. The gate warns about existing exposure and blocks newly introduced failures or normal-state violations.

**107. Why does a corrected campus gate receive WARNING and not PASS?**

The restored route removes newly broken checks. Router and switch single points of failure still exist in the accepted and corrected topology. The model reports these pre-existing fault outcomes as warnings. Passing the gate's regression policy does not guarantee every failure scenario passes.

**108. Why block removal of an intent or service prerequisite?**

Otherwise a configuration could make the test set easier and mask a broken requirement. Stable intent identity includes source, destination, service and expected action. Removed service dependencies are separately recognized. Reviewers need evidence that requirements remain enforced.

**109. What is the correction algorithm?**

It enumerates bounded structural reversions from the accepted to proposed JSON, independently applies each to a copy, validates the revised topology and retests the shared cases. A suggestion must remove at least one violation, introduce none, preserve proposed safeguards and avoid new untested fault identities. It returns up to three candidates ordered by remaining violations.

**110. Why might correction search return no candidate?**

Some changes require coordinated edits. Restoring only a link whose port was removed is invalid, for example. Search is bounded to 12 independent differences by default and cannot synthesize an unseen valid gateway. The engineer can create a revised proposal and run the gate again.

**111. How does the CLI integrate with GitHub?**

The workflow checks out the proposed revision and loads the accepted campus JSON from the base commit. It runs the same engine used by HTTP, writes JSON evidence and returns 1 for BLOCK, 0 for PASS or WARNING, and 2 for input errors. `--strict` also rejects WARNING. A repository's branch protection can require the check before merge.

**112. What is the runtime complexity of fault analysis?**

For S cases and a per-topology evaluation cost E, differential evaluation is approximately O(S × E) for each side. At paired physical depth the case count includes O(P²) pairs for P physical identities. A bounded number of corrections multiplies that work. Browser limits reject oversized inputs, while the CLI permits a larger scenario budget.

**113. Why count potential service exchanges before executing the gate?**

Many permit checks can depend on the same long service graph. A small device count alone does not bound the number of traversals. The browser estimates work across both versions and the maximum correction trials. Over-budget requests receive a 422 with a suggestion to reduce the coverage or use the CLI.

**114. What does `blocking` mean in a scenario report?**

It is the deduplicated set of gate violations attributable to that case. A newly failing stable intent is counted in its scenario. Removed intents, missing dependencies and normal-state failures are counted in normal operation. This avoids multiplying one deleted safeguard by every fault row.

## Routing, policies and network models

**115. What is the route selection order after IPv6 and OSPF support?**

Filter to the destination's address family, choose the longest matching prefix, prefer connected over static over modeled OSPF at equal prefix length, then choose the lowest metric and use insertion order for exact ties.

**116. Does IPv6 support imply dual-stack hosts?**

One configured numbered address belongs to each routed port. A router can have separate ports in different address families, but a single port is not dual-stack in this model. It validates route family consistency, rejects unsupported link-local and multicast addressing, and models neighbor reachability with an IP-to-port index.

**117. How does the OSPF-style graph differ from the physical graph?**

It contains enabled router-to-router neighbors with a direct active cable, matching address family, matching subnet and VLAN. The physical graph contains all active devices and cables regardless of addressing and VLAN. The OSPF graph is built separately for each family.

**118. Explain the SPF result for the diamond fixture.**

The northern links each cost 2. The southern links each cost 5. The route to the remote stub adds one cost unit, so the northern route has cost 5 versus 11 via the south. Removing `North-1` eliminates that adjacency, and the modeled SPF picks the southern route after recomputation.

**119. Does RouteProof implement OSPFv2 or OSPFv3 protocol exchanges?**

It models the resulting steady-state route selection from directly connected active neighbors and advertised connected prefixes. It has no LSAs, hello timers, database synchronization, area boundaries, designated routers or convergence timing. Use a genuine simulator or device lab to validate those behaviors.

**120. Why compare OSPF cost with NetworkX and forwarding outcomes independently?**

NetworkX provides a reference calculation for the shortest cost on the same constructed graph. A matching SPF result does not prove packet delivery. Independent forwarding tests exercise egress, VLANs, routes, policies and reverse delivery. The tests cross-check both aspects.

**121. What Cisco configuration features can the importer parse?**

It supports a documented subset of routed interface addresses and shutdown state, access switch VLAN settings, IPv4 and IPv6 static routes and named extended IPv4 ACLs with supported entries and directional attachment. Port mapping translates IOS interface names to the topology IDs. Unsupported commands produce a line-level error.

**122. Does importing modify a router?**

The API returns a validated candidate copy and comparison. It replaces the selected modeled device's static routes and ACL chains; it sends no protocol or management commands. The input remains unchanged. An empty metadata-only import is rejected to avoid accidental route deletion.

**123. Why is an imported ACL's unmatched behavior different from native global rules?**

Native chains use explicit first-match rules and default permit. An attached IOS-style extended ACL ends with an implicit IPv4 deny, so the importer emits a final scoped deny rule. Each scope and direction is evaluated separately. The importer documents its logical service abstraction.

**124. Why is a DNS dependency evaluated from the original client?**

The client's ability to reach a resolver may differ from the application server's connectivity. A prerequisite declares a separate service exchange from the original source. The engine visits each transitive prerequisite once, validates request and reply, and fails the application check when a prerequisite fails.

**125. Why reject dependency cycles?**

A dependency DAG describes a finite set of prerequisite exchanges. A cycle would require a service to depend on itself transitively. Topological traversal detects cycles during input validation so the forwarding engine operates on defined dependencies.

**126. Why store dependency paths separately from the main application path?**

An application request and reply can both succeed while a prerequisite fails or reroutes. Separate cable traces and direction outcomes preserve the evidence. The comparison includes prerequisite path signatures and the UI can inspect the resolver path independently.

**127. What happens if an HTTPS request reaches its server but the reply route is missing?**

The forward trace has a successful delivery outcome and its cable list remains valid. The reverse trace identifies the last reachable forwarding node and the failed lookup. The check fails, and the UI marks the failed reply path while showing the successful request path normally.

## Full-stack engineering and validation

**128. How does the hosted demo differ from the local application?**

Vercel serves built static assets and FastAPI functions. Each hosted instance uses a temporary seeded SQLite database and disallows shared project, snapshot and saved-simulation writes. Stateless previews run the real Python engine. Local Compose uses persistent PostgreSQL and allows project and snapshot history.

**129. Why does hosted stateless comparison accept entire topology objects?**

Visitors can edit and compare isolated drafts in their browser without storing shared data. Pydantic validates every request. Body, topology, scenario, potential-exchange and response limits constrain compute and payload size.

**130. Which changes were made during the final engineering audit?**

The audit added direction-specific and prerequisite traces, dependency-only path change detection, exact blocking counts, rejected metadata-only imports, bounded browser work, corrected asynchronous gate state, preserved JSON drafts across navigation, exposed interface failures and improved visual ACL and service editing. Regression tests reproduce these behaviors.

**131. How are older stored reports kept readable?**

New trace fields have optional defaults in the API response and frontend. Older reports retain their recorded engine version, outcome and original path arrays. The UI falls back to the legacy aggregate result when direction-specific evidence is absent.

**132. How did you independently verify actual packet delivery?**

The `labs/kernel_validation.py` script creates disposable lab containers connected via dedicated Docker bridges and uses real Linux ICMP exchanges. Five scenarios agree with model predictions. The experiment explicitly withdraws the primary static routes and disables interfaces to align with the model. It validates those static IPv4 outcomes only.

**133. What evidence can you cite on a résumé?**

The documented 160-case differential sweep, 36 new check-failure occurrences across 11 cases, restored correction, 1,000/1,000 synthetic forwarding labels, 1,253-graph NetworkX atlas reference tests, and 5/5 independent ICMP observations. State the scope of each measurement. Include CI, public demo and code links.

**134. How would you debug a discrepancy in a new topology?**

Reduce the model to the smallest source, destination and relevant forwarding nodes. Check interface state and address families, inspect selected prefixes and exact cable attachments, then replay request and reply independently. Reproduce with a controlled independent lab where possible and add the expected result as a regression fixture.

**135. What would you do to extend this toward a production system?**

Add verified vendor parsing and normalized configuration provenance, expand routing and policy semantics, use authorization and tenant isolation, introduce asynchronous jobs and resource quotas for large suites, and validate against real or virtual authorized equipment. Explain each tradeoff rather than claiming existing production equivalence.
