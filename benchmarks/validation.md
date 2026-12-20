# Forwarding benchmark

Run `python -m benchmarks.validation` from the project root. Measured on Windows AMD64, Python 3.11.9.

| Devices | Permit checks | Median ms | Peak KiB | Engine correct | Cable-only guess correct |
|---:|---:|---:|---:|---:|---:|
| 12 | 10 | 3.16 | 69.4 | 10/10 | 4/10 |
| 52 | 50 | 18.90 | 306.9 | 50/50 | 20/50 |
| 102 | 100 | 31.04 | 605.6 | 100/100 | 40/100 |
| 252 | 250 | 102.76 | 1487.5 | 250/250 | 100/250 |
| 502 | 500 | 289.60 | 2965.9 | 500/500 | 200/500 |
| 1002 | 1000 | 1281.06 | 5901.6 | 1000/1000 | 400/1000 |

Each synthetic LAN has a single switch, one DNS endpoint and N clients. Five equal groups have correct settings, a mismatched VLAN, a failed link, a local deny rule or a /32 without a route. Only the first group should exchange DNS messages. The physical baseline predicts success when client and DNS share a connected component. It misses VLAN, policy and mask faults. This controlled distribution determines its accuracy. A constant failure predictor would get 80%, while failing every healthy client.

Each row includes JSON parsing, validation, graph analysis and all traced checks. One warmup precedes five timed runs. Peak Python allocation uses a separate tracemalloc pass, excluding interpreter, input generation, native buffers, SQL, HTTP and rendering. Timings vary with hardware and load. Each successful exchange scans a shared switch, so growing both ports and checks can lead to quadratic work. These results describe this fixture only. They provide no estimate of real equipment accuracy.
