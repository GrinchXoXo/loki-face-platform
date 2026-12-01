# Security, privacy and consent

| Risk | Control |
|---|---|
| The user's real face leaks into the call | Leak guard in the engine server: hold 0.6 s, then blur; never pass the camera frame through. Tested in CI. |
| Reference photos stored or reused | Sent once per session over WSS, kept in GPU memory only, discarded at session end. Never written to disk or bucket. |
| Impersonating a real person without consent | App requires a consent confirmation for reference photos; Terms forbid impersonation and fraud; reports can disable an account. |
| A ticket for one product/engine used on another | `lf1.` prefix + engine id in the signed payload; Voice and Face use different secrets. |
| Free GPU time | Tickets are signed and expire in 60 s; one live session per user; allowance and 1-hour cap enforced in the engine. |
| Engine over- or under-reports | Engines can't grant time; reports are signed; charge ≤ allowance; settled once per session id. |
| Crash mid-session | Charged the last heartbeat (evidence), not the allowance. |
| Failed Studio render charged | Balance checked at submit, charged only on a signed success callback. |
| Studio files linger | Private bucket, server-side encryption, lifecycle deletion (2 / 30 days). |
| Site injection | Worker adds CSP, nosniff, strict referrer, camera-only permissions policy. |
| Secrets in git / images | gitleaks, Trivy, non-root images, Modal Secrets, nothing secret in Terraform state. |
| Research-licensed models | Every engine declares its licence in `Capabilities`; the risk is a recorded, deliberate business decision. |
