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

Implement an interface outage fault named `port` with a device:port target. It must affect only one enabled port, preserve both ends of the cable configuration and leave the original topology intact. Reject an invalid or already-down target. Update the schema, simulation, sweep, UI selector and reference documentation. (14)

Add tests proving that a local outage on edge:primary triggers the standby and that disabling access:p1 isolates only Lab A. Include exact cable assertions, the deny outcome and one HTTP validation case. (12)

Explain why merely hiding a port in Cytoscape would fail the objective. (4)

## Part D — Find a graph bug · 15 marks · 15 minutes

Write a three-device graph with two parallel cables from A to B and one cable from B to C. Assert the correct bridges and articulation points. Locally change cuts to skip every edge back to the parent. Demonstrate a test failure, give the low-value argument, restore the implementation and rerun the test. Submit the test and diagnosis. (15)

## Part E — Review a result · 15 marks · 20 minutes

1. Repeat the forwarding benchmark into your working copy. Give the units, five-run statistic, excluded work and what the accuracy column means. (6)
2. Calculate the accuracy of an always-failure predictor for this fixture and explain why it is unsuitable for exam readiness. (4)
3. Describe one change to reduce repeated switch work. Identify the state that would invalidate the cached answer. (5)

## Examiner's key

<details>
<summary>Show expected observations and marking guidance</summary>

**A.** Remove the server's route to 192.0.2.0/24. The request visits pc, r, srv. The reply starts and stops at srv, with no matching route for 192.0.2.10. One component remains. Reversing the comparison recovers q. An explicit deny must identify a rule and can stop the request before reaching srv.

**B.** For example use 10.42.10.13/24 with gateway 10.42.10.1 on access:p4. Ten checks should pass. Seven permits reroute when Primary goes down, with zero regressions. Seven regress when Core's VLAN changes. Three explicit Edge denies still pass. A broad preceding permit exposes all three lab-to-records checks. Faculty was already allowed. Require a read of history before and after preview.

**C.** Port failure should change Interface.up, leaving Link.up and the peer intact. Both graph construction and carrier already inspect port state. Expect five continuing exchanges on Backup after the Edge failure. On access:p1 Lab A loses portal and DNS, and the records deny becomes unverified. Other sources remain healthy. Reject unknown targets with 422. Award full credit only if tests fail against the unmodified version and pass with the change. Update the sweep count expectation for the new kind.

**D.** Only B—C is a bridge. B is the only articulation. One parallel cable is the reverse of the DFS tree cable. The other lowers low[B] to discovery[A]. Skipping both makes A—B look like a bridge.

**E.** Median wall time in milliseconds, separate tracemalloc peak in KiB. The script excludes HTTP, SQL, UI and generation. Four groups in five fail, so always predicting failure scores 80% but misses every valid path. Memoizing per-snapshot VLAN connectivity or source-port trees can reduce repeat searches. Invalidate on cable, port, VLAN or device changes. Preserve predecessor cable IDs for traces.

A suggested mastery threshold is 80/100 with working regression tests and an explanation of the difference between physical and forwarding reachability.

</details>
