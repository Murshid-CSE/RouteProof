# Practical examination

**Duration** 120 minutes. **Total** 100 marks. Work on a local branch or extracted copy. Use only synthetic inputs. You may read the source and documentation. Record the initial test result, a prediction before each experiment, commands, a patch and final results. Avoid using the answer key until you finish.

## Part A — Diagnose an outage · 20 marks · 20 minutes

1. Make a copy of tests/fixtures/routed.json. Keep all links and addresses intact. Introduce exactly one missing static route that allows the DNS request to arrive but prevents its reply. Predict both node lists and component count. (6)
2. Demonstrate the regression and its recovery with CLI comparisons in both directions. Include the exact lookup that fails. (8)
3. Explain why an ACL that denies the request produces different evidence even if the user also sees a timeout. (6)

## Part B — Change the campus · 20 marks · 25 minutes

1. Starting from examples/campus.json, add a third lab workstation on an unused VLAN 10 address and a new switch port, default route, cable and unique coordinates. Give it the same three requirements as Lab A. (8)
2. Show which requirements change when only the primary cable fails and when only Core's primary VLAN changes. Explain why the counts differ. (6)
3. Put a broad permit before the existing deny at Edge. Save a candidate and identify which records checks change. Preview a restoration and prove the history count is unchanged. (6)

## Part C — Extend the engine · 30 marks · 40 minutes

Implement a new generic logical-service outage with kind `service` and an `endpoint:service` target. The existing `dns` kind remains supported. The fault must remove exactly one advertised service from a copy, leaving interfaces, routes, links and other hosted services intact. Reject unknown devices, absent services and repeated failures. Update the model, simulation, UI selector, CLI examples and documentation. Decide whether the generic fault belongs in the existing single-fault rehearsal or as separate coverage, and update the count accordingly. (14)

Add tests proving that `exam:https` fails both lab portal requirements while faculty access and DNS stay healthy, that the original snapshot is unchanged, and that a prerequisite service failure propagates in `service-dependency.json`. Include exact reason or direction assertions and an HTTP validation case. (12)

Explain why merely changing a service icon in Cytoscape would fail the objective and how the new type can preserve old stored reports. (4)

## Part D — Find a graph bug · 15 marks · 15 minutes

Write a three-device graph with two parallel cables from A to B and one cable from B to C. Assert the correct bridges and articulation points. Locally change cuts to skip every edge back to the parent. Demonstrate a test failure, give the low-value argument, restore the implementation and rerun the test. Submit the test and diagnosis. (15)

## Part E — Review a result · 15 marks · 20 minutes

1. Run the change gate on the missing-backup proposal at depth 2. State the normal pass counts, primary outage pass counts, number of shared scenarios, CLI exit code and corrected decision. (7)
2. Repeat the forwarding benchmark into your working copy. Give the units, statistic, excluded work and why an always-failure predictor would score 80% here. (5)
3. Describe one change to reduce repeated switch work, and identify what must invalidate the cache. (3)

## Examiner's key

<details>
<summary>Show expected observations and marking guidance</summary>

**A.** Remove the server's route to 192.0.2.0/24. The request visits pc, r, srv. The reply starts and stops at srv, with no matching route for 192.0.2.10. One component remains. Reversing the comparison recovers q. An explicit deny must identify a rule and can stop the request before reaching srv.

**B.** For example use 10.42.10.13/24 with gateway 10.42.10.1 on access:p4. Ten checks should pass. Seven permits reroute when Primary goes down, with zero regressions. Seven regress when Core's VLAN changes. Three explicit Edge denies still pass. A broad preceding permit exposes all three lab-to-records checks. Faculty was already allowed. Require a read of history before and after preview.

**C.** Remove `https` from the `exam` endpoint on a deep copy. The two lab exam checks fail because IP delivery succeeds but HTTPS is unavailable. DNS and faculty access remain healthy; explicit lab-to-records denies still hold. A DNS prerequisite outage in the dependency fixture blocks both lab portal and both DNS checks. Reject unknown and repeated targets with 422. Award full credit only if new tests fail before implementation and pass after it. Keep the old `dns` fault and stored report schema valid.

**D.** Only B—C is a bridge. B is the only articulation. One parallel cable is the reverse of the DFS tree cable. The other lowers low[B] to discovery[A]. Skipping both makes A—B look like a bridge.

**E.** The gate tests 160 scenarios including normal operation (7/7 to 7/7). Primary loss is 7/7 to 3/7 and the proposal exits 1 (`BLOCK`). The restored backup route clears new regressions but still receives `WARNING` because of existing fault exposure. The forwarding benchmark measures median wall time in milliseconds and separate tracemalloc peak in KiB, excluding HTTP, SQL, UI and generation. Four groups in five fail, so always predicting failure scores 80% but misses every valid path. A per-snapshot VLAN-connectivity cache must invalidate on cable, port, VLAN or device changes. Preserve cable IDs for traces.

A suggested mastery threshold is 80/100 with working regression tests and an explanation of the difference between physical and forwarding reachability.

</details>
