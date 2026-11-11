# CLAUDE.md

CS 740 (Advanced Computer Networks, UW-Madison, Fall 2026) course research project: progress-aware network scheduling for heterogeneous AI traffic.

- Proposal: `docs/proposal.tex`
- Execution plan (source of truth): `PLAN.md`
- Testbed facts: `testbed/TESTBED.md`, hosts in `testbed/hosts.env`

## Rules

- Follow PLAN.md phase by phase. Stop after each phase with a short summary of what was done and what is next.
- Ask before changing any modeling decision in PLAN.md or deviating from it. If something is ambiguous or looks wrong, ask instead of picking silently.
- Do only what the current phase asks. Don't touch files that don't need changes. Don't reformat existing code.
- Simple, clean code. Minimal comments. No speculative abstractions.
- Python 3.10, stdlib + numpy + pandas + pyyaml. No simpy. No plots unless asked.
- Outputs are raw CSVs plus simple markdown tables. No polished reports.
- Every run is seeded and deterministic.
- Commit and push after each phase with a clear message. This repo lives on a CloudLab node that is wiped when the experiment expires, so unpushed work is lost.

## Testbed safety

- Reach nodes over ssh as `$CL_USER@<host>` using `testbed/hosts.env`.
- Never modify eno1 (control network) on any node.
- Shape only on the router's linkB VLAN interface (the one holding 10.10.2.1). Never attach qdiscs to the physical port eno1d1.
- Find interfaces by IP, never by name.
- Use sudo for tc, ethtool, sysctl. Install packages with `DEBIAN_FRONTEND=noninteractive`.
- Testbed scripts must be idempotent: remove existing qdiscs/routes before re-adding.
- Don't run heavy simulator sweeps while testbed validation runs (shared CPU).