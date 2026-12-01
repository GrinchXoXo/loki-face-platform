# Infrastructure and cost

| Piece | Where | Cost |
|---|---|---|
| Control plane | Same Oracle Always Free VM as Voice, own systemd unit, Caddy `handle /v1/face/*` | $0 |
| Live engine | Modal RTX PRO 6000 (JoyAI full character), 1 container per session, `scaledown_window` 120 s | ~$3 per session-hour + warm tail; $0 idle |
| Portrait engine | Modal L4 | ~$0.80 per session-hour |
| Studio | Modal H100, ~2–4 min of GPU per 10 s of video | charged to the user only on success |
| Weights | Modal Volume (downloaded once, hashes pinned) | included |
| Studio files | Backblaze B2, private, SSE-B2, uploads expire in 2 days, renders in 30 | $0 at pilot scale |
| Site | Cloudflare Workers (`*.workers.dev`) | $0 |

Modal's monthly free credit covers the pilot. A workspace spend limit is set in the Modal dashboard (there is no
Terraform provider), and `max_containers` per app caps concurrency, which caps spend.

## Why not the Voice platform's model (stopped EC2)?

Different workload: voice holds one 20 ms streaming loop for a long call and benefits from a warm box; face
sessions are rarer, heavier, and spread across three GPU classes. Per-second serverless billing with scale to zero
fits better, and the 202 warm-up contract stays the same for clients.

## Terraform scope

- `modules/b2-media-bucket`: private encrypted bucket, lifecycle expiry per prefix, CORS for presigned uploads.
- `modules/cloudflare-site`: optional custom hostname for the Worker (code itself ships with `wrangler deploy`).
- The VM, edge and database are owned by the Voice platform's Terraform. Keys are created by hand, never in state.
