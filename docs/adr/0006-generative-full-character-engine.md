# 0006 · Replace the face-swap stack with one generative "full character" engine

**Status:** accepted · 30 Nov 2026

## Context

The first pilot engine was a face-swap stack on a T4: detector, swapper, face restorer, then extra layers for
hand occlusion, hairline, teeth, skin tone, background and relighting. Each layer fixed one failure seen on real
calls (laughing, a hand over the face, turning away, standing up) and added latency and seams. Hair and clothes
could only be recoloured or pasted, which users read as "a filter". A hosted real-time model (Lucy) wasn't
available to us.

## Decision

Run **JoyAI-Video-Edit** (JD, Apache-2.0, 16B autoregressive diffusion, streaming video-to-video) as the only live
engine, on a Modal **RTX PRO 6000** (96 GB), bridged behind our existing engine protocol. The user gives one
reference photo of the character and, optionally, a short instruction. The vendor's session recording and the
27B prompt-rewriting model are switched off: nothing about the user is stored, and latency stays low.

![Engine before and after](../diagrams/engine-evolution.svg)

## Consequences

- One model redraws the whole person every frame, so face, hair, skin and clothes change together and occlusions
  are the model's job, not ours. The engine layer shrank from seven stages to a bridge.
- About 5× the GPU cost per hour of a T4. Acceptable because the pool scales to zero and minutes are priced per
  session; the control plane, tickets, billing and app didn't change (the point of ADR-0001's engine contract).
- First wake-up downloads nothing at request time: weights (~35 GB) live on a Modal Volume. A cold container still
  takes minutes, so the app waits on `202 warming` with a longer timeout in this mode.
- The leak guard (ADR-0003) still applies: if the engine can't produce a frame, the app holds, then blurs.
