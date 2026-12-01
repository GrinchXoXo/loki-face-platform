# ADR-0002: Latest frame wins

- Status: accepted

## Decision
Clients keep ≤ 2 frames in flight; the engine holds one slot and overwrites it with each new frame, counting drops.

## Why
In a queue, a GPU that is 10% too slow adds delay forever. With a slot, it drops frames instead: the call stays
in sync with the user's voice (which goes through the phone live) and only fps falls.
