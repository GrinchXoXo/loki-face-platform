# Engine protocol (v1)

`wss://<engine>/face/ws`, one session per connection. Health: `GET /face/health`.

## Start (text, within 15 s)
```json
{"type": "session_start", "ticket": "lf1.<payload>.<mac>", "reference_b64": "<JPEG ≤ 1.4 MB>"}
```
Reply: `{"type":"session_started","session_id","allowed_seconds","engine","max_in_flight":2}`.
The reference photo is held in memory for this session only, never written to disk.

## Frames (binary, big-endian headers)
| Direction | Header | Body |
|---|---|---|
| client → engine | `u32 seq, u32 client_ts_ms` | JPEG |
| engine → client | `u32 seq, u32 client_ts_ms, u16 engine_ms, u16 flags` | JPEG |

Flags: `1` transformed · `2` holding last good frame · `4` blurred. RTT = now − `client_ts_ms`.

## Control (text)
`{"type":"session_end"}` from the client; `{"type":"session_ended","used_seconds","reason"}` from the engine.

## Close codes
| Code | Meaning |
|---|---|
| 1000 | normal end |
| 4400 | first message wasn't `session_start` |
| 4401 | ticket bad, expired, or for another engine |
| 4402 | minutes used up or 1-hour session cap |
| 4408 | no `session_start` in time |
| 4409 | session id already connected |
| 4422 | no usable face in the reference photo |
| 4429 | container busy |

## Usage (engine → control, HTTPS)
`POST /v1/face/engine/usage`, header `X-Face-Sig: hex(HMAC-SHA256(secret, "usage:" + body))`,
body `{"sid","used_seconds","reason","frames","engine_id","final"}`.
Heartbeats (`final:false`) every 60 s, one try. Final report retried with backoff up to 7 times; charged once.
