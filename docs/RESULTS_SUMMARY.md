# Results summary (final, Nov 30)

**Claim:** realizing progress-aware scheduling on commodity TCP requires enforcement that can change priorities without disrupting ordering; the per-flow priority qdisc removes most of that cost.

Metric: wasted accelerator-seconds (accelerators idle waiting on the network, weighted by A). Testbed: send0 → Linux router (1 Gbps bottleneck, matched at 934 Mbps) → recv0; 5 seeds. Simulator: fluid model at 934 Mbps; 5 seeds for E2/E1a, 10 for the mixes. Details: `docs/NOTES.md`.

**Headline:**
- With the qdisc, atc beats fair in every seed on hardware in all four scenarios (E2-value, E1a, Mix A, Mix B), in both signaling modes. That includes both realistic mixes.
- Against static_qos, atc wins in E2-value and Mix A (in-band), is about even in Mix B, and loses slightly in E1a, the same pattern as in the simulator.
- Static priority is strong when collectives are the valuable traffic and collapses when they aren't: in E2-value it wastes ~5x what fair does (simulator 5.1x, testbed 5.3x).

## 1. ATC − fair, paired per seed (negative = ATC wastes less; seeds ATC wins)

| mechanism | E2-value | E1a | Mix A | Mix B |
|---|---|---|---|---|
| simulator | −7.4 (5/5) | −110.7 (5/5) | −625 (10/10) | −657 (10/10) |
| HTB + migrate | +11.5 (0/5) | −90.0 (5/5) | – | – |
| qdisc in-band, before re-mark fix | +4.1 (0/5) | −86.9 (5/5) | – | – |
| qdisc in-band | −3.0 (5/5) | −102.8 (5/5) | −578 (5/5) | −563 (5/5) |
| qdisc out-of-band | −3.5 (5/5) | −107.8 (5/5) | −493 (5/5) | −481 (5/5) |
| share of simulator's advantage (in-band / out-of-band) | 40% / 47% | 93% / 97% | 93% / 79% | 86% / 73% |

ATC vs static_qos (paired): E1a, ATC loses on every mechanism (sim +1.8, in-band +7.5, oob +3.3); E2-value, ATC wins by 177-185 everywhere (5/5); Mix A sim −121 (10/10), in-band −70 (5/5), oob +15 (0/5); Mix B sim −13 (7/10), in-band −30 (4/5), oob +27 (2/5).

## 2. Semantic ladder (simulator, 10 Gbps, 10 seeds; wasted accel-s; E3 row: cost / brute-force optimum of the static model)

| scenario | L0 bytes only | L1 + role | L2 + slack | L3 + accelerators | L4 + dependencies (full ATC) | L5 oracle |
|---|---|---|---|---|---|---|
| E0 mix | 35.1 | 33.0 | 33.0 | 33.0 | 33.0 | 33.0 |
| E1a | 98.7 | 70.3 | 70.3 | 70.3 | 70.3 | 70.3 |
| E2-slack | 78.2 | 71.7 | 71.7 | 71.7 | 71.7 | 71.7 |
| E2-value | 33.0 | 176.8 | 52.4 | 30.0 | 30.2 | 29.7 |
| E3 static | 4.28 | 4.28 | 1.68 | 1.20 | 1.20 | 1.20 |

- Role alone suffices when collectives are the valuable traffic; it backfires when data is (E2-value). There, slack and A recover it.
- Dependency information is untested, not useless: E1b, built to need it, never stalls (0 under every rung).

## 3. Noise on ATC's estimates (simulator, 10 seeds; wasted relative to no noise)

| noise on | ±10% | ±25% | ±50% |
|---|---|---|---|
| T_c (E1a / E2-value) | 1.000 / 0.979 | 1.000 / 0.978 | 1.004 / 1.011 |
| A | 1.000 / 0.996 | 1.000 / 0.990 | 1.000 / 0.999 |
| both | 1.000 / 0.984 | 1.000 / 0.977 | 1.004 / 1.025 |

The worst case is +2.5% (0.7 accel-s), against ATC's 4.7 advantage over fair in E2-value.

## 4. Mixed workloads (profile-inspired, bandwidth-scaled emulations of ResNet-50 DDP, BERT-large, GPT-2 124M and a remote-data ResNet-50; H = 60 s)

B_ref (the reference per-node NIC the byte counts are scaled from) is the load setting, chosen so both mixes run at total rho ≈ 0.92: 45 Gbps for Mix A, 61 Gbps for Mix B.

| | Mix A | Mix B (+ rn50 data path) |
|---|---|---|
| fair: sim / in-band / oob (wasted / available) | 1701 / 1703 / 1701 (19.0%) | 1292 / 1293 / 1290 (15.1%) |
| static_qos: sim / in-band / oob | 1197 / 1195 / 1193 (14.1%) | 647 / 760 / 781 (8.2% / 9.5% / 9.7%) |
| atc: sim / in-band / oob | 1076 / 1125 / 1208 (12.9% / 13.4% / 14.3%) | 635 / 730 / 808 (8.1% / 9.1% / 10.0%) |
| BERT's share of ATC's saving over fair (sim / in-band) | 89% / 96% | 89% / 98% |
| worst-job slowdown on testbed in-band: fair → atc | 1.32x → 1.21x (lowest of 5 policies) | 1.25x → 1.11x (lowest) |

- Fair on the testbed matches the simulator to within 0.3%; every job completes every iteration under every policy.
- *Per job:* ATC's gain over fair comes mostly from the 64-GPU BERT job; the other jobs net out about even. The small data job (vis, A = 8) pays for it (Mix A in-band +62 accel-s). That cost is a trade-off bounded by the fairness floor, which guarantees every backlogged job α/N of the link (α = 0.2). ATC still has the lowest worst-job slowdown of all five policies on the testbed in-band, in both mixes (in Mix A, edf is marginally lower out-of-band, 1.22x vs 1.23x, and in the simulator, 1.19x vs 1.21x). Sweeping α is future work.
- *In-band vs out-of-band:* in-band is the more robust design. Out-of-band trails it by about 80 accel-s in the mixes and loses to static_qos there, because periodic updates go stale on idle connections (BERT's sit idle ~1.7 s between iterations). Event-triggered updates are future work.
- *Drops:* the qdisc's 10,000-packet total buffer (~128 ms at this rate) is much deeper than a real switch's, yet with about 100 connections it still overflows (0.2-0.6% of packets). Drops affect all policies, more under ATC.

## Limitations

Emulated (not real) training jobs, with extrapolated BERT/GPT-2 setups and B_ref as the load setting; shallow prefetch (Q = 2) assumed; dependency information untested; out-of-band updates are periodic and go stale on idle connections (retransmit timeouts in E1a, worse than in-band in the mixes); the qdisc's buffer (~128 ms) is much deeper than a real switch's, and still overflows in the 4-job mixes (0.2-0.6% of packets); fairness floor fixed at α = 0.2 (no α sweep); one 1 Gbps bottleneck, 5 testbed seeds.
