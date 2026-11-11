# progress-aware-netsched

Progress-aware network scheduling for heterogeneous AI cluster traffic: collective communication, dataset prefetch, metadata lookups, and checkpoints sharing one bottleneck.

Instead of prioritizing by flow size, deadline, or static class, the scheduler allocates bandwidth by the accelerator time each delay would waste. It adapts the Apparent Tardiness Cost (ATC) rule into a preemptive network index over compute-gating events, with per-job fairness floors. Enforcement uses host-side DSCP marking and an HTB tree on a Linux router.

Course research project for CS 740 Advanced Computer Networks, UW-Madison, Fall 2026.

## Layout

- `sim/`: discrete-event simulator, scheduling policies, and baselines
- `testbed/`: CloudLab sender, router, receiver testbed with HTB + DSCP enforcement
- `results/`: raw experiment outputs and tables
- `docs/`: proposal and reports
