# progress-aware-netsched

Progress-aware network scheduling for heterogeneous AI training traffic (CS 740 course project, UW-Madison, Fall 2026).

AI training jobs share network links with several kinds of traffic: gradient collectives, dataset reads and small metadata lookups. Delaying each kind costs a different amount of accelerator (GPU) time. This project ranks transfers by the accelerator time their delay would waste, using an adaptation of the Apparent Tardiness Cost (ATC) rule with per-job fairness floors, and enforces the ranking on a real Linux router.

The repository has three parts:

- **Simulator** (`sim/`, Python): a fluid model of jobs sharing one bottleneck, with 11 scheduling policies and a brute-force optimum for small static instances. It needs no special hardware.
- **Testbed runtime** (`tb/`, C): emulated training workers that send real TCP traffic, a controller that assigns priority bands, a receiver, and `sch_atcq`, a Linux queueing discipline (qdisc) kernel module that keeps one FIFO per flow so priorities can change without reordering packets.
- **Testbed setup** (`testbed/`, shell): a 3-node CloudLab profile and scripts that configure routing, the HTB tree or the `sch_atcq` qdisc, and the validation tests.

The final report explains the design and results. `docs/NOTES.md` is the full phase-by-phase log, and `docs/RESULTS_SUMMARY.md` is a one-page summary.

## Repository layout

```
sim/                 simulator: model.py (jobs, DataLoader), engine.py, policies.py (all policies and ATC), run.py (experiments)
tests/test_sim.py    7 unit tests for the simulator
tb/                  testbed runtime (C): worker.c, controller.c, receiver.c, agent.c, bands.c
tb/kmod/sch_atcq.c   per-flow priority qdisc (kernel module, Linux 5.15)
tb/conf/<scenario>/  testbed scenarios: scenario.conf plus one job*.conf per job
tb/run_tb.sh         runs one scenario end to end on the testbed
tb/*.py              table and analysis scripts for testbed results
testbed/             CloudLab profile, host and router setup, HTB tree, qdisc install, validation tests
analysis/            scripts behind the final report's ATC vs static-priority comparison, with their outputs
results/tables/      simulator result tables (one .md per experiment)
results/raw/         simulator raw outputs (events.csv, jobs.csv)
results/testbed/     testbed raw outputs and tables, one folder per experiment
docs/                proposal, notes, results summary, qdisc spec
```

## Requirements

- Simulator: Python 3.10 or newer with numpy and pandas.
- Testbed: three CloudLab nodes running Ubuntu 22.04 (we used Utah m510 nodes, kernel 5.15), gcc and make, iperf3, and kernel headers for the running kernel on the router (to build the module). Secure Boot must be off so the unsigned module loads; it is off on CloudLab images.

## 1. Simulator (no hardware needed)

Run from the repository root.

```bash
python3 -m unittest tests.test_sim            # 7 tests, about 1 s
python3 -m sim.run --exp E2                   # one experiment
```

Experiments (`--exp`): `E0` (control), `E1a` (size vs value), `E1b` (metadata gating), `E2` (priority reversal, including E2-value), `E3` (gap to the brute-force optimum), `T3` (the synthetic scenarios at testbed scale, 934 Mbps), `LADDER` (how much application information is needed), `NOISE` (estimate errors), `MIXED` (the four-job mixes, about 20 minutes).

Each run prints a table and writes `results/tables/<exp>.md` and `results/raw/<exp>/`. **This overwrites the committed results for that experiment**, so run it on a copy if you want to compare. Optional flags: `--seeds N`, and `--policies ...` (the list must include `fair_flow`, which the tables use as the reference).

## 2. Testbed setup (CloudLab)

1. Instantiate `testbed/profile.py` on CloudLab (3 nodes: send0, router, recv0). The experiment network is `send0 10.10.1.10 -- 10.10.1.1 router 10.10.2.1 -- 10.10.2.10 recv0`, and the router's egress toward recv0 is the bottleneck.
2. Put the three node hostnames and your CloudLab username in `testbed/hosts.env`.
3. Clone this repository on send0 and copy the `testbed/` folder to the router and recv0.
4. Run the setup scripts. They are safe to rerun, and must be rerun after a reboot.
   ```bash
   testbed/setup_host.sh      # on send0 and on recv0: routes, MTU, iperf3, numpy/pandas
   testbed/setup_router.sh    # on the router: forwarding, MTU, offloads off
   ```
5. Give send0 its own ssh key and authorize it on the router and recv0, so experiment scripts can run unattended from send0. `testbed/TESTBED.md` lists the exact settings we used.

Optional validation, run on send0:

```bash
testbed/t1_validate.sh              # HTB tree: capacity, per-job sharing, floors
testbed/q_validate.sh               # sch_atcq: capacity, sharing, floors, one-job full link
testbed/q_validate.sh oob toggle    # out-of-band promotion; reordering test, HTB vs sch_atcq (DSACK counts)
```

## 3. Running end-to-end scenarios on the testbed

