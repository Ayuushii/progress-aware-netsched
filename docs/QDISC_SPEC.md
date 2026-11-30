# Phase Q: per-flow priority qdisc (kernel module)

## Purpose

This is a mechanism experiment, not a policy change. T3 showed that the testbed's gap from the simulator grows with how often a policy's bands move. The attribution then tied about two thirds of the classified pre-stall delay to blocked promotions (43%) and stranded packets (24%). Both happen because HTB fixes priority per queue, and a queued packet can't change queues.

The qdisc keeps one FIFO per flow and decides at every dequeue which flow goes next, using that flow's current band. Promoting a flow then promotes all of its queued packets, and the qdisc itself never reorders packets within a flow.

Keep everything else fixed: the five policies, ATC index, controller epoch (10 ms), 128 KB window clamp, worker B = 934 Mbps, workloads, and simulator. Only the enforcement mechanism changes, so any improvement can be credited to it.

## Design (`tb/kmod/sch_atcq.c`, kernel 5.15, router only)

### Flows
- Per-flow FIFOs keyed by 5-tuple (hash table, like sch_fq).
- Each flow stores: job, current band, generation of the last out-of-band update, and backlog.
- Free idle flows after a timeout, so a reused 5-tuple doesn't inherit stale state.

### Band source (module param `oob`, 0 or 1)
- **In-band (`oob=0`):** the flow's band is the DSCP of its newest enqueued packet. There is no controller input.
- **Out-of-band (`oob=1`):** the controller is authoritative. A packet's DSCP sets only the starting band of a new flow. After that, only controller updates change the band. An update carries (5-tuple, band, generation), and the module ignores any update with a generation older than the flow's current one.
- Updates enter through a procfs (or similar) write handler. It must take the qdisc root lock, so updates and dequeue never race. Document when an update becomes visible to dequeue.

### Dequeue
1. **Fairness floors.** The guarantee is G_j = alpha * rate / N_active for each job backlogged at the qdisc. Implement with per-job credit:
   - Bound the credit to a few packets.
   - Reset it when a job goes idle, so a newly active job gets no burst.
   - Serve a backlogged job with credit first.
2. **Otherwise, the best current band.** Among ties, go round-robin by job first, then by flow within the job, so fair matches HTB's per-job sharing (fair_job in the simulator).
3. **Always send the head packet** of the chosen flow (pFabric's dequeue rule).

### Shaping and limits
- A TBF parent at 1 Gbps owns aggregate shaping. The module's `rate` param is used only to compute floors.
- Implement `.peek` with the kernel's standard peek-dequeued helper. TBF peeks before dequeuing, so the packet it sizes is exactly the packet it sends. Document the limitation: at most one already-peeked packet (about 12 us at 1 Gbps) cannot be reprioritized.
- Bounded per-flow and total queue length, with tail drop. Keep backlog accounting correct across drops, reset, replacement and unload.
- Stats: drops, band changes, updates by source, and rejected stale updates.

### Router agent and controller
- A small agent on the router receives updates from the controller over the control network and writes them into the module. It acks each one.
- It logs, on its local monotonic clock: update received, write accepted, ack sent.
- Each epoch, the controller pushes updates for flows whose band changed. Workers publish their connections' 5-tuples to the controller.
- Workers re-band in place, with no migration.

## Build order (stop and report if a step fails)

1. **Module safety.** Check `uname -r` against the installed headers. Insmod a hello-world module to confirm unsigned modules load. Have a recovery script ready that restores the HTB setup. If the router crashes, stop and tell me so I can reboot it from the portal; don't keep reloading a broken module.
2. **Minimal FIFO qdisc** under TBF: hooks, limits, drops, stats. Ordinary TCP traffic works at full rate.
3. **Per-flow scheduling and fairness** with fixed bands: round-robin by job, borrowing, and floors.
4. **Out-of-band updates.** Then the in-band-only mode.
5. **Validation:**
   - Queued low-band packets get promoted by an out-of-band write alone, with no new packet sent.
   - Rapid promote/demote of competing flows: FIFO order holds within each flow, and spurious retransmits (DSACKs) drop compared with HTB in-place re-banding.
   - Floors hold under contention, measured as per-job bytes over time. Unused bandwidth is borrowed. One backlogged job gets the full link.
   - Same capacity as HTB (v1), and fair on the qdisc matches T3 fair within noise.
   - Band updates while packets are waiting for TBF tokens behave as documented.
6. **E2-value first:** fair, static_qos and atc, seeds 0-4, both modes, next to T3 (HTB + migrate) and the simulator. Then expand to E1a and E0 mix with all five policies.
7. **Repeat the D stall attribution** for E2-value atc on the qdisc (out-of-band mode). Check which categories shrank and whether a new bottleneck appeared.

## Reporting

- Per scenario: wasted accel-s, the collective/data split, retransmits and utilization, for each policy and mode, next to T3 and the simulator.
- **Paired per-seed differences** (each policy minus fair, same seed), with mean and spread.
- **Promotion latency, per mode:**
  - In-band: measured on send0, from the re-band to the first new-mark packet leaving send0.
  - Out-of-band: the agent's local processing time, plus the controller's update-to-ack round trip, reported as an upper bound (not halved).
  - Router-local: time from a write being accepted to the first dequeue at the new band.

**Success looks like:** blocked promotions and stranded queues sharply reduced, fewer spurious retransmits, utilization near 934 Mbps, floors respected, fair close to T3, and atc moving toward its simulator result. If atc improves but still trails fair, report how much of the gap was recovered and what remains.

## NOTES.md

Add the design and the results. Positioning:
- pFabric: fine-grained priority, carried in packets only.
- pCoflow: prior work on dynamic coflow priorities without reordering.
- Ours: dynamically enforced priorities, evaluated against an accelerator-progress objective on real TCP, with controller-pushed updates at the router.