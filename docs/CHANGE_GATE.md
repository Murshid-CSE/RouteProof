# Automated network change validation

The gate compares each declared endpoint/service requirement in two saved versions under the same set of modeled faults. A baseline cable outage can activate a floating static route. A proposed change can accidentally remove that safety margin even when its normal-state checks all pass.

## Reproduce the hidden failure

Use the synthetic Meridian Campus fixture and the candidate version with Core R2's backup return route to the Labs subnet removed.

```sh
python -m routeproof.gate examples/campus.json examples/backup-route-removed.json --max-faults 2 --output gate-report.json --summary
```

| Scenario | Original | Proposed | Physical components |
| --- | ---: | ---: | ---: |
| Normal | 7/7 | 7/7 | 1 |
| Primary cable outage | 7/7 | 3/7 | 1 |

The four new failures under primary cable loss affect both labs' DNS and exam services. Requests reach the servers through Backup. The replies stop on Core R2 because the remaining route to `10.42.10.0/24` has lost carrier.

The suggested correction reinstalls the route to that subnet via `10.42.91.1` on `standby`. The gate proves the recovery by evaluating the corrected candidate under the same fault scenarios. The corrected version clears the new failures. Existing failures across other scenarios still produce a warning. A correction is a topology JSON preview that can be independently rerun and reviewed.

## Decision conditions

| Decision | Condition |
| --- | --- |
| BLOCK | Any declared candidate requirement fails in normal operation, there are no declared candidate requirements, an existing requirement is removed or its intent is changed, a declared service prerequisite is removed, or any fault scenario introduces a regression of a previously passing requirement. |
| WARNING | No blocking condition applies, but the candidate has unmet requirements under faults, a surviving request/reply path changes, a service prerequisite is introduced, or the component inventory changes. |
| PASS | Every criterion passes and none of the warning conditions applies. |

An intent consists of source, destination, service and expected outcome. An unrelated outage should never count as a successful deny-policy check. See the software specification for the forwarding model.

The result reports each scenario's passed/total counts, physical components, new failures, recoveries, reroutes, added/removed intents and full failure traces. `blocking` identifies the violations counted toward the decision. Removed safeguards count once in the normal row. Separate prerequisite cable traces participate in reroute detection. A report is a decision on the stated requirements and fault model. It has no authority to deploy network configurations.

## Fault coverage and limits

- Normal state is included once. Both versions run the union of individual active router, switch, link, interface and DNS service outages.
- Component IDs identify devices and interface targets. A cable's identity also includes its sorted pair of port attachments, so a reused cable ID after rewiring is a separate modeled fault. An absent or already failed component is treated as impaired and applying its failure has no further effect.
- At depth 2, all unordered combinations of two link/router/switch outages are added. Interface and DNS outages remain individual scenarios. Some physical pairs are redundant because one failed component can disable another. All pairs remain visible for consistent coverage.
- Route deletions are configuration edits. A numeric route index is unstable between revisions, so it does not serve as an automatic shared fault identity. The existing single-topology rehearsal and explicit multi-failure simulation still support route, subnet and VLAN faults.
- The campus fixture has 40 scenarios at depth 1 and 160 at depth 2, including normal state. The default scenario budget is 256. Exceeding the budget returns an input error, so a partial suite cannot silently pass the gate.
- The browser additionally estimates the main and prerequisite service exchanges across both topology versions and possible corrections. It rejects comparisons over its documented budget before evaluation, and limits analysis response size. The offline CLI remains available for larger jobs.
- The engine runs the same forwarding simulation for every scenario. It models state and policy outcomes for synthetic or authorized lab input. It excludes timing, probabilistic reliability, convergence transients, observed production traffic and automated change execution.
- Correction search independently reverts up to 12 structural differences by default. A suggested candidate must restore at least one actual gate violation, preserve declared candidate intents and prerequisites, and introduce no new gate violation or untested component identity. Passing candidate checks must stay passing, except when a restored prerequisite reveals a failing check also present in the accepted model under that scenario. The gate returns up to three previews, with the fewest remaining violations first. Multi-edit repairs and new routes that were absent from both snapshots are outside this search. If the combined change needs coordinated edits, engineers can prepare a revised proposal and retest it.

## CLI behavior

Omit `--summary` to emit JSON on stdout unless `--output` is supplied. Use `--max-faults 1` for individual faults, `--max-faults 2` for pairs, and `--max-corrections 0` for an analysis-only run. Larger offline cases may increase `--max-scenarios`, with proportional CPU/memory cost.

| Exit code | Meaning |
| --- | --- |
| 0 | PASS or WARNING |
| 1 | BLOCK, or WARNING when `--strict` is supplied |
| 2 | Invalid input, unreadable file or exceeded scenario budget |

## GitHub Actions

The included [network-validation workflow](../.github/workflows/network-validation.yml) uses `examples/campus.json` as the source-controlled topology. On pull requests, it loads the accepted file from the base commit and compares the proposed file in the checked-out merge revision. On main-branch pushes it compares with the previous commit. Manual dispatch runs the current file against itself.

The job writes a concise step summary and retains the complete JSON as its `routeproof-change-report` artifact, including failure evidence for a blocked job. The process exits 1 on BLOCK, producing a failed workflow check. Warnings remain reviewable and can be treated as failures by enabling `--strict`.

To practice a configuration review, create a local lab branch, copy the example candidate over `examples/campus.json` there, and open a test pull request. The gate should fail on the newly lost redundancy. Restore the omitted route and run the check again. Branch protection is a repository policy that can require this check before merging. Because the gate runs repository code, review all changes to the simulator, workflow and test data alongside any configuration proposal.
