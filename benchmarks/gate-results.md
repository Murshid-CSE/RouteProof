# Change gate benchmark

Run `python -m benchmarks.gate`. Measured on Windows AMD64, Python 3.11.9.

| Devices | Checks per topology | Fault depth | Shared scenarios | Median ms | Peak KiB | Expected normal regressions matched |
|---:|---:|---:|---:|---:|---:|---:|
| 12 | 10 | 1 | 34 | 215.38 | 1071.2 | 2 |
| 27 | 25 | 1 | 76 | 1160.90 | 5202.0 | 5 |
| 52 | 50 | 1 | 146 | 5011.69 | 18967.3 | 10 |
| 11 | 7 | 1 | 40 | 475.59 | 1467.6 | 0 |
| 11 | 7 | 2 | 160 | 1320.12 | 4757.8 | 0 |

The first three rows use growing synthetic LANs with the five independent groups from the forwarding benchmark. The proposal disables the resolver service. The normal-state regression IDs must exactly match the previously functioning client group. The final two rows use the campus fixture with a missing backup return route and no normal-state regression. The engine checks each scenario against both validated models. The time measurements include gate analysis and report construction with correction search disabled. One warmup precedes three timed runs. Peak traced Python allocation is measured in a separate pass. HTTP, storage, rendering, operating-system memory and correction trials are excluded. These observations characterize this synthetic workload only.
