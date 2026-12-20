# Five-minute placement demonstration

## Version 2.0 recruiter walkthrough

| Time | Action | Explanation |
|---|---|---|
| 0:00–0:40 | Open the live site and point out the campus topology and seven baseline requirements. | Define the expected services and the explicit deny policies before discussing routes. |
| 0:40–1:40 | Open Change gate, load the backup-route-removed proposal and select dual failures, run the comparison and inspect Primary. | Normal operation passes 7/7. With primary loss the accepted model still passes 7/7 and the proposal passes 3/7. The gate evaluates 160 matched cases. |
| 1:40–2:20 | Inspect a lab-to-portal failure and animate the request and reply. | The request takes Backup. Core R2 cannot return traffic to the labs. The physical topology stays connected. |
| 2:20–3:00 | Preview the verified correction and retest. | Reinstalling the backup return route clears all newly introduced failures. Existing single points of failure produce an honest warning. |
| 3:00–3:50 | Open the lab editor and try an IPv6, OSPF, or dependency example. | Explain the selected model, its controls and its limits. A DNS prerequisite can propagate a service failure to the exam portal. |
| 3:50–4:30 | Show the network-validation workflow and its JSON evidence. | The same engine provides the CLI exit code and the API result. |
| 4:30–5:00 | Show the benchmark and independent Linux ICMP lab results. | Compare the actual delivered or dropped packets with the RouteProof predictions, and describe the tested scope. |

## Original topology walkthrough

Start the local app before presenting. Open Meridian Campus, select Baseline and keep [the matrix](REHEARSAL.md) and [benchmarks](../benchmarks/validation.md) in nearby tabs. If the demo database has unrelated changes, create a fresh project using examples/campus.json and use its baseline.

| Time | Action | Explanation |
|---|---|---|
| 0:00–0:35 | Point out two labs, faculty, portal, DNS and records. | “We need both labs to reach the exam portal and DNS. Only faculty should reach records. These seven checks define readiness for this fictional scenario.” |
| 0:35–1:12 | Select Lab A → Exam portal. Toggle Return path. Open Edge R1 and look at metrics 5 and 50. | “The diagram draws the exact ports' cables chosen by forwarding. Each direction does its own prefix lookup. The physical cost view answers a different question.” |
| 1:12–1:55 | Choose Simulate failure → Link failure → Primary. Inspect rerouted checks, then Back to snapshot. | “Five permitted exchanges moved to the backup. The two records denies still stop at Edge. Both routers remain present even though the selected cable changed.” |
| 1:55–2:43 | Simulate VLAN isolation on Core R2's primary port. Open Graph analysis and one failed check. | “There is still one physical component. The preferred static route remains because its local link is live. Neighbor resolution fails on the mismatched VLAN. Five checks regress.” |
| 2:43–3:22 | Back to snapshot. Simulate DNS service unavailable on dns. Inspect the impact report and configuration diff. | “Both DNS requirements fail. IP delivery still succeeds. HTTPS is modeled independently, so I need both service checks for readiness.” |
| 3:22–4:15 | Save as snapshot named Resolver disabled. Under Versions compare the baseline and child. Back to snapshot and open the child again. Preview rollback to Baseline. | “The comparison shows two regressions. Reversing it shows two recoveries. This preview does not alter history. Saving it would append another version.” |
| 4:15–4:43 | Open the baseline and select Rehearse faults. Show the ranked rows and open the primary cable scenario. | “These 64 experiments share a baseline. The rehearsal previews the checks at risk. Opening a scenario saves the full report.” |
| 4:43–5:00 | Show the 1,002-device benchmark row. | “This benchmark checks a constructed mix of known faults. It measures the local model. I would validate equipment-specific behavior in a separate lab.” |

**If asked about novelty**, credit Batfish and existing verification tools. Explain the check identity rules, physical versus forwarding demonstration and audit workflow. **If asked to debug live**, use the three-device fixture and remove srv:0. Predict the missing reply before running it.
