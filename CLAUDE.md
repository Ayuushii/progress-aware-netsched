# CLAUDE.md

CS 740 (Advanced Computer Networks, UW-Madison, Fall 2026) course research project: progress-aware network scheduling for heterogeneous AI traffic.

- Proposal: `docs/proposal.tex`
- Execution plan (source of truth): `PLAN.md`
- Testbed facts: `testbed/TESTBED.md`, hosts in `testbed/hosts.env`

## Rules

- Follow PLAN.md phase by phase. Stop after each phase with a short summary.
- Ask before changing any settled decision in PLAN.md. If something is ambiguous or looks wrong, ask instead of picking silently.
- Ask before choosing a language, file format, dependency, or new kind of output file.
- Do only what the current phase asks. Don't touch files that don't need changes. Don't reformat existing code.
- Simple, clean code. Minimal comments. No speculative abstractions.
- Simulator: Python 3.10, stdlib + numpy + pandas. Configs are dicts in `run.py`.
- Testbed code: bash for setup and tc scripts. Any later testbed programs are C with a simple Makefile.
- Outputs: one raw CSV per kind per experiment, plus a simple markdown table. No plots, no polished reports.
- Every run is seeded and deterministic.
- Never commit or push. I review and commit myself.

## Testbed safety

- Never modify eno1 (control network) on any node.
- Shape only on the router's linkB VLAN interface (the one holding 10.10.2.1). Never attach qdiscs to eno1d1.
- Find interfaces by IP, never by name.
- Use sudo for tc, ethtool, sysctl. Install packages with `DEBIAN_FRONTEND=noninteractive`.
- Scripts must be safe to rerun.
- Don't run heavy simulator sweeps while testbed validation runs.