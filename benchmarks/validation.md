# Forwarding benchmark

Run `python -m benchmarks.validation` from the project root. Measured on Windows AMD64, Python 3.11.9.

| Devices | Permit checks | Median ms | Peak KiB | Engine correct | Cable-only guess correct |
|---:|---:|---:|---:|---:|---:|
| 12 | 10 | 1.80 | 68.4 | 10/10 | 4/10 |
| 52 | 50 | 7.26 | 303.2 | 50/50 | 20/50 |
| 102 | 100 | 19.75 | 597.6 | 100/100 | 40/100 |
| 252 | 250 | 93.52 | 1467.8 | 250/250 | 100/250 |
| 502 | 500 | 274.57 | 2926.7 | 500/500 | 200/500 |
| 1002 | 1000 | 733.75 | 5822.7 | 1000/1000 | 400/1000 |

Each synthetic LAN has a single switch, one DNS endpoint and N clients. Five equal groups have correct settings, a mismatched VLAN, a failed link, a local deny rule or a /32 without a route. Only the first group should exchange DNS messages. The physical baseline predicts success when client and DNS share a connected component. It misses VLAN, policy and mask faults. This controlled distribution determines its accuracy. A constant failure predictor would get 80%, while failing every healthy client.

Each row includes JSON parsing, validation, graph analysis and all traced checks. One warmup precedes five timed runs. Peak Python allocation uses a separate tracemalloc pass, excluding interpreter, input generation, native buffers, SQL, HTTP and rendering. Timings vary with hardware and load. Each successful exchange scans a shared switch, so growing both ports and checks can lead to quadratic work. These results describe this fixture only. They provide no estimate of real equipment accuracy.
