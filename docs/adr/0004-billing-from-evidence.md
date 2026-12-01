# ADR-0004: Bill from evidence

- Status: accepted

## Decision
- Live: engine heartbeats every 60 s; final report retried. If the final never arrives (container killed), the
  sweeper charges the **last heartbeat**. Never the full allowance.
- Studio: check the balance at submit, charge on the signed success callback only.
- Every charge is idempotent per session or job id.

## Why
The platform is the party that can fail invisibly (preempted container, lost callback). When evidence is missing,
the user doesn't pay for it.