Everything is driven from send0 by `tb/run_tb.sh`. For each policy and seed it builds the runtime, compiles and loads the qdisc on the router if needed, starts the receiver on recv0, starts the controller and one worker per job on send0, and collects the results.

```
tb/run_tb.sh <exp> <scenario> "<policies>" "<seeds>" <band mode> [key=value ...]
```

- `<exp>`: output folder name, written to `results/testbed/<exp>/`.
- `<scenario>`: a folder in `tb/conf/` (`E0_*`, `E1a_mix`, `E2_slack`, `E2_value`, `mixA`, `mixB`, and short `*_smoke` versions of the mixes).
- `<policies>`: any of `fair static_qos srpt edf atc`.
- `<band mode>`: `rank` for the final configuration on `sch_atcq`; `rank_migrate` for HTB with migrate-on-promotion.
- `key=value`: `qdisc=atcq` (default `htb`), `oob=1` for out-of-band band updates, `epoch_ms`, `trace=1` for per-millisecond traces.

The two main demo scenarios, in the final configuration (`sch_atcq`, in-band):

```bash
# E2-value: a 64-GPU data job against an 8-GPU collective job (about 15 s per run)
tb/run_tb.sh demo_e2 E2_value "fair static_qos atc" "0" rank qdisc=atcq

# Mix A: emulated ResNet-50, BERT-large, GPT-2 and a remote-data vision job (about 80 s per run)
tb/run_tb.sh demo_mix mixA "fair static_qos atc" "0" rank qdisc=atcq
```

Variations: add `oob=1` for out-of-band signaling, or use `rank_migrate` without `qdisc=atcq` to see the HTB baseline.

**Output** (`results/testbed/<exp>/`):
- `jobs.csv`: one row per job and run. `wasted` is the wasted accelerator-seconds (accelerators x stall time), split into `wasted_coll` and `wasted_data`.
- `events.csv`: every compute-gating event, with its due time, completion time, stall and cost.
- `runs.csv`: settings, retransmits and wall time for each run.
- `tc/`, `atcq/`: router qdisc statistics after each run (`atcq/*_stats.txt` includes drops and band changes).

To compare policies with the simulator, use the table scripts, for example:

```bash
python3 tb/q_tables.py E2_value results/testbed/demo_e2/E2_value.md 'qdisc in-band=results/testbed/demo_e2'
python3 tb/mix_tables.py mixA results/testbed/demo_mix/mixA.md 'qdisc in-band=results/testbed/demo_mix'
```

## 4. Where the report's results come from

| Report item | Data | Produced by |
|---|---|---|
| ATC vs fair and vs static priority, all scenarios (Table 2) | `results/testbed/Q/final_E2_value.md`, `final_E1a_mix.md`, `results/testbed/MIX/mixA.md`, `mixB.md` | `tb/q_tables.py`, `tb/mix_tables.py` |
| Per-job breakdowns, band changes (Tables 3 and 4) | `results/testbed/Q_final_inband`, `Q_final_oob`, `MIX_inband` | `analysis/tb_compare.py` |
| Data job trace (Figure 2) and index decisions | `analysis/results/trace_E2_E1a.csv`, `index_terms.csv` | `analysis/sim_why.py`, `analysis/index_terms.py` |
| Semantic ladder (Table 5) | `results/tables/LADDER.md`, `analysis/results/ladder_mixA.csv`, `ladder_mixB.csv` | `python3 -m sim.run --exp LADDER`, `analysis/mix_ladder.py` |
| Gap to the optimum (E3) | `results/tables/E3.md` | `python3 -m sim.run --exp E3` |
| Reordering on HTB, migrate on promotion | `results/testbed/T2/tables.md`, `results/testbed/T3/tables.md` | `tb/tb_tables.py` |
| Stall attribution | `results/testbed/T3_attr/attribution.md`, `results/testbed/Q_matched_attr/attribution.md` | `tb/stall_attr.py` |
| qdisc validation (reordering test, DSACKs) | `results/testbed/Q/validate/tables.md` | `testbed/q_validate.sh` |
| Noise sensitivity | `results/tables/NOISE.md` | `python3 -m sim.run --exp NOISE` |

The `analysis/` scripts run from the repository root (`python3 analysis/<script>.py`) and write to `analysis/results/`. `mix_ladder.py` takes the mix name (`mixA` or `mixB`) and needs a few minutes per mix.

Some large raw files are gzipped (`*.csv.gz`); pandas reads them directly.

## Known limitations

- Training jobs are emulated (timers plus real TCP transfers), not real GPU training. The mixed-workload parameters are profile-inspired and some are extrapolations.
- One bottleneck link at 1 Gbps; 5 seeds per testbed point.
- `sch_atcq` was written and tested only on Linux 5.15. Its 10,000-packet buffer is much deeper than a datacenter switch's.
- Out-of-band updates are periodic (every 10 ms epoch) and can be stale on idle connections; in-band signaling is the more robust mode.
- The checkpoint-traffic extension from the proposal was not implemented.