# Runbook

## First deploy
1. `modal secret create loki-face FACE_TICKET_SECRET=… FACE_USAGE_URL=https://<api>/v1/face/engine/usage`
2. `modal run deploy/modal/live_app.py::fetch_weights` (once), then `modal deploy deploy/modal/live_app.py`.
3. Control plane on the shared VM: install the image, `/etc/loki/face-control.env` (0600), systemd unit on
   `127.0.0.1:8090`, add `deploy/caddy/Caddyfile.snippet` inside the API site, `caddy reload`.
   Check that the Voice `/health` is still 200 after the reload.
4. `terraform apply` in `infra/terraform/envs/prod` (bucket, optional domain). Create a B2 key scoped to the bucket and `face/`.
5. `wrangler deploy` in `web/` (or tag a release; CI deploys after approval).
6. Set a Modal workspace spend limit.

## Incidents
- **Users stuck on "warming"**: Modal dashboard → app logs. Cold start > 60 s usually means weights are being
  downloaded instead of read from the volume (re-run `fetch_weights`).
- **Low fps**: check `engine_ms` in frame headers / stats; GPU contention means a container is serving two sessions
  (should be impossible with `max_inputs=1`; check the decorator).
- **Users charged with no session**: find sessions settled by the sweeper (`heartbeat_at` stale). The sweeper only
  charges proven heartbeats.
- **Studio job stuck queued**: the H100 app never called back. No charge has happened; re-submit or cancel.
