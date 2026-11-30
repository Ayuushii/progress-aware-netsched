# T2: C runtime sanity checks (2026-11-29)

B = 1000 Mbit HTB tree, alpha = 0.2, k = 2, epoch 10 ms. Bytes are scaled by 0.1 from the simulator configs. Seed 0, with compute times identical to the simulator's (`tb/comp_times.py`). Wasted is in accelerator-seconds. Retransmits are send0 `RetransSegs` deltas over the run. Configs: `tb/conf/`. Raw: `events.csv`, `jobs.csv`, `runs.csv`, `tc/`.

## 1. Collective-only job alone (E0 coll: A = 64, T_c = 200 ms, 4 x 1.25 MB buckets, 50 iters)

Minimum stall = 64 x 50 x 1.25 MB / 125 MB/s = 32.000. Simulator (any policy): 32.000.

| policy | wasted | wasted / minimum stall | retransmits | classes with bytes |
|---|---|---|---|---|
| fair | 34.121 | 1.066 | 1 | 1:117 |
| static_qos | 33.658 | 1.052 | 1 | 1:110 |
| srpt | 34.274 | 1.071 | 9 | 1:110 |
| edf | 34.151 | 1.067 | 3 | 1:110 |
| atc | 34.412 | 1.075 | 2 | 1:110 |

The ranked policies (srpt, edf, atc) were rerun after two controller fixes (see NOTES.md, T2). Before the fixes they wasted 43.8 / 72.2 / 72.2 with 3,000-5,300 retransmits.

## 2. Bytes per router class (E2-value, static_qos)

Payload = HTB class bytes − 66 header bytes per packet. Expected = op count × (op bytes + 16-byte op header). D fetches 398 batches (q0 = 2 are prefilled).

| traffic | class | expected payload | router payload |
|---|---|---|---|
| C collective buckets (100 x 4 x 2 MB) | 1:110 (job 1, band 0) | 800,006,400 | 800,006,400 |
| D metadata (398 x 410 B) | 1:211 (job 2, band 1) | 169,548 | 169,548 |
| D reads (398 x 4 x 312.5 KB) | 1:212 (job 2, band 2) | 497,525,472 | 497,525,472 |

Under fair, the same totals land in 1:117 and 1:217 (band 7). Under atc, the bytes spread over bands 0-7 of both jobs (`tc/E2_value_atc_0.txt`).

## 3. Quick 2-job run (E2-value: C A = 8, 4 x 2 MB buckets, T_c = 100 ms; D A = 64, 4 x 312.5 KB reads, T_c = 25 ms, Q = 2)

Not T3: one seed. The simulator column is the simulator at B = 1 Gbps with the same scaled config and seed (minimum stall 12.8).

| policy | testbed wasted | C (coll) | D (data) | retransmits | simulator wasted (C / D) |
|---|---|---|---|---|---|
| fair | 59.127 | 43.005 | 16.121 | 192 | fair_job 34.729 (34.729 / 0); fair_flow 36.163 |
| static_qos | 254.740 | 27.499 | 227.241 | 320 | 176.859 (20.305 / 156.554) |
| srpt | 93.846 | 79.601 | 14.245 | 17,242 | 35.631 (35.631 / 0) |
| edf | 528.409 | 55.950 | 472.459 | 39,274 | 169.793 (20.704 / 149.089) |
| atc | 385.677 | 55.080 | 330.597 | 43,466 | 30.460 (30.460 / 0) |

atc: C's 400 bucket ops changed band 1,516 times mid-op and D's 1,990 ops 2,117 times. The router dropped about 80 packets in the atc run, and send0 saw roughly 98k DSACKs since boot: almost all retransmits are spurious, caused by reordering when a flow moves between band queues. A diagnostic atc rerun with `net.ipv4.tcp_reordering` = 127 (default 3) did not help: 402.0 wasted, 37,339 retransmits (`../T2_reorder_diag/`).

## 4. Does setsockopt(IP_TOS) re-mark queued data and retransmissions?

`tb/tos_probe` sent one 30 MB op through a 100 Mbit tree, writing as fast as the socket allowed and switching TOS between 0x3c and 0x20 every 20 ms (about 2.5 MB still unsent at each switch). TOS was captured on send0's linkA interface. Analysis: `tb/tos_analyze.py`. Raw: `tos_probe/`.

