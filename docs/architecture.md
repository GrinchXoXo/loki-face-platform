# Architecture

```mermaid
flowchart LR
    subgraph Client
      APP[Loki Face app<br/>camera → JPEG]
      CALL[Second phone on the call<br/>films the app screen]
    end
    subgraph CP[Control plane · shared Oracle VM]
      CTL[Face control · FastAPI]
      DB[(PostgreSQL<br/>face_* tables)]
    end
    subgraph GPU[Engine plane · Modal]
      LIVE[Live pool · RTX PRO 6000<br/>JoyAI full character<br/>1 container / session]
      STU[Studio app · H100<br/>planned]
    end
    B2[(B2 · Studio files)]
    APP -- HTTPS: start, buy, Studio --> CTL
    CTL --- DB
    APP == WSS frames ==> LIVE
    LIVE -. signed heartbeats + final .-> CTL
    CTL -- signed submit --> STU
    STU -- render --> B2
    STU -. signed callback .-> CTL
    APP --> CALL
```

## Session lifecycle

```mermaid
sequenceDiagram
    participant A as App
    participant C as Control
    participant P as Modal pool
    participant E as Engine container
    A->>C: POST /v1/face/sessions/start {mode}
    C->>P: GET /face/health
    alt cold
        P-->>C: (timeout while a container boots)
        C-->>A: 202 warming, Retry-After 3
        A->>C: retry
    end
    C-->>A: 201 {lf1 ticket, ws_url, allowed ≤ 3600 s}
    A->>E: WSS session_start {ticket, reference photo}
    E-->>A: session_started {max_in_flight: 2}
    loop ≤ 30 fps
        A->>E: [seq, ts] + JPEG
        E-->>A: [seq, ts, engine_ms, flags] + JPEG
    end
    E-)C: heartbeat used=60 (every 60 s)
    A->>E: session_end
    E->>C: final used=N (retried 7×)
    C->>C: spend N from soonest-expiring lots (once)
```

## Engines and modes

| Mode | Engine | Pool | Realtime | What the user provides |
|---|---|---|---|---|
| `live.character` | JoyAI-Video-Edit "full character" (streaming video-to-video) | RTX PRO 6000 | yes, ~24 fps | 1 photo of the character, optional instruction |
| Studio (planned) | full-body video model | H100 | no (minutes) | 1 full-body photo + own clip ≤ 15 s |

### Why a generative engine instead of face swap

The first pilot engine was a classic face-swap stack (detector + swapper + restorer + matting) on a T4. It held up for
a still head, but real calls broke it: laughing, a hand over the face, turning away, standing up, a different
hairstyle. Each fix was another layer, and the result still read as "a filter". The production engine is now a
single streaming video-to-video model that redraws the whole person every frame, so hair, skin and clothes change
together and occlusions are handled by the model rather than by rules. It costs more per hour (an RTX PRO 6000
instead of a T4), which the serverless pool absorbs: the GPU exists only while a call is live.

An engine declares `Capabilities` (engine id, realtime, GPU class, VRAM, **licence**). Adding a model is a new
engine class, a mode row and maybe a pool; billing, transport and the app don't change. Tickets are bound to an
engine id, so a ticket for the cheap mode can't open the expensive one.

## Why a second phone?

WhatsApp doesn't let third-party apps inject a camera feed on Android. The pilot uses the honest workaround: the
Face app shows the transformed stream fullscreen and a second phone on the call films it. A desktop virtual camera
and an OBS source remove the trick later; the engine plane doesn't change.
