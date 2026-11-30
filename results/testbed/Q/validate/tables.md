# Phase Q validation: TBF (1 Gbit, burst 16 KB) + sch_atcq on the router's linkB VLAN

Raw: iperf3 JSON, `/proc/atcq_stats` dumps, tos_probe logs, send0 captures (`*_capture.txt.gz`) and nstat deltas in this folder. Script: `testbed/q_validate.sh`.

## Capacity, per-job sharing, floors, borrowing (fixed bands, in-band mode)

| test | flows | goodput (Mbps) | expected | HTB (T1) |
|---|---|---|---|---|
| v1: one unmarked flow | 1 | 954.5 | ~956 max | 934.1 |
| v2: alpha 0.5, job 1 (8 flows) + job 2 (1 flow), both band 7 | 8 + 1 | 477.2 / 477.1 | each >= 239, per-job round-robin | 458.2 / 458.0 |
| v3: alpha 0.2, job 1 band 0, job 2 band 7 | 1 + 1 | 859.1 / 95.3 | ~861 / ~96 | 819.6 / 95.5 |
| solo: one marked job (band 3) | 1 | 953.8 | full link | - |

In v3, job 2 stays at its floor in every 0.5 s interval (87.6-102.2 Mbps).

## Out-of-band promotion with no new marks (oob = 1)

Job 1 in band 0, job 2 in band 7 (its packets keep TOS 0x5c throughout). One write to `/proc/atcq_ctl` at 6 s promotes job 2's flow to band 0.

| | job 2 per 0.5 s (Mbps) | job 1 per 0.5 s (Mbps) |
|---|---|---|
| before the write | 88-124 | 850-888 |
| after the write | 472-488 | 467-498 |

The first queued packet of the promoted flow was dequeued 4.5 us after the write was accepted.

## Rapid re-banding: tos_probe flips one connection between job 1 band 7 and band 0 every 20 ms, against a job 2 band 3 flow

| mechanism | TCP retransmits | DSACKs received | SACK reorder | TS reorder | competitor (Mbps) |
|---|---|---|---|---|---|
| HTB, re-band in place | 5,852 | 5,451 | 148 | 16 | 746 |
| atcq, in-band | 68 | 0 | 0 | 0 | 783 |

The 68 atcq retransmits match per-flow tail drops (144 drops across both flows), with no duplicates (DSACKs).

## Promotion latency

| path | median | p90 / p99 | source |
|---|---|---|---|
| in-band: re-mark on send0 -> first packet with the new mark leaves send0 | 572 us | p90 1,081 us | toggle test, send0 capture |
| in-band: demotion, same | 287 us | p90 557 us | same |
| out-of-band: controller update -> ack (upper bound, not halved) | 0.213 ms | p99 0.439 ms | E2-value atc, 3,789 datagrams |
| out-of-band: agent receive -> write accepted by the module | 21.2 us | p99 43.9 us | agent log |
| router-local: promotion accepted -> flow's next dequeue | 80% within 64 us | tail to tens of ms (flow still behind a better band) | /proc/atcq_stats, E2-value atc oob |

The in-band promotion delay is the low-band flow waiting for window space before it can send a newly marked packet. Out-of-band updates don't need a packet, but they go out only once per 10 ms epoch.