| packets | count | TOS = socket TOS at send time | TOS = socket TOS at write time |
|---|---|---|---|
| first send, written after last switch | 1350 | 1350 | 1350 |
| first send, written before last switch (queued at the switch) | 2221 | 2221 | 0 |
| retransmission, original sent with the other TOS | 571 | 571 | 510 |

TOS is applied when each packet is transmitted: queued data and retransmissions take the new TOS. The router dropped nothing here, so the 571 retransmissions were also caused by reordering between the two band queues.

## 5. Band changes and reordering: atc variants (E2-value, seeds 0-4)

`net.ipv4.tcp_slow_start_after_idle` = 0 on send0. Ops are sent as 64 KB chunks, each framed {op_id, bytes} and acked; the op completes when all its chunks are acked. Mean ± std over seeds 0-4. Band changes are per run, both jobs combined: promotions are in-place re-marks, or moves to a new connection under *_migrate. Raw: `../T2_bands_<mode>/` (`log.txt` holds each worker's band-change counts).

| variant | wasted | C (coll) | D (data) | retransmits | demotions | promotions |
|---|---|---|---|---|---|---|
| testbed fair | 43.8 ± 1.0 | 43.8 | 0.0 | 204 | 0 | 0 |
| (a) atc, octile, re-band in place | 150.5 ± 71.0 | 54.1 | 96.4 | 19,706 | 667 | 883 |
| (b) atc, rank bands, re-band in place | 153.3 ± 46.4 | 57.5 | 95.8 | 21,013 | 637 | 824 |
| (c) atc, octile, band fixed at op start | 90.9 ± 7.6 | 37.9 | 53.0 | 172 | 0 | 0 |
| (d) atc, octile, migrate on promotion | 72.5 ± 7.4 | 36.9 | 35.6 | 355 | 229 | 359 |
| (e) atc, rank bands, migrate on promotion | 67.3 ± 1.9 | 36.6 | 30.7 | 480 | 279 | 368 |
| simulator fair_job, B = 934 Mbps | 41.3 ± 0.3 | 41.3 | 0.0 | | | |
| simulator atc, B = 934 Mbps | 33.9 ± 0.4 | 33.9 | 0.0 | | | |
| simulator atc, B = 1000 Mbps | 30.1 ± 0.4 | 30.1 | 0.0 | | | |

Under (e), D stalls in 52-63 of its 398 fetched batches per seed, mean 7.7-9.4 ms, max 19-26 ms. In the simulator, D never stalls under atc.

Earlier single-run comparison (seed 0, before chunk framing, with whole ops on one connection; same order): octile 321.3 (31,068 retransmits), rank 277.1 (39,714), fixed 63.0 (65).

## 6. Diagnostics before T3 (E2-value, seeds 0-4, atc with rank bands + migrate, worker B = 934 Mbps)

"Stall on old-conn data" is the share of stall time during which a migrated op of the stalled event had all chunks acked on its new connection but was still waiting for data on the connection it moved away from (`migrations.csv`; `tb/diag_table.py`). Window clamp = receiver `TCP_WINDOW_CLAMP` 128 KB (about 2x the 46 KB path BDP).

| config | wasted | C (coll) | D (data) | retransmits | D stalled batches | D stall on old-conn data | C stall on old-conn data |
|---|---|---|---|---|---|---|---|
| base | 66.3 ± 4.1 | 38.6 | 27.7 | 640 | 11.5% | 14% | 60% |
| window clamp 128 KB | 59.4 ± 3.0 | 38.5 | 20.9 | 344 | 9.8% | 11% | 61% |
| epoch 2 ms | 75.2 ± 12.4 | 41.7 | 33.5 | 1,049 | 9.9% | 29% | 72% |
| clamp + 2 ms | 64.7 ± 13.0 | 41.2 | 23.5 | 1,103 | 9.6% | 20% | 74% |
| testbed fair, clamp | 42.4 ± 0.4 | 42.4 | 0.0 | 1 | 0.0% | - | - |
| simulator atc, 934 Mbps | 33.9 ± 0.4 | 33.9 | 0.0 | | | | |
| simulator fair_job, 934 Mbps | 41.3 ± 0.3 | 41.3 | 0.0 | | | | |

T3 configuration: rank bands + migrate, worker B = 934 Mbps, window clamp 128 KB, epoch 10 ms. About 21 promotions per worker-run had to wait because no pooled connection was free. Raw: `../T2_diag_<config>/`.
