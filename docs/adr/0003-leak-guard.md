# ADR-0003: Leak guard: hold, then blur, never pass through

- Status: accepted

## Context
Face detection fails on turned heads, hands, bad light. A model that "falls back" to the input frame reveals the
person the user is hiding.

## Decision
The engine server (not each model) handles lost faces: repeat the last transformed frame for 0.6 s (flag 2), then send
a heavy blur (flag 4). The raw camera frame is never sent. Covered by unit tests and the e2e smoke test.
