# T1: HTB enforcement validation (2026-11-28)

Router linkB HTB tree at B = 1000 Mbit. iperf3 3.9 with TCP cubic, 20 s per run after a 2 s omitted warm-up. Goodput is iperf3's receiver-side rate. Retransmits are summed over the job's flows. "HTB share" is the job's fraction of bytes dequeued by its leaf class in `tc -s class show`, counted over the whole run.

HTB counts 1514-byte frames, but TCP carries 1448 payload bytes per frame. So a class rate of X Mbit corresponds to a goodput of at most 0.956·X Mbps (1 Gbit gives at most 956 Mbps).

Raw files: `v*_job*.json` / `v1_unmarked.json` (iperf3), `v*_tc_before.txt` / `v*_tc_after.txt` (router classes), `ethtool_router.txt`, `log.txt`.

## v1: one unmarked flow (alpha 0.2, 2 jobs)

| flow | TOS | class | expected | goodput (Mbps) | HTB share | retransmits |
|---|---|---|---|---|---|---|
| 1 flow, unmarked | 0 | 1:2 (default) | ~1 Gbps (max 956 goodput) | 934.1 | 100% | 15 |

## v2: two jobs in band 7 (alpha 0.5, floor G = 250 Mbit each)

| job | flows | TOS | class | floor (goodput) | goodput (Mbps) | HTB share | retransmits |
|---|---|---|---|---|---|---|---|
| 1 | 8 | 60 (DSCP 15) | 1:117 | ≥ 239 | 458.2 | 50.0% | 135 |
| 2 | 1 | 92 (DSCP 23) | 1:217 | ≥ 239 | 458.0 | 50.0% | 24 |

## v3: job 1 in band 0, job 2 in band 7 (alpha 0.2, G = 100 Mbit each)

| job | band | TOS | class | expected | expected goodput | goodput (Mbps) | HTB share | retransmits |
|---|---|---|---|---|---|---|---|---|
| 1 | 0 | 32 (DSCP 8) | 1:110 | B − G_2 = 900 Mbit | ~861 | 819.6 | 89.6% | 17 |
| 2 | 7 | 92 (DSCP 23) | 1:217 | G_2 = 100 Mbit | ~96 | 95.5 | 10.4% | 83 |

Job 2's class (1:200) borrowed from the root for 64 of its 181,368 packets. Job 1's class (1:100) borrowed for 1,376,027 of its 1,557,355 packets.
