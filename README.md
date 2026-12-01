<div align="center">

# Loki Face Platform

**Live face transformation for video calls, on serverless GPUs that cost nothing between calls,
with a control plane that never sees a frame and engines that never touch money.**

[![CI](https://github.com/GrinchXoXo/loki-face-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/GrinchXoXo/loki-face-platform/actions/workflows/ci.yml)
![Modal](https://img.shields.io/badge/GPU-Modal%20serverless-111)
![Cloudflare](https://img.shields.io/badge/edge-Cloudflare%20Workers-F38020)
![Terraform](https://img.shields.io/badge/IaC-Terraform-7B42BC)
![License](https://img.shields.io/badge/license-MIT-black)

<img src="docs/diagrams/architecture.svg" alt="Animated architecture: the Android app streams camera frames to a Modal GPU pool that scales from zero to one container per session and back; the control plane issues tickets and settles usage; a leak guard holds then blurs when the face is lost." width="100%">

</div>

## What this is

Loki Face turns your face into a chosen character, live, for WhatsApp and other video calls. It's the second
product of the Loki company (the first is real-time voice; see the
[Loki Voice Platform](https://github.com/GrinchXoXo/loki-voice-platform)). Both share accounts and one database, and
nothing else, not even GPUs.

The models and apps are closed. **This repo is the platform**, with the proprietary parts swapped for stubs that
keep the same contracts:

| Proprietary in production | Stand-in here |
|---|---|
| "Full character" engine: [JoyAI-Video-Edit](https://github.com/jd-opensource/JoyAI-Video-Edit) (Apache-2.0) streaming video-to-video on an RTX PRO 6000, bridged behind our protocol | `PosterEngine`: a Pillow posterise/tint filter; "face found" = frame isn't blank |
| Offline full-body video model for Studio (H100, planned) | Declared as a mode; Studio jobs, costs and callbacks are real |
| Android app | `tools/smoke.py` speaks the exact wire protocol |
| Firebase auth shared with Voice; payment checkout + webhooks | `X-Demo-User`; seeded minute lot |

## Design in five rules

1. **Scale to zero, one session per container.** A live face session needs a whole GPU for minutes at a time and
   arrives rarely. Modal serverless gives a container per session (`max_inputs=1`), a short warm tail for quick
   reconnects, then $0. The control plane answers `202 warming` while a cold container boots
   ([ADR-0001](docs/adr/0001-serverless-gpu-for-face.md)).
2. **The real face never reaches the call.** If an engine loses the face it repeats the last good frame for 0.6 s,
   then blurs. It never falls back to the camera frame. Every engine inherits this from the server, not from the
   model ([ADR-0003](docs/adr/0003-leak-guard.md)).
3. **Latest frame wins.** Clients keep ≤ 2 frames in flight; the engine keeps only the newest waiting frame and
   counts drops. Lag can't build up, so a slow GPU lowers fps instead of adding seconds of delay
   ([ADR-0002](docs/adr/0002-latest-frame-wins.md)).
4. **Money and frames never meet.** The control plane signs `lf1.` tickets bound to one engine; engines send signed
   heartbeats every 60 s and a final report with retries. A container that dies is charged its **last
   heartbeat**, not its allowance. Studio renders are charged **only on success**
   ([ADR-0004](docs/adr/0004-billing-from-evidence.md)).
5. **Minutes are lots that expire.** Each purchase is a lot with its own expiry; spending takes the
   soonest-expiring lot first, which is what users expect and what keeps bundles (Face + Voice) simple
   ([ADR-0005](docs/adr/0005-minute-lots.md)).
6. **Swap the model, not the platform.** The pilot started on a T4 face-swap stack and moved to one generative
   "full character" model (JoyAI-Video-Edit on an RTX PRO 6000) that redraws face, hair, skin and clothes together.
   Engines sit behind one contract, so the move touched no billing, ticket or app code
   ([ADR-0006](docs/adr/0006-generative-full-character-engine.md)).

<img src="docs/diagrams/engine-evolution.svg" alt="Before: a seven-stage face-swap pipeline on a T4. Now: one streaming video-to-video model, JoyAI-Video-Edit, on an RTX PRO 6000, behind the same engine contract and leak guard." width="100%">

## Run it

```bash
echo "FACE_TICKET_SECRET=$(openssl rand -hex 32)" > .env
docker compose up -d --build --wait
python tools/smoke.py
# engine: face.poster.v1
# engine: {"type": "session_ended", "used_seconds": 3, "reason": "client_end"}
# swapped=60 held=17 blurred=13 median rtt=3 ms balance=597s
```

The smoke test streams 3 s of 30 fps video with a 1-second gap where the face disappears: you see ~0.6 s of held
frames, then blurred ones, and never a raw frame.

Deploy the engine to a real GPU: `modal deploy deploy/modal/live_app.py` (needs a Modal account and the
`loki-face` secret).

## Repository map

```
libs/face_common/     lf1 tickets (engine-bound), frame headers, close codes, usage signatures
services/control/     catalogue, minute lots, live sessions, pools (202 warm-up), usage + sweeper, Studio jobs
services/engine/      FastAPI WebSocket engine: latest-frame-wins, leak guard, heartbeats, capacity
deploy/modal/         serverless GPU app (RTX PRO 6000 in prod), weights volume, secrets
web/                  Cloudflare Worker: public site with security headers
infra/terraform/      B2 media bucket (encrypted, lifecycle expiry), Cloudflare custom domain
.github/workflows/    CI (lint, tests, images + Trivy, compose e2e, terraform, wrangler dry-run, Modal import check,
                      gitleaks), approval-gated deploy to Modal + Cloudflare
docs/                 architecture, protocol, infrastructure & cost, security, runbook, ADRs
```

## Stack

| Layer | Choice |
|---|---|
| GPU | Modal serverless (RTX PRO 6000 live, H100 Studio planned), weights on Modal Volumes |
| Engine service | FastAPI WebSockets, Pillow/OpenCV, ONNX Runtime GPU (prod) |
| Control plane | FastAPI, SQLAlchemy, PostgreSQL, on the Voice platform's always-free Oracle VM behind Caddy |
| Edge / web | Cloudflare Workers (static assets + headers) |
| Storage | Backblaze B2, private, SSE, lifecycle-expired uploads and renders |
| IaC / CI | Terraform (B2, Cloudflare), GitHub Actions, GHCR, Dependabot, Trivy, gitleaks, Checkov |

## Documentation

[Architecture](docs/architecture.md) · [Protocol](docs/protocol.md) · [Infrastructure & cost](docs/infrastructure.md) ·
[Security & consent](docs/security.md) · [Runbook](docs/operations/runbook.md) · [ADRs](docs/adr/README.md)

## About

Built by **Godyes Oshodin**, founder and sole engineer of Loki. MIT licensed; the Loki name and products are not.
