# CLAUDE.md

CS 740 (Advanced Computer Networks, UW-Madison, Fall 2026) course research project: progress-aware network scheduling for heterogeneous AI traffic.

- Proposal: `docs/proposal.tex`
- Execution plan (source of truth): `PLAN.md`
- Testbed facts: `testbed/TESTBED.md`, hosts in `testbed/hosts.env`

## How we work

I need to understand the project for the presentation and Q&A: the concepts, the design, the results, and the work and challenges behind them. I do not need command-level detail (flags, exact commands, script internals) unless I ask.

- **Work through a phase without stopping at every command.** Stop only at the end of a phase, when a decision is mine (anything PLAN.md doesn't settle), or when something fails in a way that changes the plan.
- **Start of each phase:** a short brief. What we're building, why it matters for the project, and the one or two key ideas behind it, with one concrete example (e.g. how one packet ends up in a priority class). Explain a new concept (HTB, DSCP, eBPF) from the ground up the first time it appears. A few short paragraphs, no command lists.
- **End of each phase:** what was built, the result tables, what the results mean, and any problems hit and how they were solved.
- **Keep `docs/NOTES.md` up to date** as a running log, one short entry per phase: concepts used, design decisions and why, problems and how they were solved, and results. This is my source for the presentation and final report, so write it in plain words I can reuse.

## Running things

- Run commands yourself, on send0 and on router/recv0 over ssh, using `testbed/hosts.env`.
- If you can't reach a node, put all of that node's work into one script and give me a single line to run per node. Don't hand me individual commands.

## Rules

- Follow PLAN.md phase by phase.
- Ask before changing any settled decision in PLAN.md. If something is ambiguous or looks wrong, ask instead of picking silently.
- Ask before choosing a language, file format, dependency, or new kind of output file.
- Do only what the current phase asks. Don't touch files that don't need changes. Don't reformat existing code.
- Simple, clean code. Minimal comments. No speculative abstractions.
- Simulator: Python 3.10, stdlib + numpy + pandas. Configs are dicts in `run.py`.
- Testbed: bash for setup and tc scripts. All testbed programs (receiver, worker, controller, eBPF loader) are C, built with one simple Makefile in `tb/`. eBPF programs are C compiled with clang.
- Outputs: one raw CSV per kind per experiment, plus a simple markdown table. No plots, no polished reports.
- Every run is seeded and deterministic where the testbed allows; record seeds.
- Never commit or push. I review and commit myself.
- At the end of every phase, end your message with: "Commit and push now:" and the git commands. Node disks are wiped when the experiment ends, and work has already been lost once this way.
- Copy testbed outputs from other nodes into the repo right away, before moving on.

## Testbed safety

- Never modify the control network interface (the one holding the public IP used for ssh) on any node.
- Shape only on the router's linkB VLAN interface (the one holding 10.10.2.1). Never attach qdiscs to the physical port.
- Attach eBPF only to send0's linkA VLAN interface (the one holding 10.10.1.10).
- Find interfaces by IP, never by name.
- Use sudo for tc, ethtool, sysctl, bpftool. Install packages with `DEBIAN_FRONTEND=noninteractive`.
- Scripts must be safe to rerun: remove existing qdiscs, filters and BPF programs before re-adding.
- Don't run heavy simulator sweeps while testbed experiments run.