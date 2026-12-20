# Single-fault rehearsal

Baseline passed 7 of 7 checks. Each of 64 scenarios starts from the same snapshot. Only previously passing checks can regress or reroute. A deny check can regress because isolation is unverified.

| Fault | Target | Physical components | Regressions | Rerouted | Failed check IDs |
|---|---|---:|---:|---:|---|
| router | `edge` | 3 | 7 | 0 | lab-a-exam, lab-b-exam, lab-a-dns, lab-b-dns, staff-records, lab-a-records, lab-b-records |
| link | `Labs-uplink` | 2 | 6 | 0 | lab-a-exam, lab-b-exam, lab-a-dns, lab-b-dns, lab-a-records, lab-b-records |
| switch | `access` | 3 | 6 | 0 | lab-a-exam, lab-b-exam, lab-a-dns, lab-b-dns, lab-a-records, lab-b-records |
| vlan | `access:p3` | 1 | 6 | 0 | lab-a-exam, lab-b-exam, lab-a-dns, lab-b-dns, lab-a-records, lab-b-records |
| vlan | `edge:lan10` | 1 | 6 | 0 | lab-a-exam, lab-b-exam, lab-a-dns, lab-b-dns, lab-a-records, lab-b-records |
| link | `Server-uplink` | 2 | 5 | 0 | lab-a-exam, lab-b-exam, lab-a-dns, lab-b-dns, staff-records |
| vlan | `edge:primary` | 1 | 5 | 0 | lab-a-exam, lab-b-exam, lab-a-dns, lab-b-dns, staff-records |
| subnet | `edge:primary` | 1 | 5 | 0 | lab-a-exam, lab-b-exam, lab-a-dns, lab-b-dns, staff-records |
| router | `core` | 2 | 5 | 0 | lab-a-exam, lab-b-exam, lab-a-dns, lab-b-dns, staff-records |
| vlan | `core:lan30` | 1 | 5 | 0 | lab-a-exam, lab-b-exam, lab-a-dns, lab-b-dns, staff-records |
| subnet | `core:lan30` | 1 | 5 | 0 | lab-a-exam, lab-b-exam, lab-a-dns, lab-b-dns, staff-records |
| vlan | `core:primary` | 1 | 5 | 0 | lab-a-exam, lab-b-exam, lab-a-dns, lab-b-dns, staff-records |
| subnet | `core:primary` | 1 | 5 | 0 | lab-a-exam, lab-b-exam, lab-a-dns, lab-b-dns, staff-records |
| switch | `rack` | 4 | 5 | 0 | lab-a-exam, lab-b-exam, lab-a-dns, lab-b-dns, staff-records |
| vlan | `rack:p1` | 1 | 5 | 0 | lab-a-exam, lab-b-exam, lab-a-dns, lab-b-dns, staff-records |
| subnet | `edge:lan10` | 1 | 4 | 0 | lab-a-exam, lab-b-exam, lab-a-dns, lab-b-dns |
| link | `Lab-A` | 2 | 3 | 0 | lab-a-exam, lab-a-dns, lab-a-records |
| link | `Lab-B` | 2 | 3 | 0 | lab-b-exam, lab-b-dns, lab-b-records |
| route | `lab-a:0` | 1 | 3 | 0 | lab-a-exam, lab-a-dns, lab-a-records |
| vlan | `lab-a:eth0` | 1 | 3 | 0 | lab-a-exam, lab-a-dns, lab-a-records |
| subnet | `lab-a:eth0` | 1 | 3 | 0 | lab-a-exam, lab-a-dns, lab-a-records |
| route | `lab-b:0` | 1 | 3 | 0 | lab-b-exam, lab-b-dns, lab-b-records |
| vlan | `lab-b:eth0` | 1 | 3 | 0 | lab-b-exam, lab-b-dns, lab-b-records |
| subnet | `lab-b:eth0` | 1 | 3 | 0 | lab-b-exam, lab-b-dns, lab-b-records |
| vlan | `access:p1` | 1 | 3 | 0 | lab-a-exam, lab-a-dns, lab-a-records |
| vlan | `access:p2` | 1 | 3 | 0 | lab-b-exam, lab-b-dns, lab-b-records |
| link | `Portal` | 2 | 2 | 0 | lab-a-exam, lab-b-exam |
| link | `Resolver` | 2 | 2 | 0 | lab-a-dns, lab-b-dns |
| vlan | `rack:p2` | 1 | 2 | 0 | lab-a-exam, lab-b-exam |
| vlan | `rack:p3` | 1 | 2 | 0 | lab-a-dns, lab-b-dns |
| route | `exam:0` | 1 | 2 | 0 | lab-a-exam, lab-b-exam |
| vlan | `exam:eth0` | 1 | 2 | 0 | lab-a-exam, lab-b-exam |
| subnet | `exam:eth0` | 1 | 2 | 0 | lab-a-exam, lab-b-exam |
| dns | `dns` | 1 | 2 | 0 | lab-a-dns, lab-b-dns |
| route | `dns:0` | 1 | 2 | 0 | lab-a-dns, lab-b-dns |
| vlan | `dns:eth0` | 1 | 2 | 0 | lab-a-dns, lab-b-dns |
| subnet | `dns:eth0` | 1 | 2 | 0 | lab-a-dns, lab-b-dns |
| link | `Faculty` | 2 | 1 | 0 | staff-records |
| link | `Staff-uplink` | 2 | 1 | 0 | staff-records |
| link | `Records` | 2 | 1 | 0 | staff-records |
| route | `staff:0` | 1 | 1 | 0 | staff-records |
| vlan | `staff:eth0` | 1 | 1 | 0 | staff-records |
| subnet | `staff:eth0` | 1 | 1 | 0 | staff-records |
| switch | `admin` | 2 | 1 | 0 | staff-records |
| vlan | `admin:p1` | 1 | 1 | 0 | staff-records |
| vlan | `admin:p2` | 1 | 1 | 0 | staff-records |
| vlan | `edge:lan20` | 1 | 1 | 0 | staff-records |
| subnet | `edge:lan20` | 1 | 1 | 0 | staff-records |
| vlan | `rack:p4` | 1 | 1 | 0 | staff-records |
| route | `records:0` | 1 | 1 | 0 | staff-records |
| vlan | `records:eth0` | 1 | 1 | 0 | staff-records |
| subnet | `records:eth0` | 1 | 1 | 0 | staff-records |
| link | `Primary` | 1 | 0 | 5 | — |
| link | `Backup` | 1 | 0 | 0 | — |
| route | `edge:0` | 1 | 0 | 5 | — |
| route | `edge:1` | 1 | 0 | 0 | — |
| vlan | `edge:standby` | 1 | 0 | 0 | — |
| subnet | `edge:standby` | 1 | 0 | 0 | — |
| route | `core:0` | 1 | 0 | 4 | — |
| route | `core:1` | 1 | 0 | 0 | — |
| route | `core:2` | 1 | 0 | 1 | — |
| route | `core:3` | 1 | 0 | 0 | — |
| vlan | `core:standby` | 1 | 0 | 0 | — |
| subnet | `core:standby` | 1 | 0 | 0 | — |
