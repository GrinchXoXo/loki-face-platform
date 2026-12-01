# ADR-0001: Serverless GPU (Modal) for Face

- Status: accepted · 2026-11-28

## Context
Pilot of one user, a few sessions a week, several GPU classes (T4 in the first pilot, RTX PRO 6000 now, H100 for Studio later), and a hard requirement that the
product's revenue isn't eaten by idle GPUs. The Voice product uses a stopped EC2 instance started on demand.

## Decision
Modal serverless: one container per session (`max_inputs=1`), scale to zero, weights on a volume, per-second billing.
The control plane keeps the same `202 warming` contract as Voice so clients behave identically.

## Consequences
- $0 idle; free monthly credit covers the pilot.
- Cold starts (~20–60 s) on the first session; mitigated by a 120 s warm tail.
- Vendor coupling is limited to `deploy/modal/`; the engine is a plain ASGI app that also runs in Docker.

## Rejected
- Reusing Voice's GPU: product requirement that the two never share GPUs (failure and cost isolation).
- Free notebook GPUs: no stable endpoint, sessions killed without notice.
